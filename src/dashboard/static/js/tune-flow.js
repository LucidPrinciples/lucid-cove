// ═══════════════════════════════════════════════════════════════════════════════
// TUNE-FLOW.JS — Personal Tuning Flow (Tuner Tier)
// The on-demand tuning experience. One per day. Resets at local midnight.

// Shared utility — also in overview.js but tune-flow may load independently
var _escAttr = _escAttr || function(s) {
    if (!s) return '';
    return s.replace(/\\/g, '\\\\').replace(/'/g, "\\'").replace(/"/g, '&quot;');
};
//
// Flow follows the LTP protocol:
//   1. Context — "What are you doing?"
//   2. Initial State — "What do you need?" (filtered by context)
//   3. Selection — Field picks frequency + principle (brief animation)
//   4. Coaching — Insight text for why this frequency, now
//   5. Practice — Somatic 3-step exercise
//   6. Tuning Key — Canon quote anchor
//   7. Echo — Audio playback
//   8. Feedback — How did it land?
//
// Dependencies: core.js (ESC, switchToTab), tuning-panel.js (otGetAudioUrl)
// ═══════════════════════════════════════════════════════════════════════════════

// ─── Data Constants (ported from Lucid Tuner App) ────────────────────────────

const TUNE_CONTEXT_CHIPS = [
    { label: "Driving", value: "Driving", type: "calm", icon: "🚗" },
    { label: "Working / Focus", value: "Working / Focus", type: "calm", icon: "💻" },
    { label: "Home / Domestic", value: "Home / Domestic", type: "calm", icon: "🏠" },
    { label: "Moving / Workout", value: "Moving / Workout", type: "energy", icon: "🏃" },
    { label: "Starting the Day", value: "Starting the Day", type: "energy", icon: "🌅" },
    { label: "Winding Down", value: "Winding Down", type: "calm", icon: "🌙" },
    { label: "Stillness / Meditation", value: "Stillness / Meditation", type: "spirit", icon: "🧘" },
    { label: "Walking / Outside", value: "Walking / Outside", type: "spirit", icon: "🚶" }
];

const TUNE_MODES = [
    { label: "Deep Focus", frequency: "Clarity", type: "calm", icon: "🎯" },
    { label: "Problem Solving", frequency: "Clarity", type: "calm", icon: "🧩" },
    { label: "Activation", frequency: "Momentum", type: "energy", icon: "⚡" },
    { label: "Flow State", frequency: "Momentum", type: "energy", icon: "🌊" },
    { label: "Decompress", frequency: "Peace", type: "calm", icon: "🍵" },
    { label: "Sleep Prep", frequency: "Peace", type: "calm", icon: "🌙" },
    { label: "Grounding", frequency: "Presence", type: "calm", icon: "⚓" },
    { label: "Sensory Sync", frequency: "Presence", type: "spirit", icon: "👁️" },
    { label: "Release Control", frequency: "Trust", type: "calm", icon: "🤲" },
    { label: "Confidence", frequency: "Trust", type: "energy", icon: "🦁" },
    { label: "Empathy", frequency: "Connection", type: "spirit", icon: "❤️" },
    { label: "Expand View", frequency: "Connection", type: "spirit", icon: "🔭" },
    { label: "Lighten Up", frequency: "Joy", type: "energy", icon: "🎈" },
    { label: "Celebration", frequency: "Joy", type: "energy", icon: "🥂" },
    { label: "Bounce Back", frequency: "Resilience", type: "energy", icon: "💪" },
    { label: "Stand Strong", frequency: "Resilience", type: "energy", icon: "🛡️" },
    { label: "Face Forward", frequency: "Courage", type: "energy", icon: "⚡" },
    { label: "Take Action", frequency: "Courage", type: "energy", icon: "🎯" },
    { label: "Appreciate", frequency: "Gratitude", type: "spirit", icon: "🙏" },
    { label: "Give Thanks", frequency: "Gratitude", type: "spirit", icon: "✨" },
    { label: "Let Go", frequency: "Release", type: "calm", icon: "🌊" },
    { label: "Unburden", frequency: "Release", type: "calm", icon: "🕊️" },
    { label: "Synthesize", frequency: "Integration", type: "calm", icon: "🔗" },
    { label: "Bring Together", frequency: "Integration", type: "calm", icon: "🌐" },
    { label: "Set Limits", frequency: "Boundary", type: "calm", icon: "🛡️" },
    { label: "Protect Space", frequency: "Boundary", type: "calm", icon: "🔒" }
];

const TUNE_CONTEXT_MAP = {
    'Driving': ['Clarity', 'Momentum', 'Trust'],
    'Working / Focus': ['Clarity', 'Momentum', 'Integration', 'Boundary'],
    'Home / Domestic': ['Peace', 'Presence', 'Joy', 'Connection', 'Gratitude', 'Boundary'],
    'Moving / Workout': ['Momentum', 'Joy', 'Courage', 'Resilience'],
    'Starting the Day': ['Clarity', 'Momentum', 'Joy', 'Gratitude', 'Resilience'],
    'Winding Down': ['Peace', 'Presence', 'Connection', 'Release'],
    'Stillness / Meditation': ['Presence', 'Peace', 'Trust', 'Release', 'Boundary'],
    'Walking / Outside': ['Presence', 'Clarity', 'Joy', 'Momentum', 'Connection', 'Resilience']
};

const TUNE_PRACTICE_TEMPLATES = {
    coherence: {
        step1: { title: "Locate", text: "Place one hand on your chest. Take three slow breaths. Notice where you're holding tension." },
        step2: { title: "Appreciate", text: "Call to mind one small thing from today you genuinely appreciate. Feel the warmth spread from your chest outward." },
        step3: { title: "Broadcast", text: "Press play. As the sound fills the space, let your appreciation frequency extend outward." }
    },
    interrupt: {
        step1: { title: "Catch", text: "What's the thought loop? Name it: 'The story I keep telling myself is ___.' Name the static." },
        step2: { title: "Scramble", text: "Stand up. Shake your hands out for 10 seconds. Movement breaks the pattern at the cellular level." },
        step3: { title: "Overwrite", text: "Press play. Let that rhythm become your new tempo." }
    },
    presence: {
        step1: { title: "Arrive", text: "Close your eyes. Scan down from the crown of your head. Don't change anything—just notice the territory." },
        step2: { title: "Locate", text: "Find the one spot calling for attention. Place your awareness there like a soft spotlight. Breathe into it." },
        step3: { title: "Release", text: "Press play. Imagine the sound flowing directly to that spot. Give the stuck energy permission to move." }
    },
    sensory: {
        step1: { title: "Scan", text: "Keep your eyes open. Find 3 things in your field of vision with high definition. Note their texture and color." },
        step2: { title: "Sense", text: "Feel the texture beneath your hands. Feel the temperature of the air on your skin." },
        step3: { title: "Sync", text: "Your sensors are now recording live data. Press play to begin the upload." }
    },
    vitality: {
        step1: { title: "Charge", text: "Take 15 rapid, deep breaths. In through the nose, out through the mouth. Pull energy in, push static out." },
        step2: { title: "The Void", text: "On the last exhale, stop. Hold your breath for as long as is comfortable. In this silence, your decoder resets." },
        step3: { title: "Ignition", text: "Inhale deeply and hold for 10 seconds. Squeeze your muscles. Release and press play." }
    },
    shadow: {
        step1: { title: "Audit", text: "Locate the discomfort, the fear, or the anger. Do not push it away. Look at it." },
        step2: { title: "Label", text: "Give it a clinical label. 'This is anxiety.' 'This is resistance.' Observing it separates the Observer from the Signal." },
        step3: { title: "Integrate", text: "Press play. Allow the sound to flow through the shadow, not around it." }
    },
    connection: {
        step1: { title: "Center", text: "Visualize yourself as a single point of light." },
        step2: { title: "Expand", text: "Widen your aperture. Visualize the people in your building, your city, the web of life covering the planet." },
        step3: { title: "Uplink", text: "Press play. Feel your broadcast joining the symphony of the whole." }
    },
    resilience: {
        step1: { title: "Remember", text: "Call to mind a past challenge you survived. Not the pain—the fact that you're still here. Feel that durability." },
        step2: { title: "Fortify", text: "Place both feet flat on the ground. Press down. Feel the earth pushing back. You are held." },
        step3: { title: "Rise", text: "Press play. Let the sound become the anthem of everything you've walked through." }
    },
    release: {
        step1: { title: "Name", text: "What are you holding? Say it: 'I am carrying ___.' Don't judge it. Just name the weight." },
        step2: { title: "Exhale", text: "Take a deep breath in. On the exhale, physically open your hands, palms up. Let the tension leave through your fingers." },
        step3: { title: "Dissolve", text: "Press play. Imagine the sound washing through you, carrying the residue out. What remains is yours." }
    }
};

const TUNE_TEMPLATE_MAP = {
    'Peace': 'coherence',
    'Joy': 'coherence',
    'Gratitude': 'coherence',
    'Connection': 'connection',
    'Clarity': 'interrupt',
    'Momentum': 'interrupt',
    'Trust': 'interrupt',
    'Courage': 'interrupt',
    'Integration': 'interrupt',
    'Boundary': 'interrupt',
    'Presence': 'presence',
    'Resilience': 'resilience',
    'Release': 'release'
};

const TUNE_COACHING = {
    'Peace': "Calm anchors you in the present moment, creating space for clarity to emerge from the noise. Your decoder is resetting to its natural baseline.",
    'Clarity': "Clear sight requires cutting through static to find signal. The truth was always there. You just needed to retune the decoder.",
    'Momentum': "Forward motion begins with a single intentional step. The Field responds to movement, not waiting.",
    'Trust': "Certainty emerges when you stop demanding proof before you move. The path reveals itself to those already walking.",
    'Joy': "Joy is not a reward for right living. It's the frequency that makes right living possible.",
    'Connection': "Resonance requires vulnerability. To create constructive interference with another, you must first broadcast authentically.",
    'Presence': "The only frequency that exists is now. Past and future are interference patterns in the decoder. Memory and projection, not reality.",
    'Resilience': "You have already survived everything that has happened to you. That track record is not accidental. It is structural.",
    'Courage': "Action in the presence of fear is the definition of courage. The fear does not leave. You move anyway.",
    'Gratitude': "Appreciation is not passive. It is an active broadcast that reorganizes your reticular activating system toward signal.",
    'Release': "What you carry that is not yours was never meant to stay. Releasing it is not loss. It is correction.",
    'Integration': "Synthesis happens when you stop treating parts of your experience as problems to solve and start treating them as data to include.",
    'Boundary': "A boundary is not a wall. It is a declaration of what frequency you are willing to broadcast at. Everything outside that range is static."
};

// ─── Tune Limits (tier-gated) ────────────────────────────────────────────────

const TUNE_LIMITS = {
    free: 1,       // Tuner (free): 1 per day
    pro: -1,       // Tuner Pro: unlimited
    unlimited: -1  // Operator+: unlimited
};

function _tfGetDailyLimit() {
    // Operator+ (level >= 10) = unlimited
    if (MC.tier && MC.tier.level >= 10) return TUNE_LIMITS.unlimited;
    // Pro (level 5) = unlimited Tune
    if (MC.tier && MC.tier.level >= 5) return TUNE_LIMITS.pro;
    return TUNE_LIMITS.free;
}

function _tfCanTuneAgain(todayCount) {
    const limit = _tfGetDailyLimit();
    if (limit === -1) return true; // unlimited
    return todayCount < limit;
}

function _tfMidnightCountdown() {
    const now = new Date();
    const midnight = new Date(now);
    midnight.setHours(24, 0, 0, 0);
    const diff = midnight - now;
    const h = Math.floor(diff / 3600000);
    const m = Math.floor((diff % 3600000) / 60000);
    const s = Math.floor((diff % 60000) / 1000);
    return { h, m, s, ms: diff };
}

function _tfCountdownStr() {
    const { h, m, s } = _tfMidnightCountdown();
    if (h > 0) return `${h}h ${m}m`;
    if (m > 0) return `${m}m ${s}s`;
    return `${s}s`;
}

