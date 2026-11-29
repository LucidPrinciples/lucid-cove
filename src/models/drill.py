"""One small live call through Model / Fallback / Local floor.

A fallback that is never run is not a fallback. This command exercises each
configured hop through the same client the app uses, prints one line per role,
and writes nothing. Safe on a live Cove at any hour.

    python3 -m src.models.drill [--timeout 60] [--gpu-free-gb N]
"""
from __future__ import annotations

import argparse
import asyncio
import re
import sys
import time
from dataclasses import dataclass

from src.models.cove_hops import (
    CoveSettings,
    load_cove_settings,
    model_string_of,
    registry_entry,
)

PROMPT = "Reply with the single word READY."
DEFAULT_TIMEOUT_S = 60.0
DEFAULT_NEED_GB = 8.0
ROLES = ("model", "fallback", "floor")

_URL_SIGNIN = re.compile(r"(https?://)[^/\s]+@")
_NOTES_GB = re.compile(
    r"(\d+(?:\.\d+)?)\s*(?:-\s*(\d+(?:\.\d+)?))?\s*GB",
    re.IGNORECASE,
)


def _mask(text: str) -> str:
    return _URL_SIGNIN.sub(r"\1", text or "")


def _get_client(model_id: str):
    from src.models.provider import get_model_client
    return get_model_client(model_id)


def _via(rid: str) -> str:
    row = registry_entry(rid) or {}
    provider = (row.get("provider") or "").strip()
    ms = (row.get("model_string") or rid).strip()
    if provider and ms:
        return f"{provider}/{ms}"
    return ms or "-"


def _provider(rid: str) -> str:
    row = registry_entry(rid) or {}
    return (row.get("provider") or "").strip()


def _notes(rid: str) -> str:
    row = registry_entry(rid) or {}
    return str(row.get("notes") or "")


def _tag_key(name: str) -> str:
    n = (name or "").strip()
    if n.endswith(":latest"):
        n = n[: -len(":latest")]
    return n


def _ollama_tags() -> list[dict]:
    """Installed Ollama tags: [{name, size_bytes}]. Empty on any error."""
    try:
        import httpx
        from src.env import env
        base = (env("OLLAMA_BASE_URL") or "http://host.docker.internal:11434").rstrip("/")
        with httpx.Client(timeout=4) as c:
            r = c.get(base + "/api/tags")
        if r.status_code != 200:
            return []
        out = []
        for m in r.json().get("models") or []:
            name = m.get("name") or m.get("model") or ""
            if name:
                out.append({"name": name, "size_bytes": m.get("size") or 0})
        return out
    except Exception:
        return []


def _ollama_ps() -> list[dict]:
    """Loaded Ollama models: [{name, size_vram_bytes}]. Empty on any error."""
    try:
        import httpx
        from src.env import env
        base = (env("OLLAMA_BASE_URL") or "http://host.docker.internal:11434").rstrip("/")
        with httpx.Client(timeout=4) as c:
            r = c.get(base + "/api/ps")
        if r.status_code != 200:
            return []
        out = []
        for m in r.json().get("models") or []:
            name = m.get("name") or m.get("model") or ""
            size = m.get("size_vram", m.get("size", 0)) or 0
            if name:
                out.append({"name": name, "size_vram_bytes": size})
        return out
    except Exception:
        return []


