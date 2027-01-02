"""Tuner sessions: one long file through the one player, listed in sessions.json."""

import json
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "src" / "dashboard" / "static"
SHELL = STATIC / "tuner-app"
PANEL = STATIC / "js" / "tuning-panel.js"
APP_PY = ROOT / "src" / "dashboard" / "app.py"
HARNESS = Path(__file__).resolve().parent / "player_session_harness.js"


def _data():
    return json.loads((SHELL / "sessions.json").read_text())


def test_sessions_list_is_a_data_file():
    data = _data()
    panel = PANEL.read_text()
    assert data["base"] == "https://audio.lucidtuner.com/Sessions"
    sessions = data["sessions"]
    assert len(sessions) >= 1
    assert len({s["id"] for s in sessions}) == len(sessions)
    assert [s["id"] for s in sessions if s["free"]] == ["morning"]
    for s in sessions:
        assert s["id"] == s["id"].lower() and " " not in s["id"]
        assert s["name"] and s["collection"] and s["style"]
        assert s["intended"].startswith("Intended for ")
        assert "aimed" not in s["intended"].lower()
        assert s["tones"] == s["folder"] + "_Tones.mp3"
        assert s["music"] == s["folder"] + "_No_Tones.mp3"
        assert s["tones"] != s["music"]
        assert " " not in s["folder"] + s["tones"] + s["music"]
        starts = [song["start"] for song in s["songs"]]
        assert starts[0] == 0
        assert starts == sorted(starts) and len(set(starts)) == len(starts)
        assert starts[-1] < s["seconds"]
        assert abs(s["minutes"] - s["seconds"] / 60) <= 0.5
        for song in s["songs"]:
            if s.get("instrumental"):
                # Music made without words: its parts are numbered, never named for a song.
                assert song["title"].startswith("Part ") and "'" + song["title"] + "'" not in panel
            else:
                assert "'" + song["title"] + "'" in panel, song["title"]
        if s.get("instrumental"):
            assert s.get("note") == "no words"
    for row in data.get("coming", []):
        assert row["name"] and row["intended"].startswith("Intended for ")


def test_sessions_has_its_place_in_the_top_bar_and_the_routes():
    html = (SHELL / "index.html").read_text()
    house = (SHELL / "house.js").read_text()
    tuner = (SHELL / "tuner.js").read_text()
    nav = html[html.index('class="top-nav"') : html.index('class="top-end"')]
    assert nav.index('data-nav="tune"') < nav.index('data-nav="playlists"') < nav.index('data-nav="sessions"')
    assert '<a href="/sessions" data-nav="sessions">Sessions</a>' in nav
    assert 'path === "/sessions" || path.indexOf("/sessions/") === 0' in house
    assert 'path.startsWith("/sessions/")' in house
    assert "window.ltSessions.livePath()" in house
    assert "window.ltSessions.paintHome()" in house
    assert "window.loadSessionsTab()" in tuner
    src = APP_PY.read_text()
    assert '"/sessions"' in src
    assert '"/sessions/{session_id}"' in src


def test_session_screens_are_in_the_shell():
    html = (SHELL / "index.html").read_text()
    for needle in (
        'id="panel-sessions"',
        'id="sessions-menu"',
        'id="sessions-list"',
        'id="session-view"',
        'id="session-play"',
        'id="session-steps"',
        'id="session-tones"',
        'id="session-end"',
        'id="session-end-field"',
        'id="session-end-tune"',
        'id="session-end-again"',
        'id="homeSession"',
        'id="homeSessions"',
        ">All sessions<",
        ">Open the Field Tuning<",
        "/static/tuner-app/sessions.css",
    ):
        assert needle in html, needle
    assert 'role="switch" id="session-tones"' in html
    assert "Tones need headphones, one ear each." in html
    assert html.index("/static/js/tuning-panel.js") < html.index("/static/tuner-app/sessions.js")
    assert html.index("/static/tuner-app/sessions.js") < html.index("/static/tuner-app/house.js")
    assert (SHELL / "sessions.css").is_file()


def test_session_plays_through_the_one_player():
    js = (SHELL / "sessions.js").read_text()
    assert "new Audio" not in js
    assert "<audio" not in js
    assert 'source: "session"' in js
    assert "otSetPlaylist([trackFor(s, tones)]" in js
    assert "onStep: onStep" in js and "onEnded: onEnded" in js
    assert "otSwapFile(trackFor(s, !!next))" in js
    assert 'window.ltAccountKey(LAST_KEY)' in js
    assert "window.MC.tier.level >= 5" in js
    assert "window.showUpgradeModal()" in js
    assert "_tfCanTuneAgain(used)" in js
    assert "innerHTML = s." not in js and "innerHTML = song" not in js


