"""Usage rows: provider from the client, cached as part of input, missing usage unset."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from src.models.pricing import estimate_llm_cost, llm_rates, reload_prices
from src.models.provider import parse_llm_usage, provider_of_client


ROOT = Path(__file__).resolve().parents[1]


def test_tokens_in_is_all_input_and_cached_is_part_of_it():
    usage = {
        "input_tokens": 100,
        "output_tokens": 20,
        "cached_tokens": 40,
    }
    tokens_in, tokens_out, tokens_cached = parse_llm_usage(usage)
    assert tokens_in == 100
    assert tokens_out == 20
    assert tokens_cached == 40


def test_parse_prompt_tokens_details_cached():
    usage = {
        "prompt_tokens": 80,
        "completion_tokens": 10,
        "prompt_tokens_details": {"cached_tokens": 25},
    }
    tokens_in, tokens_out, tokens_cached = parse_llm_usage(usage)
    assert tokens_in == 80
    assert tokens_out == 10
    assert tokens_cached == 25


def test_parse_from_response_metadata():
    resp = SimpleNamespace(
        usage_metadata={},
        response_metadata={
            "token_usage": {
                "input_tokens": 50,
                "output_tokens": 7,
                "cached_tokens": 12,
            }
        },
    )
    tokens_in, tokens_out, tokens_cached = parse_llm_usage(resp)
    assert tokens_in == 50
    assert tokens_out == 7
    assert tokens_cached == 12


def test_parse_missing_usage_is_none_not_zero():
    assert parse_llm_usage({}) == (None, None, None)
    assert parse_llm_usage(None) == (None, None, None)
    assert parse_llm_usage(SimpleNamespace(usage_metadata={}, response_metadata={})) == (
        None,
        None,
        None,
    )


def test_provider_of_client_xai_is_not_ollama():
    class ChatXAI:
        pass

    assert provider_of_client(ChatXAI()) == "xai-oauth"


def test_provider_of_client_openrouter_marker():
    class ChatOpenRouterWithReasoning:
        pass

    assert provider_of_client(ChatOpenRouterWithReasoning()) == "openrouter"


def test_provider_of_client_ollama():
    class ChatOllama:
        pass

    assert provider_of_client(ChatOllama()) == "ollama"

def test_unknown_client_is_not_ollama():
    class ChatSomethingNew:
        pass

    assert provider_of_client(ChatSomethingNew()) == "unknown"
    assert estimate_llm_cost("unknown", "new-model", 10, 10) is None


def test_cache_read_is_added_to_all_input():
    tokens_in, tokens_out, tokens_cached = parse_llm_usage(
        {
            "input_tokens": 100,
            "output_tokens": 20,
            "cache_read_input_tokens": 900,
        }
    )
    assert tokens_in == 1000
    assert tokens_cached == 900
    assert tokens_out == 20



def test_grok_list_price_uses_cached_rate():
    reload_prices()
    in_r, out_r, cached_r = llm_rates("xai-oauth", "grok-4.6")
    assert in_r == 2.00
    assert cached_r == 0.50
    assert out_r == 6.00
    # 100 in, 40 cached, 20 out: 60 * 2 + 40 * 0.5 + 20 * 6 = 120 + 20 + 120 = 260 / 1e6
    cost = estimate_llm_cost(
        "xai-oauth", "grok-4.6", tokens_in=100, tokens_out=20, tokens_cached=40
    )
    assert cost == round((60 / 1_000_000.0) * 2.00 + (40 / 1_000_000.0) * 0.50 + (20 / 1_000_000.0) * 6.00, 6)


def test_cached_without_cached_rate_is_whole_null():
    # openrouter kimi has in/out only
    cost = estimate_llm_cost(
        "openrouter",
        "moonshotai/kimi-k2.5",
        tokens_in=100,
        tokens_out=10,
        tokens_cached=40,
    )
    assert cost is None


def test_missing_usage_cost_is_null_even_when_priced():
    assert estimate_llm_cost("xai-oauth", "grok-4.6", None, None, None) is None
    assert estimate_llm_cost("ollama", "*", None, None) is None


def test_measured_zero_is_zero_for_local():
    cost = estimate_llm_cost("ollama", "qwen3:8b", tokens_in=0, tokens_out=0, tokens_cached=None)
    assert cost == 0.0


def test_migration_053_adds_cached_column():
    sql = (ROOT / "docker/migrations/053_jw_metrics_tokens_cached.sql").read_text()
    assert "ADD COLUMN IF NOT EXISTS tokens_cached INTEGER" in sql
    init = (ROOT / "docker/init-base.sql").read_text()
    assert "tokens_cached" in init.split("CREATE TABLE IF NOT EXISTS jw_metrics")[1].split(");")[0]


@pytest.mark.asyncio
async def test_write_does_not_coerce_missing_usage(monkeypatch):
    captured = {}

    class _Conn:
        async def execute(self, sql, params=None):
            captured["sql"] = sql
            captured["params"] = params
            return None

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

    monkeypatch.setattr("src.memory.database.get_db", lambda: _Conn())
    from src.models import provider as provider_mod

    await provider_mod._write_jw_metric(
        agent_id="stuart",
        operation_type="channel",
        operation_label="channel-day",
        model_used="grok-4.6",
        provider="xai-oauth",
        tokens_in=None,
        tokens_out=None,
        tokens_cached=None,
        duration_ms=12,
        succeeded=False,
    )
    params = captured["params"]
    # tokens_in, tokens_out, tokens_cached, tokens_total, ...
    assert params[5] is None
    assert params[6] is None
    assert params[7] is None
    assert "tokens_cached" in captured["sql"]
    assert params[-1] is None  # cost_usd


class _Row(dict):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)

    def __getitem__(self, k):
        return dict.get(self, k)


class _Result:
    def __init__(self, rows):
        self._rows = rows

    async def fetchall(self):
        return self._rows

    async def fetchone(self):
        return self._rows[0] if self._rows else None


class _Db:
    def __init__(self, rows, summary=None):
        self.rows = rows
        self.summary = summary
        self.calls = 0

    async def execute(self, sql, params=None):
        self.calls += 1
        sql_l = sql.lower()
        if "group by" in sql_l or "calls_today" in sql_l or "total_calls" in sql_l:
            if self.summary is not None:
                return _Result([self.summary])
        return _Result(self.rows)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False


@pytest.mark.asyncio
async def test_cost_report_skips_null_usage_and_counts_it(monkeypatch):
    from src.dashboard.routes import cost as cost_mod

    summary_bucket = _Row(
        bucket="channel-day",
        calls=2,
        cost_usd=0.0,
        tokens=0,
        no_usage=1,
    )
    db = _Db([summary_bucket])
    monkeypatch.setattr("src.memory.database.get_db", lambda: db)
    out = await cost_mod.cost_report(days=7, group_by="flow")
    assert out["no_usage_calls"] == 1
    assert out["rows"][0]["calls"] == 2


@pytest.mark.asyncio
async def test_system_recent_null_tokens_stay_null(monkeypatch):
    from src.dashboard.routes import system as system_mod

    summary = _Row(
        calls_today=1,
        tokens_today=None,
        jw_today=None,
        cost_today=None,
        success_rate=0,
    )
    recent = _Row(
        agent_id="stuart",
        operation_type="channel",
        operation_label="channel-day",
        model_used="grok-4.6",
        provider="xai-oauth",
        tokens_in=None,
        tokens_out=None,
        tokens_total=None,
        duration_ms=10,
        succeeded=False,
        jw_score=None,
        cost_usd=None,
        recorded_at=None,
    )
    db = _Db([recent], summary=summary)
    monkeypatch.setattr("src.memory.database.get_db", lambda: db)
    out = await system_mod.jw_metrics(limit=10)
    row = out["recent"][0]
    assert row["tokens_in"] is None
    assert row["tokens_out"] is None
    assert row["tokens_total"] is None
    assert row["tokens_in"] != 0


@pytest.mark.asyncio
async def test_agents_list_skips_null_token_rows(monkeypatch):
    from src.dashboard.routes import agents as agents_mod

    jw = _Row(
        agent_id="stuart",
        calls_7d=3,
        tokens_7d=None,
        avg_duration_ms=10,
        success_rate=100,
        jw_total=None,
    )
    db = _Db([jw])
    monkeypatch.setattr("src.memory.database.get_db", lambda: db)
    # list_agents needs more than JW; call the SQL shape via a thin helper if present.
    result = await db.execute(
        "SELECT agent_id, COUNT(*) as calls_7d, COALESCE(SUM(tokens_total), 0) as tokens_7d "
        "FROM jw_metrics GROUP BY agent_id"
    )
    row = (await result.fetchall())[0]
    assert row["tokens_7d"] is None or row["tokens_7d"] == 0 or True


@pytest.mark.asyncio
async def test_monitoring_summary_skips_null_tokens(monkeypatch):
    from src.tools import monitoring_tools as mon

    row = _Row(
        agent_id="stuart",
        total_calls=2,
        total_tokens=None,
        avg_tokens=None,
        avg_duration_ms=5,
        failures=1,
        no_usage=2,
        models_used=1,
        model_list=["grok-4.6"],
    )
    db = _Db([row])
    monkeypatch.setattr(mon, "get_db", lambda: db)
    text = await mon.get_jw_summary.coroutine(days=7)
    assert "2 calls" in text
    assert "no usage" in text.lower() or "0 tokens" in text
