"""Dual-fail hops: background lands on the named floor; chat never creates it.

Three distinct Cove settings (Model, Fallback, Local floor). Model and Fallback
raise. A tuning call must complete on the floor and log that hop. A chat-kind
plan is Model only: the floor client is never constructed, and the caller gets
the plain line.
"""
from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from src.models.cove_hops import CoveSettings, chat_plain_line

THREE = CoveSettings(model="grok-4-5", fallback="gemini-flash", floor="qwen3-8b")
FLOOR_TEXT = "floor-ok"


class _RaiseClient:
    def __init__(self, err: BaseException):
        self._err = err

    async def ainvoke(self, messages):
        raise self._err


class _OkClient:
    def __init__(self, text: str):
        self._text = text

    async def ainvoke(self, messages):
        m = MagicMock()
        m.content = self._text
        m.usage_metadata = {}
        m.response_metadata = {}
        return m


def _install_three_hops(monkeypatch, created: list[str], *, floor_ok: bool = True):
    monkeypatch.setattr("src.models.cove_hops.load_cove_settings", lambda: THREE)

    async def _noop_metric(**kwargs):
        return None

    monkeypatch.setattr("src.models.provider._write_jw_metric", _noop_metric)

    def fake_client(model_id, temperature=0.7):
        created.append(model_id)
        if model_id in ("grok-4-5", "gemini-flash"):
            return _RaiseClient(ConnectionError("could not connect"))
        if model_id == "qwen3-8b":
            if not floor_ok:
                raise AssertionError("floor client must not be created on a chat call")
            return _OkClient(FLOOR_TEXT)
        raise AssertionError(f"unexpected model id {model_id!r}")

    monkeypatch.setattr("src.models.provider.get_model_client", fake_client)


@pytest.mark.asyncio
async def test_dual_fail_tuning_completes_on_named_floor(monkeypatch, capsys):
    from src.models.provider import invoke_with_fallback

    created: list[str] = []
    _install_three_hops(monkeypatch, created, floor_ok=True)

    result = await invoke_with_fallback(
        messages=[{"role": "user", "content": "ping"}],
        agent_id="stuart",
        operation_type="tuning",
        label="b12-tuning",
    )

    assert result == FLOOR_TEXT
    assert created == ["grok-4-5", "gemini-flash", "qwen3-8b"]
    out = capsys.readouterr().out
    assert "Completed via ollama/qwen3:8b" in out
    assert "30b" not in out.lower()


@pytest.mark.asyncio
async def test_dual_fail_chat_plain_line_never_creates_floor_client(monkeypatch):
    import src.models.provider as provider
    from src.models.router import plan_hops

    created: list[str] = []
    _install_three_hops(monkeypatch, created, floor_ok=False)

    plan = plan_hops(agent_id="stuart", operation_type="channel")
    assert plan.chain == ["grok-4-5"]
    assert plan.first_id == "grok-4-5"

    err = None
    try:
        client = provider.get_model_client(plan.first_id, temperature=0.7)
        await client.ainvoke([{"role": "user", "content": "ping"}])
    except Exception as e:
        err = e

    assert isinstance(err, ConnectionError)
    line = chat_plain_line(err)
    assert line == "The model did not answer (could not connect)."
    assert created == ["grok-4-5"]
    assert "gemini-flash" not in created
    assert "qwen3-8b" not in created
