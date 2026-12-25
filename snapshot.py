#!/usr/bin/env python3
"""Save what the FPL model can see before each deadline.

The odds feed keeps no history, so the only way to find out later whether the
projections were any good is to keep what they were built from. This script
saves one compressed bundle per window before each gameweek deadline:

    snapshots/gw17/T-48h.json.gz   T-24h   T-06h   T-02h

Each bundle holds the FPL game state (prices, flags, season stats), the odds
feed for the next six gameweeks, the predicted line-ups and the match-result /
over-under prices for the coming round. `backtest.py rebuild` in the
fpl-gameweek-analyst skill turns them back into projections and scores them.

Run it every hour; it does nothing unless a window is due and not yet saved.
Standard library only.

    python3 snapshot.py            # save if a window is due
    python3 snapshot.py --force    # save now, whatever the time to the deadline
"""
import argparse, csv, gzip, io, json, sys, time, urllib.error, urllib.request
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

WINDOWS = [48, 24, 6, 2]          # hours before the deadline; each is saved once
HORIZON = 6                       # gameweeks of the odds feed to keep, the model's own horizon
FPL = "https://fantasy.premierleague.com/api"
FEED = "https://www.fplrotationplanner.com/js/data"
MATCH_ODDS = "https://www.football-data.co.uk/fixtures.csv"
UA = {"User-Agent": "Mozilla/5.0"}


def fetch(url, required=True):
    err = None
    for _ in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                return r.read(), r.headers.get("Last-Modified")
        except (urllib.error.URLError, TimeoutError) as e:
            err = e
            time.sleep(3)
    if required:
        sys.exit(f"FATAL: could not fetch {url} -> {err}")
    print(f"WARN: optional source unavailable {url} -> {err}")
    return None, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="snapshots")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()

    boot = json.loads(fetch(f"{FPL}/bootstrap-static/")[0])
    now = datetime.now(timezone.utc)
    upcoming = [e for e in boot["events"]
                if datetime.fromisoformat(e["deadline_time"].replace("Z", "+00:00")) > now]
    if not upcoming:
        print("no deadline ahead: season over or not started")
        return
    ev = min(upcoming, key=lambda e: e["deadline_time"])
    gw = ev["id"]
    hours = (datetime.fromisoformat(ev["deadline_time"].replace("Z", "+00:00")) - now).total_seconds() / 3600
    due = [w for w in WINDOWS if hours <= w]
    if a.force:
        label = f"T-{max(0, round(hours)):02d}h-manual"
    elif due:
        label = f"T-{min(due):02d}h"
    else:
        print(f"GW{gw} deadline is {hours:.0f}h away; first window opens at {max(WINDOWS)}h")
        return
    path = Path(a.out) / f"gw{gw:02d}" / f"{label}.json.gz"
    if path.exists() and not a.force:
        print(f"GW{gw} {label} already saved ({hours:.1f}h to the deadline)")
        return

    odds = json.loads(fetch(f"{FEED}/player_odds_projections.json")[0])
    news = json.loads(fetch(f"{FEED}/ffs_team_news.json")[0])
    fixtures = json.loads(fetch(f"{FPL}/fixtures/")[0])
    raw, modified = fetch(MATCH_ODDS, required=False)

    keep = lambda fl: [f for f in fl if gw <= f.get("gameweek", gw) < gw + HORIZON]
    odds["players"] = [dict(p, fixtures=keep(p.get("fixtures", []))) for p in odds.get("players", [])]
    odds["teams"] = [dict(t, fixtures=keep(t.get("fixtures", []))) for t in odds.get("teams", [])]

    match_csv, match_updated = None, None
    if raw:
        text = raw.decode("utf-8-sig", "replace")
        rows = list(csv.reader(io.StringIO(text)))
        if rows and rows[0] and rows[0][0] == "Div":
            buf = io.StringIO()
            csv.writer(buf).writerows([rows[0]] + [r for r in rows[1:] if r and r[0] == "E0"])
            match_csv = buf.getvalue()
            if modified:
                try:
                    match_updated = parsedate_to_datetime(modified).astimezone(timezone.utc).isoformat()
                except (TypeError, ValueError):
                    pass

    bundle = {
        "schema": 1,
        "meta": {
            "gameweek": gw, "deadline": ev["deadline_time"], "fetched_at": now.isoformat(),
            "hours_to_deadline": round(hours, 2), "label": label,
            "odds_generated_at": odds.get("generated_at"), "odds_start_gameweek": odds.get("projection_start_gameweek"),
            "team_news_generated_at": news.get("generated_at"), "team_news_gameweek": news.get("gameweek"),
            "match_odds_updated": match_updated,
            "finished_gameweeks": [e["id"] for e in boot["events"] if e["finished"]],
        },
        "boot": {k: boot[k] for k in ("events", "teams", "game_config", "chips", "element_types", "elements") if k in boot},
        "fixtures": [{k: f.get(k) for k in ("id", "event", "team_h", "team_a", "kickoff_time", "finished",
                                            "team_h_score", "team_a_score")} for f in fixtures],
        "odds": odds, "team_news": news, "match_odds_csv": match_csv,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as fh:
        with gzip.GzipFile(fileobj=fh, mode="wb", compresslevel=9, mtime=0) as gz:
            gz.write(json.dumps(bundle, separators=(",", ":")).encode())
    live = sum(1 for p in odds["players"] for f in p["fixtures"]
               if f.get("gameweek") == gw and (f.get("goal") or {}).get("bookmaker_count"))
    print(f"saved {path} ({path.stat().st_size // 1024} kB): GW{gw}, {hours:.1f}h to the deadline, "
          f"{live} live goalscorer prices, match odds {'yes' if match_csv else 'NO'}")
    if news.get("gameweek") != gw:
        print(f"WARN: predicted line-ups are for GW{news.get('gameweek')}, not GW{gw}")


if __name__ == "__main__":
    main()
