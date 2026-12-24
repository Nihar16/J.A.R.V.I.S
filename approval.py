"""
Approve risky actions (unlocking a door, sending an email...) by saying a PIN.

Set JARVIS_VOICE_PIN (4 to 8 digits). In hands-free modes (--wake and --always-on), when Jarvis
wants to do something risky it describes the action, beeps, and listens:
say the PIN to approve, or say "no" (or nothing) to cancel.

- The PIN is checked here, in Python. It's never sent to the AI or written to the log.
- One try per request. After 3 wrong PINs in 10 minutes, PIN approval locks for 10 minutes.
- Anyone in the room can hear you say it, so use it for convenience, not as strong security.
"""

import hmac
import os
import re
import time

WORDS = {"zero": 0, "oh": 0, "o": 0, "one": 1, "two": 2, "to": 2, "too": 2, "three": 3, "four": 4,
         "for": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11,
         "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16,
         "seventeen": 17, "eighteen": 18, "nineteen": 19}
TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70,
        "eighty": 80, "ninety": 90}
SMALL_WORDS = {"to", "too", "for", "o", "oh"}  # only digits next to other numbers ("oh no" isn't a PIN)

MAX_FAILURES = 3
WINDOW = 10 * 60   # seconds in which MAX_FAILURES wrong PINs cause a lock-out
LOCKOUT = 10 * 60  # seconds


def spoken_digits(text):
    """Pull the digits out of what Whisper heard.
    "1234", "1, 2, 3, 4.", "one two three four", "twelve thirty-four" -> "1234"."""
    tokens = re.findall(r"\d+|[a-z]+", text.lower().replace("-", " "))
    is_number = [t.isdigit() or t in TENS or (t in WORDS and t not in SMALL_WORDS) for t in tokens]
    digits, i = [], 0
    while i < len(tokens):
        t = tokens[i]
        near_number = (i > 0 and is_number[i - 1]) or (i + 1 < len(tokens) and is_number[i + 1])
        if t.isdigit():
            digits.append(t)
        elif t in TENS:
            value = TENS[t]
            nxt = tokens[i + 1] if i + 1 < len(tokens) else ""
            if nxt in WORDS and 0 < WORDS[nxt] < 10 and nxt not in SMALL_WORDS:
                value += WORDS[nxt]  # "thirty four" -> 34
                i += 1
            digits.append(str(value))
        elif t in WORDS and (t not in SMALL_WORDS or near_number):
            digits.append(str(WORDS[t]))
        i += 1
    return "".join(digits)


def pin_from_env():
    """The configured PIN, or None. Prints a warning if it's set but unusable."""
    pin = os.getenv("JARVIS_VOICE_PIN", "").strip()
    if not pin:
        return None
    if not re.fullmatch(r"\d{4,8}", pin):
        print("(JARVIS_VOICE_PIN must be 4 to 8 digits, so spoken approval is off.)")
        return None
    return pin


class VoicePin:
    """Use as tools.approve: called with the question, returns True to go ahead."""

    def __init__(self, pin, voice, before_speaking=lambda: None, clock=time.monotonic, check_speaker=None):
        self.pin = pin
        self.voice = voice
        # check_speaker(): None if whoever just said the PIN may approve, else the reason they may not
        # (voice ID: only some people's PIN counts). Checked before the PIN, so it gives nothing away.
        self.check_speaker = check_speaker
        self.before_speaking = before_speaking  # e.g. let Jarvis finish its current sentence first
        self.clock = clock
        self.failures = []       # times of recent wrong PINs
        self.locked_until = 0.0

    def __call__(self, question):
        self.before_speaking()
        print(f"\n⚠️  {question}")
        now = self.clock()
        if now < self.locked_until:
            minutes = max(1, round((self.locked_until - now) / 60))
            self.voice.speak(f"PIN approval is locked for {minutes} more minute{'s' * (minutes != 1)} "
                             "after too many wrong tries, so I won't do that.")
            print("   (refused: PIN approval is locked)")
            return False

        self.voice.speak(question + " To approve, say your PIN. Otherwise, say no.")
        self.voice.chime()
        heard = self.voice.listen(wait_seconds=8.0, quiet=True)  # never printed: it may be the PIN
        digits = spoken_digits(heard)

        if not digits:
            self.voice.speak("Okay, I won't.")
            print("   (declined)")
            return False
        refusal = self.check_speaker() if self.check_speaker else None
        if refusal:
            self.failures = [t for t in self.failures if now - t < WINDOW] + [now]  # counts like a wrong PIN
            if len(self.failures) >= MAX_FAILURES:
                self.failures.clear()
                self.locked_until = now + LOCKOUT
            print("   (refused: not a voice allowed to approve)")
            self.voice.speak(refusal)
            return False
        if hmac.compare_digest(digits, self.pin):
            self.failures.clear()
            self.voice.speak("Approved.")
            print("   (approved by PIN)")
            return True

        self.failures = [t for t in self.failures if now - t < WINDOW] + [now]
        print("   (refused: wrong PIN)")
        if len(self.failures) >= MAX_FAILURES:
            self.failures.clear()
            self.locked_until = now + LOCKOUT
            self.voice.speak("That's not the right PIN. PIN approval is now locked for ten minutes.")
        else:
            self.voice.speak("That's not the right PIN, so I won't do it.")
        return False
