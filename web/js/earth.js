/* J.A.R.V.I.S 3D Earth with live public cameras.
 * The globe button in the talk bar (or "Open the 3D Earth" in the World panel) opens it; the cross,
 * the globe button again, or Escape closes it. While it is open the network dims behind it.
 *   drag the Earth (mouse, finger, or a pinch with hand control)   turns it
 *   mouse wheel, two fingers, or the + and - buttons               zoom in and out
 *   a glowing dot                                                  flies there and opens that place's live camera
 * Up to four camera windows at once (one on a phone), each in its own fixed spot: windows never move.
 * Opening one more replaces the oldest. Each window has < and > for the camera before and after it,
 * a link to the stream on YouTube, and a cross. The camera list is js/cams.js.
 * The Earth is NASA's Black Marble picture of the planet at night (img/earth-night.jpg, public domain),
 * drawn with WebGL 2 by one shader that finds the sphere under every pixel: no 3D library needed.
 * While you watch the news (the World panel is open) the Earth opens beside it by itself and turns to the country
 * of each story as the news moves on (js/app.js sends 'jarvis:news'), marks it, and offers the closest live camera.
 * Close it with the cross and it stays closed until you open the news again. Not on phones: no room beside the panel.
 * window.EARTH has open(), close(), show(i) (open camera i), state(), and look(lat, lon, zoom) for tests. */
