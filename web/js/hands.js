/* J.A.R.V.I.S hand control: the webcam picture behind the network, and your hand as a pointer.
 * The hand button in the talk bar turns it on and off. While it is on:
 *   point at something            a ring follows the spot between your thumb and index finger
 *   a quick pinch                 presses what is under the ring (a button, a region, a switch)
 *   hold the ring on a button     it fills up and presses it after about a second, no pinch needed
 *   pinch and move                scrolls the text inside a panel (panels themselves never move)
 *   open your fingers             lets go
 * The network holds still meanwhile (NET.pin): no slow sway, and pinching empty space doesn't turn it.
 * The video never leaves this computer: Google's MediaPipe hand tracker runs inside the browser.
 * The tracker itself (code and model, about 22 MB) comes from js/hands/ when `python web/get_hands.py`
 * has put it there, otherwise from the internet the first time (then the browser keeps a copy).
 * Pinches become ordinary pointer events, so everything on the page treats your hand like a mouse.
 * window.HANDS has start(), stop() and state(), and feed(landmarks) for tests. */
(function () {
  'use strict';
  var btn = document.getElementById('hands'), video = document.getElementById('cam'), cv = document.getElementById('hcv');
  if (!btn || !video || !cv) return;
  var VER = '1.5.0',
    ONLINE = { lib: 'https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@' + VER + '/vision_bundle.mjs', wasm: 'https://www.gstatic.com/mediapipe/tasks-vision/' + VER + '/vision_wasm_internal', model: 'https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task' },
    here = function (p) { return new URL('js/hands/' + p, document.baseURI).href },
    LOCAL = { lib: here('vision_bundle.js'), wasm: here('vision_wasm_internal'), model: here('hand_landmarker.task') };
  // How it feels. Pinch is the gap between thumb and index tips, measured against the size of the hand,
  // so it works near the camera and far away. Two thresholds, so a pinch doesn't flicker on and off.
  var PINCH_ON = .3, PINCH_OFF = .48,
    SURE = 2,          // camera pictures in a row a pinch (or letting go) must show before it counts: no pinches out of nowhere
    REACH = 1.35,      // the middle of the camera picture covers the whole screen: no stretching to the edges
    STILL = 32,        // px the ring may wander during a pinch that still counts as a press, not a drag
    TAP_MS = 1200,     // a pinch held longer than this, without moving, isn't a press
    AIM_MS = 150,      // a press lands where the ring was this long before the fingers closed (closing them moves it)
    NEAR = 30,         // px: a button this close to the ring counts as under it
    DWELL_MS = 1100,   // or just keep the ring on a button this long: it presses it, no pinch needed
    LOST = 8;          // frames without a hand before letting go
  var PID = 7071, ctx = cv.getContext('2d'), W = 0, H = 0, dpr = 1;
  var st = { on: false, starting: false, stream: null, tracker: null, from: '', raf: 0, last: -1, gone: 0, fake: false };
  var hand = { x: 0, y: 0, tips: null, pinched: false, seen: false, sure: 0, trail: [] }, fx = euro(), fy = euro();
  var P = { down: false, el: null, x0: 0, y0: 0, t0: 0, drag: false, scroll: null, hot: null }, D = { el: null, t0: 0, x: 0, y: 0, done: false };

  function say(t, bad) { var v = document.getElementById('vstat'); if (!v) return; v.textContent = t; v.classList.toggle('bad', !!bad); clearTimeout(say.t); say.t = setTimeout(function () { if (v.textContent === t) { v.textContent = ''; v.classList.remove('bad') } }, bad ? 12000 : 6000) }
  function mark(s) { btn.classList.toggle('rec', s === 'on'); btn.classList.toggle('busy', s === 'loading'); btn.setAttribute('aria-pressed', s !== 'off'); btn.title = s === 'off' ? 'Hand control: use your hands through the camera' : 'Turn hand control off' }

  // ---- ON AND OFF ---------------------------------------------------------------
  function start() {
    if (st.on || st.starting) return;
    if (!window.isSecureContext || !navigator.mediaDevices || !navigator.mediaDevices.getUserMedia)
      return say('The browser only allows the camera on the computer running Jarvis (localhost) or over https.', true);
    st.starting = true; mark('loading'); say('Choose Allow, so I can see your hands');
    navigator.mediaDevices.getUserMedia({ audio: false, video: { facingMode: 'user', width: { ideal: 1280 }, height: { ideal: 720 } } })
      .then(function (s) { if (!st.starting) { s.getTracks().forEach(function (t) { t.stop() }); throw null } st.stream = s; video.srcObject = s; return video.play() })
      .then(function () { document.body.classList.add('cam'); say('Loading hand tracking…'); return st.tracker || tracker() })
      .then(function (t) {
        if (!st.starting) throw null; st.tracker = t; st.starting = false; st.on = true; mark('on'); size(); pin(true);
        say('Hand control on. Pinch to press, pinch and move to drag.'); st.raf = requestAnimationFrame(loop)
      })
      .catch(function (e) { if (e === null) return; var m = why(e); stop(); say(m, true); if (window.console) console.warn('Hand control:', e) });
  }
  function why(e) {
    var n = e && e.name;
    if (n === 'NotAllowedError' || n === 'SecurityError') return 'The camera is blocked for this page. Allow it from the icon in the address bar, then try again.';
    if (n === 'NotFoundError' || n === 'OverconstrainedError') return 'No camera found on this computer.';
    if (n === 'NotReadableError' || n === 'AbortError') return 'The camera is busy in another app. Close that app and try again.';
    return 'Hand tracking didn\u2019t load. It needs the internet the first time, or run python web/get_hands.py once.';
  }
  function stop() {
    var was = st.on || st.starting; st.on = st.starting = false; cancelAnimationFrame(st.raf); letGo(); hover(null, null);
    if (st.stream) st.stream.getTracks().forEach(function (t) { t.stop() }); st.stream = null; video.srcObject = null;
    document.body.classList.remove('cam', 'hand'); pin(false); hand.seen = false; draw(); mark('off'); if (was) say('Hand control off. The camera is off.')
  }
  function pin(on) { if (window.NET && NET.pin) NET.pin(on) }   // the network holds still while your hand is the pointer
  btn.addEventListener('click', function () { if (st.on || st.starting) stop(); else start() });

  // The tracker: from this computer if get_hands.py fetched it, otherwise from the internet.
  function tracker() {
    return fetch(LOCAL.model, { method: 'HEAD', cache: 'no-store' })
      .then(function (r) { return r.ok && !/html/.test(r.headers.get('content-type') || '') }, function () { return false })   // nginx answers a missing file with the page itself
      .then(function (local) {
        var src = local ? LOCAL : ONLINE; st.from = local ? 'local' : 'online';
        return import(src.lib).then(function (mp) {
          var files = { wasmLoaderPath: src.wasm + '.js', wasmBinaryPath: src.wasm + '.wasm' };
          function make(where) { return mp.HandLandmarker.createFromOptions(files, { baseOptions: { modelAssetPath: src.model, delegate: where }, runningMode: 'VIDEO', numHands: 1, minHandDetectionConfidence: .6, minHandPresenceConfidence: .6, minTrackingConfidence: .5 }) }
          return make('GPU').catch(function () { return make('CPU') })   // no usable graphics card: slower, but it works
        });
      });
  }

  // ---- EVERY FRAME --------------------------------------------------------------
  function loop() {
    st.raf = requestAnimationFrame(loop);
    if (st.fake || video.readyState < 2 || video.currentTime === st.last) return;   // only new camera pictures
    st.last = video.currentTime; var res;
    try { res = st.tracker.detectForVideo(video, performance.now()) } catch (e) { return }
    see(res && res.landmarks && res.landmarks[0], video.videoWidth / Math.max(1, video.videoHeight));
  }
  // lm: MediaPipe's 21 points of one hand (x, y from 0 to 1 across the camera picture), or nothing
  function see(lm, aspect) {
    var now = performance.now();
    if (!lm) { if (++st.gone >= LOST && hand.seen) { hand.seen = false; letGo(); hover(null, null); fx = euro(); fy = euro(); document.body.classList.remove('hand'); draw() } return }
    st.gone = 0; hand.seen = true; document.body.classList.add('hand');
    var t = lm[4], i = lm[8], w = lm[0], m = lm[9];
    // in 3D, so a hand turned sideways doesn't look pinched when thumb and finger only line up
    var span = Math.hypot((w.x - m.x) * aspect, w.y - m.y, (w.z - m.z) * aspect) || 1, gap = Math.hypot((t.x - i.x) * aspect, t.y - i.y, ((t.z || 0) - (i.z || 0)) * aspect) / span;
    var x = fx(spot((t.x + i.x) / 2, true), now), y = fy(spot((t.y + i.y) / 2, false), now);
    hand.tips = [[spot(t.x, true), spot(t.y, false)], [spot(i.x, true), spot(i.y, false)]];
    var was = hand.pinched, want = was ? gap < PINCH_OFF : gap < PINCH_ON;
    hand.sure = want !== was ? hand.sure + 1 : 0; if (hand.sure >= SURE) { hand.pinched = want; hand.sure = 0 }
    if (!hand.pinched) { hand.trail.push([x, y, now]); while (hand.trail.length > 2 && now - hand.trail[1][2] > AIM_MS) hand.trail.shift() }
    if (P.down && !P.drag) { hand.x = P.x0; hand.y = P.y0 } else { hand.x = x; hand.y = y }   // the ring holds still while a press might be a press
    if (hand.pinched && !was) { var a = hand.trail[0] || [x, y]; hand.x = a[0]; hand.y = a[1]; grab(a[0], a[1], now) }   // where you were pointing before the fingers closed
    else if (hand.pinched) move(x, y, now);
    else if (was) release(now);
    else { hover(x, y); dwell(x, y, now) }
    draw();
  }
  // camera picture (0..1) to the screen, mirrored like a mirror, with the middle stretched to fill it
  function spot(v, across) { var s = across ? 1 - v : v; s = .5 + (s - .5) * REACH; return Math.max(0, Math.min(1, s)) * (across ? W : H) }

  // ---- POINTER EVENTS -----------------------------------------------------------
  function under(x, y) { return document.elementFromPoint(x, y) }
  function fire(type, el, x, y) {
    if (!el) return;
    el.dispatchEvent(new PointerEvent(type, { pointerId: PID, pointerType: 'pen', isPrimary: true, bubbles: type !== 'pointerenter' && type !== 'pointerleave', cancelable: true, composed: true, clientX: x, clientY: y, button: type === 'pointermove' ? -1 : 0, buttons: P.down && type !== 'pointerup' ? 1 : 0 }));
  }
  var PRESSABLE = 'button,a,input,select,textarea,label,[role=switch],[data-open],.cty,.mk,.sch';
  // what the ring is on: right under it, or the nearest button within NEAR px, so small buttons are easy to hit
  function target(x, y) {
    var el = under(x, y), hot = el && el.closest ? el.closest(PRESSABLE) : null;
    for (var k = 0; !hot && k < 8; k++) { var e = under(x + NEAR * Math.cos(k * Math.PI / 4), y + NEAR * Math.sin(k * Math.PI / 4)); hot = e && e.closest ? e.closest(PRESSABLE) : null }
    return { el: hot || el, hot: hot };
  }
  function hover(x, y) {
    var hot = x === null ? null : target(x, y).hot; if (hot === P.hot) return;
    if (P.hot) { P.hot.classList.remove('hov'); fire('pointerleave', P.hot, hand.x, hand.y) }
    P.hot = hot; if (hot) { hot.classList.add('hov'); fire('pointerenter', hot, hand.x, hand.y) }
  }
  // keep the ring on one button, fairly still, and it fills up and presses it. Once per visit: move off and back to press again
  function dwell(x, y, now) {
    var on = P.hot && P.hot.id !== 'hands' ? P.hot : null;   // turning hand control off takes a pinch, never an accident
    if (on !== D.el || Math.hypot(x - D.x, y - D.y) > STILL * 1.5) { D.done = D.done && on === D.el; D.el = on; D.t0 = now; D.x = x; D.y = y; return }
    if (on && !D.done && now - D.t0 >= DWELL_MS) { D.done = true; if (/^(INPUT|SELECT|TEXTAREA)$/.test(on.tagName)) on.focus(); else on.click() }
  }
  function grab(x, y, now) {
    D.el = null;
    var f = target(x, y), el = f.el; if (!el) return; hover(x, y);
    var body = el.closest('.pbody');
    P.down = true; P.el = el; P.x0 = x; P.y0 = y; P.t0 = now; P.drag = false;
    P.scroll = body && !f.hot ? { el: body, y: y, top: body.scrollTop } : null;   // a pinch on a panel's text scrolls it
    fire('pointerdown', el, x, y);
  }
  function move(x, y, now) {
    if (!P.down) return;
    var far = Math.hypot(x - P.x0, y - P.y0) >= STILL;
    if (!P.drag) { if (!far) return; P.drag = true }
    if (P.scroll) P.scroll.el.scrollTop = P.scroll.top - (y - P.scroll.y);
    fire('pointermove', under(x, y) || document.body, x, y);
  }
  function release(now) {
    if (!P.down) return; var x = P.drag ? hand.x : P.x0, y = P.drag ? hand.y : P.y0, el = P.el, tap = !P.drag && now - P.t0 < TAP_MS;
    P.down = false; fire('pointerup', under(x, y) || document.body, x, y); P.el = null;
    if (!tap || !el.isConnected || el.id === 'net') return;   // a tap on the network itself is handled by its own pointerup
    var hit = el.closest(PRESSABLE) || el;
    if (/^(INPUT|SELECT|TEXTAREA)$/.test(hit.tagName)) hit.focus(); else hit.click();
  }
  function letGo() { if (P.down) { P.down = false; P.drag = true; fire('pointerup', document.body, hand.x, hand.y); P.el = null } hand.pinched = false; hand.sure = 0; hand.trail = [] }

  // ---- DRAWING ------------------------------------------------------------------
  function size() { dpr = Math.min(2, window.devicePixelRatio || 1); W = window.innerWidth; H = window.innerHeight; cv.width = W * dpr; cv.height = H * dpr; draw() }
  window.addEventListener('resize', size); size();
  function draw() {
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, W, H);
    if (!(st.on || st.fake) || !hand.seen) return;
    var css = getComputedStyle(document.documentElement), c = css.getPropertyValue('--a2').trim() || '#ffd08a', a = css.getPropertyValue('--a').trim() || '#ff7a1f';
    ctx.shadowColor = a; ctx.shadowBlur = 14; ctx.strokeStyle = c; ctx.fillStyle = c; ctx.lineWidth = 2;
    if (hand.tips && !P.down) {   // thumb and index, and the gap between them closing
      ctx.globalAlpha = .55; ctx.beginPath(); ctx.moveTo(hand.tips[0][0], hand.tips[0][1]); ctx.lineTo(hand.tips[1][0], hand.tips[1][1]); ctx.stroke();
      hand.tips.forEach(function (p) { ctx.beginPath(); ctx.arc(p[0], p[1], 4, 0, 7); ctx.fill() }); ctx.globalAlpha = 1;
    }
    if (!P.down && D.el && !D.done) { var k = (performance.now() - D.t0) / DWELL_MS; if (k > .15) { ctx.lineWidth = 4; ctx.beginPath(); ctx.arc(hand.x, hand.y, 18, -Math.PI / 2, -Math.PI / 2 + 2 * Math.PI * Math.min(1, k)); ctx.stroke(); ctx.lineWidth = 2 } }   // a press by waiting, filling up
    ctx.beginPath(); ctx.arc(hand.x, hand.y, P.down ? 11 : 18, 0, 7); ctx.stroke();
    if (P.down) { ctx.globalAlpha = .45; ctx.fill(); ctx.globalAlpha = 1 } else if (P.hot) { ctx.beginPath(); ctx.arc(hand.x, hand.y, 4, 0, 7); ctx.fill() }
  }

  // One Euro filter: smooth when the hand is still, quick when it moves (Casiez, Roussel and Vogel, 2012)
  function euro() {
    var x = null, dx = 0, t = 0, MIN = .8, BETA = .008;
    function k(cut, dt) { var r = 2 * Math.PI * cut * dt; return r / (r + 1) }
    return function (v, now) {
      if (x === null) { x = v; t = now; return v }
      var dt = Math.max(.001, (now - t) / 1000); t = now; dx += k(1, dt) * ((v - x) / dt - dx); x += k(MIN + BETA * Math.abs(dx), dt) * (v - x); return x;
    };
  }

  document.addEventListener('visibilitychange', function () { if (document.hidden) letGo() });
  window.HANDS = {
    start: start, stop: stop,
    state: function () { return { on: st.on, starting: st.starting, from: st.from, hand: hand.seen, pinched: hand.pinched, x: Math.round(hand.x), y: Math.round(hand.y), holding: P.down, dragging: P.drag, over: P.hot ? (P.hot.id || P.hot.dataset.open || P.hot.textContent.trim().slice(0, 30)) : null } },
    // feed: show it a hand without a camera (tests). lm as MediaPipe gives it; null for no hand. off ends it.
    feed: function (lm, off) { if (off) { st.fake = false; see(null, 16 / 9); st.gone = LOST; see(null, 16 / 9); return } st.fake = true; size(); see(lm, 16 / 9) }
  };
})();
