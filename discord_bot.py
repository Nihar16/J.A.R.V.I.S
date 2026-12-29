"""
Talk to Jarvis on Discord: the same brain, tools, memories and reminders, from your phone or PC.

Setup (see README):
    1. https://discord.com/developers/applications -> New Application -> Bot -> Reset Token, copy it.
    2. JARVIS_DISCORD_TOKEN=<that token>
    3. Start Jarvis. It prints a link that adds the bot to a server of yours (a private one is fine:
       you need to share a server with the bot to message it).
    4. Message the bot. It replies with your Discord user ID (and refuses everything else).
    5. JARVIS_DISCORD_USERS=<your ID>   (several people: 12345,67890)

Run it on its own:        python discord_bot.py      (pip install -r requirements-discord.txt)
Or alongside the voice:   it starts by itself in jarvis.py when JARVIS_DISCORD_TOKEN is set.

It answers direct messages, and messages in a server channel that @mention it, but only from the
user IDs in JARVIS_DISCORD_USERS. Risky actions (unlocking a door, sending an email, running a
command) are refused unless JARVIS_VOICE_PIN is set: then Jarvis shows an "Enter PIN" button, and
the PIN goes in a private pop-up that nobody else sees and that never appears in the chat.

Voice messages work too (in a DM: hold the microphone button): Jarvis transcribes them with Whisper
and answers with an audio reply in its Piper voice (needs requirements-voice.txt;
JARVIS_DISCORD_VOICE_REPLIES=0 for text only, or "always" to hear every reply).
"""

import argparse
import asyncio
import io
import os
import queue
import re
import sys
import threading
import time

import approval
import brains
import tools
import voicenotes

TOKEN = os.getenv("JARVIS_DISCORD_TOKEN", "").strip()
MAX_LENGTH = 1990  # Discord's limit is 2000 characters a message
PIN_WAIT = 90  # seconds to enter the PIN
MAX_VOICE_SECONDS = 300  # longer voice messages aren't transcribed
MAX_VOICE_BYTES = 20_000_000


def voice_replies():
    """'voice' (answer voice messages out loud), 'always', or 'off'."""
    value = os.getenv("JARVIS_DISCORD_VOICE_REPLIES", "1").strip().lower()
    if value in ("0", "off", "no", "false", "never"):
        return "off"
    return "always" if value == "always" else "voice"


def voice_trouble(duration, size):
    """Why a voice message can't be listened to, or None."""
    missing = voicenotes.available()
    if missing:
        return f"I can't listen to voice messages here yet: {missing}. Please type it instead."
    if (duration or 0) > MAX_VOICE_SECONDS:
        return f"That's a long one. I only listen to voice messages up to {MAX_VOICE_SECONDS // 60} minutes."
    if (size or 0) > MAX_VOICE_BYTES:
        return "That voice message is too big for me."
    return None


def allowed_users():
    ids = set()
    for part in os.getenv("JARVIS_DISCORD_USERS", "").replace(" ", "").split(","):
        if part.isdigit():
            ids.add(int(part))
    return ids


def split(text, limit=MAX_LENGTH):
    """Long replies as several messages, broken at a line or a space where possible."""
    text = text.strip() or "Done."
    parts = []
    while len(text) > limit:
        cut = text.rfind("\n", 0, limit)
        if cut < limit // 2:
            cut = text.rfind(" ", 0, limit)
        if cut < limit // 2:
            cut = limit
        parts.append(text[:cut].rstrip())
        text = text[cut:].lstrip()
    return parts + [text]


# --------------------------------------------------------------------------- the conversation
# Nothing below needs Discord itself: a "channel" is anything with post(text, view_for=None),
# typing() and the user's id, so this part is tested without a network.

