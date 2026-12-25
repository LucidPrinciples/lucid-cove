"""
kb_sync.py — Subscribe to the canonical Knowledge Base (the single source of truth).

The KB is authored once, at the hub (the `ltp-drop` repo's `kb-source/`), published
as a signed, versioned artifact at drop.lucidprinciples.com/kb/ (see Socrates
`kb_publisher.py`, which mirrors the LTP Drop pipeline). Every Cove SUBSCRIBES,
read-only — it never owns a fork.

This module pulls the published manifest, verifies its Ed25519 signature against
the publisher's public key, and writes a local copy under {DATA_DIR}/knowledge-base
the app reads. The steward's Nextcloud `AgentSkills/Knowledge Base` remains a
mirror for people and Presences; it is not required for the local copy.

Fail-closed: if the public key is missing or a signature/hash check fails, we do
NOT write anything. A bad or unverifiable feed never corrupts the locked KB; the
last good local copy stands.

Config (env):
  LP_KB_MANIFEST_URL   default https://drop.lucidprinciples.com/kb/manifest.json
  LP_KB_PUBLIC_KEY     Ed25519 public key (PEM). Required — no key, no sync.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import shutil
from datetime import datetime, timezone
from urllib.parse import quote

import httpx

from src.env import env
from src.knowledge.kb_paths import (
    MANIFEST_NAME,
    SYNCED_AT_NAME,
    VERSION_NAME,
    heal_local_kb,
    is_complete_kb,
    kb_rel_safe,
    local_kb_dir,
    local_kb_next,
    local_kb_prev,
    write_nc_last,
)

from src.dashboard.routes.nextcloud import (
    NC_URL,
    NC_ADMIN_USER,
    NC_ADMIN_PASSWORD,
    STEWARD_KB_FOLDER,
    _ensure_steward_kb,
)

MANIFEST_URL = env("LP_KB_MANIFEST_URL", "https://drop.lucidprinciples.com/kb/manifest.json")
PUBLIC_KEY_PEM = env("LP_KB_PUBLIC_KEY").strip()

VERSION_MARKER = f"{STEWARD_KB_FOLDER}/.kb-version"

_SYNC_LOCK = asyncio.Lock()


def _ts() -> str:
    return datetime.now(timezone.utc).strftime("[%Y-%m-%d %H:%M:%SZ]")


def _canonical_json(obj: dict) -> str:
    """Match the publisher's canonicalization exactly (sorted keys, no spaces, ASCII)."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def _err(step: str, message: str) -> dict:
    text = str(message)
    prefix = f"{step}: "
    if not text.startswith(prefix):
        text = prefix + text
    return {"ok": False, "synced": False, "error": text, "step": step}


def _verify_manifest(manifest: dict) -> bool:
    """Verify the manifest's Ed25519 signature. Fail closed."""
    if not PUBLIC_KEY_PEM:
        print(f"{_ts()} [kb-sync] LP_KB_PUBLIC_KEY not set — refusing to sync unverified KB.")
        return False
    sig_b64 = manifest.get("signature")
    if not sig_b64:
        print(f"{_ts()} [kb-sync] Manifest has no signature — refusing.")
        return False
    try:
        import base64
        from cryptography.hazmat.primitives.serialization import load_pem_public_key
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

        pem = PUBLIC_KEY_PEM.replace("\\n", "\n").strip()
        if "BEGIN PUBLIC KEY" not in pem:
            pem = "-----BEGIN PUBLIC KEY-----\n" + pem + "\n-----END PUBLIC KEY-----"
        key = load_pem_public_key(pem.encode("utf-8"))
        if not isinstance(key, Ed25519PublicKey):
            print(f"{_ts()} [kb-sync] Configured key is not Ed25519 — refusing.")
            return False
        unsigned = {k: v for k, v in manifest.items() if k != "signature"}
        payload = _canonical_json(unsigned).encode("utf-8")
        key.verify(base64.b64decode(sig_b64), payload)
        return True
    except Exception as e:
        print(f"{_ts()} [kb-sync] Signature verification FAILED: {e}")
        return False


def _nc_configured() -> bool:
    return bool(NC_URL) and bool(NC_ADMIN_PASSWORD)


def _steward_dav(path: str) -> str:
    return f"{NC_URL}/remote.php/dav/files/{NC_ADMIN_USER}/{quote(path, safe='/')}"


