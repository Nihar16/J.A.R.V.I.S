"""
Your Outlook / Microsoft 365 calendar, through Microsoft Graph: the same calendar tools as Google
("what's on today", "add the dentist on Friday at 3", "cancel my 4 o'clock").

Setup (see README):
    1. Register an app at https://entra.microsoft.com (App registrations -> New registration),
       for "personal Microsoft accounts and accounts in any organization", and under Authentication
       turn on "Allow public client flows". Copy its Application (client) ID.
    2. JARVIS_OUTLOOK_CLIENT_ID=<that ID>
    3. pip install -r requirements-outlook.txt, then run `python outlook.py` once: it shows a short
       code to enter at microsoft.com/devicelogin on any phone or computer. No browser is needed on
       the computer running Jarvis, so this works on a Raspberry Pi too.

Your login is saved in data/outlook_token.json. Only the calendar is used (permission
Calendars.ReadWrite); email can still come from Gmail at the same time.
"""

import datetime as dt
import os
import threading
import urllib.parse

import requests

from tools import DATA_DIR

CLIENT_ID = os.getenv("JARVIS_OUTLOOK_CLIENT_ID", "").strip()
TENANT = os.getenv("JARVIS_OUTLOOK_TENANT", "common").strip() or "common"  # or "consumers", or your org's id
GRAPH = os.getenv("JARVIS_GRAPH_URL", "https://graph.microsoft.com/v1.0").rstrip("/")
SCOPES = ["Calendars.ReadWrite"]  # MSAL adds offline_access, so the login lasts
TOKEN_FILE = DATA_DIR / "outlook_token.json"
MAX_EVENTS = 100
UTC = dt.timezone.utc
FIELDS = "id,subject,start,end,location,bodyPreview,isAllDay,isCancelled,isOrganizer,responseStatus"


def configured():
    return bool(CLIENT_ID)


def _parse(when, all_day):
    """Graph's {"dateTime": "2026-12-19T15:00:00.0000000", "timeZone": "UTC"} -> datetime (or date)."""
    text = when["dateTime"]
    if "." in text:  # Graph sends 7 decimal places; Python 3.10 reads at most 6
        text = text.split(".")[0]
    value = dt.datetime.fromisoformat(text)
    if value.tzinfo is None:
        if when.get("timeZone", "UTC") not in ("UTC", "Etc/UTC"):
            raise ValueError(f"unexpected time zone {when.get('timeZone')!r}")  # we always ask for UTC
        value = value.replace(tzinfo=UTC)
    if all_day:
        if value.time() == dt.time.min:
            return value.date()
        # An all-day event from another time zone, moved to UTC (e.g. 05:00 for New York):
        # the nearest midnight in local time is the day it's on.
        local = value.astimezone(dt.datetime.now().astimezone().tzinfo)
        return (local + dt.timedelta(hours=12)).date()
    return value


def _event(e):
    all_day = bool(e.get("isAllDay"))
    return {"id": e["id"], "title": e.get("subject") or "(no title)",
            "start": _parse(e["start"], all_day), "end": _parse(e["end"], all_day),
            "location": (e.get("location") or {}).get("displayName", ""),
            "description": e.get("bodyPreview", ""), "mine": bool(e.get("isOrganizer")),
            "declined": (e.get("responseStatus") or {}).get("response") == "declined",
            "cancelled": bool(e.get("isCancelled"))}


def _utc(value):
    """A timezone-aware datetime as Graph wants it: {"dateTime": ..., "timeZone": "UTC"}."""
    return {"dateTime": value.astimezone(UTC).replace(tzinfo=None).isoformat(timespec="seconds"), "timeZone": "UTC"}


