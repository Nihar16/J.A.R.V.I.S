"""Knowing who's talking. The voice model itself is stubbed (it needs sherpa-onnx); this checks what
Jarvis does with the answer: the prompt, reminders, and who may approve with a spoken PIN."""

import datetime as dt
import threading

import pytest

import approval
import brains
import reminders
import tools
import voiceid

SECOND = [0.0] * voiceid.SAMPLE_RATE  # plain lists: the tests run without numpy, as in CI


class FakeVoice:
    def __init__(self, *script):
        self.script, self.said, self.last_audio = list(script), [], None

    def speak(self, text):
        self.said.append(text)

    def chime(self):
        pass

    def listen(self, **kwargs):
        text, self.last_audio = self.script.pop(0)
        return text


@pytest.fixture
def known(monkeypatch, tmp_path):
    """Nihar and Asha are enrolled; a recording 'is' whoever's name is in its first sample's slot."""
    monkeypatch.setattr(voiceid, "PEOPLE_FILE", tmp_path / "voice_ids.json")
    monkeypatch.setattr(voiceid, "problem", lambda: None)
    monkeypatch.setattr(reminders, "REMINDERS_FILE", tmp_path / "reminders.json")
    monkeypatch.delenv("JARVIS_VOICE_ID_APPROVERS", raising=False)
    voiceid._save({"Nihar": [[0.0]], "Asha": [[0.0]]})
    voices = {}

    def recording(name, seconds=2):
        audio = [0.0] * int(seconds * voiceid.SAMPLE_RATE)
        voices[id(audio)] = name
        return audio

    monkeypatch.setattr(voiceid, "identify", lambda samples: voices.get(id(samples)))
    yield recording
    voiceid.typed()


def test_the_ai_is_told_who_is_talking(known):
    voiceid.notice(FakeVoice(("", None)))
    voice = FakeVoice()
    voice.last_audio = known("Nihar")
    assert voiceid.notice(voice) == "Nihar"
    assert "The person talking now is Nihar" in brains.system_prompt()
    voice.last_audio = known(None)  # a guest
    voiceid.notice(voice)
    assert "didn't recognize the voice" in brains.system_prompt()
    voiceid.typed()
    assert "talking now" not in brains.system_prompt() and "recognize the voice" not in brains.system_prompt()


def test_other_threads_never_see_the_voice_loops_speaker(known):
    voice = FakeVoice()
    voice.last_audio = known("Nihar")
    voiceid.notice(voice)
    seen = []
    worker = threading.Thread(target=lambda: seen.append((voiceid.speaker(), voiceid.prompt_hint())))
    worker.start()
    worker.join()
    assert seen == [(None, "")]  # e.g. a Telegram chat: not Nihar just because Nihar spoke at home


def test_reminders_say_whose_they_are(known, monkeypatch):
    voice = FakeVoice()
    voice.last_audio = known("Asha")
    voiceid.notice(voice)
    assert tools.run_tool("set_reminder", {"text": "feed the cat", "minutes_from_now": 5})[0].endswith("(for Asha).")
    items = reminders._load()
    items[0]["due"] = (dt.datetime.now() - dt.timedelta(seconds=5)).isoformat(timespec="seconds")
    reminders._save(items)
    said = []
    monkeypatch.setattr(tools, "notify", said.append)
    reminders.check()
    assert said == ["Reminder for Asha: feed the cat"]


def test_without_voice_id_nothing_changes(monkeypatch, tmp_path):
    monkeypatch.setattr(voiceid, "PEOPLE_FILE", tmp_path / "nobody.json")
    voice = FakeVoice()
    voice.last_audio = SECOND
    assert voiceid.notice(voice) is None
    assert voiceid.prompt_hint() == "" and voiceid.status_line() is None
    assert voiceid.check_approver(SECOND) is None  # no approvers set: anyone's PIN, as before


def pin_check(voice):
    return approval.VoicePin("4227", voice, check_speaker=lambda: voiceid.check_approver(voice.last_audio))


def test_only_approvers_pin_counts(known, monkeypatch):
    monkeypatch.setenv("JARVIS_VOICE_ID_APPROVERS", "nihar")
    voice = FakeVoice(("4 2 2 7", known("Asha")), ("4 2 2 7", known("Nihar")), ("4 2 2 7", known(None)))
    pin = pin_check(voice)
    assert pin("Unlock?") is False and "only take the PIN from Nihar" in voice.said[-1]  # right PIN, wrong voice
    assert pin("Unlock?") is True and voice.said[-1] == "Approved."
    assert pin("Unlock?") is False  # a voice nobody knows


def test_wrong_voices_count_towards_the_lockout(known, monkeypatch):
    monkeypatch.setenv("JARVIS_VOICE_ID_APPROVERS", "Nihar")
    voice = FakeVoice(*[("4 2 2 7", known("Asha"))] * approval.MAX_FAILURES, ("4 2 2 7", known("Nihar")))
    pin = pin_check(voice)
    for _ in range(approval.MAX_FAILURES):
        assert pin("Unlock?") is False
    assert pin("Unlock?") is False and "locked" in voice.said[-1]  # even Nihar has to wait now


def test_saying_no_still_declines_without_checking_the_voice(known, monkeypatch):
    monkeypatch.setenv("JARVIS_VOICE_ID_APPROVERS", "Nihar")
    voice = FakeVoice(("no", known("Asha")))
    assert pin_check(voice)("Unlock?") is False and voice.said[-1] == "Okay, I won't."


def test_enroll_and_remove(monkeypatch, tmp_path):
    monkeypatch.setattr(voiceid, "PEOPLE_FILE", tmp_path / "voice_ids.json")
    class Print(list):
        def tolist(self):
            return list(self)
    monkeypatch.setattr(voiceid, "voice_print", lambda samples: Print([float(len(samples))] * 4))
    assert voiceid.enroll("Nihar", [SECOND, SECOND[:100], SECOND + SECOND]) == 2  # too short skipped
    assert voiceid.people() == {"Nihar": [[16000.0] * 4, [32000.0] * 4]}  # numbers, never recordings
    voiceid.enroll("nihar", [SECOND])  # enrolling again replaces, whatever the capitals
    assert list(voiceid.people()) == ["nihar"]
    with pytest.raises(ValueError):
        voiceid.enroll("Asha", [SECOND[:100]])
    assert voiceid.remove("NIHAR") and voiceid.people() == {} and not voiceid.remove("Nihar")
