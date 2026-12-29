"""Player: a start the phone interrupts is asked again; a sounding file is not reloaded."""

import json
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "src/dashboard/static"
PANEL = STATIC / "js/tuning-panel.js"
HARNESS = Path(__file__).resolve().parent / "player_start_harness.js"


def _panel():
    return PANEL.read_text()


def test_listener_pause_goes_through_one_function():
    text = _panel()
    pause = text[text.index("function otPause") : text.index("function _otRetryStart")]
    assert pause.index("_otWantAudio = false") < pause.index("otAudio.pause()")
    assert "_otEndStart()" in pause
    assert "_otVoidPlays()" in pause
    toggle = text[text.index("function otTogglePlay") : text.index("function otNext")]
    assert "otPause()" in toggle
    assert "otAudio.pause()" not in toggle
    session = text[text.index("ms.setActionHandler('pause'") : text.index("ms.setActionHandler('previoustrack'")]
    assert "otPause()" in session
    assert "otAudio.pause()" not in session
    house = (STATIC / "tuner-app/house.js").read_text()
    stop = house[house.index("function pauseHouseAudio") : house.index("function closeReflect")]
    assert "otPause()" in stop
    flow = (STATIC / "js/tune-flow.js").read_text()
    fresh = flow[flow.index("function _tfStopAudio") : flow.index("function _tfStopAudio") + 700]
    assert "otPause()" in fresh


def test_pause_handler_reads_the_element_before_deciding():
    text = _panel()
    pause = text[text.index("addEventListener('pause'") : text.index("addEventListener('error'")]
    stale = pause.index("if (!otAudio.paused)")
    start = pause.index("_otStartPending && _otWantAudio && !otAudio.ended")
    hold = pause.index("_otHoldUserPause")
    real = pause.index("_otWantAudio = false")
    assert stale < start < hold < real
    interrupted = pause[start:hold]
    assert "_otRetryStart('pause')" in interrupted
    assert "_otArmStartRetry()" in interrupted
    assert "_otWantAudio = false" not in interrupted


def test_start_retry_is_one_guarded_function():
    text = _panel()
    retry = text[text.index("function _otRetryStart") : text.index("function _otArmStartRetry")]
    for guard in ("_otStartPending", "_otWantAudio", "otAudio.paused", "otAudio.ended",
                  "OT_START_TRIES", "OT_START_GAP_MS"):
        assert guard in retry
    assert "setTimeout" not in retry
    arm = text[text.index("function _otArmStartRetry") : text.index("function _otWithSrcChange")]
    assert "seq !== _otStartSeq" in arm
    assert "_otRetryStart('timer')" in arm
    assert ".play()" not in arm
    # The player has one place that asks the element to play.
    assert text.count("otAudio.play()") == 1
    for trigger in ("_otRetryStart('loadedmetadata')", "_otRetryStart('canplay')", "_otRetryStart('stalled')"):
        assert text.count(trigger) == 1
    playing = text[text.index("addEventListener('playing'") : text.index("addEventListener('waiting'")]
    assert "_otEndStart()" in playing
    src_change = text[text.index("function _otWithSrcChange") : text.index("function _otReleaseSrcPause")]
    assert "_otVoidPlays()" in src_change
    assert "_otEndStart()" in src_change


def test_only_the_newest_play_request_changes_state():
    text = _panel()
    play = text[text.index("function _otPlayCurrent") : text.index("function _otRecoverPlaybackIfNeeded")]
    assert "const gen = ++_otPlayGen" in play
    assert play.count("if (gen !== _otPlayGen) return;") == 2
    blocked = play[play.index(".catch(") :]
    assert blocked.index("_otLogPlayer('play-blocked'") < blocked.index("if (gen !== _otPlayGen) return;")
    assert blocked.index("if (gen !== _otPlayGen) return;") < blocked.index("_otNeedsResume = true")


def test_stall_watch_reads_the_playhead():
    text = _panel()
    quiet = text[text.index("function _otOnStallQuiet") : text.index("function _otRetrySameTrack")]
    assert "_otPlayhead() > pos + 0.05" in quiet
    assert "otAudio.readyState >= 3" in quiet
    assert quiet.index("'sounding'") < quiet.index("'growing'") < quiet.index("_otRetrySameTrack()")
    assert "_otStallMark" not in text
    watch = text[text.index("function _otWatchStall") : text.index("function _otOnStallQuiet")]
    assert "kind === 'waiting'" in watch


def test_log_rows_carry_paused_and_position():
    text = _panel()
    assert "\\tnetworkState\\tpaused\\tpos'" in text
    log = text[text.index("function _otLogPlayer") : text.index("function _otLoadPlayerLog")]
    assert "entry.paused" in log
    assert "entry.pos" in log


def test_player_start_behavior():
    proc = subprocess.run(
        ["node", str(HARNESS)],
        capture_output=True,
        text=True,
        timeout=30,
        env={**os.environ, "PANEL": str(PANEL)},
    )
    assert proc.returncode == 0, proc.stderr
    assert json.loads(proc.stdout)["ok"] is True
