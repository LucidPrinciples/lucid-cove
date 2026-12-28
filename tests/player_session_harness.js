// Behavioral checks for a session: one long file with songs inside it.
// Run: node tests/player_session_harness.js
const { sandbox, vm } = require('./player_car_harness.js');

const tests = `
function fail(msg) { throw new Error(msg); }
var steps = [];
var ended = 0;
function one(file) {
  return { title: 'Morning', filename: file, folder: 'morning', cdnBase: 'https://audio.example/sessions', principle: '', sessionId: 'morning' };
}
function startSession(file) {
  otSetPlaylist([one(file)], {
    autoplay: true,
    source: 'session',
    label: 'Morning',
    onStep: function (d) { steps.push(d); return true; },
    onEnded: function () { ended += 1; },
  });
  return liveAudio();
}

// 1. Next and previous step inside the file. They do not reload it.
var a = startSession('tones.mp3');
if (!a || a.src.indexOf('sessions/morning/tones.mp3') === -1) fail('session file not loaded: ' + (a && a.src));
var plays = a.playCount;
a.currentTime = 100;
otNext();
otPrev();
if (steps.join(',') !== '1,-1') fail('buttons should step, got ' + steps.join(','));
if (a.currentTime !== 100) fail('a step restarted the file');
if (a.playCount !== plays) fail('a step called play again');
if (a.src.indexOf('tones.mp3') === -1) fail('a step changed the file');

// 2. The other file goes on at the same second, still playing.
a.currentTime = 437;
if (!otSwapFile(one('no-tones.mp3'))) fail('swap refused');
if (a.src.indexOf('no-tones.mp3') === -1) fail('swap did not change the file: ' + a.src);
if (a.currentTime !== 437) fail('swap lost the place: ' + a.currentTime);
if (a.paused) fail('swap stopped a playing session');
if (otTracks[0].filename !== 'no-tones.mp3') fail('the queue still names the old file');
if (liveAudio() !== a) fail('swap moved to another element');
// A browser fires playing once the new file sounds. That ends the src-change hold.
a.dispatch('playing');

// A paused session stays paused through a swap.
a.pause();
var paused = a.playCount;
a.currentTime = 500;
otSwapFile(one('tones.mp3'));
if (a.playCount !== paused) fail('swap started a paused session');
if (a.currentTime !== 500) fail('paused swap lost the place: ' + a.currentTime);

// 3. The end stops. It does not start again.
a = startSession('tones.mp3');
plays = a.playCount;
a.currentTime = 180;
a.paused = true;
a.dispatch('ended');
if (ended !== 1) fail('the end hook did not run');
if (a.playCount !== plays) fail('the file started again at its end');
if (otIsPlaying) fail('the player still says playing after the end');

// 4. A failed load never steps a song.
a = startSession('tones.mp3');
steps.length = 0;
_otWantAudio = true;
_otConsecutiveErrors = 0;
_otRetriedThisTrack = true;
_otResolveError();
if (steps.length) fail('a failed load stepped a song');

// 5. The playing file is not loaded a second time as its own next track.
_otPreloadIndex = -1;
_otPreloadIndexTrack(0);
if (_otPreloadIndex !== -1) fail('a one-track queue preloaded itself');

// 6. Another queue drops the hooks. A playlist changes tracks again.
otSetPlaylist([
  { title: 'P0', filename: 'P0.mp3', folder: 'Raw_Signal', principle: 'P0' },
  { title: 'P1', filename: 'P1.mp3', folder: 'Raw_Signal', principle: 'P1' },
], { autoplay: true, startIndex: 0, label: 'P' });
steps.length = 0;
ended = 0;
otNext();
if (steps.length) fail('a playlist called the session step');
if (nodes.mpTitle.textContent !== 'P1') fail('playlist next did not change track, got ' + nodes.mpTitle.textContent);
liveAudio().dispatch('ended');
if (ended !== 0) fail('a playlist called the session end');
`;

try {
  vm.runInContext(tests, sandbox, { filename: 'player-session-tests.js' });
  process.stdout.write(JSON.stringify({ ok: true }));
} catch (err) {
  console.error(err && err.stack ? err.stack : err);
  process.exit(1);
}
