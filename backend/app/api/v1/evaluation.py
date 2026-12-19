"""
M53: evaluation datasets: test questions with known answers. Members can read them;
admins (and owners) create, edit and import them.
"""

import uuid

from fastapi import APIRouter, HTTPException, Response, UploadFile, status

from app.api.deps import AdminOrg, CurrentOrg
from app.core.config import settings
from app.core.database import DbSession
from app.core.queue import QueueUnavailableError, enqueue
from app.evaluation.retrieval_eval import evaluate_retrieval, search_config
from app.models.evaluation import (
    EvalDataset,
    EvalExperiment,
    EvalQuestion,
    EvalRun,
    EvalRunStatus,
)
from app.schemas.evaluation import (
    EvalDatasetCreate,
    EvalDatasetRead,
    EvalDatasetUpdate,
    EvalQuestionCreate,
    EvalQuestionRead,
    EvalQuestionUpdate,
    EvalRunCreate,
    EvalRunDetail,
    EvalRunRead,
    ExperimentCreate,
    ExperimentRead,
    ImportResult,
    RetrievalCheckRead,
    RetrievalCheckRequest,
)
from app.services import evaluation_service
from app.services.evaluation_service import (
    CsvImportError,
    DuplicateDatasetError,
    NothingToEvaluateError,
    RunInProgressError,
    UnknownDocumentsError,
)

router = APIRouter(tags=["evaluation"])

MAX_CSV_BYTES = 1024 * 1024  # 1 MB ≈ thousands of questions: far more than needed


async def _dataset_or_404(db: DbSession, organization_id: uuid.UUID, dataset_id: uuid.UUID):
    dataset = await evaluation_service.get_dataset(db, organization_id, dataset_id)
    if dataset is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Dataset not found")
    return dataset


async def _question_or_404(db: DbSession, dataset: EvalDataset, question_id: uuid.UUID):
    item = await evaluation_service.get_question(db, dataset, question_id)
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Question not found")
    return item


def _duplicate_name() -> HTTPException:
    return HTTPException(status.HTTP_409_CONFLICT, detail="A dataset with this name already exists")


def _unknown_documents() -> HTTPException:
    return HTTPException(
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        detail="Some relevant documents don't exist in this workspace",
    )


# ---------- datasets ----------


@router.get("/datasets", response_model=list[EvalDatasetRead])
async def list_datasets(org: CurrentOrg, db: DbSession) -> list[dict]:
    return await evaluation_service.list_datasets(db, org.organization.id)


@router.post("/datasets", response_model=EvalDatasetRead, status_code=status.HTTP_201_CREATED)
async def create_dataset(data: EvalDatasetCreate, org: AdminOrg, db: DbSession) -> dict | None:
    try:
        dataset = await evaluation_service.create_dataset(
            db, org.organization.id, data.name, data.description
        )
    except DuplicateDatasetError:
        raise _duplicate_name() from None
    await db.commit()
    return await evaluation_service.read_dataset(db, org.organization.id, dataset.id)


@router.get("/datasets/{dataset_id}", response_model=EvalDatasetRead)
async def get_dataset(dataset_id: uuid.UUID, org: CurrentOrg, db: DbSession) -> dict:
    dataset = await evaluation_service.read_dataset(db, org.organization.id, dataset_id)
    if dataset is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Dataset not found")
    return dataset


@router.patch("/datasets/{dataset_id}", response_model=EvalDatasetRead)
async def update_dataset(
    dataset_id: uuid.UUID, data: EvalDatasetUpdate, org: AdminOrg, db: DbSession
) -> dict | None:
    dataset = await _dataset_or_404(db, org.organization.id, dataset_id)
    try:
        await evaluation_service.update_dataset(db, dataset, data.model_dump(exclude_unset=True))
    except DuplicateDatasetError:
        raise _duplicate_name() from None
    await db.commit()
    return await evaluation_service.read_dataset(db, org.organization.id, dataset.id)