// Draft screen words for batch 1. Edit here. The Tuner shell paints Home,
// Help, and the welcome from this object. No em dashes.
const LT_COPY = {
    fieldLabel: "The Field",
    fieldDesc: "today's tuning for everyone",
    tuneLabel: "Tune",
    tuneDesc: "you, right now",
    tuneAvailable: "Your free Tune is available now",
    tuneUsed: "Used today. Next free Tune at midnight",
    tuneUnlimited: "Unlimited Tune",
    tuneNone: "No personal Tune yet.",
    yourLastTuning: "your last tuning",
    tuneSlow: "Your last tuning is still loading.",
    tuneLoadFail: "Couldn't load your tunings. You can still tune.",
    fieldRecord: "The Field",
    yourStreak: "Your streak",
    streakZero: "Start your streak today",
    yourTuneHistory: "Your Tune history",
    fieldHistory: "The Field's history",
    welcomeTitle: "Welcome",
    welcomeNext: "Next",
    welcomeDone: "Done",
    // N18. One-time welcome line. Welcome only. Do not copy it onto the Tune screens or Home.
    welcomePages: [
        "The Field is today's tuning for everyone. A Tune is selected for you based on your answers.",
        "One free Tune a day. It comes back at midnight on your clock. Pro is unlimited Tune.",
        "Your streak is the days in a row you showed up, on the Field or with Tune. That count is yours. LT's consecutive tuning count stays LT's.",
    ],
    welcomeEnd: "This is always available in Help.",
    helpWelcome: "Welcome",
    helpEntries: [
        {
            dt: "The Field",
            dd: "Today's tuning for everyone. LT publishes it. It is the same one everywhere, and it is not your personal Tune.",
        },
        {
            dt: "Tune",
            dd: "You, right now. One free Tune a day, back at midnight on your clock. Pro is unlimited Tune.",
        },
        {
            dt: "Your streak",
            dd: "The days in a row you did your tuning, on the Field or with Tune. LT's consecutive tuning count is LT's, not yours.",
        },
        {
            dt: "The player",
            dd: "Press play and the tuning keeps going while you move between Home, the Field, Tune, and Playlists.",
        },
    ],
};
window.LT_COPY = LT_COPY;

if (typeof window.ltAccountId !== "function") {
    window.ltAccountId = function () {
        const p = window.MC && window.MC.presence;
        const id = p && p.id;
        return id ? String(id) : "";
    };
}
if (typeof window.ltAccountKey !== "function") {
    window.ltAccountKey = function (base) {
        const id = window.ltAccountId();
        return id ? (base + ":" + id) : base;
    };
}

const LT_FIELD_DAYS_KEY = "lt_field_days";

function _tfAccountStoreKey(base) {
    return window.ltAccountKey(base);
}

function _tfWords() {
    return window.LT_COPY || LT_COPY;
}

function _tfFieldDays() {
    try {
        const parsed = JSON.parse(localStorage.getItem(_tfAccountStoreKey(LT_FIELD_DAYS_KEY)) || "[]");
        return Array.isArray(parsed) ? parsed.map(d => String(d).slice(0, 10)) : [];
    } catch (e) {
        return [];
    }
}

function _tfNoteFieldDay() {
    const today = _tfTodayStr();
    const days = _tfFieldDays();
    if (days.indexOf(today) === -1) {
        days.push(today);
        try { localStorage.setItem(_tfAccountStoreKey(LT_FIELD_DAYS_KEY), JSON.stringify(days.slice(-400))); } catch (e) {}
    }
    return days;
}
window._tfNoteFieldDay = _tfNoteFieldDay;

function _tfStreakCount(dayList, todayStr) {
    const days = Array.from(new Set((dayList || []).filter(d => /^\d{4}-\d{2}-\d{2}$/.test(d)))).sort();
    if (!days.length || !todayStr) return 0;
    const last = days[days.length - 1];
    const todayDate = new Date(todayStr + "T12:00:00");
    const y = new Date(todayDate);
    y.setDate(y.getDate() - 1);
    const yesterday = `${y.getFullYear()}-${_tfPad2(y.getMonth() + 1)}-${_tfPad2(y.getDate())}`;
    if (last !== todayStr && last !== yesterday) return 0;
    let n = 1;
    for (let i = days.length - 1; i > 0; i--) {
        const newer = new Date(days[i] + "T12:00:00");
        const older = new Date(days[i - 1] + "T12:00:00");
        const diff = Math.round((newer - older) / 86400000);
        if (diff === 1) n += 1;
        else break;
    }
    return n;
}

function _tfIsFieldRecord(data) {
    if (!data) return false;
    if (data.from_public_drop || data.is_latest || data._fromArchive) return true;
    const mode = String(data.entry_mode || "");
    return mode === "Daily drop" || mode === "Archive drop";
}

// API coaching is written by the model. People read this, so a dash becomes a sentence.
function _tfReadCoaching(text) {
    let s = String(text || '');
    s = s.replace(/[ \t]*[\u2014\u2013][ \t]*/g, '. ');
    s = s.replace(/\.{2,}/g, '.');
    s = s.replace(/\.\s+\./g, '.');
    s = s.replace(/\.\s+([a-z])/g, function(_, ch) { return '. ' + ch.toUpperCase(); });
    return s.trim();
}

function _tfCoachingHTML(text) {
    const clean = _tfReadCoaching(text);
    const esc = (typeof ESC === "function") ? ESC(clean) : String(clean);
    return esc.replace(/\*([^*\n]+)\*/g, "<em>$1</em>");
}

function _tfCoachingText(data, freq, fieldRecord) {
    let coaching = '';
    if (fieldRecord) {
        coaching = ((data && (data.universal_coaching || data.tuning_prompt)) || '').trim();
    } else {
        coaching = ((data && data.coaching) || '').trim();
        if (!coaching) coaching = ((data && (data.universal_coaching || data.tuning_prompt)) || '').trim();
    }
    if (!coaching) coaching = TUNE_COACHING[freq] || '';
    return _tfReadCoaching(coaching);
}

function _tfIsPersonalSession(session) {
    if (!session || _tfIsFieldRecord(session)) return false;
    return !!(session.session_id || session.context);
}

async function _tfRefreshStreak() {
    const days = _tfFieldDays().slice();
    (tuneFlow._sessions || []).forEach(s => {
        if (!_tfIsPersonalSession(s)) return;
        const d = _tfSessionLocalDay(s);
        if (d) days.push(d);
    });
    let n = _tfStreakCount(days, _tfTodayStr());
    try {
        const resp = await fetch("/api/tuning/streak");
        if (resp.ok) {
            const data = await resp.json();
            const server = Number(data && data.current_streak) || 0;
            if (server > n) n = server;
        }
    } catch (e) {}
    tuneFlow.streak = n;
    return n;
}

function _tfStreakText() {
    const n = Number(tuneFlow.streak) || 0;
    if (n < 1) return _tfWords().streakZero;
    const unit = n === 1 ? "day" : "days";
    return `${_tfWords().yourStreak}: ${n} ${unit}`;
}
window._tfStreakText = _tfStreakText;
window._tfRefreshStreak = _tfRefreshStreak;

function _tfStreakLine() {
    return `<p class="tf-streak">${ESC(_tfStreakText())}</p>`;
}

function _tfFreeTuneUsed() {
    if (_tfGetDailyLimit() === -1) return false;
    const count = tuneFlow.todayCount || 0;
    return count > 0 && !_tfCanTuneAgain(count);
}

function _tfTuneStateHTML() {
    const words = _tfWords();
    if (_tfGetDailyLimit() === -1) {
        return `<p class="tf-tune-state tf-tune-state-pro">${ESC(words.tuneUnlimited)}</p>`;
    }
    if (_tfFreeTuneUsed()) {
        return `<p class="tf-tune-state tf-tune-state-used">${ESC(words.tuneUsed)}</p>`;
    }
    return `<p class="tf-tune-state">${ESC(words.tuneAvailable)}</p>`;
}

function _tfCoercePracticeStep(item) {
    if (typeof item === "object" && item) {
        const title = String(item.title || "").trim();
        const numbered = !title || /^\d+$/.test(title);
        return {
            title: numbered ? "" : title,
            text: String(item.instruction || item.text || ""),
        };
    }
    return { title: "", text: String(item || "") };
}

function _tfPracticeTrio(data) {
    if (!data) return null;
    const candidates = [];
    if (Array.isArray(data.practice_steps)) candidates.push(data.practice_steps);
    if (Array.isArray(data.practice)) candidates.push(data.practice);
    const obj = data.practice_steps;
    if (obj && typeof obj === "object" && !Array.isArray(obj) && obj.step1) {
        candidates.push([obj.step1, obj.step2, obj.step3]);
    }
    if (Array.isArray(data.universal_practice)) candidates.push(data.universal_practice);
    for (let i = 0; i < candidates.length; i++) {
        const steps = candidates[i].slice(0, 3).map(_tfCoercePracticeStep);
        if (!steps.some(s => s.title)) continue;
        while (steps.length < 3) steps.push({ title: "", text: "" });
        return { step1: steps[0], step2: steps[1], step3: steps[2] };
    }
    return null;
}

function _tfPracticeCompactHTML(practice) {
    if (!practice) return "";
    return [practice.step1, practice.step2, practice.step3].map((step, i) => {
        const title = step && step.title ? `<strong>${ESC(step.title)}</strong>` : "";
        const text = step && (step.text || step.instruction) ? ESC(step.text || step.instruction) : "";
        return `<div class="tf-practice-step"><span class="tf-practice-num">${i + 1}</span><div>${title}<p>${text}</p></div></div>`;
    }).join("");
}

// ─── Flow State ──────────────────────────────────────────────────────────────

const tuneFlow = {
    step: 0,          // 0 = not started / showing today's tuning
    context: null,
    mode: null,       // { label, frequency }
    tuningData: null, // API response
    todayCount: 0,    // how many tunes today
    error: null
};

// Countdown timer interval
let _tfCountdownInterval = null;
let _tfLoadGen = 0;

// ─── Entry Point (called when Tune tab loads) ────────────────────────────────

function _tfShowTuneWait(container, message) {
    container.innerHTML = `
        <div class="tune-flow">
            <p class="tf-tune-slow">${ESC(message)}</p>
            ${_tfTuneNowTopHTML()}
        </div>`;
}

async function _tfFetchPersonalHistory() {
    // This is the call that holds "Loading Tune…". /api/tuning/history opens
    // Postgres through get_db() with no connect timeout, so a slow connect
    // sits here for about 20s. Abort and let the page say so.
    const ctrl = typeof AbortController === 'function' ? new AbortController() : null;
    const timer = ctrl ? setTimeout(() => ctrl.abort(), 8000) : null;
    try {
        const histResp = await fetch('/api/tuning/history?limit=100', ctrl ? { signal: ctrl.signal } : undefined);
        if (!histResp.ok) throw new Error('history');
        return await histResp.json();
    } finally {
        if (timer) clearTimeout(timer);
    }
}

function _tfTierBucket() {
    const level = (typeof MC !== 'undefined' && MC && MC.tier && MC.tier.level) || 0;
    return level >= 5 ? 'unlimited' : 'free';
}

function _tfRefreshLimitChrome() {
    const container = _tfContainer();
    if (!container || tuneFlow.step > 0) return;
    const old = container.querySelector('.tf-tune-now-top');
    if (!old) return;
    const wrap = document.createElement('div');
    wrap.innerHTML = _tfTuneNowTopHTML().trim();
    const next = wrap.firstElementChild;
    if (next) old.replaceWith(next);
    if (_tfFreeTuneUsed()) {
        _tfStartCountdown();
        return;
    }
    if (_tfCountdownInterval) { clearInterval(_tfCountdownInterval); _tfCountdownInterval = null; }
    const pro = document.getElementById('lt-pro-overlay');
    if (pro && pro.remove) pro.remove();
    const legacy = document.getElementById('tf-upgrade-overlay');
    if (legacy && legacy.remove) legacy.remove();
}

