"""Unit tests for the Band SDK SimpleAdapter worker bridge."""

from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from unittest.mock import AsyncMock, MagicMock

from band import PlatformMessage
import httpx
import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from band_worker.worker import PipelineMindBandAdapter, report_worker_status  # noqa: E402


def _make_tools(handles: list[str] | None = None, sender_id: str = "u1") -> AsyncMock:
    tools = AsyncMock()
    tools.available_mention_handles = MagicMock(return_value=handles if handles is not None else ["24pa1a05c9"])
    tools.participants = [{"id": sender_id, "handle": "24pa1a05c9", "name": "Sujitha"}]
    return tools


@pytest.mark.anyio
async def test_band_adapter_forwards_human_message_and_replies_with_mention() -> None:
    captured_requests: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/band/messages":
            captured_requests.append(json.loads(request.content.decode()))
            return httpx.Response(
                200,
                json=[
                    {"sender_type": "human", "content": "Investigate INC-001"},
                    {"sender_type": "agent", "content": "[INC-001] Recommended inspecting column mapping."},
                ],
            )
        return httpx.Response(200, json={"status": "CONNECTED"})

    mock_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    adapter = PipelineMindBandAdapter(
        "http://127.0.0.1:8000", agent_id="agent-123", http_client=mock_client
    )

    tools = _make_tools()
    msg = PlatformMessage(
        id="m1",
        room_id="room-1",
        content="Investigate INC-001",
        sender_id="u1",
        sender_type="user",
        sender_name="Sujitha",
        message_type="text",
        metadata={},
        created_at=datetime.now(timezone.utc),
    )

    await adapter.on_message(
        msg,
        tools,
        [],
        None,
        None,
        is_session_bootstrap=False,
        room_id="room-1",
    )

    # Duplicate delivery of same msg id must be ignored to prevent replay loops
    await adapter.on_message(
        msg,
        tools,
        [],
        None,
        None,
        is_session_bootstrap=False,
        room_id="room-1",
    )

    assert len(captured_requests) == 1
    assert captured_requests[0]["room_id"] == "room-1"
    assert captured_requests[0]["sender_name"] == "Sujitha"
    tools.send_message.assert_awaited_once_with(
        "[INC-001] Recommended inspecting column mapping.",
        mentions=["24pa1a05c9"],
    )
    tools.no_reply.assert_awaited_once()
    await mock_client.aclose()


@pytest.mark.anyio
async def test_band_adapter_ignores_agent_and_self_messages() -> None:
    mock_client = httpx.AsyncClient(transport=httpx.MockTransport(lambda _r: httpx.Response(500)))
    adapter = PipelineMindBandAdapter(
        "http://127.0.0.1:8000", agent_id="agent-123", http_client=mock_client
    )

    tools = _make_tools()
    msg_agent = PlatformMessage(
        id="m2",
        room_id="room-1",
        content="Agent echo",
        sender_id="a1",
        sender_type="agent",
        sender_name="PipelineMind Agent",
        message_type="text",
        metadata={},
        created_at=datetime.now(timezone.utc),
    )
    msg_self_id = PlatformMessage(
        id="m3",
        room_id="room-1",
        content="Self sender id echo",
        sender_id="agent-123",
        sender_type="user",
        sender_name="PipelineMind",
        message_type="text",
        metadata={},
        created_at=datetime.now(timezone.utc),
    )

    await adapter.on_message(
        msg_agent, tools, [], None, None, is_session_bootstrap=False, room_id="room-1"
    )
    await adapter.on_message(
        msg_self_id, tools, [], None, None, is_session_bootstrap=False, room_id="room-1"
    )

    assert tools.no_reply.await_count == 2
    tools.send_message.assert_not_awaited()
    await mock_client.aclose()


@pytest.mark.anyio
async def test_band_adapter_handles_backend_error_with_mentions() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/band/messages":
            return httpx.Response(500, text="Internal error")
        return httpx.Response(200, json={"status": "ERROR"})

    mock_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    adapter = PipelineMindBandAdapter(
        "http://127.0.0.1:8000", agent_id="agent-123", http_client=mock_client
    )
    tools = _make_tools()
    msg = PlatformMessage(
        id="m4",
        room_id="room-1",
        content="Investigate INC-001",
        sender_id="u1",
        sender_type="user",
        sender_name="Sujitha",
        message_type="text",
        metadata={},
        created_at=datetime.now(timezone.utc),
    )

    await adapter.on_message(
        msg, tools, [], None, None, is_session_bootstrap=False, room_id="room-1"
    )
    tools.send_message.assert_awaited_once()
    assert tools.send_message.call_args.kwargs["mentions"] == ["24pa1a05c9"]
    await mock_client.aclose()


@pytest.mark.anyio
async def test_report_worker_status_posts_payload() -> None:
    seen: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content.decode()))
        return httpx.Response(200, json={"status": "CONNECTED"})

    mock_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    await report_worker_status(
        mock_client,
        "http://127.0.0.1:8000",
        status="CONNECTED",
        agent_name="PipelineMind",
        room_id="room-1",
        room_subscribed=True,
    )
    assert seen == [
        {
            "status": "CONNECTED",
            "agent_name": "PipelineMind",
            "room_id": "room-1",
            "room_subscribed": True,
            "last_error": None,
        }
    ]
    await mock_client.aclose()
