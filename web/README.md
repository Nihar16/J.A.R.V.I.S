# J.A.R.V.I.S web dashboard

A static web dashboard for Jarvis: plain HTML, CSS and JavaScript with no build step, no frameworks and nothing loaded from the internet. It runs on any web server, including a container on your Proxmox lab.

## Files

| File | What it holds |
|---|---|
| `index.html` | The page layout. Each panel has a `<!-- SAMPLE DATA · ... -->` comment above it saying what to replace. |
| `css/style.css` | All styles. Colours are in `:root` at the top. |
| `js/app.js` | All behaviour: clock, schedule countdown, chat, voice, approvals, switches, emergency stop. |
| `js/config.js` | Your settings. Set `apiUrl` to connect the chat to your bot. |
| `js/data.js` | The world map (every country) and a built-in headline snapshot used until live news arrives. |
| `data/feeds.json` | One local news outlet per country. Edit this to add or change countries. |
| `agents/news_worker.py` | Fetches each country's feed and writes `data/news.json`. |
| `agents/stats_agent.py` | Writes CPU, RAM, storage, network and GPU usage to `data/stats.json` every 3 seconds. |
| `manifest.json`, `icon.svg` | Let phones and desktops install the page like an app. |
| `Dockerfile`, `nginx.conf`, `docker-compose.yml` | Container setup. |

## Run it on your computer

From the repository's main folder (one level up), with your virtual environment active:

```
python webserver.py
```

Then open http://localhost:8000. `webserver.py` serves this folder and answers the chat with Jarvis's brain. See the main README's "Web dashboard" section for using it from other devices.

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
sudo cp -r index.html manifest.json icon.svg css js data /var/www/jarvis/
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

If `JARVIS_WEB_TOKEN` is set, put the same value in `apiToken`; the page sends it as `Authorization: Bearer <token>`. Anyone who can load the page can read it, so only use it on a private network.

Approvals, the system scan, emergency stop and take control are still demo actions. In `js/app.js`, search for `(Demo)` to find each one.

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
- Spoken replies use the browser's own text-to-speech. Pick the voice in the Control panel; a British male voice is chosen by default when one is installed (on Windows, Settings > Time & language > Speech lets you add English (UK) voices).
- **Piper voice (default in Docker):** the `tts` container runs Piper, an offline text-to-speech engine, with a British male voice (`en_GB-alan-medium`). The first start downloads the voice (about 60 MB) into `voices/`; after that it needs no internet. In the Control panel the voice menu shows **Piper · en_GB-alan-medium (your server)** at the top and uses it by default. If the voice server is down, the page falls back to the browser voice.
- To try the other British male voice, set `PIPER_VOICE=en_GB-northern_english_male-medium` in `docker-compose.yml` and run `docker compose up -d`.
- Without Docker: `pip install piper-tts`, then `python3 agents/tts_server.py` (port 5000), and set `ttsUrl: "http://localhost:5000"` in `js/config.js`.
- With Piper, the waveform follows the actual audio Jarvis is speaking.

## Install it as an app

Once it is served over `https://` (or `localhost`), Chrome and Edge show an install icon in the address bar. On a phone, use **Add to Home Screen**. It then opens in its own window like an app.

## Editing panels

- **Schedule:** each row's `data-h` is the hour (6.5 means 06:30). The next-run countdown is worked out from these.
- **Approvals:** each `<div class="ap">` is one item. The `<b>` name must match a roster status `id="rs-NAME"` so approving updates the roster. Add `class="h"` to the risk tag for high risk; auto-approve leaves those for you.
- **World news:** comes from `data/news.json` when the news container runs, otherwise from the snapshot in `js/data.js`.
- **Palette:** Ember is the default. Colour sets are in the `P` object at the top of `js/app.js`, and the page remembers the last one picked in each browser. To change the default, edit the `--a`, `--a2` and `--dim` values in `:root` at the top of `css/style.css` and the `ember` fallbacks in `pal()`.
