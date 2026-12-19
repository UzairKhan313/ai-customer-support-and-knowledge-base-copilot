"""
M53: evaluation datasets: test questions with known answers, per organization.
The runs that use them (retrieval metrics, RAGAS, experiments) come in M54–M56.
"""

import csv
import io
import uuid
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.evaluation.retrieval_eval import evaluate_retrieval, search_config
from app.models.document import Document
from app.models.evaluation import (
    EvalDataset,
    EvalExperiment,
    EvalQuestion,
    EvalResult,
    EvalRun,
    EvalRunStatus,
)

MAX_IMPORT_ROWS = 500
CSV_COLUMNS = ("question", "expected_answer", "relevant_documents")
TITLE_SEPARATOR = ";"


class DuplicateDatasetError(Exception):
    """This organization already has a dataset with this name."""


class UnknownDocumentsError(Exception):
    """Some relevant documents don't exist in this organization."""


@dataclass
class ImportProblem:
    row: int  # as numbered in a spreadsheet: the header is row 1
    message: str


class CsvImportError(Exception):
    def __init__(self, problems: list[ImportProblem]) -> None:
        super().__init__(f"{len(problems)} problem(s) in the CSV file")
        self.problems = problems


# ---------- datasets ----------


def _with_counts(organization_id: uuid.UUID):
    count = (
        select(func.count(EvalQuestion.id))
        .where(EvalQuestion.dataset_id == EvalDataset.id)
        .correlate(EvalDataset)
        .scalar_subquery()
        .label("question_count")
    )
    return select(EvalDataset, count).where(EvalDataset.organization_id == organization_id)


def _read(row) -> dict:
    dataset = row.EvalDataset
    return {
        "id": dataset.id,
        "name": dataset.name,
        "description": dataset.description,
        "question_count": row.question_count,
        "created_at": dataset.created_at,
        "updated_at": dataset.updated_at,
    }


async def list_datasets(db: AsyncSession, organization_id: uuid.UUID) -> list[dict]:
    rows = await db.execute(_with_counts(organization_id).order_by(EvalDataset.created_at.desc()))
    return [_read(row) for row in rows]


async def read_dataset(
    db: AsyncSession, organization_id: uuid.UUID, dataset_id: uuid.UUID
) -> dict | None:
    row = (
        await db.execute(_with_counts(organization_id).where(EvalDataset.id == dataset_id))
    ).one_or_none()
    return _read(row) if row else None


async def get_dataset(
    db: AsyncSession, organization_id: uuid.UUID, dataset_id: uuid.UUID
) -> EvalDataset | None:
    return await db.scalar(
        select(EvalDataset).where(
            EvalDataset.id == dataset_id, EvalDataset.organization_id == organization_id
        )
    )


async def _check_name_free(
    db: AsyncSession, organization_id: uuid.UUID, name: str, ignore: uuid.UUID | None = None
) -> None:
    query = select(EvalDataset.id).where(
        EvalDataset.organization_id == organization_id,
        func.lower(EvalDataset.name) == name.lower(),
    )
    if ignore is not None:
        query = query.where(EvalDataset.id != ignore)
    if await db.scalar(query) is not None:
        raise DuplicateDatasetError(name)


async def create_dataset(
    db: AsyncSession, organization_id: uuid.UUID, name: str, description: str | None
) -> EvalDataset:
    await _check_name_free(db, organization_id, name)
    dataset = EvalDataset(
        organization_id=organization_id, name=name, description=description or None
    )
    db.add(dataset)
    await db.flush()
    return dataset


async def update_dataset(db: AsyncSession, dataset: EvalDataset, changes: dict) -> EvalDataset:
    if "name" in changes and changes["name"] is not None:
        await _check_name_free(db, dataset.organization_id, changes["name"], ignore=dataset.id)
        dataset.name = changes["name"]
    if "description" in changes:
        dataset.description = changes["description"] or None
    await db.flush()
    return dataset


# ---------- questions ----------


async def list_questions(db: AsyncSession, dataset: EvalDataset) -> list[EvalQuestion]:
    result = await db.scalars(
        select(EvalQuestion)
        .where(EvalQuestion.dataset_id == dataset.id)
        .order_by(EvalQuestion.created_at, EvalQuestion.id)
    )
    return list(result)