def _local_version() -> str:
    live = local_kb_dir()
    if not is_complete_kb(live):
        return ""
    try:
        return (live / VERSION_NAME).read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def _local_matches_published(version: str, file_entries: list) -> bool:
    """True when the live tree is this version and every published file hashes."""
    if not version or not file_entries:
        return False
    if _local_version() != version:
        return False
    live = local_kb_dir()
    for item in file_entries:
        if not isinstance(item, dict):
            return False
        rel = kb_rel_safe(item.get("path") or "")
        if not rel:
            return False
        want = (item.get("sha256") or "").strip()
        if not want:
            return False
        path = live / rel
        try:
            body = path.read_bytes()
        except OSError:
            return False
        if hashlib.sha256(body).hexdigest() != want:
            return False
    return True


def swap_local_kb() -> bool:
    """Promote knowledge-base.next to live. Returns False if the live tree is gone.

    Between the two renames there is no live folder; heal_local_kb / the resolver
    treat a complete .prev as the last good copy. A damaged live folder is set
    aside rather than overwriting a complete .prev.
    """
    from src.knowledge.kb_paths import data_dir

    live = local_kb_dir()
    nxt = local_kb_next()
    prev = local_kb_prev()
    damaged = data_dir() / "knowledge-base.damaged"
    if not is_complete_kb(nxt):
        return False
    if live.exists():
        if is_complete_kb(live):
            if prev.exists():
                shutil.rmtree(prev, ignore_errors=True)
            live.rename(prev)
        elif is_complete_kb(prev):
            if damaged.exists():
                shutil.rmtree(damaged, ignore_errors=True)
            live.rename(damaged)
        else:
            if prev.exists():
                shutil.rmtree(prev, ignore_errors=True)
            live.rename(prev)
    nxt.rename(live)
    if is_complete_kb(live):
        if prev.exists():
            shutil.rmtree(prev, ignore_errors=True)
        if damaged.exists():
            shutil.rmtree(damaged, ignore_errors=True)
    return is_complete_kb(live)


def write_staging_tree(files: list[tuple[str, bytes]], version: str, manifest_files: list) -> None:
    """Write a complete set into knowledge-base.next (replacing any leftover)."""
    nxt = local_kb_next()
    if nxt.exists():
        shutil.rmtree(nxt)
    nxt.mkdir(parents=True)
    for rel, body in files:
        dest = nxt / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(body)
    unsigned = {"kb_version": version, "files": manifest_files}
    (nxt / MANIFEST_NAME).write_text(
        json.dumps(unsigned, sort_keys=True, separators=(",", ":"), ensure_ascii=True),
        encoding="utf-8",
    )
    (nxt / VERSION_NAME).write_text(version + "\n", encoding="utf-8")
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    (nxt / SYNCED_AT_NAME).write_text(stamp + "\n", encoding="utf-8")


async def _read_nc_marker(client: httpx.AsyncClient) -> str:
    try:
        r = await client.get(_steward_dav(VERSION_MARKER), auth=(NC_ADMIN_USER, NC_ADMIN_PASSWORD))
        if r.status_code == 200:
            return r.text.strip()
    except Exception:
        pass
    return ""


async def _ensure_parent(client: httpx.AsyncClient, rel_path: str) -> None:
    parts = rel_path.split("/")[:-1]
    cur = STEWARD_KB_FOLDER
    for p in parts:
        cur = f"{cur}/{p}"
        try:
            await client.request("MKCOL", _steward_dav(cur), auth=(NC_ADMIN_USER, NC_ADMIN_PASSWORD))
        except Exception:
            pass


async def _mirror_nextcloud(client: httpx.AsyncClient, version: str, files: list[tuple[str, bytes]], force: bool) -> tuple[str, str]:
    """Return (nextcloud_status, nc_error). Status is ok | up-to-date | error."""
    try:
        await _ensure_steward_kb(NC_ADMIN_USER, NC_ADMIN_PASSWORD)
        current = await _read_nc_marker(client)
        if version and current == version and not force:
            write_nc_last("up-to-date")
            return "up-to-date", ""
        errors = []
        for rel, body in files:
            await _ensure_parent(client, rel)
            pr = await client.put(
                _steward_dav(f"{STEWARD_KB_FOLDER}/{rel}"),
                auth=(NC_ADMIN_USER, NC_ADMIN_PASSWORD),
                content=body,
            )
            if pr.status_code not in (201, 204):
                errors.append(f"{rel}: PUT HTTP {pr.status_code}")
        if not errors and version:
            await client.put(
                _steward_dav(VERSION_MARKER),
                auth=(NC_ADMIN_USER, NC_ADMIN_PASSWORD),
                content=version.encode("utf-8"),
            )
        if errors:
            write_nc_last("error")
            return "error", "; ".join(errors)
        write_nc_last("ok")
        return "ok", ""
    except Exception as e:
        write_nc_last("error")
        return "error", str(e)


