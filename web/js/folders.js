/* The Files region: the folders on the computer Jarvis runs on, read-only.
 * webserver.py answers GET api/files?path=... with one folder, and api/files/open?path=... with one file
 * (folders.py decides which folders he may look in). Folders open in place; a file opens in a new tab,
 * or is handed to Jarvis like a file you dropped, so you can ask him about it.
 * With no Jarvis to ask, a few sample folders are shown and the tag says Sample.
 * window.FOLDERS is there for tests: FOLDERS.go(path), FOLDERS.state(). */
(function () {
  var mod = document.querySelector('.mod[data-m="files"]'); if (!mod || window.FOLDERS) return;
  var CFG = window.JARVIS_CONFIG || {};
  function J() { return window.jvFiles || {} }   // js/app.js: where Jarvis is, and how to hand him a file
  function $(id) { return document.getElementById(id) }
  var list = $('flist'), tag = $('ftag'), where = $('fwhere'), pathEl = $('fpath'), note = $('fnote'), up = $('fup'), filt = $('ffind'), places = $('froots');
  var S = { live: null, dir: null, busy: false, shown: false };

  // ---- SAMPLE DATA · what the panel shows when Jarvis isn't running. Days are how long ago it changed.
  var SAMPLE = {
    'Home': [['Documents', 1], ['Downloads', 1], ['Pictures', 1], ['Music', 1], ['Projects', 1], ['todo.txt', 0, 1200, 0]],
    'Home/Documents': [['Taxes 2026', 1], ['CV.pdf', 0, 184000, 3], ['Notes.docx', 0, 42000, 1], ['Budget.xlsx', 0, 61000, 6]],
    'Home/Downloads': [['earth-night.jpg', 0, 2400000, 0], ['invoice-1042.pdf', 0, 96000, 2], ['setup.zip', 0, 18300000, 9]],
    'Home/Pictures': [['Holiday', 1], ['desk.png', 0, 820000, 4]],
    'Home/Music': [['playlist.m3u', 0, 900, 12]],
    'Home/Projects': [['J.A.R.V.I.S', 1], ['ideas.md', 0, 3100, 1]],
    'Home/Documents/Taxes 2026': [], 'Home/Pictures/Holiday': [], 'Home/Projects/J.A.R.V.I.S': [['README.md', 0, 22000, 0]]
  };
  function sample(path) {
    path = path || 'Home'; var l = SAMPLE[path] || [], now = Date.now() / 1e3;
    return { path: path, name: path.split('/').pop(), parent: path === 'Home' ? null : path.replace(/\/[^/]+$/, ''), roots: [{ name: 'Home', path: 'Home' }],
      items: l.map(function (x) { return { name: x[0], dir: !!x[1], size: x[2] || 0, modified: now - (x[3] || 0) * 86400 } }), more: 0 }
  }

  function base() { var u = J().url ? J().url() : CFG.apiUrl || ''; return /chat\/?$/.test(u) && location.protocol !== 'file:' ? u.replace(/chat\/?$/, 'files') : '' }
  function headers() { var h = {}; if (CFG.apiToken) h['Authorization'] = 'Bearer ' + CFG.apiToken; return h }
  function ask(path, open) {
    var b = base(); if (!b) return Promise.reject(new Error('none'));
    return fetch(b + (open ? '/open' : '') + '?path=' + encodeURIComponent(path || ''), { headers: headers(), cache: 'no-store' }).then(function (r) {
      if (r.ok) return open ? r.blob() : r.json();
      return r.json().catch(function () { return {} }).then(function (d) { var e = new Error(d.error || (r.status === 404 ? 'old' : 'HTTP ' + r.status)); e.status = r.status; e.said = !!d.error; throw e })
    })
  }

  function size(n) { return n < 1e3 ? n + ' B' : n < 1e6 ? Math.round(n / 1e3) + ' KB' : n < 1e9 ? (n / 1e6).toFixed(1) + ' MB' : (n / 1e9).toFixed(1) + ' GB' }
  function when(t) {
    var d = new Date(t * 1e3), ago = (Date.now() - d) / 864e5;
    if (ago < 1 && d.getDate() === new Date().getDate()) return d.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
    return d.toLocaleDateString([], ago < 300 ? { day: 'numeric', month: 'short' } : { day: 'numeric', month: 'short', year: 'numeric' })
  }
  function kind(name) { var m = /\.(\w{1,4})$/.exec(name); return m ? m[1].toUpperCase() : 'FILE' }
  var ICON_DIR = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M3 6.5h6l2 2.5h10v9.5H3z"/></svg>';
  function button(label, title, fn) { var b = document.createElement('button'); b.type = 'button'; b.className = 'fact'; b.textContent = label; b.title = title; b.setAttribute('aria-label', title); b.addEventListener('click', function (e) { e.stopPropagation(); fn(b) }); return b }

  function say(t) { note.textContent = t || ''; note.hidden = !t }
  function draw() {
    var d = S.dir; if (!d) return; var q = filt.value.trim().toLowerCase(); list.textContent = '';
    where.textContent = d.name || 'Folders'; pathEl.textContent = ''; var bd = document.createElement('bdi'); bd.textContent = d.path; pathEl.appendChild(bd); pathEl.title = d.path; up.disabled = !d.parent;
    places.textContent = ''; d.roots.forEach(function (r) { var b = document.createElement('button'); b.type = 'button'; b.className = 'froot' + (d.path === r.path || d.path.indexOf(join(r.path, '')) === 0 ? ' on' : ''); b.textContent = r.name; b.title = r.path; b.addEventListener('click', function () { go(r.path) }); places.appendChild(b) });
    places.hidden = d.roots.length < 2;
    var shown = d.items.filter(function (i) { return !q || i.name.toLowerCase().indexOf(q) >= 0 });
    shown.forEach(function (i) {
      var li = document.createElement('li'), row = document.createElement('div'), ic = document.createElement('i'), nm = document.createElement('b'), meta = document.createElement('small');
      li.className = 'fi' + (i.dir ? ' dir' : ''); row.className = 'frow'; nm.textContent = i.name; nm.title = i.name;
      if (i.dir) { ic.innerHTML = ICON_DIR; meta.textContent = when(i.modified) } else { ic.textContent = kind(i.name); meta.textContent = size(i.size) + ' · ' + when(i.modified) }
      ic.setAttribute('aria-hidden', 'true'); var txt = document.createElement('span'); txt.appendChild(nm); txt.appendChild(meta); row.appendChild(ic); row.appendChild(txt);
      var full = join(d.path, i.name);
      if (i.dir) { var b = document.createElement('button'); b.type = 'button'; b.className = 'fopen'; b.setAttribute('aria-label', 'Open folder ' + i.name); b.addEventListener('click', function () { go(full) }); b.appendChild(row); li.appendChild(b) }
      else { li.appendChild(row); li.appendChild(button('Open', 'Open ' + i.name, function () { openFile(full, i) })); li.appendChild(button('Ask', 'Show ' + i.name + ' to Jarvis', function (b) { show(full, i, b) })) }
      list.appendChild(li)
    });
    var empty = !d.items.length ? 'This folder is empty.' : !shown.length ? 'Nothing here is called that.' : d.more ? 'Only the first ' + d.items.length + ' are shown. Filter or ask Jarvis to find one.' : '';
    if (empty || !S.live) say(empty || (S.live === false ? S.why : ''));
    else say('');
  }
  function sep(p) { return p.indexOf('\\') >= 0 && p.indexOf('/') < 0 ? '\\' : '/' }
  function join(dir, name) { var s = sep(dir); return dir.slice(-1) === s ? dir + name : dir + s + name }

  function why(e) {
    if (e.message === 'none') return 'Sample folders. Start Jarvis with python webserver.py to see your own.';
    if (e.message === 'old') return 'Sample folders. This Jarvis was started before he could show files: stop him with Ctrl+C and start him again.';
    if (e.said) return e.message;
    return 'Sample folders. I can\u2019t reach Jarvis right now.'
  }
  function go(path) {
    if (S.live === false) { S.dir = sample(path); filt.value = ''; draw(); return Promise.resolve() }
    S.busy = true; list.setAttribute('aria-busy', 'true');
    return ask(path).then(function (d) { S.live = true; S.dir = d; tag.textContent = 'Live'; filt.value = ''; draw() }, function (e) {
      if (S.live && e.said && e.status !== 403) { say(e.message); return }   // a folder that went away: stay where you are
      S.live = false; S.why = why(e); tag.textContent = 'Sample'; S.dir = sample(); filt.value = ''; draw()
    }).then(function () { S.busy = false; list.removeAttribute('aria-busy') })
  }
  function first() { S.shown = true; if (S.live === false) S.live = null; var f = J().find ? J().find() : null; (f && f.then ? f : Promise.resolve()).then(function () { return go('') }) }

  // A file opens in a tab of its own when the browser can show it safely (a picture, a PDF, text, a recording); anything else is downloaded
  var SAFE = /^(image\/(png|jpeg|gif|webp)|application\/pdf|text\/plain|audio\/|video\/)/;
  function openFile(path, i) {
    if (!S.live) { say(i.name + ' is a sample file. Start Jarvis to open your own.'); return }
    var w = window.open('', '_blank');   // now, while it still counts as your click
    ask(path, true).then(function (blob) {
      var url = URL.createObjectURL(blob);
      if (SAFE.test(blob.type) && w) w.location.href = url;
      else { if (w) w.close(); var a = document.createElement('a'); a.href = url; a.download = i.name; document.body.appendChild(a); a.click(); a.remove() }
      setTimeout(function () { URL.revokeObjectURL(url) }, 60000)
    }, function (e) { if (w) w.close(); say(e.said ? e.message : 'I couldn\u2019t open ' + i.name + '.') })
  }
  function show(path, i, b) {
    if (!S.live) { say(i.name + ' is a sample file. Start Jarvis to show him your own.'); return }
    if (!J().attach) return; b.disabled = true;
    ask(path, true).then(function (blob) { J().attach(new File([blob], i.name, { type: blob.type === 'application/octet-stream' ? '' : blob.type.split(';')[0] })); say(i.name + ' is waiting above the input. Ask Jarvis about it.') },
      function (e) { say(e.said ? e.message : 'I couldn\u2019t get ' + i.name + '.') }).then(function () { b.disabled = false })
  }

  up.addEventListener('click', function () { if (S.dir && S.dir.parent) go(S.dir.parent) });
  filt.addEventListener('input', draw);
  filt.addEventListener('keydown', function (e) { if (e.key === 'Enter' && filt.value.trim() && J().ask && S.live) { J().ask('Find the file ' + filt.value.trim()); filt.value = ''; draw() } });   // not here? Jarvis looks everywhere
  // Still no Jarvis? Look again each time it opens
  new MutationObserver(function () { if (mod.classList.contains('on') && (!S.shown || S.live === false)) first() }).observe(mod, { attributes: true, attributeFilter: ['class'] });
  window.FOLDERS = { go: go, state: function () { return { live: S.live, path: S.dir && S.dir.path, items: S.dir ? S.dir.items.length : 0, shown: list.children.length } } };
})();
