"""
Shows Jarvis's reply as it streams in, and speaks it sentence by sentence.

Without streaming, Jarvis waits for the whole answer, then starts talking.
With it, the first sentence is spoken while the rest is still being written,
so replies feel almost instant.
"""

import queue
import re
import threading

SENTENCE_END = re.compile(r"(?<=[.!?])[\"')\]]*\s+")
MAX_WAIT_CHARS = 220  # speak a long sentence at a comma rather than waiting for its end


class Responder:
    def __init__(self, speak=None):
        self.speak = speak           # function that says text out loud, or None for text only
        self.on_line = False         # currently in the middle of a "🤖 Jarvis: ..." line?
        self.streamed = False
        self.pending = ""            # text not yet sent to the speaker
        if speak:
            self.sentences = queue.Queue()
            self.speaker = threading.Thread(target=self._speak_loop, daemon=True)
            self.speaker.start()

    # ---- callbacks for brain.chat()

    def text(self, chunk):
        if self.speak:  # the speaker gets the raw text; sentence splitting handles spacing
            self.pending += chunk
            self._send_finished_sentences()
        if not self.on_line:
            chunk = chunk.lstrip()
            if not chunk:
                return  # don't start a new line just for a space
            print("\n🤖 Jarvis: ", end="")
            self.on_line = True
        print(chunk, end="", flush=True)
        self.streamed = True

    def tool(self, name, args):
        if self.speak and self.pending.strip():  # text before a tool call is finished: say it now
            self.sentences.put(self.pending.strip())
            self.pending = ""
        if self.on_line:
            print()
            self.on_line = False
        print(f"   🔧 {name}({args})")

    # ---- end of the reply

    def finish(self, reply):
        """Call with brain.chat()'s return value. Blocks until Jarvis has finished speaking."""
        if not self.streamed:
            # nothing streamed (e.g. an error message): show and say it all at once
            print(f"\n🤖 Jarvis: {reply}\n")
            self.pending = reply
        else:
            print("\n")
        if self.speak:
            if self.pending.strip():
                self.sentences.put(self.pending.strip())
            self.pending = ""
            self.sentences.put(None)  # tells the speaker thread to stop
            self.speaker.join()

    def wait_until_quiet(self):
        """Block until everything sent so far has been spoken (e.g. before asking for a PIN)."""
        if self.speak:
            self.sentences.join()

    # ---- internals

    def _send_finished_sentences(self):
        parts = SENTENCE_END.split(self.pending)
        for sentence in parts[:-1]:
            if sentence.strip():
                self.sentences.put(sentence.strip())
        self.pending = parts[-1]
        if len(self.pending) > MAX_WAIT_CHARS and "," in self.pending:
            head, _, tail = self.pending.rpartition(",")
            self.sentences.put(head.strip() + ",")
            self.pending = tail

    def _speak_loop(self):
        while True:
            sentence = self.sentences.get()
            if sentence is None:
                self.sentences.task_done()
                return
            try:
                self.speak(sentence)
            except Exception as e:  # a speech hiccup shouldn't lose the rest of the reply
                print(f"\n(speech error: {e})")
            finally:
                self.sentences.task_done()
