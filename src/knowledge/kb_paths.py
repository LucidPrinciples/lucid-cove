"""Knowledge Base path resolution.

The Knowledge Base is hub-owned and published as a signed Drop. Each Cove
writes a local copy under ``{DATA_DIR}/knowledge-base`` (see kb_sync) and
reads that copy first. ``FRAMEWORK_DIR`` / ``SHARED_FRAMEWORK_DIR`` count
only when set in the process environment (the put-it-back override). The
repo-bundled folder is fallback for a new install before its first sync.

Resolving per call (rather than once at import) means a KB sync that lands
after startup is picked up without a container restart.
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

from src.env import env

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
_REPO_KB = _REPO_ROOT / "data" / "knowledge-base"        # founder/dev only; absent in public tree
_LOCAL_FRAMEWORK = _REPO_ROOT / "config" / "framework"   # last-resort local framework copy

VERSION_NAME = ".kb-version"
MANIFEST_NAME = ".kb-manifest.json"
SYNCED_AT_NAME = ".kb-synced-at"
NC_LAST_NAME = ".kb-nc-last"


def data_dir() -> Path:
    return Path(env("DATA_DIR") or "/app/data")


def local_kb_dir() -> Path:
    return data_dir() / "knowledge-base"


def local_kb_next() -> Path:
    return data_dir() / "knowledge-base.next"


def local_kb_prev() -> Path:
    return data_dir() / "knowledge-base.prev"


def nc_last_path() -> Path:
    return data_dir() / NC_LAST_NAME


def kb_rel_safe(rel: str) -> str | None:
    """Return a folder-relative path, or None if it would leave the tree."""
    raw = (rel or "").replace("\\", "/").strip()
    if not raw or raw.startswith("/") or raw.startswith("~"):
        return None
    path = Path(raw)
    if path.is_absolute() or ".." in path.parts:
        return None
    return path.as_posix().lstrip("/")


def is_complete_kb(folder: Path) -> bool:
    """True when folder holds a versioned set matching its recorded manifest."""
    try:
        if not folder.is_dir():
            return False
        version = (folder / VERSION_NAME).read_text(encoding="utf-8").strip()
        if not version:
            return False
        payload = json.loads((folder / MANIFEST_NAME).read_text(encoding="utf-8"))
        files = payload.get("files") if isinstance(payload, dict) else payload
        if not isinstance(files, list) or not files:
            return False
        for item in files:
            if isinstance(item, dict):
                rel = kb_rel_safe(item.get("path") or "")
            else:
                rel = kb_rel_safe(str(item))
            if not rel:
                return False
            if not (folder / rel).is_file():
                return False
        return True
    except (OSError, json.JSONDecodeError, TypeError, ValueError):
        return False


def heal_local_kb() -> Path | None:
    """If the live folder is missing, put a complete .prev back.

    Leftover .next / .prev are removed only when the live folder is complete.
    """
    live = local_kb_dir()
    prev = local_kb_prev()
    nxt = local_kb_next()
    if not live.exists() and is_complete_kb(prev):
        prev.rename(live)
    if is_complete_kb(live):
        for leftover in (nxt, prev):
            if leftover.exists():
                try:
                    if leftover.is_dir():
                        shutil.rmtree(leftover)
                    else:
                        leftover.unlink()
                except OSError:
                    pass
        return live
    if is_complete_kb(prev):
        return prev
    return None


def _env_override_dirs() -> list[Path]:
    """Directories from FRAMEWORK_DIR / SHARED_FRAMEWORK_DIR when actually set."""
    out = []
    for var in ("FRAMEWORK_DIR", "SHARED_FRAMEWORK_DIR"):
        val = env(var)
        if val:
            out.append(Path(val))
    return out


def _fallback_dirs() -> list[Path]:
    return [
        Path("/cove-core/data/knowledge-base"),
        _REPO_KB,
        _LOCAL_FRAMEWORK,
    ]


def kb_dir_candidates() -> list[Path]:
    """KB directories to try, highest priority first (de-duplicated)."""
    cands: list[Path] = []
    cands.extend(_env_override_dirs())
    live = local_kb_dir()
    prev = local_kb_prev()
    if is_complete_kb(live):
        cands.append(live)
    elif is_complete_kb(prev):
        cands.append(prev)
    cands.extend(_fallback_dirs())
    seen, out = set(), []
    for c in cands:
        s = str(c)
        if s not in seen:
            seen.add(s)
            out.append(c)
    return out


def resolve_kb_dir() -> Path:
    """First usable KB directory. If none exist, the top candidate (for clear logs)."""
    cands = kb_dir_candidates()
    live = local_kb_dir()
    prev = local_kb_prev()
    for c in cands:
        try:
            if c in (live, prev):
                if is_complete_kb(c):
                    return c
                continue
            if c.exists():
                return c
        except OSError:
            continue
    return cands[0]


def resolve_kb_source() -> tuple[Path, str]:
    """Resolved folder plus source: override | synced | fallback."""
    for d in _env_override_dirs():
        try:
            if d.exists():
                return d, "override"
        except OSError:
            continue
    live = local_kb_dir()
    prev = local_kb_prev()
    if is_complete_kb(live):
        return live, "synced"
    if is_complete_kb(prev):
        return prev, "synced"
    for d in _fallback_dirs():
        try:
            if d.exists():
                return d, "fallback"
        except OSError:
            continue
    return _fallback_dirs()[0], "fallback"


def resolve_kb_file(filename: str) -> Path:
    """First existing KB file across the candidate dirs. Else the top-candidate path."""
    cands = kb_dir_candidates()
    live = local_kb_dir()
    prev = local_kb_prev()
    for c in cands:
        p = c / filename
        try:
            if c in (live, prev) and not is_complete_kb(c):
                continue
            if p.exists():
                return p
        except OSError:
            continue
    return cands[0] / filename


def _nc_configured() -> bool:
    url = env("NEXTCLOUD_URL")
    password = env("NEXTCLOUD_ADMIN_PASSWORD")
    return bool(url) and bool(password)


def read_nc_last() -> str:
    if not _nc_configured():
        return "not_configured"
    try:
        val = nc_last_path().read_text(encoding="utf-8").strip()
        if val in ("ok", "up-to-date", "not_configured", "error", "unknown"):
            return val
    except OSError:
        pass
    return "unknown"


def write_nc_last(status: str) -> None:
    try:
        nc_last_path().parent.mkdir(parents=True, exist_ok=True)
        nc_last_path().write_text(status.strip() + "\n", encoding="utf-8")
    except OSError:
        pass


def kb_status() -> dict:
    """Facts a person, a route, a start log, and a host read all share."""
    folder, source = resolve_kb_source()
    live = local_kb_dir()
    complete = is_complete_kb(live) or (not live.exists() and is_complete_kb(local_kb_prev()))
    version = ""
    synced_at = ""
    if source == "synced":
        try:
            version = (folder / VERSION_NAME).read_text(encoding="utf-8").strip()
        except OSError:
            version = ""
        try:
            synced_at = (folder / SYNCED_AT_NAME).read_text(encoding="utf-8").strip()
        except OSError:
            synced_at = ""
    elif source == "fallback":
        version = "repo"
    return {
        "dir": str(folder),
        "source": source,
        "version": version,
        "synced_at": synced_at,
        "complete": complete,
        "nextcloud": read_nc_last(),
    }
