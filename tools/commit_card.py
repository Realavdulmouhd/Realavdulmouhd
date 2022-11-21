# puts the freshly drawn card on its own branch, `card`, through the GitHub API.
# Abdulrahman Suleiman, 2022
#
# keeping the daily refresh off main means main only ever has my own commits,
# and the README just points at the files on the card branch. commits the API
# makes with the workflow token are signed by GitHub, so they come out
# Verified. nothing gets committed when the card didn't change.
#
#   GITHUB_TOKEN=... GITHUB_REPOSITORY=owner/repo python tools/commit_card.py

from __future__ import annotations

import base64
import hashlib
import json
import os
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CARD = ROOT / "card"
REPO = os.environ["GITHUB_REPOSITORY"]
TOKEN = os.environ["GITHUB_TOKEN"]
BRANCH = "card"
MESSAGE = "Refresh profile card stats"


def api(method: str, path: str, body: dict | None = None) -> dict | None:
    req = urllib.request.Request(
        f"https://api.github.com/repos/{REPO}/{path}",
        data=json.dumps(body).encode() if body is not None else None,
        method=method,
        headers={
            "Authorization": f"Bearer {TOKEN}",
            "Accept": "application/vnd.github+json",
            "User-Agent": "profile-card",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as err:
        if err.code == 404 and method == "GET":
            return None
        raise


def blob_sha(data: bytes) -> str:
    # same hash git gives a file, so unchanged files can be skipped
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def main() -> None:
    files = {p.name: p.read_bytes() for p in sorted(CARD.iterdir()) if p.is_file()}
    if not files:
        raise SystemExit("card/ is empty, nothing to publish")

    ref = api("GET", f"git/ref/heads/{BRANCH}")
    head = ref["object"]["sha"] if ref else None
    remote = {}
    if head:
        tree_sha = api("GET", f"git/commits/{head}")["tree"]["sha"]
        tree = api("GET", f"git/trees/{tree_sha}")["tree"]
        remote = {t["path"]: t["sha"] for t in tree if t["type"] == "blob"}

    changed = [n for n, data in files.items() if remote.get(n) != blob_sha(data)]
    if head and not changed:
        print("card unchanged")
        return

    entries = []
    for name in changed:
        blob = api("POST", "git/blobs", {"content": base64.b64encode(files[name]).decode(), "encoding": "base64"})
        entries.append({"path": name, "mode": "100644", "type": "blob", "sha": blob["sha"]})
    tree_body = {"tree": entries}
    if head:
        tree_body["base_tree"] = tree_sha
    new_tree = api("POST", "git/trees", tree_body)["sha"]

    # no author/committer on purpose: that's what makes GitHub sign it
    commit = api("POST", "git/commits", {"message": MESSAGE, "tree": new_tree, "parents": [head] if head else []})
    if head:
        api("PATCH", f"git/refs/heads/{BRANCH}", {"sha": commit["sha"], "force": True})
    else:
        api("POST", "git/refs", {"ref": f"refs/heads/{BRANCH}", "sha": commit["sha"]})
    print(f"{BRANCH}: {len(changed)} files in {commit['sha'][:7]}, "
          f"verified={commit.get('verification', {}).get('verified')}")


if __name__ == "__main__":
    main()
