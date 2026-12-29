"""
Jarvis's "hands": the actions the AI is allowed to take.

To add a new ability:
  1. Write a normal Python function that returns a string.
  2. Decorate it with @tool(description, parameters).
That's it - both the Claude brain and the Ollama brain pick it up automatically.
"""

import datetime
import json
import os
import platform
import shutil
import subprocess
import sys
import threading
import urllib.parse
import webbrowser
from pathlib import Path

import requests

DATA_DIR = Path(__file__).parent / "data"
DATA_DIR.mkdir(exist_ok=True)
MEMORY_FILE = DATA_DIR / "memory.json"
NOTES_FILE = DATA_DIR / "notes.md"

OS = platform.system()  # "Windows", "Darwin" (macOS) or "Linux"

# jarvis.py replaces these in voice mode so timers and safety checks speak out loud
notify = lambda message: print(f"\n🔔 {message}\n> ", end="", flush=True)
announce = lambda question: None
keyboard = True  # False when running always-on (e.g. on a Raspberry Pi): nobody can type "y"
approve = None   # set to approval.VoicePin when JARVIS_VOICE_PIN is set in a hands-free mode
# Per-thread overrides: a Telegram chat sets local.approve so risky actions are approved in that
# chat (or refused when it's None), never by the voice PIN or the keyboard of the computer.
local = threading.local()



def claim(job):
    """Several Jarvises can run on one computer (the voice, the website, a bot), but some jobs need only one of them.
    Returns something to hold on to while this one does the job, or None while another one does. It ends with
    close(), or when this program stops, however that happens."""
    try:
        handle = open(DATA_DIR / f"{job}.lock", "ab")
    except OSError:  # read-only, or a program like OneDrive is busy with it: carry on as if alone
        return open(os.devnull, "ab")
    try:
        if OS == "Windows":
            import msvcrt
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except (BlockingIOError, PermissionError):
        handle.close()
        return None
    except OSError:
        pass  # a disk that can't do this, like some network drives: carry on as if alone
    return handle


TOOLS = {}  # name -> {"description", "parameters", "func"}


def tool(description, parameters=None, optional=()):
    """Register a function as a tool the AI can call.
    Parameters listed in `optional` may be left out (give them a default in the function)."""
    parameters = parameters or {}

    def decorator(func):
        TOOLS[func.__name__] = {
            "description": description,
            "parameters": {
                "type": "object",
                "properties": parameters,
                "required": [p for p in parameters if p not in optional],
            },
            "func": func,
        }
        return func

    return decorator


def run_tool(name, args):
    """Run a tool by name. Always returns (text, is_error)."""
    if name not in TOOLS:
        return f"Unknown tool: {name}", True
    if isinstance(args, str):  # some local models send arguments as a JSON string
        try:
            args = json.loads(args) if args.strip() else {}
        except json.JSONDecodeError:
            return f"Could not parse arguments: {args}", True
    problem = validate(name, args or {})
    if problem:
        return f"INVALID_INPUT for {name}: {problem}. Please call it again with valid arguments.", True
    try:
        return str(TOOLS[name]["func"](**(args or {}))), False
    except NeedsKeyboard:
        return ("Not done: this action has to be approved, and Jarvis is running always-on without "
                "a keyboard or a voice PIN (JARVIS_VOICE_PIN). Tell the user to do it another way (for "
                "example in the Home Assistant or Gmail app), or to set up a voice PIN."), False
    except TypeError as e:
        return f"Bad arguments for {name}: {e}", True
    except Exception as e:  # report failures to the model instead of crashing
        return f"{name} failed: {e}", True


JSON_TYPES = {"string": str, "integer": int, "number": (int, float), "boolean": bool, "array": list, "object": dict}


