"""
Text Jarvis from your phone with Telegram: the same brain, tools, memories and reminders,
wherever you are. "Did I leave the garage open?" "Remind me to call Mom at 6."

Setup (see README):
    1. In Telegram, message @BotFather, send /newbot, and copy the token it gives you.
    2. JARVIS_TELEGRAM_TOKEN=<that token>
    3. Message your new bot. It replies with your Telegram user ID (and refuses everything else).
    4. JARVIS_TELEGRAM_USERS=<your ID>   (several people: 12345,67890)

Run it on its own:        python telegram_bot.py
Or alongside the voice:   it starts by itself in jarvis.py when JARVIS_TELEGRAM_TOKEN is set.

Voice messages work too: Jarvis transcribes them with Whisper and answers with a voice note in
its Piper voice (needs requirements-voice.txt; JARVIS_TELEGRAM_VOICE_REPLIES=0 for text only).

Only the user IDs in JARVIS_TELEGRAM_USERS can use it. Risky actions (unlocking a door, sending
an email, running a command) are refused, unless JARVIS_VOICE_PIN is set: then Jarvis asks for
the PIN in the chat and deletes your message with it straight away.
"""

import argparse
import os
import queue
import sys
import threading
import time

import requests

import approval
import brains
import tools
import voicenotes

API = os.getenv("JARVIS_TELEGRAM_API", "https://api.telegram.org").rstrip("/")  # or your own Bot API server
TOKEN = os.getenv("JARVIS_TELEGRAM_TOKEN", "").strip()
MAX_LENGTH = 4000  # Telegram's limit is 4096 characters a message
PIN_WAIT = 90  # seconds to type the PIN
MAX_VOICE_SECONDS = 300  # longer voice messages aren't transcribed
CAPTION_LENGTH = 1024  # Telegram's limit for the text under a voice note
MAX_PHOTO_BYTES = 5_000_000  # Claude takes images up to 5 MB
IMAGE_TYPES = ("image/jpeg", "image/png", "image/gif", "image/webp")  # what Claude and Ollama can look at
PHOTO_QUESTION = "What's in this photo? Answer briefly."


def voice_replies():
    """'voice' (answer voice messages with a voice note), 'always', or 'off'."""
    value = os.getenv("JARVIS_TELEGRAM_VOICE_REPLIES", "1").strip().lower()
    if value in ("0", "off", "no", "false", "never"):
        return "off"
    return "always" if value == "always" else "voice"


def allowed_users():
    ids = set()
    for part in os.getenv("JARVIS_TELEGRAM_USERS", "").replace(" ", "").split(","):
        if part.lstrip("-").isdigit():
            ids.add(int(part))
    return ids


