/* J.A.R.V.I.S behaviour. The network itself is js/scene.js; this file tells it what to do.
 * Sections: a page that needs repairing, palette, clock + schedule countdown, voice states,
 * the card above the input, voice (speak), finding Jarvis, files, chat (send/answer), voice input (listen), reminders,
 * approvals (resolve/counts), switches, emergency stop, panels, boot screen, news, system resources.
 * Demo-only actions say "(Demo)" in their reply: replace those with calls to
 * your backend when you wire it up.
 * Voice input uses the browser's Web Speech API. In Chrome and Edge the
 * audio is sent to the browser maker's speech service, so it is not fully
 * offline. The mic only works on https:// or http://localhost.
 */
(function start() {
  // Once, and when the whole page is there, whatever order index.html loads its scripts in.
  if (document.readyState === 'loading') { document.addEventListener('DOMContentLoaded', start); return }
  if (window.JARVIS_UI) return; window.JARVIS_UI = true;
  // The last element with this id: if index.html holds two versions of the page (see below), that's the new one.
  function $(i) { var l = document.querySelectorAll('[id="' + i + '"]'); return l[l.length - 1] || null }
  var CFG = window.JARVIS_CONFIG || {};
  // ---- A PAGE THAT NEEDS REPAIRING ------------------------------------------
  // A Git conflict settled by keeping both sides leaves two pages in one index.html, and then half of it stops working.
  function notice(title, parts) {
    var n = document.createElement('section'), h = document.createElement('h2'), x = document.createElement('button'); n.className = 'notice'; n.setAttribute('role', 'alert'); h.textContent = title; n.appendChild(h);
    parts.forEach(function (p) { if (typeof p === 'string') p = { text: p }; var e = document.createElement(p.run ? 'code' : 'p'); if (p.link) { var a = document.createElement('a'); a.href = a.textContent = p.link; e.appendChild(document.createTextNode(p.text)); e.appendChild(a) } else e.textContent = p.run || p.text; n.appendChild(e) });
    x.type = 'button'; x.setAttribute('aria-label', 'Close'); x.innerHTML = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M5 5l14 14M19 5L5 19"/></svg>'; x.addEventListener('click', function () { n.remove() }); n.appendChild(x); document.body.appendChild(n)
  }
  (function () {
    var seen = {}, twice = [].filter.call(document.querySelectorAll('[id]'), function (e) { var was = seen[e.id]; seen[e.id] = true; return was }).length;
    if (twice || /^(<{7}|>{7}) /m.test(document.body.textContent)) notice('This page is two versions at once', ['web/index.html holds an old and a new dashboard together, which happens when a Git conflict is settled by keeping both sides. Parts of the page may not work until it\u2019s repaired. Run these in the J.A.R.V.I.S folder, then refresh:', { run: 'git fetch origin' }, { run: 'git checkout origin/main -- web' }, 'That puts back everything in the web folder, so copy anything you changed there yourself first.'])
  })();
  // If js/scene.js can't run at all, the page still works: the regions become a plain grid.
  var NET = window.NET || (function () { var n = function () { }; document.body.classList.add('plain'); return { open: n, ignite: n, focus: n, use: n, mood: n, waiting: n, halt: n, tint: n, feel: n } })();
  // A region lights up when Jarvis uses one of its tools. Added a tool? Put its name here.
  var REGION_TOOLS = {
    memory: 'remember forget take_note read_notes add_to_list show_list check_off',
    calendar: 'list_events create_event delete_event set_reminder set_place_reminder list_reminders cancel_reminder set_timer get_datetime',
    inbox: 'check_email read_email draft_email send_email reply_to_email phone_me phone_rules',
    home: 'list_devices device_status control_device set_light set_temperature announce which_room',
    music: 'play_music music_control now_playing follow_me',
    world: 'morning_briefing get_weather lookup web_search open_website',
    systems: 'system_info run_command open_app',
    files: 'list_folder find_files read_file'
  };
  function regionOf(tool) { for (var k in REGION_TOOLS) if (REGION_TOOLS[k].split(' ').indexOf(tool) >= 0) return k; return null }
  function p(n) { return ('0' + n).slice(-2) }
  // 12-hour time with AM/PM, e.g. 5:11 PM or 5:11:08 PM
  // ---- TIME ZONE ------------------------------------------------------------
  // "Auto" follows the device's time zone and is re-checked every second, so the
  // clock, greeting, schedule countdown and timestamps adjust by themselves when
  // you travel or when daylight saving starts or ends. A fixed zone can be picked
  // in the Control panel instead (saved in this browser).
  var TZ = { mode: 'auto', zone: '', abbr: '' }; try { TZ.mode = localStorage.getItem('jarvis-tz') || 'auto' } catch (e) { }
  function devZone() { try { return Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC' } catch (e) { return 'UTC' } }
  TZ.zone = TZ.mode === 'auto' ? devZone() : TZ.mode;
  function parts(d, o) { o.timeZone = TZ.zone; var r = {}; try { new Intl.DateTimeFormat('en-US', o).formatToParts(d).forEach(function (x) { r[x.type] = x.value }) } catch (e) { o.timeZone = 'UTC'; new Intl.DateTimeFormat('en-US', o).formatToParts(d).forEach(function (x) { r[x.type] = x.value }) } return r }
  function t12(d, sec) { var o = { hour: 'numeric', minute: '2-digit', hour12: true }; if (sec) o.second = '2-digit'; var r = parts(d, o); return r.hour + ':' + r.minute + (sec ? ':' + r.second : '') + ' ' + (r.dayPeriod || '').toUpperCase() }
  function hms(d) { var r = parts(d, { hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23' }); return [+r.hour % 24, +r.minute, +r.second] }
  // Each palette: the core, its hot middle, and its last glow before the dark.
  var P = { cyan: ['#19e3ff', '#b3f7ff', '#2b55ff'], blue: ['#3d7bff', '#a9c8ff', '#8a2bff'], ember: ['#ff7a1f', '#ffd08a', '#ff1f4f'], ice: ['#d6ecff', '#ffffff', '#4d9dff'] };
  // Wide colour: most OLED screens can show purer colours than the standard ones. There the same numbers are read on that wider scale (P3),
  // here and in js/scene.js. Every other screen shows them as they are written.
  var wide = !!window.matchMedia && matchMedia('(color-gamut: p3)').matches && !!window.CSS && CSS.supports('color', 'color(display-p3 1 1 1)');
  function pure(hex) { return wide && /^#[0-9a-f]{6}$/i.test(hex) ? 'color(display-p3 ' + [1, 3, 5].map(function (i) { return (parseInt(hex.substr(i, 2), 16) / 255).toFixed(3) }).join(' ') + ')' : hex }
  function purer(el, names) { names.forEach(function (n) { el.style.setProperty(n, pure(getComputedStyle(el).getPropertyValue(n).trim())) }) }
  if (wide) { purer(document.documentElement, ['--c', '--ice', '--warn', '--hot', '--ok', '--live']); document.querySelectorAll('.node').forEach(function (n) { purer(n, ['--c']) }) }
  // Palette: Ember is the default. The last choice is remembered in this browser.
  function pal(name) { var c = P[name] || P.ember, r = document.documentElement.style; r.setProperty('--a', pure(c[0])); r.setProperty('--a2', pure(c[1])); r.setProperty('--dim', pure(c[2])); document.querySelectorAll('.pb').forEach(function (x) { var on = x.dataset.p === name; x.classList.toggle('on', on); x.setAttribute('aria-pressed', on) }); try { localStorage.setItem('jarvis-palette', name) } catch (e) { } NET.tint(c[0], c[1], c[2]) }
  document.querySelectorAll('.pb').forEach(function (b) { b.addEventListener('click', function () { pal(b.dataset.p) }) });
  var saved = 'ember'; try { saved = localStorage.getItem('jarvis-palette') || 'ember' } catch (e) { } pal(saved);
  // Form: the brain, or Jarvis as a man drawn in light. Either one takes the palette colour and changes colour with his mood. Remembered too.
  function form(name) { name = name === 'man' ? 'man' : 'brain'; document.querySelectorAll('.fb').forEach(function (x) { var on = x.dataset.f === name; x.classList.toggle('on', on); x.setAttribute('aria-pressed', on) }); try { localStorage.setItem('jarvis-form', name) } catch (e) { } if (NET.form) NET.form(name) }
  document.querySelectorAll('.fb').forEach(function (b) { b.addEventListener('click', function () { form(b.dataset.f) }) });
  var savedForm = 'brain'; try { savedForm = localStorage.getItem('jarvis-form') || 'brain' } catch (e) { } form(savedForm);
  var rows = [].slice.call(document.querySelectorAll('.sch'));
  function tick() {
    var d = new Date();
    var z = TZ.mode === 'auto' ? devZone() : TZ.mode; if (z !== TZ.zone) { var old = TZ.zone; TZ.zone = z; if (old && window.jvAct) jvAct('JARVIS', 'Time zone changed to ' + z.replace(/_/g, ' ') + '.') }
    var dp = parts(d, { weekday: 'short', day: 'numeric', month: 'short', year: 'numeric', timeZoneName: 'short' });
    if (TZ.abbr && dp.timeZoneName !== TZ.abbr && window.jvAct) jvAct('JARVIS', 'Clock now on ' + dp.timeZoneName + '.'); TZ.abbr = dp.timeZoneName;
    $('clk').textContent = t12(d, true); var dn = parts(d, { day: '2-digit', month: '2-digit', year: 'numeric' }), day = $('day'); if (day) day.textContent = dn.day + '-' + dn.month + '-' + dn.year;
    $('dte').textContent = dp.weekday + ' ' + dp.day + ' ' + dp.month + ' ' + dp.year + ' ' + dp.timeZoneName; $('clk').title = $('dte').textContent; $('dte').title = TZ.zone + (TZ.mode === 'auto' ? ' (auto)' : ' (fixed)');
    var hm = hms(d), h = hm[0] + hm[1] / 60;
    $('tod').textContent = hm[0] < 12 ? 'morning' : hm[0] < 18 ? 'afternoon' : 'evening';
    var nx = rows.find(function (r) { return +r.dataset.h > h }) || rows[0]; rows.forEach(function (r) { r.classList.toggle('now', r === nx) });
    var nowS = hm[0] * 3600 + hm[1] * 60 + hm[2], tgt = Math.round(+nx.dataset.h * 3600), s = (tgt - nowS + 86400) % 86400 || 86400;
    $('nxn').textContent = nx.children[1].textContent; $('cd').textContent = (s >= 3600 ? Math.floor(s / 3600) + 'h ' : '') + p(Math.floor(s % 3600 / 60)) + 'm ' + p(s % 60) + 's'
  }
  (function next() { setTimeout(next, 1000 - Date.now() % 1000); tick() })();   // on the second, so it never runs behind
  var wv = $('wave'); for (var i = 0; i < 24; i++) { wv.appendChild(document.createElement('i')) }
  // ---- VOICE WAVEFORM -------------------------------------------------------
  // Bars follow real sound. While the mic is on they show your voice from the
  // microphone (Web Audio analyser). While Jarvis speaks they follow its speech,
  // word by word. The browser can't hand speech output to the page as audio, so
  // Jarvis's side is driven by its word timings rather than the actual sound.
  // When nothing is talking the line sits almost flat. window.JV_LEVEL (0..1)
  // is shared with the core (js/scene.js) so it swells with the voice too.
  var VW = (function () {
    var bars = [].slice.call(wv.children), n = bars.length, mode = 'idle', drawn = [], an = null, buf = null, stream = null, actx = null, env = 0, lastB = 0, ph = 0, cur = new Array(n).fill(0);
    window.JV_LEVEL = 0;
    function startMic() {
      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) return;
      navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } }).then(function (s) {
        stream = s; actx = ctx(); if (actx.state === 'suspended') actx.resume();
        var src = actx.createMediaStreamSource(s); an = actx.createAnalyser(); an.fftSize = 256; an.smoothingTimeConstant = .6; src.connect(an); buf = new Uint8Array(an.frequencyBinCount); mode = 'mic'
      }).catch(function () { mode = 'mic-sim' })
    }
    function ctx() { actx = actx || new (window.AudioContext || window.webkitAudioContext)(); if (actx.state === 'suspended') actx.resume(); return actx }
    function stopMic() { if (stream) { stream.getTracks().forEach(function (t) { t.stop() }); stream = null } an = null; if (mode === 'mic' || mode === 'mic-sim') mode = 'idle' }
    function bump(v) { env = Math.max(env, v || 1); lastB = performance.now() }
    function loop() {
      requestAnimationFrame(loop); if (document.body.classList.contains('paused')) return;
      var now = performance.now(), lvl = 0, i, target = new Array(n); ph += .08;
      if ((mode === 'mic' || mode === 'out') && an) {
        an.getByteFrequencyData(buf);
        for (i = 0; i < n; i++) { var c = Math.abs(i - (n - 1) / 2) / ((n - 1) / 2), bin = Math.min(buf.length - 1, Math.floor(2 + Math.pow(c, 1.6) * buf.length * .55)); target[i] = buf[bin] / 255; lvl += target[i] }
        lvl /= n
      }
      else if (mode === 'tts' || mode === 'mic-sim') {
        if (mode === 'tts' && now - lastB > 260) bump(.55 + Math.random() * .4);   // voices without word events still move
        env *= .9;
        for (i = 0; i < n; i++) { var c2 = 1 - Math.abs(i - (n - 1) / 2) / ((n - 1) / 2); target[i] = env * (.25 + .75 * c2) * (.55 + .45 * Math.abs(Math.sin(i * 1.7 + ph * 3) * Math.cos(i * .53 - ph * 2))) }
        lvl = env * .7
      }
      else { for (i = 0; i < n; i++)target[i] = .06 }
      for (i = 0; i < n; i++) { cur[i] += (target[i] - cur[i]) * .45; var h = Math.max(.06, Math.min(1, cur[i])).toFixed(2); if (h !== drawn[i]) bars[i].style.transform = 'scaleY(' + (drawn[i] = h) + ')' }
      window.JV_LEVEL += (lvl - window.JV_LEVEL) * .3
    }
    requestAnimationFrame(loop);
    return { ctx: ctx, out: function (a) { an = a; buf = new Uint8Array(a.frequencyBinCount); mode = 'out'; wv.classList.add('speak'); talking(true) }, outEnd: function () { if (mode === 'out') { mode = 'idle'; an = null } wv.classList.remove('speak'); talking(false) }, mic: startMic, stopMic: stopMic, speaking: function (on) { mode = on ? 'tts' : (mode === 'tts' ? 'idle' : mode); wv.classList.toggle('speak', !!on); talking(!!on); if (on) bump(.8) }, word: function () { bump(.75 + Math.random() * .25) }, heard: function () { if (mode === 'mic-sim') bump(.8) } };
  })();
  var states = document.querySelectorAll('#states div');
  // What Jarvis is doing, shown in the pill at the top, in the Conversation panel and by the core.
  // Order of a request: TYPING or LISTENING (input), then THINKING -> PLANNING -> EXECUTING.
  // Earlier steps get a tick, the unused input mode is dimmed. STANDBY clears everything.
  var ORDER = ['TYPING', 'LISTENING', 'THINKING', 'PLANNING', 'EXECUTING'], via = null, state = 'STANDBY', speaking = false, stopped = false;
  var SAY = { STANDBY: 'Standing by', TYPING: 'Typing', LISTENING: 'Listening', THINKING: 'Thinking', PLANNING: 'Planning', EXECUTING: 'Doing it', SPEAKING: 'Speaking', HALTED: 'Halted' };
  function pill() { var s = stopped ? 'HALTED' : speaking && state === 'STANDBY' ? 'SPEAKING' : state; $('pstate').textContent = SAY[s]; document.querySelector('.pill').dataset.state = s }
  function talking(on) { speaking = on; pill() }
  function setS(s) {
    state = s; var i = ORDER.indexOf(s); if (s === 'TYPING' || s === 'LISTENING') via = s; if (s === 'STANDBY') via = null;
    states.forEach(function (d) {
      var k = ORDER.indexOf(d.dataset.s), inp = k < 2;
      d.classList.toggle('on', d.dataset.s === s);
      d.classList.toggle('done', i > 1 && (inp ? d.dataset.s === via : k < i));
      d.classList.toggle('skip', i > 1 && inp && via && d.dataset.s !== via)
    });
    NET.mood(s); pill()
  }
  function now() { return t12(new Date(), true) }
  window.jvAct = function (a, b, c) { act(a, b, c) };
  function act(who, txt, w) { var a = document.createElement('div'); a.className = 'ai' + (w ? ' w' : ''); a.innerHTML = '<span class="t"></span><b></b><span></span>'; a.children[0].textContent = now(); a.children[1].textContent = who; a.children[2].textContent = txt; $('act').insertBefore(a, $('act').firstChild) }
  var log = $('chatlog'), inp = $('cin');
  function add(cls, txt, who, files) {
    var d = new Date(), m = document.createElement('div'); m.className = 'msg said ' + cls;
    if (files && files.length) { var l = document.createElement('ul'); l.className = 'files'; files.forEach(function (f) { l.appendChild(card(f)) }); m.appendChild(l) }
    m.appendChild(document.createTextNode(txt)); var me = document.createElement('div'); me.className = 'meta'; me.textContent = who + ', ' + t12(d); m.appendChild(me); log.appendChild(m); if (m.offsetParent) m.scrollIntoView({ block: 'nearest' }); caption(txt || named(files), cls === 'me')
  }
  // ---- THE CARD ABOVE THE INPUT ---------------------------------------------
  // It shows the latest line. No line: the greeting. Once you've had time to read it, it fades out, and the next line
  // brings it back. The cross closes it sooner. Everything said so far is in the Conversation panel.
  var box = $('caption'), time = 0, left = 0;                  // seconds it shows, and how many of them are left
  function caption(t, you) {
    var g = $('greet'), c = $('cap'); g.hidden = !!t; c.hidden = !t; if (t) { c.className = you ? 'you' : ''; c.textContent = t; c.scrollTop = 0 }
    time = left = Math.min(60, 7 + Math.round((t || g.textContent.replace(/\s+/g, ' ')).length / 17)); box.classList.remove('gone')
  }
  function fade() { left = 0; box.classList.add('gone') }
  // It stays while you wait for an answer, while he speaks or listens, and while you point at it or copy from it.
  function needed() {
    var s = window.getSelection(), mouse = !window.matchMedia || matchMedia('(hover:hover)').matches;   // on a touch screen the last thing you tapped counts as pointed at
    return open || on || VOICE.busy || mouse && box.matches(':hover') || box.contains(document.activeElement) || s && !s.isCollapsed && box.contains(s.anchorNode)
  }
  caption('');
  setInterval(function () {
    if (!left || document.hidden || document.documentElement.classList.contains('booting')) return;     // you can't see it yet
    left = Math.max(left - 1, needed() ? 4 : 0); if (!left) fade()
  }, 1000);
  box.addEventListener('scroll', function () { if (left) left = time }, true);                          // still reading a long one
  if ($('capclose')) $('capclose').addEventListener('click', function (e) { e.stopPropagation(); fade(); if (e.detail) this.blur(); else inp.focus({ preventScroll: true }) });   // closed by keyboard: on to the input. A tap doesn't bring up the phone's own keyboard
  (function () {
    var sel = $('tzpick'); if (!sel) return; var zones = []; try { zones = Intl.supportedValuesOf('timeZone') } catch (e) { }
    if (!zones.length) zones = ['America/Vancouver', 'America/Los_Angeles', 'America/Toronto', 'America/New_York', 'Europe/London', 'Europe/Paris', 'Asia/Kolkata', 'Asia/Tokyo', 'Australia/Sydney', 'UTC'];
    var o = document.createElement('option'); o.value = 'auto'; o.textContent = 'Auto · ' + devZone().replace(/_/g, ' '); sel.appendChild(o);
    zones.forEach(function (z) { var e = document.createElement('option'); e.value = z; e.textContent = z.replace(/_/g, ' '); sel.appendChild(e) });
    sel.value = TZ.mode; if (sel.value !== TZ.mode) sel.value = 'auto';
    sel.addEventListener('change', function () { TZ.mode = sel.value; try { localStorage.setItem('jarvis-tz', sel.value) } catch (e) { } tick() });
    setInterval(function () { sel.options[0].textContent = 'Auto · ' + devZone().replace(/_/g, ' ') }, 60000);
  })();
  // ---- JARVIS VOICE ---------------------------------------------------------
  // Uses the voices installed in this browser/OS. A calm British male voice is
  // picked by default; change it in the Control panel (saved in this browser).
  var VOICE = { v: null, list: [], piper: false, audio: null, turn: 0, busy: false };
  (function () {
    var sel = $('vpick'), synth = window.speechSynthesis, pref = /(Daniel|Ryan|George|Arthur|Oliver|Thomas|Alfie|UK English Male|en-GB.*Male)/i;
    function note(t) { $('vnote').textContent = t || (VOICE.piper ? 'Piper voice from your server.' : !synth ? 'This browser can\u2019t speak. Chrome, Edge and Safari can.' : !VOICE.v ? 'No voices found yet; your browser picks one.' : /en-GB/i.test(VOICE.v.lang) ? 'British voice selected.' : VOICE.chosen ? 'Browser voice.' : 'No British voice found on this device; using ' + VOICE.v.name + '.') }
    function load() {
      var vs = synth.getVoices() || []; if (!vs.length) return note(); VOICE.list = vs; var saved = ''; try { saved = localStorage.getItem('jarvis-voice') || '' } catch (e) { }
      sel.textContent = ''; vs.forEach(function (v, i) { var o = document.createElement('option'); o.value = v.name; o.textContent = v.name + ' (' + v.lang + ')'; sel.appendChild(o) });
      var pick = vs.find(function (v) { return v.name === saved }) || vs.find(function (v) { return pref.test(v.name) && /en-GB/i.test(v.lang) }) || vs.find(function (v) { return pref.test(v.name) }) || vs.find(function (v) { return /en-GB/i.test(v.lang) }) || vs.find(function (v) { return /^en/i.test(v.lang) }) || vs[0];
      VOICE.v = pick; VOICE.chosen = pick.name === saved; sel.value = pick.name; if (VOICE.piperName) addPiper(saved); note()
    }
    function addPiper(saved) {
      if (!sel.querySelector('option[value="__piper__"]')) { var o = document.createElement('option'); o.value = '__piper__'; o.textContent = 'Piper · ' + VOICE.piperName + ' (your server)'; sel.insertBefore(o, sel.firstChild) }
      if (!saved || saved === '__piper__') { sel.value = '__piper__'; VOICE.piper = true } note()
    }
    if (CFG.ttsUrl) { fetch(CFG.ttsUrl.replace(/\/$/, '') + '/health', { cache: 'no-store' }).then(function (r) { return r.ok ? r.json() : null }).then(function (h) { if (h && h.ok) { VOICE.piperName = h.voice || 'Piper'; var saved = ''; try { saved = localStorage.getItem('jarvis-voice') || '' } catch (e) { } addPiper(saved) } }).catch(function () { }) }
    if (synth) { load(); synth.onvoiceschanged = load } else note();
    sel.addEventListener('change', function () { VOICE.piper = sel.value === '__piper__'; VOICE.v = VOICE.list.find(function (v) { return v.name === sel.value }) || null; VOICE.chosen = true; note(); try { localStorage.setItem('jarvis-voice', sel.value) } catch (e) { } });
    $('vtest').addEventListener('click', function () { if (!synth && !VOICE.piper) return note(); note('Speaking\u2026'); say('Good ' + $('tod').textContent + ', sir. All systems are online.', function (ok) { note(ok ? '' : 'Nothing was played. Check your volume and that this tab isn\u2019t muted, or choose another voice.') }) });
  })();
  // say() speaks, and calls then(true) when he has finished or then(false) when nothing could be played.
  // Anything said later, or hush(), cuts it short, and then it isn't called.
  function hush() { VOICE.turn++; VOICE.busy = false; if (VOICE.audio) { try { VOICE.audio.pause() } catch (e) { } VOICE.audio = null } if (window.speechSynthesis) speechSynthesis.cancel(); VW.outEnd(); VW.speaking(false) }
  function say(t, then) {
    hush(); var me = VOICE.turn; VOICE.busy = true; t = t.replace(/\(Demo[^)]*\)/g, '').trim();
    function end(ok) { if (me !== VOICE.turn) return; VOICE.turn++; VOICE.busy = false; VOICE.audio = null; VW.outEnd(); VW.speaking(false); if (then) then(ok) }
    function browser() {
      if (!window.speechSynthesis || !t) return end(false);
      var begun = false, l = pieces(t), left = l.length; setTimeout(function () { if (!begun) end(false) }, 6000);
      VOICE.said = l.map(function (s) {                              // kept here, or Chrome may forget to say when it has finished
        var u = new SpeechSynthesisUtterance(s); if (VOICE.v) { u.voice = VOICE.v; u.lang = VOICE.v.lang } u.rate = 1.04; u.pitch = .92;
        u.onstart = function () { begun = true; if (me === VOICE.turn) VW.speaking(true) }; u.onboundary = function () { VW.word() }; u.onend = u.onerror = function () { if (!--left) end(begun) }; speechSynthesis.speak(u); return u
      })
    }
    if (!VOICE.piper || !CFG.ttsUrl) return browser();
    fetch(CFG.ttsUrl.replace(/\/$/, '') + '/tts', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text: t }) })
      .then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.blob() })
      .then(function (b) {
        if (me !== VOICE.turn) return; var a = new Audio(URL.createObjectURL(b)); VOICE.audio = a;
        try { var c = VW.ctx(), src = c.createMediaElementSource(a), an = c.createAnalyser(); an.fftSize = 256; an.smoothingTimeConstant = .6; src.connect(an); an.connect(c.destination); VW.out(an) } catch (e) { VW.speaking(true) }
        a.onended = function () { URL.revokeObjectURL(a.src); end(true) };
        return a.play()
      })
      .catch(function () { if (me !== VOICE.turn) return; VOICE.audio = null; VW.outEnd(); browser() })
  }
  // Chrome cuts its online voices off after about 15 seconds, so a long answer is said a sentence or two at a time
  function pieces(t) { var l = [], m, s; while (t.length > 180) { s = t.slice(0, 180); m = /^[\s\S]*([.!?:;\n](?=\s)|[\u3002\uff01\uff1f])/.exec(s) || /^[\s\S]*,(?=\s)/.exec(s) || /^[\s\S]*(?=\s)/.exec(s); s = m && m[0].trim() ? m[0] : s; l.push(s.trim()); t = t.slice(s.length).trim() } return t ? l.concat(t) : l }
  function speak(t, then) { if ($('sw-speak').classList.contains('on')) say(t, then); else { hush(); if (then) then(false) } }
  function reply(t, then, aloud) { add('bot', t, 'Jarvis'); speak(aloud || t, then) }   // aloud: what he says, when that's shorter than what he writes
  // ---- FINDING JARVIS -------------------------------------------------------
  // Messages go where js/config.js says. "api/chat" is Jarvis himself when `python webserver.py` serves this page.
  // Other programs can serve it too, like VS Code's Live Server, but they can't answer. Then he may still be running
  // next to them, on port 8000 of the same computer. If he isn't, the page keeps looking and connects by itself.
  // A backend of your own is never swapped for him.
  var MAX_FILES = 10, MAX_BYTES = 20e6;                           // for one message; webserver.py says how many bytes it takes
  var brain = { url: CFG.apiUrl || '', up: null, takes: MAX_BYTES, asks: /chat\/?$/.test(CFG.apiUrl || '') && location.protocol !== 'file:' }, elsewhere = /^\w+:/.test(brain.url), looking = null, again = 0;
  var RUN = 'python webserver.py' + (/^(localhost|127\.|\[::1\])/.test(location.hostname) ? '' : ' --host 0.0.0.0');
  var AWAY = location.protocol === 'file:' ? 'This page was opened as a file, so I can\u2019t hear you. Start me with python webserver.py, then use http://localhost:8000.' : 'I\u2019m not running, sir. Open a terminal in the J.A.R.V.I.S folder and type:\n' + RUN + '\nThis page then connects by itself.';
  var OLD = 'I was started before I could take files. Stop me with Ctrl+C in my window, then start me again.';
  function health(url) {
    return new Promise(function (yes, no) {
      setTimeout(no, 4000);
      fetch(url.replace(/chat\/?$/, 'health'), { cache: 'no-store' }).then(function (r) { if (r.status === 404 && (elsewhere || url === brain.answered)) return {}; if (!r.ok) throw 0; return r.json().catch(function () { if (elsewhere) return {}; throw 0 }) })   // your own backend doesn't need a health page
        .then(function (h) { if (h.ok || !('ok' in h)) yes(h); else no() }).catch(no)
    })
  }
  function find() {
    if (looking || !brain.asks) return looking || Promise.resolve(); var l = [CFG.apiUrl]; if (/^\/?api\/chat\/?$/.test(CFG.apiUrl) && location.protocol === 'http:' && location.port !== '8000') l.push('http://' + location.hostname + ':8000/api/chat');
    looking = (function next(i) { return health(l[i]).then(function (h) { brain.url = l[i]; brain.takes = h.ok && h.brain ? h.files || 0 : MAX_BYTES; connected(true, h.ok || l[i] === brain.answered ? 'Live' : ''); if (h.notices) hear() }, function () { if (i + 1 < l.length) return next(i + 1); brain.url = CFG.apiUrl; connected(false, 'Offline') }) })(0)
      .then(function () { looking = null; clearTimeout(again); again = setTimeout(find, brain.up ? 60000 : 5000) }); return looking
  }
  function connected(on, word) {
    var was = brain.up; brain.up = on; link(word); if (on === was) return;
    if (on) { if ($('cap').textContent === AWAY) caption(inp.value || pending.length ? 'I\u2019m here now, sir. You can send it again.' : ''); if (was === false) act('JARVIS', 'Connected.') } else { if (!$('greet').hidden) caption(AWAY); act('JARVIS', 'Not running.', true) }
  }
  // The word in the pill: Live when Jarvis's brain answers, Offline when it doesn't, Demo without a backend.
  function link(t) { $('plink').textContent = t; $('plink').hidden = !t }
  if (CFG.apiUrl) {
    link(''); find();
    if (location.protocol === 'file:') { connected(false, 'Offline'); notice('This page was opened as a file', ['It can\u2019t reach Jarvis from here. Open a terminal in the J.A.R.V.I.S folder and type:', { run: 'python webserver.py' }, { text: 'Then use this address instead: ', link: 'http://localhost:8000' }]) }
  }
  // ---- FILES ----------------------------------------------------------------
  // Added with the paperclip, by dropping them anywhere, or by pasting. They wait above the input until you send.
  // What Jarvis can read is decided by attachments.py, which also says what to do about the rest.
  var pending = [], PHOTO = /^image\/(?!svg)/, tray = $('files');         // no tray: an index.html from before there were files
  function named(l) { return l.length === 1 ? l[0].name : l.length + ' files' }
  function size(n) { return n < 1e3 ? n + ' bytes' : n < 1e6 ? Math.round(n / 1e3) + ' KB' : (n / 1e6).toFixed(1) + ' MB' }
  function most() { return Math.round((brain.takes || MAX_BYTES) / 1e6) + ' MB at a time.' }
  function tell(t) { var v = $('vstat'); v.textContent = t; clearTimeout(tell.t); tell.t = setTimeout(function () { if (v.textContent === t) v.textContent = '' }, 9000) }
  function card(f, remove) {
    var li = document.createElement('li'), x = document.createElement('span'), b = document.createElement('b'), s = document.createElement('small'), pic = document.createElement(f.photo ? 'img' : 'i');
    li.className = 'file' + (f.photo ? ' photo' : '') + (f.busy ? ' busy' : ''); li.title = f.name; b.textContent = f.name; s.textContent = size(f.blob.size);
    if (f.photo) { pic.src = f.pic; pic.alt = f.name } else { pic.textContent = (/\.(\w{1,4})$/.exec(f.name) || [0, 'file'])[1].toUpperCase(); pic.setAttribute('aria-hidden', 'true') }
    x.appendChild(b); x.appendChild(s); li.appendChild(pic); li.appendChild(x);
    if (remove) { var c = document.createElement('button'); c.type = 'button'; c.setAttribute('aria-label', 'Remove ' + f.name); c.innerHTML = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" aria-hidden="true"><path d="M5 5l14 14M19 5L5 19"/></svg>'; c.addEventListener('click', function () { drop(f); $('clip').focus() }); li.appendChild(c) }
    return li
  }
  function cards() { if (!tray) return; tray.textContent = ''; pending.forEach(function (f) { tray.appendChild(card(f, true)) }); tray.hidden = !pending.length; inp.placeholder = pending.length ? 'Add a question' : 'Ask Jarvis' }
  function drop(f) { pending = pending.filter(function (x) { return x !== f }); cards() }
  function room() { return (brain.takes || MAX_BYTES) - pending.reduce(function (n, f) { return n + (f.busy ? 0 : f.blob.size) }, 0) }
  function addFiles(list) {
    if (CFG.apiUrl && !brain.takes) { tell(OLD); return }
    [].forEach.call(list, function (file) {
      if (pending.length >= MAX_FILES) { tell('I can take ' + MAX_FILES + ' files at a time.'); return }
      var f = { name: file.name || 'pasted file', blob: file, photo: PHOTO.test(file.type) };
      if (!f.photo) { if (file.size > room()) tell(f.name + ' is too big. I can take ' + most()); else pending.push(f); return }
      f.pic = URL.createObjectURL(file); f.busy = true; pending.push(f);
      f.ready = shrink(f).then(function (b) {
        f.blob = b; if (pending.indexOf(f) < 0) { f.busy = false; return }   // already sent, or taken off again
        var fits = b.size <= room(); f.busy = false; if (fits) cards(); else { drop(f); tell(f.name + ' doesn\u2019t fit any more. I can take ' + most()) }
      })
    });
    cards(); inp.focus({ preventScroll: true })
  }
  // Photos go at the size Claude looks at them (2576 pixels), which is quicker to send. Kinds he doesn't know become JPEGs.
  function shrink(f) {
    return new Promise(function (done) {
      var img = new Image(), file = f.blob, known = /^image\/(jpeg|png|gif|webp)$/.test(file.type);
      img.onerror = function () { f.photo = false; done(file) };         // this browser can't show it (HEIC, TIFF): Jarvis says what to do about it
      img.onload = function () {
        var w = img.naturalWidth, h = img.naturalHeight, k = Math.min(1, 2576 / Math.max(w, h)); if (known && k === 1 && file.size < 3.5e6) return done(file);
        var c = document.createElement('canvas'), x = c.getContext('2d'); c.width = Math.max(1, Math.round(w * k)); c.height = Math.max(1, Math.round(h * k)); x.fillStyle = '#fff'; x.fillRect(0, 0, c.width, c.height); x.drawImage(img, 0, 0, c.width, c.height);
        c.toBlob(function (b) { done(b && (!known || b.size < file.size) ? b : file) }, 'image/jpeg', .9)
      };
      img.src = f.pic
    })
  }
  function packed(f) {
    return Promise.resolve(f.ready).then(function () {
      return new Promise(function (yes, no) {
        var r = new FileReader();
        r.onerror = function () { f.gone = true; no(new Trouble('I couldn\u2019t open ' + f.name + ' on your computer. Is it still there?')) };
        r.onload = function () { yes({ name: f.name, data: f.blob.size ? r.result.slice(r.result.indexOf(',') + 1) : '' }) }; r.readAsDataURL(f.blob)
      })
    })
  }
  if (tray) (function () {
    $('clip').addEventListener('click', function () { $('pick').click() });
    $('pick').addEventListener('change', function () { addFiles(this.files); this.value = '' });
    function carries(e) { return e.dataTransfer && [].indexOf.call(e.dataTransfer.types, 'Files') >= 0 }
    ['dragenter', 'dragover'].forEach(function (n) { window.addEventListener(n, function (e) { if (carries(e)) { e.preventDefault(); e.dataTransfer.dropEffect = 'copy'; document.body.classList.add('drop') } }) });
    window.addEventListener('dragleave', function (e) { if (!e.relatedTarget) document.body.classList.remove('drop') });
    window.addEventListener('drop', function (e) {
      document.body.classList.remove('drop'); if (!carries(e)) return; e.preventDefault();
      var folder = [].some.call(e.dataTransfer.items || [], function (i) { var n = i.webkitGetAsEntry && i.webkitGetAsEntry(); return n && n.isDirectory }); if (folder) tell('I can\u2019t take a whole folder. Drop the files in it instead.'); else addFiles(e.dataTransfer.files)
    });
    document.addEventListener('paste', function (e) {
      var d = e.clipboardData, l = d ? [].slice.call(d.files) : [], t = d ? d.getData('text/plain').trim() : '';   // a copied file may bring its name along as text
      if (l.length && (!t || t.split(/[\r\n]+/).every(function (x) { return l.some(function (f) { return f.name === x.trim() }) }))) { e.preventDefault(); addFiles(l) }
    });
  })();
  // ---- TALKING TO HIM -------------------------------------------------------
  // The page POSTs {"text": "..."}, with "files": [{"name": "a.pdf", "data": "<base64>"}] if there are any,
  // and expects JSON back: {"reply": "..."}. webserver.py answers line by line instead (application/x-ndjson):
  // {"tool": "list_events"} the moment Jarvis uses something, which lights up its region, and {"reply": "..."}
  // at the end. With apiUrl empty in js/config.js you get demo replies, so the page works with no backend.
  var open = 0;                                                // messages still waiting for an answer
  function send(v) {
    var files = v ? [] : pending, t = (v || inp.value).trim(); if (!t && !files.length) return;   // a button's question leaves what you were preparing alone
    if (!v) { inp.value = ''; pending = []; cards() } if (!via) via = 'TYPING'; add('me', t, 'You', files); act('YOU', t + (files.length ? (t ? ' ' : '') + '(' + named(files) + ')' : '')); open++; setS('THINKING'); setTimeout(function () { if (open && state === 'THINKING') setS('PLANNING') }, 900); answer(t, files)
  }
  // The brain's colour follows what Jarvis says: red for danger, amber for a warning, green when all is well
  var FEELS = [['danger', /\b(danger|dangerous|panic|emergency|alarm|alert|intruder|fire|smoke|leak|breach|attack|critical|urgent|failed|failure)\b/i, 6],
    ['warn', /\b(warning|careful|caution|low battery|unusual|unknown|unlocked|left on|overdue|can't|cannot|unable)\b/i, 5],
    ['good', /\b(all good|all is well|all clear|done|finished|success|successful|safe|secure|locked|ready|great|perfect|sorted|no problem|nothing to worry)\b/i, 3]];
  function feel(t) { t = String(t || ''); for (var i = 0; i < FEELS.length; i++) if (FEELS[i][1].test(t)) { NET.feel(FEELS[i][0], FEELS[i][2]); return } NET.feel('good', 2) }
  function done(t, v) { quiet = 0; open--; act('JARVIS', 'Answered: ' + v); if (!open) setS('STANDBY'); feel(t); reply(t, handsFree) }
  // It didn't get through: say why, and put everything back so you can send it again.
  function failed(e, t, files) { open--; if (!open) setS('STANDBY'); NET.feel('danger', 4); if (!inp.value) inp.value = t; pending = files.filter(function (f) { return !f.gone }).concat(pending); cards(); act('JARVIS', e.aloud || e.message, true); reply(e.message, null, e.aloud) }
  function Trouble(message, aloud) { this.message = message; this.aloud = aloud }
  function trouble(s) {
    if (s === 401) return new Trouble('I need the password first. Put the value of JARVIS_WEB_TOKEN in web/js/config.js as apiToken, then refresh this page.');
    if (s === 403) return new Trouble('I only answer pages on this computer or your own network. To use this address, set JARVIS_WEB_TOKEN.');
    if (s === 413) return new Trouble('That\u2019s too much at once. I can take ' + most());
    if (s === 400 && !brain.takes) return new Trouble(OLD);
    if (s === 404 || s === 405 || s > 500 && s < 505) return new Trouble(AWAY, 'I\u2019m not running, sir.');   // whoever serves this page answered, but Jarvis didn't
    return new Trouble('Something went wrong on my side (HTTP ' + s + ').')
  }
  function used(tool) { var r = regionOf(tool); setS('EXECUTING'); if (r) NET.use(r, 3.5); act(r ? label(r) : 'JARVIS', 'Used ' + String(tool).replace(/_/g, ' ') + '.') }
  function label(id) { var n = document.querySelector('.node[data-open="' + id + '"] b'); return n ? n.textContent : id.toUpperCase() }
  function lines(r, each) {
    var rd = r.body.getReader(), dec = new TextDecoder(), buf = '';
    return rd.read().then(function step(p) { buf += p.done ? dec.decode() : dec.decode(p.value, { stream: true }); var l = buf.split('\n'); buf = p.done ? '' : l.pop(); l.forEach(function (x) { if (x.trim()) each(JSON.parse(x)) }); return p.done ? null : rd.read().then(step) })
  }
  function answer(t, files) {
    var what = t || named(files), started = false;
    if (!CFG.apiUrl) { setTimeout(function () { done('Received: "' + what + '". No backend is set in js/config.js, so this is a demo reply.', what) }, 2200); return }
    var h = { 'Content-Type': 'application/json', 'Accept': 'application/x-ndjson, application/json' }; if (CFG.apiToken) h['Authorization'] = 'Bearer ' + CFG.apiToken;
    Promise.all(files.map(packed)).then(function (l) { return (brain.up === false ? find() : Promise.resolve()).then(function () { var b = { text: t }; if (l.length) b.files = l; return fetch(brain.url, { method: 'POST', headers: h, body: JSON.stringify(b) }) }) })
      .then(function (r) {
        if (!r.ok) throw trouble(r.status); started = true;
        if (!/ndjson/.test(r.headers.get('Content-Type') || '')) return r.json();
        var last = null; return lines(r, function (m) { if (m.tool) used(m.tool); if ('reply' in m) last = m }).then(function () { if (!last) throw 0; return last })
      })
      .then(function (d) { brain.answered = brain.url; connected(true, 'Live'); done(d.reply || '(empty reply)', what) }, function (e) {
        if (!(e instanceof Trouble)) e = started ? new Trouble('My answer was cut off. Am I still running?') : new Trouble(AWAY, 'I\u2019m not running, sir.');
        if (e.message === AWAY || started) { brain.answered = null; connected(false, 'Offline'); find() } failed(e, t, files)
      })
  }
  inp.addEventListener('input', function () { if (on) return; if (state === 'STANDBY' || state === 'TYPING') setS(inp.value.trim() ? 'TYPING' : 'STANDBY') });
  $('cform').addEventListener('submit', function (e) { e.preventDefault(); send() });
  // js/folders.js (the Files region) asks Jarvis where he is, and hands him a file to look at
  window.jvFiles = { url: function () { return brain.asks && brain.up !== false ? brain.url : '' }, find: find, attach: function (f) { addFiles([f]) }, ask: function (t) { via = 'TYPING'; send(t) } };
  document.querySelectorAll('[data-cmd]').forEach(function (b) { b.addEventListener('click', function () { via = 'TYPING'; send(b.dataset.cmd) }) });
  document.querySelectorAll('[data-fill]').forEach(function (b) { b.addEventListener('click', function () { inp.value = b.dataset.fill; inp.focus(); setS('TYPING') }) });   // you finish the sentence
  $('scan').addEventListener('click', function () { add('me', '/system scan', 'You'); via = 'TYPING'; setS('THINKING'); setTimeout(function () { setS('PLANNING') }, 700); setTimeout(function () { setS('EXECUTING'); NET.use('systems', 2) }, 1400); act('LAB', 'System scan started.'); setTimeout(function () { reply('Scan complete. All systems look normal. (Demo)'); act('LAB', 'Scan complete. All normal.'); setS('STANDBY') }, 2500) });
  var SR = window.SpeechRecognition || window.webkitSpeechRecognition, rec = null, on = false, quiet = 0;
  // ---- VOICE INPUT ----------------------------------------------------------
  // Errors are shown in the chat so a failed mic never looks like "nothing happened".
  var MICMSG = {
    'unsupported': 'Voice input needs Chrome, Edge or Safari. This browser can\u2019t do it, but you can type to me.',
    'insecure': 'Browsers only allow the microphone on this computer itself or on an https address. Open http://localhost:8000 on the computer I run on.',
    'not-allowed': 'The microphone is blocked for this page. Click the icon next to the address at the top of the browser, allow the microphone, then refresh the page.',
    'service-not-allowed': 'This browser doesn\u2019t allow speech recognition here. Open this page in Chrome or Edge.',
    'audio-capture': 'No microphone was found. Check that one is plugged in and selected in your system settings.',
    'network': 'The browser couldn\u2019t reach its speech service. Check your internet connection. Brave and the preview inside VS Code don\u2019t have one at all: use Chrome or Edge.',
    'no-speech': 'I didn\u2019t hear anything. Tap the mic and try again.',
    'silent': 'The microphone didn\u2019t start. Check that no other program is using it, then tap the mic again.'
  };
  function micOff() { on = false; VW.stopMic(); $('mic').classList.remove('rec'); wv.classList.remove('live'); $('vstat').textContent = ''; if (state === 'LISTENING') setS('STANDBY') }
  function micFail(code) { micOff(); add('bot', MICMSG[code] || ('Voice input failed (' + code + ').'), 'Jarvis') }
  function micAllowed() { try { return navigator.permissions.query({ name: 'microphone' }).then(function (p) { return p.state }, function () { return '' }) } catch (e) { return Promise.resolve('') } }
  function listen() {
    if (on) { rec.stop(); return }
    if (!SR || window.isSecureContext === false) return micFail(SR ? 'insecure' : 'unsupported');
    hush(); on = true; $('mic').classList.add('rec'); setS('LISTENING'); $('vstat').textContent = 'Starting the mic…';
    var r = rec = new SR(), started = false, over = false, sent = false;
    function fail(code) { if (over) return; over = true; try { r.abort() } catch (x) { } micFail(code) }
    r.lang = 'en-CA'; r.interimResults = true;
    r.onstart = function () { if (over) return; started = true; wv.classList.add('live'); VW.mic(); $('vstat').textContent = ''; caption('Go ahead, I\u2019m listening.') };
    r.onresult = function (e) { if (over || sent) return; quiet = 0; VW.heard(); var s = ''; for (var i = 0; i < e.results.length; i++)s += e.results[i][0].transcript; inp.value = s; caption(s, true); if (e.results[e.results.length - 1].isFinal) { sent = true; setTimeout(function () { send() }, 250) } };
    r.onerror = function (e) {
      if (e.error === 'aborted') return;
      if (e.error === 'no-speech' && $('sw-hands').classList.contains('on') && ++quiet < 4) return;   // hands-free: keep listening for half a minute or so
      fail(e.error)
    };
    r.onend = function () { if (over) return; over = true; micOff(); if (quiet || sent) setTimeout(function () { if (!VOICE.busy) handsFree() }, 400) };   // he may have answered before the mic was closed
    // The first time, the browser asks whether this page may listen, and waits for your answer. After that it starts at once.
    micAllowed().then(function (p) {
      if (started || over) return; if (p === 'denied') return fail('not-allowed'); if (p === 'prompt') $('vstat').textContent = 'Choose Allow, so I can hear you';
      setTimeout(function () { if (!started) fail(p === 'prompt' ? 'not-allowed' : 'silent') }, p === 'granted' ? 8000 : 30000)
    });
    try { r.start() } catch (err) { fail('not-allowed') }
  }
  $('mic').addEventListener('click', function () { quiet = 0; listen() });
  // Hands-free: he listens again as soon as he has finished talking.
  function handsFree() { if ($('sw-hands').classList.contains('on') && !on && !open && !stopped) listen() }
  $('sw-hands').addEventListener('click', function () { quiet = 0; setTimeout(function () { if ($('sw-hands').classList.contains('on')) handsFree(); else if (on) rec.abort() }) });   // off: drop what he was hearing
  // ---- WHAT HE SAYS BY HIMSELF ----------------------------------------------
  // Reminders and timers. The page keeps a question open at api/notices, and webserver.py answers it the moment there is
  // something to say, so it also works in a tab you can't see. A tab that was closed too soon hasn't shown it: then the next one does.
  var unsaid = [], shown = 0, hearing = false;
  function hear() {
    if (hearing) return; hearing = true; var began = Date.now(), h = {}; if (CFG.apiToken) h['Authorization'] = 'Bearer ' + CFG.apiToken;
    function waited() { return Date.now() - began > 5000 }                    // if not, something in between doesn't let him wait: no hurry then
    fetch(brain.url.replace(/chat\/?$/, 'notices') + '?shown=' + shown, { headers: h, cache: 'no-store', signal: window.AbortSignal && AbortSignal.timeout ? AbortSignal.timeout(60000) : undefined })
      .then(function (r) { if (!r.ok) throw 0; return r.json() })
      .then(function (d) {
        unsaid = d.notices; if (unsaid.length) return speakUp(Date.now()); hearing = false; if (waited()) hear(); else setTimeout(hear, 5000)
      }).catch(function () { hearing = false; if (waited()) find() })         // he was stopped, or this device was asleep. find() asks again when he's there
  }
  // First he finishes what he's saying, and so do you. But a minute is long enough for a reminder to wait.
  function speakUp(since) {
    if ((open || VOICE.busy || on && inp.value || document.documentElement.classList.contains('booting')) && Date.now() - since < 60000) { setTimeout(speakUp, 500, since); return }
    var n = unsaid.shift(); shown = n.id; if (on) rec.abort();
    NET.use(regionOf('set_reminder'), 3.5); act('JARVIS', n.text); add('bot', n.text, 'Jarvis');
    speak(n.text, function () { setTimeout(function () { if (!VOICE.busy) handsFree() }, 600) });
    if (unsaid.length) setTimeout(speakUp, 500, Date.now()); else { hearing = false; hear() }
  }
  function counts() {
    var n = $('apl').querySelectorAll('.ap').length, w = document.querySelector('.wait'); $('np').textContent = n; $('pend').textContent = n + ' PENDING'; document.querySelectorAll('.nb').forEach(function (b) { b.textContent = n });
    w.classList.toggle('clear', !n); w.setAttribute('aria-label', n + ' waiting on you'); $('ld').textContent = (6 - (n ? 1 : 0)) + '/6'; if (!n) $('qmore').textContent = 'Nothing waiting on you.'; if (document.querySelector('.mod.on[data-m=approvals]')) $('psub').textContent = n + ' waiting on you'; NET.waiting(n)
  }
  function resolve(row, ok) { var who = row.querySelector('b').textContent, t = row.querySelector('.t').textContent; row.remove(); var r = $('rs-' + who); if (r) { r.textContent = 'WORKING'; r.classList.remove('n') } act(who, (ok ? 'Approved: ' : 'Denied: ') + t); reply((ok ? 'Approved: ' : 'Denied: ') + t + '. (Demo: nothing ran.)'); counts() }
  $('apl').querySelectorAll('.ap').forEach(function (r) { r.querySelector('.ok').addEventListener('click', function () { resolve(r, true) }); r.querySelector('.dn').addEventListener('click', function () { resolve(r, false) }) });
  document.querySelectorAll('.sw').forEach(function (s) { s.setAttribute('aria-checked', s.classList.contains('on')); s.addEventListener('click', function () { var o = s.classList.toggle('on'); s.setAttribute('aria-checked', o); var n = s.firstChild.textContent; act('JARVIS', n.charAt(0) + n.slice(1).toLowerCase() + (o ? ' on.' : ' off.')); if (s.id === 'sw-auto' && o) { $('apl').querySelectorAll('.ap').forEach(function (r) { var lvl = r.querySelector('.s i'); if (!lvl.classList.contains('h')) resolve(r, true) }); reply('Auto-approve is on for low and medium items. High-risk items still wait for you. (Demo)') } }) });
  $('estop').addEventListener('click', function () { stopped = !stopped; document.body.classList.toggle('paused', stopped); this.classList.toggle('off', stopped); this.textContent = stopped ? 'Resume everything' : 'Emergency stop'; $('sysst').textContent = stopped ? 'Halted' : 'Online'; NET.halt(stopped); pill(); act('JARVIS', stopped ? 'All modules halted.' : 'All modules resumed.', stopped); reply(stopped ? 'All modules halted. (Demo)' : 'All modules resumed. (Demo)') });
  $('tctl').addEventListener('click', function () { reply('Manual control is yours. I\'ll wait for your commands. (Demo)'); act('JARVIS', 'Manual control handed to you.') });
  setS('STANDBY'); counts();
  // ---- PANELS -----------------------------------------------------------------
  // Click a region's label and the network flies to it while its panel opens. Conversation and
  // Control have no region. Escape, the cross, or a click on empty space closes the panel again.
  (function () {
    var panel = $('panel'), cur = null, from = null, OWN = { talk: ['CONVERSATION', 'everything said so far'], control: ['CONTROL', 'switches \u00b7 voice \u00b7 stop'] };
    function fit() { panel.style.bottom = window.innerWidth < 900 ? window.innerHeight - document.querySelector('.talk').getBoundingClientRect().top + 10 + 'px' : '' }  // phones: it sits on the talk bar
    function show(id, by) {
      if (id === cur) return hide();
      var n = document.querySelector('.node[data-open="' + id + '"]'); cur = id; from = by;
      panel.style.setProperty('--c', n ? getComputedStyle(n).getPropertyValue('--c').trim() : 'var(--ice)');
      $('ptitle').textContent = n ? label(id) : OWN[id][0]; $('psub').textContent = n ? n.querySelector('span').textContent : OWN[id][1];
      document.querySelectorAll('.mod').forEach(function (m) { m.classList.toggle('on', m.dataset.m === id) });
      document.querySelectorAll('[data-open]').forEach(function (b) { b.setAttribute('aria-expanded', b.dataset.open === id) });
      panel.hidden = false; document.body.classList.add('paneled'); fit(); $('pbody').scrollTop = id === 'talk' ? 1e6 : 0; NET.focus(n ? id : null); $('ptitle').focus({ preventScroll: true })
    }
    function hide() {
      if (!cur) return; cur = null; panel.hidden = true; document.body.classList.remove('paneled'); NET.focus(null);
      document.querySelectorAll('[data-open]').forEach(function (b) { b.setAttribute('aria-expanded', false) }); if (from) { if (from.classList.contains('node')) from.style.visibility = 'visible'; from.focus({ preventScroll: true }) }
    }   // an open region's label is hidden, and hidden things can't take the focus
    document.querySelectorAll('[data-open]').forEach(function (b) { b.setAttribute('aria-expanded', false); b.addEventListener('click', function (e) { e.stopPropagation(); show(b.dataset.open, b) }) });
    $('caption').addEventListener('click', function () { if (!String(window.getSelection())) show('talk', $('history')) });
    $('pclose').addEventListener('click', hide); NET.onempty = hide;
    document.addEventListener('keydown', function (e) { if (e.key === 'Escape') hide() });
    window.addEventListener('resize', fit); if (window.ResizeObserver) new ResizeObserver(fit).observe(document.querySelector('.talk'));
  })();
  // ---- HOLOGRAPHIC MODE + BOOT SCREEN ------------------------------------------
  // Holographic mode adds fine scanlines and a little colour fringing to the labels. The boot
  // screen runs a short startup sequence built from the real state of the page, and each step
  // grows its region out of the core. It shows on every load and refresh. Both can be switched off in Control.
  (function () {
    function store(k, v) { try { localStorage.setItem(k, v) } catch (e) { } }
    function set(s, on) { s.classList.toggle('on', on); s.setAttribute('aria-checked', on) }
    var holo = $('sw-holo'), boot = $('sw-boot');
    set(holo, document.body.classList.contains('holo'));
    var bootOn = true; try { bootOn = localStorage.getItem('jarvis-startup') !== 'off' } catch (e) { } set(boot, bootOn);
    holo.addEventListener('click', function () { var on = holo.classList.contains('on'); document.body.classList.toggle('holo', on); store('jarvis-holo', on ? 'on' : 'off') });
    boot.addEventListener('click', function () { store('jarvis-startup', boot.classList.contains('on') ? 'on' : 'off') });

    // index.html has already shown it, so nothing else flashes up first. An older index.html may have shown another one, or none.
    var B = $('boot'), root = document.documentElement, dark = root.classList.contains('booting'); bootOn = bootOn && !!B;
    document.querySelectorAll('[id="boot"]').forEach(function (b) { b.hidden = b !== B || !bootOn }); root.classList.toggle('booting', bootOn);
    if (!bootOn) { if (dark) { NET.ignite(1); NET.open(null, true) } return }
    var log = $('blog'), bar = $('bbar'), pct = $('bpct'), done = $('bdone'), finished = false, timers = [];
    var news = window.NEWS_SNAPSHOT && window.NEWS_SNAPSHOT.countries ? Object.keys(window.NEWS_SNAPSHOT.countries).length : 0;
    var zone = 'UTC'; try { zone = Intl.DateTimeFormat().resolvedOptions().timeZone } catch (e) { }
    var mods = document.querySelectorAll('.ros').length, pend = $('apl').querySelectorAll('.ap').length;
    // text, result, regions that grow, and 1 for a warning; the last one looks when its turn comes
    var steps = [['Initializing core systems', 'OK', []], ['Loading ' + mods + ' modules', 'OK', ['memory']], ['Linking Discord and Telegram', 'OK', ['inbox']], ['Calibrating voice and speech', 'READY', ['music']], ['Syncing clock: ' + zone.replace(/_/g, ' '), 'OK', ['calendar']], ['Opening world news feed: ' + news + ' countries', 'OK', ['world']], ['Checking home and lab sensors', 'OK', ['home', 'systems']], ['Reading health and business', 'OK', ['health', 'business']], ['Indexing files and folders', 'OK', ['files']], ['Approvals waiting', pend + ' PENDING', ['approvals'], 1], ['Reaching my brain', '', []]];
    NET.open(null, false); NET.ignite(.08, true); NET.waiting(0);
    function line(t, r, w) { var d = document.createElement('div'); d.textContent = '> ' + t + ' '; var sp = document.createElement('span'); if (w) sp.className = 'w'; sp.textContent = '[' + r + ']'; d.appendChild(sp); log.appendChild(d); log.scrollTop = log.scrollHeight }
    function finish() {
      if (finished) return; finished = true; timers.forEach(clearTimeout); bar.style.width = '100%'; pct.textContent = '100%'; NET.ignite(1); NET.open(null, true); counts();
      var h = new Date().getHours(); try { h = +new Intl.DateTimeFormat('en-US', { hour: '2-digit', hourCycle: 'h23', timeZone: zone }).format(new Date()) % 24 } catch (e) { }
      done.textContent = (brain.up === false ? '' : 'All systems online. ') + 'Good ' + (h < 12 ? 'morning' : h < 18 ? 'afternoon' : 'evening') + ', sir.';
      setTimeout(function () { B.classList.add('out'); root.classList.remove('booting'); setTimeout(function () { B.hidden = true }, 700); if (window.jvAct) jvAct('JARVIS', 'Boot sequence complete.') }, 900)
    }
    steps.forEach(function (s, i) { timers.push(setTimeout(function () { if (s[1]) line(s[0], s[1], s[3]); else line(s[0], !CFG.apiUrl ? 'DEMO' : brain.up ? 'OK' : brain.up === false ? 'OFFLINE' : 'WAITING', !brain.up); s[2].forEach(function (r) { NET.open(r, true) }); var v = Math.round((i + 1) / steps.length * 100); NET.ignite(.08 + .92 * v / 100); bar.style.width = v + '%'; pct.textContent = v + '%'; if (i === steps.length - 1) finish() }, 300 + i * 330)) });
    B.addEventListener('click', finish); document.addEventListener('keydown', function k(e) { if (e.repeat || e.ctrlKey || e.metaKey || e.altKey || /^(Control|Shift|Alt|Meta|F\d+)$/.test(e.key)) return; finish(); document.removeEventListener('keydown', k) });   // the keys of a refresh may still be down
  })();
  // ---- GLOBAL NEWS MAP ------------------------------------------------------
  // Every country in WORLD is drawn and hoverable. Countries with headlines are
  // brighter and get a marker. Live data comes from data/news.json when the news
  // worker is running; otherwise the built-in snapshot is used.
  (function () {
    var W = window.WORLD || {}, svg = $('wsvg'), NS = 'http://www.w3.org/2000/svg', data = null, keys = [], cur = -1, hov = false;
    var paths = {}; Object.keys(W).forEach(function (c) { var p = document.createElementNS(NS, 'path'); p.setAttribute('d', W[c].d); p.setAttribute('class', 'cty'); p.dataset.c = c; svg.appendChild(p); paths[c] = p });
    var mkg = document.createElementNS(NS, 'g'); svg.appendChild(mkg);
    function el(tag, cls, txt) { var e = document.createElement(tag); if (cls) e.className = cls; if (txt != null) e.textContent = txt; return e }
    function headline(it) { if (it.link && /^https?:\/\//.test(it.link)) { var a = el('a', null, it.title); a.href = it.link; a.target = '_blank'; a.rel = 'noopener noreferrer'; return a } return document.createTextNode(it.title) }
    function show(c) {
      Object.keys(paths).forEach(function (k) { paths[k].classList.toggle('on', k === c) });
      [].forEach.call(mkg.children, function (m) { m.classList.toggle('on', m.dataset.c === c) });
      [].forEach.call(document.querySelectorAll('#nscroll .fi'), function (f) { f.classList.toggle('on', f.dataset.c === c) });
      var w = W[c], n = data && data.countries[c]; $('wtc').textContent = (w ? w.n : c).toUpperCase(); $('wts').textContent = n ? n.source : '';
      // the 3D Earth (js/earth.js) turns to the country while you watch the news. The map's x, y go back to degrees here
      if (w) document.dispatchEvent(new CustomEvent('jarvis:news', { detail: { code: c, name: w.n, lat: 80 - w.y * 2.5, lon: w.x * 2.5 - 180, headline: n && n.items[0] ? n.items[0].title : '' } }));
      var l = $('wlist'); l.textContent = '';
      if (n) { n.items.slice(0, 3).forEach(function (it) { var d = el('div'); d.appendChild(headline(it)); l.appendChild(d) }) }
      else { var fs = (window.FEED_SOURCES || {})[c]; l.textContent = fs ? 'No headlines from ' + fs + ' yet. The self-hosted version fetches them every 30 minutes; this preview only has the outlets Claude could read.' : 'No local outlet set up for this country yet. Add one in data/feeds.json.' }
    }
    function render(d) {
      data = d; keys = Object.keys(d.countries).filter(function (k) { return W[k] });
      Object.keys(paths).forEach(function (k) { paths[k].classList.toggle('has', keys.indexOf(k) >= 0) });
      mkg.textContent = '';
      keys.forEach(function (k) {
        var g = document.createElementNS(NS, 'g'); g.setAttribute('class', 'mk'); g.dataset.c = k; g.setAttribute('transform', 'translate(' + (W[k].x + .4) + ' ' + (W[k].y + .4) + ')');
        g.innerHTML = '<circle r="3" class="halo"/><circle r=".9" class="pt"/>'; mkg.appendChild(g)
      });
      var sc = $('nscroll'); sc.textContent = '';
      for (var rep = 0; rep < 2; rep++)keys.forEach(function (k) {
        var n = d.countries[k], f = el('div', 'fi'); f.dataset.c = k; f.appendChild(el('b', null, W[k].n.toUpperCase())); var sp = el('span'); sp.appendChild(headline(n.items[0])); sp.appendChild(el('small', null, n.source)); f.appendChild(sp);
        f.addEventListener('mouseenter', function () { hov = true; show(k) }); f.addEventListener('mouseleave', function () { hov = false }); f.addEventListener('click', function (e) { if (e.target.closest('a')) return; hov = true; show(k); setTimeout(function () { hov = false }, 8000) }); sc.appendChild(f)
      });
      sc.style.animationDuration = Math.max(30, keys.length * 5) + 's';
      var t = d.updated || ''; $('nmeta').textContent = keys.length + ' countries, local outlets, updated ' + t.replace('T', ' ');
      cur = -1; if (keys.length) show(keys[0]);
    }
    svg.addEventListener('mouseover', function (e) { var c = e.target.dataset && e.target.dataset.c || (e.target.parentNode && e.target.parentNode.dataset && e.target.parentNode.dataset.c); if (c) { hov = true; show(c) } });
    svg.addEventListener('mouseleave', function () { hov = false });
    svg.addEventListener('click', function (e) { var c = e.target.dataset && e.target.dataset.c; if (c) show(c) });
    setInterval(function () { if (hov || !keys.length || document.body.classList.contains('paused')) return; cur = (cur + 1) % keys.length; show(keys[cur]) }, 4000);
    render(window.NEWS_SNAPSHOT || { countries: {} });
    function live() { fetch('data/news.json', { cache: 'no-store' }).then(function (r) { return r.ok ? r.json() : null }).then(function (d) { if (d && d.countries && Object.keys(d.countries).length) render(d) }).catch(function () { }) }
    live(); setInterval(live, 15 * 60 * 1000);
  })();
  // ---- SYSTEM RESOURCES -----------------------------------------------------
  // Demo values drift on their own. When data/stats.json exists (written by the
  // stats agent), real numbers replace them. Network bar is scaled to NET_MAX_MBPS.
  (function () {
    var NET_MAX_MBPS = 100, hist = {}, live = false, demo = { cpu: 24, ram: 58, disk: 41, net: 12, gpu: 31 };
    function fmtNet(m) { return m >= 100 ? Math.round(m) + ' Mb/s' : m.toFixed(1) + ' Mb/s' }
    function setR(k, pct, val, detail) {
      pct = Math.max(0, Math.min(100, pct)); var h = hist[k] = (hist[k] || []).concat(pct).slice(-40);
      $('rv-' + k).textContent = val; if (detail != null) $('rd-' + k).textContent = detail;
      var b = $('rb-' + k); b.firstChild.style.width = pct + '%'; b.classList.toggle('hi', pct >= 80);
      $('rp-' + k).setAttribute('points', h.map(function (v, i) { return (i + 40 - h.length) + ',' + (19 - v * .18).toFixed(1) }).join(' '))
    }
    function tickDemo() {
      if (live || document.body.classList.contains('paused')) return;
      Object.keys(demo).forEach(function (k) { demo[k] = Math.max(3, Math.min(97, demo[k] + (Math.random() - .5) * (k === 'disk' ? .4 : k === 'net' ? 14 : 8))) });
      setR('cpu', demo.cpu, Math.round(demo.cpu) + '%'); setR('ram', demo.ram, Math.round(demo.ram) + '%'); setR('disk', demo.disk, Math.round(demo.disk) + '%');
      var mb = demo.net * NET_MAX_MBPS / 100; setR('net', demo.net, '↓ ' + fmtNet(mb) + '  ↑ ' + fmtNet(mb * .3)); setR('gpu', demo.gpu, Math.round(demo.gpu) + '%', 'sample GPU')
    }
    function apply(s) {
      live = true; $('rsrc').textContent = 'LIVE';
      if (s.cpu) setR('cpu', s.cpu.pct, Math.round(s.cpu.pct) + '%', s.cpu.cores + ' cores');
      if (s.ram) setR('ram', s.ram.pct, Math.round(s.ram.pct) + '%', s.ram.used_gb + ' of ' + s.ram.total_gb + ' GB');
      if (s.disk) setR('disk', s.disk.pct, Math.round(s.disk.pct) + '%', s.disk.used_gb + ' of ' + s.disk.total_gb + ' GB');
      if (s.net) { var t = s.net.rx_mbps + s.net.tx_mbps; setR('net', t / NET_MAX_MBPS * 100, '↓ ' + fmtNet(s.net.rx_mbps) + '  ↑ ' + fmtNet(s.net.tx_mbps), 'down / up') }
      if (s.gpu) setR('gpu', s.gpu.pct, Math.round(s.gpu.pct) + '%', s.gpu.name); else { $('rv-gpu').textContent = 'n/a'; $('rd-gpu').textContent = 'no GPU found' }
    }
    function poll() { fetch('data/stats.json', { cache: 'no-store' }).then(function (r) { return r.ok ? r.json() : null }).then(function (s) { if (s) apply(s) }).catch(function () { }) }
    tickDemo(); setInterval(tickDemo, 2000); poll(); setInterval(poll, 3000);
  })();
})();