def validate(name, args):
    """Check the AI's arguments against the tool's schema. Returns a problem description, or None if fine."""
    if not isinstance(args, dict):
        return "arguments must be an object"
    schema = TOOLS[name]["parameters"]
    for key in schema["required"]:
        if key not in args or args[key] in (None, ""):
            return f"missing required argument '{key}'"
    for key, value in args.items():
        spec = schema["properties"].get(key)
        if spec is None:
            return f"unknown argument '{key}'"
        expected = JSON_TYPES.get(spec.get("type"))
        if value is None or expected is None:
            continue
        if spec["type"] in ("integer", "number") and isinstance(value, bool):
            return f"'{key}' should be {'an' if spec['type'][0] in 'aeiou' else 'a'} {spec['type']}"
        if spec["type"] in ("integer", "number") and isinstance(value, str):
            try:  # small local models often send numbers as text: accept "60"
                args[key] = int(value) if spec["type"] == "integer" else float(value)
                continue
            except ValueError:
                article = "an" if spec["type"][0] in "aeiou" else "a"
                return f"'{key}' should be {article} {spec['type']}, got '{value}'"
        if not isinstance(value, expected):
            return f"'{key}' should be {'an' if spec['type'][0] in 'aeiou' else 'a'} {spec['type']}"
        if "enum" in spec and value not in spec["enum"]:
            return f"'{key}' must be one of {spec['enum']}"
    return None


def claude_tool_schemas(streaming=False):
    # With streaming, tool inputs arrive as they're generated (no server-side buffering);
    # validate() above then checks them before anything runs.
    return [
        {"name": n, "description": t["description"], "input_schema": t["parameters"],
         **({"eager_input_streaming": True} if streaming else {})}
        for n, t in TOOLS.items()
    ]


def ollama_tool_schemas():
    return [
        {"type": "function",
         "function": {"name": n, "description": t["description"], "parameters": t["parameters"]}}
        for n, t in TOOLS.items()
    ]


class NeedsKeyboard(Exception):
    """A risky action came up while nobody can approve it (always-on mode)."""


def confirm(question):
    """Ask the human before doing anything risky."""
    if hasattr(local, "approve"):  # e.g. a Telegram chat: only that chat can approve
        if local.approve:
            return local.approve(question)
        raise NeedsKeyboard()
    if approve:  # hands-free with a PIN: say the PIN to approve
        return approve(question)
    if not keyboard:
        print(f"\n⚠️  Refused (no keyboard to approve it): {question}")
        raise NeedsKeyboard()
    announce(question)
    answer = input(f"\n⚠️  {question} [y/N] ").strip().lower()
    return answer in ("y", "yes")


# --------------------------------------------------------------------------
# Memory
# --------------------------------------------------------------------------

def load_memories():
    if MEMORY_FILE.exists():
        return json.loads(MEMORY_FILE.read_text(encoding="utf-8"))
    return []


@tool("Save a lasting fact about the user (name, preferences, important details) so you remember it in future conversations.",
      {"fact": {"type": "string", "description": "The fact to remember, written as a full sentence."}})
def remember(fact):
    memories = load_memories()
    memories.append(fact)
    MEMORY_FILE.write_text(json.dumps(memories, indent=2), encoding="utf-8")
    return f"Remembered: {fact}"


@tool("Forget saved facts that contain the given text.",
      {"text": {"type": "string", "description": "Text to match in the facts to delete."}})
def forget(text):
    memories = load_memories()
    kept = [m for m in memories if text.lower() not in m.lower()]
    MEMORY_FILE.write_text(json.dumps(kept, indent=2), encoding="utf-8")
    return f"Forgot {len(memories) - len(kept)} fact(s)."


# --------------------------------------------------------------------------
# Everyday abilities
# --------------------------------------------------------------------------

@tool("Get the current local date and time.")
def get_datetime():
    return datetime.datetime.now().strftime("%A, %d %B %Y, %I:%M %p")


@tool("Get the current weather and today's forecast for a city.",
      {"city": {"type": "string", "description": "City name, e.g. 'Mumbai' or 'London'."}})
def get_weather(city):
    r = requests.get(f"https://wttr.in/{urllib.parse.quote(city)}", params={"format": "j1"}, timeout=10)
    r.raise_for_status()
    data = r.json()
    now = data["current_condition"][0]
    today = data["weather"][0]
    return (f"{city}: {now['weatherDesc'][0]['value']}, {now['temp_C']}°C "
            f"(feels like {now['FeelsLikeC']}°C), humidity {now['humidity']}%. "
            f"Today: low {today['mintempC']}°C, high {today['maxtempC']}°C.")


@tool("Look up a quick fact or definition from Wikipedia.",
      {"topic": {"type": "string", "description": "What to look up, e.g. 'Black hole'."}})
