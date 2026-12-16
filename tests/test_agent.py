"""Agent-loop tests with a fake Claude client, screen and executor."""

import threading
from types import SimpleNamespace as NS

import pytest

from freefall.actions import Stopped
from freefall.agent import NOT_EXECUTED, STOPPED, Agent, Hooks
from freefall.config import defaults

IMG = {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "x"}}


def tool(name, inp, id_, toolset="computer"):
    return NS(type="tool_use", id=id_, name=name, input=inp, toolset_name=toolset)


def reply(*content, stop="tool_use"):
    return NS(content=list(content), stop_reason=stop, usage=NS(input_tokens=10, output_tokens=5))


class FakeClient:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []
        self.beta = NS(messages=NS(create=self.create))

    def create(self, **kwargs):
        # Snapshot the messages, since the agent keeps appending to the list.
        self.calls.append({**kwargs, "messages": [dict(m) for m in kwargs["messages"]]})
        return self.responses.pop(0)


class FakeScreen:
    def screenshot_block(self):
        return IMG


class FakeExecutor:
    def __init__(self, fail_on=None, stop_on=None):
        self.ran = []
        self.fail_on = fail_on
        self.stop_on = stop_on

    def run(self, name, inp):
        if name == self.stop_on:
            raise Stopped()
        if name == self.fail_on:
            raise ValueError("boom")
        self.ran.append((name, inp))
        return [IMG] if name == "screenshot" else "OK"


class RecHooks(Hooks):
    def __init__(self, approve=True):
        self.said, self.statuses, self.asked = [], [], []
        self.approve = approve

    def say(self, text):
        self.said.append(text)

    def status(self, text):
        self.statuses.append(text)

    def confirm(self, action):
        self.asked.append(action)
        return self.approve


def make(responses, executor=None, hooks=None, cfg=None):
    cfg = cfg or defaults()
    client = FakeClient(responses)
    agent = Agent(cfg, FakeScreen(), executor or FakeExecutor(), hooks or RecHooks(), threading.Event(), client=client)
    return agent, client


def test_happy_path_batch_then_answer():
    agent, client = make([
        reply(tool("left_click", {"coordinate": [10, 20]}, "t1"), tool("type", {"text": "hi"}, "t2")),
        reply(NS(type="text", text="All done."), stop="end_turn"),
    ])
    agent.run_task("say hi")
    # First request: instruction text first, then a screenshot.
    first_user = client.calls[0]["messages"][0]["content"]
    assert first_user[0] == {"type": "text", "text": "say hi"} and first_user[1] == IMG
    results = agent.messages[2]["content"]
    assert [r["tool_use_id"] for r in results] == ["t1", "t2"]
    assert all(r["toolset_name"] == "computer" for r in results)
    assert results[0]["content"] == "OK"
    # The batch ended with an action, so a fresh screenshot rides on the last result.
    assert results[1]["content"] == [{"type": "text", "text": "OK"}, IMG]
    assert agent.hooks.said == ["All done."]


def test_failure_skips_rest_of_batch():
    agent, _ = make([
        reply(tool("left_click", {}, "a"), tool("type", {"text": "x"}, "b")),
        reply(NS(type="text", text="ok"), stop="end_turn"),
    ], executor=FakeExecutor(fail_on="left_click"))
    agent.run_task("go")
    results = agent.messages[2]["content"]
    assert results[0]["is_error"] and "boom" in results[0]["content"]
    assert results[1] == {"type": "tool_result", "tool_use_id": "b", "toolset_name": "computer",
                          "content": NOT_EXECUTED, "is_error": True}


def test_stop_answers_every_call_and_ends_task():
    agent, client = make([
        reply(tool("left_click", {}, "a"), tool("type", {"text": "x"}, "b")),
    ], executor=FakeExecutor(stop_on="left_click"))
    agent.run_task("go")
    results = agent.messages[-1]["content"]
    assert [r["content"] for r in results] == [STOPPED, STOPPED]
    assert len(client.calls) == 1


def test_confirmation_tool_round_trip():
    agent, _ = make([
        reply(tool("request_confirmation", {"action": "send the email"}, "c1", toolset=None)),
        reply(NS(type="text", text="Sent."), stop="end_turn"),
    ], hooks=RecHooks(approve=False))
    agent.run_task("send it")
    res = agent.messages[2]["content"][0]
    assert res == {"type": "tool_result", "tool_use_id": "c1", "content": "denied"}
    assert agent.hooks.asked == ["send the email"]


def test_steering_message_added_after_results():
    agent, client = make([
        reply(tool("screenshot", {}, "s1")),
        reply(NS(type="text", text="ok"), stop="end_turn"),
    ])
    agent.submit("actually use Firefox")
    agent.run_task("open a browser")
    content = client.calls[1]["messages"][2]["content"]
    assert content[0]["tool_use_id"] == "s1"
    assert content[-1] == {"type": "text", "text": "The user just said: actually use Firefox"}


def test_new_task_merges_into_trailing_user_message():
    agent, _ = make([reply(tool("left_click", {}, "a"))], executor=FakeExecutor(stop_on="left_click"))
    agent.run_task("go")
    agent.add_user([{"type": "text", "text": "next"}])
    assert agent.messages[-1]["role"] == "user"
    assert agent.messages[-1]["content"][-1]["text"] == "next"
    roles = [m["role"] for m in agent.messages]
    assert all(a != b for a, b in zip(roles, roles[1:]))


def test_refusal_is_spoken():
    agent, _ = make([reply(stop="refusal")])
    agent.run_task("something")
    assert agent.hooks.said == ["I can't help with that one."]


def test_request_shape():
    agent, _ = make([])
    kw = agent.request_kwargs()
    assert kw["model"] == "claude-opus-5-5"
    assert kw["tools"][0] == {"type": "computer_toolset_20260801"}
    assert kw["tools"][1]["name"] == "request_confirmation"
    assert kw["fallbacks"] == "default"
    assert "server-side-fallback-2026-07-01" in kw["betas"]
    assert kw["thinking"] == {"type": "adaptive", "display": "updates"}
    assert "speed" not in kw and "temperature" not in kw


def test_confirmations_off_removes_tool():
    cfg = defaults()
    cfg["safety"]["confirm_risky_actions"] = False
    cfg["claude"]["fast_mode"] = True
    agent, _ = make([], cfg=cfg)
    kw = agent.request_kwargs()
    assert len(kw["tools"]) == 1 and kw["speed"] == "fast"
