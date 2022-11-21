# pulls my GitHub numbers into card/stats.json for the card
# Abdulrahman Suleiman, 2022
#
# repos / repos_public   repos I own, no forks. private ones only show up when
#                        the workflow has STATS_TOKEN, and only as a count
# languages              bytes per language over those repos (linguist)
# commits                commit contributions from 2022 (when I opened this
#                        account) to now, one year per query
# added / deleted / loc  my own commits on each default branch
# hours                  those same commits by hour of day, Nigeria time
# week_added / _deleted  the same, only for commits since Sunday (UTC), the
#                        same week the contribution calendar uses
# weeks, year_total      the contribution calendar from my profile
# streak, streak_best    days in a row with something in the calendar
# latest                 last public repo I pushed to (not this one)
#
# loc is the slow part, it walks every commit. so each repo is cached in
# card/loc.json under a hash of its name + the head sha it was walked at.
# unchanged repo = no API calls, and private names never land in this repo.
# if one part fails the old value stays and the run says so.
#
#   GITHUB_TOKEN=... python tools/fetch_stats.py


from __future__ import annotations

import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "card"       # checked out from the card branch by the workflow
STATS = CACHE / "stats.json"
LOC = CACHE / "loc.json"

LOGIN = os.environ.get("GH_LOGIN", "Realavdulmouhd")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
ENDPOINT = "https://api.github.com/graphql"
FIRST_YEAR = 2022           # this account; the 2018 one is gone
WAT = timedelta(hours=1)    # Nigeria, no DST


def gql(document: str, variables: dict, attempt: int = 0) -> dict:
    body = json.dumps({"query": document, "variables": variables}).encode()
    req = urllib.request.Request(ENDPOINT, data=body, method="POST", headers={
        "Authorization": f"bearer {TOKEN}",
        "Content-Type": "application/json",
        "User-Agent": f"{LOGIN}-profile-card",
    })
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            payload = json.loads(resp.read())
    except urllib.error.HTTPError as err:
        if err.code in (403, 429, 502) and attempt < 3:
            wait = int(err.headers.get("Retry-After") or 30 * (attempt + 1))
            print(f"  HTTP {err.code}, retrying in {wait}s", file=sys.stderr)
            time.sleep(wait)
            return gql(document, variables, attempt + 1)
        raise
    if payload.get("errors"):
        raise RuntimeError(json.dumps(payload["errors"])[:500])
    return payload["data"]


USER_Q = """
query($login:String!, $after:String) {
  user(login:$login) {
    id createdAt
    publicRepos: repositories(ownerAffiliations:OWNER, isFork:false, privacy:PUBLIC) { totalCount }
    repositories(ownerAffiliations:OWNER, isFork:false, first:100, after:$after) {
      totalCount
      pageInfo { hasNextPage endCursor }
      nodes {
        nameWithOwner stargazerCount
        languages(first:10, orderBy:{field:SIZE, direction:DESC}) { edges { size node { name color } } }
        defaultBranchRef { target { ... on Commit { oid } } }
      }
    }
  }
}"""

COMMITS_Q = """
query($login:String!, $from:DateTime!, $to:DateTime!) {
  user(login:$login) {
    contributionsCollection(from:$from, to:$to) {
      totalCommitContributions restrictedContributionsCount
    }
  }
}"""

CALENDAR_Q = """
query($login:String!) {
  user(login:$login) {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
    repositories(ownerAffiliations:OWNER, privacy:PUBLIC, first:3,
                 orderBy:{field:PUSHED_AT, direction:DESC}) {
      nodes { name pushedAt }
    }
  }
}"""

HISTORY_Q = """
query($owner:String!, $name:String!, $author:ID!, $after:String) {
  repository(owner:$owner, name:$name) {
    defaultBranchRef { target { ... on Commit {
      history(first:100, after:$after, author:{id:$author}) {
        pageInfo { hasNextPage endCursor }
        nodes { additions deletions authoredDate }
      }
    }}}
  }
}"""


def iso(d: datetime) -> str:
    return d.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def fetch_user() -> tuple[dict, list[dict]]:
    meta: dict = {}
    repos: list[dict] = []
    after = None
    while True:
        u = gql(USER_Q, {"login": LOGIN, "after": after})["user"]
        if u is None:
            raise RuntimeError(f"user {LOGIN} not found")
        if not meta:
            meta = {
                "id": u["id"],
                "created": u["createdAt"],
                "repos": u["repositories"]["totalCount"],
                "repos_public": u["publicRepos"]["totalCount"],
            }
        repos += u["repositories"]["nodes"]
        page = u["repositories"]["pageInfo"]
        if not page["hasNextPage"]:
            return meta, repos
        after = page["endCursor"]


def languages(repos: list[dict]) -> list[dict]:
    # summed over all repos, so nothing points back at a private one
    total: dict[str, dict] = {}
    for r in repos:
        for e in (r.get("languages") or {}).get("edges", []):
            n = e["node"]["name"]
            slot = total.setdefault(n, {"name": n, "color": e["node"]["color"] or "#8b949e", "bytes": 0})
            slot["bytes"] += e["size"]
    return sorted(total.values(), key=lambda x: -x["bytes"])


def fetch_commits() -> int:
    start = datetime(FIRST_YEAR, 1, 1, tzinfo=timezone.utc)
    now = datetime.now(timezone.utc)
    total = 0
    while start < now:
        try:
            end = start.replace(year=start.year + 1)
        except ValueError:                      # feb 29
            end = start.replace(year=start.year + 1, day=28)
        end = min(end, now)
        c = gql(COMMITS_Q, {"login": LOGIN, "from": iso(start), "to": iso(end)})
        c = c["user"]["contributionsCollection"]
        total += c["totalCommitContributions"] + c["restrictedContributionsCount"]
        start = end
    return total


