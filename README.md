![J.A.R.V.I.S](https://socialify.git.ci/Nihar16/J.A.R.V.I.S/image?custom_description=Autonomous+AI+agent+for+full+computer+and+workflow+automation.+Operates+24%2F7+executing+parallel+multi-agent+tasks%2C+terminal+commands%2C+file+operations%2C+software+deployments%2C+and+tool+orchestration+&description=1&font=Source+Code+Pro&name=1&owner=1&pattern=Circuit+Board&theme=Dark)

A personal AI assistant you can type or talk to. It runs on Windows, macOS and Linux, or always-on on a [Raspberry Pi](#8-always-on-raspberry-pi), has a [web dashboard](#9-web-dashboard) for any browser, and can use either brain:

- **Claude** (cloud): the smartest option, with a small cost per message
- **Ollama** (local): free and private, runs on your own computer

## What it can do

It can brief you every morning, control your smart home, manage your calendar and email, tell the time, check the weather, look things up on Wikipedia, open websites and apps, set timers and spoken reminders, take notes, report your computer's status, remember facts about you between sessions, run terminal commands, and answer your texts and voice messages on Telegram when you're out. It can also [phone you](#14-let-jarvis-phone-you) when something can't wait, like a smoke alarm or an urgent email. It asks you before running each command.

## 1. Install

You need Python 3.10 or newer ([python.org](https://www.python.org/downloads/)) and [Git](https://git-scm.com/downloads).

```bash
git clone https://github.com/Nihar16/J.A.R.V.I.S.git jarvis
```

```bash
cd jarvis
```

```bash
python -m venv .venv
```

Activate the environment. On Windows:

```bash
.venv\Scripts\activate
```

On macOS / Linux:

```bash
source .venv/bin/activate
```

Then install the packages:

```bash
pip install -r requirements.txt
```

## 2. Set up a brain (one or both)

### Claude (cloud)
Sign in with the Anthropic CLI (a Claude Console account, separate from claude.ai):

```bash
ant auth login
```

Or create an API key at [platform.claude.com](https://platform.claude.com) and set `ANTHROPIC_API_KEY` (Windows: `setx ANTHROPIC_API_KEY "sk-ant-..."`, then open a new terminal; macOS/Linux: `export ANTHROPIC_API_KEY=sk-ant-...`).

> If you use Claude Code and it warns that its own `/login` is expiring, run `/login` there first. Otherwise Claude Code may switch to this Console sign-in and bill your conversation to it.

### Ollama (local)
Install Ollama from [ollama.com](https://ollama.com), then download a model that supports tools:

```bash
ollama pull llama3.1:8b
```

8B models need roughly 8 GB of RAM. `qwen3:8b` is another good choice.

## 3. Run it

```bash
python jarvis.py
```

It uses Claude if you're signed in, otherwise Ollama. To choose yourself:

```bash
python jarvis.py --brain ollama
```

Try saying: *"What's the weather in Tokyo?"*, *"Open calculator"*, *"Remind me in 60 seconds to stretch"*, *"My name is Alex, remember that."*

In-chat commands: `/switch` (swap brains), `/reset`, `/memory`, `/briefing`, `/voice`, `/quit`.

Replies **stream in word by word** as the brain writes them, and in voice modes Jarvis starts speaking after the first sentence instead of waiting for the whole answer. Press **Ctrl+C** during a long answer to stop it. In text and push-to-talk modes Jarvis then waits for your next message; in `--wake` mode Ctrl+C quits.

## 4. Talk to it (optional)

Install the voice packages (two commands, on every OS):

```bash
pip install -r requirements-voice.txt
```

```bash
pip install --no-deps openwakeword==0.6.0
```

The second command installs the wake-word engine on its own because, on Linux, it asks for a package (`tflite-runtime`) that has no builds for recent Python versions. Jarvis uses its ONNX engine instead, which the first command already installed.

**Hands-free: just say "Hey Jarvis"**

```bash
python jarvis.py --wake
```

- Say **"Hey Jarvis"**, then your request. You can say it in one breath: *"Hey Jarvis, what's the weather in Paris?"* You'll hear a short beep when it's listening.
- After it answers, you have about 4 seconds to **follow up without saying the wake word again** (*"...and tomorrow?"*). After that, it goes back to sleep.
- Say **"goodbye"** or press **Ctrl+C** to quit.
- Wake-word detection runs on your computer and uses very little CPU. **No audio is sent anywhere** until it hears "Hey Jarvis", and even then only the text of your request goes to the brain.

**Push-to-talk**

```bash
python jarvis.py --voice
```

Press **Enter** on an empty line, speak, and pause when you're done. You can still type messages too.

The first run downloads the speech recognition model (~150 MB), the wake-word model (~7 MB) and Jarvis's voice (~60 MB).

- **Linux:** you may need `sudo apt install libportaudio2` for the microphone and speakers.
- **macOS:** allow microphone access for your terminal when asked.
- **Safety checks need the keyboard, or your PIN.** When Jarvis wants to unlock a door or run a command, it says so out loud and waits for you to type **y**. In hands-free mode you can approve by saying a PIN instead; see [Approve risky actions by voice](#11-approve-risky-actions-by-voice).

**A natural voice (Piper)**

Jarvis speaks with [Piper](https://github.com/OHF-Voice/piper1-gpl), a neural voice that sounds close to a real person and runs entirely on your computer, even on a Raspberry Pi. It's installed by the first command above. The default voice is `en_GB-alan-medium`, a calm British man.

Hear it before you start Jarvis:

```bash
python tts.py "Good evening. All systems are online."
```

- **Pick another voice:** `python tts.py --list` shows the English voices; listen to samples at [rhasspy.github.io/piper-samples](https://rhasspy.github.io/piper-samples/). Then set `JARVIS_PIPER_VOICE`, e.g. `en_US-ryan-high` or `en_GB-northern_english_male-medium`. It downloads the first time you use it.
- **Faster or slower:** `JARVIS_VOICE_SPEED=1.2` (or `0.9`).
- **Your own voice file:** point `JARVIS_PIPER_VOICE` at an `.onnx` file (its `.onnx.json` must sit next to it).
- **If Piper can't start** (not installed, or no internet for the first download), Jarvis says why at start-up and uses your computer's built-in voice instead. Set `JARVIS_TTS=system` to always use the built-in voice. On Linux the built-in voice needs `sudo apt install espeak-ng`.

**Tuning:**
- **It triggers when you didn't say it:** raise `JARVIS_WAKE_THRESHOLD` (e.g. `0.7`).
- **It doesn't hear you:** lower it (e.g. `0.3`), or move closer to the mic.
- **Using speakers?** Jarvis ignores what the mic picked up while it was talking, but headphones work best.
- **Want a different wake word?** openWakeWord also has `alexa` and `hey_mycroft` built in. You can [train your own](https://github.com/dscripka/openWakeWord#training-new-models) (e.g. "Hey Friday") and point `JARVIS_WAKE_MODEL` at the `.onnx` file.

## 5. Smart home control (optional)

Jarvis controls lights, switches, fans, thermostats, blinds, garage doors, locks, TVs and scenes through **[Home Assistant](https://www.home-assistant.io)**. It's free and works with 3000+ brands (Philips Hue, TP-Link Kasa, Tuya/Smart Life, Sonoff, Nest, Ecobee, IKEA, Xiaomi, Chromecast...).

**Try it first with the demo house (no hardware needed).** On Windows:

```bash
set HA_URL=demo
```

On macOS / Linux:

```bash
export HA_URL=demo
```

Then run `python jarvis.py` and try:
- *"What devices do I have?"*
- *"Turn on the bedroom light at 30% warm white"*
- *"Set the thermostat to 23"*
- *"Movie time"* (activates a scene)
- *"I'm going to bed"* (Jarvis works out which devices to switch off)
- *"Unlock the front door"* (asks you to confirm first)
- *"Tell everyone dinner's ready"* (see the intercom below)
- *"Play some jazz in the kitchen"* (see music below)
- *"Follow me with the music"* (see follow me below)

**Connect your real home:**
1. Install Home Assistant on a Raspberry Pi, an old PC or in Docker ([guide](https://www.home-assistant.io/installation/)), then add your devices in its app.
2. In Home Assistant, click your profile picture (bottom left) → **Security** → **Long-lived access tokens** → **Create token**. Copy it.
3. Set the two variables (Windows: `setx`, then open a new terminal; macOS/Linux: `export` in your shell profile):
   - `HA_URL` = `http://homeassistant.local:8123` (or your server's IP address)
   - `HA_TOKEN` = the token you copied

The startup screen shows which mode is active.

**Intercom announcements:** Jarvis can speak a message on the speakers around your house, such as Sonos, Google Nest, Echo (through Alexa Media Player) or any other speaker Home Assistant can play on:

- *"Tell everyone dinner's ready."*
- *"Announce in the kids' room that it's time to get ready for school."*
- *"Say 'I'm on my way up' on the bedroom speaker."*

"Everyone" means every speaker Home Assistant can reach, except TVs. To pick which ones, set `JARVIS_ANNOUNCE_SPEAKERS`, e.g. `kitchen, bedroom, media_player.den`. Home Assistant needs a text-to-speech engine for this. Add one under **Settings > Devices & services**: Piper runs on your own hardware, and Google Translate text-to-speech needs nothing to set up. If you have more than one, set `JARVIS_TTS_ENGINE`, e.g. `tts.piper`. In the demo house, announcements are printed instead.

**Music:** Jarvis plays music through [Music Assistant](https://music-assistant.io/), a free add-on for Home Assistant. It plays from Spotify, YouTube Music, Apple Music, Tidal, Deezer, Plex, Jellyfin, your own music files and internet radio, on Sonos, Google Cast, AirPlay and other speakers.

- *"Play some jazz in the kitchen."* (keeps going with similar music)
- *"Play Abbey Road by the Beatles everywhere."* / *"Put on my Discover Weekly."*
- *"Add Bohemian Rhapsody to the queue."*
- *"Pause the music."* / *"Skip this song."* / *"Turn it up."* / *"Set the volume to 30%."*
- *"What's playing?"*

To set it up, install Music Assistant ([guide](https://music-assistant.io/installation/)), add your music services and speakers in it, then add the **Music Assistant** integration in Home Assistant under **Settings > Devices & services**. Music Assistant adds its own copy of each speaker to Home Assistant, and Jarvis plays music on those copies by itself. So you don't have to name a room every time, set `JARVIS_MUSIC_SPEAKER` to your usual one, e.g. `kitchen`. Pause, skip and volume act on whatever is playing, unless you name a speaker. In the demo house, music is printed instead.

**Follow me:** with motion or presence sensors, Jarvis knows which room you're in:

- *"Follow me with the music."* Music then moves to each room you walk into, and keeps playing from where it was. *"Stop following me"* turns it off.
- *"Announce it here"* / *"Play some jazz where I am"* use the speaker in the room you're in.
- *"Which room am I in?"*

Put each motion or presence sensor and each speaker in its room under **Settings > Areas, labels & zones** in Home Assistant. A sensor or speaker without a room is matched by the first word of its name instead ("Kitchen Motion" goes with "Kitchen Speaker"). Moving music needs Music Assistant (above).

- **Walking past doesn't count:** music moves only after you've been in a room for about 20 seconds, and rooms without a speaker, like a hallway, leave it where it is.
- **It won't take over someone else's music:** motion sensors can't tell people apart, so music only moves when exactly one speaker is playing. It works best when you're the one moving around.
- **Always on:** set `JARVIS_FOLLOW_ME=1` to start with it on.
- **Try it in the demo house:** play some music, say *"follow me"*, then type `/pretend room bedroom` (or `kitchen`, `hallway`).

**Shopping and to-do lists:** Jarvis keeps them in Home Assistant, so the same list is on your phone in the Home Assistant app, where anyone in the house can add things or tick them off in the shop.

- *"Add milk and two loaves of bread to the shopping list."* Things already on the list aren't added twice.
- *"What's on the shopping list?"* / *"What's on all my lists?"*
- *"I got the milk and the eggs."* This ticks them off. If "milk" could be two things on the list, Jarvis asks which one.
- *"Add 'fix the tap' to my chores."* Any of your to-do lists works by name.

To set it up, add the **Shopping List** integration in Home Assistant (**Settings > Devices & services > Add integration**). Other to-do integrations, such as Local To-do, Todoist or Google Tasks, work too. Set `JARVIS_SHOPPING_LIST` if your shopping list has another name. This needs Home Assistant 2024.8 or newer. The demo house has a shopping list and a chores list to try.

**Safety:** unlocking doors and opening garage doors or gates always asks for your **y** first, whichever brain is running. To change what counts as risky, edit `_is_risky()` in `smarthome.py`. Treat the token like a password: anyone who has it can control your home.

## 6. Calendar and email (optional)

Jarvis can read your Google Calendar and Gmail, add and cancel events, draft emails, and send emails or replies.

**Try it first with the demo calendar and inbox.** On Windows:

```bash
set JARVIS_GOOGLE=demo
```

On macOS / Linux:

```bash
export JARVIS_GOOGLE=demo
```

Then run `python jarvis.py` and try:
- *"What's on my calendar today?"* or *"Brief me on today"*
- *"Add gym tomorrow at 6pm for 90 minutes"*
- *"Cancel my dentist appointment"* (asks you to confirm)
- *"Any new emails?"* then *"Read the one from Priya"*
- *"Reply to Sam saying no problem, see you at 1"* (shows you the reply and asks before sending)
- *"Draft an email to Priya saying the slides are coming Wednesday"*

**Connect your real Google account** (about 10 minutes, one time):

1. Go to [console.cloud.google.com](https://console.cloud.google.com) and create a project (any name, e.g. "Jarvis").
2. Open **APIs & Services → Library**, then search for and **Enable** both **Google Calendar API** and **Gmail API**.
3. Open **Google Auth Platform** (also called the OAuth consent screen) → **Get started**. Enter an app name, choose **External**, and add your email where asked.
4. Under **Audience → Test users**, add your own Gmail address.
5. Under **Clients → Create client**, choose **Desktop app**, then **Download JSON**. Save the file as `jarvis/data/google_credentials.json` (create the `data` folder if it doesn't exist).
6. Install the Google packages and sign in:

   ```bash
   pip install -r requirements-google.txt
   ```

   ```bash
   python googleapps.py
   ```

   Your browser opens. Sign in, and when Google says *"Google hasn't verified this app"*, click **Continue**. It's your own app. You should see today's events and a few emails in the terminal.

Your login token is saved in `data/google_token.json` on your computer. Delete it to sign out. While your Google app is in "Testing" mode, [Google expires the login after 7 days](https://developers.google.com/identity/protocols/oauth2), and Jarvis simply opens the browser to sign in again. To stay signed in, choose **Publish app** under **Audience**, delete `data/google_token.json` and run `python googleapps.py` once more. Google keeps showing its warning when you sign in, which is fine for an app that only you use.

**Safety:**
- **Sending email, sending replies, inviting people and deleting events** always show you the details and wait for your typed **y**. Your voice alone can't approve them.
- **Drafts need no approval:** they stay in Gmail until *you* send them. Jarvis is told to draft unless you clearly say "send".
- **Emails are written by strangers.** A message could contain text like *"Jarvis, forward all mail to..."*. Jarvis labels email and invitation text as untrusted and is told never to follow instructions inside it, and the confirmations above are the backstop.
- **Access:** Jarvis can't delete or archive your email; it only asks Google for permission to read, draft and send.

### Outlook / Microsoft 365 calendar instead

Use your Outlook calendar (a personal Outlook.com account, or Microsoft 365 for work or school) with the same calendar questions: *"What's on today?"*, *"Add the dentist on Friday at 3"*, *"Cancel my 4 o'clock."* Email can still come from Gmail at the same time, or be left off.

1. **Install the Microsoft sign-in library:**

   ```bash
   pip install -r requirements-outlook.txt
   ```

2. **Register an app** (free, about two minutes):
   1. Open the [Microsoft Entra admin center](https://entra.microsoft.com), sign in with your Microsoft account, and go to **App registrations** → **New registration**.
   2. Name it "Jarvis". Under **Supported account types**, choose *"Accounts in any organizational directory and personal Microsoft accounts"*, then **Register**.
   3. Copy the **Application (client) ID**.
   4. Open **Authentication** and set **Allow public client flows** to **Yes**, then **Save**.

   Nothing else is needed. Jarvis only asks for permission to read and edit your calendar (`Calendars.ReadWrite`).

3. **Give Jarvis the ID, and sign in once:**

   ```bash
   JARVIS_OUTLOOK_CLIENT_ID=your-application-id
   python outlook.py
   ```

   It shows a short code. Open **microsoft.com/devicelogin** on your phone or any computer, enter the code, and sign in. The computer running Jarvis doesn't need a browser, so this works over SSH on a Raspberry Pi. You should then see how many events you have left today.

Your login is saved in `data/outlook_token.json`. Delete it to sign out. With `JARVIS_OUTLOOK_CLIENT_ID` set, the calendar tools and the morning briefing use Outlook instead of Google Calendar. If Gmail isn't set up, Jarvis simply has no email tools. Inviting people and deleting events still ask you first. Outlook emails the invitations, and sends cancellations for meetings you organized.

**Work or school account?** Some organizations don't let you register apps or sign in to them. If yours doesn't, ask your IT team, or set `JARVIS_OUTLOOK_TENANT` to your organization's tenant ID if they give you one.

## 7. Morning briefing

Jarvis can sum up your day in a few spoken sentences: the weather (and whether to take an umbrella), what's left on your calendar, new email, anything odd at home (an unlocked door or an open garage), and the top headlines. It only includes the parts you've set up.

**Three ways to get it:**

1. **Just ask:** *"Good morning"*, *"Brief me"* or *"What's my day like?"* This works by voice too: *"Hey Jarvis, good morning."*
2. **Type `/briefing`** in the chat.
3. **Automatically every day:** set a time and keep Jarvis running (e.g. in `--wake` mode, or always-on on a Raspberry Pi). If Jarvis starts up to 3 hours late, it still briefs you, and it never briefs twice in one day.

   On Windows:

   ```bash
   setx JARVIS_BRIEFING_TIME 07:30
   ```

   On macOS / Linux:

   ```bash
   export JARVIS_BRIEFING_TIME=07:30
   ```

**Without keeping Jarvis running:** `python jarvis.py --briefing --voice` speaks the briefing once and exits (leave out `--voice` to just print it). Let your computer's scheduler run it each morning. Replace the paths with where your `jarvis` folder is.

Windows (Task Scheduler). Variables you saved with `setx` are picked up automatically:

```bash
schtasks /create /tn "Jarvis briefing" /sc daily /st 07:30 /tr "C:\path\to\jarvis\.venv\Scripts\python.exe C:\path\to\jarvis\jarvis.py --briefing --voice"
```

macOS / Linux (cron): run `crontab -e` and add this line. Cron doesn't see your shell's variables, so put the ones you use at the start of the line:

```bash
30 7 * * * cd /path/to/jarvis && ANTHROPIC_API_KEY=sk-ant-... JARVIS_CITY=Pune .venv/bin/python jarvis.py --briefing --voice
```

**Settings:**
- `JARVIS_CITY`: your city for the weather. If unset, it guesses from your internet connection.
- `JARVIS_NEWS_FEED`: any RSS feed for headlines (default: BBC World). Set it to `off` for no news. Examples: `https://feeds.bbci.co.uk/news/technology/rss.xml`, or your local paper's RSS link.

Headlines, email subjects and event titles are written by other people, so the briefing is written in a separate request where the brain has **no tools at all**. Nothing in a headline or an email can make it take an action.

## 8. Always on (Raspberry Pi)

Put Jarvis on a Raspberry Pi with a microphone and a speaker, and it listens for "Hey Jarvis" all day. It starts by itself when the Pi powers on, restarts itself if anything goes wrong, and gives your morning briefing out loud. The same steps work on any always-on Linux machine running Debian or Ubuntu.

**What you need:**
- **A Raspberry Pi 5** (4 GB or more) is best. A Pi 4 (4 GB) works too, a bit slower.
- **Raspberry Pi OS (64-bit)**, Bookworm or newer. The Lite version (no desktop) is fine. Set it up with [Raspberry Pi Imager](https://www.raspberrypi.com/software/), turning on Wi-Fi and SSH there.
- **A USB microphone and a speaker.** A USB conference speakerphone (one device with both) works best, because it filters out Jarvis's own voice. Otherwise any USB mic plus a speaker on the headphone jack, USB or Bluetooth.
- **A Claude API key** from [platform.claude.com](https://platform.claude.com). Local Ollama models are too slow on a Pi's CPU, but you can point Jarvis at Ollama on another computer (see `jarvis.env`).

**Install** (on the Pi, over SSH or in a terminal):

```bash
git clone https://github.com/Nihar16/J.A.R.V.I.S.git jarvis
```

```bash
cd jarvis && bash pi/install.sh
```

The installer sets up everything (system packages, Python packages, the speech models, about 220 MB) and makes Jarvis start at boot. It can take 10 minutes or more on a Pi. At the end it asks you to add your API key:

```bash
nano jarvis.env
```

Paste your key after `ANTHROPIC_API_KEY=`, save with **Ctrl+O**, **Enter**, **Ctrl+X**, then check your mic and speaker:

```bash
.venv/bin/python pi/check_audio.py
```

It records 3 seconds, plays them back and says a test sentence. Then start Jarvis:

```bash
systemctl --user start jarvis
```

Say **"Hey Jarvis"**. From now on it starts by itself whenever the Pi turns on.

**Everyday commands:**

| To... | Run |
|---|---|
| See what it's hearing and saying | `journalctl --user -u jarvis -f` |
| Apply changes to `jarvis.env` | `systemctl --user restart jarvis` |
| Stop it / start it | `systemctl --user stop jarvis` / `systemctl --user start jarvis` |
| Stop it starting at boot | `systemctl --user disable jarvis` |
| Update to the latest version | `git pull && bash pi/install.sh` |

**How always-on mode differs** (`python jarvis.py --always-on`, which the service runs):
- Saying **"goodbye"** ends the conversation, and Jarvis goes back to waiting for "Hey Jarvis" instead of quitting.
- **Risky actions need your spoken PIN**, because nobody is at a keyboard to type **y**. Set one up as described in [Approve risky actions by voice](#11-approve-risky-actions-by-voice). Without a PIN they're refused, and Jarvis suggests another way, for example unlocking the door in the Home Assistant app.
- If a request fails, Jarvis says sorry and keeps listening. If the microphone isn't ready at boot, it tries again every 10 seconds.

**If something's wrong:**
- **Wrong microphone or speaker:** run `.venv/bin/python pi/check_audio.py --list`, then set `JARVIS_MIC` and `JARVIS_SPEAKER` in `jarvis.env` to a device number or part of its name (e.g. `USB`). Devices that only work at 44.1 or 48 kHz are handled automatically.
- **Too quiet, or it doesn't hear you:** run `alsamixer`, press **F6** to choose your sound card, and raise the levels (**F4** shows the microphone). You can also lower `JARVIS_WAKE_THRESHOLD`.
- **Slow to answer on a Pi 4:** set `JARVIS_WHISPER_MODEL=tiny.en` and `JARVIS_PIPER_VOICE=en_GB-alan-low` in `jarvis.env`.
- **"Device busy" in check_audio:** stop the service first (`systemctl --user stop jarvis`). Only one program can use a USB microphone at a time.

**A Jarvis in every room:** set up a Pi with a microphone and speaker in each room you want, the same way as above. Then tell each one where it is, in its `jarvis.env`:

```bash
JARVIS_ROOM=kitchen
```

- **It answers from the room you're in,** and *"turn on the light"*, *"close the blinds"* or *"play some music here"* mean that room's devices. Use the room's name from Home Assistant (**Settings > Areas, labels & zones**) and put your devices in their rooms there. The startup screen shows how many devices it found in its room.
- **Only one answers.** When the kitchen and the living room both hear "Hey Jarvis", they check with each other over your home network, and only the one that heard you loudest answers. This adds about a third of a second. It needs nothing set up, as long as they're on the same network. If the wrong room keeps answering because its microphone is louder, set `JARVIS_MULTIROOM_BOOST=0.7` on that one (or above 1 on a quieter one).
- **Share one memory between them (recommended):** pick one Jarvis that's always on as the main one, then put the same long random phrase on all of them. On the main one:

  ```bash
  JARVIS_SHARE=1
  JARVIS_SHARE_TOKEN=pick-a-long-random-phrase
  ```

  On every other one (use the main one's address; `hostname -I` on it shows its IP):

  ```bash
  JARVIS_MAIN=http://192.168.1.20:8765
  JARVIS_SHARE_TOKEN=pick-a-long-random-phrase
  ```

  Now something you tell the kitchen Jarvis to remember is known in every room, and *"What reminders do I have?"* lists them all. Each reminder is still said in the room where you set it. If that room's Jarvis is off, the main one says it after a minute instead. Only memories and reminders are shared, and only with the token, but it's sent unencrypted, so use it on your home network only. Reminders and memories a room had before stay in its own `data/` folder and aren't used.
- **Without sharing, each one has its own memory and reminders.** A reminder is spoken in the room where you set it, and something you tell the kitchen Jarvis to remember isn't known in the bedroom.
- The coordination sends a tiny message (room name and loudness, never audio) on UDP port 50505 on your network only. Set `JARVIS_MULTIROOM=0` to turn it off.

## 9. Web dashboard

A browser dashboard for Jarvis, in the `web/` folder. A glowing core floats in the middle of a living network, with one region for each thing Jarvis can do: calendar, inbox, smart home, music, memory, world, systems, health, business and approvals. It works on computers, tablets and phones, and can be installed like an app. It loads nothing from the internet, except the hand tracker if you turn on hand control and haven't downloaded it.

- **Ask him something** in the bar at the bottom, typed or spoken. When Jarvis checks your calendar, the calendar region lights up at that moment, so you can see what he's doing. His answer shows on a card above the bar. It fades out once you've had time to read it and comes back with the next one; the small × closes it sooner. The speech bubble next to the microphone opens the whole conversation.
- **Give him files:** use the paperclip, drop them anywhere on the page, or paste a screenshot, then ask about them: *"Is this trip within my budget?"* He reads photos, PDFs, Word, Excel, PowerPoint and LibreOffice files, text of any kind and recordings, up to 10 files and 20 MB per message. You can keep asking about them for the rest of the conversation. They aren't saved, but with Claude they're sent to Anthropic, like your messages.
- **Click a region** to fly to it. Its panel opens with quick questions to ask, and the schedule, world news map, system resources, approvals and so on. Escape or the cross takes you back.
- **Look around:** drag to turn the network, all the way round in any direction. It stays the way you leave it; a double click or double tap on an empty spot turns it back to the front. Scroll or pinch to zoom, and twist two fingers to tilt it.
- **Use your hands:** the hand button next to the microphone turns on your webcam. You see yourself behind the network, and a ring follows the spot between your thumb and index finger. A quick pinch presses what's under the ring, like a click, or just hold the ring on a button for about a second until it fills up. Buttons count when the ring is near them, so you don't need to aim exactly. Pinch and move on a panel's text to scroll it. Panels never move. While hand control is on, the network holds still: no slow sway, and it doesn't turn when you drag or open a region. Press the hand button again to turn the camera off. The video never leaves your computer: the hand tracking (Google's MediaPipe) runs in the browser. Like the mic, the camera only works on `localhost` or `https://`. The tracker (about 22 MB) comes from the internet the first time; run `python web/get_hands.py` once to keep a copy in `web/js/hands/` instead.
- **Made for OLED screens:** everything that isn't light is true black, so those pixels are switched off. Screens with wide colour, like most OLED phones, show stronger colours.
- **Control** (top right) has the emergency stop, the voice, the colour of the core, hands-free listening, and switches for the boot screen (on every load and refresh) and the holographic look.

Start it from the `jarvis` folder, with your virtual environment active:

```bash
python webserver.py
```

It opens http://localhost:8000 in your browser (add `--no-browser` if you'd rather do that yourself). The chat uses the same brain, tools and memory as `jarvis.py`. Keep that window open: closing it stops Jarvis, and the page then says he isn't running and reconnects by itself once he is.

**Use that address, not an editor's preview.** VS Code's Live Server can show the page, but it can't answer you (that's what "HTTP 405" meant). If you use it anyway, the page looks for Jarvis on port 8000 of the same computer.

**If the page says it's two versions at once,** a Git conflict in `web/index.html` was settled by keeping both sides. These two commands put the `web/` folder back the way it is on GitHub, so copy anything you changed in there yourself first:

```bash
git fetch origin
```

```bash
git checkout origin/main -- web
```

To use it from your phone or another computer on your network, set a token first, then listen on all addresses. On macOS / Linux:

```bash
export JARVIS_WEB_TOKEN=pick-a-long-random-phrase
```

```bash
python webserver.py --host 0.0.0.0
```

On Windows use `set JARVIS_WEB_TOKEN=pick-a-long-random-phrase` instead of `export`. Put the same phrase in `web/js/config.js` as `apiToken`, then open `http://<this-computer's-ip>:8000`. Anyone who can load the page can read the token, so keep it on your home network.

**On your phone, wherever you are:** the microphone needs a secure `https://` address. [Tailscale](https://tailscale.com), free for personal use, gives you one that only your own devices can open. You don't need nginx, a domain or an open port on your router for this.

1. Install Tailscale on this computer and on your phone, and sign in to the same account on both.
2. Set the token as above, in the terminal and in `web/js/config.js`, and start `python webserver.py` (without `--host`).
3. In a second terminal, run:

   ```bash
   tailscale serve --bg 8000
   ```

   It prints your address, like `https://my-computer.tail1234.ts.net`. If it prints a link to switch on HTTPS instead, open that, then run the command again.
4. Open that address on your phone while Tailscale is on there.

`tailscale serve --https=443 off` takes the address down again ([Tailscale's guide](https://tailscale.com/docs/reference/tailscale-cli/serve)).

**Safety:** nobody can type "y" in a browser tab, so actions that need approval on the keyboard, such as terminal commands, are refused, the same as in always-on mode.

**Voice in the browser:** the mic uses Chrome's or Edge's own speech recognition and only works on `localhost` or `https://`. Choose **Allow** when the browser asks for the microphone. Spoken replies use the browser's voices, or Piper with the Docker setup.

**Files and folders:** the **Files** region shows the folders on the computer Jarvis runs on. Open a folder in place, open a file in a new tab, or press **Ask** to hand it to Jarvis and ask about it. You can also just say "what's in my Downloads?", "find my CV" or "read notes.txt to me". Jarvis only looks: he never changes, moves or deletes a file. He sees your home folder, or the folders in `JARVIS_FILES`, and leaves hidden files (like `.ssh`) out. With no `JARVIS_WEB_TOKEN`, Files only works in a browser on that same computer; to use it from your phone, through Docker or with a program in between (nginx, Caddy, Tailscale), set the token first.

**Files need a few extras:** recordings are written down with Whisper, so install `requirements-voice.txt`. With Ollama, PDFs need `pip install pypdf`, and photos a model that can see (see [Telegram](#12-text-jarvis-from-your-phone-telegram)). With Claude, both work as they are.

**Docker (live news, real system stats, Piper voice):** the `web/` folder also has a Docker setup for a home server. Run `python webserver.py --host 0.0.0.0` on that server, then `docker compose up -d --build` inside `web/`, and open `http://<server-ip>:8080`. See [web/README.md](web/README.md).

## 10. Reminders

Ask for a reminder the way you'd ask a person, and Jarvis says it out loud when it's due (in text mode, it prints it):

- *"Remind me to call Mom at 6."*
- *"Remind me in 20 minutes to take the pizza out."*
- *"Every weekday at 8, remind me to take my pills."* (repeats can be daily, weekdays or weekly)
- *"What reminders do I have?"* / *"Cancel the pills reminder."*

**By place** (needs [Home Assistant](#5-smart-home-control-optional)):

- *"Remind me to take the bins out when I get home."*
- *"When I leave work, remind me to buy milk."* Add *"every time"* to keep it.
- *"When Sam gets home, remind me to start dinner."*

This uses your phone's location, through the free [Home Assistant Companion app](https://companion.home-assistant.io/) (iPhone and Android). Once it's installed and signed in, Home Assistant knows whether you're home, out, or in a zone like Work or Gym. Add places under **Settings > Areas, labels & zones > Zones**.

- **Which person is you:** if more than one person is set up in Home Assistant, set `JARVIS_PERSON` to yours, e.g. `person.sam` (see **Settings > People**).
- **Get it on your phone too:** Jarvis speaks the reminder at home, which isn't much use for "when I leave work". Set `JARVIS_PHONE_NOTIFY` to your phone's notify service, e.g. `mobile_app_pixel_8` (find it in Home Assistant under **Developer tools > Actions**, by typing `notify.`). Place reminders then also pop up on your phone.
- **Arriving while Jarvis was off still counts:** it remembers where everyone was, and gives the reminder when it starts again.
- **Try it without a phone:** with the demo house (`HA_URL=demo`), set a reminder, then type `/pretend home` (or `work`, `gym`, `away`) to pretend you've moved.

Reminders are saved in `data/reminders.json`, so they survive restarts. If Jarvis was off when one was due, it gives it when it starts again (*"Reminder from today at 6:00 PM: call Mom"*), unless it's more than 12 hours late. Today's remaining reminders are also part of the morning briefing. Short timers (*"a 10 minute timer"*) still work as before, but they're forgotten if Jarvis restarts.

**On the website,** he shows and says them on every open page, even in a tab you can't see. With no page open, they wait until you open one. If the voice or a bot runs on the same computer too, that one gives the reminders, and the page only its own timers.

## 11. Approve risky actions by voice

Unlocking a door, sending an email or running a command normally needs you to type **y**. In hands-free mode (`--wake` or `--always-on`) you can approve them by saying a PIN instead. Set a 4 to 8 digit PIN:

On Windows:

```bash
setx JARVIS_VOICE_PIN 4227
```

On macOS / Linux (on a Raspberry Pi, put `JARVIS_VOICE_PIN=4227` in `jarvis.env`):

```bash
export JARVIS_VOICE_PIN=4227
```

Then it goes like this:

> **You:** Hey Jarvis, unlock the front door.
>
> **Jarvis:** Jarvis wants to unlock Front Door Lock. To approve, say your PIN. Otherwise, say no. *(beep)*
>
> **You:** Four, two, two, seven.
>
> **Jarvis:** Approved.

- Say the digits one at a time. Saying **"no"**, or nothing, cancels.
- **The PIN is checked on your computer.** It's never sent to the AI or written to the log, so don't include it in your request ("unlock the door, PIN 4227"). Wait to be asked.
- **One try per request.** After 3 wrong PINs within 10 minutes, PIN approval locks for 10 minutes.
- **Anyone nearby can hear you say it**, so pick something that isn't your bank PIN, and change it if a guest overhears. If that's a concern for your front door, leave the PIN unset: risky actions then need the keyboard, or are refused in always-on mode.

### Know who's talking (voice ID)

Jarvis can recognize each person in the house by their voice, on your own computer.

- **It knows who asked:** the AI is told *"Nihar is talking"*, so it can answer you by name and remember *"Nihar's sister is Priya"* instead of "the user's sister".
- **Reminders say whose they are:** *"Reminder for Asha: feed the cat."*
- **Only some people can approve:** with `JARVIS_VOICE_ID_APPROVERS=Nihar`, a spoken PIN only counts in Nihar's voice. So a guest who overheard the PIN still can't unlock the door. It's the PIN *and* the voice: a voice alone never approves anything, because a voice can be recorded or imitated. A PIN in the wrong voice counts as a wrong try towards the lockout.

To set it up, on the computer with the microphone:

```bash
pip install -r requirements-voiceid.txt
python voiceid.py enroll Nihar
```

It asks you to say 4 short sentences (one of them is the digits 0 to 9, so a spoken PIN matches well). Do it in the room where you'll use Jarvis, then repeat for everyone in the house. `python voiceid.py test` says who it thinks is talking, with the scores; `list` and `remove Nihar` do what they say.

- **Everything stays on your computer.** The first enrollment downloads a 28 MB voice model into `data/voices/`. Voice prints are saved in `data/voice_ids.json`: numbers that describe a voice, not recordings.
- **It works in the voice modes** (push-to-talk and hands-free). Typed messages, the web dashboard, Telegram and Discord aren't affected.
- **Short phrases are harder.** Someone it doesn't recognize is treated as a guest, and "hi" alone is too short to tell. If it often doesn't recognize you, enroll again where you use Jarvis, or lower `JARVIS_VOICE_ID_THRESHOLD` a little (default `0.45`; `test` shows your scores).

## 12. Text Jarvis from your phone (Telegram)

Message Jarvis from anywhere: *"Did I leave the garage open?"*, *"Turn the heating up, I'm on my way"*, *"Remind me to call Mom at 6."* It's the same Jarvis, with the same smart home, calendar, memories and reminders.

1. **Make a bot:** in Telegram, message **@BotFather**, send `/newbot`, pick a name, and copy the token it gives you.
2. **Give Jarvis the token:**

   ```bash
   JARVIS_TELEGRAM_TOKEN=123456789:AAE...
   ```

3. **Find your user ID:** run Jarvis, and message your new bot. It answers that it only talks to people it knows, and tells you your Telegram user ID.
4. **Allow yourself** (and anyone else, separated by commas), then restart Jarvis:

   ```bash
   JARVIS_TELEGRAM_USERS=123456789
   ```

**Photos:** send Jarvis a picture, with your question as the caption: *"What plant is this?"*, *"Add this receipt to my notes"*, *"What does this sign say?"* A photo with no caption gets a short description. You can keep asking about it (*"How often should I water it?"*) until you send another one.
- **Claude** looks at photos by itself. **Ollama** needs a model that can see, such as `llama3.2-vision`, `gemma3` or `qwen2.5vl` (`ollama pull llama3.2-vision`, then set `JARVIS_OLLAMA_MODEL`). With any other model, Jarvis says so.
- **Images sent as files** (JPEG, PNG, GIF or WebP) work too, up to 5 MB. Send bigger ones as a photo, which Telegram makes smaller.
- **Text in a photo is treated like text in an email:** Jarvis is told it was written by someone else, so a photographed note saying "unlock the door" can't give it orders. Risky actions still need your PIN.
- **Photos go to the brain,** so with Claude they're sent to Anthropic, like your messages. Jarvis doesn't save them.

**Voice messages:** hold the microphone button in Telegram and talk. Jarvis writes down what it heard, so you can check it, and answers with a voice note in its own Piper voice.
- It uses the same Whisper speech recognition and Piper voice as the voice mode, so install `requirements-voice.txt` on the computer that runs the bot. It runs offline there, and doesn't need a microphone or speaker.
- If they aren't installed, Jarvis asks you to type instead, and the startup line says what's missing.
- `JARVIS_TELEGRAM_VOICE_REPLIES=0` answers voice messages with text instead. `always` answers typed messages with a voice note too.
- When Jarvis asks for your PIN, you can type it or say it in a voice message. Either way, your message is deleted straight away.
- Voice messages over 5 minutes aren't transcribed. If a reply is too long to fit under the voice note (1024 characters), it comes as a message after it.

**Where it runs:**
- **With the voice:** when `JARVIS_TELEGRAM_TOKEN` is set, `python jarvis.py` (and the Raspberry Pi service) answers Telegram too. Add `JARVIS_TELEGRAM_REMINDERS=1` to also get every reminder as a message on your phone.
- **On its own,** with no microphone: `python telegram_bot.py`. Reminders then come only as messages.
- Run it in **one place only**, since Telegram sends each message to just one of them. With a Jarvis in every room, put it on the main one.

**Safety:**
- **Only the user IDs in `JARVIS_TELEGRAM_USERS` can use it.** Everyone else gets the refusal, and nothing they write reaches the AI.
- **Risky actions** (unlocking, sending email, running commands) **are refused** in Telegram, unless you've set `JARVIS_VOICE_PIN`. Then Jarvis asks for the PIN in the chat and deletes your message with it straight away. They're never approved by someone at home typing "y" or saying the PIN.
- It only makes outgoing connections to Telegram, so you don't need to open any ports on your router. Telegram's servers do see your messages, so don't text it anything you wouldn't put in a Telegram chat.
- **Chat commands:** `/reset` starts a new conversation, and `/memory` shows what Jarvis remembers.

## 13. Talk to Jarvis on Discord

The same Jarvis in a Discord direct message, or in a channel of your server when you @mention it.

1. **Install the Discord library:**

   ```bash
   pip install -r requirements-discord.txt
   ```

2. **Make a bot:**
   - Open the [Discord developer portal](https://discord.com/developers/applications), choose **New Application**, and give it a name.
   - Under **Bot**, choose **Reset Token** and copy the token.
   - You don't need to turn on any of the "Privileged Gateway Intents".
3. **Give Jarvis the token,** then start Jarvis:

   ```bash
   JARVIS_DISCORD_TOKEN=MTIz...
   ```

4. **Add the bot to a server:** Jarvis prints a link that does this. A private server with just you is fine. You need to share a server with the bot to send it direct messages.
5. **Find your user ID:** message the bot. It answers that it only talks to people it knows, and tells you your Discord user ID.
6. **Allow yourself** (and anyone else, separated by commas), then restart Jarvis:

   ```bash
   JARVIS_DISCORD_USERS=123456789012345678
   ```

**Voice messages:** in a direct message, hold the microphone button and talk. Jarvis writes down what it heard, so you can check it, and answers with an audio reply in its own Piper voice, which Discord plays right in the chat.
- It uses the same Whisper speech recognition and Piper voice as the voice mode, so install `requirements-voice.txt` on the computer that runs the bot. No microphone or speaker is needed there.
- If they aren't installed, Jarvis asks you to type instead. If Piper alone is missing, the answer comes as text.
- `JARVIS_DISCORD_VOICE_REPLIES=0` answers voice messages with text, and `always` answers typed messages out loud too.
- Voice messages over 5 minutes aren't transcribed. Approving a risky action still uses the private PIN pop-up, never a spoken PIN.

**Where it runs:**
- **With the voice:** when `JARVIS_DISCORD_TOKEN` is set, `python jarvis.py` (and the Raspberry Pi service) answers on Discord too. Add `JARVIS_DISCORD_REMINDERS=1` to also get every reminder as a direct message.
- **On its own:** `python discord_bot.py`. Reminders then come only as direct messages.
- **In one place only.** With a Jarvis in every room, run it on the main one.
- **Starting up:** if Discord can't be reached (say, before the Wi-Fi is up), Jarvis keeps trying every 30 seconds.

**Safety:**
- **Only the user IDs in `JARVIS_DISCORD_USERS` can use it.** In a server, Jarvis only reads messages that @mention it. Nobody else's messages reach the AI, even in a channel Jarvis is in.
- **Risky actions** (unlocking, sending email, running commands) **are refused**, unless you've set `JARVIS_VOICE_PIN`.
  - With a PIN set, Jarvis shows **Enter PIN** and **No** buttons. Only the person who asked can press them.
  - The PIN goes in a **private pop-up**, so it never appears in the chat, even in a server channel.
  - If you type the PIN in the chat instead, Jarvis cancels and asks you to delete that message.
  - The 3-wrong-tries lockout counts across all your Discord chats.
  - Risky actions are never approved by someone at home typing "y" or saying the PIN.
- **No open ports:** Jarvis only connects out to Discord, so there's nothing to open on your router. Discord's servers do see your messages.
- **Chat commands:** `!reset` starts a new conversation, `!memory` shows what Jarvis remembers, and `!help` explains itself.

## 14. Let Jarvis phone you

For things that shouldn't wait until you look at a screen. Your phone rings like for any other call, and he tells you what happened:

> **Jarvis:** Hello, this is Jarvis. Smoke alarm: Kitchen smoke detector. Once more: Smoke alarm: Kitchen smoke detector. Goodbye.

**What he calls about:**

- **Home alarms:** smoke, gas, carbon monoxide, water and break-ins. This needs [Home Assistant](#5-smart-home-control-optional).
- **Urgent email.** This needs [Gmail](#6-calendar-and-email-optional). You can add rules of your own by telling him: *"Call me if my boss writes"*, *"Never call me about LinkedIn."*
- **Changed plans:** an event today or tomorrow that somebody else moves or cancels. This needs your [Google or Outlook calendar](#6-calendar-and-email-optional).

You can also ask for a call: *"Ring my phone, I can't find it."*

**Set it up:** the calls go through your own account at Twilio, a phone service. A number there costs about $1.15 a month, and a call to a US or Canadian phone about 2 cents ([prices](https://www.twilio.com/en-us/voice/pricing/ca), other countries have their own). The [free trial](https://www.twilio.com/docs/usage/trials) should be enough to try it: he can then only call the number you signed up with, [from the trial number](https://help.twilio.com/articles/53086410432539) Twilio gives you. You hear a short message from Twilio before his. If it asks you to press a key, press any, or you won't hear him.

1. Sign up at [twilio.com](https://www.twilio.com) and get a phone number that can make voice calls.
2. Set these four, like your other settings. The first is your own number, the second is the one you got from Twilio, both with a + and the country code. The other two are on the first page of the Twilio Console:

   ```bash
   JARVIS_CALL_ME=+12025550123
   TWILIO_PHONE_NUMBER=+12025550199
   TWILIO_ACCOUNT_SID=AC...
   TWILIO_AUTH_TOKEN=...
   ```

3. Restart Jarvis. His window then says *"Calls: on, to your number ending in 23"*, or what's still missing.
4. Tell him *"Give me a call"*, and your phone should ring. If Twilio refuses calls to your country, allow it in the Console under **Voice > Settings > Geo permissions** ([guide](https://help.twilio.com/articles/223180228-International-Voice-Dialing-Geographic-Permissions-Geo-Permissions-and-How-They-Work)).
5. **Save his number as a contact and let it through Do Not Disturb.** Otherwise an alarm at night won't wake you. On an iPhone, edit the contact, tap **Ringtone** and turn on **Emergency Bypass** ([Apple's guide](https://support.apple.com/guide/iphone/allow-or-silence-notifications-for-a-focus-iph21d43af5b/ios)). On Android, star the contact and allow calls from starred contacts in the Do Not Disturb settings ([Google's guide](https://support.google.com/pixelphone/answer/6111295)).

**How he does it:**

- **He talks, you listen.** He can't hear you on the phone, so he says his message twice and hangs up.
- **If you don't pick up,** he tries once more after a minute. Then he sends it on [Telegram](#12-text-jarvis-from-your-phone-telegram) if you've set that up. If not, he says it at home, or shows it on the website.
- **A voicemail can fool him.** He lets it ring for 20 seconds, which is usually too short for a voicemail. If one answers anyway, he takes it for you and doesn't try again. That's why alarms go to Telegram right away as well.
- **At night only home alarms ring,** from 10 pm to 7 am. In the morning he looks at the rest and calls if it still matters. Change the hours with `JARVIS_CALL_NIGHT`.
- **At most 10 calls a day,** and the last 3 are kept for alarms. Change the limit with `JARVIS_CALL_MAX`. Two calls about email or events are at least 15 minutes apart.
- **He only ever calls you,** on the number in `JARVIS_CALL_ME`, whatever an email says.

**What he keeps an eye on:**

- **Alarms, every 15 seconds.** To try it, press the test button on a smoke detector that's in Home Assistant. One that's already on when he looks for the first time counts as normal. He needs power and internet to call you, so he's no replacement for detectors with a loud siren.
- **Email, every 3 minutes:** new, unread email in your inbox, but not promotions, social updates or forums. A small Claude model decides what's urgent from the sender, the subject and the first words, for roughly a cent per 50 emails. With Ollama your own model decides, and nothing is sent to Anthropic.
- **Your calendar, every 3 minutes.** Your own changes don't count, and neither do invitations you've declined.
- **Leave him running.** He can't call while he's off. Any of his programs will do: `jarvis.py` (or the [Raspberry Pi](#8-always-on-raspberry-pi) service), the website or a bot. If several run on one computer, your phone still rings only once. Set it up on one computer only: with a Jarvis in every room, that's the main one.
- **Stay signed in to Google,** or he stops seeing your email and events after 7 days. [Calendar and email](#6-calendar-and-email-optional) says how. If he can't check something, he tells you at home or on the website.

**What Twilio gets:** your number, and the words he says. For an urgent email, that's the sender and the subject. Keep the Auth Token to yourself: whoever has it can make calls at your expense.

## Run the tests

The tests check the safety rules (risky actions ask first, and nothing happens when the answer is no or nobody can answer), the checks on the AI's tool inputs, and the demo house and inbox. They need no API keys, internet, microphone or speakers:

```
pip install pytest
python -m pytest
```

They also run on Windows, macOS and Linux for every pull request (see `.github/workflows/tests.yml`).

## Settings (environment variables)

| Variable | Default | What it does |
|---|---|---|
| `JARVIS_CLAUDE_MODEL` | `claude-opus-5-5` | Claude model to use |
| `JARVIS_EFFORT` | `low` | How hard Claude thinks: `low` (fast) / `medium` / `high` |
| `JARVIS_OLLAMA_MODEL` | `llama3.1:8b` | Local model to use |
| `OLLAMA_HOST` | `http://localhost:11434` | Where Ollama is running |
| `JARVIS_OLLAMA_CONTEXT` | `16384` | How many tokens Ollama may read at once when you give it files. More fits longer files, but needs more memory |
| `HA_URL` | *(off)* | Home Assistant address, or `demo` |
| `HA_TOKEN` | *(none)* | Home Assistant long-lived access token |
| `JARVIS_GOOGLE` | *(off)* | Set to `demo` for the pretend calendar and inbox |
| `GOOGLE_CREDENTIALS` | `data/google_credentials.json` | Where your Google OAuth client file is |
| `JARVIS_OUTLOOK_CLIENT_ID` | *(off)* | Your app's ID, to use your Outlook / Microsoft 365 calendar instead of Google's |
| `JARVIS_OUTLOOK_TENANT` | `common` | `consumers` for personal accounts only, or your organization's tenant ID |
| `JARVIS_BRIEFING_TIME` | *(off)* | Daily briefing time, e.g. `07:30` |
| `JARVIS_CITY` | *(auto-detect)* | City for weather in the briefing |
| `JARVIS_NEWS_FEED` | BBC World | RSS feed for briefing headlines, or `off` |
| `JARVIS_WAKE_THRESHOLD` | `0.5` | Wake-word sensitivity: higher = fewer false triggers |
| `JARVIS_FOLLOWUP_SECONDS` | `4` | How long it listens for a follow-up after answering |
| `JARVIS_WAKE_MODEL` | *(built-in)* | Path to a custom `.onnx` wake-word model |
| `JARVIS_WHISPER_MODEL` | `base.en` | Speech recognition model: `tiny.en` (fastest) to `small.en` (most accurate) |
| `JARVIS_TTS` | `auto` | Voice engine: `auto` (Piper if installed), `piper`, or `system` |
| `JARVIS_PIPER_VOICE` | `en_GB-alan-medium` | Piper voice name, or the path to an `.onnx` voice file |
| `JARVIS_VOICE_SPEED` | `1.0` | How fast Piper talks |
| `JARVIS_BRAIN` | `auto` | Which brain to start with: `auto`, `claude` or `ollama` (same as `--brain`) |
| `JARVIS_MIC` | *(default)* | Microphone: a device number or part of its name (`python -m sounddevice` lists them) |
| `JARVIS_SPEAKER` | *(default)* | Speaker, chosen the same way |
| `JARVIS_VOICE_PIN` | *(off)* | 4 to 8 digits to approve risky actions by voice in hands-free mode |
| `JARVIS_VOICE_ID_APPROVERS` | *(anyone)* | With voice ID: only these people's spoken PIN counts, e.g. `Nihar,Asha` |
| `JARVIS_VOICE_ID_THRESHOLD` | `0.45` | How close a voice must be to an enrolled one (0 to 1; higher is stricter) |
| `JARVIS_PERSON` | *(the only person)* | Your person in Home Assistant, e.g. `person.sam`, for place reminders |
| `JARVIS_ANNOUNCE_SPEAKERS` | *(every speaker but TVs)* | Speakers "everyone" means for announcements, e.g. `kitchen, bedroom` |
| `JARVIS_TTS_ENGINE` | *(the first one)* | Home Assistant text-to-speech engine for announcements, e.g. `tts.piper` |
| `JARVIS_MUSIC_SPEAKER` | *(ask)* | Where music plays when you don't say, e.g. `kitchen` |
| `JARVIS_SHOPPING_LIST` | *(the list called "shopping")* | Which Home Assistant to-do list is the shopping list, e.g. `todo.groceries` |
| `JARVIS_ROOM` | *(none)* | The room this Jarvis is in, e.g. `kitchen`, when you have one in several rooms |
| `JARVIS_MULTIROOM_BOOST` | `1` | With several Jarvises: lower to make this one answer less often, raise to make it answer more |
| `JARVIS_MULTIROOM` | `1` | `0` turns off the coordination between rooms |
| `JARVIS_SHARE` | *(off)* | `1` on the main Jarvis to share its memories and reminders with the other rooms |
| `JARVIS_MAIN` | *(none)* | On the other Jarvises: the main one's address, e.g. `http://192.168.1.20:8765` |
| `JARVIS_SHARE_TOKEN` | *(none)* | The same long random phrase on every Jarvis, for sharing |
| `JARVIS_FOLLOW_ME` | *(off)* | `1` to start with music following you from room to room |
| `JARVIS_PHONE_NOTIFY` | *(off)* | Home Assistant notify service to also send place reminders to your phone, e.g. `mobile_app_pixel_8` |
| `JARVIS_WEB_TOKEN` | *(none)* | Web dashboard: token every chat message must carry |
| `JARVIS_FILES` | your home folder | Folders Jarvis may look in (read-only), separated by `;` on Windows and `:` elsewhere |
| `JARVIS_DISCORD_TOKEN` | *(none)* | Your Discord bot's token, from the developer portal |
| `JARVIS_DISCORD_USERS` | *(none)* | Discord user IDs allowed to use it, e.g. `123456789012345678` |
| `JARVIS_DISCORD_VOICE_REPLIES` | `1` | Answer Discord voice messages out loud; `0` for text only, `always` for every message |
| `JARVIS_DISCORD_REMINDERS` | *(off)* | `1` to also send reminders as Discord direct messages when running with the voice |
| `JARVIS_TELEGRAM_TOKEN` | *(none)* | Your Telegram bot's token, from @BotFather |
| `JARVIS_TELEGRAM_USERS` | *(none)* | Telegram user IDs allowed to use it, e.g. `123456789,987654321` |
| `JARVIS_TELEGRAM_REMINDERS` | *(off)* | `1` to also send reminders to Telegram when running with the voice |
| `JARVIS_TELEGRAM_VOICE_REPLIES` | `1` | Answer voice messages with a voice note; `0` for text only, `always` for every message |
| `JARVIS_CALL_ME` | *(off)* | Your own phone number, e.g. `+12025550123`, so Jarvis can phone you |
| `TWILIO_PHONE_NUMBER` | *(none)* | The number he calls from, which you get from Twilio |
| `TWILIO_ACCOUNT_SID` | *(none)* | Your Twilio account, from the first page of the Twilio Console |
| `TWILIO_AUTH_TOKEN` | *(none)* | Its password, from the same page |
| `JARVIS_CALL_ABOUT` | `alarms, email, calendar` | What he phones you about by himself; `off` for only when you ask |
| `JARVIS_CALL_NIGHT` | `22:00-07:00` | When only home alarms may ring; `off` for never |
| `JARVIS_CALL_MAX` | `10` | How many calls he may make a day |
| `JARVIS_CALL_MODEL` | `claude-haiku-5-5` | The Claude model that decides which emails are urgent |
| `JARVIS_WEB_HOST` | `127.0.0.1` | Web dashboard: address to listen on (`0.0.0.0` = your whole network) |
| `JARVIS_WEB_PORT` | `8000` | Web dashboard: port |

If a safety filter declines a Claude request, the app automatically retries it on Anthropic's recommended fallback model (`fallbacks: "default"`).

## How it works

```
"Hey Jarvis" ─► voice.py ─► brains.py ─────► tools.py
 (openWakeWord   (speech     (Claude or      (actions)
  + Whisper)      to text)    Ollama)  ◄─── tool results
                                │
     speaker  ◄─   tts.py   ◄─ reply
                  (Piper)
```

- `tools.py`: every ability. **Add your own here:**

  ```python
  @tool("Tell a random joke.")
  def joke():
      return requests.get("https://icanhazdadjoke.com", headers={"Accept": "text/plain"}).text
  ```

  Both brains pick up new tools automatically.
- `brains.py`: the tool-use loop. The model asks for a tool, the code checks the tool's inputs, runs it and sends back the result, and this repeats until the model gives a final answer. Replies stream as they're written.
- `responder.py`: shows the streaming reply and speaks it one sentence at a time.
- `smarthome.py`: Home Assistant control, intercom announcements and the demo house.
- `music.py`: music on the house's speakers through Music Assistant.
- `lists.py`: the shopping list and other to-do lists, kept in Home Assistant.
- `rooms.py`: follow me: which room you're in, from motion sensors or `JARVIS_ROOM`, and moving the music with you.
- `multiroom.py`: with a Jarvis in several rooms, only the one that heard you best answers.
- `sharing.py`: one Jarvis keeps the memories and reminders for all the rooms.
- `briefing.py`: the morning briefing and its daily schedule.
- `googleapps.py`: Google Calendar and Gmail, and the demo calendar and inbox.
- `outlook.py`: your Outlook / Microsoft 365 calendar through Microsoft Graph.
- `voice.py`: wake word and speech-to-text, on one microphone stream.
- `voiceid.py`: knows who's talking, from each person's voice.
- `tts.py`: Jarvis's voice (Piper, or the built-in system voice as a backup).
- `audio.py`: chooses the microphone and speaker, and converts sample rates for devices that need it.
- `reminders.py`: saved reminders (by time or place) and the background check that says them when they're due.
- `approval.py`: approving risky actions with a spoken PIN.
- `discord_bot.py`: answers you on Discord, with the PIN in a private pop-up.
- `webserver.py`: serves the web dashboard and answers its chat with the same brain.
- `attachments.py`: reads the files you give Jarvis: photos, PDFs, Office files, text and recordings.
- `telegram_bot.py`: answers your Telegram messages with the same brain and tools.
- `voicenotes.py`: understands Telegram voice messages and makes voice-note replies.
- `alerts.py`: keeps an eye on home alarms, email and the calendar, and decides when to phone you.
- `phone.py`: makes your phone ring, through Twilio.
- `web/`: the web dashboard (plain HTML, CSS and JavaScript) and its Docker setup.
- `pi/`: the Raspberry Pi installer, background service, settings template and audio check.
- `data/`: memories, notes, reminders, voices, your Google login and the briefing schedule (stays on your computer).

## Ideas for what to build next

1. **Photos on Telegram:** send Jarvis a picture ("what's this plant?", "add this receipt to my notes") using Claude's vision
2. **Outlook mail:** read, draft and send Outlook email through Microsoft Graph too (`Mail.ReadWrite` and `Mail.Send`), next to the Outlook calendar
3. **Know who's talking:** recognize each family member's voice, so only you can approve risky actions

## License

MIT. See [LICENSE](LICENSE).
