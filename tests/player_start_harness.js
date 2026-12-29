// Behavioral checks for a start the phone interrupts, and for the stall watch.
// Run: node tests/player_start_harness.js
const { sandbox, vm } = require('./player_car_harness.js');

sandbox.tick = () => new Promise((resolve) => setImmediate(resolve));

const tests = `
(async function () {
function fail(msg) { throw new Error(msg); }
function tracks(prefix, n) {
  var out = [];
  for (var i = 0; i < n; i++) {
    out.push({ title: prefix + i, filename: prefix + i + '.mp3', folder: 'Raw_Signal', principle: prefix + i });
  }
  return out;
}
function title() { return nodes.mpTitle.textContent; }
function countLog(event, reason) {
  return otPlayerLogEntries().filter(function (e) {
    return e.event === event && (reason == null || e.reason === reason);
  }).length;
}
function hasLog(event, reason) { return countLog(event, reason) > 0; }
// A song ends the way an iPhone reports it: pause, then ended.
function endSong(el) {
  el.paused = true;
  el.dispatch('pause');
  el.ended = true;
  el.dispatch('ended');
}
// The events a phone sends after the player set the next file and asked to play.
function loadBegins(el) {
  el.dispatch('abort');
  el.dispatch('emptied');
  el.dispatch('waiting');
  el.dispatch('loadstart');
}
// The phone pauses the element itself. No button, no player call.
async function phonePauses(el) {
  var open = el._settle;
  el._settle = null;
  el.paused = true;
  el.dispatch('pause');
  if (open) open.reject({ name: 'AbortError', message: 'interrupted by a call to pause()' });
  await tick();
}
async function soundStarts(el) {
  var open = el._settle;
  el._settle = null;
  el.readyState = 4;
  // Sound means the playhead moves. The stall watch reads it.
  el.currentTime = (el.currentTime || 0) + 5;
  if (open) open.resolve();
  el.dispatch('playing');
  await tick();
}

navigator.maxTouchPoints = 1;

// 1. The drive of 12-29: the third song ends locked, the fourth is set and
// asked to play, and the phone pauses it 33 ms after loadstart.
otSetPlaylist(tracks('L', 6), { autoplay: true, startIndex: 0, label: 'L' });
var el = liveAudio();
document.hidden = true;
el._manual = true;
var before = title();
var plays = el.playCount;
endSong(el);
if (title() === before) fail('ended did not go to the next song');
if (el.playCount !== plays + 1) fail('the next song was not asked to play');
loadBegins(el);
flush(33);
await phonePauses(el);
if (!_otWantAudio) fail("the phone's pause was taken as the listener's");
if (el.playCount !== plays + 2) fail('the interrupted start was not asked again, plays ' + (el.playCount - plays));
if (el.paused) fail('the element was left paused');
if (!hasLog('pause', 'start')) fail('the interrupted start was not logged');
if (!hasLog('retry', 'start 1 pause')) fail('the second request was not logged');
if (!hasLog('play-blocked', 'AbortError load')) fail('the refused request was not logged with its origin');
el.readyState = 1;
el.dispatch('loadedmetadata');
el.dispatch('canplay');
if (el.playCount !== plays + 2) fail('a load event asked again while the element was not paused');
await soundStarts(el);
if (_otStartPending) fail('sound did not close the start');
if (_otNeedsResume) fail('a start that sounded still waits for the foreground');
if (media.playbackState !== 'playing') fail('lock screen state was ' + media.playbackState);
flush(30000);
if (el.playCount !== plays + 2) fail('a timer asked again after sound started');

// 2. The phone pauses every request. Tries are spaced and capped, and the
// foreground still recovers.
plays = el.playCount;
endSong(el);
loadBegins(el);
var base = el.playCount;
if (base !== plays + 1) fail('second run: next song not asked to play');
flush(33);
await phonePauses(el);
if (el.playCount !== base + 1) fail('try 1 should be at once');
flush(10);
await phonePauses(el);
if (el.playCount !== base + 1) fail('a second try came 10 ms after the first');
flush(960);
el.readyState = 1;
el.dispatch('loadedmetadata');
await tick();
if (el.playCount !== base + 2) fail('loadedmetadata did not bring try 2');
if (!hasLog('retry', 'start 2 loadedmetadata')) fail('try 2 was not logged');
flush(10);
await phonePauses(el);
if (el.playCount !== base + 2) fail('the pause after try 2 brought a try inside the gap');
flush(600);
await tick();
if (el.playCount !== base + 3) fail('the backup timer did not bring try 3, plays ' + (el.playCount - base));
if (!hasLog('retry', 'start 3 timer')) fail('try 3 was not logged as the timer');
flush(10);
await phonePauses(el);
flush(2900);
el.dispatch('stalled');
await tick();
if (el.playCount !== base + 4) fail('stalled did not bring try 4');
flush(10);
await phonePauses(el);
flush(120000);
await tick();
if (el.playCount !== base + 4) fail('more than four tries: ' + (el.playCount - base));
if (!_otWantAudio) fail('the cap cleared the wish for audio');
if (!_otNeedsResume) fail('the cap left nothing for the foreground');
document.hidden = false;
fireVisibility();
if (el.playCount !== base + 5) fail('opening the app did not ask to play');
await soundStarts(el);
if (_otStartPending || _otNeedsResume) fail('the foreground start did not close');
document.hidden = true;

// 3. A request refused outright leaves the element paused and sends no pause
// event. The backup timer asks again.
plays = el.playCount;
endSong(el);
loadBegins(el);
base = el.playCount;
var refused = el._settle;
el._settle = null;
el.paused = true;
refused.reject({ name: 'NotAllowedError', message: 'not allowed' });
await tick();
if (!_otNeedsResume) fail('a refused request did not mark the foreground retry');
if (el.playCount !== base) fail('a refused request was repeated at once');
flush(1500);
await tick();
if (el.playCount !== base + 1) fail('the backup timer did not ask again after a refusal');
await soundStarts(el);

// 4. The listener pauses from the lock screen while a song is still starting.
// It stays paused: no retry, and no start by itself when the app is opened.
endSong(el);
loadBegins(el);
base = el.playCount;
var open4 = el._settle;
el._settle = null;
media.handlers.pause();
open4.reject({ name: 'AbortError', message: 'interrupted by a call to pause()' });
await tick();
if (!el.paused) fail('the lock screen pause did not pause');
if (_otWantAudio) fail('the lock screen pause left audio wanted');
if (_otNeedsResume) fail('the aborted request marked a resume after the listener paused');
if (_otStartPending) fail('the lock screen pause left the start open');
el.readyState = 1;
el.dispatch('loadedmetadata');
el.dispatch('stalled');
flush(60000);
await tick();
document.hidden = false;
fireVisibility();
if (el.playCount !== base) fail('music started by itself after the listener paused');
if (media.playbackState !== 'paused') fail('lock screen state was ' + media.playbackState);
document.hidden = true;
media.handlers.play();
if (el.playCount !== base + 1) fail('lock screen play did not ask to play');
await soundStarts(el);

// 5. A pause from the phone once a song is sounding is a real pause
// (Bluetooth dropping, a call). Unlock does not start the music.
base = el.playCount;
el.paused = true;
el.dispatch('pause');
if (_otWantAudio) fail('a pause mid-song left audio wanted');
flush(60000);
document.hidden = false;
fireVisibility();
if (el.playCount !== base) fail('unlock started a song the phone had paused mid-play');
document.hidden = true;

// 6. A newer request speaks for the player. An older one that fails late
// changes nothing and starts no retry.
media.handlers.play();
await soundStarts(el);
endSong(el);
loadBegins(el);
var older = el._settle;
el._settle = null;
otNext();
base = el.playCount;
loadBegins(el);
older.reject({ name: 'AbortError', message: 'interrupted by a new load request' });
await tick();
if (_otNeedsResume) fail('an old request marked a resume');
if (el.playCount !== base) fail('an old request brought a retry');
await soundStarts(el);
flush(60000);
if (el.playCount !== base) fail('a timer of the old start fired');

// 7. A pause event that finds the element playing changes nothing.
el.dispatch('pause');
if (!_otWantAudio) fail('a stale pause event cleared the wish for audio');
if (!otIsPlaying) fail('a stale pause event cleared playing');

// 8. The button still pauses and plays.
otTogglePlay();
if (!el.paused || _otWantAudio) fail('the button did not pause');
otTogglePlay();
if (el.paused || !_otWantAudio) fail('the button did not play');
await soundStarts(el);
el._manual = false;

// 9. A long file whose download rests ahead of the playhead is not reloaded.
document.hidden = true;
otSetPlaylist([{ title: 'Long', filename: 'Long.mp3', folder: 'Raw_Signal', principle: 'Long' }],
  { autoplay: true, startIndex: 0, label: 'LONG' });
var long = liveAudio();
long.duration = 1571;
long.readyState = 4;
long.currentTime = 100;
long.buffered = { length: 1, end: function () { return 400; } };
var longPlays = long.playCount;
var retries = countLog('retry');
long.dispatch('stalled');
if (media.playbackState !== 'playing') fail('a resting download showed as ' + media.playbackState);
flush(14000);
long.currentTime = 114;
flush(1000);
if (long.playCount !== longPlays) fail('a sounding file was reloaded');
if (countLog('retry') !== retries) fail('a sounding file logged a retry');
if (!hasLog('waiting', 'sounding')) fail('the stall check did not log that the file was sounding');
flush(60000);
if (long.playCount !== longPlays) fail('the stall watch stayed armed on a sounding file');

// 10. The playhead moved, then the sound ran dry: keep watching, then reload.
long.currentTime = 200;
long.buffered = { length: 1, end: function () { return 205; } };
var growing = countLog('waiting', 'growing');
long.dispatch('stalled');
flush(14000);
long.currentTime = 205;
long.readyState = 2;
flush(1000);
if (long.playCount !== longPlays) fail('a file that ran dry was reloaded before it sat still');
if (countLog('waiting', 'growing') !== growing + 1) fail('the watch was dropped on a file that ran dry');
flush(15000);
if (long.playCount !== longPlays + 1) fail('a dead file was not reloaded');
if (countLog('retry', 'stall') < 1) fail('the reload was not logged');

// 11. Each log row says whether the element is paused and where it is.
long.currentTime = 12.34;
_otLogPlayer('waiting', 'shape');
var row = otPlayerLogEntries().pop();
if (row.paused !== false) fail('log row has no paused flag: ' + row.paused);
if (row.pos !== 12.3) fail('log row position was ' + row.pos);
var head = otPlayerLogText().split('\\n')[0];
if (head.split('\\t').slice(-2).join(',') !== 'paused,pos') fail('copy header was ' + head);
})()
`;

vm.runInContext(tests, sandbox, { filename: 'player-start-tests.js' }).then(() => {
  process.stdout.write(JSON.stringify({ ok: true }));
}, (err) => {
  console.error(err && err.stack ? err.stack : err);
  process.exit(1);
});
