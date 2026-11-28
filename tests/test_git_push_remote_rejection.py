"""git_push must return GitHub's rejection lines, not a credentials guess."""

import pytest

from src.tools import dev_tools as dt


def test_mask_url_signin_drops_userinfo():
    raw = "To https://ghp_secret@github.com/LucidPrinciples/lucid-cove.git"
    out = dt._mask_url_signin(raw)
    assert "ghp_secret" not in out
    assert out == "To https://github.com/LucidPrinciples/lucid-cove.git"
    nested = "https://user:token@example.com/path and https://x@host/y"
    masked = dt._mask_url_signin(nested)
    assert masked == "https://example.com/path and https://host/y"
    assert "@" not in masked


@pytest.mark.asyncio
async def test_git_push_returns_remote_rejection(monkeypatch):
    monkeypatch.setattr(dt, "_resolve_repo", lambda p: "/tmp/repo")
    monkeypatch.setattr(dt, "_is_github_origin", lambda r: False)
    push_err = (
        "Error (exit 1):\n"
        "remote: error: GH013: Resource not accessible by personal access token.\n"
        "! [remote rejected] stuart/x -> stuart/x "
        "(refusing to allow a Personal Access Token to create or update workflow "
        "without workflow scope)\n"
        "To https://ghp_secret@github.com/LucidPrinciples/lucid-cove.git"
    )

    async def fake_git(cmd, repo, timeout=30):
        if cmd.startswith("branch"):
            return "stuart/x"
        if cmd.startswith("rev-parse"):
            return "fatal: Needed a single revision"
        if cmd.startswith("rev-list"):
            return "3"
        if cmd.startswith("push"):
            return push_err
        if cmd.startswith("ls-remote"):
            return "(no output)"
        return "(no output)"

    monkeypatch.setattr(dt, "_run_git", fake_git)
    result = await dt.git_push.ainvoke({"project": "lucid-cove"})
    assert "remote:" in result
    assert "!" in result
    assert "Push reported success" not in result
    assert "no push credentials" not in result.lower()
    assert "ghp_secret" not in result
    assert "https://github.com" in result
    # Must not have called ls-remote after an Error push.
    # (fake_git would still answer, but verify_push must return before that.)


@pytest.mark.asyncio
async def test_git_push_error_does_not_hit_ls_remote(monkeypatch):
    monkeypatch.setattr(dt, "_resolve_repo", lambda p: "/tmp/repo")
    monkeypatch.setattr(dt, "_is_github_origin", lambda r: False)
    seen = []

    async def fake_git(cmd, repo, timeout=30):
        seen.append(cmd.split()[0])
        if cmd.startswith("branch"):
            return "stuart/x"
        if cmd.startswith("rev-parse"):
            return "fatal: Needed a single revision"
        if cmd.startswith("rev-list"):
            return "3"
        if cmd.startswith("push"):
            return "Error (exit 1):\nremote: GH013\n! [remote rejected] x"
        return "(no output)"

    monkeypatch.setattr(dt, "_run_git", fake_git)
    result = await dt.git_push.ainvoke({"project": "lucid-cove"})
    assert "remote:" in result
    assert "!" in result
    assert "ls-remote" not in seen


@pytest.mark.asyncio
async def test_git_push_clean_but_missing_ref_does_not_guess_credentials(monkeypatch):
    monkeypatch.setattr(dt, "_resolve_repo", lambda p: "/tmp/repo")
    monkeypatch.setattr(dt, "_is_github_origin", lambda r: False)

    async def fake_git(cmd, repo, timeout=30):
        if cmd.startswith("branch"):
            return "stuart/x"
        if cmd.startswith("rev-parse"):
            return "fatal: Needed a single revision"
        if cmd.startswith("rev-list"):
            return "3"
        if cmd.startswith("push"):
            return "Everything up-to-date"
        if cmd.startswith("ls-remote"):
            return "(no output)"
        return "(no output)"

    monkeypatch.setattr(dt, "_run_git", fake_git)
    result = await dt.git_push.ainvoke({"project": "lucid-cove"})
    assert "FAILED" in result
    assert "not found on origin" in result
    assert "no push credentials" not in result.lower()
    assert "Everything up-to-date" in result
