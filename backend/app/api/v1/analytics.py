"""
M51: analytics for the organization: usage, unanswered questions (M50) and ratings (M49).
Readable by every member. Dates are whole days in the viewer's time zone (`tz`).
"""

import uuid
from datetime import date, datetime, timedelta
from typing import Annotated
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.api.deps import CurrentOrg, CurrentUser
from app.core.database import DbSession
from app.models.conversation import ConversationChannel, UnansweredReason
from app.schemas.analytics import (
    AnalyticsOverview,
    ConversationDetail,
    ConversationPage,
    DayCount,
    UnansweredPage,
)
from app.services import analytics_service
from app.services.analytics_service import Period

router = APIRouter(tags=["analytics"])

DEFAULT_DAYS = 30
MAX_DAYS = 366


def get_period(
    start: Annotated[date | None, Query(description="First day (default: 30 days ago)")] = None,
    end: Annotated[date | None, Query(description="Last day, included (default: today)")] = None,
    tz: Annotated[
        str, Query(max_length=64, description="IANA time zone, e.g. Asia/Karachi")
    ] = "UTC",
    channel: Annotated[
        ConversationChannel | None, Query(description="Only website or dashboard chats")
    ] = None,
) -> Period:
    try:
        zone = ZoneInfo(tz)
    except (ZoneInfoNotFoundError, ValueError):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"Unknown time zone: {tz}"
        ) from None
    end = end or datetime.now(zone).date()
    start = start or end - timedelta(days=DEFAULT_DAYS - 1)
    if start > end:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, detail="The start date is after the end date"
        )
    if (end - start).days + 1 > MAX_DAYS:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"Choose at most {MAX_DAYS} days"
        )
    return Period(start=start, end=end, tz=tz, channel=channel)


PeriodQuery = Annotated[Period, Depends(get_period)]


@router.get("/overview", response_model=AnalyticsOverview)
async def get_overview(period: PeriodQuery, org: CurrentOrg, db: DbSession) -> dict:
    return await analytics_service.overview(db, org.organization.id, period)


@router.get("/timeseries", response_model=list[DayCount])
async def get_timeseries(period: PeriodQuery, org: CurrentOrg, db: DbSession) -> list[dict]:
    """Questions and unanswered answers per day (every day of the range, 0 if quiet)."""
    return await analytics_service.timeseries(db, org.organization.id, period)


@router.get("/unanswered", response_model=UnansweredPage)
async def get_unanswered(
    period: PeriodQuery,
    org: CurrentOrg,
    user: CurrentUser,
    db: DbSession,
    reason: UnansweredReason | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict:
    """Questions the assistant probably didn't answer (M50), newest first."""
    items, total = await analytics_service.unanswered_questions(
        db, org.organization.id, user.id, period, reason=reason, limit=limit, offset=offset
    )
    return {"items": items, "total": total}


@router.get("/conversations", response_model=ConversationPage)
async def list_conversations(
    org: CurrentOrg,
    db: DbSession,
    unanswered_only: bool = False,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict:
    """Website conversations, most recent first. Dashboard chats stay personal."""
    items, total = await analytics_service.list_conversations(
        db, org.organization.id, unanswered_only=unanswered_only, limit=limit, offset=offset
    )
    return {"items": items, "total": total}


@router.get("/conversations/{conversation_id}", response_model=ConversationDetail)
async def get_conversation(conversation_id: uuid.UUID, org: CurrentOrg, db: DbSession) -> dict:
    found = await analytics_service.get_conversation(db, org.organization.id, conversation_id)
    if found is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Conversation not found")
    conversation, messages = found
    return {"conversation": conversation, "messages": messages}
