"""
M53: evaluation datasets: test questions with known answers. Members can read them;
admins (and owners) create, edit and import them.
"""

import uuid

from fastapi import APIRouter, HTTPException, Response, UploadFile, status

from app.api.deps import AdminOrg, CurrentOrg
from app.core.database import DbSession
from app.models.evaluation import EvalDataset, EvalQuestion
from app.schemas.evaluation import (
    EvalDatasetCreate,
    EvalDatasetRead,
    EvalDatasetUpdate,
    EvalQuestionCreate,
    EvalQuestionRead,
    EvalQuestionUpdate,
    ImportResult,
)
from app.services import evaluation_service
from app.services.evaluation_service import (
    CsvImportError,
    DuplicateDatasetError,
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
