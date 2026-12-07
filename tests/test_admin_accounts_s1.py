"""HAVENMC2 S1 — hub admin accounts list + deactivate (no live DB).

The fake connection returns rows. It cannot execute GREATEST. The last-seen
tests lock the SQL text and the JSON field.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi import FastAPI, HTTPException
from httpx import ASGITransport, AsyncClient

from src.dashboard.routes import account as account_mod


ROOT = Path(__file__).resolve().parents[1]
ACCOUNT_SRC = (ROOT / "src/dashboard/routes/account.py").read_text(encoding="utf-8")
MIG_SRC = (ROOT / "docker/migrations/050_account_deactivate.sql").read_text(
    encoding="utf-8"
)
PRESENCE_SRC = (ROOT / "src/dashboard/routes/presence.py").read_text(encoding="utf-8")
REGISTRY_SRC = (ROOT / "src/dashboard/routes/registry.py").read_text(encoding="utf-8")


def test_migration_050_adds_deactivate_columns():
    assert "ADD COLUMN IF NOT EXISTS deactivated_at" in MIG_SRC
    assert "ADD COLUMN IF NOT EXISTS deactivated_by" in MIG_SRC
    assert "ADD COLUMN IF NOT EXISTS deactivated_reason" in MIG_SRC


def test_admin_list_accepts_filters_and_header_secret():
    assert 'include_inactive: bool = False' in ACCOUNT_SRC
    assert 'sort: str = "newest"' in ACCOUNT_SRC
    assert "X-Shared-Secret" in ACCOUNT_SRC
    assert "/api/admin/accounts/{account_id}/active" in ACCOUNT_SRC
    assert "UPDATE auth_sessions SET active = FALSE" in ACCOUNT_SRC
    assert '"newest": "a.created_at DESC NULLS LAST"' in ACCOUNT_SRC


def test_resolve_handle_skips_inactive_accounts():
    assert (
        "SELECT matrix_username FROM accounts WHERE lower(username) = %s AND active = TRUE"
        in REGISTRY_SRC
    )


class _FakeResult:
    def __init__(self, row=None, rows=None):
        self._row = row
        self._rows = rows if rows is not None else ([] if row is None else [row])

    async def fetchone(self):
        return self._row

    async def fetchall(self):
        return self._rows


class _FakeConn:
    def __init__(self, rows=None, account=None):
        self.calls = []
        self.rows = rows or []
        self.account = account

    async def execute(self, sql, params=None):
        self.calls.append((sql, params))
        sql_l = " ".join(sql.lower().split())
        if "count(*) filter" in sql_l:
            return _FakeResult({"active_count": 2, "deactivated_count": 1})
        if "from accounts" in sql_l and "order by" in sql_l:
            return _FakeResult(rows=self.rows)
        if "from accounts where id" in sql_l:
            return _FakeResult(self.account)
        return _FakeResult(None)


class _DBCM:
    def __init__(self, conn):
        self.conn = conn

    async def __aenter__(self):
        return self.conn

    async def __aexit__(self, *a):
        return False


def _app():
    app = FastAPI()
    app.include_router(account_mod.router)
    return app


@pytest.mark.asyncio
async def test_admin_list_requires_secret(monkeypatch):
    monkeypatch.setattr(account_mod, "UPGRADE_SECRET", "hub-secret")
    transport = ASGITransport(app=_app())
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.get("/api/admin/accounts")
    assert res.status_code == 403


@pytest.mark.asyncio
async def test_admin_list_hides_inactive_and_sorts_newest(monkeypatch):
    monkeypatch.setattr(account_mod, "UPGRADE_SECRET", "hub-secret")
    now = datetime.now(timezone.utc)
    rows = [
        {
            "id": "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
            "display_name": "Ada",
            "username": "ada",
            "email": "ada@example.com",
            "tier": "free",
            "referral_code": "LP-AAAAAA",
            "referred_by": None,
            "stripe_customer_id": None,
            "active": True,
            "created_at": now,
            "last_access": now,
            "updated_at": now,
            "deactivated_at": None,
            "deactivated_by": None,
            "deactivated_reason": None,
        }
    ]
    conn = _FakeConn(rows=rows)
    monkeypatch.setattr(account_mod, "get_db", lambda: _DBCM(conn), raising=False)
    monkeypatch.setattr("src.memory.database.get_db", lambda: _DBCM(conn))

    transport = ASGITransport(app=_app())
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.get(
            "/api/admin/accounts",
            headers={"X-Shared-Secret": "hub-secret"},
        )
    assert res.status_code == 200
    body = res.json()
    assert body["count"] == 1
    assert body["active_count"] == 2
    assert body["deactivated_count"] == 1
    assert body["accounts"][0]["username"] == "ada"
    list_sql = conn.calls[1][0]
    assert "active = TRUE" in list_sql
    assert "created_at DESC" in list_sql
    assert "deactivated_at" in list_sql


def _account_row(**overrides):
    now = datetime.now(timezone.utc)
    row = {
        "id": "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
        "display_name": "Ada",
        "username": "ada",
        "email": "ada@example.com",
        "tier": "free",
        "referral_code": "LP-AAAAAA",
        "referred_by": None,
        "stripe_customer_id": None,
        "active": True,
        "created_at": now,
        "last_access": now,
        "updated_at": now,
        "deactivated_at": None,
        "deactivated_by": None,
        "deactivated_reason": None,
    }
    row.update(overrides)
    return row


@pytest.mark.asyncio
async def test_admin_list_last_seen_is_later_than_sign_in(monkeypatch):
    """The fake connection cannot execute GREATEST. This locks the SQL text and the JSON field."""
    monkeypatch.setattr(account_mod, "UPGRADE_SECRET", "hub-secret")
    old = datetime(2026, 11, 1, tzinfo=timezone.utc)
    fresh = datetime(2026, 12, 6, tzinfo=timezone.utc)
    conn = _FakeConn(rows=[_account_row(last_access=old, last_seen=fresh)])
    monkeypatch.setattr(account_mod, "get_db", lambda: _DBCM(conn), raising=False)
    monkeypatch.setattr("src.memory.database.get_db", lambda: _DBCM(conn))

    transport = ASGITransport(app=_app())
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.get(
            "/api/admin/accounts?sort=last_access",
            headers={"X-Shared-Secret": "hub-secret"},
        )
    assert res.status_code == 200
    account = res.json()["accounts"][0]
    assert account["last_access"] == old.isoformat()
    assert account["last_seen"] == fresh.isoformat()
    list_sql = conn.calls[1][0]
    assert "GREATEST(a.last_access" in list_sql
    assert "FROM auth_sessions s" in list_sql
    assert "s.account_id = a.id" in list_sql
    assert "s.last_used > s.created_at" in list_sql
    assert "ORDER BY s.last_used DESC" in list_sql
    assert "FROM tuning_events te" in list_sql
    assert "te.presence_id = a.id" in list_sql
    assert "te.timestamp AS last_event" in list_sql
    assert "ORDER BY te.timestamp DESC NULLS LAST" in list_sql
    assert list_sql.count("LEFT JOIN LATERAL") == 2
    assert "ORDER BY last_seen DESC NULLS LAST" in list_sql
    assert "UPDATE" not in list_sql
    count_sql = conn.calls[0][0]
    assert "FROM accounts" in count_sql
    assert "tuning_events" not in count_sql
    assert "auth_sessions" not in count_sql


@pytest.mark.asyncio
async def test_admin_list_last_seen_equals_sign_in_when_lookups_miss(monkeypatch):
    """Left joins keep an account that has no session row. The fake row is what GREATEST yields then."""
    monkeypatch.setattr(account_mod, "UPGRADE_SECRET", "hub-secret")
    signed_in = datetime(2026, 10, 1, tzinfo=timezone.utc)
    conn = _FakeConn(rows=[_account_row(last_access=signed_in, last_seen=signed_in)])
    monkeypatch.setattr(account_mod, "get_db", lambda: _DBCM(conn), raising=False)
    monkeypatch.setattr("src.memory.database.get_db", lambda: _DBCM(conn))

    transport = ASGITransport(app=_app())
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.get(
            "/api/admin/accounts?sort=last_access",
            headers={"X-Shared-Secret": "hub-secret"},
        )
    assert res.status_code == 200
    body = res.json()
    assert body["count"] == 1
    account = body["accounts"][0]
    assert account["username"] == "ada"
    assert account["last_seen"] == signed_in.isoformat()
    assert account["last_access"] == signed_in.isoformat()
    list_sql = conn.calls[1][0]
    assert list_sql.count("LEFT JOIN LATERAL") == 2
    assert "INNER JOIN" not in list_sql


def test_migrations_do_not_insert_auth_sessions():
    """A start-up migration must not add session rows. The table and indexes stay."""
    mig_dir = ROOT / "docker" / "migrations"
    hits = [
        path.name
        for path in sorted(mig_dir.glob("*.sql"))
        if "INSERT INTO auth_sessions" in path.read_text(encoding="utf-8")
    ]
    assert hits == []
    session_sql = (mig_dir / "011_auth_sessions.sql").read_text(encoding="utf-8")
    assert "CREATE TABLE IF NOT EXISTS auth_sessions" in session_sql
    assert "CREATE INDEX IF NOT EXISTS idx_auth_sessions_token" in session_sql
    assert "CREATE INDEX IF NOT EXISTS idx_auth_sessions_account" in session_sql


def test_signin_still_writes_last_access_and_session_touch_stays_throttled():
    assert PRESENCE_SRC.count("UPDATE accounts SET last_access = NOW()") == 1
    body = PRESENCE_SRC.split("async def _touch_session", 1)[1].split("\ndef ", 1)[0]
    assert "INTERVAL '60 seconds'" in body


@pytest.mark.asyncio
async def test_admin_deactivate_ends_sessions(monkeypatch):
    monkeypatch.setattr(account_mod, "UPGRADE_SECRET", "hub-secret")
    account = {
        "id": "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb",
        "email": "bob@example.com",
        "username": "bob",
        "active": True,
        "stripe_customer_id": "cus_test",
    }
    conn = _FakeConn(account=account)
    monkeypatch.setattr("src.memory.database.get_db", lambda: _DBCM(conn))

    transport = ASGITransport(app=_app())
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.patch(
            "/api/admin/accounts/bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb/active",
            headers={"X-Shared-Secret": "hub-secret"},
            json={"active": False, "reason": "test junk", "actor": "jason"},
        )
    assert res.status_code == 200
    body = res.json()
    assert body["ok"] is True
    assert body["active"] is False
    assert body["stripe_customer_id"] == "cus_test"
    sqls = " ".join(c[0] for c in conn.calls)
    assert "active = FALSE" in sqls
    assert "UPDATE auth_sessions SET active = FALSE" in sqls
    assert "deactivated_reason" in sqls


@pytest.mark.asyncio
async def test_admin_reactivate_clears_fields(monkeypatch):
    monkeypatch.setattr(account_mod, "UPGRADE_SECRET", "hub-secret")
    account = {
        "id": "cccccccc-cccc-cccc-cccc-cccccccccccc",
        "email": "cara@example.com",
        "username": "cara",
        "active": False,
        "stripe_customer_id": None,
    }
    conn = _FakeConn(account=account)
    monkeypatch.setattr("src.memory.database.get_db", lambda: _DBCM(conn))

    transport = ASGITransport(app=_app())
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.patch(
            "/api/admin/accounts/cccccccc-cccc-cccc-cccc-cccccccccccc/active",
            headers={"X-Shared-Secret": "hub-secret"},
            json={"active": True, "actor": "jason"},
        )
    assert res.status_code == 200
    body = res.json()
    assert body["active"] is True
    sqls = " ".join(c[0] for c in conn.calls)
    assert "deactivated_at = NULL" in sqls
    assert "UPDATE auth_sessions" not in sqls