async def get_question(
    db: AsyncSession, dataset: EvalDataset, question_id: uuid.UUID
) -> EvalQuestion | None:
    return await db.scalar(
        select(EvalQuestion).where(
            EvalQuestion.id == question_id, EvalQuestion.dataset_id == dataset.id
        )
    )


async def check_documents(
    db: AsyncSession, organization_id: uuid.UUID, document_ids: Sequence[uuid.UUID]
) -> None:
    """Relevant documents must be this organization's own (never another tenant's ids)."""
    if not document_ids:
        return
    found = set(
        await db.scalars(
            select(Document.id).where(
                Document.id.in_(document_ids), Document.organization_id == organization_id
            )
        )
    )
    if missing := [str(document_id) for document_id in document_ids if document_id not in found]:
        raise UnknownDocumentsError(missing)


async def add_question(
    db: AsyncSession,
    dataset: EvalDataset,
    question: str,
    expected_answer: str,
    relevant_document_ids: list[uuid.UUID],
) -> EvalQuestion:
    await check_documents(db, dataset.organization_id, relevant_document_ids)
    item = EvalQuestion(
        dataset_id=dataset.id,
        organization_id=dataset.organization_id,
        question=question,
        expected_answer=expected_answer,
        relevant_document_ids=relevant_document_ids,
    )
    db.add(item)
    await db.flush()
    return item


async def update_question(db: AsyncSession, item: EvalQuestion, changes: dict) -> EvalQuestion:
    if changes.get("relevant_document_ids") is not None:
        await check_documents(db, item.organization_id, changes["relevant_document_ids"])
        item.relevant_document_ids = changes["relevant_document_ids"]
    for field in ("question", "expected_answer"):
        if changes.get(field) is not None:
            setattr(item, field, changes[field])
    await db.flush()
    return item


# ---------- CSV import ----------


async def _titles_to_ids(db: AsyncSession, organization_id: uuid.UUID) -> dict[str, list]:
    rows = await db.execute(
        select(Document.id, Document.title).where(Document.organization_id == organization_id)
    )
    by_title: dict[str, list[uuid.UUID]] = {}
    for document_id, title in rows:
        by_title.setdefault(title.strip().lower(), []).append(document_id)
    return by_title


async def import_csv(db: AsyncSession, dataset: EvalDataset, data: bytes) -> int:
    """
    Add every row of a CSV file as a question. All or nothing: if ANY row has a problem,
    nothing is imported and every problem is reported, so the file can be fixed and
    imported again without creating duplicates.

    Columns: question, expected_answer, relevant_documents (optional: document TITLES
    separated by ";", easier to write in a spreadsheet than ids).
    """
    try:
        text = data.decode("utf-8-sig")  # -sig: Excel starts UTF-8 files with a BOM
    except UnicodeDecodeError:
        raise CsvImportError([ImportProblem(1, "Save the file as UTF-8 CSV.")]) from None

    reader = csv.DictReader(io.StringIO(text))
    headers = [(name or "").strip().lower() for name in (reader.fieldnames or [])]
    if "question" not in headers or "expected_answer" not in headers:
        raise CsvImportError(
            [ImportProblem(1, "The first row must name the columns: " + ", ".join(CSV_COLUMNS))]
        )
    reader.fieldnames = headers

    by_title = await _titles_to_ids(db, dataset.organization_id)
    problems: list[ImportProblem] = []
    rows: list[tuple[str, str, list[uuid.UUID]]] = []
    for row_number, row in enumerate(reader, start=2):
        question = (row.get("question") or "").strip()
        answer = (row.get("expected_answer") or "").strip()
        titles = [t.strip() for t in (row.get("relevant_documents") or "").split(TITLE_SEPARATOR)]
        if not question and not answer and not any(titles):
            continue  # empty line
        if len(rows) >= MAX_IMPORT_ROWS:
            problems.append(ImportProblem(row_number, f"At most {MAX_IMPORT_ROWS} questions."))
            break
        if not question or len(question) > 2000:
            problems.append(ImportProblem(row_number, "The question is empty or too long."))
        if not answer or len(answer) > 4000:
            problems.append(ImportProblem(row_number, "The expected answer is empty or too long."))
        document_ids: list[uuid.UUID] = []
        for title in filter(None, titles):
            matches = by_title.get(title.lower(), [])
            if len(matches) == 1:
                document_ids.append(matches[0])
            elif not matches:
                problems.append(ImportProblem(row_number, f'No document is called "{title}".'))
            else:
                problems.append(
                    ImportProblem(row_number, f'{len(matches)} documents are called "{title}".')
                )
        rows.append((question, answer, list(dict.fromkeys(document_ids))))

    if problems:
        raise CsvImportError(problems)
    if not rows:
        raise CsvImportError([ImportProblem(2, "The file has no questions.")])
    # One transaction = one now() for every row: number the times so the list keeps the
    # file's order (questions are listed by created_at)
    imported_at = datetime.now(UTC)
    db.add_all(
        EvalQuestion(
            dataset_id=dataset.id,
            organization_id=dataset.organization_id,
            question=question,
            expected_answer=answer,
            relevant_document_ids=document_ids,
            created_at=imported_at + timedelta(microseconds=index),
        )
        for index, (question, answer, document_ids) in enumerate(rows)
    )
    await db.flush()
    return len(rows)


