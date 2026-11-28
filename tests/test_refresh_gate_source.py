"""Source checks for the Home refresh gate (in-flight finally + call sites)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GATE = (ROOT / "src/dashboard/static/js/refresh-gate.js").read_text()
HOME = (ROOT / "src/dashboard/static/js/home.js").read_text()
CORE = (ROOT / "src/dashboard/static/js/core.js").read_text()
MSG = (ROOT / "src/dashboard/static/js/messaging.js").read_text()
KB = (ROOT / "src/dashboard/static/js/knowledge.js").read_text()
INDEX = (ROOT / "src/dashboard/static/index.html").read_text()
KB_HTML = (ROOT / "src/dashboard/static/knowledge.html").read_text()


def test_gate_clears_inflight_in_finally():
    run_idx = GATE.index("async function run(")
    chunk = GATE[run_idx:run_idx + 600]
    assert "inflight[name] = true" in chunk
    assert "finally" in chunk
    assert "inflight[name] = false" in chunk
    finally_at = chunk.index("finally")
    clear_at = chunk.index("inflight[name] = false")
    assert clear_at > finally_at


def test_four_polls_use_the_gate():
    assert "lpRefresh.run('home-approvals'" in HOME
    assert "lpRefresh.run('header-status'" in CORE
    assert "lpRefresh.run('chat-status'" in MSG
    assert "lpRefresh.run('kb-session'" in KB
    assert "window.lpRefresh.fetch" in KB
    assert "const res = await fetch(path," in KB


def test_gate_script_is_on_mc_and_knowledge_pages():
    assert "refresh-gate.js" in INDEX
    assert "refresh-gate.js" in KB_HTML


def test_chat_retry_status_shows_seconds():
    assert "sending again in" in MSG


def test_home_skip_is_reject_or_429_or_5xx_not_any_non_ok():
    assert "r.status === 429" in HOME
    assert "r.status >= 500" in HOME
    assert "r.ok ? r.json() : { alerts: [] }" in HOME
    assert "throw new Error('home fetch failed')" not in HOME


def test_header_keeps_main_status_fallback():
    assert "tables don't exist on Operator/shared tier" in CORE
    body = CORE[CORE.index("async function _pollStatusBody"): CORE.index("async function _pollStatusBody") + 1800]
    assert "keep the last header paint" in body
    assert "Still get LT daily tuning for the header freq badge" in body
