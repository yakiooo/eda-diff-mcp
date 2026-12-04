"""Push local git history to GitHub using only the REST API.

For environments where github.com is blocked but api.github.com works.
Rebuilds all commits with original order, messages, authors and timestamps.

Usage:
    GH_TOKEN=ghp_xxx python scripts/push_via_api.py [owner/repo]

The token is read from the environment and never written to disk.
"""

from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

REPO = sys.argv[1] if len(sys.argv) > 1 else "yakiooo/eda-diff-mcp"
API = "https://api.github.com"
CWD = Path(__file__).resolve().parents[1]

if "GH_TOKEN" not in os.environ:
    raise SystemExit("Set GH_TOKEN environment variable first.")

TOKEN = os.environ["GH_TOKEN"]


def api(method: str, path: str, data: dict | None = None) -> dict:
    body = json.dumps(data, ensure_ascii=False).encode("utf-8") if data is not None else None
    req = urllib.request.Request(
        API + path,
        data=body,
        method=method,
        headers={
            "Authorization": "Bearer " + TOKEN,
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "eda-diff-mcp-api-push",
            "Content-Type": "application/json; charset=utf-8",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")
        raise RuntimeError(f"{method} {path} -> HTTP {e.code}: {detail[:600]}") from e


def git(*args: str, binary: bool = False) -> str | bytes:
    out = subprocess.run(["git", *args], cwd=CWD, capture_output=True, check=True)
    return out.stdout if binary else out.stdout.decode("utf-8").strip()


def field(sha: str, fmt: str) -> str:
    return git("show", "-s", "--format=" + fmt, sha)  # type: ignore[return-value]


def main() -> None:
    commits = git("log", "--reverse", "--format=%H").splitlines()  # type: ignore[union-attr]
    print(f"[info] {len(commits)} commits -> {REPO}", flush=True)

    blob_cache: dict[str, str] = {}
    commit_map: dict[str, str] = {}

    for n, sha in enumerate(commits, 1):
        parents = [commit_map[p] for p in field(sha, "%P").split() if p in commit_map]
        entries = []
        for item in git("ls-tree", "-r", "-z", sha).split("\0"):  # type: ignore[union-attr]
            if not item.strip():
                continue
            head, path = item.split("\t", 1)
            mode, _kind, blob_sha = head.split()
            if blob_sha not in blob_cache:
                content = git("cat-file", "blob", blob_sha, binary=True)
                resp = api("POST", f"/repos/{REPO}/git/blobs", {
                    "content": base64.b64encode(content).decode("ascii"),  # type: ignore[arg-type]
                    "encoding": "base64",
                })
                blob_cache[blob_sha] = resp["sha"]
            entries.append({
                "path": path,
                "mode": mode if mode in ("100644", "100755", "120000") else "100644",
                "type": "blob",
                "sha": blob_cache[blob_sha],
            })

        tree = api("POST", f"/repos/{REPO}/git/trees", {"tree": entries})
        message = field(sha, "%B")
        created = api("POST", f"/repos/{REPO}/git/commits", {
            "message": message,
            "tree": tree["sha"],
            "parents": parents,
            "author": {"name": field(sha, "%an"), "email": field(sha, "%ae"), "date": field(sha, "%aI")},
            "committer": {"name": field(sha, "%cn"), "email": field(sha, "%ce"), "date": field(sha, "%cI")},
        })
        commit_map[sha] = created["sha"]
        print(f"[{n}/{len(commits)}] {sha[:8]} -> {created['sha'][:8]}  {message.splitlines()[0][:60]}", flush=True)

    tip = commit_map[commits[-1]]
    try:
        api("POST", f"/repos/{REPO}/git/refs", {"ref": "refs/heads/main", "sha": tip})
    except RuntimeError as e:
        if "422" in str(e) or "409" in str(e):
            api("PATCH", f"/repos/{REPO}/git/refs/heads/main", {"sha": tip, "force": True})
        else:
            raise
    print(f"[done] main -> {tip[:8]}", flush=True)


if __name__ == "__main__":
    main()