async function loadTuneFlow() {
    const container = document.getElementById('panel-tune') || document.querySelector('[id="panel-tune"]');
    if (!container) return;
    const gen = ++_tfLoadGen;

    // Clear any previous countdown
    if (_tfCountdownInterval) { clearInterval(_tfCountdownInterval); _tfCountdownInterval = null; }

    // Tier first, with a cap, before any Used-today decision or render.
    // History still has its own slow state after this. A tier that lands
    // after the cap corrects the limit chrome once.
    const tierReady = window.MCReady || Promise.resolve();
    let tierSettled = false;
    Promise.resolve(tierReady).then(() => { tierSettled = true; }, () => { tierSettled = true; });
    await Promise.race([window.MCReady || Promise.resolve(), new Promise(r => setTimeout(r, 3000))]);
    if (gen !== _tfLoadGen) return;
    if (!tierSettled) {
        const before = _tfTierBucket();
        Promise.resolve(tierReady).then(() => {
            if (gen !== _tfLoadGen || tuneFlow.step > 0) return;
            if (_tfTierBucket() === before) return;
            _tfRefreshLimitChrome();
        }, () => {});
    }

    const slowTimer = setTimeout(() => {
        if (gen !== _tfLoadGen || tuneFlow.step > 0) return;
        if (container.querySelector('.tune-flow')) return;
        _tfShowTuneWait(container, _tfWords().tuneSlow);
    }, 4000);

    // Morning-open / cold-start: ?view=latest (or session flag) always opens the
    // latest public Drop — never a blank wizard, never "waiting for today".
    let openLatest = false;
    try {
        openLatest = new URLSearchParams(location.search).get('view') === 'latest'
            || sessionStorage.getItem('mc_open_latest_tuning') === '1';
        if (openLatest) sessionStorage.removeItem('mc_open_latest_tuning');
    } catch (e) { openLatest = false; }

    if (openLatest && !tuneFlow._forceNewFlow) {
        const dropTune = await _tfFetchLatestDropTuning();
        if (gen !== _tfLoadGen) { clearTimeout(slowTimer); return; }
        if (dropTune) {
            try {
                const histData = await _tfFetchPersonalHistory();
                const rows = histData.sessions || [];
                const personal = Array.isArray(rows) ? rows.filter(_tfIsPersonalSession) : [];
                tuneFlow._sessions = personal;
                tuneFlow.todayCount = personal.filter(t => _tfIsPersonalTuneToday(t)).length;
            } catch (e) {
                tuneFlow.todayCount = 0;
            }
            try {
                await Promise.race([
                    _tfRefreshStreak(),
                    new Promise((resolve) => setTimeout(resolve, 2000)),
                ]);
            } catch (e) {}
            clearTimeout(slowTimer);
            if (gen !== _tfLoadGen || tuneFlow.step > 0) return;
            tuneFlow.tuningData = dropTune;
            tuneFlow.step = 0;
            await _renderCompletedTuning(container, dropTune);
            return;
        }
    }

    // Check for today's tuning(s) AND most recent tuning (any day)
    let latestTune = null;
    let mostRecentEver = null;
    let todayCount = 0;
    let sessions = [];

    let historyFailed = false;
    try {
        // History includes past days. Personal Tune only. The Field is separate.
        const histData = await _tfFetchPersonalHistory();
        const rows = histData.sessions || histData || [];
        if (Array.isArray(rows)) {
            sessions = rows.filter(_tfIsPersonalSession);
            const todayTunes = sessions.filter(t => _tfIsPersonalTuneToday(t));
            todayCount = todayTunes.length;
            if (todayTunes.length > 0) latestTune = todayTunes[0];

            const anyTune = sessions.find(t => t.context) || sessions[0];
            if (anyTune) mostRecentEver = anyTune;
        }
    } catch (e) {
        historyFailed = true;
        // Fallback: try /api/tuning/today
        try {
            const resp = await fetch('/api/tuning/today');
            const data = await resp.json();
            const isUserInitiated = data.context && data.context.trim() !== '';
            if (data && data.session_id && isUserInitiated) {
                mostRecentEver = data;
                historyFailed = false;
                if (!data.from_previous_day && _isTuningFromToday(data)) {
                    latestTune = data;
                    todayCount = 1;
                }
            }
        } catch (e2) {}
    }

    clearTimeout(slowTimer);
    if (gen !== _tfLoadGen || tuneFlow.step > 0) return;

    // The Field is not this person's Tune. An empty personal history stays empty.
    tuneFlow._sessions = sessions;
    tuneFlow.todayCount = todayCount;
    try {
        await Promise.race([
            _tfRefreshStreak(),
            new Promise((resolve) => setTimeout(resolve, 2000)),
        ]);
    } catch (e) {}
    if (gen !== _tfLoadGen || tuneFlow.step > 0) return;

    // Pick the best tuning to show: today's if available, otherwise most recent from any day
    const tuneToShow = latestTune || mostRecentEver;

    if (historyFailed && !tuneToShow) {
        tuneFlow.step = 0;
        _tfShowTuneWait(container, _tfWords().tuneLoadFail);
        return;
    }

    // If tuneNow() set the force flag, start fresh only when the daily limit allows
    if (tuneFlow._forceNewFlow) {
        tuneFlow._forceNewFlow = false;
        if (!_tfCanTuneAgain(todayCount)) {
            // Free tier already used today — show last tune + upgrade, never a 2nd flow
            if (tuneToShow) {
                tuneFlow.tuningData = tuneToShow;
                tuneFlow.step = 0;
                _renderCompletedTuning(container, tuneToShow);
            } else {
                _tfUpgrade();
            }
            return;
        }
        tuneFlow.step = 1;
        tuneFlow.context = null;
        tuneFlow.mode = null;
        tuneFlow.tuningData = null;
        tuneFlow.error = null;
        _renderStep1(container);
    } else if (tuneToShow) {
        // Tune tab via nav shows the most recent personal tuning, dated.
        tuneFlow.tuningData = tuneToShow;
        tuneFlow.step = 0;
        _renderCompletedTuning(container, tuneToShow);
    } else {
        tuneFlow.step = 0;
        tuneFlow.context = null;
        tuneFlow.mode = null;
        tuneFlow.tuningData = null;
        tuneFlow.error = null;
        _renderTuneLanding(container);
    }
}

function _renderTuneLanding(container) {
    container.innerHTML = `
        <div class="tune-flow">
            <div class="tf-logo">
                <img src="/static/mark-tuner.png" alt="Lucid Tuner" class="tf-logo-img">
            </div>
            ${_tfTuneNowTopHTML()}
            <p class="tf-last-empty">${ESC(_tfWords().tuneNone)}</p>
        </div>
    `;
    if (_tfFreeTuneUsed()) _tfStartCountdown();
}

async function _tfFetchLatestDropTuning() {
    try {
        const resp = await fetch('/api/tuning/latest?v=' + encodeURIComponent(window._buildVersion || '')
            + '&d=' + new Date().toISOString().slice(0, 10));
        if (!resp.ok) return null;
        const data = await resp.json();
        if (!data || !data.has_tuning) return null;
        // Shape for _renderCompletedTuning / otInitPlayer
        return {
            frequency: data.frequency || '',
            principle: data.principle || '',
            tuning_key: data.tuning_key || '',
            signal_type: data.signal_type || '',
            audio_url: data.audio_url || '',
            date: data.date || '',
            universal_coaching: data.universal_coaching || data.tuning_prompt || '',
            universal_practice: data.universal_practice || [],
            practice_steps: data.practice_steps || null,
            lt_echo_num: data.lt_echo_num || data.tuning_day || '',
            love_equation: data.love_equation || null,
            context: data.is_today === false ? 'Latest tuning' : 'Today\'s tuning',
            entry_mode: data.is_today === false ? 'Archive drop' : 'Daily drop',
            from_public_drop: true,
            is_latest: true,
            session_id: '',
        };
    } catch (e) {
        return null;
    }
}

function _tfPad2(n) {
    return String(n).padStart(2, '0');
}

function _tfTodayStr() {
    const d = new Date();
    return `${d.getFullYear()}-${_tfPad2(d.getMonth()+1)}-${_tfPad2(d.getDate())}`;
}

function _tfLocalDayFromMs(ms) {
    const d = new Date(ms);
    if (!Number.isFinite(d.getTime())) return '';
    return `${d.getFullYear()}-${_tfPad2(d.getMonth()+1)}-${_tfPad2(d.getDate())}`;
}

function _tfDateKey(dateVal) {
    const raw = String(dateVal || '');
    const ymd = raw.slice(0, 10);
    if (/^\d{4}-\d{2}-\d{2}$/.test(ymd)) return ymd;
    const t = Date.parse(dateVal);
    if (!Number.isFinite(t)) return '';
    return _tfLocalDayFromMs(t);
}

function _tfSessionLocalDay(session) {
    if (!session) return '';
    if (session.created_at) {
        const t = Date.parse(session.created_at);
        if (Number.isFinite(t)) return _tfLocalDayFromMs(t);
    }
    const parts = String(session.session_id || '').split('_');
    if (parts.length >= 2) {
        const ts = parseInt(parts[1], 10);
        if (Number.isFinite(ts) && ts > 1e9) return _tfLocalDayFromMs(ts * 1000);
    }
    const dateKey = _tfDateKey(session.date);
    const timeRaw = String(session.time || '').trim();
    if (dateKey && timeRaw) {
        const iso = dateKey + 'T' + timeRaw + (/Z|[+-]\d{2}:?\d{2}$/.test(timeRaw) ? '' : 'Z');
        const t = Date.parse(iso);
        if (Number.isFinite(t)) return _tfLocalDayFromMs(t);
    }
    if (dateKey) {
        const t = Date.parse(dateKey + 'T00:00:00Z');
        if (Number.isFinite(t)) return _tfLocalDayFromMs(t);
    }
    return '';
}

// Local calendar day of the session instant — not the UTC date column.
function _tfDateIsToday(dateVal) {
    const d = _tfDateKey(dateVal);
    if (!d) return false;
    return d === _tfTodayStr();
}

function _tfIsPersonalTuneToday(session) {
    return !!(session && session.context && _tfSessionLocalDay(session) === _tfTodayStr());
}

function _isTuningFromToday(data) {
    if (!data) return false;
    return _tfSessionLocalDay(data) === _tfTodayStr();
}

function _tfBlockIfLocked() {
    if (_tfCanTuneAgain(tuneFlow.todayCount || 0)) return false;
    const container = _tfContainer();
    if (container && tuneFlow.tuningData) {
        _renderCompletedTuning(container, tuneFlow.tuningData);
    }
    _tfUpgrade();
    return true;
}

// ─── Step 1: Context Selection ───────────────────────────────────────────────

function _renderStep1(container) {
    tuneFlow.step = 1;
    container.innerHTML = `
        <div class="panel-scroll tune-flow">
            <div class="tf-logo">
                <img src="/static/mark-tuner.png" alt="Lucid Tuner" class="tf-logo-img">
            </div>
            <div class="tf-step tf-step-1">
                <div class="tf-header">
                    <span class="tf-step-num">1</span>
                    <h3 class="tf-question">What are you doing right now?</h3>
                </div>
                <div class="tf-chips" id="tfContextChips">
                    ${TUNE_CONTEXT_CHIPS.map(c => `
                        <button class="tf-chip tf-chip-${c.type}" data-value="${c.value}" onclick="_tfSelectContext(this)">
                            <span class="tf-chip-icon">${c.icon}</span>
                            <span class="tf-chip-label">${c.label}</span>
                        </button>
                    `).join('')}
                </div>
            </div>
        </div>
    `;
}

function _tfSelectContext(el) {
    const value = el.dataset.value;
    if (!value) return;

    tuneFlow.context = value;

    // Brief highlight then advance
    el.classList.add('selected');
    setTimeout(() => _renderStep2(_tfContainer()), 200);
}

function _tfContainer() {
    return document.getElementById('panel-tune');
}

// ─── Step 2: Initial State (Desired Outcome) ────────────────────────────────

function _renderStep2(container) {
    tuneFlow.step = 2;
    const allowed = TUNE_CONTEXT_MAP[tuneFlow.context] || Object.keys(TUNE_COACHING);
    const filtered = TUNE_MODES.filter(m => allowed.includes(m.frequency));

    container.innerHTML = `
        <div class="panel-scroll tune-flow">
            <div class="tf-step tf-step-2">
                <div class="tf-header">
                    <button class="tf-back" onclick="_tfBack(1)">←</button>
                    <span class="tf-step-num">2</span>
                    <h3 class="tf-question">What do you need?</h3>
                </div>
                <p class="tf-context-label">${tuneFlow.context}</p>
                <div class="tf-chips" id="tfModeChips">
                    ${filtered.map(m => `
                        <button class="tf-chip tf-chip-${m.type}" data-frequency="${m.frequency}" data-label="${m.label}" onclick="_tfSelectMode(this)">
                            <span class="tf-chip-icon">${m.icon}</span>
                            <span class="tf-chip-label">${m.label}</span>
                        </button>
                    `).join('')}
                </div>
            </div>
        </div>
    `;
}

function _tfSelectMode(el) {
    if (_tfBlockIfLocked()) return;
    const frequency = el.dataset.frequency;
    const label = el.dataset.label;
    if (!frequency || !label) return;

    tuneFlow.mode = { label, frequency };
    el.classList.add('selected');
    setTimeout(() => _renderStep3(_tfContainer()), 200);
}

// ─── Field Intention + E Declaration ────────────────────────────────────────

