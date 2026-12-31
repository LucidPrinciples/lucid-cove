// Behavioral checks for the next song held whole on a phone, so that a song
// change on a locked phone needs no network.
// Run: node tests/player_hold_harness.js
const { sandbox, vm } = require('./player_car_harness.js');

const holds = [];
const warms = [];
const revoked = [];
const realRevoke = URL.revokeObjectURL;
URL.revokeObjectURL = function (u) {
  revoked.push(String(u));
  return realRevoke.call(URL, u);
};

sandbox.Blob = Blob;
sandbox.AbortController = AbortController;
sandbox.holds = holds;
sandbox.warms = warms;
sandbox.revoked = revoked;
sandbox.tick = () => new Promise((resolve) => setImmediate(resolve));
// A whole-file answer of this many bytes.
sandbox.fileRes = function (bytes, declared) {
  const size = declared == null ? bytes : declared;
  return {
    ok: true,
    status: 200,
    headers: { get(name) { return String(name).toLowerCase() === 'content-length' ? String(size) : null; } },
    blob: async () => new Blob([Buffer.alloc(bytes)], { type: 'audio/mpeg' }),
  };
};
sandbox.fetch = function (url, opts) {
  const headers = (opts && opts.headers) || {};
  if (headers.Range || headers.range) {
    warms.push(String(url));
    return Promise.resolve({ ok: true, status: 206, arrayBuffer: async () => new ArrayBuffer(0) });
  }
  if (String(url).indexOf('.mp3') === -1) {
    return Promise.resolve({ ok: true, json: async () => ({ favorites: [] }) });
  }
  return new Promise((resolve, reject) => {
    holds.push({ url: String(url), signal: opts && opts.signal, resolve: resolve, reject: reject });
  });
};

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
function rows(event) {
  return otPlayerLogEntries().filter(function (e) { return e.event === event; });
}
function lastRow(event) { var r = rows(event); return r.length ? r[r.length - 1] : null; }
function upNextFile() { var r = lastRow('upnext'); return r ? r.reason : ''; }
function isHeld(el) { return String(el.src).indexOf('blob:') === 0; }
function full(el) {
  el.duration = 180;
  el.buffered = { length: 1, end: function () { return 180; } };
  el.readyState = 4;
}
// A song ends the way an iPhone reports it: pause, then ended.
function endSong(el) {
  el.paused = true;
  el.dispatch('pause');
  el.ended = true;
  el.dispatch('ended');
}
// What the phone sends after the player put a file on and asked it to play.
function loadBegins(el) {
  el.dispatch('abort');
  el.dispatch('emptied');
  el.dispatch('waiting');
  el.dispatch('loadstart');
}
// The file is all here and sounds. For a held copy this needs no network.
async function soundStarts(el) {
  var open = el._settle;
  el._settle = null;
  full(el);
  el.dispatch('loadedmetadata');
  el.dispatch('canplay');
  el.currentTime = (el.currentTime || 0) + 5;
  if (open) open.resolve();
  el.dispatch('playing');
  await tick();
}
function at(el, sec) {
  el.currentTime = sec;
  el.dispatch('timeupdate');
}

navigator.maxTouchPoints = 1;

