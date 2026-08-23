#!/usr/bin/env python3
"""Fix Cursor Agents sidebar repository grouping for Ten Square Software repos.

Lives in the org .github profile repo (local tooling, not GitHub Actions).
Run with Cursor fully quit (Cmd+Q). Idempotent.
"""
from __future__ import annotations

import json
import shutil
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

CURSOR_USER = Path.home() / "Library/Application Support/Cursor/User"
DB_PATH = CURSOR_USER / "globalStorage/state.vscdb"
STORAGE_PATH = CURSOR_USER / "globalStorage/storage.json"
WS_ROOT = CURSOR_USER / "workspaceStorage"

CANONICAL_REPO_SECTIONS = [
    "repo:github.com/tensquaresoftware/matrix-control",
    "repo:github.com/tensquaresoftware/matrix-simulator",
    "repo:github.com/tensquaresoftware/luthier",
    "repo:github.com/tensquaresoftware/voyage-luthier",
    "repo:github.com/tensquaresoftware/unitor-win64-driver",
    "repo:github.com/tensquaresoftware/program-changer",
    "repo:github.com/tensquaresoftware/sparkay",
    "repo:github.com/tensquaresoftware/juce-project-generator",
    "repo:github.com/tensquaresoftware/.github",
    "repo:github.com/tensquaresoftware/luthier-test-plugin",
]

REPOS = {
    "program-changer": {
        "real": "/Volumes/Guillaume/Dev/Projects/JUCE/Program-Changer",
        "symlink": "/Volumes/Guillaume/Dev/Projects/JUCE/program-changer",
        "ws": "1bad72ea2685a541800e59864e4307c9",
        "repo": "github.com/tensquaresoftware/program-changer",
    },
    "voyage-luthier": {
        "real": "/Volumes/Guillaume/Dev/Tests/Luthier/Voyage-Luthier",
        "symlink": "/Volumes/Guillaume/Dev/Tests/Luthier/voyage-luthier",
        "ws": "b8882d062054259f60a865dc9cb550c5",
        "repo": "github.com/tensquaresoftware/voyage-luthier",
    },
}

GH_WS = "4d8b48294378ee449556537d36d6e83a"
GH_PATH = "/Volumes/Guillaume/Dev/Tools/GitHub/.github"
GH_REPO = "github.com/tensquaresoftware/.github"

BLOCK_WORKSPACE_IDS = {
    REPOS["program-changer"]["ws"],
    REPOS["voyage-luthier"]["ws"],
    GH_WS,
    "91ea665248c81ec90a5910d8fcd5ed02",  # ghost VoyageLuthier
}

STALE_REPO_KEYS = {"repo:github.com/tensquaresoftware/voyageluthier"}

STALE_PATH_REWRITES = {
    "file:///Volumes/Guillaume/Dev/Projects/Plugins/JUCE/ProgramChanger": "file:///Volumes/Guillaume/Dev/Projects/JUCE/program-changer",
    "file:///Volumes/Guillaume/Dev/Tests/Luthier/VoyageLuthier": "file:///Volumes/Guillaume/Dev/Tests/Luthier/voyage-luthier",
    "file:///Users/Guillaume/Desktop/VoyageLuthier": "file:///Volumes/Guillaume/Dev/Tests/Luthier/voyage-luthier",
    "file:///Users/Guillaume/Desktop/%C3%A9t%C3%A9%202026/VoyageLuthier": "file:///Volumes/Guillaume/Dev/Tests/Luthier/voyage-luthier",
    "file:///Volumes/Guillaume/Dev/Projects/JUCE/Program-Changer": "file:///Volumes/Guillaume/Dev/Projects/JUCE/program-changer",
    "file:///Volumes/Guillaume/Dev/Tests/Luthier/Voyage-Luthier": "file:///Volumes/Guillaume/Dev/Tests/Luthier/voyage-luthier",
}

