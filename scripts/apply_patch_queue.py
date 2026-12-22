#!/usr/bin/env python3
"""Validate ordered patch composition in isolated file snapshots before applying."""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path


def git(root, *args):
    return subprocess.run(["git", "-C", str(root), *map(str, args)],
                          capture_output=True, text=True)


def apply(root, patch, *, reverse=False, check=False):
    args = ["apply", "--ignore-space-change", "--unidiff-zero"]
    if reverse:
        args.append("--reverse")
    if check:
        args.append("--check")
    return git(root, *args, patch)


def run(source, repository, check_only):
    roots = [source, source / "rocm-systems", source / "rocm-libraries",
             source / "compiler/amd-llvm"]
    queue = []
    for patch in sorted((repository / "patches").glob("*.patch")):
        paths = re.findall(r"^diff --git a/(\S+) b/\S+$", patch.read_text(), re.M)
        if not paths or any(Path(p).is_absolute() or ".." in Path(p).parts for p in paths):
            raise RuntimeError(f"unsupported patch paths in {patch}")
        owners = [root for root in roots if root.is_dir() and
                  all((root / p).exists() or git(root, "ls-files", "--error-unmatch", p).returncode == 0
                      for p in paths)]
        if len(owners) != 1:
            raise RuntimeError(f"cannot uniquely resolve repository for {patch.name}: {owners}")
        queue.append((patch, owners[0], paths))
    for patch_file, owner, paths in queue:
        syntax = git(owner, "apply", "--numstat", patch_file)
        if syntax.returncode:
            raise RuntimeError(f"{patch_file.name} is malformed:\n{syntax.stderr}")
    records = {}
    # Only patched files are copied. The active sources and Git indexes stay intact.
    with tempfile.TemporaryDirectory(prefix="mi50-patch-queue-") as directory:
        snapshots = {root: Path(directory) / str(i) for i, root in enumerate(roots)}
        for root, snapshot in snapshots.items():
            snapshot.mkdir()
            result = git(snapshot, "init", "--quiet")
            if result.returncode:
                raise RuntimeError(result.stderr)
        for patch, root, paths in queue:
            for relative in paths:
                source_file, target = root / relative, snapshots[root] / relative
                if source_file.is_file():
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(source_file, target)
        # Unwind newest first so older post-images regain their original context.
        for patch, root, paths in reversed(queue):
            snapshot = snapshots[root]
            reverse = apply(snapshot, patch, reverse=True, check=True)
            if reverse.returncode == 0:
                result = apply(snapshot, patch, reverse=True)
                if result.returncode:
                    raise RuntimeError(result.stderr)
                records[patch.name] = "already-applied"
            else:
                # A pending patch can depend on earlier pending patches. Its
                # mandatory forward dry check runs after those are replayed.
                records[patch.name] = "pending"
        # Replay the complete queue to prove composition, including every older patch.
        for patch, root, paths in queue:
            snapshot = snapshots[root]
            result = apply(snapshot, patch, check=True)
            if result.returncode:
                raise RuntimeError(f"{patch.name} forward dry check failed:\n{result.stderr}")
            result = apply(snapshot, patch)
            if result.returncode:
                raise RuntimeError(result.stderr)
            print(f"PASS {patch.name} {records[patch.name]} forward-dry-check=pass")
        if not check_only:
            for patch, root, paths in queue:
                if records[patch.name] == "pending":
                    result = apply(root, patch, check=True)
                    if result.returncode:
                        raise RuntimeError(result.stderr)
                    result = apply(root, patch)
                    if result.returncode:
                        raise RuntimeError(result.stderr)
    return {"status": "pass", "patch_count": len(queue), "check_only": check_only,
            "patches": [{"file": name, "state": state} for name, state in sorted(records.items())]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", required=True, type=Path)
    parser.add_argument("--repository-root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--check-only", action="store_true")
    parser.add_argument("--json-out", type=Path)
    args = parser.parse_args()
    try:
        report = run(args.source_root.resolve(), args.repository_root.resolve(), args.check_only)
    except (RuntimeError, OSError) as error:
        parser.exit(6, f"patch queue validation failed: {error}\n")
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(report, indent=2) + "\n")
    print(f"patch-queue status={report['status']} patches={report['patch_count']} check_only={args.check_only}")


if __name__ == "__main__":
    main()