class Bot:
    def __init__(self, token, users, make_brain):
        self.url = f"{API}/bot{token}"
        self.file_url = f"{API}/file/bot{token}"
        self.users = users
        self.make_brain = make_brain
        self.chats = {}  # chat id -> Chat
        self.offset = None
        self.reported_down = False

    def api(self, method, http_timeout=15, **params):
        r = requests.post(f"{self.url}/{method}", json=params, timeout=http_timeout)
        if r.status_code == 401:
            raise PermissionError("Telegram rejected JARVIS_TELEGRAM_TOKEN. Copy it again from @BotFather.")
        body = r.json()
        if not body.get("ok"):
            raise RuntimeError(f"Telegram {method}: {body.get('description', r.status_code)}")
        return body["result"]

    def download(self, file_id):
        """A file someone sent the bot (e.g. a voice message), as bytes."""
        path = self.api("getFile", file_id=file_id)["file_path"]
        r = requests.get(f"{self.file_url}/{path}", timeout=60)
        r.raise_for_status()
        return r.content

    def send_voice(self, chat_id, ogg, caption=None):
        params = {"chat_id": chat_id}
        if caption:
            params["caption"] = caption
        r = requests.post(f"{self.url}/sendVoice", data=params, timeout=60,
                          files={"voice": ("jarvis.ogg", ogg, "audio/ogg")})
        body = r.json()
        if not body.get("ok"):
            raise RuntimeError(f"Telegram sendVoice: {body.get('description', r.status_code)}")

    def send(self, chat_id, text):
        text = text.strip() or "Done."
        for start in range(0, len(text), MAX_LENGTH):
            try:
                self.api("sendMessage", chat_id=chat_id, text=text[start:start + MAX_LENGTH])
            except (requests.RequestException, RuntimeError) as e:
                print(f"(couldn't send a Telegram message: {e})")
                return

    def broadcast(self, text):
        """Reminders and other notices: to everyone allowed to use the bot."""
        for user in self.users:
            self.send(user, text)

    def handle(self, update):
        msg = update.get("message") or {}
        chat, sender = msg.get("chat", {}), msg.get("from", {})
        if not (msg.get("text") or msg.get("voice") or msg.get("audio") or photo_of(msg)) \
                or chat.get("type") != "private":
            return  # stickers, groups...: not handled
        if sender.get("id") not in self.users:
            print(f"(Telegram: refused a message from user {sender.get('id')} (@{sender.get('username', '?')}); "
                  "add their ID to JARVIS_TELEGRAM_USERS to allow them)")
            self.send(chat["id"], f"Sorry, I only talk to the people I know. Your Telegram user ID is "
                                  f"{sender.get('id')}: add it to JARVIS_TELEGRAM_USERS to use me.")
            return
        if chat["id"] not in self.chats:
            self.chats[chat["id"]] = Chat(self, chat["id"])
        self.chats[chat["id"]].receive(msg)

    def poll_once(self, wait=30):
        params = {"timeout": wait, "allowed_updates": ["message"]}
        if self.offset is not None:
            params["offset"] = self.offset
        updates = self.api("getUpdates", http_timeout=wait + 10, **params)
        for update in updates:
            self.offset = update["update_id"] + 1
            self.handle(update)
        return len(updates)

    def run(self):
        while True:
            try:
                self.poll_once()
                self.reported_down = False
            except PermissionError as e:
                print(f"Telegram: stopped. {e}")
                return
            except Exception as e:  # no internet for a while, Telegram hiccups: keep the bot alive
                if not self.reported_down:  # e.g. no internet for a while: say so once, keep trying
                    print(f"(can't reach Telegram: {e.__class__.__name__}; will keep trying)")
                    self.reported_down = True
                time.sleep(10)