// 1. The test of 12-30: a song sounds on a locked phone; at its end the next
// one is put on. No page timer runs in this case (flush is never called), and
// the network gives nothing after the sound stops.
otSetPlaylist(tracks('H', 8), { autoplay: true, startIndex: 0, label: 'H' });
var el = liveAudio();
document.hidden = true;
el._manual = true;
if (holds.length !== 0) fail('a song was downloaded before this one was all here');
full(el);
at(el, 30);
if (holds.length !== 1) fail('the next song was not downloaded whole while this one played');
var next1 = upNextFile();
if (!next1 || holds[0].url.indexOf(next1) === -1) fail('held ' + holds[0].url + ', up next is ' + next1);
if (holds[0].url.indexOf('https://') !== 0) fail('the hold did not ask the network address');
at(el, 31);
at(el, 60);
if (holds.length !== 1) fail('the next song was asked for twice');
var warmBefore = warms.length;
at(el, 160);
if (warms.length !== warmBefore) fail('the ranged warm ran beside a hold');
holds[0].resolve(fileRes(5 * 1024 * 1024));
await tick();
var holdRow = lastRow('hold');
if (!holdRow || holdRow.reason.indexOf(next1) !== 0 || holdRow.reason.indexOf(' ready 5120') === -1) {
  fail('hold row was ' + (holdRow && holdRow.reason));
}
var plays = el.playCount;
endSong(el);
if (!isHeld(el)) fail('the song change asked the network: ' + el.src);
if (el.playCount !== plays + 1) fail('the held song was not asked to play');
var heldRow = lastRow('held');
if (!heldRow || heldRow.reason !== next1 + ' 5120') fail('held row was ' + (heldRow && heldRow.reason));
var loadRow = lastRow('load');
if (!loadRow || loadRow.reason !== next1) fail('load row names ' + (loadRow && loadRow.reason));
if (holds.length !== 1) fail('the song change fetched');
var firstBlob = el.src;
loadBegins(el);
await soundStarts(el);
if (_otStartPending) fail('the held song did not close its start');
if (media.playbackState !== 'playing') fail('lock screen state was ' + media.playbackState);
if (!_otTrackIsLoaded(otTracks[otIndex])) fail('a held copy was not known as this song');
var srcBefore = el.src;
otLoadTrack(otIndex, true);
if (el.src !== srcBefore) fail('the same song was put on again over its held copy');

// 2. The song after it is asked for as soon as the held one sounds: a held
// copy is all here at once.
if (holds.length !== 2) fail('the song after a held one was not downloaded, fetches ' + holds.length);
var next2 = upNextFile();
if (holds[1].url.indexOf(next2) === -1) fail('second hold was ' + holds[1].url);

// 3. The download is still running when the song ends. The change is made
// from the network, as before; the download is stopped; the held copy before
// it is let go; a late answer changes nothing.
endSong(el);
if (isHeld(el)) fail('a song not yet whole was played from a held copy');
if (el.src.indexOf(next2) === -1) fail('the change went to ' + el.src);
var missRow = lastRow('held');
if (!missRow || missRow.reason !== 'miss loading') fail('miss row was ' + (missRow && missRow.reason));
if (!holds[1].signal || !holds[1].signal.aborted) fail('the running download was not stopped');
if (revoked.indexOf(firstBlob) === -1) fail('the held copy before was not let go');
holds[1].resolve(fileRes(1024));
await tick();
if (_otHold) fail('a late answer became a hold');
if (lastRow('hold').reason.indexOf(next2) === 0) fail('a stopped download wrote a row');
loadBegins(el);
await soundStarts(el);

// 4. A download that fails is asked again, spaced, three times at most; and
// with no hold the ranged warm still runs near the end.
if (holds.length !== 3) fail('no hold after a change from the network, fetches ' + holds.length);
var next3 = upNextFile();
holds[2].reject(new Error('network'));
await tick();
if (lastRow('hold').reason.indexOf(' error') === -1) fail('a failed download was not logged');
at(el, 20);
if (holds.length !== 3) fail('a failed download was asked again at once');
warmBefore = warms.length;
at(el, 160);
if (warms.length !== warmBefore + 1) fail('with no hold the warm did not run');
flush(15000);
at(el, 161);
if (holds.length !== 4) fail('a failed download was not asked again after its wait');
holds[3].resolve({ ok: false, status: 404 });
await tick();
flush(15000);
at(el, 162);
if (holds.length !== 5) fail('the third try did not come');
holds[4].reject(new Error('network'));
await tick();
flush(60000);
at(el, 163);
if (holds.length !== 5) fail('more than three tries for one song');
endSong(el);
if (isHeld(el)) fail('a failed hold was played');
if (lastRow('held').reason !== 'miss error') fail('miss row was ' + lastRow('held').reason);
loadBegins(el);
await soundStarts(el);

