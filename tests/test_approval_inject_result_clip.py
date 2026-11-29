"""Failed approval injects must keep GitHub's rejection; success stays short."""

from src.dashboard.routes.home import _approval_inject_content


def test_failed_six_hundred_char_result_arrives_whole_with_bang_line():
    bang = (
        "! [remote rejected] stuart/git-push-remote-rejection-2026-11-28 -> "
        "stuart/git-push-remote-rejection-2026-11-28 (refusing to allow a "
        "Personal Access Token to create or update workflow without workflow scope)"
    )
    prefix = "Error (exit 1):\nTo https://github.com/org/repo.git\n"
    pad = 600 - len(prefix) - 1 - len(bang)
    assert pad > 0
    result = prefix + ("x" * pad) + "\n" + bang
    assert len(result) == 600
    assert result.splitlines()[-1] == bang

    msg = _approval_inject_content(
        request_id="req-1",
        tool_name="git_push",
        approved=True,
        result=result,
        success=False,
    )
    assert result in msg
    assert bang in msg
    assert msg.endswith("]")


def test_long_success_is_still_cut_at_200():
    result = "ok-" + ("y" * 500)
    assert len(result) > 200
    msg = _approval_inject_content(
        request_id="req-2",
        tool_name="git_push",
        approved=True,
        result=result,
        success=True,
    )
    assert result[:200] in msg
    assert result[:201] not in msg
    assert result not in msg
