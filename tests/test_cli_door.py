"""Host-side sign-in recovery (`python -m src.cli.door` / cove-lifecycle.sh door)."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse
from uuid import UUID

import pytest

from src.cli import door as door_mod
from src.cli.door import build_door_url
from src.dashboard.routes.presence import _hash_token, signin_link_auth

ROOT = Path(__file__).resolve().parents[1]
LIFECYCLE = (ROOT / "provision" / "cove-lifecycle.sh").read_text()
CENTRAL = (ROOT / "provision" / "centralized.py").read_text()
QUICK = (ROOT / "QUICKSTART.md").read_text()
DOOR = (ROOT / "src" / "cli" / "door.py").read_text()

OWNER_ID = UUID("11111111-1111-1111-1111-111111111111")
MEMBER_ID = UUID("22222222-2222-2222-2222-222222222222")
OLD_AUTH = "kept-account-auth-hash"
EXISTING_HASH = "already-signed-in-hash"


def test_build_door_url_uses_claimed_domain():
    url = build_door_url("tokABC", domain="example.lucidcove.org", port="8200")
    assert url == "https://example.lucidcove.org/p/tokABC"


def test_build_door_url_falls_back_to_localhost_port():
    url = build_door_url("tokABC", domain="", port="8210")
    assert url == "http://localhost:8210/p/tokABC"


def test_build_door_url_always_includes_p_path():
    assert "/p/" in build_door_url("x", domain="cove.example.com")
    assert "/p/" in build_door_url("x", domain="")


def test_lifecycle_has_door_command():
    assert "python -m src.cli.door" in LIFECYCLE
    assert 'cmd="${1:-help}"' in LIFECYCLE or "door)" in LIFECYCLE
    assert "host-recovery" in DOOR
    assert "device_label" in DOOR or '"host-recovery"' in DOOR


def test_door_prints_to_terminal_only():
    assert "never logs the token" in DOOR.lower() or "terminal only" in LIFECYCLE.lower()
    assert "print(url)" in DOOR
    assert "write_text" not in DOOR
    assert "open(" not in DOOR


def test_generated_cove_folder_gets_door_script():
    assert "COVE_DOOR_SH" in CENTRAL
    assert 'root / "cove-lifecycle.sh"' in CENTRAL
    assert "./cove-lifecycle.sh door" in CENTRAL
    assert "Lost access" in QUICK
    assert "./cove-lifecycle.sh door" in QUICK


def test_mint_does_not_write_account_auth_token():
    assert "UPDATE accounts SET auth_token" not in DOOR


class _Result:
    def __init__(self, row=None):
        self._row = row

    async def fetchone(self):
        return self._row


class _Conn:
    def __init__(self, accounts, sessions):
        self.accounts = accounts
        self.sessions = sessions
        self.calls = []

    async def execute(self, sql, params=None):
        compact = " ".join(str(sql).split())
        self.calls.append((compact, params))
        low = compact.lower()
        if "update accounts set auth_token" in low:
            aid = params[1]
            for acct in self.accounts:
                if str(acct["id"]) == str(aid):
                    acct["auth_token"] = params[0]
            return _Result()
        if "insert into auth_sessions" in low:
            self.sessions.append({
                "account_id": params[0],
                "token_hash": params[1],
                "device_label": params[2],
                "active": True,
                "expires_at": datetime.now(timezone.utc) + timedelta(days=90),
            })
            return _Result()
        if "delete from auth_sessions" in low:
            return _Result()
        if "from auth_sessions" in low and "join accounts" in low:
            hashed = params[0]
            now = datetime.now(timezone.utc)
            for sess in self.sessions:
                if sess["token_hash"] != hashed or not sess.get("active", True):
                    continue
                if sess.get("expires_at") and sess["expires_at"] <= now:
                    continue
                acct = next(
                    (a for a in self.accounts if str(a["id"]) == str(sess["account_id"])),
                    None,
                )
                if acct and acct.get("active", True):
                    return _Result({
                        "account_id": acct["id"],
                        "display_name": acct.get("display_name", "Ada"),
                        "agent_name": acct.get("agent_name"),
                    })
            return _Result(None)
        if "from accounts where auth_token" in low:
            hashed = params[0]
            for acct in self.accounts:
                if acct.get("auth_token") == hashed and acct.get("active", True):
                    return _Result({
                        "id": acct["id"],
                        "display_name": acct.get("display_name"),
                        "agent_name": acct.get("agent_name"),
                    })
            return _Result(None)
        if "select cove_role, agent_identity" in low:
            aid = params[0]
            for acct in self.accounts:
                if str(acct["id"]) == str(aid):
                    return _Result({
                        "cove_role": acct.get("cove_role"),
                        "agent_identity": acct.get("agent_identity") or {"ok": True},
                    })
            return _Result(None)
        if "lower(username)" in low:
            handle = params[0]
            for acct in self.accounts:
                if acct.get("active") and (acct.get("username") or "").lower() == str(handle).lower():
                    return _Result({"id": acct["id"], "username": acct["username"]})
            return _Result(None)
        if "cove_role = 'admin'" in low:
            for acct in self.accounts:
                if acct.get("active") and acct.get("cove_role") == "admin":
                    return _Result({"id": acct["id"], "username": acct["username"]})
            return _Result(None)
        return _Result(None)


class _DBCM:
    def __init__(self, conn):
        self.conn = conn

    async def __aenter__(self):
        return self.conn

    async def __aexit__(self, *a):
        return False


class _URL:
    scheme = "http"


class _Request:
    def __init__(self):
        self.headers = {
            "user-agent": "Mozilla/5.0 (Macintosh)",
            "accept": "text/html",
        }
        self.query_params = {}
        self.cookies = {}
        self.url = _URL()


def _accounts():
    return [
        {
            "id": OWNER_ID,
            "username": "owner",
            "cove_role": "admin",
            "auth_token": OLD_AUTH,
            "active": True,
            "display_name": "Owner",
            "agent_name": "Stuart",
            "agent_identity": {"ok": True},
        },
        {
            "id": MEMBER_ID,
            "username": "member",
            "cove_role": "member",
            "auth_token": "member-auth-hash",
            "active": True,
            "display_name": "Member",
            "agent_name": "Iris",
            "agent_identity": {"ok": True},
        },
    ]


def _wire_db(monkeypatch, conn):
    monkeypatch.setattr("src.memory.database.get_db", lambda: _DBCM(conn))
    monkeypatch.setattr(door_mod, "load_cove_config", lambda: {"domain": "example.lucidcove.org"}, raising=False)
    monkeypatch.setattr("src.config.load_cove_config", lambda: {"domain": "example.lucidcove.org"})
    monkeypatch.setattr("src.dashboard.routes.presence.COVE_MODE", "multi")


def _raw_from_url(url: str) -> str:
    path = urlparse(url).path
    assert path.startswith("/p/")
    return path.split("/p/", 1)[1]


@pytest.mark.asyncio
async def test_mint_keeps_auth_token_and_new_session_signs_in(monkeypatch):
    accounts = _accounts()
    sessions = [{
        "account_id": OWNER_ID,
        "token_hash": EXISTING_HASH,
        "device_label": "Mac Chrome",
        "active": True,
        "expires_at": datetime.now(timezone.utc) + timedelta(days=90),
    }]
    conn = _Conn(accounts, sessions)
    _wire_db(monkeypatch, conn)

    url = await door_mod.mint_host_recovery_link()
    raw = _raw_from_url(url)
    hashed = _hash_token(raw)

    assert accounts[0]["auth_token"] == OLD_AUTH
    assert not any("update accounts set auth_token" in sql.lower() for sql, _p in conn.calls)
    new_rows = [s for s in sessions if s["token_hash"] == hashed]
    assert len(new_rows) == 1
    assert new_rows[0]["device_label"] == "host-recovery"
    assert str(new_rows[0]["account_id"]) == str(OWNER_ID)
    assert any(s["token_hash"] == EXISTING_HASH and s["active"] for s in sessions)

    response = await signin_link_auth(raw, _Request())
    assert response.status_code in (302, 307)
    assert response.headers.get("location") in ("/", "http://test/") or response.headers.get("location", "").endswith("/")


@pytest.mark.asyncio
async def test_mint_handle_uses_named_account(monkeypatch):
    accounts = _accounts()
    sessions = []
    conn = _Conn(accounts, sessions)
    _wire_db(monkeypatch, conn)

    url = await door_mod.mint_host_recovery_link("member")
    raw = _raw_from_url(url)
    hashed = _hash_token(raw)
    assert accounts[1]["auth_token"] == "member-auth-hash"
    assert sessions[0]["token_hash"] == hashed
    assert str(sessions[0]["account_id"]) == str(MEMBER_ID)
    assert sessions[0]["device_label"] == "host-recovery"

    response = await signin_link_auth(raw, _Request())
    assert response.status_code in (302, 307)


def test_unknown_handle_exits_1(monkeypatch):
    conn = _Conn(_accounts(), [])
    _wire_db(monkeypatch, conn)
    assert door_mod.main(["--handle", "nobody"]) == 1