class Chat:
    """One conversation (a DM, or a server channel). Messages are answered in order on its own
    thread, so the bot keeps receiving (for example the PIN) while Jarvis works on an answer."""

    def __init__(self, channel, make_brain, approver):
        self.channel = channel
        self.make_brain = make_brain
        self.approver = approver  # shared approval.VoicePin, or None: risky actions are refused
        self.brain = None
        self.inbox = queue.Queue()
        self.pin_answers = None  # a queue, while a PIN question waits for the answer
        self.asker = None        # who the PIN question is for
        self.lock = threading.Lock()
        threading.Thread(target=self._work, daemon=True).start()

    def receive(self, text, user_id, audio=None):
        """Queue a message (audio: a voice message's bytes). Returns a notice to post straight away,
        or None. (Called on Discord's loop, so it must not post itself: that would wait for the
        loop it's running on.)"""
        if self.pin_answers is not None:
            # A typed message while the PIN question is open cancels it: the PIN goes in the pop-up,
            # never in the chat, where everyone in the channel (and Discord's logs) would see it.
            self.pin_answers.put("")
            if re.search(r"\d{4}", text):
                return ("Please don't type your PIN in the chat. Use the Enter PIN button. "
                        "(Delete that message if it had your PIN in it.)")
            return None
        self.inbox.put((text, user_id, audio))
        return None

    def _work(self):
        while True:
            text, user_id, audio = self.inbox.get()
            self.asker = user_id
            tools.local.approve = self.approve if self.approver else None  # never the keyboard or voice PIN
            spoken = audio is not None
            heard = ""
            try:
                if spoken:
                    self.channel.typing()
                    text = voicenotes.transcribe(audio)
                    if not text:
                        self.channel.post("I couldn't make out any words in that. Could you try again?")
                        continue
                    heard = f'🎤 "{text}"\n\n'
                reply = self.answer(text)
            except Exception as e:  # never let one bad turn stop the chat
                print(f"(Discord turn failed: {e.__class__.__name__}: {e})")
                reply, spoken = "Sorry, something went wrong with that one.", False
            mode = voice_replies()
            if mode == "always" or (mode == "voice" and spoken):
                if not text.startswith("!") and self.reply_with_voice(heard, reply):
                    continue
            for part in split(heard + reply):
                self.channel.post(part)

    def reply_with_voice(self, heard, reply):
        """The reply as audio, with its text alongside. False if it couldn't be made (text instead)."""
        try:
            ogg = voicenotes.voice_note(reply)
        except Exception as e:  # no Piper here, an odd reply...: the text still gets there
            print(f"(couldn't make a voice reply: {e.__class__.__name__}: {e})")
            return False
        if len(ogg) > MAX_VOICE_BYTES // 2:  # over Discord's 10 MB upload limit for bots
            return False
        parts = split(heard + reply)
        self.channel.post(parts[0], audio=ogg)
        for part in parts[1:]:
            self.channel.post(part)
        return True

    def answer(self, text):
        command = text.split()[0].lower() if text.startswith("!") and text.split() else ""
        if command == "!help":
            return ("I'm Jarvis. Ask me anything, or tell me what to do: \"turn off the lights\", "
                    "\"remind me to call Mom at 6\". `!reset` starts a new conversation, `!memory` shows what I remember.")
        if command == "!reset":
            self.brain = None
            return "Okay, fresh start. (What I remember about you stays.)"
        if command == "!memory":
            memories = tools.load_memories()
            return "\n".join(f"- {m}" for m in memories) if memories else "Nothing remembered yet."
        if self.brain is None:
            self.brain = self.make_brain()
        self.channel.typing()
        return self.brain.chat(text, on_text=lambda chunk: None, on_tool=lambda name, args: None)

    # tools.confirm -> approval.VoicePin, which talks to a "voice": here, messages and the PIN pop-up
    def approve(self, question):
        with self.lock:  # one PIN at a time; the lockout counts across all chats
            self.approver.voice = self
            return self.approver(question)

    def speak(self, text):
        if "To approve, say your PIN" in text:
            self.pin_answers = queue.Queue()
            text = text.replace("To approve, say your PIN. Otherwise, say no.",
                                "To approve, press **Enter PIN**. Otherwise, press **No**.")
            self.channel.post(text, view_for=(self.asker, self.pin_answers))
        else:
            self.channel.post(text)

    def chime(self):
        pass

    def listen(self, wait_seconds=None, quiet=False):
        answers = self.pin_answers
        if answers is None:
            return ""
        try:
            return answers.get(timeout=PIN_WAIT)
        except queue.Empty:
            self.channel.post("I didn't get a PIN in time.")
            return ""
        finally:
            self.pin_answers = None


