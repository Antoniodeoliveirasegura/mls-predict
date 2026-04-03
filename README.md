# MLS Predictor

A web scraper and match prediction tool for Major League Soccer (MLS) using data from FotMob.

## What It Does

- **`predict.py`** — scrapes MLS 2025 fixtures and match IDs from FotMob using Next.js internal API endpoints
- **`playerstats.py`** — pulls per-match player statistics for each game in the season and outputs a CSV

## Usage

```bash
# Scrape fixtures and match IDs
python3 predict.py

# Pull player stats for all matches
python3 playerstats.py
```

Debug samples are saved to `debug_samples/` for inspection.

## Setup

```bash
pip install requests pandas
```

> **Note:** FotMob's `buildId` in `playerstats.py` may need to be updated periodically as their Next.js build rotates. Run `predict.py` first to get the latest build ID from the HTML.

## Data

- `mls_2025_match_ids.txt` — scraped match IDs for the 2025 MLS season
- `debug_samples/` — raw JSON responses for debugging
