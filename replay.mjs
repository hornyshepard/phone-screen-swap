// Replay a touch track in a real page and record what the page does, one picture per video frame.
// The page gets the very touches the finger made (Chrome DevTools protocol, Input.dispatchTouchEvent), at their
// own times, with the page's clock stepped by virtual time: scroll, momentum, a carousel's snap or a tap are
// whatever the real page does with that touch, so the screen always matches the finger (SYSTEM.md).
// Usage: node replay.mjs TRACK.json URL OUT.mp4 [--dpr 3] [--from-frame 0]
//   TRACK.json from touch_track.py (or estimate_track.py); URL is the page to show (http(s):// or file://).
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';

const args = process.argv.slice(2);
const opt = (name, def) => { const i = args.indexOf(name); if (i < 0) return def; const v = args[i + 1]; args.splice(i, 2); return v; };
const dprArg = opt('--dpr', null);
const [trackFile, url, out] = args;
if (!out) { console.error('usage: node replay.mjs TRACK.json URL OUT.mp4 [--dpr 3]'); process.exit(1); }
const track = JSON.parse(fs.readFileSync(trackFile, 'utf8'));
const fps = track.fps, nFrames = track.frames.length, flash = track.flash_frame || 0;
const [W, H] = track.screen_css;
const dpr = Number(dprArg || track.device_pixel_ratio || 3);
const CHROME = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const IPHONE_UA = 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1';

// --- Chrome and a small CDP client -------------------------------------------------------------------------------
const port = 9300 + Math.floor(Math.random() * 500);
const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'replay-chrome-'));
const chrome = spawn(CHROME, ['--headless=new', `--remote-debugging-port=${port}`, `--user-data-dir=${profile}`, '--hide-scrollbars',
  '--no-first-run', '--allow-file-access-from-files', 'about:blank'], { stdio: 'ignore' });
const sleep = ms => new Promise(r => setTimeout(r, ms));
let wsUrl;
for (let i = 0; i < 100 && !wsUrl; i++) {
  try { wsUrl = (await (await fetch(`http://127.0.0.1:${port}/json/version`)).json()).webSocketDebuggerUrl; } catch { await sleep(100); }
}
if (!wsUrl) { chrome.kill(); throw new Error('Chrome did not start'); }
const ws = new WebSocket(wsUrl);
await new Promise(r => ws.addEventListener('open', r, { once: true }));
let nextId = 1; const pending = new Map(); const waiters = [];
ws.addEventListener('message', ev => {
  const m = JSON.parse(ev.data);
  if (m.id && pending.has(m.id)) { const p = pending.get(m.id); pending.delete(m.id); m.error ? p.reject(new Error(m.error.message)) : p.resolve(m.result); }
  else if (m.method) for (const w of [...waiters]) if (w.method === m.method && (!w.session || w.session === m.sessionId)) { waiters.splice(waiters.indexOf(w), 1); w.resolve(m.params); }
});
const send = (method, params = {}, sessionId) => new Promise((resolve, reject) => {
  const id = nextId++; pending.set(id, { resolve, reject }); ws.send(JSON.stringify({ id, method, params, sessionId }));
});
const once = (method, session) => new Promise(resolve => waiters.push({ method, session, resolve }));