def test_player_hooks_for_a_file_with_parts():
    text = PANEL.read_text()
    assert "let _otOnStep = null;" in text
    assert "let _otOnEnded = null;" in text
    setter = text[text.index("function otSetPlaylist") : text.index("function _otDisplayTrackInfo")]
    assert "_otOnStep = opts.onStep || null;" in setter
    assert "_otOnEnded = opts.onEnded || null;" in setter
    init = text[text.index("async function otInitPlayer") : text.index("function _otPrepAudioEl")]
    assert "_otOnStep = null;" in init and "_otOnEnded = null;" in init
    ended = text[text.index("addEventListener('ended'") : text.index("addEventListener('play'")]
    assert ended.index("if (_otOnEnded)") < ended.index("otNext(true)")
    nxt = text[text.index("function otNext") : text.index("function otPrev")]
    assert "fromEngine !== true && _otOnStep && _otOnStep(1)" in nxt
    prev = text[text.index("function otPrev") : text.index("function otSetVolume")]
    assert prev.index("_otOnStep(-1)") < prev.index("otAudio.currentTime > 3")
    pre = text[text.index("function _otPreloadIndexTrack") : text.index("function _otCancelPreload")]
    assert "if (index === otIndex) return;" in pre
    swap = text[text.index("function otSwapFile") : text.index("function _otStopForFailures")]
    assert ".load()" not in swap
    assert "_otWithSrcChange" in swap


def test_session_files_follow_the_build_version():
    src = APP_PY.read_text()
    stamp = src[src.index('tuner_path = static_dir / "tuner-app" / "index.html"') : src.index("html = html.replace(rel")]
    html = (SHELL / "index.html").read_text()
    for rel in ("/static/tuner-app/sessions.css", "/static/tuner-app/sessions.js"):
        assert '"' + rel + '"' in stamp, rel
        assert html.count(rel) == 1
    js = (SHELL / "sessions.js").read_text()
    assert 'cache: "no-cache"' in js[js.index("function load()") : js.index("async function tierReady")]


def test_mini_player_bar_is_a_scrubber_clear_of_the_buttons():
    html = (SHELL / "index.html").read_text()
    house = (SHELL / "house.js").read_text()
    css = (SHELL / "house.css").read_text()
    mini = html[html.index('id="miniPlayer"') : html.index('id="drop-overlay"')]
    assert 'id="mpScrub" role="slider"' in mini
    assert mini.index('id="mpScrub"') < mini.index('id="mpProgress"') < mini.index('id="mpScrubGhost"') < mini.index('class="mp-info"')
    assert 'e.target.closest(".mp-scrub")' in house
    for name in ("pointerdown", "pointermove", "pointerup", "pointercancel"):
        assert 'scrub.addEventListener("' + name + '"' in house, name
    assert "a.currentTime = Math.min(Math.max(0, seconds)" in house
    assert "touch-action: none;" in css
    assert "padding-top: 22px;" in css


def test_session_marks_follow_the_account():
    js = (SHELL / "sessions.js").read_text()
    adapter = (SHELL / "adapter.js").read_text()
    mark = js[js.index("function lockBadge") : js.index("function menuRow")]
    assert "if (isPro()) return null;" in mark
    assert 'lockBadge("ss-badge ss-badge-lock")' in mark
    assert 'if (!canPlay(s)) card.append(lockBadge("home-lock"));' in js
    assert "open ? PLAY_SVG : LOCK_BIG_SVG" in js
    assert '"pro-badge"' not in js
    assert 'document.dispatchEvent(new Event("lt:tier"))' in adapter
    assert 'document.addEventListener("lt:tier"' in js
    assert ".ss-badge-lock" in (SHELL / "sessions.css").read_text()
    assert "#pane-app .home-lock" in (SHELL / "free-tuner.css").read_text()


def test_tier_is_read_again_when_the_app_comes_back():
    js = (SHELL / "adapter.js").read_text()
    assert "window.MCReady = loadPresence();" in js
    assert 'document.addEventListener("visibilitychange", rereadPresence);' in js
    assert 'window.addEventListener("pageshow", rereadPresence);' in js
    assert "if (document.hidden) return;" in js


def test_pro_window_names_sessions():
    js = (SHELL / "adapter.js").read_text()
    assert "Pro is unlimited Tune and every session." in js
    assert "Free is one Tune a day." in js


def test_session_words_have_no_long_dashes():
    for path in (SHELL / "sessions.js", SHELL / "sessions.json", SHELL / "sessions.css"):
        text = path.read_text()
        assert "\u2014" not in text and "\u2013" not in text, path.name
    html = (SHELL / "index.html").read_text()
    panel = html[html.index('id="panel-sessions"') : html.index('id="panel-deeper"')]
    assert "\u2014" not in panel and "\u2013" not in panel


def test_session_player_behavior():
    proc = subprocess.run(
        ["node", str(HARNESS)],
        capture_output=True,
        text=True,
        timeout=20,
        env={**os.environ, "PANEL": str(PANEL)},
    )
    assert proc.returncode == 0, proc.stderr
    assert json.loads(proc.stdout)["ok"] is True
