"""Instance routes may mount before the core list.

The early flag is how an overlay route beats a core catch-all. With no early
entries, core routers still mount first and config routes follow, in order.
"""

from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import APIRouter, FastAPI
from httpx import ASGITransport, AsyncClient

from src.dashboard.route_mount import mount_configured_routes


def _catch_all():
    router = APIRouter()

    @router.get("/api/haven/{haven_id}")
    def core_haven(haven_id: str):
        return {"who": "core", "id": haven_id}

    return SimpleNamespace(router=router)


def _messages():
    router = APIRouter()

    @router.get("/api/haven/messages")
    def messages():
        return {"who": "early"}

    return router


@pytest.mark.asyncio
async def test_early_router_wins_over_core_catch_all(monkeypatch):
    early_router = _messages()
    calls = []

    def fake_import(path):
        calls.append(path)
        assert path == "src.dashboard.routes.haven_network"
        return SimpleNamespace(router=early_router)

    monkeypatch.setattr("src.dashboard.route_mount.importlib.import_module", fake_import)
    app = FastAPI()
    core = _catch_all()
    mount_configured_routes(
        app,
        [core],
        [
            {"module": "dashboard.routes.haven_network", "early": True},
            "dashboard.routes.haven_network",
        ],
    )
    assert calls == ["src.dashboard.routes.haven_network"]

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        messages = await client.get("/api/haven/messages")
        other = await client.get("/api/haven/other")
    assert messages.status_code == 200
    assert messages.json() == {"who": "early"}
    assert other.status_code == 200
    assert other.json() == {"who": "core", "id": "other"}


def test_no_early_entries_keep_main_mount_order(monkeypatch):
    order = []

    class _App:
        def include_router(self, router):
            order.append(router)

    imported = {
        "src.dashboard.routes.one": SimpleNamespace(router="one"),
        "src.dashboard.routes.two": SimpleNamespace(router="two"),
        "src.dashboard.routes.three": SimpleNamespace(router="three"),
    }

    def fake_import(path):
        return imported[path]

    monkeypatch.setattr("src.dashboard.route_mount.importlib.import_module", fake_import)
    cores = [SimpleNamespace(router="core-a"), SimpleNamespace(router="core-b")]
    mount_configured_routes(
        _App(),
        cores,
        [
            "dashboard.routes.one",
            {"module": "dashboard.routes.two"},
            {"module": "dashboard.routes.three", "early": False},
        ],
    )
    assert order == ["core-a", "core-b", "one", "two", "three"]

    order.clear()
    mount_configured_routes(_App(), cores, [])
    assert order == ["core-a", "core-b"]

    app_src = (Path(__file__).resolve().parents[1] / "src/dashboard/app.py").read_text(
        encoding="utf-8"
    )
    assert "mount_configured_routes(app_instance, all_routers, get_routes())" in app_src


@pytest.mark.asyncio
async def test_bad_early_module_does_not_raise(monkeypatch, capsys):
    def fake_import(path):
        raise ImportError("no such module")

    monkeypatch.setattr("src.dashboard.route_mount.importlib.import_module", fake_import)
    app = FastAPI()
    core = _catch_all()
    mount_configured_routes(
        app,
        [core],
        [{"module": "dashboard.routes.missing", "early": True}],
    )
    warning = capsys.readouterr().out
    assert "Warning: Failed to load route dashboard.routes.missing" in warning
    assert "no such module" in warning

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.get("/api/haven/other")
    assert res.status_code == 200
    assert res.json()["who"] == "core"
