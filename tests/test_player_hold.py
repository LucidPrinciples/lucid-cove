"""Player: a phone holds the next song whole, so a song change needs no network."""

import json
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PANEL = ROOT / "src/dashboard/static/js/tuning-panel.js"
HARNESS = Path(__file__).resolve().parent / "player_hold_harness.js"


def _panel():
    return PANEL.read_text()


def test_hold_is_for_phones_and_waits_for_the_live_file():
    text = _panel()
    on = text[text.index("function _otHoldOn") : text.index("function _otDropHold")]
    assert "_otIsMobile()" in on
    assert "_otHoldBroken" in on
    maybe = text[text.index("function _otMaybeHold") : text.index("function _otStartHold")]
    for guard in ("_otOnEnded", "_otUpNextValid()", "otAudio.paused", "_otWantAudio", "_otSounding",
                  "_otLiveLoadInProgress()", "_otFullyBuffered()", "OT_HOLD_TRIES", "OT_HOLD_GAP_MS"):
        assert guard in maybe
    assert "setTimeout" not in maybe
    start = text[text.index("function _otStartHold") : text.index("function _otHoldBlob")]
    assert "new Audio" not in start
    assert "Range" not in start
    assert "gen !== _otHoldGen" in start
    assert "OT_HOLD_MAX_BYTES" in start


def test_hold_runs_from_media_events_not_page_timers():
    text = _panel()
    tick = text[text.index("addEventListener('timeupdate'") : text.index("function _otEnsureAudio")]
    assert tick.index("_otMaybeHold()") < tick.index("_otMaybeWarm()")
    playing = text[text.index("addEventListener('playing'") : text.index("addEventListener('waiting'")]
    assert playing.index("_otEnsureUpNext()") < playing.index("_otMaybeHold()")
    warm = text[text.index("function _otMaybeWarm") : text.index("function _otLogWarm")]
    assert "_otHoldCovers(_otUpNext)" in warm


def test_song_change_takes_the_held_copy_in_one_place():
    text = _panel()
    apply = text[text.index("function _otApplyTrackUI") : text.index("function _otSyncAllPlayers")]
    assert "_otTakeSrc(index)" in apply
    assert "otAudio.src = take.src" in apply
    assert "_otSetLiveHeld(take.held)" in apply
    assert "otGetAudioUrl(track)" not in apply[: apply.index("_otLogPlayer('load'")]
    assert text.count("URL.createObjectURL(") == 1
    take = text[text.index("function _otTakeSrc") : text.index("function _otSetLiveHeld")]
    assert "_otHold.url === url" in take
    assert "_otDropHold()" in take
    loaded = text[text.index("function _otTrackIsLoaded") : text.index("function _otStableStart")]
    assert "_otOnHeldCopy()" in loaded


def test_a_refused_held_copy_goes_to_the_network_without_a_timer():
    text = _panel()
    err = text[text.index("addEventListener('error'") : text.index("addEventListener('playing'")]
    held = err[err.index("_otOnHeldCopy()") : err.index("console.warn")]
    assert "_otHoldBroken = true" in held
    assert "_otRetrySameTrack()" in held
    assert "setTimeout" not in held
    retry = text[text.index("function _otRetrySameTrack") : text.index("function otSwapFile")]
    assert "_otSetLiveHeld(null)" in retry


def test_a_new_queue_and_a_stop_drop_the_hold():
    text = _panel()
    drop = text[text.index("function _otDropUpNext") : text.index("function _otHoldOn")]
    assert "_otDropHold()" in drop
    stop = text[text.index("function _otStopForFailures") : text.index("function _otResolveError")]
    assert "_otSetLiveHeld(null)" in stop
    assert "_otDropHold()" in stop


def test_player_hold_behavior():
    proc = subprocess.run(
        ["node", str(HARNESS)],
        capture_output=True,
        text=True,
        timeout=30,
        env={**os.environ, "PANEL": str(PANEL)},
    )
    assert proc.returncode == 0, proc.stderr
    assert json.loads(proc.stdout)["ok"] is True