PATH_REPLACEMENTS = {
    "/Volumes/Guillaume/Dev/Projects/JUCE/Program-Changer": "/Volumes/Guillaume/Dev/Projects/JUCE/program-changer",
    "/Volumes/Guillaume/Dev/Tests/Luthier/Voyage-Luthier": "/Volumes/Guillaume/Dev/Tests/Luthier/voyage-luthier",
}


def cursor_running() -> bool:
    try:
        subprocess.check_output(["pgrep", "-x", "Cursor"], stderr=subprocess.DEVNULL)
        return True
    except subprocess.CalledProcessError:
        return False


def ensure_repo_path(meta: dict) -> None:
    """Use kebab-case URI strings (same folder on case-insensitive macOS volumes)."""
    if not Path(meta["real"]).is_dir():
        raise SystemExit(f"Missing project directory: {meta['real']}")
    print(f"canonical uri path: {meta['symlink']}")


def wi(ws_id: str, path: str) -> dict:
    return {
        "id": ws_id,
        "uri": {
            "$mid": 1,
            "fsPath": path,
            "external": f"file://{path}",
            "path": path,
            "scheme": "file",
        },
    }


def replace_paths_in_obj(obj):
    if isinstance(obj, str):
        out = obj
        for old, new in PATH_REPLACEMENTS.items():
            out = out.replace(old, new)
        return out
    if isinstance(obj, list):
        return [replace_paths_in_obj(x) for x in obj]
    if isinstance(obj, dict):
        return {k: replace_paths_in_obj(v) for k, v in obj.items()}
    return obj


def scrub_ids(obj, blocked: set[str]):
    if isinstance(obj, list):
        return [scrub_ids(x, blocked) for x in obj if not (isinstance(x, str) and x in blocked)]
    if isinstance(obj, dict):
        return {k: scrub_ids(v, blocked) for k, v in obj.items()}
    return obj