async def _sync_kb_inner(force: bool = False) -> dict:
    try:
        heal_local_kb()
    except Exception as e:
        return _err("local write", str(e))

    if not PUBLIC_KEY_PEM:
        return _err("manifest", "LP_KB_PUBLIC_KEY not set")

    try:
        async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
            try:
                r = await client.get(MANIFEST_URL)
            except Exception as e:
                return _err("manifest", str(e))
            if r.status_code != 200:
                return _err("manifest", f"manifest fetch HTTP {r.status_code}")
            try:
                manifest = r.json()
            except Exception as e:
                return _err("manifest", f"manifest json: {e}")
            if not _verify_manifest(manifest):
                return _err("manifest", "manifest signature invalid")

            version = manifest.get("kb_version", "") or ""
            file_entries = manifest.get("files", [])
            base = MANIFEST_URL.rsplit("/", 1)[0]

            skip_local = bool(not force and _local_matches_published(version, file_entries))

            written_files: list[tuple[str, bytes]] = []
            manifest_files = []
            synced = False

            if skip_local:
                live = local_kb_dir()
                payload = json.loads((live / MANIFEST_NAME).read_text(encoding="utf-8"))
                manifest_files = payload.get("files", [])
                for item in manifest_files:
                    rel = kb_rel_safe((item.get("path") if isinstance(item, dict) else str(item)) or "")
                    if not rel:
                        continue
                    written_files.append((rel, (live / rel).read_bytes()))
            else:
                errors = []
                bodies: list[tuple[str, bytes]] = []
                for f in file_entries:
                    rel = kb_rel_safe((f.get("path") or "") if isinstance(f, dict) else "")
                    if rel is None:
                        raw = (f.get("path") if isinstance(f, dict) else "") or ""
                        errors.append(f"{raw}: path refused")
                        continue
                    want = f.get("sha256", "") if isinstance(f, dict) else ""
                    try:
                        fr = await client.get(f"{base}/files/{quote(rel, safe='/')}")
                    except Exception as e:
                        errors.append(f"{rel}: {e}")
                        continue
                    if fr.status_code != 200:
                        errors.append(f"{rel}: HTTP {fr.status_code}")
                        continue
                    body = fr.content
                    if want and hashlib.sha256(body).hexdigest() != want:
                        errors.append(f"{rel}: hash mismatch — skipped")
                        continue
                    bodies.append((rel, body))
                    manifest_files.append({"path": rel, "sha256": want})
                if errors:
                    return {
                        **_err("download", "; ".join(errors)),
                        "version": version,
                    }
                try:
                    write_staging_tree(bodies, version, manifest_files)
                    if not swap_local_kb():
                        return _err("local write", "swap left no complete local copy")
                except Exception as e:
                    return _err("local write", str(e))
                written_files = bodies
                synced = True

            nc_status = "not_configured"
            nc_error = ""
            if not _nc_configured():
                write_nc_last("not_configured")
                nc_status = "not_configured"
            else:
                nc_status, nc_error = await _mirror_nextcloud(
                    client, version, written_files, force=force
                )

            print(
                f"{_ts()} [kb-sync] version={version} "
                f"local={'synced' if synced else 'up-to-date'} "
                f"nextcloud={nc_status}"
                + (f" nc_error={nc_error}" if nc_error else "")
            )
            result = {
                "ok": True,
                "synced": synced,
                "version": version,
                "files": [rel for rel, _ in written_files] if synced else [],
                "nextcloud": nc_status,
            }
            if nc_error:
                result["nc_error"] = nc_error
                result["step"] = "nextcloud"
            return result
    except Exception as e:
        return _err("download", str(e))


async def sync_kb(force: bool = False) -> dict:
    """Pull, verify, write the local copy, then mirror Nextcloud if configured.

    Returns {ok, synced, version, files, nextcloud, skipped?, error?, step?, nc_error?}.
    Never raises. One in-process lock so standup / 06:05 / admin POST cannot overlap.
    ok means the local copy is current. synced means the local copy changed this run.
    """
    async with _SYNC_LOCK:
        try:
            return await _sync_kb_inner(force=force)
        except Exception as e:
            return _err("local write", str(e))