# --------------------------------------------------------------------------- Discord itself

def _make_client(users, make_brain):
    import discord

    approver = _approver()

    class PinModal(discord.ui.Modal, title="Approve with your PIN"):
        code = discord.ui.TextInput(label="PIN", placeholder="Only you see this", min_length=4, max_length=8)

        def __init__(self, answers, view):
            super().__init__(timeout=PIN_WAIT)
            self.answers, self.view = answers, view

        async def on_submit(self, interaction):
            self.answers.put(str(self.code.value))
            await self.view.finish(interaction)

    class PinView(discord.ui.View):
        """The Enter PIN / No buttons. Only the person who asked can press them."""

        def __init__(self, user_id, answers):
            super().__init__(timeout=PIN_WAIT)
            self.user_id, self.answers = user_id, answers

        async def interaction_check(self, interaction):
            if interaction.user.id != self.user_id:
                await interaction.response.send_message("Only the person who asked can approve this.", ephemeral=True)
                return False
            return True

        async def finish(self, interaction):
            for item in self.children:
                item.disabled = True
            self.stop()
            await interaction.response.edit_message(view=self)

        @discord.ui.button(label="Enter PIN", style=discord.ButtonStyle.primary, emoji="🔒")
        async def enter(self, interaction, button):
            await interaction.response.send_modal(PinModal(self.answers, self))

        @discord.ui.button(label="No", style=discord.ButtonStyle.secondary)
        async def no(self, interaction, button):
            self.answers.put("")
            await self.finish(interaction)

    class Channel:
        """What Chat needs, for a Discord channel: called from Chat's thread, run on Discord's loop."""

        def __init__(self, client, channel):
            self.client, self.channel = client, channel

        def _run(self, coroutine):
            try:
                return asyncio.run_coroutine_threadsafe(coroutine, self.client.loop).result(timeout=30)
            except Exception as e:
                print(f"(couldn't post on Discord: {e.__class__.__name__}: {e})")

        def post(self, text, view_for=None, audio=None):
            async def send():
                if view_for:  # buttons are made on Discord's loop, which runs them
                    await self.channel.send(text, view=PinView(*view_for))
                elif audio:  # Discord plays an .ogg attachment inline
                    await self.channel.send(text, file=discord.File(io.BytesIO(audio), "jarvis.ogg"))
                else:
                    await self.channel.send(text)
            self._run(send())

        def typing(self):
            async def once():
                await self.channel.typing()  # "Jarvis is typing..." for about 10 seconds
            self._run(once())

    class Client(discord.Client):
        def __init__(self):
            super().__init__(intents=discord.Intents.default())  # no privileged intents needed
            self.chats = {}
            self.reported = False

        async def on_ready(self):
            if not self.reported:
                self.reported = True
                print(f"Discord: signed in as {self.user}. To add it to a server: "
                      f"https://discord.com/oauth2/authorize?client_id={self.user.id}&scope=bot&permissions=3072")

        async def on_message(self, message):
            await handle(self, message)

        async def broadcast(self, text):
            for user_id in users:
                try:
                    user = self.get_user(user_id) or await self.fetch_user(user_id)
                    for part in split(text):
                        await user.send(part)
                except Exception as e:
                    print(f"(couldn't send a Discord reminder to {user_id}: {e.__class__.__name__})")

    async def handle(client, message):
        if message.author.bot or client.user is None:
            return
        direct = isinstance(message.channel, discord.DMChannel)
        if not direct and client.user not in message.mentions:
            return  # in a server, only messages that @mention Jarvis
        if message.author.id not in users:
            print(f"(Discord: refused a message from {message.author} ({message.author.id}); "
                  "add their ID to JARVIS_DISCORD_USERS to allow them)")
            await message.channel.send(f"Sorry, I only talk to the people I know. Your Discord user ID is "
                                       f"{message.author.id}: add it to JARVIS_DISCORD_USERS to use me.")
            return
        text = re.sub(rf"<@!?{client.user.id}>", "", message.content).strip()
        voice = next((a for a in message.attachments
                      if a.is_voice_message() or (a.content_type or "").startswith("audio/")), None)
        audio = None
        if voice is not None and not text:
            trouble = voice_trouble(voice.duration, voice.size)
            if trouble:
                await message.channel.send(trouble)
                return
            audio = await voice.read()
        if not text and audio is None:
            return
        chat = client.chats.get(message.channel.id)
        if chat is None:
            chat = client.chats[message.channel.id] = Chat(Channel(client, message.channel), make_brain, approver)
        notice = chat.receive(text, message.author.id, audio)
        if notice:
            await message.channel.send(notice)

    return Client()