def wat_hour(stamp: str) -> int:
    return (datetime.fromisoformat(stamp.replace("Z", "+00:00")) + WAT).hour


def week_start() -> str:
    today = datetime.now(timezone.utc).date()
    return (today - timedelta(days=(today.weekday() + 1) % 7)).isoformat()   # back to Sunday


def fetch_loc(repos: list[dict], author: str) -> tuple[int, int, list[int], int, int]:
    cache = json.loads(LOC.read_text(encoding="utf-8")) if LOC.exists() else {}
    added = deleted = walked = 0
    hours = [0] * 24
    since = week_start()
    keep_from = (datetime.now(timezone.utc) - timedelta(days=21)).date().isoformat()
    week_a = week_d = 0
    for repo in repos:
        name = repo["nameWithOwner"]
        head = ((repo.get("defaultBranchRef") or {}).get("target") or {}).get("oid")
        if not head:
            continue                            # empty repo
        key = hashlib.sha256(name.encode()).hexdigest()[:16]   # cache is public
        hit = cache.get(key)
        if not hit or hit.get("oid") != head or "recent" not in hit:
            owner, short = name.split("/", 1)
            a = d = 0
            h = [0] * 24
            recent = []                         # last few weeks, so "this week" works off the cache too
            after = None
            while True:
                try:
                    ref = gql(HISTORY_Q, {"owner": owner, "name": short, "author": author, "after": after})
                except Exception:
                    # action logs are public too, so the hash goes in the error, not the name
                    raise RuntimeError(f"history walk failed on repository {key}") from None
                hist = ref["repository"]["defaultBranchRef"]["target"]["history"]
                for n in hist["nodes"]:
                    a += n["additions"]
                    d += n["deletions"]
                    h[wat_hour(n["authoredDate"])] += 1
                    day = n["authoredDate"][:10]
                    if day >= keep_from:
                        recent.append([day, n["additions"], n["deletions"]])
                if not hist["pageInfo"]["hasNextPage"]:
                    break
                after = hist["pageInfo"]["endCursor"]
            hit = cache[key] = {"oid": head, "added": a, "deleted": d, "hours": h, "recent": recent}
            walked += 1
            print(f"  walked repository {walked}: +{a:,} -{d:,}")
        added += hit["added"]
        deleted += hit["deleted"]
        hours = [x + y for x, y in zip(hours, hit["hours"])]
        for day, ra, rd in hit["recent"]:
            if day >= since:
                week_a += ra
                week_d += rd
    live = {hashlib.sha256(r["nameWithOwner"].encode()).hexdigest()[:16] for r in repos}
    cache = {k: v for k, v in cache.items() if k in live}   # forget deleted repos
    LOC.write_text(json.dumps(cache, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"  loc: {walked} walked, {len(cache) - walked} from cache")
    return added, deleted, hours, week_a, week_d


def fetch_calendar() -> dict:
    u = gql(CALENDAR_Q, {"login": LOGIN})["user"]
    cal = u["contributionsCollection"]["contributionCalendar"]
    days = [(d["date"], d["contributionCount"]) for w in cal["weeks"] for d in w["contributionDays"]]
    days.sort()
    weeks_raw = cal["weeks"][-52:]
    weeks = [sum(d["contributionCount"] for d in w["contributionDays"]) for w in weeks_raw]

    best = run = 0
    for _, n in days:
        run = run + 1 if n else 0
        best = max(best, run)
    counts = [n for _, n in days]
    if counts and counts[-1] == 0:              # today isn't over yet
        counts = counts[:-1]
    current = 0
    for n in reversed(counts):
        if not n:
            break
        current += 1

    latest = next((r for r in u["repositories"]["nodes"] if r["name"].lower() != LOGIN.lower()), None)
    return {
        "weeks": weeks,
        "weeks_from": weeks_raw[0]["contributionDays"][0]["date"] if weeks_raw else None,
        "year_total": cal["totalContributions"],
        "streak": current,
        "streak_best": best,
        "latest": {"repo": latest["name"], "date": latest["pushedAt"][:10]} if latest else None,
    }


def main() -> None:
    if not TOKEN:
        raise SystemExit("GITHUB_TOKEN is not set")
    CACHE.mkdir(exist_ok=True)
    stats = json.loads(STATS.read_text(encoding="utf-8")) if STATS.exists() else {}
    problems: list[str] = []

    try:
        meta, repos = fetch_user()
    except Exception as err:                    # everything below needs this
        raise SystemExit(f"user query failed: {err}")
    stats.update({k: meta[k] for k in ("created", "repos", "repos_public")})
    stats["stars"] = sum(r["stargazerCount"] for r in repos)
    stats["languages"] = languages(repos)

    for label, fn in (("calendar", fetch_calendar),
                      ("commits", fetch_commits),
                      ("loc", lambda: fetch_loc(repos, meta["id"]))):
        try:
            value = fn()
        except Exception as err:
            problems.append(f"{label}: {err}")
            continue
        if label == "calendar":
            stats.update(value)
        elif label == "loc":
            stats["added"], stats["deleted"], stats["hours"], stats["week_added"], stats["week_deleted"] = value
            stats["loc"] = value[0] - value[1]
        else:
            stats[label] = value

    stats["updated"] = iso(datetime.now(timezone.utc))
    STATS.write_text(json.dumps(stats, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(stats, indent=2))
    if problems:
        print("kept previous values for:\n  " + "\n  ".join(problems), file=sys.stderr)


if __name__ == "__main__":
    main()