const { targetId } = await send('Target.createTarget', { url: 'about:blank' });
const { sessionId: S } = await send('Target.attachToTarget', { targetId, flatten: true });
const cmd = (m, p) => send(m, p, S);
await cmd('Page.enable');
await cmd('Emulation.setDeviceMetricsOverride', { width: W, height: H, deviceScaleFactor: dpr, mobile: true });
await cmd('Emulation.setTouchEmulationEnabled', { enabled: true, maxTouchPoints: 5 });
await cmd('Emulation.setUserAgentOverride', { userAgent: IPHONE_UA, platform: 'iPhone' });
await cmd('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: 'no-preference' }] });
// A page with no phone viewport would be laid out 980 px wide and shrunk (the shop page has none): add one. And log the
// page's scroll at every paint, for the sync report at the end.
await cmd('Page.addScriptToEvaluateOnNewDocument', { source: `
  document.addEventListener('DOMContentLoaded', () => {
    if (!document.querySelector('meta[name=viewport]')) {
      const m = document.createElement('meta'); m.name = 'viewport'; m.content = 'width=device-width, initial-scale=1';
      document.head.prepend(m);
    }
  });
  window.__scrollLog = [];
  (function tick() { window.__scrollLog.push([Date.now(), window.scrollX, window.scrollY]); requestAnimationFrame(tick); })();
` });
const loaded = once('Page.loadEventFired', S);
await cmd('Page.navigate', { url });
await loaded; await sleep(1500);

// --- Real time: the touches go in at their own moments while Chrome records itself (screencast, every frame it
// paints, each with its time). New headless Chrome takes no screenshot while virtual time is paused, so the page
// runs on its own clock and we pick, for every video frame, the last picture painted before that frame's time.
const shots = [];
const { webcrypto } = globalThis;
ws.addEventListener('message', ev => {
  const m = JSON.parse(ev.data);
  if (m.method === 'Page.screencastFrame' && m.sessionId === S) {
    shots.push({ ts: m.params.metadata.timestamp, data: m.params.data });
    send('Page.screencastFrameAck', { sessionId: m.params.sessionId }, S);
  }
});
await cmd('Page.startScreencast', { format: 'jpeg', quality: 94, maxWidth: Math.round(W * dpr), maxHeight: Math.round(H * dpr), everyNthFrame: 1 });
await sleep(800);  // the first paint, the page at rest
const events = [...track.events].sort((a, b) => a.t - b.t);
const lastT = (nFrames - flash) * 1000 / fps;
const active = new Map();
const t0 = performance.now(), wall0 = Date.now() / 1000;
for (const e of events) {
  if (e.t > lastT) break;
  const wait = t0 + e.t - performance.now();
  if (wait > 0) await sleep(wait);
  if (e.type === 'down' || e.type === 'move') active.set(e.id, e); else active.delete(e.id);
  const type = e.type === 'down' ? 'touchStart' : e.type === 'move' ? 'touchMove' : e.type === 'cancel' ? 'touchCancel' : 'touchEnd';
  const pts = [...active.values()].map(p => ({ x: p.x, y: p.y, id: p.id, radiusX: 8, radiusY: 8, force: 1 }));
  cmd('Input.dispatchTouchEvent', { type, touchPoints: type === 'touchEnd' || type === 'touchCancel' ? pts : pts.length ? pts : [{ x: e.x, y: e.y, id: e.id }] });
}
const restWait = t0 + lastT + 300 - performance.now();
if (restWait > 0) await sleep(restWait);
await cmd('Page.stopScreencast');
const scrollLog = (await cmd('Runtime.evaluate', { expression: 'JSON.stringify(window.__scrollLog)', returnByValue: true })).result.value;
await sleep(200);
if (!shots.length) throw new Error('Chrome painted nothing');

// Sync report and delay: Chrome paints a touch's effect a frame or two after the touch. Find the delay (0-8 frames) that
// best lines the page's moves up with the finger's, and take the pictures that much later, so the page never trails.
const sl = JSON.parse(scrollLog || '[]').map(([ms, x, y]) => [ms / 1000, x, y]);
const scrollAt = w => { let v = sl[0] || [0, 0, 0]; for (const r of sl) { if (r[0] <= w) v = r; else break; } return v; };
function report(lag) {
  let dragF = 0, dragP = 0, still = 0, n = 0, err = 0;
  for (let i = flash + 1; i < nFrames; i++) {
    const fa = track.frames[i - 1]?.touches?.[0], fb = track.frames[i]?.touches?.[0];
    const a = scrollAt(wall0 + (i - 1 - flash + lag) / fps), b = scrollAt(wall0 + (i - flash + lag) / fps);
    if (fa && fb && fa.id === fb.id) {
      const fd = Math.hypot(fb.x - fa.x, fb.y - fa.y), pd = Math.hypot(b[1] - a[1], b[2] - a[2]);
      if (fd > 1) { n++; dragF += fd; dragP += pd; err += Math.abs(fd - pd); if (pd < 0.5) still++; }
    }
  }
  return { n, ratio: dragF ? dragP / dragF : 0, still, err };
}
let lag = 0;
if (sl.length > 1) { const tries = [0, 1, 2, 3, 4, 5, 6, 7, 8].map(L => ({ L, ...report(L) })); lag = tries.reduce((x, y) => (y.err < x.err ? y : x)).L; }
const rep = report(lag);
if (rep.n) console.log(`sync report: ${rep.n} frames with the finger dragging; page moved ${(rep.ratio * 100).toFixed(0)}% of the finger's way; ${rep.still} with the page still (the first ~10 px of a touch, as on a phone, or a part that does not scroll); paint delay corrected: ${lag} frame(s)`);
// --- Frames ----------------------------------------------------------------------------------------------------------
const enc = spawn('ffmpeg', ['-v', 'error', '-y', '-f', 'image2pipe', '-c:v', 'mjpeg', '-r', String(fps), '-i', '-',
  '-vf', 'scale=trunc(iw/2)*2:trunc(ih/2)*2', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '12', out], { stdio: ['pipe', 'inherit', 'inherit'] });
const write = buf => new Promise(r => enc.stdin.write(buf) ? r() : enc.stdin.once('drain', r));
let j = 0, gaps = 0, prevPick = -1;
for (let i = 0; i < nFrames; i++) {
  const tWall = wall0 + Math.max(0, (i - flash + lag)) / fps;
  while (j + 1 < shots.length && shots[j + 1].ts <= tWall) j++;
  if (j === prevPick && i > flash) gaps++;
  prevPick = j;
  await write(Buffer.from(shots[j].data, 'base64'));
}
enc.stdin.end();
await new Promise(r => enc.on('close', r));
const span = shots.at(-1).ts - shots[0].ts;
console.log(`${out}: ${nFrames} frames at ${fps} fps from ${shots.length} painted pictures (${(shots.length / Math.max(span, 0.001)).toFixed(0)}/s while changing), ${events.length} touch events, page ${W}x${H} @${dpr}x`);
ws.close(); chrome.kill();
await new Promise(r => { chrome.once('exit', r); setTimeout(r, 3000); });
try { fs.rmSync(profile, { recursive: true, force: true }); } catch { /* Chrome may still hold a file; the OS cleans tmp */ }
