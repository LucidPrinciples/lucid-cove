"""Stand-in clients for python3 -m src.models.drill. No live model, no GPU."""
from __future__ import annotations

import asyncio

from src.models.cove_hops import CoveSettings
from src.models import drill as d

THREE = CoveSettings(model="grok-4-5", fallback="gemini-flash", floor="qwen3-8b")
STANDIN_KEY = "sk-standin-secret-key-do-not-print"


class _FakeClient:
    def __init__(self, text="READY", err=None, hang=False):
        self.text = text
        self.err = err
        self.hang = hang
        self.calls = 0

    async def ainvoke(self, messages):
        self.calls += 1
        if self.hang:
            await asyncio.sleep(30)
        if self.err is not None:
            raise self.err
        return type("R", (), {"content": self.text})()


def _clients(monkeypatch, mapping: dict[str, _FakeClient]):
    calls: list[str] = []

    def fake_get(model_id: str):
        calls.append(model_id)
        if model_id not in mapping:
            raise AssertionError(f"unexpected client id {model_id}")
        return mapping[model_id]

    monkeypatch.setattr(d, "_get_client", fake_get)
    return calls


def _quiet_gpu(monkeypatch):
    monkeypatch.setattr(d, "_ollama_tags", lambda: [])
    monkeypatch.setattr(d, "_ollama_ps", lambda: [])
    monkeypatch.setattr(d, "_nvidia_free_gb", lambda: None)
    monkeypatch.setattr(d, "_nvidia_total_gb", lambda: None)
    monkeypatch.setattr(d, "_config_vram_gb", lambda: None)


def _run(settings=THREE, timeout=5.0, gpu_free_gb=None):
    return asyncio.run(d.run_drill(settings=settings, timeout=timeout, gpu_free_gb=gpu_free_gb))


def test_all_three_ok(monkeypatch):
    _quiet_gpu(monkeypatch)
    mapping = {
        "grok-4-5": _FakeClient(),
        "gemini-flash": _FakeClient(),
        "qwen3-8b": _FakeClient(),
    }
    calls = _clients(monkeypatch, mapping)
    lines, fails = _run()
    assert fails == 0
    assert lines[-1] == "DRILL_OK"
    assert len(calls) == 3
    roles = [ln.split()[1] for ln in lines[:-1]]
    assert roles == ["role=model", "role=fallback", "role=floor"]
    for ln in lines[:-1]:
        assert "result=OK" in ln
        assert "reason=-" in ln


def test_fallback_raises(monkeypatch):
    _quiet_gpu(monkeypatch)

    class APIStatusError(Exception):
        status_code = 402

    mapping = {
        "grok-4-5": _FakeClient(),
        "gemini-flash": _FakeClient(err=APIStatusError("prepaid empty " + STANDIN_KEY)),
        "qwen3-8b": _FakeClient(),
    }
    _clients(monkeypatch, mapping)
    lines, fails = _run()
    assert fails == 1
    assert lines[-1] == "DRILL_FAIL n=1"
    fb = lines[1]
    assert "role=fallback" in fb
    assert "result=FAIL" in fb
    assert "reason=APIStatusError:402" in fb
    assert "result=OK" in lines[0]
    assert "result=OK" in lines[2]


def test_model_times_out(monkeypatch):
    _quiet_gpu(monkeypatch)
    mapping = {
        "grok-4-5": _FakeClient(hang=True),
        "gemini-flash": _FakeClient(),
        "qwen3-8b": _FakeClient(),
    }
    _clients(monkeypatch, mapping)
    lines, fails = _run(timeout=0.05)
    assert fails == 1
    assert "role=model" in lines[0]
    assert "result=FAIL" in lines[0]
    assert "reason=TimeoutError" in lines[0]
    assert "result=OK" in lines[1]
    assert "result=OK" in lines[2]
    assert lines[-1] == "DRILL_FAIL n=1"


def test_fallback_and_floor_same_model_one_call(monkeypatch):
    _quiet_gpu(monkeypatch)
    shared = _FakeClient()
    mapping = {
        "grok-4-5": _FakeClient(),
        "qwen3-8b": shared,
    }
    calls = _clients(monkeypatch, mapping)
    settings = CoveSettings(model="grok-4-5", fallback="qwen3-8b", floor="qwen3-8b")
    lines, fails = _run(settings=settings)
    assert fails == 0
    assert calls == ["grok-4-5", "qwen3-8b"]
    assert "role=fallback" in lines[1] and "result=OK" in lines[1]
    assert "role=floor" in lines[2] and "result=OK" in lines[2]
    assert " ms=0" in lines[2]


