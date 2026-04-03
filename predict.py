#!/usr/bin/env python3
from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any, List, Set

import requests


BASE = "https://www.fotmob.com"
LEAGUE_ID = 130
SEASON = 2025

OUT_DIR = Path(".").resolve()
DEBUG_DIR = OUT_DIR / "debug_samples"
DEBUG_DIR.mkdir(parents=True, exist_ok=True)

SLEEP_SECONDS = 0.7
TIMEOUT = 30


def get_html(url: str, session: requests.Session) -> str:
    headers = {
        "User-Agent": "Mozilla/5.0",
        "Accept": "text/html,application/xhtml+xml",
        "Referer": BASE + "/",
    }
    r = session.get(url, headers=headers, timeout=TIMEOUT)
    r.raise_for_status()
    return r.text


def extract_build_id(html: str) -> str:
    """
    Next.js pages include buildId in the __NEXT_DATA__ script.
    We just regex it out.
    """
    m = re.search(r'"buildId"\s*:\s*"([^"]+)"', html)
    if not m:
        raise RuntimeError("Could not find buildId in page HTML (no __NEXT_DATA__/buildId).")
    return m.group(1)


def get_next_data_json(path: str, query: str, build_id: str, session: requests.Session) -> dict:
    """
    path example: /leagues/130/fixtures/mls
    query example: ?season=2025
    Next data URL: /_next/data/<buildId><path>.json<query>
    """
    url = f"{BASE}/_next/data/{build_id}{path}.json{query}"
    headers = {"User-Agent": "Mozilla/5.0", "Accept": "application/json,text/plain,*/*", "Referer": BASE + path}
    r = session.get(url, headers=headers, timeout=TIMEOUT)
    r.raise_for_status()
    return r.json()


def find_match_ids_anywhere(obj):
    """
    Collect match IDs from keys commonly used by FotMob/Next.js payloads.
    Looks for: matchId, gameId, id (when match-like), and accepts str digits too.
    """
    ids = set()

    KEY_CANDIDATES = {"matchId", "matchID", "gameId", "match_id", "id"}

    def maybe_add(v):
        if isinstance(v, int) and v > 0:
            ids.add(v)
        elif isinstance(v, str) and v.isdigit():
            ids.add(int(v))

    def walk(x):
        if isinstance(x, dict):
            # If any candidate key exists, grab it
            for k in KEY_CANDIDATES:
                if k in x:
                    maybe_add(x[k])

            # Extra: some match objects store ids inside nested dicts
            for v in x.values():
                walk(v)

        elif isinstance(x, list):
            for v in x:
                walk(v)

    walk(obj)
    return sorted(ids)


def main() -> None:
    print(f"Output directory: {OUT_DIR}")

    session = requests.Session()

    # Use the fixtures page for the season you actually want
    page_path = f"/leagues/{LEAGUE_ID}/fixtures/mls"
    page_url = f"{BASE}{page_path}?season={SEASON}"

    print(f"Fetching page HTML: {page_url}")
    html = get_html(page_url, session=session)
    build_id = extract_build_id(html)
    print(f"buildId: {build_id}")

    print("Fetching Next.js data JSON for fixtures...")
    data = get_next_data_json(page_path, f"?season={SEASON}", build_id, session=session)

    # Always save the payload so you can inspect schema if needed
    with open(DEBUG_DIR / "fixtures_next_data.json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    match_ids = find_match_ids_anywhere(data)
    if not match_ids:
        raise RuntimeError(
            "No match IDs found in Next.js fixtures payload. "
            "Open debug_samples/fixtures_next_data.json and we’ll target the correct fields."
        )

    out_txt = OUT_DIR / "mls_2025_match_ids.txt"
    out_txt.write_text("\n".join(map(str, match_ids)) + "\n", encoding="utf-8")
    print(f"Found {len(match_ids)} match IDs -> {out_txt.name}")

    time.sleep(SLEEP_SECONDS)


if __name__ == "__main__":
    main()