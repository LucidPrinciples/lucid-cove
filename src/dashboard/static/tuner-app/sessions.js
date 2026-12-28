/* Sessions: music with tones underneath. One long file through the one player.
   The list is sessions.json. A new session is a new row there, not code. */
(function () {
  const DATA_URL = "/static/tuner-app/sessions.json";
  const LAST_KEY = "lt_last_session";
  const ARTWORK = "/static/tuner-app/icon-512.png";
  const PLAY_SVG =
    '<svg viewBox="0 0 24 24" width="22" height="22" fill="currentColor" aria-hidden="true"><path d="M8 5.5v13l11-6.5z"/></svg>';
  const PAUSE_SVG =
    '<svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" aria-hidden="true"><path d="M8 5v14M16 5v14"/></svg>';
  const MOON_SVG =
    '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z"/></svg>';
  const LOCK_SVG =
    '<svg viewBox="0 0 24 24" width="11" height="11" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="5" y="11" width="14" height="9" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/></svg>';
  const LOCK_BIG_SVG =
    '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="5" y="11" width="14" height="9" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/></svg>';
  const WORDS = {
    loadFail: "Couldn't load sessions.",
    lastKicker: "Your last session",
    firstKicker: "Start here",
    nowKicker: "Playing now",
    tonesOn: "On",
    tonesOff: "Off, music only",
    free: "FREE",
    pro: "PRO",
    freeToday: "FREE TODAY",
    fieldKicker: "Today's tuning for everyone",
  };

  let data = null;
  let loading = null;
  let openId = "";
  let endedId = "";
  let nowSong = -1;
  let paintedSong = -2;
  let pendingSeek = null;

  function $(id) { return document.getElementById(id); }

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text != null) node.textContent = text;
    return node;
  }

  function load() {
    if (data) return Promise.resolve(data);
    if (loading) return loading;
    // Always ask the server. The list has no version in its address.
    loading = fetch(DATA_URL, { credentials: "same-origin", cache: "no-cache" })
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => {
        if (d && Array.isArray(d.sessions) && d.sessions.length) data = d;
        loading = null;
        return data;
      })
      .catch(() => {
        loading = null;
        return null;
      });
    return loading;
  }

  async function tierReady() {
    try {
      if (window.MCReady) {
        await Promise.race([
          window.MCReady,
          new Promise((resolve) => setTimeout(resolve, 3000)),
        ]);
      }
    } catch (_) {}
  }

  function byId(id) {
    if (!data || !id) return null;
    return data.sessions.find((s) => s.id === id) || null;
  }

  function isPro() {
    return !!(window.MC && window.MC.tier && window.MC.tier.level >= 5);
  }

  function canPlay(s) {
    return !!(s && (s.free || isPro()));
  }

  function lastKey() {
    return (typeof window.ltAccountKey === "function")
      ? window.ltAccountKey(LAST_KEY)
      : LAST_KEY;
  }

  function readLast() {
    try {
      const raw = localStorage.getItem(lastKey());
      const v = raw ? JSON.parse(raw) : null;
      return v && typeof v === "object" && !Array.isArray(v) ? v : {};
    } catch (_) {
      return {};
    }
  }

  function saveLast(next) {
    try {
      localStorage.setItem(lastKey(), JSON.stringify(Object.assign({}, readLast(), next)));
    } catch (_) {}
  }

  function tonesOn() {
    return readLast().tones !== false;
  }

  function trackFor(s, tones) {
    return {
      title: s.name,
      filename: tones ? s.tones : s.music,
      folder: s.folder,
      cdnBase: data.base,
      principle: "",
      sessionId: s.id,
      tones: !!tones,
    };
  }

  function audio() {
    try {
      return (typeof otAudio !== "undefined") ? otAudio : null;
    } catch (_) {
      return null;
    }
  }

  function liveTrack() {
    try {
      if (typeof _otSource === "undefined" || _otSource !== "session") return null;
      const t = otTracks && otTracks[otIndex];
      return t && t.sessionId ? t : null;
    } catch (_) {
      return null;
    }
  }

  function liveId() {
    const t = liveTrack();
    return t ? t.sessionId : "";
  }

  function isPlaying() {
    const a = audio();
    return !!(liveTrack() && a && a.src && !a.paused && !a.ended);
  }

  function songIndexAt(s, t) {
    const songs = (s && s.songs) || [];
    let at = 0;
    for (let i = 0; i < songs.length; i++) {
      if (t + 0.05 >= songs[i].start) at = i;
    }
    return at;
  }

  function metaLine(s, long) {
    return [long ? s.style : (s.style_short || s.style), s.note, s.minutes + " min"]
      .filter(Boolean)
      .join(" · ");
  }

  function dayColor() {
    try {
      const c = getComputedStyle(document.documentElement).getPropertyValue("--freq-primary").trim();
      return /^#[0-9a-f]{6}$/i.test(c) ? c : "";
    } catch (_) {
      return "";
    }
  }

  // ── The player's side ────────────────────────────────────────────────────

  function nowPlaying(s, i) {
    const song = (s.songs && s.songs[i]) || null;
    const mpTitle = $("mpTitle");
    const mpFreq = $("mpFreq");
    if (mpTitle) mpTitle.textContent = s.name;
    if (mpFreq) mpFreq.textContent = song ? song.title : "";
    if (!("mediaSession" in navigator) || typeof MediaMetadata !== "function") return;
    try {
      navigator.mediaSession.metadata = new MediaMetadata({
        title: song ? song.title : s.name,
        artist: s.name + " · Lucid Tuner",
        album: [s.collection, s.style].filter(Boolean).join(", "),
        artwork: [{ src: location.origin + ARTWORK, sizes: "512x512", type: "image/png" }],
      });
    } catch (_) {}
  }

  function tick() {
    const t = liveTrack();
    const a = audio();
    if (!t || !a) return;
    const s = byId(t.sessionId);
    if (!s) return;
    if (endedId === s.id && !a.paused && !a.ended) {
      endedId = "";
      if (openId === s.id) showViews(s);
    }
    const i = songIndexAt(s, a.currentTime || 0);
    if (i !== nowSong) {
      nowSong = i;
      nowPlaying(s, i);
    }
    if (openId === s.id) {
      paintSteps(s);
      paintPlayButton(s);
    }
  }

  function bind(a) {
    if (!a || a._ltSessionBound) return;
    a._ltSessionBound = true;
    ["timeupdate", "seeked", "play", "playing", "pause", "loadedmetadata"].forEach((name) => {
      a.addEventListener(name, (ev) => {
        if (ev.target !== audio() || !liveTrack()) return;
        if (name === "loadedmetadata" && pendingSeek != null) {
          const to = pendingSeek;
          pendingSeek = null;
          try { a.currentTime = to; } catch (_) {}
        }
        tick();
      });
    });
  }

  function seekTo(seconds) {
    const a = audio();
    if (!a) return;
    try { a.currentTime = seconds; } catch (_) {}
    if (typeof otUpdateProgressUI === "function") otUpdateProgressUI();
    tick();
  }

  // Next and previous on the mini-player, the lock screen and the car step
  // through the songs inside the file.
  function onStep(direction) {
    const t = liveTrack();
    const a = audio();
    if (!t || !a) return false;
    const s = byId(t.sessionId);
    if (!s || !s.songs || !s.songs.length) return false;
    const at = a.currentTime || 0;
    const i = songIndexAt(s, at);
    if (direction > 0) {
      if (i < s.songs.length - 1) seekTo(s.songs[i + 1].start);
      return true;
    }
    const back = (i === 0 || at - s.songs[i].start > 3) ? i : i - 1;
    seekTo(s.songs[back].start);
    return true;
  }

  function onTrack(track) {
    const s = track && byId(track.sessionId);
    if (!s) return;
    const a = audio();
    nowSong = songIndexAt(s, (a && a.currentTime) || 0);
    nowPlaying(s, nowSong);
  }

  function onEnded(track) {
    const s = track && byId(track.sessionId);
    if (!s) return;
    endedId = s.id;
    nowSong = -1;
    paintedSong = -2;
    if (openId === s.id) showViews(s);
    paintHome();
  }

  function start(id) {
    const s = byId(id);
    if (!s || typeof otSetPlaylist !== "function") return false;
    if (!canPlay(s)) {
      if (typeof window.showUpgradeModal === "function") window.showUpgradeModal();
      return false;
    }
    const a = audio();
    if (liveId() === s.id && a && a.src && endedId !== s.id && !a.ended) {
      if (a.paused && typeof otTogglePlay === "function") otTogglePlay();
      return true;
    }
    endedId = "";
    nowSong = -1;
    paintedSong = -2;
    const tones = tonesOn();
    saveLast({ id: s.id, tones: tones });
    otSetPlaylist([trackFor(s, tones)], {
      autoplay: true,
      source: "session",
      label: s.name,
      freqColor: dayColor() || undefined,
      onTrackChange: onTrack,
      onStep: onStep,
      onEnded: onEnded,
    });
    bind(audio());
    if (openId === s.id) showViews(s);
    paintHome();
    return true;
  }

  function openAndPlay(id) {
    const s = byId(id);
    if (!s) return;
    if (!start(id)) return;
    if (typeof window.lchGoto === "function") window.lchGoto("/sessions/" + id);
  }

  function setTones(next) {
    saveLast({ tones: !!next });
    paintTones();
    paintHome();
    const t = liveTrack();
    const a = audio();
    if (!t || !a || typeof otSwapFile !== "function") return;
    const s = byId(t.sessionId);
    if (!s || t.tones === !!next) return;
    if (a.ended || endedId === s.id) {
      try { a.currentTime = 0; } catch (_) {}
    }
    otSwapFile(trackFor(s, !!next));
  }

  // ── The Sessions menu ────────────────────────────────────────────────────

  // A mark says what a tap will do for this person. Without Pro: FREE plays,
  // a lock with PRO opens the Pro window. With Pro there are no marks: every
  // session plays.
  function lockBadge(cls) {
    const b = el("span", cls);
    b.innerHTML = LOCK_SVG;
    b.append(el("span", "", WORDS.pro));
    return b;
  }

  function badge(s) {
    if (isPro()) return null;
    return s.free
      ? el("span", "ss-badge ss-badge-free", WORDS.free)
      : lockBadge("ss-badge ss-badge-lock");
  }

  function menuRow(s) {
    const open = canPlay(s);
    const row = el("button", "ss-row" + (s.free ? " ss-row-free" : "") + (open ? "" : " ss-row-locked"));
    row.type = "button";
    row.setAttribute("data-session", s.id);
    const play = el("span", "ss-row-play");
    play.innerHTML = open ? PLAY_SVG : LOCK_BIG_SVG;
    const text = el("span", "ss-row-text");
    const top = el("span", "ss-row-top");
    const mark = badge(s);
    top.append(el("span", "ss-row-name", s.name));
    if (mark) top.append(mark);
    text.append(
      top,
      el("span", "ss-row-intended", s.intended || ""),
      el("span", "ss-row-meta", metaLine(s, true))
    );
    row.append(play, text);
    return row;
  }

  function comingRow(c) {
    const row = el("div", "ss-row ss-row-coming");
    const mark = el("span", "ss-row-play");
    mark.innerHTML = MOON_SVG;
    const text = el("span", "ss-row-text");
    text.append(
      el("span", "ss-row-name", c.name || ""),
      el("span", "ss-row-intended", c.intended || ""),
      el("span", "ss-row-meta", c.note || "")
    );
    row.append(mark, text);
    return row;
  }

  function paintMenu() {
    const list = $("sessions-list");
    if (!list || !data) return;
    list.replaceChildren();
    data.sessions.forEach((s) => list.append(menuRow(s)));
    (data.coming || []).forEach((c) => list.append(comingRow(c)));
  }

  // ── One session ──────────────────────────────────────────────────────────

  function paintTones() {
    const on = tonesOn();
    const btn = $("session-tones");
    const state = $("session-tones-state");
    if (btn) {
      btn.setAttribute("aria-checked", on ? "true" : "false");
      btn.classList.toggle("is-on", on);
      btn.style.setProperty("--toggle-on", "var(--daily-freq, var(--freq-primary, #5ce1e6))");
    }
    if (state) state.textContent = on ? WORDS.tonesOn : WORDS.tonesOff;
  }

  function paintPlayButton(s) {
    const btn = $("session-play");
    if (!btn) return;
    const on = !!(s && liveId() === s.id && isPlaying());
    const want = on ? "pause" : "play";
    if (btn.getAttribute("data-state") === want) return;
    btn.setAttribute("data-state", want);
    btn.innerHTML = on ? PAUSE_SVG : PLAY_SVG;
    btn.setAttribute("aria-label", on ? "Pause" : "Play");
  }

  function paintSteps(s, force) {
    const list = $("session-steps");
    if (!list) return;
    const live = liveId() === s.id && endedId !== s.id;
    const a = audio();
    const now = live ? songIndexAt(s, (a && a.currentTime) || 0) : -1;
    if (!force && now === paintedSong) return;
    paintedSong = now;
    const items = list.querySelectorAll(".ss-step");
    items.forEach((li, i) => {
      li.classList.toggle("is-done", now > i);
      li.classList.toggle("is-now", now === i);
      const count = li.querySelector(".ss-step-count");
      if (count) count.textContent = now === i ? (i + 1) + " of " + items.length : "";
      if (now === i) li.setAttribute("aria-current", "step");
      else li.removeAttribute("aria-current");
    });
  }

  function paintSession(s) {
    const name = $("session-name");
    const intended = $("session-intended");
    const meta = $("session-meta");
    const list = $("session-steps");
    if (name) name.textContent = s.name;
    if (intended) intended.textContent = s.intended || "";
    if (meta) meta.textContent = [s.collection, s.style, s.note, s.minutes + " min"].filter(Boolean).join(" · ");
    if (list) {
      list.replaceChildren();
      (s.songs || []).forEach((song, i) => {
        const li = el("li", "ss-step");
        const btn = el("button", "ss-step-btn");
        btn.type = "button";
        btn.setAttribute("data-step", String(i));
        btn.append(
          el("span", "ss-step-mark"),
          el("span", "ss-step-title", song.title || ""),
          el("span", "ss-step-count", "")
        );
        li.append(btn);
        list.append(li);
      });
    }
    paintSteps(s, true);
    paintTones();
    const play = $("session-play");
    if (play) play.removeAttribute("data-state");
    paintPlayButton(s);
  }

  // ── The end of a session leads to the tuning ─────────────────────────────

  async function loadTuneCount() {
    try {
      if (typeof tuneFlow === "undefined" || !tuneFlow) return;
      if (tuneFlow.todayCount !== 0 || tuneFlow.tuningData) return;
      if (typeof _tfIsPersonalTuneToday !== "function") return;
      const resp = await fetch("/api/tuning/history?limit=20", { credentials: "same-origin" });
      const body = await resp.json();
      const rows = (body && body.sessions) || body || [];
      if (Array.isArray(rows)) {
        tuneFlow.todayCount = rows.filter((t) => _tfIsPersonalTuneToday(t)).length;
      }
    } catch (_) {}
  }

  // One free Tune a day. Pro always has it.
  function tuneState() {
    if (isPro()) return "pro";
    try {
      const used = (typeof tuneFlow !== "undefined" && tuneFlow && tuneFlow.todayCount) || 0;
      if (typeof _tfCanTuneAgain === "function" && !_tfCanTuneAgain(used)) return "used";
    } catch (_) {}
    return "free";
  }

  function paintTuneBadge() {
    const b = $("session-end-tune-badge");
    if (!b) return;
    const state = tuneState();
    b.hidden = state === "pro";
    b.replaceChildren();
    if (state === "used") {
      b.innerHTML = LOCK_SVG;
      b.append(el("span", "", WORDS.pro));
    } else {
      b.textContent = WORDS.freeToday;
    }
    b.className = "ss-badge " + (state === "used" ? "ss-badge-lock" : "ss-badge-free");
  }

  function signalWords(raw) {
    const s = String(raw || "").replace(/_/g, " ").trim();
    if (!s) return "";
    return /signal$/i.test(s) ? s : s + " Signal";
  }

  async function paintEnd(s) {
    const name = $("session-end-name");
    const meta = $("session-end-meta");
    const kicker = $("session-end-kicker");
    const freq = $("session-end-freq");
    const triad = $("session-end-triad");
    if (name) name.textContent = s.name;
    if (meta) meta.textContent = s.minutes + " min · tones " + (tonesOn() ? "on" : "off");
    if (kicker) kicker.textContent = WORDS.fieldKicker;
    const pill = $("freq-text");
    if (freq) freq.textContent = (pill && pill.textContent) || "";
    if (triad) triad.textContent = "";
    paintTuneBadge();
    let drop = null;
    if (typeof _tfFetchLatestDropTuning === "function") {
      try { drop = await _tfFetchLatestDropTuning(); } catch (_) {}
    }
    if (drop && drop.frequency) {
      if (freq) freq.textContent = drop.frequency;
      if (triad) triad.textContent = [drop.principle, signalWords(drop.signal_type)].filter(Boolean).join(" · ");
    }
    await tierReady();
    await loadTuneCount();
    paintTuneBadge();
  }

  // ── Which view shows ─────────────────────────────────────────────────────

  function pathId() {
    const m = /^\/sessions\/([a-z0-9-]+)\/?$/.exec(location.pathname);
    return m ? m[1] : "";
  }

  function showViews(s) {
    const menu = $("sessions-menu");
    const one = $("session-view");
    const end = $("session-end");
    if (!menu || !one || !end) return;
    const ended = !!(s && endedId === s.id);
    menu.hidden = !!s;
    one.hidden = !s || ended;
    end.hidden = !ended;
    if (!s) paintMenu();
    else if (ended) paintEnd(s);
    else paintSession(s);
  }

  async function loadTab() {
    const list = $("sessions-list");
    const d = await load();
    if (!d) {
      openId = "";
      const menu = $("sessions-menu");
      const one = $("session-view");
      const end = $("session-end");
      if (menu) menu.hidden = false;
      if (one) one.hidden = true;
      if (end) end.hidden = true;
      if (list) list.textContent = WORDS.loadFail;
      return;
    }
    await tierReady();
    const s = byId(pathId());
    openId = s ? s.id : "";
    paintedSong = -2;
    showViews(s);
  }

  // ── Home ─────────────────────────────────────────────────────────────────

  function homeCard(s) {
    const card = el("button", "home-session-card");
    card.type = "button";
    card.setAttribute("data-session", s.id);
    if (!canPlay(s)) card.append(lockBadge("home-lock"));
    card.append(
      el("span", "home-session-card-name", s.name),
      el("span", "home-session-card-meta", metaLine(s, false))
    );
    return card;
  }

  async function paintHome() {
    const card = $("homeSession");
    const grid = $("homeSessions");
    if (!card && !grid) return;
    const d = await load();
    if (!d) return;
    await tierReady();
    const last = readLast();
    const live = liveTrack();
    const main = byId(live ? live.sessionId : last.id)
      || d.sessions.find((s) => s.free)
      || d.sessions[0];
    if (card) {
      const kicker = $("homeSessionKicker");
      const name = $("homeSessionName");
      const meta = $("homeSessionMeta");
      if (kicker) {
        kicker.textContent = (live && isPlaying())
          ? WORDS.nowKicker
          : (byId(last.id) ? WORDS.lastKicker : WORDS.firstKicker);
      }
      if (name) name.textContent = main.name;
      if (meta) meta.textContent = metaLine(main, false) + " · tones " + (tonesOn() ? "on" : "off");
      card.setAttribute("data-session", main.id);
      card.hidden = false;
    }
    if (grid) {
      grid.replaceChildren();
      d.sessions.filter((s) => s.id !== main.id).slice(0, 2).forEach((s) => grid.append(homeCard(s)));
    }
  }

  // ── Clicks ───────────────────────────────────────────────────────────────

  document.addEventListener("click", (e) => {
    const pick = e.target.closest("button[data-session]");
    if (pick) {
      openAndPlay(pick.getAttribute("data-session"));
      return;
    }
    const step = e.target.closest("#session-steps button[data-step]");
    if (step) {
      const s = byId(openId);
      const song = s && s.songs && s.songs[Number(step.getAttribute("data-step"))];
      if (!song) return;
      if (liveId() === s.id && endedId !== s.id) {
        seekTo(song.start);
        return;
      }
      if (!start(s.id)) return;
      const a = audio();
      if (a && a.readyState >= 1 && song.start > 0) seekTo(song.start);
      else if (song.start > 0) pendingSeek = song.start;
    }
  });

  $("session-play")?.addEventListener("click", () => {
    const s = byId(openId);
    if (!s) return;
    if (liveId() === s.id && endedId !== s.id && typeof otTogglePlay === "function") {
      otTogglePlay();
      return;
    }
    start(s.id);
  });

  $("session-tones")?.addEventListener("click", () => setTones(!tonesOn()));

  $("session-end-field")?.addEventListener("click", () => {
    $("freq-badge")?.click();
  });

  $("session-end-tune")?.addEventListener("click", () => {
    if (typeof tuneNow === "function") {
      tuneNow();
      return;
    }
    if (typeof window.lchGoto === "function") window.lchGoto("/tune");
  });

  $("session-end-again")?.addEventListener("click", () => {
    if (openId) start(openId);
  });

  // The account's tier was read again (the app came back to the front).
  document.addEventListener("lt:tier", () => {
    if (!data) return;
    const menu = $("sessions-menu");
    if (menu && !menu.hidden && document.getElementById("panel-sessions") && !document.getElementById("panel-sessions").hidden) paintMenu();
    paintTuneBadge();
    paintHome();
  });

  window.loadSessionsTab = loadTab;
  window.ltSessions = {
    paintHome: paintHome,
    livePath: function () {
      const id = liveId();
      return id ? "/sessions/" + id : "";
    },
  };
})();