(function () {
  'use strict';
  var CAMS = window.CAMS || [], btn = document.getElementById('earthbtn'), box = document.getElementById('earth');
  if (!btn || !box) return;
  var $ = function (id) { return document.getElementById(id) };
  var cv = $('globe'), ball = box.querySelector('.ball'), pins = $('pins'), wins = $('cwins');
  var D2R = Math.PI / 180, ZMIN = .85, ZMAX = 5;
  var v = { lat: 22, lon: 10, zoom: 1 },            // what's in the middle of the view, and how close
    fly = null,                                     // a flight to a place in progress
    spin = true, still = 0,                         // the slow turn when nobody touches it; when it was last touched
    gl = null, prog = null, uni = {}, ready = false, broken = '',
    on = false, raf = 0, dirty = true, size = 0, dpr = 1, last = 0,
    news = false, byNews = false, shooed = false, story = null, touched = -1e9;   // beside the news; opened by it; you closed it during this look at the news; the story shown

  // ---- OPEN AND CLOSE -----------------------------------------------------------
  function open(auto) {
    if (on) return setNews(watching());
    on = true; byNews = auto === true; box.hidden = false; document.body.classList.add('earth');
    btn.classList.add('rec'); btn.setAttribute('aria-pressed', 'true'); btn.title = 'Close the 3D Earth';
    if (!watching()) { var pc = $('pclose'); if (pc && !$('panel').hidden) pc.click() }   // any panel but the news would cover it
    if (!gl && !broken) setup();
    pinsUp(); setNews(watching()); fit(); dirty = true; last = performance.now(); raf = requestAnimationFrame(frame);
  }
  function close() {
    if (!on) return; on = false; if (news) shooed = true; setNews(false); box.hidden = true; document.body.classList.remove('earth'); cancelAnimationFrame(raf);
    btn.classList.remove('rec'); btn.setAttribute('aria-pressed', 'false'); btn.title = '3D Earth and live cameras';
    shut.slice().forEach(function (w) { closeWin(w) });                     // the cameras stop with it: no hidden video playing
  }
  btn.addEventListener('click', function () { if (on) close(); else open() });
  $('eclose').addEventListener('click', close);
  document.querySelectorAll('[data-earth]').forEach(function (b) { b.addEventListener('click', function (e) { e.stopPropagation(); shooed = false; open() }) });

  // ---- WHILE YOU WATCH THE NEWS ---------------------------------------------------
  function watching() { var m = document.querySelector('.mod[data-m="world"]'); return !$('panel').hidden && !!m && m.classList.contains('on') && window.innerWidth >= 900 }
  function setNews(n) {
    if (n === news) return; news = n; document.body.classList.toggle('news-earth', n); $('npin').hidden = !n || !story; $('enear').hidden = true;
    if (n) { shut.filter(function (w) { return w.slot % 2 }).forEach(closeWin); if (story) tell(story) }   // the news panel is where the right-hand windows were
    if (on) fit();
  }
  function newsChanged() {
    if (watching()) { if (!on && !shooed) open(true); else if (on) setNews(true) }
    else { shooed = false; if (on && byNews) close(); else setNews(false) }
  }
  if (window.MutationObserver) {
    var mo = new MutationObserver(newsChanged), wm = document.querySelector('.mod[data-m="world"]');
    mo.observe($('panel'), { attributes: true, attributeFilter: ['hidden'] }); if (wm) mo.observe(wm, { attributes: true, attributeFilter: ['class'] });
  }
  window.addEventListener('resize', newsChanged);
  // a story from the news: turn there, mark the country, and offer the closest live camera if one is near enough
  document.addEventListener('jarvis:news', function (e) { story = e.detail; if (on && news) tell(story) });
  function tell(s) {
    if (performance.now() - touched > 15000) look(s.lat, s.lon, Math.max(v.zoom, 1.35));   // you just turned it or picked a camera: leave it there a while
    dirty = true;
    var np = $('npin'); np.hidden = false; np.querySelector('span').textContent = 'NEWS \u00b7 ' + s.name; np.title = s.headline || s.name;
    var best = -1, km = 2500; CAMS.forEach(function (c, i) { var d = far(s.lat, s.lon, c.lat, c.lon); if (d < km) { km = d; best = i } });
    var b = $('enear'); b.hidden = best < 0; if (best >= 0) { b.dataset.cam = best; b.textContent = 'Live near ' + s.name + ': ' + CAMS[best].name }
  }
  function far(a, b, c, d) {   // km between two places on Earth
    var f1 = a * D2R, f2 = c * D2R, h = Math.pow(Math.sin((f2 - f1) / 2), 2) + Math.cos(f1) * Math.cos(f2) * Math.pow(Math.sin((d - b) * D2R / 2), 2);
    return 12742 * Math.asin(Math.min(1, Math.sqrt(h)));
  }
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && on) close() });

  // ---- THE GLOBE ----------------------------------------------------------------
  var VS = '#version 300 es\nin vec2 p;void main(){gl_Position=vec4(p,0.,1.);}';
  // For each pixel: is the sphere there? Then where on Earth is that point (turned back by rot), and
  // what colour is the night picture there. Around it, a thin glow of atmosphere.
  var FS = ['#version 300 es', 'precision highp float;',
    'uniform sampler2D tex;uniform mat3 rot;uniform float rad;uniform vec2 res;uniform vec3 tint;out vec4 o;',
    'void main(){',
    ' vec2 p=(gl_FragCoord.xy-res*.5)/(res.y*.5*rad);float d=dot(p,p);',
    ' if(d>1.){float k=sqrt(d)-1.;float g=exp(-k*rad*22.)*.8;o=vec4(tint*g,g);return;}',
    ' vec3 n=vec3(p,sqrt(1.-d));vec3 w=rot*n;',
    ' float lat=asin(clamp(w.y,-1.,1.)),lon=atan(w.x,w.z);',
    ' vec2 uv=vec2(lon/6.2831853+.5,.5-lat/3.1415927);',
    // the picture's left and right edges meet at 180 degrees: measure the step between pixels on whichever
    // side of the seam is smooth, so no thin line shows there
    ' vec2 u2=vec2(fract(uv.x+.5)-.5,uv.y);vec2 dx=dFdx(uv),dy=dFdy(uv),dx2=dFdx(u2),dy2=dFdy(u2);',
    ' if(abs(dx2.x)+abs(dy2.x)<abs(dx.x)+abs(dy.x)){dx=dx2;dy=dy2;}',
    ' vec3 c=textureGrad(tex,uv,dx,dy).rgb;float lum=max(c.r,max(c.g,c.b));c=c*c*2.+c*.3+vec3(1.,.72,.38)*smoothstep(.22,.75,lum)*1.3;',              // dark seas darker, city lights brighter and warmer
    // a faint grid every 30 degrees, like a hologram
    ' vec2 g=vec2(lon,lat)/.5235988;vec2 f=abs(fract(g-.5)-.5)/max(fwidth(g),1e-4);float line=1.-min(min(f.x,f.y),1.);',
    ' float rim=pow(1.-n.z,2.2);',
    ' c+=tint*(line*.16+rim*.75)+tint*.03;',
    ' o=vec4(c,1.);}'].join('\n');
  function setup() {
    gl = cv.getContext('webgl2', { premultipliedAlpha: true, antialias: true, alpha: true });
    if (!gl) { broken = 'This browser can\u2019t draw the Earth (it needs WebGL 2).'; return say(broken) }
    function sh(type, src) { var s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s); if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s)); return s }
    try {
      prog = gl.createProgram(); gl.attachShader(prog, sh(gl.VERTEX_SHADER, VS)); gl.attachShader(prog, sh(gl.FRAGMENT_SHADER, FS)); gl.linkProgram(prog);
      if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(prog));
    } catch (e) { broken = 'The Earth didn\u2019t draw on this computer.'; say(broken); if (window.console) console.warn('Earth:', e); gl = null; return }
    gl.useProgram(prog);
    ['tex', 'rot', 'rad', 'res', 'tint'].forEach(function (k) { uni[k] = gl.getUniformLocation(prog, k) });
    var b = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, b); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    var at = gl.getAttribLocation(prog, 'p'); gl.enableVertexAttribArray(at); gl.vertexAttribPointer(at, 2, gl.FLOAT, false, 0, 0);
    var t = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, t);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, 1, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array([4, 8, 20, 255]));   // dark blue until the picture arrives
    var img = new Image(); img.onload = function () {
      gl.bindTexture(gl.TEXTURE_2D, t); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, img); gl.generateMipmap(gl.TEXTURE_2D);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.REPEAT); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      var ani = gl.getExtension('EXT_texture_filter_anisotropic'); if (ani) gl.texParameterf(gl.TEXTURE_2D, ani.TEXTURE_MAX_ANISOTROPY_EXT, 8);
      ready = true; dirty = true;
    };
    img.onerror = function () { say('The picture of the Earth (img/earth-night.jpg) is missing.') };
    img.src = 'img/earth-night.jpg';
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
    gl.uniform1i(uni.tex, 0);
  }
  // Turns the Earth so lat, lon is in the middle: first around the poles, then tipped toward you.
  function matrix() {
    var a = -v.lon * D2R, b = v.lat * D2R, ca = Math.cos(a), sa = Math.sin(a), cb = Math.cos(b), sb = Math.sin(b);
    // world to view = tip(b) . turn(a); rows of that matrix
    return [ca, 0, sa, sb * sa, cb, -sb * ca, -cb * sa, sb, cb * ca];
  }
  function place(lat, lon) { var f = lat * D2R, l = lon * D2R; return [Math.cos(f) * Math.sin(l), Math.sin(f), Math.cos(f) * Math.cos(l)] }
  function toView(m, p) { return [m[0] * p[0] + m[1] * p[1] + m[2] * p[2], m[3] * p[0] + m[4] * p[1] + m[5] * p[2], m[6] * p[0] + m[7] * p[1] + m[8] * p[2]] }
  function radius() { return .9 * v.zoom }   // of the sphere, as a share of half the circle

  function fit() {
    dpr = Math.min(2, window.devicePixelRatio || 1); var r = ball.getBoundingClientRect(); size = Math.max(10, Math.round(Math.min(r.width, r.height)));
    cv.width = size * dpr; cv.height = size * dpr; dirty = true;
  }
  window.addEventListener('resize', function () { if (on) fit() });

  function frame(now) {
    raf = requestAnimationFrame(frame);
    var dt = Math.min(.1, (now - last) / 1000); last = now;
    if (fly) {   // ease toward the place
      var k = Math.min(1, (now - fly.t0) / fly.ms), e = k < .5 ? 2 * k * k : 1 - Math.pow(-2 * k + 2, 2) / 2;
      v.lat = fly.lat0 + (fly.lat - fly.lat0) * e; v.lon = fly.lon0 + fly.dl * e; v.zoom = fly.z0 + (fly.z - fly.z0) * e; dirty = true;
      if (k >= 1) { v.lon = wrap(v.lon); fly = null }
    } else if (spin && !news && !drag.on && !document.body.classList.contains('cam') && !shut.length && now - still > 4000) {
      v.lon = wrap(v.lon + dt * 4); dirty = true;   // a slow turn, west to east as the Earth turns; never under your hand or a camera
    }
    if (!dirty) return; dirty = false; draw(); pinsAt();
  }
  function draw() {
    if (!gl) return;
    gl.viewport(0, 0, cv.width, cv.height); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT);
    var m = matrix(), t = tint();
    // rot turns a point seen on screen back to the Earth: the transpose of world-to-view (column-major for WebGL)
    gl.uniformMatrix3fv(uni.rot, false, m);
    gl.uniform1f(uni.rad, radius()); gl.uniform2f(uni.res, cv.width, cv.height); gl.uniform3f(uni.tint, t[0], t[1], t[2]);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  }
  var tintMemo = { css: '', rgb: [.56, .83, 1] };
  function tint() {
    var css = getComputedStyle(document.documentElement).getPropertyValue('--ice').trim() || '#8fd3ff';
    if (css !== tintMemo.css) { var m = /^#?([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i.exec(css); tintMemo.css = css; if (m) tintMemo.rgb = [1, 2, 3].map(function (i) { return parseInt(m[i], 16) / 255 }) }
    return tintMemo.rgb;
  }
  function wrap(l) { return ((l + 540) % 360) - 180 }
  function look(lat, lon, zoom, ms) {
    var dl = wrap(lon - v.lon);
    fly = { t0: performance.now(), ms: ms === undefined ? 1100 : ms, lat0: v.lat, lon0: v.lon, z0: v.zoom, lat: Math.max(-75, Math.min(75, lat)), dl: dl, z: zoom || v.zoom };
    if (!fly.ms) { v.lat = fly.lat; v.lon = wrap(v.lon + dl); v.zoom = fly.z; fly = null } dirty = true; still = performance.now();
  }
  function zoomBy(f) { touched = performance.now(); v.zoom = Math.max(ZMIN, Math.min(ZMAX, v.zoom * f)); fly = null; dirty = true; still = performance.now() }

  // ---- THE CAMERAS ON IT ----------------------------------------------------------
  function pinsUp() {
    if (pins.childElementCount) return;
    CAMS.forEach(function (c, i) {
      var b = document.createElement('button'); b.type = 'button'; b.className = 'pin'; b.dataset.cam = i;
      b.setAttribute('aria-label', 'Live camera: ' + c.name + ', ' + c.where); b.title = c.name + ' \u00b7 ' + c.where;
      b.innerHTML = '<i></i><span></span>'; b.querySelector('span').textContent = c.name;
      b.addEventListener('click', function (e) { if (drag.moved) return; e.stopPropagation(); show(i) });
      pins.appendChild(b);
    });
    $('ecount').textContent = CAMS.length + ' live cameras';
  }
  function pinsAt() {
    var m = matrix(), r = radius() * size / 2, c = size / 2, at = [];
    Array.prototype.forEach.call(pins.children, function (b, i) {
      var cam = CAMS[i], p = toView(m, place(cam.lat, cam.lon)), x = c + p[0] * r, y = c - p[1] * r, dx = x - c, dy = y - c;
      var seen = p[2] > .08 && dx * dx + dy * dy < (c - 6) * (c - 6);   // on the near side, and inside the circle
      b.style.transform = 'translate(' + x.toFixed(1) + 'px,' + y.toFixed(1) + 'px)'; b.classList.toggle('back', !seen); b.tabIndex = seen ? 0 : -1;
      b.classList.toggle('left', x > c + size * .18);   // labels near the right edge go on the dot's left
      b.classList.toggle('live', shut.some(function (w) { return w.cam === i }));
      b.classList.remove('quiet'); if (seen) at.push([x, y, b]);
    });
    var np = $('npin');
    if (news && story) { var q = toView(m, place(story.lat, story.lon)), nx = c + q[0] * r, ny = c - q[1] * r; np.style.transform = 'translate(' + nx.toFixed(1) + 'px,' + ny.toFixed(1) + 'px)'; np.classList.toggle('back', q[2] < .08); np.classList.toggle('left', nx > c + size * .18) }
    // two places close together: only the first keeps its name showing (the other's shows when you point at it)
    at.forEach(function (a, i) { for (var j = 0; j < i; j++) { var o = at[j]; if (!o[2].classList.contains('quiet') && Math.abs(o[1] - a[1]) < 24 && Math.abs(o[0] - a[0]) < 190) { a[2].classList.add('quiet'); break } } });
  }

  // ---- TURNING IT -----------------------------------------------------------------
  // Pointer events from a mouse, a finger, or hand control (js/hands.js sends a pinch as a pointer).
  // Moves are watched on the whole window, because hand control sends them to whatever is under the hand.
  var drag = { on: false, id: null, x: 0, y: 0, moved: false }, touch = {};
  ball.addEventListener('pointerdown', function (e) {
    if (e.button > 0) return; touch[e.pointerId] = [e.clientX, e.clientY];
    var ids = Object.keys(touch);
    if (ids.length === 2) { drag.pinch = dist(); drag.z0 = v.zoom; return }
    touched = performance.now(); drag.on = true; drag.id = e.pointerId; drag.x = e.clientX; drag.y = e.clientY; drag.moved = false; fly = null; still = performance.now();
    ball.classList.add('grab');
  });
  function dist() { var a = Object.keys(touch).map(function (k) { return touch[k] }); return a.length < 2 ? 0 : Math.hypot(a[0][0] - a[1][0], a[0][1] - a[1][1]) }
  window.addEventListener('pointermove', function (e) {
    if (!on) return;
    if (touch[e.pointerId]) touch[e.pointerId] = [e.clientX, e.clientY];
    if (drag.pinch && Object.keys(touch).length === 2) { v.zoom = Math.max(ZMIN, Math.min(ZMAX, drag.z0 * dist() / drag.pinch)); dirty = true; drag.moved = true; return }
    if (!drag.on || e.pointerId !== drag.id) return;
    var dx = e.clientX - drag.x, dy = e.clientY - drag.y; if (!drag.moved && Math.hypot(dx, dy) < 5) return;
    drag.moved = true; drag.x = e.clientX; drag.y = e.clientY;
    var per = 1 / (radius() * size / 2) / D2R;   // degrees for one pixel: the point under the pointer stays under it
    v.lon = wrap(v.lon - dx * per); v.lat = Math.max(-80, Math.min(80, v.lat + dy * per)); dirty = true; still = performance.now();
  });
  function up(e) {
    delete touch[e.pointerId]; if (Object.keys(touch).length < 2) drag.pinch = 0;
    if (e.pointerId === drag.id || e.type === 'pointercancel') { drag.on = false; drag.id = null; ball.classList.remove('grab'); still = performance.now(); setTimeout(function () { drag.moved = false }, 0) }
  }
  window.addEventListener('pointerup', up); window.addEventListener('pointercancel', up);
  ball.addEventListener('wheel', function (e) { e.preventDefault(); zoomBy(Math.exp(-e.deltaY * .0015)) }, { passive: false });
  $('ezin').addEventListener('click', function () { zoomBy(1.4) });
  $('ezout').addEventListener('click', function () { zoomBy(1 / 1.4) });
  $('espin').addEventListener('click', function () { spin = !spin; this.setAttribute('aria-pressed', spin); still = 0 });
  $('enear').addEventListener('click', function () { show(+this.dataset.cam) });
  $('enext').addEventListener('click', function () { var w = shut[shut.length - 1]; show(w ? (w.cam + 1) % CAMS.length : nearest()) });
  function nearest() {   // the camera closest to the middle of the view
    var m = matrix(), best = 0, z = -2; CAMS.forEach(function (c, i) { var p = toView(m, place(c.lat, c.lon)); if (p[2] > z) { z = p[2]; best = i } }); return best;
  }

  // ---- CAMERA WINDOWS ---------------------------------------------------------------
  // Fixed spots, filled in this order: top left, top right, bottom left, bottom right. Windows never move.
  var shut = [];   // open windows, oldest first
  function slots() { return window.innerWidth < 900 ? 1 : news ? 2 : 4 }
  function show(i) {
    if (!on) open();
    var cam = CAMS[i]; if (!cam) return; touched = performance.now();
    look(cam.lat, cam.lon, Math.max(v.zoom, 1.6));
    var have = shut.filter(function (w) { return w.cam === i })[0];
    if (have) { have.el.classList.remove('flash'); void have.el.offsetWidth; have.el.classList.add('flash'); return have }
    var max = slots(); while (shut.length >= max) closeWin(shut[0]);
    var used = shut.map(function (w) { return w.slot }), slot = 0; while (used.indexOf(slot) >= 0) slot += news ? 2 : 1;   // beside the news: left-hand spots only
    var el = $('cwin').content.firstElementChild.cloneNode(true), w = { el: el, cam: -1, slot: slot };
    el.dataset.slot = slot;
    el.querySelector('.cx').addEventListener('click', function () { closeWin(w) });
    el.querySelector('.cprev').addEventListener('click', function () { tune(w, (w.cam - 1 + CAMS.length) % CAMS.length, true) });
    el.querySelector('.cnext').addEventListener('click', function () { tune(w, (w.cam + 1) % CAMS.length, true) });
    wins.appendChild(el); shut.push(w); tune(w, i); pinsAt(); return w;
  }
  // put camera i in window w; fly there too when the arrows were used
  function tune(w, i, go) {
    var cam = CAMS[i]; w.cam = i; if (go) touched = performance.now(); if (go) look(cam.lat, cam.lon, Math.max(v.zoom, 1.6));
    w.el.querySelector('.cname').textContent = cam.name; w.el.querySelector('.cwhere').textContent = cam.where;
    w.el.setAttribute('aria-label', 'Live camera: ' + cam.name + ', ' + cam.where);
    var yt = w.el.querySelector('.cyt'), fr = w.el.querySelector('.cfrom'), f = w.el.querySelector('iframe');
    yt.href = 'https://www.youtube.com/watch?v=' + encodeURIComponent(cam.yt); fr.href = cam.from || yt.href;
    f.title = cam.name + ' live camera';
    // YouTube's privacy-enhanced player, muted so it may start by itself (browsers block sound that starts on its own)
    f.src = 'https://www.youtube-nocookie.com/embed/' + encodeURIComponent(cam.yt) + '?autoplay=1&mute=1&playsinline=1&rel=0&modestbranding=1';
    dirty = true;
  }
  function closeWin(w) {
    var k = shut.indexOf(w); if (k < 0) return; shut.splice(k, 1);
    var f = w.el.querySelector('iframe'); f.src = 'about:blank'; w.el.remove(); dirty = true;
  }

  function say(t) { var s = $('vstat'); if (s) s.textContent = t }
  window.EARTH = {
    open: open, close: close, show: function (i) { return !!show(i) }, look: function (lat, lon, zoom) { look(lat, lon, zoom, 0) },
    state: function () { return { on: on, news: news, story: story && story.name, near: $('enear').hidden ? '' : $('enear').textContent, ready: ready, broken: broken, lat: +v.lat.toFixed(2), lon: +v.lon.toFixed(2), zoom: +v.zoom.toFixed(2), windows: shut.map(function (w) { return { cam: w.cam, slot: w.slot, name: CAMS[w.cam].name } }), pins: Array.prototype.filter.call(pins.children, function (b) { return !b.classList.contains('back') }).map(function (b) { return CAMS[+b.dataset.cam].name }) } },
    spin: function (s) { spin = !!s }
  };
})();