# ---------- M55: evaluation runs ----------

ACTIVE = (EvalRunStatus.QUEUED, EvalRunStatus.RUNNING)
# A run "running" for longer than this was killed with its worker: don't let it block
STALE_AFTER = timedelta(hours=2)


class RunInProgressError(Exception):
    """This workspace already has an evaluation running (one at a time: free LLM quota)."""


class NothingToEvaluateError(Exception):
    pass


async def _check_can_run(db: AsyncSession, dataset: EvalDataset, max_questions: int) -> int:
    """One run at a time per workspace, and a size limit. Returns the number of questions."""
    active = await db.scalar(
        select(EvalRun.id).where(
            EvalRun.organization_id == dataset.organization_id,
            EvalRun.status.in_(ACTIVE),
            EvalRun.created_at > datetime.now(UTC) - STALE_AFTER,
        )
    )
    if active is not None:
        raise RunInProgressError
    count = await db.scalar(
        select(func.count(EvalQuestion.id)).where(EvalQuestion.dataset_id == dataset.id)
    )
    if not count:
        raise NothingToEvaluateError("Add questions to the dataset first")
    if count > max_questions:
        raise NothingToEvaluateError(
            f"This dataset has {count} questions; a run can grade at most {max_questions}"
        )
    return count


def _new_run(dataset: EvalDataset, run_settings: dict, count: int, **extra) -> EvalRun:
    return EvalRun(
        organization_id=dataset.organization_id,
        dataset_id=dataset.id,
        settings=run_settings,
        question_count=count,
        completed_count=0,
        **extra,
    )


async def create_run(
    db: AsyncSession, dataset: EvalDataset, run_settings: dict, max_questions: int
) -> EvalRun:
    count = await _check_can_run(db, dataset, max_questions)
    run = _new_run(dataset, run_settings, count)
    db.add(run)
    await db.flush()
    return run


async def list_runs(db: AsyncSession, dataset: EvalDataset) -> list[EvalRun]:
    result = await db.scalars(
        select(EvalRun)
        # Runs of an experiment (M56) are shown with their experiment, not here
        .where(EvalRun.dataset_id == dataset.id, EvalRun.experiment_id.is_(None))
        .order_by(EvalRun.created_at.desc(), EvalRun.id)
    )
    return list(result)


async def get_run(
    db: AsyncSession, organization_id: uuid.UUID, run_id: uuid.UUID
) -> tuple[EvalRun, str] | None:
    row = (
        await db.execute(
            select(EvalRun, EvalDataset.name)
            .join(EvalDataset, EvalDataset.id == EvalRun.dataset_id)
            .where(EvalRun.id == run_id, EvalRun.organization_id == organization_id)
        )
    ).one_or_none()
    return (row[0], row[1]) if row else None


