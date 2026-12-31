"""
J.A.R.V.I.S. starter - run it with:

    python jarvis.py                  # text mode, picks Claude if signed in, else Ollama
    python jarvis.py --brain ollama   # force the local brain
    python jarvis.py --voice          # push-to-talk: press Enter, then speak
    python jarvis.py --wake           # hands-free: just say "Hey Jarvis"
    python jarvis.py --briefing       # print (or with --voice, speak) today's briefing and exit
    python jarvis.py --always-on      # hands-free with no keyboard, e.g. a Raspberry Pi (see pi/)
"""

import argparse
import os
import re
import sys

import alerts
import approval
import brains
import briefing
import googleapps
import multiroom
import reminders
import rooms
import sharing
import smarthome
import discord_bot
import telegram_bot
import tools
import voiceid
from responder import Responder

HELP = """Commands:
  /switch   swap between Claude and Ollama
  /reset    forget this conversation (saved memories stay)
  /memory   show what Jarvis remembers about you
  /briefing hear today's briefing
  /voice    turn spoken replies on/off (voice mode only)
  /pretend  demo house only: pretend your phone is somewhere (/pretend home),
            or that you walked into a room (/pretend room kitchen)
  /quit     exit"""

GOODBYES = {"goodbye", "goodbye jarvis", "bye jarvis", "shut down", "stop listening", "quit", "exit"}


current_reply = None  # the Responder for the reply in progress (a PIN prompt waits for it to finish)


def respond(brain, text, speak=None):
    """Ask the brain, showing (and speaking) the reply as it streams in."""
    global current_reply
    r = current_reply = Responder(speak)
    try:
        r.finish(brain.chat(text, on_text=r.text, on_tool=r.tool))
    finally:
        current_reply = None


def is_goodbye(text):
    return re.sub(r"[^a-z ]", "", text.lower()).strip() in GOODBYES


def wake_loop(brain, voice, say, always_on=False):
    """Hands-free mode: wait for "Hey Jarvis", answer, then allow a quick follow-up.
    always_on: "goodbye" just ends the conversation instead of quitting."""
    print('\n✨ Hands-free mode. Say "Hey Jarvis" followed by your request.')
    if not always_on:
        print('   Say "goodbye" or press Ctrl+C to quit.\n')
    while True:
        print('💤 Waiting for "Hey Jarvis"...')
        score = voice.wait_for_wake_word()
        if not multiroom.claim(score * getattr(voice, "wake_loudness", 1.0)):
            print("(another room heard you better, so it's answering)")
            continue
        print(f"✨ Wake word heard (confidence {score:.2f})")
        voice.chime()
        # don't drain: keeps "Hey Jarvis, turn on the lights" said in one breath
        text = voice.listen(drain=False)

        # keep the conversation going while the user keeps talking
        while text:
            print(f"🗣️  {voiceid.notice(voice) or 'You'}: {text}")  # who said it, if Jarvis knows their voice
            if is_goodbye(text):
                if not always_on:
                    say("Goodbye.")
                    return
                say("Goodbye for now.")
                break
            try:
                respond(brain, text, voice.speak)
            except Exception as e:  # always-on: one bad turn shouldn't take Jarvis down
                if not always_on:
                    raise
                print(f"(error: {e})")
                say("Sorry, something went wrong with that one.")
            # follow-up window: reply within a few seconds without saying the wake word again
            text = voice.listen(wait_seconds=float(os.getenv("JARVIS_FOLLOWUP_SECONDS", "4")),
                                quiet=True)
        print("(going back to sleep)\n")


