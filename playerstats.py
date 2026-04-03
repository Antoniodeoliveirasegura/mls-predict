#!/usr/bin/env python3
from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple
from urllib.parse import urlparse

import pandas as pd
import requests

BASE = "https://www.fotmob.com"
BUILD_ID = "OMb0yUDgqS6-RxRfB9w6m"   # you printed this successfully
SLEEP_SECONDS = 1.2                # keep polite; increase if needed
TIMEOUT = 30

FIXTURES_JSON = Path("debug_samples/fixtures_next_data.json")
OUT_CSV = Path("mls_2025_players_match_stats.csv")
DEBUG_DIR = Path("debug_samples")
DEBUG_DIR.mkdir(parents=True, exist_ok=True)
MAX_DEBUG_MATCHES = 5


def get_json(url: str, session: requests.Session, referer: Optional[str] = None) -> dict:
    headers = {
        "User-Agent": "Mozilla/5.0",
        "Accept": "application/json,text/plain,*/*",
        "Referer": referer or BASE + "/",
    }
    r = session.get(url, headers=headers, timeout=TIMEOUT)
    r.raise_for_status()
    return r.json()


def extract_match_paths_from_fixtures(obj: Any) -> List[str]:
    """
    Pull likely match page paths from fixtures_next_data.json.

    FotMob commonly includes paths like:
      /matches/<matchId>/matchfacts/<...>
      /matches/<matchId>/live/<...>
    We’ll grab any string containing '/matches/<digits>/'.
    """
    paths: Set[str] = set()
    rx = re.compile(r"^/matches/\d+/.+")

    def walk(x: Any):
        if isinstance(x, dict):
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
        elif isinstance(x, str):
            s = x.strip()
            # allow full urls too
            if s.startswith("http"):
                p = urlparse(s).path
                if rx.match(p):
                    paths.add(p)
            else:
                if rx.match(s):
                    paths.add(s)

    walk(obj)
    return sorted(paths)


def next_data_url(path: str) -> str:
    """
    Build a Next.js data URL for a given page path.
    """
    return f"{BASE}/_next/data/{BUILD_ID}{path}.json"


def flatten_player_rows(next_json: dict) -> List[dict]:
    """
    Best-effort: find lineup/player blocks inside Next.js pageProps and flatten.
    We don’t assume exact schema — we search for dicts with keys like starters/subs.
    """
    rows: List[dict] = []

    # Next.js shape typically: {"pageProps": {...}, "query": {...}, ...}
    page_props = next_json.get("pageProps") if isinstance(next_json.get("pageProps"), dict) else next_json

    # Extract matchId from query or from nested objects
    match_id = None
    q = next_json.get("query")
    if isinstance(q, dict):
        for k in ("matchId", "id"):
            if k in q and str(q[k]).isdigit():
                match_id = int(q[k])

    # Walk to find lineup blocks
    def is_player_dict(d: dict) -> bool:
        return any(k in d for k in ("playerId", "id")) and any(k in d for k in ("name", "playerName"))

    def process_player(p: dict, side: str, team: Optional[str]):
        pid = p.get("playerId") or p.get("id")
        name = p.get("name") or p.get("playerName")
        minutes = p.get("minutes") or p.get("minsPlayed") or p.get("timePlayed")
        rating = p.get("rating") or p.get("fotmobRating")

        # Take scalar extras
        extras: Dict[str, Any] = {}
        for k, v in p.items():
            if k in {"playerId","id","name","playerName","minutes","minsPlayed","timePlayed","rating","fotmobRating"}:
                continue
            if isinstance(v, (str, int, float, bool)) or v is None:
                extras[k] = v

        row = {
            "match_id": match_id,
            "team": team,
            "side": side,
            "player_id": pid,
            "player_name": name,
            "minutes": minutes,
            "rating": rating,
        }
        row.update(extras)
        rows.append(row)

    def walk(x: Any):
        nonlocal match_id
        if isinstance(x, dict):
            # opportunistically grab match id if found
            if match_id is None:
                for k in ("matchId", "id"):
                    if k in x and isinstance(x[k], (int, str)) and str(x[k]).isdigit():
                        # weak heuristic: match ids tend to be 6-8 digits in modern FotMob
                        if len(str(x[k])) >= 4:
                            match_id = int(x[k])

            # detect lineup-like blocks
            keys = set(x.keys())
            if {"starters", "subs"} & keys or {"bench"} & keys:
                # try to infer team/side if present
                side = x.get("side") if isinstance(x.get("side"), str) else "unknown"
                team = x.get("teamName") or x.get("name")
                # starters
                for bucket in ("starters", "subs", "bench", "players"):
                    plist = x.get(bucket)
                    if isinstance(plist, list):
                        for p in plist:
                            if isinstance(p, dict) and is_player_dict(p):
                                process_player(p, side, team)

            for v in x.values():
                walk(v)

        elif isinstance(x, list):
            for v in x:
                walk(v)

    walk(page_props)
    return rows


def main():
    if not FIXTURES_JSON.exists():
        raise SystemExit(f"Missing {FIXTURES_JSON}. Make sure you saved fixtures_next_data.json.")

    fixtures = json.loads(FIXTURES_JSON.read_text(encoding="utf-8"))
    match_paths = extract_match_paths_from_fixtures(fixtures)
    print(f"Found {len(match_paths)} match page paths inside fixtures payload")

    if not match_paths:
        raise SystemExit("No match paths found. We’ll need to extract them differently from your fixtures JSON.")

    session = requests.Session()
    all_rows: List[dict] = []
    debug_saved = 0

    for i, path in enumerate(match_paths, start=1):
        url = next_data_url(path)
        try:
            data = get_json(url, session=session, referer=BASE + path)

            if debug_saved < MAX_DEBUG_MATCHES:
                (DEBUG_DIR / f"match_next_{i}.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
                debug_saved += 1

            rows = flatten_player_rows(data)
            all_rows.extend(rows)

            print(f"[{i}/{len(match_paths)}] {path}: +{len(rows)} player rows (total={len(all_rows)})")

        except requests.HTTPError as e:
            print(f"[{i}/{len(match_paths)}] {path}: HTTP error: {e}")
        except Exception as e:
            print(f"[{i}/{len(match_paths)}] {path}: error: {e}")

        time.sleep(SLEEP_SECONDS)

    if not all_rows:
        raise SystemExit("No player rows extracted. Open debug_samples/match_next_1.json and we’ll target the exact schema.")

    df = pd.DataFrame(all_rows).dropna(axis=1, how="all")
    df.to_csv(OUT_CSV, index=False)
    print(f"Saved -> {OUT_CSV} (rows={len(df)}, cols={len(df.columns)})")


if __name__ == "__main__":
    main()