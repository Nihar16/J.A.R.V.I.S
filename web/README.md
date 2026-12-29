# J.A.R.V.I.S web dashboard

A static web dashboard for Jarvis: plain HTML, CSS and JavaScript with no build step, no frameworks and nothing loaded from the internet (except the hand tracker, see "Hand control"). It runs on any web server, including a container on your Proxmox lab.

## Files

| File | What it holds |
|---|---|
| `index.html` | The page layout. Each panel has a `<!-- SAMPLE DATA · ... -->` comment above it saying what to replace. |
| `css/style.css` | All styles. Colours are in `:root` at the top. |
| `js/scene.js` | The network: the sparkling brain (or the humanoid, see "Form" below) in the middle (its neurons fire all the time, faster while Jarvis thinks or hears you; its colour is the Core colour until Jarvis's state calls for another, see "Brain colours" below), the regions, the orbits and the camera. Plain WebGL2, no libraries. |
| `js/app.js` | All behaviour: panels, clock, schedule countdown, chat, files, voice, approvals, switches, emergency stop, boot screen. |
| `js/hands.js` | Hand control: the webcam behind the network and pinch gestures as a pointer. See "Hand control" below. |
| `get_hands.py` | Downloads the hand tracker into `js/hands/` (not in Git), so hand control works offline. |
| `js/config.js` | Your settings. Set `apiUrl` to connect the chat to your bot. |
| `js/data.js` | The world map (every country) and a built-in headline snapshot used until live news arrives. |
| `data/feeds.json` | One local news outlet per country. Edit this to add or change countries. |
| `agents/news_worker.py` | Fetches each country's feed and writes `data/news.json`. |
| `agents/stats_agent.py` | Writes CPU, RAM, storage, network and GPU usage to `data/stats.json` every 3 seconds. |
| `fonts/` | Departure Mono (labels) and Lexend (text), both under the SIL Open Font License. |
| `manifest.json`, `icon.svg`, `icons/`, `js/install.js`, `sw.js`, `offline.html` | Install the dashboard as an app on Windows, macOS and Linux (see below). |
| `Dockerfile`, `nginx.conf`, `docker-compose.yml` | Container setup. |

## Run it on your computer

From the repository's main folder (one level up), with your virtual environment active:

```
python webserver.py
```

It opens http://localhost:8000. `webserver.py` serves this folder and answers the chat with Jarvis's brain. See the main README's "Web dashboard" section for using it from other devices.

VS Code's Live Server only shows files, so it can't answer the chat, and it reloads the page whenever something in the folder changes. If you use it while you edit the page, run `python webserver.py` next to it: the page finds Jarvis on port 8000 of the same computer.

To look at the page without a brain, run `python3 -m http.server 8080` in this folder instead and set `apiUrl: ""` in `js/config.js` for demo replies.

For live news and real system stats, run the two agents in two more terminals from this folder (Linux):

```
python3 agents/news_worker.py --feeds data/feeds.json --out data/news.json --every 30
python3 agents/stats_agent.py --out data/stats.json --every 3
```

Without them the page shows the built-in headline snapshot and moving demo stats.

## Run it on your Proxmox lab with Docker

On a VM or LXC with Docker installed, clone the repository and start Jarvis's brain from the main folder so the containers can reach it:

```
python webserver.py --host 0.0.0.0
```

Then, in this folder:

```
docker compose up -d --build
```

The page is then at `http://<server-ip>:8080`. This starts four containers:

- **web:** nginx serving the dashboard, and forwarding the chat (`/api/`) to `webserver.py` on port 8000 of the same server.
- **news:** refreshes headlines from every outlet in `data/feeds.json` every 30 minutes (`docker logs jarvis-news` lists any feed that failed).
- **tts:** Jarvis's Piper voice.
- **stats:** reports the host's CPU, RAM, root disk and network every 3 seconds.

`js/config.js` and `data/` are mounted from the host, so you can edit them and reload the page without rebuilding.

To change the port, edit `"8080:80"` in `docker-compose.yml`.

## Run it with plain nginx (no Docker)

```
sudo mkdir -p /var/www/jarvis
sudo cp -r index.html offline.html sw.js manifest.json icon.svg icons css js fonts data /var/www/jarvis/
sudo cp nginx.conf /etc/nginx/sites-available/jarvis
```

Change `root` in that file to `/var/www/jarvis`, then:

```
sudo ln -s /etc/nginx/sites-available/jarvis /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
```

## How the chat reaches Jarvis

`js/config.js` sets `apiUrl: "api/chat"`, which is `webserver.py`'s chat address. The page sends:

```
POST api/chat
Content-Type: application/json
{"text": "what the user typed or said"}
```

and gets back:

```
{"reply": "Jarvis's answer"}
```

With `Accept: application/x-ndjson`, which the page sends, `webserver.py` answers line by line instead: one line the moment Jarvis starts using a tool, and the reply at the end. That's what lights up the regions while he works.

```
{"tool": "list_events"}
{"reply": "Jarvis's answer"}
```

Files go along in the same message, up to 10 of them and 20 MB together (`attachments.py` has the limits). Their contents are in Base64, and photos are made smaller in the browser first. `text` may be empty if there are files.

```
{"text": "Is this trip within my budget?", "files": [{"name": "trip.docx", "data": "UEsDBBQ..."}]}
```

`GET api/health` says whether Jarvis is there and how many bytes of files he takes: `{"ok": true, "brain": "claude", "model": "...", "files": 20000000, "notices": true}`. The page asks for it every minute, and every 5 seconds while he's away.

Reminders and timers come through `GET api/notices?shown=<id>`. The answer waits until there is something to say, or 25 seconds, and then the page asks again. `shown` is the id of the last one the page has shown:

```
{"notices": [{"id": 1766512920000, "text": "Reminder: take the pizza out"}]}
```

Your own backend can send either kind of answer, and doesn't need a health page. To take files, it has to read `files`. To say something by itself, it needs `"notices": true` in its health page.

If `JARVIS_WEB_TOKEN` is set, put the same value in `apiToken`; the page sends it as `Authorization: Bearer <token>`. Anyone who can load the page can read it, so only use it on a private network.

Approvals, the system scan, emergency stop and take control are still demo actions. In `js/app.js`, search for `(Demo)` to find each one.

## The network

- **Regions** are the `<button class="node">` labels in `index.html`. Each has its panel (`data-open`) and its colour (`--c`, written as `#rrggbb`).
- **Where a region floats** is `PLACE` at the top of `js/scene.js`: its angle, distance and depth.
- **What lights it up** is `REGION_TOOLS` at the top of `js/app.js`: the names of Jarvis's tools for each region. When you add a tool to Jarvis, add its name there. The tests remind you if you forget.
- **The pink satellites** are the things waiting for your OK, one for each.
- **Slow computers** get a simpler picture by themselves: when frames take too long, the page first draws fewer pixels, then drops the glow. A browser without WebGL2 gets a flat version of the same network.
- **Made for OLED screens:** a pixel is either off or it is light. Boxes are filled with `--box` (`#000`), glows end in real black, and there are no greys: tint with a colour instead. On a screen with wide colour (P3), the page reads the same colour numbers on that wider scale by itself, so you write each colour once.
- **Less movement:** the page follows your system's "reduce motion" setting. "Reduce transparency" and "more contrast" used to make the boxes solid black; now they always are.

## World news

- Every country on the map can be hovered. Countries with headlines are brighter and have a marker. Hovering a headline highlights its country.
- `data/feeds.json` lists one local outlet per country (60 to start, 21 of them confirmed readable on Dec 20, 2026). Add a country with a line like `"KE": {"source": "Nation", "url": "https://.../rss.xml"}` using its 2-letter code. Any RSS or Atom feed works.
- Feeds marked `"checked": true` were confirmed readable on Dec 20, 2026. The rest are well-known outlets that were not tested, so check `docker logs jarvis-news` after the first run and swap any that fail.
- Headlines appear in the outlet's own language. Choose an English-language local outlet if you prefer English.
- Clicking a headline opens the article on the outlet's site.

## System resources

- In Docker, the stats container uses host networking and reads the host's root disk through a read-only mount, so the numbers are the host's.
- To track a different disk, change `--disk /host` to `--disk /host/path/on/that/disk`.
- GPU usage needs an NVIDIA card and `nvidia-smi`. The Alpine container does not include it, so for GPU numbers run `stats_agent.py` directly on the host (or a VM with the GPU passed through) instead of the stats container. Without a GPU the panel shows "no GPU found".
- The network bar is scaled to 100 Mb/s. Change `NET_MAX_MBPS` in `js/app.js` to match your connection.

## Voice

- The mic uses the browser's built-in speech recognition (Chrome or Edge). In those browsers the audio goes to the browser maker's speech service, so voice input isn't fully local. Typed chat stays on your network.
- The mic only works when the page is served over `https://` or from `localhost`. On your LAN, put it behind a reverse proxy with a certificate (for example Caddy or nginx Proxy Manager) if you want voice from other devices.
- Spoken replies use the browser's own text-to-speech. Pick the voice in the Control panel (top right); a British male voice is chosen by default when one is installed (on Windows, Settings > Time & language > Speech lets you add English (UK) voices).
- **Piper voice (default in Docker):** the `tts` container runs Piper, an offline text-to-speech engine, with a British male voice (`en_GB-alan-medium`). The first start downloads the voice (about 60 MB) into `voices/`; after that it needs no internet. There, the voice menu shows **Piper · en_GB-alan-medium (your server)** at the top and uses it by default. If the voice server is down, the page falls back to the browser voice.
- To try the other British male voice, set `PIPER_VOICE=en_GB-northern_english_male-medium` in `docker-compose.yml` and run `docker compose up -d`.
- Without Docker: `pip install piper-tts`, then `python3 agents/tts_server.py` (port 5000), and set `ttsUrl: "http://localhost:5000"` in `js/config.js`.
- With Piper, the waveform follows the actual audio Jarvis is speaking.

## Hand control

The hand button next to the microphone turns on the webcam and shows the room, mirrored, behind the network. Google's MediaPipe hand tracker runs in the browser and follows one hand; the video never leaves the computer.

| Gesture | What it does |
|---|---|
| Point | A ring follows the spot between your thumb and index finger; what's under it is outlined |
| Quick pinch | Presses what's under the ring, like a click (under 1.2 s, without moving). A button within 30 px of the ring counts |
| Hold the ring on a button | It fills up and presses it after about a second, no pinch needed |
| Pinch and move | Scrolls the text in a panel. Panels themselves never move |
| Open your fingers | Lets go |

- Like the mic, the camera only works on `localhost` or `https://`. Over plain `http://` from another device, the button says so.
- The tracker (about 22 MB of code and model) comes from jsDelivr, gstatic.com and storage.googleapis.com the first time, and the browser keeps a copy. To keep it on your own server instead, run `python web/get_hands.py` once from the main folder: it saves the files to `js/hands/`, which the page uses whenever it's there (Docker copies it into the image with `js/`).
- It works best with your hand 40 cm to 1.5 m from the camera, in good light. The middle of the camera picture covers the whole screen, so you don't have to stretch to reach the edges. `REACH`, `PINCH_ON`, `PINCH_OFF`, `DWELL_MS` and `NEAR` at the top of `js/hands.js` tune it. A pinch has to show in two camera pictures in a row, and a press lands where the ring was just before your fingers closed, so closing them doesn't knock it off the button.
- While it's on, the network holds still (`NET.pin` in `js/scene.js`): no slow sway, no turning by drag, and opening a region doesn't swing it round. Turning hand control off lets it move again.
- Pinches become ordinary pointer events, so anything that works with a mouse works with your hand.

## Install it as an app

Jarvis installs like an app on Windows, macOS and Linux: his own window with no address bar, his own icon, and a place in the Start menu, Launchpad or your app menu. Nothing extra to download; the browser does it.

1. Start Jarvis: `python webserver.py` (it opens http://localhost:8000).
2. Open **Control** (top right) and press **Install Jarvis** under **App**. The note there says what to do if your browser has no button:
   - **Chrome or Edge** (Windows, macOS, Linux): the install icon at the right of the address bar does the same. Chrome: ⋮ > Cast, save and share > Install page as app. Edge: ... > Apps > Install this site as an app.
   - **Safari on a Mac** (Safari 17 or newer, which comes with macOS 14 Sonoma): the button is called **Add to Dock** and shows the steps, because a page can't open Safari's own menu: choose File > Add to Dock in the menu bar (or the Share button > Add to Dock), then Add. Jarvis opens from the Dock, Launchpad and Spotlight in his own window, and keeps his own cookies and settings, separate from Safari. Older Safari can't do this, so update macOS or use Chrome or Edge.
   - **Firefox** can't install sites as apps; use Chrome or Edge for this.
3. Open Jarvis from the Start menu or taskbar (Windows), Launchpad or the Dock (macOS), or your app menu (Linux). Right-click his icon to pin him.

Good to know:
- The app is a window onto `webserver.py`, so Jarvis has to be running. If he isn't, the window says how to start him and opens the dashboard by itself once he's back (`sw.js` and `offline.html`).
- Opening the app again brings the window you already have to the front instead of opening a second one.
- Installing needs a `localhost` or `https://` address. On the computer running Jarvis, `localhost` is all you need. To install it on another computer, give Jarvis an `https://` address first, for example with a reverse proxy (Caddy, nginx Proxy Manager) or Tailscale.
- The app takes updates by itself: every file still comes from Jarvis each time, so it never shows an old dashboard.
- To remove it: in the app window, ⋮ or ... > Uninstall. A Safari app is in your Applications folder: drag it to the Bin.
- In a Safari app, the mic and camera ask for permission once more the first time, as it counts as a new app.
- Icons are in `icons/` (made from `icon.svg`; `maskable-512.png` keeps a margin so round and squircle masks don't cut it, and `apple-touch-icon.png` is the one Safari uses).

## Editing panels

- **Schedule:** each row's `data-h` is the hour (6.5 means 06:30). The next-run countdown is worked out from these.
- **Approvals:** each `<div class="ap">` is one item. The `<b>` name must match a roster status `id="rs-NAME"` so approving updates the roster. Add `class="h"` to the risk tag for high risk; auto-approve leaves those for you.
- **World news:** comes from `data/news.json` when the news container runs, otherwise from the snapshot in `js/data.js`.
- **Brain colours:** the brain takes the Core colour you pick. It turns red while the emergency stop is on, when a request fails or when Jarvis's reply talks about danger (panic, emergency, alarm, fire, leak and so on), amber for a warning (careful, unlocked, low battery, can't), and green when all is well (done, all clear, safe, locked). It turns violet while he thinks and pale cyan while he listens, then fades back. The words are in `FEELS` in `js/app.js` and the colours in `FEEL` in `js/scene.js`; other code can call `NET.feel('danger'|'warn'|'good'|'think'|'listen', seconds)`.
- **Form:** in Control > Look and sound, Form switches the middle between the brain and a humanoid: a faceless man seen from the chest up, drawn in flowing lines of light. He takes the same Core colour and changes colour with Jarvis's mood just like the brain, and neurons fire over him too. The choice is remembered in the browser; other code can call `NET.form('brain'|'man')`. His shape is the distance field in `buildMan()` in `js/scene.js`.
- **Core colour:** Ember is the default. Colour sets are in the `P` object at the top of `js/app.js`: the core, its hot middle and its last glow before the dark. The page remembers the last one picked in each browser. To change the default, edit the `--a`, `--a2` and `--dim` values in `:root` at the top of `css/style.css` and the `ember` fallbacks in `pal()`.
- **Quick questions:** each `<button class="ask">` in a panel sends its `data-cmd` to Jarvis, or puts its `data-fill` in the text box for you to finish.