const FIELD_INTENTION = `I am a Broadcast Frequency,
seeking alignment.

My attention participates in collapse.
Through quantum selection, the Field returns
the Signal that resonates with what I am now.
I receive it. I evolve.`;

const QUANTUM_MESSAGES = [
    'Your answers set the frequency. The field selects the song inside it.',
    'What you are doing names the broadcast. The field selects the song inside that frequency.',
    'The frequency you want to broadcast is set. The field selects the Signal inside it.',
    'Your decoder holds the frequency you want to broadcast. The field selects the song inside it.',
    'Alignment begins with your answers. The field selects the song inside the frequency.',
];

// ─── Step 3: Field Selection (Intention + E Declaration + API in parallel) ──

function _renderStep3(container) {
    if (_tfBlockIfLocked()) return;
    tuneFlow.step = 3;
    tuneFlow.eStart = null;
    tuneFlow._apiDone = false;
    tuneFlow._eDeclared = false;

    const qMsg = QUANTUM_MESSAGES[Math.floor(Math.random() * QUANTUM_MESSAGES.length)];

    container.innerHTML = `
        <div class="panel-scroll tune-flow">
            <div class="tf-step tf-step-3">
                <div class="tf-field-intention">
                    <p class="tf-intention-text">${FIELD_INTENTION}</p>
                </div>
                <div class="tf-e-declaration">
                    <p class="tf-e-label">How are you feeling right now?</p>
                    <div class="tf-e-options">
                        <button class="tf-e-btn" onclick="_tfSetE(0.30, this)">Heavy / Stuck</button>
                        <button class="tf-e-btn tf-e-default" onclick="_tfSetE(0.60, this)">Steady / Okay</button>
                        <button class="tf-e-btn" onclick="_tfSetE(0.90, this)">Clear / Energized</button>
                    </div>
                </div>
                <div class="tf-quantum-msg">
                    <p class="tf-quantum-text" id="tfQuantumText">${qMsg}</p>
                    <div class="tf-quantum-dots">&#9670; &#9670; &#9670;</div>
                </div>
            </div>
        </div>
    `;

    // Rotate quantum messages while waiting
    tuneFlow._qMsgInterval = setInterval(() => {
        const el = document.getElementById('tfQuantumText');
        if (!el) { clearInterval(tuneFlow._qMsgInterval); return; }
        el.textContent = QUANTUM_MESSAGES[Math.floor(Math.random() * QUANTUM_MESSAGES.length)];
    }, 3000);

    // Fire API call in parallel with user's E declaration
    _tfRequestTuning(container);
}

function _tfSetE(value, el) {
    tuneFlow.eStart = value;
    tuneFlow._eDeclared = true;
    // Highlight selected
    el.closest('.tf-e-options').querySelectorAll('.tf-e-btn').forEach(b => b.classList.remove('selected'));
    el.classList.add('selected');
    // Show the Receive Tuning button
    _tfShowReceiveButton();
    _tfSaveSignalBefore();
}

function _tfSaveSignalBefore() {
    const value = tuneFlow.eStart;
    if (value == null) return;
    const sessionId = tuneFlow.tuningData && tuneFlow.tuningData.session_id;
    if (!sessionId) return;
    if (tuneFlow._signalBeforeFor === sessionId && tuneFlow._signalBeforeValue === value) return;
    tuneFlow._signalBeforeFor = sessionId;
    tuneFlow._signalBeforeValue = value;
    fetch('/api/tuning/session/' + encodeURIComponent(sessionId), {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ signal_before: value })
    }).catch(() => {
        if (tuneFlow._signalBeforeFor === sessionId) tuneFlow._signalBeforeFor = '';
    });
}

function _tfRevealReceive(el) {
    if (!el) return;
    let node = el.parentElement;
    let scroller = null;
    while (node && node !== document.body) {
        const oy = window.getComputedStyle(node).overflowY;
        if ((oy === "auto" || oy === "scroll") && node.scrollHeight > node.clientHeight + 8) {
            scroller = node;
            break;
        }
        node = node.parentElement;
    }
    if (!scroller) scroller = document.getElementById("house-shell");
    if (!scroller) return;
    const m = el.getBoundingClientRect();
    const s = scroller.getBoundingClientRect();
    if (m.top >= s.top + 8 && m.bottom <= s.bottom - 8) return;
    const next = scroller.scrollTop + (m.bottom - s.bottom) + 16;
    scroller.scrollTo({ top: Math.max(0, next), behavior: "smooth" });
}

function _tfReceiveReadyHTML() {
    return '<button type="button" class="tf-btn tf-btn-receive tf-receive-ready" id="tfReceiveBtn" onclick="_tfReceiveTuning()">Tap to receive your tuning</button>';
}

function _tfReceiveWaitingHTML() {
    return '<p class="tf-receive-status" id="tfReceiveStatus">Your tuning is still on its way.</p>';
}

function _tfShowReceiveButton() {
    const container = _tfContainer();
    if (!container) return;
    let btnWrap = document.getElementById("tfReceiveWrap");
    if (!btnWrap) {
        btnWrap = document.createElement("div");
        btnWrap.className = "tf-receive-wrap";
        btnWrap.id = "tfReceiveWrap";
        const step = container.querySelector(".tf-step-3");
        if (step) step.appendChild(btnWrap);
    }
    if (tuneFlow._apiDone) _tfSetReceiveReady();
    else if (!document.getElementById("tfReceiveStatus") && !document.getElementById("tfReceiveBtn")) {
        btnWrap.innerHTML = _tfReceiveWaitingHTML();
        _tfRevealReceive(btnWrap);
    }
}

function _tfSetReceiveReady() {
    const wrap = document.getElementById("tfReceiveWrap");
    if (!wrap || document.getElementById("tfReceiveBtn")) return;
    wrap.innerHTML = _tfReceiveReadyHTML();
    _tfRevealReceive(wrap);
}

function _tfReceiveTuning() {
    if (!tuneFlow._apiDone) return;
    // Ready — advance
    if (tuneFlow._qMsgInterval) clearInterval(tuneFlow._qMsgInterval);
    const container = _tfContainer();
    const dots = container?.querySelector('.tf-quantum-dots');
    const text = container?.querySelector('.tf-quantum-text');
    if (text) text.textContent = 'Tuning received.';
    if (dots) dots.textContent = '✦';
    setTimeout(() => _renderStep4(_tfContainer()), 600);
}

function _tfCheckStep3Ready() {
    // Called when API completes — update the receive button if it exists
    if (tuneFlow._apiDone && tuneFlow._eDeclared) {
        _tfSetReceiveReady();
    }
}

async function _tfRequestTuning(container) {
    if (_tfBlockIfLocked()) return;
    try {
        const resp = await fetch('/api/tuning/request', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                frequency: tuneFlow.mode.frequency,
                context: tuneFlow.context,
                entry_mode: 'Tune',
                initial_state: tuneFlow.mode.label,
                excluded_signals: MC.features?.excluded_signals || []
            })
        });

        const data = await resp.json().catch(() => ({}));
        if (resp.status === 429 || data.error === 'daily_limit') {
            // Server enforced free daily limit — never leave the quantum step running.
            if (typeof data.today_count === 'number') tuneFlow.todayCount = data.today_count;
            else tuneFlow.todayCount = Math.max(tuneFlow.todayCount || 0, 1);
            tuneFlow._apiDone = false;
            if (tuneFlow._qMsgInterval) clearInterval(tuneFlow._qMsgInterval);
            _tfUpdateHomeButton();
            if (tuneFlow.tuningData) {
                await _renderCompletedTuning(container, tuneFlow.tuningData);
            } else {
                await loadTuneFlow();
            }
            _tfUpgrade();
            return;
        }
        if (!resp.ok) throw new Error(data.error || (`API ${resp.status}`));
        tuneFlow.tuningData = data;
        tuneFlow._apiDone = true;
        _tfIncrementCount();
        _tfSaveSignalBefore();

        // If user already declared E, advance
        _tfCheckStep3Ready();

    } catch (e) {
        tuneFlow.error = e;
        if (tuneFlow._qMsgInterval) clearInterval(tuneFlow._qMsgInterval);
        const text = container.querySelector('.tf-quantum-text');
        const dots = container.querySelector('.tf-quantum-dots');
        if (text) { text.textContent = 'Could not connect. Try again.'; text.style.color = 'var(--warn, #ff6b5c)'; }
        if (dots) dots.innerHTML = `<button class="tf-btn tf-btn-retry" onclick="_renderStep3(_tfContainer())">Retry</button>`;
    }
}

// ─── Step 4: Coaching ────────────────────────────────────────────────────────

function _renderStep4(container) {
    tuneFlow.step = 4;
    const d = tuneFlow.tuningData;
    const freq = d.frequency || tuneFlow.mode.frequency;
    // Use LLM-generated coaching from API, fall back to static
    const coaching = _tfCoachingHTML(d.coaching || TUNE_COACHING[freq] || TUNE_COACHING['Peace']);

    container.innerHTML = `
        <div class="panel-scroll tune-flow">
            <div class="tf-step tf-step-4">
                <div class="tf-header">
                    <span class="tf-step-num">◉</span>
                    <h3 class="tf-frequency">${freq}</h3>
                </div>
                <div class="tf-coaching">
                    <p class="tf-coaching-text">${coaching}</p>
                </div>
                <div class="tf-principle">
                    <span class="tf-principle-label">Principle</span>
                    <span class="tf-principle-name">${ESC(d.principle || '')}</span>
                </div>
                <button class="tf-btn tf-btn-next" onclick="_renderStep5(_tfContainer())">Continue</button>
            </div>
        </div>
    `;
}

// ─── Step 5: Practice (Somatic 3-Step) ───────────────────────────────────────

function _renderStep5(container) {
    tuneFlow.step = 5;
    const d = tuneFlow.tuningData;

    // Drop practice_steps keep their published titles. Templates are the fallback.
    let steps;
    const trio = _tfPracticeTrio(d);
    if (trio) {
        steps = [
            { step: 1, title: trio.step1.title, instruction: trio.step1.text },
            { step: 2, title: trio.step2.title, instruction: trio.step2.text },
            { step: 3, title: trio.step3.title, instruction: trio.step3.text },
        ];
    } else if (d.practice && Array.isArray(d.practice) && d.practice.length) {
        steps = d.practice;
    } else {
        const freq = d.frequency || tuneFlow.mode.frequency;
        const templateKey = TUNE_TEMPLATE_MAP[freq] || 'coherence';
        const tmpl = TUNE_PRACTICE_TEMPLATES[templateKey];
        steps = [
            { step: 1, title: tmpl.step1.title, instruction: tmpl.step1.text },
            { step: 2, title: tmpl.step2.title, instruction: tmpl.step2.text },
            { step: 3, title: tmpl.step3.title, instruction: tmpl.step3.text },
        ];
    }

    const stepsHtml = steps.map(s => `
        <div class="tf-practice-step">
            <span class="tf-practice-num">${s.step}</span>
            <div>
                <strong>${ESC(s.title)}</strong>
                <p>${ESC(s.instruction)}</p>
            </div>
        </div>
    `).join('');

    container.innerHTML = `
        <div class="panel-scroll tune-flow">
            <div class="tf-step tf-step-5">
                <div class="tf-header">
                    <span class="tf-step-num">◉</span>
                    <h3 class="tf-question">Practice</h3>
                </div>
                <div class="tf-practice">
                    ${stepsHtml}
                </div>
                <button class="tf-btn tf-btn-next" onclick="_renderStep6(_tfContainer())">Continue</button>
            </div>
        </div>
    `;
}

// ─── Step 6: Tuning Key ──────────────────────────────────────────────────────

function _renderStep6(container) {
    tuneFlow.step = 6;
    const d = tuneFlow.tuningData;
    const key = d.tuning_key || d.tuningKey || '';

    container.innerHTML = `
        <div class="panel-scroll tune-flow">
            <div class="tf-step tf-step-6">
                <div class="tf-header">
                    <span class="tf-step-num">◉</span>
                    <h3 class="tf-question">Tuning Key</h3>
                </div>
                <div class="tf-key">
                    <p class="tf-key-instruction">This is your anchor. Read it. Hold it. When the frequency starts, let this thought organize your broadcast.</p>
                    <blockquote class="tf-key-quote">"${ESC(key).split(' / ').join('<br>')}"</blockquote>
                </div>
                <button class="tf-btn tf-btn-next" onclick="_renderStep7(_tfContainer())">Play Echo</button>
            </div>
        </div>
    `;
}

// ─── Step 7: Echo (Focused Listening — just the echo, no playlist) ──────────