class Chat:
    """One person's conversation. Messages are answered in order, on its own thread, so the
    bot keeps receiving (for example the PIN) while Jarvis is working on an answer."""

    def __init__(self, bot, chat_id):
        self.bot, self.id = bot, chat_id
        self.brain = None
        self.inbox = queue.Queue()
        self.waiting_for_reply = None  # a queue, while a PIN question waits for the answer
        pin = approval.pin_from_env()
        self.approve = approval.VoicePin(pin, self) if pin else None
        threading.Thread(target=self._work, daemon=True).start()

    def receive(self, msg):
        if self.waiting_for_reply is not None:
            self.waiting_for_reply.put(msg)
        else:
            self.inbox.put(msg)

    # approval.VoicePin talks to a "voice"; in a chat, speaking is a message and listening is the reply
    def speak(self, text):
        how = "type or say" if voicenotes.available() is None else "type"
        self.bot.send(self.id, text.replace("say your PIN", f"{how} your PIN").replace("say no", f"{how} no"))

    def chime(self):
        pass

    def listen(self, wait_seconds=None, quiet=False):
        self.waiting_for_reply = queue.Queue()
        try:
            msg = self.waiting_for_reply.get(timeout=PIN_WAIT)
        except queue.Empty:
            return ""
        finally:
            self.waiting_for_reply = None
        try:  # keep the PIN out of the chat history
            self.bot.api("deleteMessage", chat_id=self.id, message_id=msg["message_id"])
        except (requests.RequestException, RuntimeError, KeyError):
            pass
        if msg.get("text"):
            return msg["text"]
        try:  # a spoken PIN: never printed or shown, only checked
            return self.hear(msg)
        except Exception:
            return ""

    def hear(self, msg):
        """The words in a voice message. Raises ValueError with a message for the user."""
        note = msg.get("voice") or msg.get("audio") or {}
        trouble = voicenotes.available()
        if trouble:
            raise ValueError(f"I can't listen to voice messages here yet: {trouble}. Please type it instead.")
        if note.get("duration", 0) > MAX_VOICE_SECONDS:
            raise ValueError(f"That's a long one. I only listen to voice messages up to {MAX_VOICE_SECONDS // 60} minutes.")
        if note.get("file_size", 0) > 20_000_000:  # bots can't download bigger files
            raise ValueError("That file is too big for me to download.")
        return voicenotes.transcribe(self.bot.download(note["file_id"]))

    def _work(self):
        tools.local.approve = self.approve  # risky actions: the PIN in this chat, or refused
        while True:
            msg = self.inbox.get()
            try:
                self.turn(msg)
            except Exception as e:  # never let one bad turn stop the chat
                print(f"(Telegram turn failed: {e.__class__.__name__}: {e})")
                self.bot.send(self.id, "Sorry, something went wrong with that one.")

    def turn(self, msg):
        photo = photo_of(msg)
        if photo:
            return self.look(msg, photo)
        spoken = not msg.get("text")
        if spoken:
            self.action("typing")
            try:
                text = self.hear(msg)
            except ValueError as e:
                return self.bot.send(self.id, str(e))
            if not text:
                return self.bot.send(self.id, "I couldn't make out any words in that. Could you try again?")
            heard = f'🎤 "{text}"'
        else:
            text, heard = msg["text"].strip(), ""
        reply = self.answer(text)
        mode = voice_replies()
        if text.startswith("/") or mode == "off" or (mode == "voice" and not spoken):
            return self.bot.send(self.id, f"{heard}\n\n{reply}" if heard else reply)
        self.reply_with_voice(reply, heard)

    def reply_with_voice(self, reply, heard):
        """A voice note, with the reply as its caption (or as a message after it, if it's long)."""
        caption = f"{heard}\n\n{reply}" if heard else reply
        try:
            self.action("record_voice")
            ogg = voicenotes.voice_note(reply)
        except Exception as e:  # no Piper here, an unusual reply...: the text still gets there
            print(f"(couldn't make a voice reply: {e.__class__.__name__}: {e})")
            return self.bot.send(self.id, caption)
        try:
            self.bot.send_voice(self.id, ogg, caption if len(caption) <= CAPTION_LENGTH else heard or None)
        except (requests.RequestException, RuntimeError, ValueError) as e:
            print(f"(couldn't send a voice reply: {e})")
            return self.bot.send(self.id, caption)
        if len(caption) > CAPTION_LENGTH:
            self.bot.send(self.id, reply)

    def action(self, what):
        try:  # "Jarvis is typing..." / "recording a voice message..."
            self.bot.api("sendChatAction", chat_id=self.id, action=what)
        except (requests.RequestException, RuntimeError):
            pass

    def look(self, msg, photo):
        """A photo (or an image sent as a file), with its caption as the question."""
        file_id, kind, size = photo
        if size > MAX_PHOTO_BYTES:
            return self.bot.send(self.id, "That image is too big for me. Send it as a photo instead of a file.")
        if self.brain is None:
            self.brain = self.bot.make_brain()
        if not hasattr(self.brain, "attach"):
            return self.bot.send(self.id, "I can't look at photos with this brain.")
        self.action("typing")
        self.brain.attach([(kind, self.bot.download(file_id))])
        question = (msg.get("caption") or "").strip() or PHOTO_QUESTION
        try:
            self.bot.send(self.id, self.answer(question))
        finally:
            if self.brain is not None:  # a "/command" caption didn't use it: don't send it with the next message
                self.brain.attach([])

    def answer(self, text):
        command = text.split()[0].split("@")[0].lower() if text.startswith("/") else ""
        if command == "/start":
            return ("Hello, I'm Jarvis. Ask me anything, or tell me what to do: \"turn off the lights\", "
                    "\"remind me to call Mom at 6\". You can send me voice messages and photos too. /reset starts a new conversation, /memory shows what I remember.")
        if command == "/reset":
            self.brain = None
            return "Okay, fresh start. (What I remember about you stays.)"
        if command == "/memory":
            memories = tools.load_memories()
            return "\n".join(f"- {m}" for m in memories) if memories else "Nothing remembered yet."
        if self.brain is None:
            self.brain = self.bot.make_brain()
        self.action("typing")
        return self.brain.chat(text, on_text=lambda chunk: None, on_tool=lambda name, args: None)