def _nvidia_query(field: str) -> float | None:
    try:
        import subprocess
        result = subprocess.run(
            ["nvidia-smi", f"--query-gpu={field}", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if result.returncode != 0:
            return None
        line = (result.stdout or "").strip().splitlines()
        if not line:
            return None
        raw = line[0].split(",")[0].strip()
        if not raw or raw in ("[N/A]", "N/A"):
            return None
        return round(float(raw) / 1024.0, 1)
    except Exception:
        return None


def _nvidia_free_gb() -> float | None:
    return _nvidia_query("memory.free")


def _nvidia_total_gb() -> float | None:
    return _nvidia_query("memory.total")


def _config_vram_gb() -> float | None:
    try:
        from src.models.machine_probe import gpu_from_config
        gpu = gpu_from_config() or {}
        mb = gpu.get("vram_mb")
        if mb:
            return round(float(mb) / 1024.0, 1)
    except Exception:
        return None
    return None


def _need_gb(rid: str) -> float:
    tag = _tag_key(model_string_of(rid) or rid)
    for m in _ollama_tags():
        if _tag_key(m.get("name") or "") == tag:
            size = m.get("size_bytes") or 0
            if size:
                return size / (1024.0 ** 3)
    notes = _notes(rid)
    match = _NOTES_GB.search(notes)
    if match:
        hi = match.group(2) or match.group(1)
        return float(hi)
    return DEFAULT_NEED_GB


def _measured_free_gb(loaded: list[dict]) -> float | None:
    free = _nvidia_free_gb()
    if free is not None:
        return free
    cap = _nvidia_total_gb()
    if cap is None:
        cap = _config_vram_gb()
    if cap is None:
        return None
    used = sum((m.get("size_vram_bytes") or 0) for m in loaded) / (1024.0 ** 3)
    return cap - used


def _other_work(loaded: list[dict], rid: str) -> bool:
    tag = _tag_key(model_string_of(rid) or rid)
    return any(_tag_key(m.get("name") or "") != tag for m in loaded)


def gpu_busy(rid: str, gpu_free_gb: float | None) -> bool:
    """True when a local hop should SKIPPED rather than load on a busy card."""
    if _provider(rid) != "ollama":
        return False
    need = _need_gb(rid)
    if gpu_free_gb is not None:
        return gpu_free_gb < need
    loaded = _ollama_ps()
    if not _other_work(loaded, rid):
        return False
    free = _measured_free_gb(loaded)
    return free is None or free < need


def _status_number(err: BaseException) -> int | None:
    for attr in ("status_code", "code"):
        v = getattr(err, attr, None)
        if isinstance(v, bool):
            continue
        if isinstance(v, int):
            return v
        if isinstance(v, str) and v.isdigit():
            return int(v)
    resp = getattr(err, "response", None)
    if resp is not None:
        v = getattr(resp, "status_code", None)
        if isinstance(v, int) and not isinstance(v, bool):
            return v
    return None


def _reason_from_err(err: BaseException) -> str:
    if isinstance(err, TimeoutError):
        return "TimeoutError"
    name = type(err).__name__
    status = _status_number(err)
    if status is not None:
        return f"{name}:{status}"
    return name


def _reply_text(resp) -> str:
    if resp is None:
        return ""
    content = getattr(resp, "content", None)
    if content is None:
        return ""
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts: list[str] = []
        for part in content:
            if isinstance(part, str):
                parts.append(part)
            elif isinstance(part, dict) and part.get("text"):
                parts.append(str(part["text"]))
            else:
                text = getattr(part, "text", None)
                if text:
                    parts.append(str(text))
        return "".join(parts).strip()
    return str(content).strip()


def _hop_line(role: str, rid: str, via: str, result: str, reason: str, ms: int) -> str:
    return _mask(
        f"HOP role={role} id={rid} via={via} result={result} reason={reason} ms={ms}"
    )


@dataclass
class _HopOutcome:
    result: str
    reason: str
    ms: int


async def _call_hop(rid: str, timeout: float) -> _HopOutcome:
    from langchain_core.messages import HumanMessage

    t0 = time.monotonic()
    try:
        client = _get_client(rid)
        resp = await asyncio.wait_for(
            client.ainvoke([HumanMessage(content=PROMPT)]),
            timeout=timeout,
        )
        ms = int((time.monotonic() - t0) * 1000)
        if not _reply_text(resp):
            return _HopOutcome("FAIL", "EmptyReply", ms)
        return _HopOutcome("OK", "-", ms)
    except TimeoutError as err:
        ms = int((time.monotonic() - t0) * 1000)
        return _HopOutcome("FAIL", _reason_from_err(err), ms)
    except Exception as err:
        ms = int((time.monotonic() - t0) * 1000)
        return _HopOutcome("FAIL", _reason_from_err(err), ms)


async def run_drill(
    settings: CoveSettings | None = None,
    timeout: float = DEFAULT_TIMEOUT_S,
    gpu_free_gb: float | None = None,
) -> tuple[list[str], int]:
    s = settings if settings is not None else load_cove_settings()
    lines: list[str] = []
    fails = 0
    seen: dict[str, _HopOutcome] = {}

    for role in ROLES:
        rid = getattr(s, role, None)
        if not rid:
            lines.append(_hop_line(role, "-", "-", "NOT_SET", "-", 0))
            if role == "model":
                fails += 1
            continue
        via = _via(rid)
        key = model_string_of(rid) or rid
        prior = seen.get(key)
        if prior is not None:
            lines.append(_hop_line(role, rid, via, prior.result, prior.reason, 0))
            if prior.result == "FAIL":
                fails += 1
            continue
        if gpu_busy(rid, gpu_free_gb):
            outcome = _HopOutcome("SKIPPED", "gpu_busy", 0)
            seen[key] = outcome
            lines.append(_hop_line(role, rid, via, outcome.result, outcome.reason, 0))
            continue
        outcome = await _call_hop(rid, timeout)
        seen[key] = outcome
        lines.append(_hop_line(role, rid, via, outcome.result, outcome.reason, outcome.ms))
        if outcome.result == "FAIL":
            fails += 1

    if fails:
        lines.append(f"DRILL_FAIL n={fails}")
    else:
        lines.append("DRILL_OK")
    return lines, fails


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python3 -m src.models.drill")
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT_S)
    parser.add_argument("--gpu-free-gb", type=float, default=None)
    args = parser.parse_args(argv)
    lines, fails = asyncio.run(
        run_drill(timeout=args.timeout, gpu_free_gb=args.gpu_free_gb)
    )
    for line in lines:
        print(line)
    return 0 if fails == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
