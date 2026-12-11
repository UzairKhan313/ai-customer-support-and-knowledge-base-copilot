import asyncio
import logging
from typing import Any

logger = logging.getLogger(__name__)


async def ping_task(ctx: dict[str, Any], message: str, delay: float = 1.0) -> str:
    """A tiny job to prove the queue works. `ctx` is provided by ARQ."""
    logger.info("ping_task got %r (job %s, attempt %s)", message, ctx["job_id"], ctx["job_try"])
    await asyncio.sleep(delay)  # pretend to do slow work
    return f"pong: {message}"