def photo_of(msg):
    """(file id, media type, size) of the photo in a message, or None. Telegram sends each photo in
    several sizes; the biggest is last. An image sent as a file ("document") counts too."""
    sizes = msg.get("photo") or []
    if sizes:
        best = sizes[-1]
        return best["file_id"], "image/jpeg", best.get("file_size", 0)  # Telegram re-encodes photos as JPEG
    doc = msg.get("document") or {}
    if doc.get("mime_type") in IMAGE_TYPES:
        return doc["file_id"], doc["mime_type"], doc.get("file_size", 0)
    return None


def check_settings():
    """What's missing, or None."""
    if not TOKEN:
        return "set JARVIS_TELEGRAM_TOKEN (from @BotFather in Telegram)"
    return None


def start(brain_kind="auto", reminders_too=False):
    """Run the bot in the background (from jarvis.py). Returns a status line."""
    trouble = check_settings()
    if trouble:
        return f"Telegram: off ({trouble})"
    users = allowed_users()
    bot = Bot(TOKEN, users, lambda: brains.make_brain(brain_kind))
    try:
        me = bot.api("getMe")
    except PermissionError as e:
        return f"Telegram: off ({e})"
    except (requests.RequestException, RuntimeError) as e:
        me = {}
        print(f"(can't reach Telegram yet: {e.__class__.__name__}; will keep trying)")
    if reminders_too:
        spoken = tools.notify
        tools.notify = lambda message: (spoken(message), bot.broadcast(f"🔔 {message}"))
    threading.Thread(target=bot.run, daemon=True).start()
    who = f"{len(users)} {'person' if len(users) == 1 else 'people'}" if users else \
          "nobody yet: message the bot to get your user ID, then set JARVIS_TELEGRAM_USERS"
    name = f"@{me['username']}" if me.get("username") else "the bot"
    trouble = voicenotes.available()
    voice = f"; voice messages off: {trouble}" if trouble else \
            "; voice messages: understood" + ("" if voice_replies() == "off" else ", answered with a voice note")
    return f"Telegram: {name} is answering ({who}){', and sends reminders' if reminders_too else ''}{voice}"


def main():
    parser = argparse.ArgumentParser(description="Text Jarvis from your phone with Telegram")
    parser.add_argument("--brain", choices=["auto", "claude", "ollama"], default=os.getenv("JARVIS_BRAIN", "auto"))
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    trouble = check_settings()
    if trouble:
        sys.exit(f"Can't start the Telegram bot: {trouble}.")

    import alerts
    import reminders
    import sharing
    import smarthome
    tools.keyboard = False  # nobody at this computer's keyboard: risky actions need the PIN in the chat
    tools.notify = lambda message: print(f"🔔 {message}")
    brain = brains.make_brain(args.brain)  # every chat has its own, this one only looks at new email
    print(f"J.A.R.V.I.S. on Telegram - brain: {brain.name}")
    print(smarthome.status_line())
    shared = sharing.start()
    if shared:
        print(shared)
    print(start(args.brain, reminders_too=True))
    if not (sharing.active and sharing.role == "satellite"):
        print(reminders.start_scheduler())
    calls = alerts.start(lambda: brain)
    if calls:
        print(calls)
    print("Risky actions: approve by typing your PIN in the chat" if approval.pin_from_env() else
          "Risky actions: refused (set JARVIS_VOICE_PIN to approve them by typing it in the chat)")
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        print("\nGoodbye.")


if __name__ == "__main__":
    main()