async def run_results(db: AsyncSession, run: EvalRun) -> list[EvalResult]:
    result = await db.scalars(
        select(EvalResult).where(EvalResult.run_id == run.id).order_by(EvalResult.position)
    )
    return list(result)


# ---------- M56: experiments (several search setups side by side) ----------

# The setups compared, simplest first. Query rewriting isn't one: it only changes
# follow-up questions, and dataset questions stand on their own (it would score the same).
SETUPS: dict[str, tuple[str, dict[str, bool]]] = {
    "dense": ("Meaning only", {"use_keyword": False, "use_rerank": False}),
    "hybrid": ("Hybrid", {"use_keyword": True, "use_rerank": False}),
    "hybrid_rerank": ("Hybrid + reranker", {"use_keyword": True, "use_rerank": True}),
}


async def create_experiment(
    db: AsyncSession,
    dataset: EvalDataset,
    setup_keys: list[str],
    top_k: int,
    *,
    grade_answers: bool,
    max_questions: int,
) -> tuple[EvalExperiment, list[EvalRun]]:
    """
    Search every question with each setup and keep the scores (instant, no LLM). With
    `grade_answers`, also queue one evaluation run per setup (M55), for the worker.
    """
    count = await _check_can_run(db, dataset, max_questions) if grade_answers else None
    questions = await list_questions(db, dataset)
    if not questions:
        raise NothingToEvaluateError("Add questions to the dataset first")
    scorable = any(question.relevant_document_ids for question in questions)
    if not scorable and not grade_answers:
        raise NothingToEvaluateError(
            "Tick the documents that contain the answer on at least one question, "
            "or also grade the answers"
        )

    setups = []
    for key in setup_keys:
        label, flags = SETUPS[key]
        retrieval = None
        if scorable:
            config = search_config(**flags, top_k=top_k)
            evaluation = await evaluate_retrieval(db, dataset.organization_id, questions, config)
            retrieval = asdict(evaluation.summary)
        setups.append(
            {
                "key": key,
                "label": label,
                "settings": {**flags, "top_k": top_k},
                "retrieval": retrieval,
            }
        )

    experiment = EvalExperiment(
        organization_id=dataset.organization_id,
        dataset_id=dataset.id,
        top_k=top_k,
        setups=setups,
        grade_answers=grade_answers,
    )
    db.add(experiment)
    await db.flush()
    runs = []
    if grade_answers and count:
        # Numbered times: the worker runs them in this order, simplest setup first
        now = datetime.now(UTC)
        for index, setup in enumerate(setups):
            run = _new_run(
                dataset,
                setup["settings"],
                count,
                experiment_id=experiment.id,
                setup_key=setup["key"],
                created_at=now + timedelta(microseconds=index),
            )
            db.add(run)
            runs.append(run)
        await db.flush()
    return experiment, runs


async def list_experiments(db: AsyncSession, dataset: EvalDataset) -> list[EvalExperiment]:
    result = await db.scalars(
        select(EvalExperiment)
        .where(EvalExperiment.dataset_id == dataset.id)
        .order_by(EvalExperiment.created_at.desc(), EvalExperiment.id)
    )
    return list(result)


async def get_experiment(
    db: AsyncSession, organization_id: uuid.UUID, experiment_id: uuid.UUID
) -> tuple[EvalExperiment, str] | None:
    row = (
        await db.execute(
            select(EvalExperiment, EvalDataset.name)
            .join(EvalDataset, EvalDataset.id == EvalExperiment.dataset_id)
            .where(
                EvalExperiment.id == experiment_id,
                EvalExperiment.organization_id == organization_id,
            )
        )
    ).one_or_none()
    return (row[0], row[1]) if row else None


async def experiment_runs(
    db: AsyncSession, experiment_ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, dict[str, EvalRun]]:
    """{experiment id: {setup key: its run}}, for several experiments in one query."""
    runs: dict[uuid.UUID, dict[str, EvalRun]] = {}
    if experiment_ids:
        for run in await db.scalars(
            select(EvalRun).where(EvalRun.experiment_id.in_(experiment_ids))
        ):
            runs.setdefault(run.experiment_id, {})[run.setup_key] = run
    return runs
