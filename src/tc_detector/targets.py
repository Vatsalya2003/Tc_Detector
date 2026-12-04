"""Which targets.yaml entry a folder is, so every command names the repo as the labels do.

Labels write `repo` as the target's `name` in targets.yaml. A command that guessed it from
the folder name would give a subfolder target (`path: week6-events`) the wrong repo name,
and nothing would match: scores of 0 with no error.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

import yaml

TARGETS_FILE = Path("targets.yaml")


@dataclass(frozen=True)
class Target:
    name: str
    commit: str
    role: str  # dev, dev-config or test


def find_target(folder: Path, targets_file: Path = TARGETS_FILE) -> Target | None:
    """The targets.yaml entry whose scanned folder (targets/<name>[/<path>]) is `folder`."""
    if not targets_file.is_file():
        return None
    data = yaml.safe_load(targets_file.read_text(encoding="utf-8")) or {}
    want = Path(folder).resolve()
    for t in data.get("targets") or []:
        scanned = targets_file.parent / "targets" / t["name"]
        if t.get("path"):
            scanned = scanned / t["path"]
        if scanned.resolve() == want:
            return Target(t["name"], str(t["commit"]), t.get("role", "dev"))
    return None


def resolve_target(
    folder: Path,
    repo_name: str | None = None,
    commit: str | None = None,
    *,
    targets_file: Path = TARGETS_FILE,
    held_out: bool = False,
) -> tuple[str, str | None]:
    """(repo name, commit) for a run on `folder`. Raises ValueError saying what to fix.

    A target's name and pinned commit come from targets.yaml; the checkout must be at that
    commit, and the held-out target (`role: test`) needs `held_out=True`. Any other folder
    needs an explicit `repo_name`; its commit then defaults to the scanner's (HEAD).
    """
    target = find_target(folder, targets_file)
    if target is None:
        if not repo_name:
            raise ValueError(
                f"{folder} is not a scanned folder in {targets_file}; pass --repo-name "
                "(and --commit) so candidates match the labels"
            )
        return repo_name, commit
    if repo_name and repo_name != target.name:
        raise ValueError(f"--repo-name {repo_name} but {targets_file} says {target.name}")
    if target.role == "test" and not held_out:
        raise ValueError(
            f"{target.name} is the held-out test set (scored once, never tuned on); "
            "pass --held-out only for the agreed held-out run"
        )
    commit = commit or target.commit
    head = subprocess.run(
        ["git", "-C", str(folder), "rev-parse", "HEAD"], capture_output=True, text=True
    ).stdout.strip()
    if head and head != commit:
        raise ValueError(
            f"{folder} is checked out at {head[:12]}, but the run is for {commit[:12]}; "
            "run scripts/clone_targets.py so line numbers match the labels"
        )
    return target.name, commit
