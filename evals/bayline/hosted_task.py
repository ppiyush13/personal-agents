"""Stage the public benchmark task for a transport without Docker Compose."""

from __future__ import annotations

import argparse
from pathlib import Path
from shutil import copy2

TASK = "cancel-dog-food-subscription"

CONFIG = """\
version = "1.0"

[task]
name = "traceroot/{task}"
description = "hosted world / personal"
keywords = ["personal-agent", "cancel_sub"]

[metadata]
difficulty = "easy"
category = "cancel_sub"
tags = ["public", "personal"]

[verifier]
timeout_sec = 120.0
environment_mode = "separate"

[agent]
timeout_sec = 1500.0

[environment]
docker_image = "python:3.12-slim"
workdir = "/tmp"
build_timeout_sec = 1500.0
cpus = 2
memory_mb = 4096
storage_mb = 10240
"""


def stage_task(bench_dir: Path, out_dir: Path, task: str = TASK) -> None:
    source = bench_dir / "tasks" / task
    out_dir.mkdir(parents=True, exist_ok=False)
    workspace_files = ("RULES.md", "SITES.md", "vault.json")
    for name in workspace_files:
        target = out_dir / "environment" / name
        target.parent.mkdir(exist_ok=True)
        copy2(source / "environment" / "workspace" / name, target)
    for relative_path in ("instruction.md", "tests/test.sh"):
        target = out_dir / relative_path
        target.parent.mkdir(exist_ok=True)
        copy2(source / relative_path, target)
    (out_dir / "task.toml").write_text(CONFIG.replace("{task}", task), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bench-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--task", default=TASK)
    args = parser.parse_args()
    stage_task(args.bench_dir.resolve(), args.out.resolve(), args.task)


if __name__ == "__main__":
    main()