@router.delete("/datasets/{dataset_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_dataset(dataset_id: uuid.UUID, org: AdminOrg, db: DbSession) -> Response:
    dataset = await _dataset_or_404(db, org.organization.id, dataset_id)
    await db.delete(dataset)  # its questions go with it (ON DELETE CASCADE)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------- questions ----------


@router.get("/datasets/{dataset_id}/questions", response_model=list[EvalQuestionRead])
async def list_questions(
    dataset_id: uuid.UUID, org: CurrentOrg, db: DbSession
) -> list[EvalQuestion]:
    dataset = await _dataset_or_404(db, org.organization.id, dataset_id)
    return await evaluation_service.list_questions(db, dataset)


@router.post(
    "/datasets/{dataset_id}/questions",
    response_model=EvalQuestionRead,
    status_code=status.HTTP_201_CREATED,
)
async def add_question(
    dataset_id: uuid.UUID, data: EvalQuestionCreate, org: AdminOrg, db: DbSession
) -> EvalQuestion:
    dataset = await _dataset_or_404(db, org.organization.id, dataset_id)
    try:
        item = await evaluation_service.add_question(
            db, dataset, data.question, data.expected_answer, data.relevant_document_ids
        )
    except UnknownDocumentsError:
        raise _unknown_documents() from None
    await db.commit()
    await db.refresh(item)
    return item


@router.patch("/datasets/{dataset_id}/questions/{question_id}", response_model=EvalQuestionRead)
async def update_question(
    dataset_id: uuid.UUID,
    question_id: uuid.UUID,
    data: EvalQuestionUpdate,
    org: AdminOrg,
    db: DbSession,
) -> EvalQuestion:
    dataset = await _dataset_or_404(db, org.organization.id, dataset_id)
    item = await _question_or_404(db, dataset, question_id)
    try:
        await evaluation_service.update_question(db, item, data.model_dump(exclude_unset=True))
    except UnknownDocumentsError:
        raise _unknown_documents() from None
    await db.commit()
    await db.refresh(item)
    return item


@router.delete(
    "/datasets/{dataset_id}/questions/{question_id}", status_code=status.HTTP_204_NO_CONTENT
)
async def delete_question(
    dataset_id: uuid.UUID, question_id: uuid.UUID, org: AdminOrg, db: DbSession
) -> Response:
    dataset = await _dataset_or_404(db, org.organization.id, dataset_id)
    item = await _question_or_404(db, dataset, question_id)
    await db.delete(item)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/datasets/{dataset_id}/import", response_model=ImportResult)
async def import_questions(
    dataset_id: uuid.UUID, file: UploadFile, org: AdminOrg, db: DbSession
) -> dict:
    """
    Add questions from a CSV file (columns: question, expected_answer, relevant_documents).
    All or nothing: if any row has a problem, nothing is added and every problem is listed.
    """
    dataset = await _dataset_or_404(db, org.organization.id, dataset_id)
    data = await file.read(MAX_CSV_BYTES + 1)
    if len(data) > MAX_CSV_BYTES:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, detail="The file is over 1 MB")
    try:
        imported = await evaluation_service.import_csv(db, dataset, data)
    except CsvImportError as error:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "message": "Nothing was imported. Fix these rows and try again.",
                "problems": [{"row": p.row, "message": p.message} for p in error.problems],
            },
        ) from None
    await db.commit()
    return {"imported": imported}


# ---------- M54: how well does search find the right documents? ----------


@router.post("/datasets/{dataset_id}/retrieval-check", response_model=RetrievalCheckRead)
async def check_retrieval(
    dataset_id: uuid.UUID, data: RetrievalCheckRequest, org: CurrentOrg, db: DbSession
) -> dict:
    """
    Search every question (no LLM, nothing saved) and compare what was found with the
    documents that contain the answer: hit rate, precision@k, recall@k and MRR.
    """
    dataset = await _dataset_or_404(db, org.organization.id, dataset_id)
    questions = await evaluation_service.list_questions(db, dataset)
    if not any(question.relevant_document_ids for question in questions):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Tick the documents that contain the answer on at least one question first",
        )
    config = search_config(
        use_keyword=settings.keyword_search_enabled
        if data.use_keyword is None
        else data.use_keyword,
        use_rerank=settings.rerank_enabled if data.use_rerank is None else data.use_rerank,
        top_k=data.top_k,
    )
    evaluation = await evaluate_retrieval(db, org.organization.id, questions, config)
    return {
        "settings": {
            "use_keyword": config.use_keyword,
            "use_rerank": config.use_rerank,
            "top_k": config.top_k,
        },
        "summary": evaluation.summary,
        "skipped": evaluation.skipped,
        "results": [
            {
                "question_id": result.question.id,
                "question": result.question.question,
                "relevant_document_ids": result.question.relevant_document_ids,
                "found": [
                    {
                        "document_id": document.document_id,
                        "title": document.title,
                        "relevant": document.document_id in result.question.relevant_document_ids,
                    }
                    for document in result.found
                ],
                "hit": result.scores.hit == 1.0,
                "precision": round(result.scores.precision, 4),
                "recall": round(result.scores.recall, 4),
                "reciprocal_rank": round(result.scores.reciprocal_rank, 4),
                "first_relevant_rank": result.scores.first_relevant_rank,
            }
            for result in evaluation.results
        ],
    }


# ---------- M55: evaluation runs (answers graded by a judge LLM, in the worker) ----------


@router.post(
    "/datasets/{dataset_id}/runs",
    response_model=EvalRunRead,
    status_code=status.HTTP_202_ACCEPTED,
)
async def start_run(
    dataset_id: uuid.UUID, data: EvalRunCreate, org: AdminOrg, db: DbSession
) -> EvalRun:
    """Queue a run: the worker answers every question, then the judge grades each answer."""
    dataset = await _dataset_or_404(db, org.organization.id, dataset_id)
    run_settings = {
        "use_keyword": settings.keyword_search_enabled
        if data.use_keyword is None
        else data.use_keyword,
        "use_rerank": settings.rerank_enabled if data.use_rerank is None else data.use_rerank,
        "top_k": data.top_k,
    }
    try:
        run = await evaluation_service.create_run(
            db, dataset, run_settings, settings.eval_max_questions
        )
    except RunInProgressError:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail="An evaluation is already running in this workspace. Wait for it to finish.",
        ) from None
    except NothingToEvaluateError as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error)) from None
    await db.commit()
    try:
        await enqueue("run_evaluation_task", str(run.id))
    except QueueUnavailableError as error:
        await db.delete(run)  # never started: don't leave a run that looks queued forever
        await db.commit()
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(error)) from None
    return run


