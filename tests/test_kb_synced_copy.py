"""App reads the signed knowledge-base copy from persistent data."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from src.knowledge import kb_paths
from src.knowledge.kb_paths import (
    is_complete_kb,
    kb_rel_safe,
    kb_status,
    local_kb_dir,
    local_kb_next,
    local_kb_prev,
    resolve_kb_dir,
    resolve_kb_file,
    resolve_kb_source,
)
from src.knowledge.kb_sync import swap_local_kb, write_staging_tree


def _plant(folder: Path, version: str, files: dict[str, str]) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    entries = []
    for name, body in files.items():
        dest = folder / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(body, encoding="utf-8")
        entries.append({"path": name, "sha256": hashlib.sha256(body.encode()).hexdigest()})
    (folder / ".kb-manifest.json").write_text(
        json.dumps({"kb_version": version, "files": entries}), encoding="utf-8"
    )
    (folder / ".kb-version").write_text(version + "\n", encoding="utf-8")
    (folder / ".kb-synced-at").write_text("2026-12-25T00:00:00Z\n", encoding="utf-8")


def _isolate(tmp_path, monkeypatch):
    data = tmp_path / "data"
    data.mkdir()
    fallback = tmp_path / "repo-kb"
    fallback.mkdir()
    (fallback / "tuning-keys.md").write_text("## Repo\n### Peace\n- \"old key\"\n", encoding="utf-8")
    monkeypatch.setenv("DATA_DIR", str(data))
    monkeypatch.delenv("FRAMEWORK_DIR", raising=False)
    monkeypatch.delenv("SHARED_FRAMEWORK_DIR", raising=False)
    monkeypatch.delenv("NEXTCLOUD_ADMIN_PASSWORD", raising=False)
    monkeypatch.setattr(kb_paths, "_fallback_dirs", lambda: [fallback])
    return data, fallback


def test_kb_rel_safe_refuses_dotdot_and_absolute():
    assert kb_rel_safe("tuning-keys.md") == "tuning-keys.md"
    assert kb_rel_safe("nested/doc.md") == "nested/doc.md"
    assert kb_rel_safe("../etc/passwd") is None
    assert kb_rel_safe("/etc/passwd") is None
    assert kb_rel_safe("") is None


def test_empty_default_does_not_pin_repo(tmp_path, monkeypatch):
    data, fallback = _isolate(tmp_path, monkeypatch)
    folder, source = resolve_kb_source()
    assert source == "fallback"
    assert folder == fallback
    assert not local_kb_dir().exists()


def test_complete_local_beats_repo(tmp_path, monkeypatch):
    data, fallback = _isolate(tmp_path, monkeypatch)
    _plant(local_kb_dir(), "v-new", {"tuning-keys.md": "## New\n### Peace\n- \"new key\"\n"})
    folder, source = resolve_kb_source()
    assert source == "synced"
    assert folder == local_kb_dir()
    assert resolve_kb_file("tuning-keys.md").read_text(encoding="utf-8").startswith("## New")


def test_incomplete_local_is_not_used(tmp_path, monkeypatch):
    data, fallback = _isolate(tmp_path, monkeypatch)
    live = local_kb_dir()
    _plant(live, "v-bad", {"tuning-keys.md": "x", "missing.md": "y"})
    (live / "missing.md").unlink()
    assert not is_complete_kb(live)
    folder, source = resolve_kb_source()
    assert source == "fallback"
    assert folder == fallback


def test_env_override_wins(tmp_path, monkeypatch):
    data, fallback = _isolate(tmp_path, monkeypatch)
    _plant(local_kb_dir(), "v-new", {"tuning-keys.md": "synced"})
    override = tmp_path / "pin"
    override.mkdir()
    (override / "tuning-keys.md").write_text("pinned", encoding="utf-8")
    monkeypatch.setenv("FRAMEWORK_DIR", str(override))
    folder, source = resolve_kb_source()
    assert source == "override"
    assert folder == override
    assert resolve_kb_file("tuning-keys.md").read_text(encoding="utf-8") == "pinned"


def test_killed_between_renames_resolver_keeps_last_good(tmp_path, monkeypatch):
    data, fallback = _isolate(tmp_path, monkeypatch)
    _plant(local_kb_dir(), "v1", {"tuning-keys.md": "good-v1"})
    write_staging_tree(
        [("tuning-keys.md", b"good-v2")],
        "v2",
        [{"path": "tuning-keys.md", "sha256": hashlib.sha256(b"good-v2").hexdigest()}],
    )
    live = local_kb_dir()
    prev = local_kb_prev()
    nxt = local_kb_next()
    live.rename(prev)
    assert not live.exists()
    assert is_complete_kb(prev)
    assert is_complete_kb(nxt)
    folder, source = resolve_kb_source()
    assert source == "synced"
    assert folder == prev
    assert (folder / "tuning-keys.md").read_text(encoding="utf-8") == "good-v1"
    st = kb_status()
    assert st["source"] == "synced"
    assert st["version"] == "v1"


def test_swap_then_complete(tmp_path, monkeypatch):
    data, fallback = _isolate(tmp_path, monkeypatch)
    _plant(local_kb_dir(), "v1", {"tuning-keys.md": "good-v1"})
    write_staging_tree(
        [("tuning-keys.md", b"good-v2")],
        "v2",
        [{"path": "tuning-keys.md", "sha256": hashlib.sha256(b"good-v2").hexdigest()}],
    )
    assert swap_local_kb()
    assert resolve_kb_file("tuning-keys.md").read_text(encoding="utf-8") == "good-v2"
    assert not local_kb_prev().exists()
    assert not local_kb_next().exists()


def test_selection_reads_resolver_and_busts_cache(tmp_path, monkeypatch):
    data, fallback = _isolate(tmp_path, monkeypatch)
    from src.graphs.ltp import selection as sel

    sel._CANON_TUNING_CACHE = None
    sel._CANON_TUNING_CACHE_KEY = None
    _plant(
        local_kb_dir(),
        "v1",
        {"tuning-keys.md": '## A Good Time\n### Peace\n- "first quote"\n'},
    )
    parsed = sel._parse_tuning_keys()
    assert parsed["Peace"][0][1] == "first quote"
    keys = local_kb_dir() / "tuning-keys.md"
    keys.write_text('## A Good Time\n### Peace\n- "second quote"\n', encoding="utf-8")
    sel._parse_tuning_keys()  # mtime may match if same second — bump
    import os
    os.utime(keys, (keys.stat().st_mtime + 5, keys.stat().st_mtime + 5))
    parsed2 = sel._parse_tuning_keys()
    assert parsed2["Peace"][0][1] == "second quote"


class _Resp:
    def __init__(self, status=200, payload=None, content=b""):
        self.status_code = status
        self._payload = payload
        self.content = content
        self.text = content.decode() if isinstance(content, (bytes, bytearray)) else str(content)

    def json(self):
        return self._payload


class _FakeClient:
    gets = 0
    body = b"## Live\n### Peace\n- \"live quote\"\n"

    def __init__(self, *a, **k):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def get(self, url):
        type(self).gets += 1
        if url.endswith("manifest.json"):
            digest = hashlib.sha256(self.body).hexdigest()
            return _Resp(
                200,
                payload={
                    "kb_version": "pub1",
                    "files": [{"path": "tuning-keys.md", "sha256": digest}],
                    "signature": "x",
                },
            )
        if ".." in url or url.endswith("/etc/passwd"):
            return _Resp(404, content=b"")
        return _Resp(200, content=self.body)

    async def put(self, *a, **k):
        return _Resp(500)

    async def request(self, *a, **k):
        return _Resp(201)


@pytest.mark.asyncio
async def test_sync_writes_local_without_nextcloud(tmp_path, monkeypatch):
    data, fallback = _isolate(tmp_path, monkeypatch)
    import src.knowledge.kb_sync as kb_sync
    import httpx

    monkeypatch.setattr(kb_sync, "PUBLIC_KEY_PEM", "dummy")
    monkeypatch.setattr(kb_sync, "_verify_manifest", lambda m: True)
    monkeypatch.setattr(kb_sync, "NC_URL", "")
    monkeypatch.setattr(kb_sync, "NC_ADMIN_PASSWORD", "")
    monkeypatch.setattr(kb_sync, "MANIFEST_URL", "https://example.test/kb/manifest.json")
    _FakeClient.gets = 0
    monkeypatch.setattr(httpx, "AsyncClient", _FakeClient)

    result = await kb_sync.sync_kb()
    assert result["ok"] is True
    assert result["synced"] is True
    assert result["nextcloud"] == "not_configured"
    assert result["version"] == "pub1"
    assert (local_kb_dir() / "tuning-keys.md").read_bytes() == _FakeClient.body
    st = kb_status()
    assert st["source"] == "synced"
    assert st["version"] == "pub1"
    assert st["nextcloud"] == "not_configured"

    # Second run skips the local download (manifest still fetched) and does not rewrite.
    result2 = await kb_sync.sync_kb()
    assert result2["ok"] is True
    assert result2["synced"] is False
    assert result2["nextcloud"] == "not_configured"


@pytest.mark.asyncio
async def test_sync_keeps_local_when_nextcloud_fails(tmp_path, monkeypatch):
    data, fallback = _isolate(tmp_path, monkeypatch)
    import src.knowledge.kb_sync as kb_sync
    import httpx

    monkeypatch.setattr(kb_sync, "PUBLIC_KEY_PEM", "dummy")
    monkeypatch.setattr(kb_sync, "_verify_manifest", lambda m: True)
    monkeypatch.setattr(kb_sync, "NC_URL", "http://nextcloud:80")
    monkeypatch.setattr(kb_sync, "NC_ADMIN_PASSWORD", "x")
    monkeypatch.setattr(kb_sync, "MANIFEST_URL", "https://example.test/kb/manifest.json")

    async def boom(*a, **k):
        return "error", "[Errno -3] name failed"

    monkeypatch.setattr(kb_sync, "_mirror_nextcloud", boom)
    _FakeClient.gets = 0
    monkeypatch.setattr(httpx, "AsyncClient", _FakeClient)

    result = await kb_sync.sync_kb()
    assert result["ok"] is True
    assert result["synced"] is True
    assert result["nextcloud"] == "error"
    assert result.get("step") == "nextcloud"
    assert (local_kb_dir() / "tuning-keys.md").read_bytes() == _FakeClient.body


@pytest.mark.asyncio
async def test_refused_manifest_path_is_download_error(tmp_path, monkeypatch):
    data, fallback = _isolate(tmp_path, monkeypatch)
    import src.knowledge.kb_sync as kb_sync
    import httpx

    class BadClient(_FakeClient):
        async def get(self, url):
            if url.endswith("manifest.json"):
                return _Resp(
                    200,
                    payload={
                        "kb_version": "bad",
                        "files": [{"path": "../secret.md", "sha256": "0"}],
                        "signature": "x",
                    },
                )
            return _Resp(200, content=b"nope")

    monkeypatch.setattr(kb_sync, "PUBLIC_KEY_PEM", "dummy")
    monkeypatch.setattr(kb_sync, "_verify_manifest", lambda m: True)
    monkeypatch.setattr(kb_sync, "NC_URL", "")
    monkeypatch.setattr(kb_sync, "NC_ADMIN_PASSWORD", "")
    monkeypatch.setattr(kb_sync, "MANIFEST_URL", "https://example.test/kb/manifest.json")
    monkeypatch.setattr(httpx, "AsyncClient", BadClient)

    result = await kb_sync.sync_kb()
    assert result["ok"] is False
    assert result["step"] == "download"
    assert not local_kb_dir().exists()
