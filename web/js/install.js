// ---- INSTALL AS AN APP --------------------------------------------------------
// Control > App: puts Jarvis in his own window with his own icon on Windows, macOS and Linux.
// Chrome and Edge offer an install prompt, which the Install button opens. Safari on a Mac installs
// with File > Add to Dock, which a page can't open itself, so there the button shows those steps.
// Where neither works (Firefox, or Chrome and Edge away from localhost or https), the note says what to do.
// sw.js is registered here too: it shows offline.html when the app opens and Jarvis isn't running.
(function () {
  var btn = document.getElementById('inst'), note = document.getElementById('instnote'), offer = null;
  if ('serviceWorker' in navigator && window.isSecureContext) navigator.serviceWorker.register('sw.js').catch(function () { });
  if (!btn || !note) return;

  var ua = navigator.userAgent, os = /Windows/.test(ua) ? 'win' : /Mac OS X|Macintosh/.test(ua) ? 'mac' : /Linux|CrOS/.test(ua) ? 'linux' : '';
  var edge = /Edg\//.test(ua), chromium = !!window.chrome || /Chrome\/|Chromium\/|Edg\//.test(ua);
  var safari = !chromium && /Safari\//.test(ua) && /Apple/.test(navigator.vendor || ''), firefox = /Firefox\//.test(ua);
  var safariVersion = safari ? +((ua.match(/Version\/(\d+)/) || [])[1] || 0) : 0, touch = navigator.maxTouchPoints > 1;  // an iPad also says Macintosh
  var where = os === 'win' ? 'the Start menu and the taskbar' : os === 'mac' ? 'Launchpad and the Dock' : 'your app menu';

  function app() { return matchMedia('(display-mode: standalone)').matches || matchMedia('(display-mode: window-controls-overlay)').matches || navigator.standalone === true }
  function show(text, canInstall, label) { note.textContent = text; btn.hidden = !canInstall; btn.parentNode.style.display = canInstall ? '' : 'none'; btn.textContent = label || 'Install Jarvis' }
  function safariSteps() {
    if (touch) return 'In Safari, tap the Share button, then Add to Home Screen.';
    if (safariVersion && safariVersion < 17) return 'Safari ' + safariVersion + " can't add sites to the Dock. Update macOS to Sonoma (14) or newer for Safari 17, or use Chrome or Edge.";
    return 'In the menu bar at the top of the screen, choose File > Add to Dock (or press the Share button in the toolbar > Add to Dock), then Add. Jarvis gets his own window and opens from the Dock, Launchpad and Spotlight.';
  }
  function explain(asked) {
    if (app()) return show('Jarvis is running as an app. Find him in ' + where + '.', false);
    if (offer) return show('Gives Jarvis his own window and icon in ' + where + '.', true);
    if (safari && !touch && safariVersion && safariVersion < 17) return show(safariSteps(), false);
    if (safari) return show(asked ? safariSteps() : 'Gives Jarvis his own window and icon in ' + (touch ? 'your Home Screen' : 'the Dock and Launchpad') + '.', !asked, touch ? 'Add to Home Screen' : 'Add to Dock');
    if (!window.isSecureContext) return show('Installing needs Jarvis at a localhost or https:// address. Open http://localhost:8000 on the computer running him, or see "Install it as an app" in web/README.md.', false);
    if (firefox) return show("Firefox can't install sites as apps. Open this page in Chrome or Edge and press Install here.", false);
    if (edge) return show('Use the app icon at the right of the address bar, or ... > Apps > Install this site as an app.', false);
    if (chromium) return show('Use the install icon at the right of the address bar, or ⋮ > Cast, save and share > Install page as app. If it isn\'t there, Jarvis is already installed: open him from ' + where + '.', false);
    show('Open this page in Chrome or Edge to install Jarvis as an app.', false);
  }

  window.addEventListener('beforeinstallprompt', function (e) { e.preventDefault(); offer = e; explain() });
  window.addEventListener('appinstalled', function () { offer = null; show('Installed. Open Jarvis from ' + where + '.', false) });
  btn.addEventListener('click', function () {
    if (!offer) return explain(true);
    var o = offer; offer = null; o.prompt();
    (o.userChoice || Promise.resolve({})).then(function (c) { if (c.outcome !== 'accepted') { offer = null; explain() } });
  });
  var mode = matchMedia('(display-mode: standalone)');
  if (mode.addEventListener) mode.addEventListener('change', function () { explain() }); else if (mode.addListener) mode.addListener(function () { explain() });  // Safari before 14
  explain();
})();