@router.get("/datasets/{dataset_id}/runs", response_model=list[EvalRunRead])
async def list_runs(dataset_id: uuid.UUID, org: CurrentOrg, db: DbSession) -> list[EvalRun]:
    dataset = await _dataset_or_404(db, org.organization.id, dataset_id)
    return await evaluation_service.list_runs(db, dataset)


@router.get("/runs/{run_id}", response_model=EvalRunDetail)
async def get_run(run_id: uuid.UUID, org: CurrentOrg, db: DbSession) -> dict:
    """The run and every graded question (the page polls this while the run is going)."""
    found = await evaluation_service.get_run(db, org.organization.id, run_id)
    if found is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Run not found")
    run, dataset_name = found
    results = await evaluation_service.run_results(db, run)
    return {"run": run, "dataset_name": dataset_name, "results": results}


@router.delete("/runs/{run_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_run(run_id: uuid.UUID, org: AdminOrg, db: DbSession) -> Response:
    found = await evaluation_service.get_run(db, org.organization.id, run_id)
    if found is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Run not found")
    run, _ = found
    if run.status in (EvalRunStatus.QUEUED, EvalRunStatus.RUNNING):
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Wait until the run has finished")
    await db.delete(run)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------- M56: experiments (search setups side by side) ----------


def _experiment_read(experiment: EvalExperiment, runs: dict[str, EvalRun]) -> dict:
    return {
        "id": experiment.id,
        "dataset_id": experiment.dataset_id,
        "top_k": experiment.top_k,
        "grade_answers": experiment.grade_answers,
        "created_at": experiment.created_at,
        "setups": [{**setup, "run": runs.get(setup["key"])} for setup in experiment.setups],
    }


@router.post(
    "/datasets/{dataset_id}/experiments",
    response_model=ExperimentRead,
    status_code=status.HTTP_201_CREATED,
)
async def start_experiment(
    dataset_id: uuid.UUID, data: ExperimentCreate, org: AdminOrg, db: DbSession
) -> dict:
    """
    Compare search setups on this dataset. The search scores come back at once; with
    `grade_answers`, the answers are graded in the worker, one setup after another.
    """
    dataset = await _dataset_or_404(db, org.organization.id, dataset_id)
    try:
        experiment, runs = await evaluation_service.create_experiment(
            db,
            dataset,
            data.setups,
            data.top_k,
            grade_answers=data.grade_answers,
            max_questions=settings.eval_max_questions,
        )
    except RunInProgressError:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail="An evaluation is already running in this workspace. Wait for it to finish.",
        ) from None
    except NothingToEvaluateError as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error)) from None
    await db.commit()
    if runs:
        try:
            await enqueue("run_experiment_task", str(experiment.id))
        except QueueUnavailableError as error:
            await db.delete(experiment)  # its runs go with it (ON DELETE CASCADE)
            await db.commit()
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(error)) from None
    return _experiment_read(experiment, {run.setup_key: run for run in runs})


@router.get("/datasets/{dataset_id}/experiments", response_model=list[ExperimentRead])
async def list_experiments(dataset_id: uuid.UUID, org: CurrentOrg, db: DbSession) -> list[dict]:
    dataset = await _dataset_or_404(db, org.organization.id, dataset_id)
    experiments = await evaluation_service.list_experiments(db, dataset)
    runs = await evaluation_service.experiment_runs(db, [e.id for e in experiments])
    return [_experiment_read(e, runs.get(e.id, {})) for e in experiments]


@router.get("/experiments/{experiment_id}", response_model=ExperimentRead)
async def get_experiment(experiment_id: uuid.UUID, org: CurrentOrg, db: DbSession) -> dict:
    found = await evaluation_service.get_experiment(db, org.organization.id, experiment_id)
    if found is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Experiment not found")
    experiment, dataset_name = found
    runs = await evaluation_service.experiment_runs(db, [experiment.id])
    return {
        **_experiment_read(experiment, runs.get(experiment.id, {})),
        "dataset_name": dataset_name,
    }


@router.delete("/experiments/{experiment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_experiment(experiment_id: uuid.UUID, org: AdminOrg, db: DbSession) -> Response:
    found = await evaluation_service.get_experiment(db, org.organization.id, experiment_id)
    if found is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Experiment not found")
    experiment, _ = found
    runs = await evaluation_service.experiment_runs(db, [experiment.id])
    if any(
        run.status in (EvalRunStatus.QUEUED, EvalRunStatus.RUNNING)
        for run in runs.get(experiment.id, {}).values()
    ):
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Wait until its runs have finished")
    await db.delete(experiment)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