def lookup(topic):
    title = urllib.parse.quote(topic.replace(" ", "_"))
    r = requests.get(f"https://en.wikipedia.org/api/rest_v1/page/summary/{title}",
                     headers={"User-Agent": "jarvis-starter/1.0"}, timeout=10)
    if r.status_code == 404:
        return f"No Wikipedia article found for '{topic}'. Try web_search instead."
    r.raise_for_status()
    return r.json().get("extract", "No summary available.")


@tool("Open a web search for something in the user's browser.",
      {"query": {"type": "string", "description": "What to search for."}})
def web_search(query):
    webbrowser.open("https://duckduckgo.com/?q=" + urllib.parse.quote(query))
    return f"Opened a browser search for '{query}'."


@tool("Open a website in the user's browser.",
      {"url": {"type": "string", "description": "The website, e.g. 'youtube.com'."}})
def open_website(url):
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    webbrowser.open(url)
    return f"Opened {url}."


@tool("Open an application on the computer, e.g. 'notepad', 'calculator', 'spotify', 'Safari'.",
      {"name": {"type": "string", "description": "Application name."}})
def open_app(name):
    if OS == "Windows":
        # 'start' finds apps registered with Windows (notepad, calc, spotify, chrome...)
        subprocess.Popen(f'start "" "{name}"', shell=True)
    elif OS == "Darwin":
        result = subprocess.run(["open", "-a", name], capture_output=True, text=True)
        if result.returncode != 0:
            return f"Could not open '{name}': {result.stderr.strip()}"
    else:
        exe = shutil.which(name) or shutil.which(name.lower())
        if not exe:
            return f"Could not find an app called '{name}' on this system."
        subprocess.Popen([exe], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    return f"Opening {name}."


@tool("Set a short countdown timer (e.g. 'a 10 minute timer for the pasta'). It's forgotten if Jarvis "
      "restarts; for reminders at a clock time or anything longer, use set_reminder.",
      {"seconds": {"type": "integer", "description": "How many seconds from now."},
       "label": {"type": "string", "description": "What the reminder is for."}})
def set_timer(seconds, label):
    t = threading.Timer(int(seconds), lambda: notify(f"Reminder: {label}"))
    t.daemon = True
    t.start()
    return f"Timer set for {seconds} seconds: {label}."


@tool("Save a note to the user's notes file.",
      {"text": {"type": "string", "description": "The note."}})
def take_note(text):
    stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    with NOTES_FILE.open("a", encoding="utf-8") as f:
        f.write(f"- [{stamp}] {text}\n")
    return "Note saved."


@tool("Read back all the user's saved notes.")
def read_notes():
    return NOTES_FILE.read_text(encoding="utf-8") if NOTES_FILE.exists() else "No notes yet."


@tool("Get information about this computer: OS, CPU, memory, disk and battery.")
def system_info():
    info = [f"OS: {platform.system()} {platform.release()}", f"Python: {sys.version.split()[0]}",
            f"CPU cores: {os.cpu_count()}"]
    total, used, free = shutil.disk_usage(Path.home())
    info.append(f"Disk: {free // 2**30} GB free of {total // 2**30} GB")
    try:
        import psutil
        mem = psutil.virtual_memory()
        info.append(f"Memory: {mem.percent}% used of {mem.total // 2**30} GB")
        info.append(f"CPU usage: {psutil.cpu_percent(interval=0.5)}%")
        battery = psutil.sensors_battery()
        if battery:
            info.append(f"Battery: {battery.percent:.0f}% ({'charging' if battery.power_plugged else 'on battery'})")
    except ImportError:
        info.append("(install psutil for memory, CPU and battery details)")
    return "\n".join(info)


@tool("Run a terminal/shell command on the user's computer and return its output. "
      "The user is asked to approve every command before it runs.",
      {"command": {"type": "string", "description": "The exact command to run."}})
def run_command(command):
    if not confirm(f"Jarvis wants to run: {command}\n   Allow?"):
        return "The user declined to run this command."
    result = subprocess.run(command, shell=True, capture_output=True, text=True, timeout=60)
    output = (result.stdout + result.stderr).strip()
    return f"Exit code {result.returncode}\n{output[:4000] or '(no output)'}"
