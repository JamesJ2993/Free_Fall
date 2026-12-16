"""Run the agent against the real Anthropic SDK with a fake HTTP server.

Checks that our request is accepted by the SDK, that toolset blocks parse,
and that what we send back (results, echoed assistant content) serializes
correctly. No network, no API key, no cost.
"""

import json
import threading

import pytest

anthropic = pytest.importorskip("anthropic")
httpx = pytest.importorskip("httpx2")

from freefall.agent import Agent, Hooks  # noqa: E402
from freefall.config import defaults  # noqa: E402
from test_agent import IMG, FakeExecutor, FakeScreen  # noqa: E402


def message(content, stop):
    return {
        "id": "msg_1", "type": "message", "role": "assistant", "model": "claude-opus-5-5",
        "content": content, "stop_reason": stop, "stop_sequence": None,
        "usage": {"input_tokens": 12, "output_tokens": 7},
    }


def test_round_trip_through_real_sdk():
    replies = [
        message([
            {"type": "thinking", "thinking": "Opening Notepad", "signature": "sig1"},
            {"type": "tool_use", "id": "toolu_1", "name": "key", "toolset_name": "computer",
             "input": {"text": "super"}, "caller": {"type": "direct"}},
            {"type": "tool_use", "id": "toolu_2", "name": "type", "toolset_name": "computer",
             "input": {"text": "notepad\n"}, "caller": {"type": "direct"}},
        ], "tool_use"),
        message([{"type": "text", "text": "Notepad is open."}], "end_turn"),
    ]
    bodies = []

    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        assert request.url.path == "/v1/messages"
        assert "server-side-fallback-2026-07-01" in request.headers["anthropic-beta"]
        return httpx.Response(200, json=replies[len(bodies) - 1])

    client = anthropic.Anthropic(api_key="test", http_client=httpx.Client(transport=httpx.MockTransport(handler)))

    class H(Hooks):
        said = []

        def say(self, text):
            self.said.append(text)

    ex = FakeExecutor()
    agent = Agent(defaults(), FakeScreen(), ex, H(), threading.Event(), client=client)
    agent.run_task("open notepad")

    assert ex.ran == [("key", {"text": "super"}), ("type", {"text": "notepad\n"})]
    assert H.said == ["Notepad is open."]

    first = bodies[0]
    assert first["tools"][0] == {"type": "computer_toolset_20260801"}
    assert first["fallbacks"] == "default"
    assert first["output_config"] == {"effort": "medium"}
    assert first["messages"][0]["content"][0]["text"] == "open notepad"

    second = bodies[1]["messages"]
    echoed = second[1]["content"]
    assert echoed[0]["type"] == "thinking" and echoed[0]["signature"] == "sig1"
    assert echoed[1]["toolset_name"] == "computer" and echoed[1]["name"] == "key"
    results = second[2]["content"]
    assert [r["tool_use_id"] for r in results] == ["toolu_1", "toolu_2"]
    assert all(r["toolset_name"] == "computer" for r in results)
    assert results[1]["content"][1] == IMG