def main() -> int:
    if cursor_running():
        print("ERROR: Quit Cursor completely (Cmd+Q) before running this script.", file=sys.stderr)
        return 1

    tag = time.strftime("%Y%m%d-%H%M%S")
    shutil.copy2(DB_PATH, DB_PATH.with_name(f"state.vscdb.pre-sidebar-fix-{tag}"))

    for meta in REPOS.values():
        ensure_repo_path(meta)

    for meta in REPOS.values():
        ws_dir = WS_ROOT / meta["ws"]
        ws_dir.mkdir(parents=True, exist_ok=True)
        (ws_dir / "workspace.json").write_text(
            json.dumps({"folder": f"file://{meta['symlink']}"}, indent=2) + "\n"
        )

    ghost = WS_ROOT / "91ea665248c81ec90a5910d8fcd5ed02"
    if ghost.exists():
        shutil.rmtree(ghost)
        print("removed ghost workspaceStorage 91ea6652")

    conn = sqlite3.connect(DB_PATH)

    row = conn.execute("SELECT value FROM ItemTable WHERE key='composer.composerHeaders'").fetchone()
    data = json.loads(row[0])
    for composer in data.get("allComposers", []):
        composer["workspaceIdentifier"] = replace_paths_in_obj(composer.get("workspaceIdentifier"))
        repos = []
        for repo in composer.get("trackedGitRepos") or []:
            if isinstance(repo, dict):
                repo = replace_paths_in_obj(repo)
                repo.pop("repoUrl", None)
                repos.append(repo)
            else:
                repos.append(replace_paths_in_obj(repo))
        composer["trackedGitRepos"] = repos
    conn.execute("UPDATE ItemTable SET value=? WHERE key='composer.composerHeaders'", (json.dumps(data),))

    row = conn.execute("SELECT value FROM ItemTable WHERE key='cursor/glassSidebarSettings'").fetchone()
    settings = json.loads(row[0])
    settings["groupBy"] = "repository"
    settings["sortGroupsBy"] = "alphabetical"
    removed = set(settings.get("removedSectionIds") or [])
    removed -= STALE_REPO_KEYS
    for ws in BLOCK_WORKSPACE_IDS:
        removed.add(f"workspace:{ws}")
    settings["removedSectionIds"] = sorted(removed)
    order = settings.setdefault("sectionOrderByGroupBy", {})
    order["repository"] = list(CANONICAL_REPO_SECTIONS)
    for group, sections in list(order.items()):
        if group == "repository":
            continue
        order[group] = [
            s
            for s in sections
            if s not in STALE_REPO_KEYS
            and not (s.startswith("workspace:") and s.split(":", 1)[1] in BLOCK_WORKSPACE_IDS)
        ]
    settings["sectionOrderByGroupBy"] = order
    conn.execute("UPDATE ItemTable SET value=? WHERE key='cursor/glassSidebarSettings'", (json.dumps(settings),))

    row = conn.execute("SELECT value FROM ItemTable WHERE key='cursor/glass.additionalProjects'").fetchone()
    projects = json.loads(row[0]) if row else []
    hide_ids = {f"workspace:{ws}" for ws in BLOCK_WORKSPACE_IDS}
    projects = [p for p in projects if p.get("id") not in hide_ids]
    conn.execute(
        "INSERT OR REPLACE INTO ItemTable (key, value) VALUES ('cursor/glass.additionalProjects', ?)",
        (json.dumps(projects),),
    )

    row = conn.execute("SELECT value FROM ItemTable WHERE key='projectPreference.computeTargets'").fetchone()
    targets = json.loads(row[0])
    for stale in list(targets):
        if "voyageluthier" in stale:
            del targets[stale]
    for key, meta in (
        ("repo:github.com/tensquaresoftware/program-changer", REPOS["program-changer"]),
        ("repo:github.com/tensquaresoftware/voyage-luthier", REPOS["voyage-luthier"]),
        ("repo:github.com/tensquaresoftware/.github", {"symlink": GH_PATH, "ws": GH_WS, "repo": GH_REPO}),
    ):
        targets[key] = {
            "type": "workspace",
            "id": wi(meta["ws"], meta["symlink"] if "symlink" in meta else meta.get("symlink", GH_PATH)),
            "displayName": key.split("/")[-1],
            "repoUrls": [meta["repo"]],
        }
    conn.execute(
        "INSERT OR REPLACE INTO ItemTable (key, value) VALUES ('projectPreference.computeTargets', ?)",
        (json.dumps(targets),),
    )

    row = conn.execute("SELECT value FROM ItemTable WHERE key='repositoryTracker.paths'").fetchone()
    if row:
        tracker = json.loads(row[0])
        for repo_key, meta in (
            ("github.com/tensquaresoftware/program-changer", REPOS["program-changer"]),
            ("github.com/tensquaresoftware/voyage-luthier", REPOS["voyage-luthier"]),
            ("github.com/tensquaresoftware/.github", {"symlink": GH_PATH}),
        ):
            tracker[repo_key] = {
                "localPath": f"file://{meta['symlink']}",
                "lastAccessed": tracker.get(repo_key, {}).get("lastAccessed", int(time.time() * 1000)),
            }
        conn.execute(
            "INSERT OR REPLACE INTO ItemTable (key, value) VALUES ('repositoryTracker.paths', ?)",
            (json.dumps(tracker),),
        )

    conn.commit()
    conn.close()

    storage = json.loads(STORAGE_PATH.read_text())
    workspaces = storage.get("profileAssociations", {}).get("workspaces", {})
    storage["profileAssociations"]["workspaces"] = {
        STALE_PATH_REWRITES.get(k, k): v for k, v in workspaces.items()
    }
    storage = scrub_ids(storage, BLOCK_WORKSPACE_IDS)
    STORAGE_PATH.write_text(json.dumps(storage, indent=4) + "\n")

    print("OK — restart Cursor and check Agents sidebar (Repository grouping).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
