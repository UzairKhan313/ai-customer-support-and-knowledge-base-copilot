"""
M45: who may call the PUBLIC widget API (no login: anonymous website visitors).

Every request carries the assistant's public key (X-Widget-Key). The key alone isn't
enough, because it's public: the request must also come from a website on the key's
allowed list.

Which website? The widget runs in an iframe served by OUR frontend (M47), so the browser's
Origin header is always our frontend. The embed page therefore tells us the page it is
framed on (X-Embed-Parent), read from `location.ancestorOrigins`, which the framing page
can't fake. If the embed page can't tell, it sends "unknown" and the request is refused.
Opened directly (not in a frame) on our own domain, the embed page sends no header: that's
our own site, which is always allowed.
"""

import uuid
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request, status

from app.core.config import settings
from app.core.database import DbSession
from app.models.api_key import ApiKey
from app.models.assistant import Assistant
from app.services import api_key_service
from app.utils.domains import host_is_allowed, origin_host, same_origin

EMBED_PARENT_HEADER = "X-Embed-Parent"
UNKNOWN_PARENT = "unknown"


@dataclass(frozen=True)
class WidgetContext:
    api_key: ApiKey
    assistant: Assistant
    organization_id: uuid.UUID
    site: str  # the website's origin, e.g. "https://techstore.com"


def website_origin(request: Request) -> str | None:
    """The origin of the website the visitor is on (None if it can't be told)."""
    origin = request.headers.get("origin")
    if not origin:
        return None  # browsers always send Origin on these requests: not a browser
    if same_origin(origin, settings.frontend_url):
        parent = request.headers.get(EMBED_PARENT_HEADER)
        if parent is None:
            return origin  # our embed page, opened directly on our own domain
        return None if parent == UNKNOWN_PARENT else parent
    return origin  # a website calling the API itself


async def get_widget_context(
    request: Request,
    db: DbSession,
    x_widget_key: Annotated[str | None, Header(description="The assistant's public key")] = None,
) -> WidgetContext:
    if not x_widget_key:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Missing widget key")
    api_key = await api_key_service.get_by_public_key(db, x_widget_key)
    if api_key is None:
        # Wrong, or regenerated since the snippet was copied
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="This widget key isn't valid")

    site = website_origin(request)
    own_site = site is not None and same_origin(site, settings.frontend_url)
    host = origin_host(site) if site else None
    if not own_site and (host is None or not host_is_allowed(host, api_key.allowed_domains)):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            detail="This website isn't allowed to use this assistant",
        )
    return WidgetContext(api_key, api_key.assistant, api_key.organization_id, site)


Widget = Annotated[WidgetContext, Depends(get_widget_context)]
