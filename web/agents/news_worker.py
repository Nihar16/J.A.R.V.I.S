#!/usr/bin/env python3
"""Jarvis news worker.

Reads feeds.json (one local outlet per country), fetches each RSS/Atom feed,
and writes news.json for the Jarvis UI. Uses only the Python standard library.

  python3 news_worker.py --feeds feeds.json --out news.json            # run once
  python3 news_worker.py --feeds feeds.json --out news.json --every 30 # loop, minutes
"""
import argparse, json, os, sys, time, html, re
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

UA = "Mozilla/5.0 (X11; Linux x86_64) JarvisNewsWorker/1.0"
ITEMS_PER_COUNTRY = 3
TIMEOUT = 15


def clean(text):
    text = html.unescape(re.sub(r"<[^>]+>", "", text or "")).strip()
    return re.sub(r"\s+", " ", text)[:220]


def safe_link(link):
    link = (link or "").strip()
    return link if link.startswith(("https://", "http://")) else ""


def parse(data):
    root = ET.fromstring(data)
    items = []
    # RSS 2.0 / RSS 0.9x
    for it in root.iter("item"):
        items.append({
            "title": clean(it.findtext("title")),
            "link": safe_link(it.findtext("link")),
            "time": (it.findtext("pubDate") or "").strip(),
        })
    # Atom
    if not items:
        ns = "{http://www.w3.org/2005/Atom}"
        for e in root.iter(ns + "entry"):
            link = e.find(ns + "link")
            items.append({
                "title": clean(e.findtext(ns + "title")),
                "link": safe_link(link.get("href") if link is not None else ""),
                "time": (e.findtext(ns + "updated") or e.findtext(ns + "published") or "").strip(),
            })
    return [i for i in items if i["title"]][:ITEMS_PER_COUNTRY]


def fetch(code, feed):
    try:
        req = urllib.request.Request(feed["url"], headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            items = parse(r.read())
        if not items:
            raise ValueError("no items")
        return code, {"source": feed["source"], "items": items}, None
    except Exception as e:  # noqa: BLE001 - one bad feed must not stop the rest
        return code, None, f"{code} {feed.get('source')}: {e}"


def run_once(feeds_path, out_path):
    feeds = {k: v for k, v in json.load(open(feeds_path, encoding="utf-8")).items() if not k.startswith("_")}
    countries, errors = {}, []
    with ThreadPoolExecutor(max_workers=12) as pool:
        for code, data, err in pool.map(lambda kv: fetch(*kv), feeds.items()):
            if data:
                countries[code] = data
            else:
                errors.append(err)
    out = {"updated": datetime.now(timezone.utc).isoformat(timespec="minutes"), "countries": countries, "errors": errors}
    tmp = out_path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False)
    os.replace(tmp, out_path)
    print(f"[{out['updated']}] {len(countries)}/{len(feeds)} countries updated", flush=True)
    for e in errors:
        print("  skipped:", e, flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--feeds", default="feeds.json")
    ap.add_argument("--out", default="news.json")
    ap.add_argument("--every", type=int, default=0, help="minutes between runs; 0 = run once")
    a = ap.parse_args()
    while True:
        try:
            run_once(a.feeds, a.out)
        except Exception as e:  # noqa: BLE001
            print("run failed:", e, file=sys.stderr, flush=True)
        if not a.every:
            break
        time.sleep(a.every * 60)


if __name__ == "__main__":
    main()