class OutlookCalendar:
    """Same calendar methods as googleapps.GoogleBackend, so the same tools work."""

    def __init__(self):
        self._app = self._cache = None
        self._lock = threading.Lock()

    # ---- signing in

    def _msal(self):
        try:
            import msal
        except ImportError:
            raise RuntimeError("The Outlook package is missing. Run: pip install -r requirements-outlook.txt")
        if self._app is None:
            self._cache = msal.SerializableTokenCache()
            if TOKEN_FILE.exists():
                self._cache.deserialize(TOKEN_FILE.read_text(encoding="utf-8"))
            self._app = msal.PublicClientApplication(CLIENT_ID, authority=f"https://login.microsoftonline.com/{TENANT}",
                                                     token_cache=self._cache)
        return self._app

    def _save(self):
        if self._cache is not None and self._cache.has_state_changed:
            TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
            TOKEN_FILE.write_text(self._cache.serialize(), encoding="utf-8")
            try:
                os.chmod(TOKEN_FILE, 0o600)  # it lets anyone with the file into your calendar
            except OSError:
                pass

    def _token(self):
        with self._lock:
            app = self._msal()
            accounts = app.get_accounts()
            result = app.acquire_token_silent(SCOPES, account=accounts[0]) if accounts else None
            self._save()
        if not result or "access_token" not in result:
            raise RuntimeError("Outlook isn't signed in yet. Run `python outlook.py` once to sign in.")
        return result["access_token"]

    def sign_in(self):
        """Device-code sign-in: prints a code to enter on any phone or computer."""
        app = self._msal()
        flow = app.initiate_device_flow(scopes=SCOPES)
        if "user_code" not in flow:
            raise RuntimeError(f"Microsoft didn't start the sign-in: {flow.get('error_description', flow)}")
        print("\n🔑 " + flow["message"])
        result = app.acquire_token_by_device_flow(flow)  # waits until you've signed in
        if "access_token" not in result:
            raise RuntimeError(f"Sign-in failed: {result.get('error_description', result.get('error'))}")
        self._save()
        return result

    # ---- talking to Microsoft Graph

    def _call(self, method, path, retry=True, **kwargs):
        url = path if path.startswith("http") else GRAPH + path
        headers = {"Authorization": f"Bearer {self._token()}",
                   "Prefer": 'outlook.timezone="UTC"'}  # every time comes back in UTC: no zone names to map
        r = requests.request(method, url, headers=headers, timeout=20, **kwargs)
        if r.status_code == 401 and retry:  # token expired between the cache check and the call
            return self._call(method, path, retry=False, **kwargs)
        if r.status_code == 404:
            raise ValueError("No event with that id. Use list_events to find the right id.")
        if r.status_code >= 400:
            try:
                message = r.json()["error"]["message"]
            except Exception:
                message = r.text[:200]
            raise RuntimeError(f"Outlook calendar error {r.status_code}: {message}")
        return r.json() if r.content else None

    @staticmethod
    def _id(event_id):
        return urllib.parse.quote(event_id, safe="")  # Outlook ids can contain / + =

    # ---- calendar (the same as GoogleBackend)

    def list_events(self, start, end, query=None):
        params = {"startDateTime": start.astimezone(UTC).isoformat(), "endDateTime": end.astimezone(UTC).isoformat(),
                  "$orderby": "start/dateTime", "$top": 50, "$select": FIELDS}
        page = self._call("GET", "/me/calendarView", params=params)
        events = []
        while True:
            events += [e for e in page.get("value", []) if not e.get("isCancelled")]
            link = page.get("@odata.nextLink")
            if not link or len(events) >= MAX_EVENTS:
                break
            page = self._call("GET", link)
        found = [_event(e) for e in events[:MAX_EVENTS]]
        if query:
            q = query.lower()
            found = [e for e in found if q in (e["title"] + " " + e["location"]).lower()]
        return found

    def create_event(self, title, start, end, location="", attendees=()):
        body = {"subject": title, "start": _utc(start), "end": _utc(end)}
        if location:
            body["location"] = {"displayName": location}
        if attendees:  # Outlook emails each of them an invitation
            body["attendees"] = [{"emailAddress": {"address": a}, "type": "required"} for a in attendees]
        return _event(self._call("POST", "/me/events", json=body))

    def get_event(self, event_id):
        return _event(self._call("GET", f"/me/events/{self._id(event_id)}", params={"$select": FIELDS}))

    def delete_event(self, event_id):
        # For a meeting you organized, Outlook sends the attendees a cancellation.
        self._call("DELETE", f"/me/events/{self._id(event_id)}")


def status_line():
    if not configured():
        return None
    return "Outlook" + ("" if TOKEN_FILE.exists() else " (not signed in yet: run python outlook.py)")


if __name__ == "__main__":
    # `python outlook.py` signs you in once and shows today's events.
    if not configured():
        raise SystemExit("Set JARVIS_OUTLOOK_CLIENT_ID first (see README).")
    calendar = OutlookCalendar()
    try:
        try:
            calendar._token()
            print("Already signed in.")
        except RuntimeError as e:
            if "missing" in str(e):
                raise
            calendar.sign_in()
        now = dt.datetime.now().astimezone()
        day_end = dt.datetime.combine(now.date() + dt.timedelta(days=1), dt.time.min, now.tzinfo)
        events = calendar.list_events(now, day_end)
    except (RuntimeError, requests.RequestException) as e:
        raise SystemExit(f"❌ {e}")
    print(f"\n✅ Outlook calendar connected. {len(events)} more event(s) today.")
    for e in events:
        print(f"- {e['start']:%H:%M} {e['title']}" if isinstance(e["start"], dt.datetime) else f"- (all day) {e['title']}")