function _renderStep7(container) {
    tuneFlow.step = 7;
    const d = tuneFlow.tuningData;
    const freq = d.frequency || '';
    const principle = d.principle || '';
    const echoName = d.echo_full_name || d.echo_filename || principle || 'Echo';
    const album = d.echo_album || d.signal_type + '_Signal' || '';
    const signalFolder = album.replace(/_/g, ' ');
    const cleanName = echoName.replace('.mp3','').replace(/_/g,' ');

    container.innerHTML = `
        <div class="panel-scroll tune-flow">
            <div class="tf-step tf-step-7 tf-echo-focused">
                <div class="tf-header">
                    <span class="tf-step-num">&#9673;</span>
                    <h3 class="tf-question">Your Echo</h3>
                </div>
                <div class="tf-echo-card">
                    <div class="tf-echo-title">${ESC(cleanName)}</div>
                    <div class="tf-echo-subtitle">${ESC(signalFolder)}</div>
                    <div id="tfEchoPlayer"></div>
                </div>
                <button type="button" class="tf-btn tf-btn-next tf-btn-complete" onclick="_renderStep8(_tfContainer())">Complete Tuning</button>
            </div>
        </div>
    `;

    // First press plays the day's Echo. The frequency stream is attached behind it.
    _tfPlaySingleEcho(d);
}

let _tfEchoStreamGen = 0;

function _tfPlaySingleEcho(data) {
    data = data || {};
    const signalFolder = (typeof otSignalToFolder === 'function')
        ? otSignalToFolder(data.signal_type) : (data.echo_album || 'Drive_Signal');
    const echo = (typeof otEchoTrack === 'function') ? otEchoTrack(data) : null;
    const filename = (data.echo_filename || '').replace(/\.mp3$/, '') + '.mp3';
    const principle = data.principle || data.echo_full_name || filename.replace(/_/g,' ').replace('.mp3','');
    const track = echo || {
        title: principle + ' (' + signalFolder.replace(/_Signal$/, '').replace(/_/g, ' ') + ' Signal Echo)',
        filename: filename,
        folder: signalFolder,
        principle: principle
    };
    const label = (data.frequency || 'Tuning') + ' Tuning Stream';

    if (typeof otSetPlaylist === 'function') {
        otSetPlaylist([track], {
            source: 'tune',
            label: label,
            autoplay: true,
            startIndex: 0,
            mountId: 'tfEchoPlayer'
        });
    }

    const freq = data.frequency || '';
    if (!freq || typeof OT_PLAYLIST_CDN === 'undefined' || typeof fetch !== 'function') return;
    const gen = ++_tfEchoStreamGen;
    (async function () {
        let tracks = [];
        try {
            const res = await fetch(OT_PLAYLIST_CDN + '/' + String(freq).toLowerCase() + '.json');
            if (res.ok) {
                const rows = (typeof otPlaylistRows === 'function')
                    ? otPlaylistRows(await res.json()) : [];
                if (rows.length && typeof otMapCdnTrack === 'function') {
                    tracks = rows.map(function (t) { return otMapCdnTrack(t, signalFolder); });
                }
            }
        } catch (e) {}
        if (gen !== _tfEchoStreamGen) return;
        if (typeof _otSource !== 'undefined' && _otSource && _otSource !== 'tune') return;
        if (!tracks.length) tracks = [track];
        const placed = (typeof otPlaceEcho === 'function')
            ? otPlaceEcho(tracks, data)
            : { tracks: tracks, index: 0 };
        if (typeof otSetPlaylist !== 'function') return;
        otSetPlaylist(placed.tracks, {
            source: 'tune',
            label: label,
            autoplay: true,
            startIndex: placed.index,
            mountId: 'tfEchoPlayer'
        });
    })();
}

// tfAudio functions removed — step 7 now uses persistent otAudio via _tfsInit/otSetPlaylist

// ─── Step 8: Feedback — "Did the tuning land?" ──────────────────────────────

function _renderStep8(container) {
    tuneFlow.step = 8;
    container.innerHTML = `
        <div class="panel-scroll tune-flow">
            <div class="tf-step tf-step-8">
                <div class="tf-header">
                    <span class="tf-step-num">&#10003;</span>
                    <h3 class="tf-question">Did the tuning land?</h3>
                </div>
                <div class="tf-feedback">
                    <div class="tf-feedback-options tf-landing-options">
                        <button class="tf-feedback-btn tf-land-yes" onclick="_tfSubmitFeedback('yes', this); _tfFinish()">Yes</button>
                        <button class="tf-feedback-btn tf-land-somewhat" onclick="_tfSubmitFeedback('somewhat', this); _tfFinish()">Somewhat</button>
                        <button class="tf-feedback-btn tf-land-no" onclick="_tfSubmitFeedback('no', this); _tfFinish()">No</button>
                    </div>
                </div>
            </div>
        </div>
    `;
}

// Landing response → Love Equation C/D values (matches original app)
const LANDING_RESPONSE_MAP = {
    'yes':      { c: 0.88, d: 0.10 },
    'somewhat': { c: 0.65, d: 0.30 },
    'no':       { c: 0.35, d: 0.55 },
};

function _tfSubmitFeedback(value, el) {
    // Highlight selected
    el.closest('.tf-feedback-options').querySelectorAll('.tf-feedback-btn').forEach(b => b.classList.remove('selected'));
    el.classList.add('selected');

    // Calculate Love Equation if E was declared
    const eStart = tuneFlow.eStart || 0.60;
    const landing = LANDING_RESPONSE_MAP[value] || LANDING_RESPONSE_MAP['somewhat'];
    const beta = 0.85;
    const de_dt = Math.round(beta * (landing.c - landing.d) * eStart * 1000) / 1000;
    const direction = de_dt >= 0 ? 'CONSTRUCTIVE' : 'CORRECTIVE';

    // Log event to backend
    const sessionId = tuneFlow.tuningData?.session_id;
    if (sessionId) {
        fetch('/api/tuning/event', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                session_id: sessionId,
                event_type: 'feedback',
                event_data: {
                    landing: value,
                    e_start: eStart,
                    c_value: landing.c,
                    d_value: landing.d,
                    de_dt: de_dt,
                    signal_direction: direction
                }
            })
        }).catch(() => {});

        // Update session with feedback
        fetch(`/api/tuning/session/${sessionId}`, {
            method: 'PATCH',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                user_feedback: value,
                signal_before: eStart,
                signal_after: de_dt
            })
        }).catch(() => {});
    }
}

function _tfFinish() {
    // Audio continues via persistent otAudio — no pause needed

    // Show completed tuning view
    const container = document.getElementById('panel-tune');
    if (container && tuneFlow.tuningData) {
        _renderCompletedTuning(container, tuneFlow.tuningData);
    }
}

// ─── Completed Tuning View (persistent until midnight) ───────────────────────

let _tfTuneMirrorsGen = 0;
let _tfDropMirrorsGen = 0;

async function _renderCompletedTuning(container, data) {
    _tfTuneMirrorsGen++;
    const rawFreq = data.frequency || '';
    // Normalize: API may return "CLARITY", keys are "Clarity"
    const freq = rawFreq.charAt(0).toUpperCase() + rawFreq.slice(1).toLowerCase();
    const key = data.tuning_key || data.tuningKey || '';
    const principle = data.principle || '';
    const fieldRecord = _tfIsFieldRecord(data);
    let coaching = _tfCoachingText(data, freq, fieldRecord);
    const templateKey = TUNE_TEMPLATE_MAP[freq] || 'coherence';
    let practice = _tfPracticeTrio(data) || TUNE_PRACTICE_TEMPLATES[templateKey];
    const audioUrl = data.audio_url || '';
    const echoName = (data.echo_full_name || data.echo_filename || '').replace('.mp3','').replace(/_/g,' ');
    const album = (data.echo_album || '').replace(/_/g,' ');
    const activity = String(data.context || '').trim();
    const need = String(data.initial_state || '').trim();
    const answerLine = [activity, need].filter(Boolean).join(' · ');
    const recordKicker = fieldRecord ? _tfWords().fieldRecord : _tfWords().yourLastTuning;
    const recordDate = _tfRecordDateLabel(data);

    // Store active session ID for history filtering
    tuneFlow._activeSessionId = data.session_id || '';

    container.innerHTML = `
        <div class="tune-flow tune-complete">
            <div class="tf-logo">
                <img src="/static/mark-tuner.png" alt="Lucid Tuner" class="tf-logo-img">
            </div>
            ${_tfTuneNowTopHTML()}
            <div class="tf-complete-header">
                <span class="tf-complete-title">${ESC(recordKicker)}</span>
                ${recordDate ? `<span class="tf-complete-date">${ESC(recordDate)}</span>` : ''}
                <span class="tf-complete-freq">${ESC(freq)}</span>
                <span class="tf-complete-principle">${ESC(principle)}</span>
                ${!fieldRecord && answerLine ? `<span class="tf-complete-context">${ESC(answerLine)}</span>` : ''}
            </div>

            ${key ? `<div class="tf-complete-section tf-complete-key">
                <span class="tf-section-label">Tuning Key</span>
                <blockquote class="tf-key-quote">"${ESC(key).split(' / ').join('<br>')}"</blockquote>
            </div>` : ''}

            <div class="tf-complete-section">
                <span class="tf-section-label">Coaching</span>
                <p class="tf-coaching-text">${_tfCoachingHTML(coaching)}</p>
            </div>

            <div class="tf-complete-section">
                <span class="tf-section-label">Practice</span>
                <div class="tf-practice tf-practice-compact">
                    ${_tfPracticeCompactHTML(practice)}
                </div>
            </div>

            <div class="tf-complete-section tf-stream-section">
                <span class="tf-section-label">Tuning Stream</span>
                <div id="tfPlayerMount"></div>
            </div>

            <div id="tfTuneMirrors"></div>
            <div id="tfHistory"></div>
        </div>
    `;

    // Init the Tuning Stream player. If something else is already playing,
    // otSetPlaylist paints this mount idle (same rule as Drop / Playlists).
    const live = typeof otAudio !== 'undefined' && otAudio && !otAudio.paused && otAudio.src;
    if (!live) {
        if (typeof otRenderPlayer === 'function') otRenderPlayer('tfPlayerMount');
        if (typeof otInitPlayer === 'function') {
            try { await otInitPlayer(data); } catch (e) {}
        }
    }
    const mounted = document.querySelector('#tfPlayerMount .ot-player');
    if (!mounted && typeof _tfBuildModalPlaylist === 'function') {
        const fColor = (typeof OT_FREQ_COLORS !== 'undefined' && OT_FREQ_COLORS[(data.frequency || '').toUpperCase()]) || 'var(--accent)';
        try {
            await _tfBuildModalPlaylist(data, freq, data.signal_type || '', fColor, 'tfPlayerMount');
        } catch (e) {}
    }

    // Start countdown timer if gated
    if (!_tfCanTuneAgain(tuneFlow.todayCount)) {
        _tfStartCountdown();
    }

    try { await _tfLoadMirror(freq); } catch (e) {}

    // Load echo history below the completed view
    _loadTuneHistory();
}

// ─── Mirrors — checked sources, same order, every tuning player ──────────────

function _tfCheckedMirrorSources() {
    if (typeof window.applyHouseSettingsToMC === 'function') {
        try { window.applyHouseSettingsToMC(); } catch (e) {}
    }
    const feats = (window.MC && MC.features) || {};
    if (feats.mirror === false) return '';
    return String(feats.mirror_sources || feats.mirror_source || '').trim();
}

async function _tfFetchCheckedMirrors() {
    if (window.MCReady) {
        try { await window.MCReady; } catch (e) {}
    }
    const sources = _tfCheckedMirrorSources();
    if (!sources) return { has_mirror: false, mirrors: [] };
    const cacheBust = `v=${window._buildVersion || ''}&d=${new Date().toISOString().slice(0, 10)}`;
    const res = await fetch('/api/mirrors/today?sources=' + encodeURIComponent(sources) + '&' + cacheBust);
    const data = await res.json();
    if (!data || !data.has_mirror) return { has_mirror: false, mirrors: [] };
    const mirrors = data.mirrors || [data];
    return { ...data, has_mirror: true, mirrors };
}