def test_nothing_set_is_fail_because_model_missing(monkeypatch):
    _quiet_gpu(monkeypatch)
    _clients(monkeypatch, {})
    lines, fails = _run(settings=CoveSettings(model=None, fallback=None, floor=None))
    assert fails == 1
    assert lines[-1] == "DRILL_FAIL n=1"
    for ln in lines[:-1]:
        assert "result=NOT_SET" in ln
        assert "id=-" in ln


def test_output_never_contains_standin_key(monkeypatch):
    _quiet_gpu(monkeypatch)

    class Boom(Exception):
        status_code = 401

    mapping = {
        "grok-4-5": _FakeClient(err=Boom("Authorization: Bearer " + STANDIN_KEY)),
        "gemini-flash": _FakeClient(),
        "qwen3-8b": _FakeClient(),
    }
    _clients(monkeypatch, mapping)
    lines, fails = _run()
    blob = "\n".join(lines)
    assert STANDIN_KEY not in blob
    assert "Bearer" not in blob
    assert fails == 1
    assert "reason=Boom:401" in lines[0]


def test_gpu_busy_skips_floor_when_other_work_holds_card(monkeypatch):
    monkeypatch.setattr(d, "_ollama_tags", lambda: [
        {"name": "qwen3:8b", "size_bytes": 6 * 1024 ** 3},
    ])
    monkeypatch.setattr(d, "_ollama_ps", lambda: [
        {"name": "whisper:large", "size_vram_bytes": 4 * 1024 ** 3},
    ])
    monkeypatch.setattr(d, "_nvidia_free_gb", lambda: 1.0)
    monkeypatch.setattr(d, "_nvidia_total_gb", lambda: 24.0)
    monkeypatch.setattr(d, "_config_vram_gb", lambda: 24.0)
    mapping = {
        "grok-4-5": _FakeClient(),
        "gemini-flash": _FakeClient(),
        "qwen3-8b": _FakeClient(),
    }
    calls = _clients(monkeypatch, mapping)
    lines, fails = _run()
    assert fails == 0
    assert "qwen3-8b" not in calls
    assert "result=SKIPPED" in lines[2]
    assert "reason=gpu_busy" in lines[2]
    assert lines[-1] == "DRILL_OK"


def test_idle_gpu_without_nvidia_still_calls(monkeypatch):
    monkeypatch.setattr(d, "_ollama_tags", lambda: [])
    monkeypatch.setattr(d, "_ollama_ps", lambda: [])
    monkeypatch.setattr(d, "_nvidia_free_gb", lambda: None)
    monkeypatch.setattr(d, "_nvidia_total_gb", lambda: None)
    monkeypatch.setattr(d, "_config_vram_gb", lambda: None)
    mapping = {
        "grok-4-5": _FakeClient(),
        "gemini-flash": _FakeClient(),
        "qwen3-8b": _FakeClient(),
    }
    calls = _clients(monkeypatch, mapping)
    lines, fails = _run()
    assert fails == 0
    assert "qwen3-8b" in calls
    assert "result=OK" in lines[2]


def test_gpu_free_gb_flag_skips_below_need_calls_above(monkeypatch):
    monkeypatch.setattr(d, "_ollama_tags", lambda: [
        {"name": "qwen3:8b", "size_bytes": 6 * 1024 ** 3},
    ])
    monkeypatch.setattr(d, "_ollama_ps", lambda: [])
    monkeypatch.setattr(d, "_nvidia_free_gb", lambda: None)
    monkeypatch.setattr(d, "_nvidia_total_gb", lambda: None)
    monkeypatch.setattr(d, "_config_vram_gb", lambda: None)
    floor = _FakeClient()
    mapping = {
        "grok-4-5": _FakeClient(),
        "gemini-flash": _FakeClient(),
        "qwen3-8b": floor,
    }
    calls = _clients(monkeypatch, mapping)
    lines, fails = _run(gpu_free_gb=2.0)
    assert fails == 0
    assert "qwen3-8b" not in calls
    assert "reason=gpu_busy" in lines[2]
    assert floor.calls == 0

    floor2 = _FakeClient()
    mapping["qwen3-8b"] = floor2
    calls2 = _clients(monkeypatch, mapping)
    lines2, fails2 = _run(gpu_free_gb=10.0)
    assert fails2 == 0
    assert "qwen3-8b" in calls2
    assert "result=OK" in lines2[2]
    assert floor2.calls == 1


def test_empty_reply_is_fail(monkeypatch):
    _quiet_gpu(monkeypatch)
    mapping = {
        "grok-4-5": _FakeClient(text="   "),
        "gemini-flash": _FakeClient(),
        "qwen3-8b": _FakeClient(),
    }
    _clients(monkeypatch, mapping)
    lines, fails = _run()
    assert fails == 1
    assert "reason=EmptyReply" in lines[0]
    assert "result=FAIL" in lines[0]
