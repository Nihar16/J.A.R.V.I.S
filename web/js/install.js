// ---- INSTALL AS AN APP --------------------------------------------------------
// Control > App: puts Jarvis in his own window with his own icon on Windows, macOS and Linux.
// Chrome and Edge offer an install prompt, which the Install button opens. Where the browser
// doesn't (Safari, Firefox, or an address that isn't localhost or https), the note says what to do.
// sw.js is registered here too: it shows offline.html when the app opens and Jarvis isn't running.
(function () {
  var btn = document.getElementById('inst'), note = document.getElementById('instnote'), offer = null;
  if ('serviceWorker' in navigator && window.isSecureContext) navigator.serviceWorker.register('sw.js').catch(function () { });
  if (!btn || !note) return;

  var ua = navigator.userAgent, os = /Windows/.test(ua) ? 'win' : /Mac OS X|Macintosh/.test(ua) ? 'mac' : /Linux|CrOS/.test(ua) ? 'linux' : '';
  var edge = /Edg\//.test(ua), chromium = !!window.chrome || /Chrome\/|Chromium\/|Edg\//.test(ua);
  var safari = !chromium && /Safari\//.test(ua) && /Apple/.test(navigator.vendor || ''), firefox = /Firefox\//.test(ua);
  var where = os === 'win' ? 'the Start menu and the taskbar' : os === 'mac' ? 'Launchpad and the Dock' : 'your app menu';

  function app() { return matchMedia('(display-mode: standalone)').matches || matchMedia('(display-mode: window-controls-overlay)').matches || navigator.standalone === true }
  function show(text, canInstall) { note.textContent = text; btn.hidden = !canInstall }
  function explain() {
    if (app()) return show('Jarvis is running as an app. Find him in ' + where + '.', false);
    if (offer) return show('Gives Jarvis his own window and icon in ' + where + '.', true);
    if (!window.isSecureContext) return show('Installing needs Jarvis at a localhost or https:// address. Open http://localhost:8000 on the computer running him, or see "Install it as an app" in web/README.md.', false);
    if (safari) return show(os === 'mac' ? 'In Safari, choose File > Add to Dock. Jarvis then opens from the Dock and Launchpad.' : 'In Safari, use the Share button > Add to Home Screen.', false);
    if (firefox) return show("Firefox can't install sites as apps. Open this page in Chrome or Edge and press Install here.", false);
    if (edge) return show('Use the app icon at the right of the address bar, or ... > Apps > Install this site as an app.', false);
    if (chromium) return show('Use the install icon at the right of the address bar, or ⋮ > Cast, save and share > Install page as app. If it isn\'t there, Jarvis is already installed: open him from ' + where + '.', false);
    show('Open this page in Chrome or Edge to install Jarvis as an app.', false);
  }

  window.addEventListener('beforeinstallprompt', function (e) { e.preventDefault(); offer = e; explain() });
  window.addEventListener('appinstalled', function () { offer = null; show('Installed. Open Jarvis from ' + where + '.', false) });
  btn.addEventListener('click', function () {
    if (!offer) return explain();
    var o = offer; offer = null; o.prompt();
    (o.userChoice || Promise.resolve({})).then(function (c) { if (c.outcome !== 'accepted') { offer = null; explain() } });
  });
  matchMedia('(display-mode: standalone)').addEventListener && matchMedia('(display-mode: standalone)').addEventListener('change', explain);
  explain();
})();