function _tfAppendMirrorCards(mount, mirrors, freqColor, freq) {
    if (!mount) return;
    mount.replaceChildren();
    if (!mirrors || !mirrors.length) return;
    const esc = typeof ESC === 'function' ? ESC : (t => String(t || ''));
    mirrors.forEach((m, idx) => {
        const featured = m.featured;
        if (!featured) return;
        const wrap = document.createElement('div');
        wrap.className = 'tf-complete-section';
        if (m.mirror_type === 'music') {
            const artist = featured.artist || '';
            const title = featured.title || '';
            const lyric = featured.text || '';
            const spotifyId = featured.spotify_id || '';
            const youtubeId = featured.youtube_id || '';
            wrap.innerHTML =
                '<div class="home-mirror" style="border-left-color:' + freqColor + '50;margin-top:0;">' +
                    '<div class="home-mirror-header">' +
                        '<span class="home-mirror-name">' + esc(m.mirror_name) + '</span>' +
                        '<a href="#" class="home-mirror-reflect" style="color:' + freqColor + ';" ' +
                            'onclick="_openMusicPlayer(\'' + _escAttr(freq) + '\',\'' + _escAttr(artist) + '\',\'' + _escAttr(title) + '\',\'' + _escAttr(spotifyId) + '\',\'' + _escAttr(youtubeId) + '\'); return false;">Listen &rarr;</a>' +
                    '</div>' +
                    '<div class="home-mirror-text" style="font-style:italic;">' + esc(lyric) + '</div>' +
                    '<span class="home-mirror-ref" style="color:' + freqColor + ';">' + esc(artist) + ' &mdash; ' + esc(title) + '</span>' +
                '</div>';
        } else {
            wrap.innerHTML =
                '<div class="home-mirror" style="border-left-color:' + freqColor + '50;margin-top:0;">' +
                    '<div class="home-mirror-header">' +
                        '<span class="home-mirror-name">' + esc(m.mirror_name) + '</span>' +
                        (m.entry_count > 1 ? '<a href="#" class="home-mirror-reflect" style="color:' + freqColor + ';" onclick="_tfOpenReflect(' + idx + '); return false;">Reflect &rarr;</a>' : '') +
                    '</div>' +
                    '<div class="home-mirror-text">' + esc(featured.text) + '</div>' +
                    '<span class="home-mirror-ref" style="color:' + freqColor + ';">' + esc(featured.ref) + '</span>' +
                '</div>';
        }
        mount.appendChild(wrap);
    });
}

async function _tfLoadMirror(freq) {
    const gen = ++_tfTuneMirrorsGen;
    try {
        const data = await _tfFetchCheckedMirrors();
        if (gen !== _tfTuneMirrorsGen) return;
        const mirrors = data.mirrors || [];
        const freqUpper = (freq || '').toUpperCase();
        const freqColor = (typeof OT_FREQ_COLORS !== 'undefined' && OT_FREQ_COLORS[freqUpper]) || 'var(--accent)';
        let mount = document.getElementById('tfTuneMirrors');
        if (!mount) {
            const streamSection = document.querySelector('.tf-stream-section');
            if (!streamSection) return;
            mount = document.createElement('div');
            mount.id = 'tfTuneMirrors';
            streamSection.after(mount);
        }
        if (gen !== _tfTuneMirrorsGen) return;
        _tfAppendMirrorCards(mount, mirrors, freqColor, freq);
        window._tfMirrorData = data;
        window._tfMirrorMirrors = mirrors;
        window._tfMirrorColor = freqColor;
    } catch (e) {
        console.warn('[tune-flow] Mirror load failed:', e.message);
    }
}

function _tfOpenReflect(mirrorIdx) {
    const data = window._tfMirrorData;
    const mirrors = window._tfMirrorMirrors;
    if (!data || !mirrors) return;
    const fc = window._tfMirrorColor || 'var(--accent)';

    const m = mirrors[mirrorIdx || 0] || mirrors[0];
    if (!m) return;

    const modal = document.getElementById('reflectModal');
    if (!modal) return;

    document.getElementById('reflectTitle').textContent = data.principle;
    document.getElementById('reflectTitle').style.color = fc;
    document.getElementById('reflectCanon').textContent =
        m.mirror_name + ' — ' + (m.canon || '');

    document.getElementById('reflectBody').innerHTML = m.all_entries.map(e =>
        '<div class="reflect-entry" style="border-left-color:' + fc + '40;">' +
            '<div class="reflect-ref" style="color:' + fc + ';">' + esc(e.ref) + '</div>' +
            '<div class="reflect-passage">' + esc(e.text) + '</div>' +
            '<div class="reflect-thread">' + esc(e.thread) + '</div>' +
        '</div>'
    ).join('');

    modal.style.display = 'flex';
}

function _tfTuneNowTopHTML() {
    const status = `${_tfStreakLine()}${_tfTuneStateHTML()}`;
    if (!_tfFreeTuneUsed()) {
        return `<div class="tf-tune-now-top">${status}<button type="button" class="tf-btn tf-btn-next tf-btn-tune-now" onclick="_tfStartNewTune()">Tune Now</button></div>`;
    }
    // Free daily lock. The sentence says the state. The greyed control still opens Pro.
    const words = _tfWords();
    return `
        <div class="tf-tune-now-top tf-tune-now-locked-wrap">
            ${status}
            <button type="button" class="tf-btn tf-btn-tune-now tf-btn-tune-now-locked" aria-disabled="true" aria-label="${ESC(words.tuneUsed)}" onclick="_tfUpgrade()">
                Tune Now
                <span class="tf-btn-tune-now-cta">Upgrade for unlimited</span>
            </button>
            <div class="tf-countdown">
                <span class="tf-countdown-time" id="tfCountdown">${_tfCountdownStr()}</span>
            </div>
        </div>`;
}

function _tfStartCountdown() {
    if (_tfCountdownInterval) clearInterval(_tfCountdownInterval);
    _tfCountdownInterval = setInterval(() => {
        const el = document.getElementById('tfCountdown');
        if (!el) { clearInterval(_tfCountdownInterval); return; }
        const { ms } = _tfMidnightCountdown();
        if (ms <= 0) {
            // Midnight passed — refresh the tab
            clearInterval(_tfCountdownInterval);
            loadTuneFlow();
            return;
        }
        el.textContent = _tfCountdownStr();
    }, 1000);
}

function _tfStartNewTune() {
    // Free tier: never start a second personal tune the same local day.
    if (_tfBlockIfLocked()) return;
    _tfLoadGen++;
    const container = _tfContainer();
    if (!container) return;
    // Stop any playing audio — new Tune Now = new experience
    _tfStopAudio();
    tuneFlow.step = 1;
    tuneFlow.context = null;
    tuneFlow.mode = null;
    tuneFlow.tuningData = null;
    tuneFlow.error = null;
    _renderStep1(container);
}

// Stop audio for fresh Tune Now — the one exception to "never interrupt"
function _tfStopAudio() {
    if (typeof otAudio !== 'undefined' && otAudio) {
        const wasPlaying = !otAudio.paused;
        // otPause records that silence was asked for, also for a song that
        // was still starting and has no sound yet.
        if (typeof otPause === 'function') otPause();
        else if (wasPlaying) otAudio.pause();
        if (wasPlaying) otAudio.currentTime = 0;
    }
    // Clear pending state so the new flow's player loads fresh
    if (typeof _otPendingPlay !== 'undefined') _otPendingPlay = false;
    // Hide mini player
    if (typeof hideMiniPlayer === 'function') hideMiniPlayer();
}

// ─── Navigation Helpers ──────────────────────────────────────────────────────

function _tfBack(toStep) {
    const container = document.getElementById('panel-tune');
    if (!container) return;
    if (toStep === 1) _renderStep1(container);
}

// "Tune Now" from home — unlimited tiers always start fresh; free is 1/day
function tuneNow() {
    const limit = _tfGetDailyLimit();
    const used = (tuneFlow.todayCount || 0) > 0 && !_tfCanTuneAgain(tuneFlow.todayCount || 0);
    if (limit === -1) {
        // Pro/Operator+: always start a fresh tune flow
        // Stop any playing audio — new Tune Now = shifting gears
        _tfStopAudio();
        tuneFlow._forceNewFlow = true;
        switchToTab('tune');
    } else if (used) {
        // Free tier, daily limit used — show upgrade modal; stay on last tune
        _tfUpgrade();
    } else {
        // Free tier, can still tune — go to tune tab (starts flow if none today)
        switchToTab('tune');
    }
}

// Called after flow completes — increment count for gate logic
function _tfIncrementCount() {
    tuneFlow.todayCount++;
    _tfUpdateHomeButton(); // refresh home button state
}

// ─── Home Button State ──────────────────────────────────────────────────────
// Updates the "Tune Now" button on Home tab: greyed + countdown when used,
// opens upgrade prompt if clicked while gated.

let _tfHomeBtnInterval = null;

async function _tfUpdateHomeButton() {
    const btn = document.getElementById('homeTuneBtn');
    const label = document.getElementById('homeTuneLabel');
    if (!btn || !label) return;

    // Determine today's count if not already known
    if (tuneFlow.todayCount === 0 && !tuneFlow.tuningData) {
        try {
            const resp = await fetch('/api/tuning/history?limit=20');
            const data = await resp.json();
            const sessions = data.sessions || data || [];
            if (Array.isArray(sessions)) {
                tuneFlow.todayCount = sessions.filter(t => _tfIsPersonalTuneToday(t)).length;
            }
        } catch (e) {}
    }

    if (_tfHomeBtnInterval) { clearInterval(_tfHomeBtnInterval); _tfHomeBtnInterval = null; }

    if (!_tfCanTuneAgain(tuneFlow.todayCount) && tuneFlow.todayCount > 0) {
        // Free tier gated — grey out, show countdown, open upgrade modal on click
        btn.classList.add('home-nav-btn-disabled');
        label.innerHTML = `${_tfCountdownStr()}<span style="display:block;font-size:0.6rem;opacity:0.6;margin-top:2px;">Go Operator</span>`;
        btn.onclick = function() { _tfUpgrade(); };

        // Update countdown every second
        _tfHomeBtnInterval = setInterval(() => {
            const l = document.getElementById('homeTuneLabel');
            if (!l) { clearInterval(_tfHomeBtnInterval); return; }
            const { ms } = _tfMidnightCountdown();
            if (ms <= 0) {
                clearInterval(_tfHomeBtnInterval);
                _tfUpdateHomeButton(); // midnight reset
                return;
            }
            l.innerHTML = `${_tfCountdownStr()}<span style="display:block;font-size:0.6rem;opacity:0.6;margin-top:2px;">Get unlimited</span>`;
        }, 1000);
    } else {
        // Available — normal state
        btn.classList.remove('home-nav-btn-disabled');
        label.textContent = 'Tune';
        btn.onclick = function() { tuneNow(); };
    }
}

// The tune-limit upsell opens the full upgrade modal (same as "Go further"),
// falling back to the tune-specific prompt only if it isn't loaded.
function _tfUpgrade() {
    if (typeof showUpgradeModal === 'function') return showUpgradeModal();
    return _tfShowUpgradePrompt();
}

function _tfShowUpgradePrompt() {
    // Remove existing modal if present
    const existing = document.getElementById('tf-upgrade-overlay');
    if (existing) { existing.remove(); return; }

    const overlay = document.createElement('div');
    overlay.id = 'tf-upgrade-overlay';
    overlay.className = 'upgrade-overlay';
    overlay.onclick = function(e) { if (e.target === overlay) overlay.remove(); };

    overlay.innerHTML = `
        <div class="upgrade-modal">
            <button class="upgrade-close" onclick="document.getElementById('tf-upgrade-overlay').remove()">&times;</button>
            <div class="upgrade-modal-icon" style="color:var(--daily-freq)">
                <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
                    <circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/>
                </svg>
            </div>
            <h2 class="upgrade-modal-title">Unlimited tuning with Operator</h2>
            <p class="upgrade-modal-sub">You've used today's free tune. Become an Operator to tune whenever you need to realign — plus the full platform.</p>
            <div class="upgrade-features">
                <div class="upgrade-feature-row">
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="var(--daily-freq)" stroke-width="2"><polyline points="20 6 9 17 4 12"/></svg>
                    <span>Unlimited tunings, whenever you need realignment</span>
                </div>
                <div class="upgrade-feature-row">
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="var(--daily-freq)" stroke-width="2"><polyline points="20 6 9 17 4 12"/></svg>
                    <span>Creation Flows, calendar, files, tasks</span>
                </div>
                <div class="upgrade-feature-row">
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="var(--daily-freq)" stroke-width="2"><polyline points="20 6 9 17 4 12"/></svg>
                    <span>Marketplace access — and the path to your own Cove</span>
                </div>
            </div>
            <div class="upgrade-price">
                <span class="upgrade-price-amount" style="color:var(--daily-freq)">$12</span>
                <span class="upgrade-price-period">/month</span>
            </div>
            <button class="upgrade-cta-btn" onclick="document.getElementById('tf-upgrade-overlay').remove(); if (typeof showUpgradeModal === 'function') showUpgradeModal();">
                Become an Operator
            </button>
            <p class="upgrade-fine">Next free tune resets at midnight &middot; ${_tfCountdownStr()}</p>
        </div>
    `;
    document.body.appendChild(overlay);
}


