"""Band AI Desktop / SDK collaboration worker for PipelineMind AI.

Connects a real Band agent (band-sdk==9.3.1) to shared Band rooms and bridges
human operator messages, corrections, and verifications to the PipelineMind FastAPI backend.

Run from project root using the backend Python 3.11 venv:
  backend\\.venv\\Scripts\\python.exe band_worker\\worker.py
"""

import asyncio
from collections import deque
import logging
import os
import sys
from typing import Any

from band import Agent, PlatformMessage
from band.agent import SimpleAdapter
from dotenv import load_dotenv
import httpx

load_dotenv()

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("pipelinemind.band_worker")


async def report_worker_status(
    client: httpx.AsyncClient,
    backend_url: str,
    *,
    status: str,
    agent_name: str | None = None,
    room_id: str | None = None,
    room_subscribed: bool = False,
    last_error: str | None = None,
) -> None:
    """Send non-secret Band worker status to FastAPI for dashboard observability."""
    try:
        await client.post(
            f"{backend_url.rstrip('/')}/api/band/status",
            json={
                "status": status,
                "agent_name": agent_name,
                "room_id": room_id,
                "room_subscribed": room_subscribed,
                "last_error": last_error,
            },
        )
    except Exception as exc:
        logger.debug("Could not report Band status to backend: %s", exc)


async def _resolve_reply_mentions(tools: Any, msg: PlatformMessage) -> list[str] | None:
    """Resolve at least one valid mention target required by Band's send_message API."""
    handles = list(tools.available_mention_handles() or [])
    if not handles and hasattr(tools, "get_participants"):
        try:
            await tools.get_participants()
            handles = list(tools.available_mention_handles() or [])
        except Exception:
            logger.debug("Failed to refresh room participants for mentions", exc_info=True)

    # Prefer the handle matching the human sender if available
    sender_id = getattr(msg, "sender_id", None)
    participants = getattr(tools, "participants", None) or []
    if sender_id and participants:
        for p in participants:
            if p.get("id") == sender_id and p.get("handle"):
                return [str(p["handle"])]

    if handles:
        return [str(handles[0])]
    if sender_id:
        return [str(sender_id)]
    return None