def main():
    parser = argparse.ArgumentParser(description="Your personal Jarvis")
    parser.add_argument("--brain", choices=["auto", "claude", "ollama"],
                        default=os.getenv("JARVIS_BRAIN", "auto"))
    parser.add_argument("--voice", action="store_true", help="push-to-talk: press Enter, then speak")
    parser.add_argument("--wake", action="store_true", help='hands-free: say "Hey Jarvis" to talk')
    parser.add_argument("--briefing", action="store_true",
                        help="give today's briefing and exit (add --voice to hear it)")
    parser.add_argument("--always-on", action="store_true",
                        help="hands-free with no keyboard, for a Raspberry Pi or home server")
    args = parser.parse_args()
    if args.brain not in ("auto", "claude", "ollama"):
        parser.error(f"JARVIS_BRAIN must be auto, claude or ollama (got {args.brain!r})")
    if args.always_on:
        args.wake = True
        tools.keyboard = False  # risky actions are refused instead of waiting for a "y"

    # Windows terminals sometimes can't print emoji
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    brain = brains.make_brain(args.brain)

    if args.briefing:  # one-off mode for Task Scheduler / cron / launchd
        text = briefing.compose(brain)
        print(f"\n🤖 Jarvis: {text}\n")
        if args.voice:
            try:
                from tts import speak
                speak(text)
            except ImportError as e:
                print(f"(can't speak: missing {e.name}; see 'Talk to it' in the README)")
        return

    voice = None
    speak_replies = False
    if args.voice or args.wake:
        try:
            from voice import Voice
            voice = Voice(wake_word=args.wake)
            speak_replies = True
            import tts
            print(tts.prepare())  # loads (and the first time, downloads) the voice now, not mid-reply
        except ImportError as e:
            print(f"\nVoice needs extra packages (missing: {e.name}). See 'Talk to it' in the README.")
            if args.always_on:
                sys.exit(1)
            args.wake = False
            print("Continuing in text mode.\n")
        except Exception as e:  # no microphone, blocked permissions, failed download...
            print(f"\nCouldn't start voice: {e}")
            if args.always_on:
                sys.exit(1)  # the service restarts Jarvis in a few seconds (maybe the mic wasn't ready)
            args.wake = False
            print("Continuing in text mode.\n")

    def say(text):
        print(f"\n🤖 Jarvis: {text}\n")
        if voice and speak_replies:
            voice.speak(text)

    # timers announce themselves out loud, and safety checks tell you to look at the keyboard
    tools.notify = lambda msg: say(msg)
    pin = approval.pin_from_env() if args.wake else None
    if voice and pin:  # hands-free: approve risky actions by saying the PIN
        only = voiceid.approvers()  # with voice ID: only these people's spoken PIN counts
        tools.approve = approval.VoicePin(
            pin, voice, lambda: current_reply and current_reply.wait_until_quiet(),
            check_speaker=(lambda: voiceid.check_approver(getattr(voice, "last_audio", None))) if only else None)
    elif voice and tools.keyboard:
        tools.announce = lambda question: voice.speak("I need your confirmation on the keyboard. " + question)

    print(f"J.A.R.V.I.S. online - brain: {brain.name} ({brain.model})")
    print(smarthome.status_line())
    if rooms.status_line():
        print(rooms.status_line())
    print(googleapps.status_line())
    if voiceid.status_line():
        print(voiceid.status_line())
    shared = sharing.start()  # shared memory between rooms, if set up
    if shared:
        print(shared)
    if not (sharing.active and sharing.role == "satellite"):  # the main Jarvis keeps the reminders
        print(reminders.start_scheduler())
    calls = alerts.start(lambda: brain)
    if calls:
        print(calls)
    if discord_bot.TOKEN:  # and on Discord
        print(discord_bot.start(args.brain,
                                reminders_too=os.getenv("JARVIS_DISCORD_REMINDERS", "").strip() in ("1", "true", "yes")))
    if telegram_bot.TOKEN:  # text Jarvis from your phone too
        print(telegram_bot.start(args.brain,
                                 reminders_too=os.getenv("JARVIS_TELEGRAM_REMINDERS", "").strip() in ("1", "true", "yes")))
    if args.wake:
        print("Risky actions: approve by saying your PIN" if tools.approve else
              "Risky actions: refused (set JARVIS_VOICE_PIN to approve them by voice)" if args.always_on else
              "Risky actions: approve on the keyboard (or set JARVIS_VOICE_PIN to approve by voice)")
        line = multiroom.start()  # with JARVIS_ROOM: only the Jarvis that hears you best answers
        if line:
            print(line)
    # the scheduler asks for the brain each time, so /switch is respected
    scheduled = briefing.start_scheduler(lambda: brain, say)
    print(f"Daily briefing: {scheduled}" if scheduled else "Daily briefing: off (set JARVIS_BRIEFING_TIME=07:30 to turn it on)")

    if args.wake:
        say("Jarvis is online." if args.always_on else "Good to see you. Say hey Jarvis whenever you need me.")
        try:
            wake_loop(brain, voice, say, always_on=args.always_on)
        except KeyboardInterrupt:
            print("\nGoodbye.")
        voice.close()
        return

    print(HELP)
    if voice:
        print("\nPress Enter (empty line) to talk, or type a message.")
    say("Good to see you. How can I help?")

    while True:
        try:
            text = input("> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break

        if not text and voice:
            text = voice.listen()
            if not text:
                print("(didn't catch that)")
                continue
            print(f"🗣️  {voiceid.notice(voice) or 'You'}: {text}")
        else:
            voiceid.typed()  # typed, so no voice to go by
        if not text:
            continue

        command = text.lower()
        if command in ("/quit", "/exit") or is_goodbye(text):
            say("Goodbye.")
            break
        if command == "/help":
            print(HELP)
            continue
        if command == "/reset":
            brain.reset()
            print("Conversation cleared.")
            continue
        if command == "/memory":
            memories = tools.load_memories()
            print("\n".join(f"- {m}" for m in memories) if memories else "Nothing remembered yet.")
            continue
        if command == "/briefing":
            print("(gathering your briefing...)")
            say(briefing.compose(brain))
            continue
        if command.startswith("/pretend"):
            place = text[len("/pretend"):].strip()
            if not isinstance(smarthome.home, smarthome.DemoHome):
                print("/pretend only works with the demo house (HA_URL=demo).")
            elif not place:
                print("Usage: /pretend home  (or work, gym, away), or /pretend room kitchen  (or bedroom, hallway)")
            elif place.lower().startswith("room "):
                try:
                    print(f"(motion in the {smarthome.home.walk_into(place[5:].strip())})")
                    for _ in range(rooms.SETTLE):  # don't wait for the background checks
                        moved = rooms.check() if rooms.following else None
                    if moved:
                        print(f"   🚶 {moved}")
                except ValueError as e:
                    print(e)
            else:
                try:
                    print(f"(your phone is now at: {smarthome.home.move(place)})")
                    reminders.check_places()  # don't wait for the next background check
                except ValueError as e:
                    print(e)
            continue
        if command == "/voice":
            speak_replies = not speak_replies
            print(f"Spoken replies {'on' if speak_replies else 'off'}.")
            continue
        if command == "/switch":
            try:
                brain = brains.OllamaBrain() if isinstance(brain, brains.ClaudeBrain) else brains.ClaudeBrain()
                print(f"Switched to {brain.name} ({brain.model}).")
            except Exception as e:
                print(f"Couldn't switch brains: {e}")
            continue

        try:
            respond(brain, text, voice.speak if voice and speak_replies else None)
        except KeyboardInterrupt:
            print("\n(stopped)\n")

    if voice:
        voice.close()


if __name__ == "__main__":
    main()