async function _tfStartProCheckout() {
    const btn = document.getElementById('tfUpgradeProBtn');
    if (!btn) return;
    btn.disabled = true;
    btn.textContent = 'Loading...';

    try {
        // Get user info from MC
        const email = MC.presence?.email;
        const name = MC.presence?.display_name || MC.presence?.username || '';
        if (!email) {
            alert('Please sign in to upgrade.');
            btn.disabled = false;
            btn.textContent = 'Upgrade to Pro';
            return;
        }

        // Get referral code if user was referred
        let ref = null;
        try {
            const refRes = await fetch('/api/account/referral-code');
            const refData = await refRes.json();
            ref = refData.ref || null;
        } catch(e) {}

        // Create Stripe checkout session via Socrates commerce API
        const res = await fetch('https://api.lucidcove.org/api/commerce/checkout/session', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                plan_type: 'pro_monthly',
                email: email,
                name: name,
                ref: ref,
                success_url: window.location.origin + '/?upgraded=pro',
                cancel_url: window.location.origin + '/',
            }),
        });

        const data = await res.json();

        if (data.success && data.url) {
            // Redirect to Stripe Checkout
            window.location.href = data.url;
        } else {
            alert(data.error || 'Unable to start checkout. Please try again.');
            btn.disabled = false;
            btn.textContent = 'Upgrade to Pro';
        }
    } catch(e) {
        console.error('[tune-flow] Checkout error:', e);
        alert('Unable to connect to payment system. Please try again.');
        btn.disabled = false;
        btn.textContent = 'Upgrade to Pro';
    }
}

// ═══════════════════════════════════════════════════════════════════════════════
// ECHO HISTORY — Previous tunings (Broadcast Log)
// Shows last 5 past tunings below completed view. Tap opens full tuning modal.
// "See full tuning history" opens paginated modal with all past sessions.
// ═══════════════════════════════════════════════════════════════════════════════

// Cache fetched history so modal doesn't re-fetch
let _tfHistoryCache = null;

async function _loadTuneHistory() {
    const container = document.getElementById('tfHistory');
    if (!container) return;

    try {
        const resp = await fetch('/api/tuning/history?limit=50');
        const data = await resp.json();
        const sessions = data.sessions || [];

        // Filter out only the currently displayed session (not all of today)
        const activeId = tuneFlow._activeSessionId || '';
        const past = sessions.filter(s => s.session_id !== activeId);
        _tfHistoryCache = past;

        if (!past.length) {
            container.innerHTML = '';
            return;
        }

        // Show only last 5
        const recent = past.slice(0, 5);

        let html = '<div class="tf-history">';
        html += `<div class="tf-history-header">${ESC(_tfWords().yourTuneHistory)}</div>`;
        html += _tfRenderHistRows(recent);

        if (past.length > 5) {
            html += `<button class="tf-hist-see-all" onclick="_tfOpenFullHistory()">See full tuning history</button>`;
        }

        html += '</div>';
        container.innerHTML = html;
    } catch (e) {
        container.innerHTML = '';
    }
}

function _tfRenderHistRows(sessions) {
    let html = '';
    let lastDate = '';

    sessions.forEach((s, idx) => {
        const date = s.date || '';
        if (date !== lastDate) {
            html += `<div class="tf-history-date">${ESC(_tfFormatHistDate(date))}</div>`;
            lastDate = date;
        }

        const rawFreq = s.frequency || '';
        const freq = rawFreq.charAt(0).toUpperCase() + rawFreq.slice(1).toLowerCase();
        const freqColor = typeof lpColor === 'function' ? lpColor(rawFreq) : 'var(--accent)';
        const principle = s.principle || '';
        const dateLabel = _tfFormatHistDate(date);
        const timeStr = s.time ? s.time.substring(0, 5) : '';

        const fBadge = typeof lpFreqBadgeHTML === 'function'
            ? lpFreqBadgeHTML(rawFreq)
            : `<span class="freq-badge" style="color:${freqColor};">${ESC(freq)}</span>`;

        html += `<div class="tf-hist-row" data-idx="${idx}" onclick="_tfOpenTuningModal(${idx})">
            <div class="tf-hist-summary">
                ${fBadge}
                <span class="tf-hist-principle" style="color:${freqColor};">${ESC(principle)}</span>
                <span class="tf-hist-date-time">${ESC(dateLabel)} ${ESC(timeStr)}</span>
            </div>
        </div>`;
    });

    return html;
}

async function _tfOpenTuningModal(idx) {
    const sessions = _tfHistoryCache;
    if (!sessions || !sessions[idx]) return;
    const s = sessions[idx];
    await _tfShowTuningDetail(s);
}

function _tfOrdinal(n) {
    const num = Number(n);
    if (!Number.isFinite(num) || num <= 0) return '';
    const s = ['th', 'st', 'nd', 'rd'];
    const v = num % 100;
    return num + (s[(v - 20) % 10] || s[v] || s[0]);
}

function _tfRecordDateLabel(data) {
    if (!data) return "";
    if (data.date) return _tfFullDropDate(data.date);
    const day = _tfSessionLocalDay(data);
    return day ? _tfFullDropDate(day) : "";
}

function _tfFullDropDate(dateStr) {
    if (!dateStr) return '';
    try {
        const d = new Date(String(dateStr).slice(0, 10) + 'T12:00:00');
        return d.toLocaleDateString('en-US', {
            weekday: 'long', month: 'long', day: 'numeric', year: 'numeric',
        });
    } catch (e) {
        return String(dateStr);
    }
}

function _tfPracticeStep(item, i) {
    if (typeof item === 'object' && item) {
        const title = String(item.title || '').trim();
        const numbered = !title || /^\d+$/.test(title);
        return {
            title: numbered ? '' : title,
            text: item.instruction || item.text || '',
        };
    }
    return { title: '', text: String(item || '') };
}

function _tfPracticeStepHTML(step, num, freqColor) {
    const title = (step && step.title) ? String(step.title) : '';
    const text = (step && step.text) ? String(step.text) : '';
    const titleHtml = title
        ? `<div class="ot-step-title" style="color:${freqColor};">${ESC(title)}</div>`
        : '';
    return `<div class="ot-step"><div class="ot-step-num" style="background:${freqColor};">${num}</div><div class="ot-step-body">${titleHtml}<div class="ot-step-text">${ESC(text)}</div></div></div>`;
}

function _tfLoveEqHTML(le, freqColor) {
    if (!le || typeof le !== 'object') return '';
    const beta = Number(le.beta), E = Number(le.E), C = Number(le.C), D = Number(le.D);
    if ([beta, E, C, D].every(Number.isFinite)) {
        const dEdt = beta * (C - D) * E;
        const direction = dEdt >= 0 ? 'CONSTRUCTIVE' : 'DECONSTRUCTIVE';
        const parts = [
            'β=' + beta.toFixed(2),
            'E=' + E.toFixed(2),
            'C=' + C.toFixed(2),
            'D=' + D.toFixed(2),
        ];
        return `<div class="ot-card ot-eq" style="border-color:${freqColor}40;border-left:3px solid ${freqColor};">
            <div class="ot-label" style="color:${freqColor};">Love Equation</div>
            <div class="ot-eq-bar">
                <span class="ot-eq-val" style="color:${freqColor};">dE/dt = ${dEdt.toFixed(4)} (${direction})</span>
                <span class="ot-eq-detail">${ESC(parts.join('  '))}</span>
            </div>
        </div>`;
    }
    if (le.value == null && !le.direction) return '';
    const dir = le.direction || '';
    const val = le.value != null && Number.isFinite(Number(le.value))
        ? Number(le.value).toFixed(4) : '';
    return `<div class="ot-card ot-eq">
        <div class="ot-label" style="color:${freqColor};">Love Equation</div>
        <div class="ot-eq-bar">
            <span class="ot-eq-val" style="color:${freqColor};">${ESC(dir)}${val ? ' ' + val : ''}</span>
        </div>
    </div>`;
}