class PipelineMindBandAdapter(SimpleAdapter[list[dict[str, Any]]]):
    """Band SimpleAdapter forwarding room messages & corrections to FastAPI."""

    SUPPORTED_EMIT = frozenset()
    SUPPORTED_CAPABILITIES = frozenset()

    def __init__(
        self,
        backend_url: str,
        *,
        agent_id: str = "",
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        super().__init__(emit=())
        self.backend_url = backend_url.rstrip("/")
        self.agent_id = agent_id
        self._seen_message_ids: deque[str] = deque(maxlen=250)
        self._client = http_client or httpx.AsyncClient(timeout=35.0)
        if http_client is None:
            self.add_cleanup(self._client.aclose)

    async def on_started(self, agent_name: str, agent_description: str) -> None:
        self.agent_name = agent_name
        self.agent_description = agent_description
        logger.info("Band agent started: %s", agent_name)

    async def on_cleanup(self, room_id: str) -> None:
        logger.debug("Band room cleaned up: %s", room_id)

    async def on_message(
        self,
        msg: PlatformMessage,
        tools: Any,
        history: list[dict[str, Any]],
        participants_msg: str | None,
        contacts_msg: str | None,
        *,
        is_session_bootstrap: bool,
        room_id: str,
    ) -> None:
        sender_type = (getattr(msg, "sender_type", "user") or "user").lower()
        sender_id = getattr(msg, "sender_id", "") or ""
        msg_id = getattr(msg, "id", "") or ""
        content = (getattr(msg, "content", "") or "").strip()

        # Prevent agent self-message loops, empty payloads, and duplicate deliveries
        if (
            sender_type in {"agent", "system", "bot"}
            or (self.agent_id and sender_id == self.agent_id)
            or not content
            or (msg_id and msg_id in self._seen_message_ids)
        ):
            await tools.no_reply()
            return

        if msg_id:
            self._seen_message_ids.append(msg_id)

        sender_name = msg.sender_name or sender_id or "operator"
        mentions = await _resolve_reply_mentions(tools, msg)

        try:
            resp = await self._client.post(
                f"{self.backend_url}/api/band/messages",
                json={
                    "room_id": room_id,
                    "sender_type": "human",
                    "sender_name": sender_name,
                    "content": content,
                },
            )
            resp.raise_for_status()
            messages = resp.json()
        except Exception as exc:
            logger.exception("Backend /api/band/messages call failed for room %s", room_id)
            await report_worker_status(
                self._client,
                self.backend_url,
                status="ERROR",
                agent_name=self.agent_name or None,
                room_id=room_id,
                room_subscribed=True,
                last_error=f"Backend request error: {exc}",
            )
            await tools.send_message(
                f"PipelineMind backend error while processing your request: {type(exc).__name__}",
                mentions=mentions,
            )
            return

        agent_replies = [m["content"] for m in messages if m.get("sender_type") == "agent"]
        if not agent_replies:
            await tools.no_reply()
            return

        try:
            await tools.send_message("\n\n".join(agent_replies), mentions=mentions)
            await report_worker_status(
                self._client,
                self.backend_url,
                status="CONNECTED",
                agent_name=self.agent_name or "PipelineMind",
                room_id=room_id,
                room_subscribed=True,
                last_error=None,
            )
        except Exception as exc:
            logger.exception("Band send_message failed for room %s", room_id)
            await report_worker_status(
                self._client,
                self.backend_url,
                status="ERROR",
                agent_name=self.agent_name or None,
                room_id=room_id,
                room_subscribed=True,
                last_error=f"Band reply error: {exc}",
            )
            raise


async def run_band_worker() -> None:
    """Start the Band SDK runtime and listen for room events."""
    agent_id = os.getenv("BAND_AGENT_ID", "").strip()
    api_key = os.getenv("BAND_API_KEY", "").strip()
    room_id = os.getenv("BAND_ROOM_ID", "").strip() or None
    backend_url = os.getenv("PIPELINEMIND_BACKEND_URL", "http://127.0.0.1:8000").strip()
    ws_url = os.getenv("BAND_WS_URL") or None
    rest_url = os.getenv("BAND_REST_URL") or None

    async with httpx.AsyncClient(timeout=10.0) as status_client:
        if not agent_id or not api_key:
            msg = "BAND_AGENT_ID and BAND_API_KEY must be set in .env before running the Band worker."
            logger.error(msg)
            await report_worker_status(
                status_client, backend_url, status="ERROR", room_id=room_id, last_error=msg
            )
            sys.exit(1)

        await report_worker_status(status_client, backend_url, status="CONNECTING", room_id=room_id)
        adapter = PipelineMindBandAdapter(backend_url=backend_url, agent_id=agent_id)
        try:
            async with Agent.create(
                adapter=adapter,
                agent_id=agent_id,
                api_key=api_key,
                ws_url=ws_url,
                rest_url=rest_url,
            ) as agent:
                await asyncio.sleep(0.2)
                link = agent.runtime.link if agent.runtime else None
                subscribed = False
                if link and room_id:
                    subscribed = link.is_room_subscribed(room_id)
                    if not subscribed:
                        await link.subscribe_room(room_id)
                        subscribed = link.is_room_subscribed(room_id)

                await report_worker_status(
                    status_client,
                    backend_url,
                    status="CONNECTED" if (link and link.is_connected) else "CONNECTING",
                    agent_name=agent.agent_name or adapter.agent_name or "PipelineMind",
                    room_id=room_id,
                    room_subscribed=subscribed,
                )
                logger.info(
                    "Connected to Band platform (agent=%s, room=%s, subscribed=%s); listening...",
                    agent.agent_name,
                    room_id,
                    subscribed,
                )
                await agent.run_forever()
        except Exception as exc:
            logger.exception("Band worker fatal error")
            await report_worker_status(
                status_client,
                backend_url,
                status="ERROR",
                room_id=room_id,
                last_error=str(exc),
            )
            raise
        finally:
            await report_worker_status(
                status_client,
                backend_url,
                status="DISCONNECTED",
                agent_name=adapter.agent_name or None,
                room_id=room_id,
            )


if __name__ == "__main__":
    asyncio.run(run_band_worker())
