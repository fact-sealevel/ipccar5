"""
Make the snapshot outputs in snapshots/ by running the snapshot cases with the
CLI of a git ref (by default main), checked out in a temporary worktree.

    uv run python tests/snapshot/make_snapshots.py [--ref main]

The ref's own environment is built by uv, so its dependencies are used.
"""

import argparse
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from cases import CASES, INPUT_DIR, SNAPSHOT_DIR, cli_args, output_files


def main():
    parser = argparse.ArgumentParser(
        description="Make the snapshot outputs by running the CLI of a git ref."
    )
    parser.add_argument("--ref", default="main", help="git ref to run [main]")
    args = parser.parse_args()

    repo = Path(
        subprocess.check_output(
            ["git", "rev-parse", "--show-toplevel"], cwd=INPUT_DIR, text=True
        ).strip()
    )
    commit = subprocess.check_output(
        ["git", "rev-parse", "--short", args.ref], cwd=repo, text=True
    ).strip()

    # Run uv for the ref's project, not any environment active here
    env = {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"}

    with tempfile.TemporaryDirectory() as tmp:
        worktree = Path(tmp) / "ref"
        out_dir = Path(tmp) / "out"
        out_dir.mkdir()
        subprocess.run(
            ["git", "worktree", "add", "--detach", str(worktree), commit],
            cwd=repo,
            check=True,
        )
        try:
            for case in CASES:
                print(f"Running {case} on {args.ref} ({commit})")
                subprocess.run(
                    ["uv", "run", "--quiet", "ipccar5"]
                    + cli_args(case, INPUT_DIR.resolve(), out_dir),
                    cwd=worktree,
                    env=env,
                    check=True,
                )
        finally:
            subprocess.run(
                ["git", "worktree", "remove", "--force", str(worktree)],
                cwd=repo,
                check=True,
            )

        if SNAPSHOT_DIR.exists():
            shutil.rmtree(SNAPSHOT_DIR)
        SNAPSHOT_DIR.mkdir()
        for case in CASES:
            for fname in output_files(case):
                shutil.copy(out_dir / fname, SNAPSHOT_DIR / fname)
        (SNAPSHOT_DIR / "SOURCE").write_text(f"{args.ref} {commit}\n")

    print(f"Wrote snapshots from {args.ref} ({commit}) to {SNAPSHOT_DIR}")


if __name__ == "__main__":
    main()