async function _tfShowTuningDetail(s) {
    _tfDropMirrorsGen++;
    // Remove existing modal
    const existing = document.getElementById('tf-tuning-modal');
    if (existing) existing.remove();
    // Do not pause or rewind. Live audio keeps going until Tune Now or a new track.

    const rawFreq = s.frequency || '';
    const freq = rawFreq.charAt(0).toUpperCase() + rawFreq.slice(1).toLowerCase();
    const freqColor = typeof lpColor === 'function' ? lpColor(rawFreq) : 'var(--accent)';
    const principle = s.principle || '';
    const key = s.tuning_key || '';
    const audioUrl = s.audio_url || '';
    const signal = String(s.signal_type || '').replace(/_Signal$/, '').replace(/_/g, ' ');
    const dayLabel = _tfOrdinal(s.lt_echo_num || s.tuning_day || '');
    const fullDate = _tfFullDropDate(s.date || '');
    const streamName = freq ? (freq + ' Tuning Stream') : 'Tuning Stream';

    let coaching = _tfCoachingText(s, freq, _tfIsFieldRecord(s));
    const templateKey = TUNE_TEMPLATE_MAP[freq] || 'coherence';
    let practice = _tfPracticeTrio(s) || TUNE_PRACTICE_TEMPLATES[templateKey];

    const overlay = document.createElement('div');
    overlay.id = 'tf-tuning-modal';
    overlay.className = 'tf-modal-overlay';
    overlay.onclick = function(e) { if (e.target === overlay) _tfCloseDetailModal(); };

    overlay.innerHTML = `
        <div class="tf-modal tf-modal-drop">
            <button class="tf-modal-close" onclick="_tfCloseDetailModal()">&times;</button>

            <div class="drop-header">
                ${dayLabel ? `<div class="drop-tuning-day" style="color:${freqColor}80;">LT's ${ESC(dayLabel)} Consecutive Tuning</div>` : ''}
                ${fullDate ? `<div class="drop-date" style="color:${freqColor}aa;">${ESC(fullDate)}</div>` : ''}
                ${freq ? `<div class="drop-alignment" style="color:${freqColor};">${ESC((freq || '').toUpperCase())}</div>` : ''}
                <div class="drop-principle" style="color:${freqColor};">${ESC(principle)}</div>
                ${signal ? `<div class="drop-signal">${ESC(signal)} Signal</div>` : ''}
            </div>

            ${key ? `<div class="ot-card ot-key" style="border-left-color:${freqColor};">
                <div class="ot-label" style="color:${freqColor};">Tuning Key</div>
                <div class="ot-text italic">"${ESC(key).split(' / ').join('<br>')}"</div>
            </div>` : ''}

            ${coaching ? `<div class="ot-card">
                <div class="ot-label">Coaching</div>
                <div class="ot-text">${_tfCoachingHTML(coaching)}</div>
            </div>` : ''}

            ${practice ? `<div class="ot-practice">
                <div class="ot-practice-label" style="color:${freqColor};">Practice</div>
                <div class="ot-practice-steps">
                    ${_tfPracticeStepHTML(practice.step1, 1, freqColor)}
                    ${_tfPracticeStepHTML(practice.step2, 2, freqColor)}
                    ${_tfPracticeStepHTML(practice.step3, 3, freqColor)}
                </div>
            </div>` : ''}

            <div class="ot-stream-label">&#9654; PRESS PLAY TO ACTIVATE YOUR
                <div style="font-size:1rem;font-weight:700;letter-spacing:0.1em;margin-top:6px;color:${freqColor};">${ESC(streamName)}</div>
            </div>
            <div id="tfModalPlayer"></div>
            ${_tfLoveEqHTML(s.love_equation, freqColor)}
            <div id="tfDropMirrors"></div>
            <div class="tf-drop-history" id="tfDropHistory" style="display:none;">
                <div class="tf-history-header">${ESC(_tfWords().fieldHistory)}</div>
                <div id="tfDropRecent"></div>
            </div>
        </div>
    `;

    document.body.appendChild(overlay);

    // Same module as drop.lucidprinciples.com — always mount the player.
    if (typeof otSetPlaylist === 'function') {
        const freqUpper = rawFreq.toUpperCase();
        const fColor = (typeof OT_FREQ_COLORS !== 'undefined' && OT_FREQ_COLORS[freqUpper]) || freqColor;
        const rawFolder = s.signal_type || (audioUrl ? audioUrl.split('/').slice(-2, -1)[0] : '') || '';
        const folder = (typeof otSignalToFolder === 'function')
            ? otSignalToFolder(rawFolder) : rawFolder;
        try {
            await _tfBuildModalPlaylist(s, freq, folder, fColor);
        } catch (e) {
            console.error('[tune-history] Player init error:', e);
        }
    }
    try { await _tfLoadDropMirrors(s, freqColor); } catch (e) {}
    if (s._dropHub) {
        try { await _tfLoadDropArchive(); } catch (e) {}
    }
}

async function _tfLoadDropArchive() {
    const container = document.getElementById('tfDropRecent');
    const section = document.getElementById('tfDropHistory');
    if (!container || !section) return;
    try {
        const resp = await fetch('/api/tuning/recent-drops?limit=10');
        const data = await resp.json();
        const drops = data.drops || [];
        window._tfDropRecent = drops;
        if (!drops.length) return;
        let html = '';
        drops.forEach((d, idx) => {
            const rawFreq = d.frequency || '';
            const freq = rawFreq.charAt(0).toUpperCase() + rawFreq.slice(1).toLowerCase();
            const freqColor = (typeof lpColor === 'function')
                ? lpColor(rawFreq)
                : ((typeof OT_FREQ_COLORS !== 'undefined' && OT_FREQ_COLORS[rawFreq.toUpperCase()]) || 'var(--accent)');
            const principle = d.principle || '';
            const dateLabel = (typeof _tfFullDropDate === 'function')
                ? _tfFullDropDate(d.date || '')
                : (d.date || '');
            const signal = String(d.signal_type || '').replace(/_Signal$/, '').replace(/_/g, ' ');
            const meta = [freq, signal, dateLabel].filter(Boolean).join(' / ');
            html += `<div class="tf-hist-row history-item" onclick="_tfOpenDropArchive(${idx})">
                <div class="history-dot" style="background:${freqColor};box-shadow:0 0 6px ${freqColor}66;"></div>
                <div class="history-info">
                    <div class="history-principle" style="color:${freqColor};">${ESC(principle)}</div>
                    <div class="history-meta">${ESC(meta)}</div>
                </div>
                <div class="history-arrow">&#8250;</div>
            </div>`;
        });
        container.innerHTML = html;
        section.style.display = '';
    } catch (e) {}
}

async function _tfOpenDropArchive(idx) {
    const drops = window._tfDropRecent;
    if (!drops || !drops[idx]) return;
    const d = drops[idx];
    await _tfShowTuningDetail({
        frequency: d.frequency || '',
        principle: d.principle || '',
        tuning_key: d.tuning_key || '',
        audio_url: d.audio_url || '',
        date: d.date || '',
        signal_type: d.signal_type || '',
        universal_coaching: d.coaching || d.universal_coaching || '',
        universal_practice: d.universal_practice || null,
        practice_steps: d.practice_steps || d.practice || null,
        from_public_drop: true,
        lt_echo_num: d.sequence || d.lt_echo_num || d.tuning_day || '',
        love_equation: d.love_equation || (d.love_value != null ? { value: d.love_value } : null),
        _fromArchive: true,
    });
}

async function _tfLoadDropMirrors(s, freqColor) {
    const gen = ++_tfDropMirrorsGen;
    const mount = document.getElementById('tfDropMirrors');
    if (!mount) return;
    try {
        const data = await _tfFetchCheckedMirrors();
        if (gen !== _tfDropMirrorsGen) return;
        const mirrors = data.mirrors || [];
        const live = document.getElementById('tfDropMirrors');
        if (!live || gen !== _tfDropMirrorsGen) return;
        _tfAppendMirrorCards(live, mirrors, freqColor, s.frequency || '');
        window._tfMirrorData = data;
        window._tfMirrorMirrors = mirrors;
        window._tfMirrorColor = freqColor;
    } catch (e) {}
}

function _tfCloseDetailModal() {
    _tfDropMirrorsGen++;
    const modal = document.getElementById('tf-tuning-modal');
    if (modal) modal.remove();
    if (typeof otAudio !== 'undefined' && otAudio && otAudio.src && typeof showMiniPlayer === 'function') {
        showMiniPlayer();
    }
}

async function _tfBuildModalPlaylist(s, freq, signalFolder, freqColor, mountId) {
    let tracks = [];
    let loaded = false;

    // Try CDN frequency playlist first
    if (freq && typeof OT_PLAYLIST_CDN !== 'undefined') {
        try {
            const res = await fetch(OT_PLAYLIST_CDN + '/' + freq.toLowerCase() + '.json');
            if (res.ok) {
                const rows = (typeof otPlaylistRows === 'function')
                    ? otPlaylistRows(await res.json()) : [];
                if (rows.length > 0 && typeof otMapCdnTrack === 'function') {
                    tracks = rows.map(t => otMapCdnTrack(t, signalFolder));
                    loaded = true;
                }
            }
        } catch (e) {}
    }

    // Fallback to signal folder tracks
    const folder = (typeof otSignalToFolder === 'function')
        ? otSignalToFolder(signalFolder || s.signal_type) : (signalFolder || 'Raw_Signal');
    if (!loaded && typeof otBuildTracks === 'function') {
        tracks = otBuildTracks(folder);
    }

    if (!tracks.length) {
        const filename = (s.echo_filename || (s.audio_url || '').split('/').pop() || '').replace(/^\s+/, '');
        if (filename) {
            tracks = [{
                title: (s.principle || freq) + ' Echo',
                filename: filename.endsWith('.mp3') ? filename : filename + '.mp3',
                folder: folder,
                principle: s.principle || freq,
            }];
        }
    }

    const placed = (typeof otPlaceEcho === "function")
        ? otPlaceEcho(tracks, s)
        : { tracks: tracks, index: 0 };
    tracks = placed.tracks;
    if (!tracks.length) return;

    otSetPlaylist(tracks, {
        source: 'history',
        label: freq + ' Tuning Stream',
        freqColor: freqColor,
        autoplay: false,
        startIndex: placed.index,
        mountId: mountId || 'tfModalPlayer',
    });
}

// ── Full History Modal ──────────────────────────────────────────────────────

function _tfOpenFullHistory() {
    const existing = document.getElementById('tf-fullhist-modal');
    if (existing) existing.remove();

    const overlay = document.createElement('div');
    overlay.id = 'tf-fullhist-modal';
    overlay.className = 'tf-modal-overlay';
    overlay.onclick = function(e) { if (e.target === overlay) overlay.remove(); };

    overlay.innerHTML = `
        <div class="tf-modal tf-modal-full">
            <button class="tf-modal-close" onclick="document.getElementById('tf-fullhist-modal').remove()">&times;</button>
            <div class="tf-modal-header">
                <div class="tf-modal-freq">Previous Tunings</div>
            </div>
            <div class="tf-fullhist-list" id="tfFullHistList"></div>
        </div>
    `;

    document.body.appendChild(overlay);
    _tfRenderFullHistPage(0);
}

const TF_HIST_PAGE_SIZE = 10;

function _tfRenderFullHistPage(offset) {
    const list = document.getElementById('tfFullHistList');
    if (!list) return;

    const sessions = _tfHistoryCache || [];
    const page = sessions.slice(offset, offset + TF_HIST_PAGE_SIZE);

    if (!page.length && offset === 0) {
        list.innerHTML = '<div class="empty-msg">No previous tunings.</div>';
        return;
    }

    // Render rows — tapping opens the detail modal on top
    let html = '';
    let lastDate = '';

    page.forEach((s, i) => {
        const globalIdx = offset + i;
        const date = s.date || '';
        if (date !== lastDate) {
            html += `<div class="tf-history-date">${ESC(_tfFormatHistDate(date))}</div>`;
            lastDate = date;
        }

        const rawFreq = s.frequency || '';
        const freq = rawFreq.charAt(0).toUpperCase() + rawFreq.slice(1).toLowerCase();
        const freqColor = typeof lpColor === 'function' ? lpColor(rawFreq) : 'var(--accent)';
        const principle = s.principle || '';
        const dateLabel = _tfFormatHistDate(date);
        const timeStr = s.time ? s.time.substring(0, 5) : '';

        const fBadge = typeof lpFreqBadgeHTML === 'function'
            ? lpFreqBadgeHTML(rawFreq)
            : `<span class="freq-badge" style="color:${freqColor};">${ESC(freq)}</span>`;

        html += `<div class="tf-hist-row" onclick="_tfOpenTuningModal(${globalIdx})">
            <div class="tf-hist-summary">
                ${fBadge}
                <span class="tf-hist-principle" style="color:${freqColor};">${ESC(principle)}</span>
                <span class="tf-hist-date-time">${ESC(dateLabel)} ${ESC(timeStr)}</span>
            </div>
        </div>`;
    });

    // Show more button
    if (offset + TF_HIST_PAGE_SIZE < sessions.length) {
        const nextOffset = offset + TF_HIST_PAGE_SIZE;
        html += `<button class="tf-hist-see-all" onclick="_tfAppendFullHistPage(${nextOffset})">Show more</button>`;
    }

    if (offset === 0) {
        list.innerHTML = html;
    } else {
        // Append mode — remove old "show more" button first
        const oldBtn = list.querySelector('.tf-hist-see-all');
        if (oldBtn) oldBtn.remove();
        list.insertAdjacentHTML('beforeend', html);
    }
}

function _tfAppendFullHistPage(offset) {
    _tfRenderFullHistPage(offset);
}

// ── Helpers ─────────────────────────────────────────────────────────────────

function _tfFormatHistDate(dateStr) {
    if (!dateStr) return '';
    try {
        const [y, m, d] = dateStr.split('-').map(Number);
        const date = new Date(y, m - 1, d);
        const today = new Date();
        const yesterday = new Date(today);
        yesterday.setDate(yesterday.getDate() - 1);

        if (date.toDateString() === today.toDateString()) return 'Today';
        if (date.toDateString() === yesterday.toDateString()) return 'Yesterday';

        const diffDays = Math.floor((today - date) / 86400000);
        if (diffDays < 7) return formatDate(dateStr, { weekday: 'long' });

        return formatDate(dateStr, { month: 'short', day: 'numeric' });
    } catch (e) {
        return dateStr;
    }
}

// ═══════════════════════════════════════════════════════════════════════════════
// TUNING STREAM — Uses shared player template (tuning-panel.js)
// Builds frequency playlist and hands off to otSetPlaylist with mountId
// ═══════════════════════════════════════════════════════════════════════════════

async function _tfsInit(data) {
    const rawFreq = data.frequency || '';
    const freq = rawFreq.charAt(0).toUpperCase() + rawFreq.slice(1).toLowerCase();
    const signalFolder = (typeof otSignalToFolder === 'function') ? otSignalToFolder(data.signal_type) : 'Raw_Signal';

    // Build track list — CDN frequency playlist or signal-type fallback
    let tracks = [];
    let loaded = false;
    if (freq && typeof OT_PLAYLIST_CDN !== 'undefined') {
        try {
            const res = await fetch(OT_PLAYLIST_CDN + '/' + freq.toLowerCase() + '.json');
            if (res.ok) {
                const rows = (typeof otPlaylistRows === 'function')
                    ? otPlaylistRows(await res.json()) : [];
                if (rows.length > 0 && typeof otMapCdnTrack === 'function') {
                    tracks = rows.map(t => otMapCdnTrack(t, signalFolder));
                    loaded = true;
                }
            }
        } catch (e) {}
    }
    if (!loaded && typeof otBuildTracks === 'function') {
        tracks = otBuildTracks(signalFolder);
    }

    const placed = (typeof otPlaceEcho === "function")
        ? otPlaceEcho(tracks, data)
        : { tracks: tracks, index: 0 };
    tracks = placed.tracks;
    const startIndex = placed.index;

    // Get frequency color
    const freqUpper = freq.toUpperCase();
    const freqColor = (typeof OT_FREQ_COLORS !== 'undefined' && OT_FREQ_COLORS[freqUpper]) || 'var(--accent)';

    // Render player template + load tracks (no autoplay — user presses play)
    if (typeof otSetPlaylist === 'function') {
        otSetPlaylist(tracks, {
            source: 'tune',
            label: freq + ' Tuning Stream',
            freqColor: freqColor,
            autoplay: false,
            startIndex: startIndex,
            mountId: 'tfPlayerMount'
        });
    }
}