// 5. A file too large to hold is not held.
if (holds.length !== 6) fail('no hold for the next song, fetches ' + holds.length);
holds[5].resolve(fileRes(1024, 50 * 1024 * 1024));
await tick();
if (lastRow('hold').reason.indexOf(' big') === -1) fail('a large file was held: ' + lastRow('hold').reason);
if (!holds[5].signal.aborted) fail('a large download was left running');
if (_otHold) fail('a large file became a hold');

// 6. The listener pauses. Nothing is downloaded for a song that is not sounding.
endSong(el);
loadBegins(el);
otPause();
var beforePause = holds.length;
full(el);
at(el, 10);
if (holds.length !== beforePause) fail('a paused player downloaded the next song');
otTogglePlay();
await soundStarts(el);
if (holds.length !== beforePause + 1) fail('no hold after the listener played again');

// 7. Next from the lock screen takes the held copy too.
var next7 = upNextFile();
holds[holds.length - 1].resolve(fileRes(2048));
await tick();
otNext();
if (!isHeld(el)) fail('Next did not take the held copy');
if (lastRow('load').reason !== next7) fail('Next loaded ' + lastRow('load').reason);
loadBegins(el);
await soundStarts(el);

// 8. A held copy the phone will not play: its network address goes on at
// once, with no timer, and the phone holds no more songs.
holds[holds.length - 1].resolve(fileRes(2048));
await tick();
var next8 = upNextFile();
endSong(el);
if (!isHeld(el)) fail('case 8 did not start from a held copy');
loadBegins(el);
var badBlob = el.src;
plays = el.playCount;
el.error = { code: 4 };
el.dispatch('error');
if (isHeld(el) || el.src.indexOf(next8) === -1) fail('a refused held copy was not replaced: ' + el.src);
if (el.playCount !== plays + 1) fail('the network copy was not asked to play');
if (lastRow('held').reason !== 'error 4') fail('refused copy row was ' + lastRow('held').reason);
if (revoked.indexOf(badBlob) === -1) fail('the refused copy was not let go');
el.error = null;
loadBegins(el);
await soundStarts(el);
var afterBroken = holds.length;
at(el, 30);
if (holds.length !== afterBroken) fail('the phone went on holding after refusing a held copy');
_otHoldBroken = false;

// 9. A new queue drops the hold and stops its download.
at(el, 31);
if (holds.length !== afterBroken + 1) fail('holding did not come back for the next cases');
var running = holds[holds.length - 1];
otSetPlaylist(tracks('N', 4), { autoplay: true, startIndex: 0, label: 'N' });
if (!running.signal.aborted) fail('a new queue left the old download running');
if (_otHold || _otHoldFor !== -1) fail('a new queue kept a hold');
el = liveAudio();
if (isHeld(el)) fail('a new queue started from a held copy');

// 10. One long file (a session) has no next song to hold.
var before10 = holds.length;
otSetPlaylist([{ title: 'Morning', filename: 'Morning.mp3', folder: 'morning', cdnBase: 'https://audio.example/sessions', principle: '' }],
  { autoplay: true, startIndex: 0, label: 'S', onEnded: function () {} });
el = liveAudio();
el._manual = false;
full(el);
at(el, 30);
if (holds.length !== before10) fail('a session downloaded a next song');

// 11. A desktop holds nothing here; it has its second element.
navigator.maxTouchPoints = 0;
otSetPlaylist(tracks('D', 4), { autoplay: true, startIndex: 0, label: 'D' });
el = liveAudio();
full(el);
at(el, 30);
if (holds.length !== before10) fail('a desktop downloaded the next song whole');
})().then(function () { done(null); }, function (err) { done(err); });
`;

sandbox.done = function (err) {
  if (err) {
    console.error(String(err && err.stack ? err.stack : err));
    process.exit(1);
  }
  console.log(JSON.stringify({ ok: true }));
};

vm.runInContext(tests, sandbox, { filename: 'player_hold_tests.js' });