_shared_approver = []


def _approver():
    """One approval.VoicePin for the whole bot, so the lockout counts across chats and reconnects."""
    if not _shared_approver:
        pin = approval.pin_from_env()
        _shared_approver.append(approval.VoicePin(pin, None) if pin else None)
    return _shared_approver[0]


def check_settings():
    """What's missing, or None."""
    if not TOKEN:
        return "set JARVIS_DISCORD_TOKEN (from the Discord developer portal)"
    try:
        import discord  # noqa: F401
    except ImportError:
        return "pip install -r requirements-discord.txt"
    return None


def start(brain_kind="auto", reminders_too=False):
    """Run the bot in the background (from jarvis.py). Returns a status line."""
    trouble = check_settings()
    if trouble:
        return f"Discord: off ({trouble})"
    users = allowed_users()
    current = [None]  # the running client (a new one after each failed start)

    def run():
        import discord
        said = False
        while True:
            client = current[0] = _make_client(users, lambda: brains.make_brain(brain_kind))
            try:
                client.run(TOKEN, log_handler=None)  # reconnects by itself once it's connected
                return
            except discord.LoginFailure:
                print("Discord: stopped. Discord rejected JARVIS_DISCORD_TOKEN. Copy it again from the developer portal.")
                return
            except Exception as e:  # e.g. no internet yet after a power cut: keep trying
                if not said:
                    print(f"(can't reach Discord: {e.__class__.__name__}; will keep trying)")
                    said = True
                time.sleep(30)

    threading.Thread(target=run, daemon=True).start()
    if reminders_too:
        before = tools.notify

        def notify(message):
            before(message)
            client = current[0]
            if client is not None and client.is_ready():
                asyncio.run_coroutine_threadsafe(client.broadcast(f"🔔 {message}"), client.loop)

        tools.notify = notify
    who = f"{len(users)} {'person' if len(users) == 1 else 'people'}" if users else \
          "nobody yet: message the bot to get your user ID, then set JARVIS_DISCORD_USERS"
    pin = "PIN in a private pop-up" if approval.pin_from_env() else "risky actions refused"
    missing = voicenotes.available()
    voice = f"; voice messages off: {missing}" if missing else \
            "; voice messages understood" + ("" if voice_replies() == "off" else " and answered out loud")
    return f"Discord: connecting ({who}; {pin}){', and sends reminders' if reminders_too else ''}{voice}"


def main():
    parser = argparse.ArgumentParser(description="Talk to Jarvis on Discord")
    parser.add_argument("--brain", choices=["auto", "claude", "ollama"], default=os.getenv("JARVIS_BRAIN", "auto"))
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    trouble = check_settings()
    if trouble:
        sys.exit(f"Can't start the Discord bot: {trouble}.")

    import alerts
    import reminders
    import sharing
    import smarthome
    tools.keyboard = False  # nobody at this computer's keyboard
    tools.notify = lambda message: print(f"🔔 {message}")
    brain = brains.make_brain(args.brain)  # every chat has its own, this one only looks at new email
    print(f"J.A.R.V.I.S. on Discord - brain: {brain.name}")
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
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        print("\nGoodbye.")


if __name__ == "__main__":
    main()
