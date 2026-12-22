#!/usr/bin/env python3
"""Repack an archived PyTorch wheel with relocatable ELF RUNPATH values.

This script never edits the input wheel. It extracts into a temporary directory,
patches only the seven approved ELF members, rebuilds RECORD, writes a new wheel,
and emits SHA256SUMS plus a machine-readable validation JSON beside the output.
"""
from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import zipfile

WHEEL_NAME = "torch-2.13.0a0+gitcf30153-cp314-cp314-linux_x86_64.whl"
DIST_INFO = "torch-2.13.0a0+gitcf30153.dist-info"
RECORD = f"{DIST_INFO}/RECORD"
ELF_MEMBERS = [
    "torch/_C.cpython-314-x86_64-linux-gnu.so",
    "torch/lib/libc10_hip.so",
    "torch/lib/libcaffe2_nvrtc.so",
    "torch/lib/libtorch.so",
    "torch/lib/libtorch_cpu.so",
    "torch/lib/libtorch_hip.so",
    "torch/lib/libtorch_python.so",
]
ALL_ELF_MEMBERS = [
    "torch/_C.cpython-314-x86_64-linux-gnu.so",
    "torch/bin/protoc",
    "torch/bin/protoc-3.13.0.0",
    "torch/bin/torch_shm_manager",
    "torch/lib/libc10.so",
    "torch/lib/libc10_hip.so",
    "torch/lib/libcaffe2_nvrtc.so",
    "torch/lib/libshm.so",
    "torch/lib/libtorch.so",
    "torch/lib/libtorch_cpu.so",
    "torch/lib/libtorch_global_deps.so",
    "torch/lib/libtorch_hip.so",
    "torch/lib/libtorch_python.so",
]
ABSOLUTE_RUNPATHS = (
    "/home/jyhe/rocm-mi50-10.0.0-mi50.5/rocm/lib",
    "/run/media/jyhe/文件/MI50-ROCm/hipblaslt-host/install/lib",
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def record_digest(data: bytes) -> str:
    encoded = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=")
    return f"sha256={encoded.decode('ascii')}"


def read_dynamic(path: Path) -> tuple[str, list[str], list[str]]:
    result = subprocess.run(
        ["readelf", "-dW", str(path)], check=True, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    runpaths = []
    needed = []
    for line in result.stdout.splitlines():
        if "(RUNPATH)" in line or "(RPATH)" in line:
            field = line.split("[", 1)[1].rsplit("]", 1)[0]
            runpaths.extend(field.split(":"))
        if "(NEEDED)" in line:
            needed.append(line.split("[", 1)[1].rsplit("]", 1)[0])
    return ":".join(runpaths), runpaths, needed


def patch_runpath(path: Path, member: str) -> dict[str, object]:
    before, before_items, needed = read_dynamic(path)
    path_items = [item for field in before_items for item in field.split(":")]
    if member == "torch/_C.cpython-314-x86_64-linux-gnu.so":
        retained = [item for item in path_items if item == "$ORIGIN/lib"]
        new_runpath = retained[0] if retained else "$ORIGIN/lib"
    else:
        retained = [item for item in path_items if not item.startswith("/")]
        new_runpath = ":".join(retained) if retained else "$ORIGIN"
    if any(item in ABSOLUTE_RUNPATHS for item in retained):
        raise RuntimeError(f"approved absolute RUNPATH remained in {member}")
    subprocess.run(["patchelf", "--set-rpath", new_runpath, str(path)], check=True)
    after, after_items, after_needed = read_dynamic(path)
    if any(item.startswith("/") for item in after_items):
        raise RuntimeError(f"absolute RUNPATH remained in {member}: {after}")
    if after_needed != needed:
        raise RuntimeError(f"DT_NEEDED changed unexpectedly in {member}")
    return {"before": before, "after": after, "needed": after_needed}


def rebuild_record(root: Path, members: list[str]) -> None:
    rows: list[list[str]] = []
    for member in members:
        if member == RECORD:
            rows.append([member, "", ""])
            continue
        data = (root / member).read_bytes()
        rows.append([member, record_digest(data), str(len(data))])
    with (root / RECORD).open("w", newline="", encoding="utf-8") as stream:
        csv.writer(stream, lineterminator="\n").writerows(rows)


def validate_record(wheel: Path) -> dict[str, object]:
    with zipfile.ZipFile(wheel) as archive:
        names = archive.namelist()
        record_rows = list(csv.reader(archive.read(RECORD).decode().splitlines()))
        failures = []
        for member, digest, size in record_rows:
            if member == RECORD:
                continue
            if member not in names:
                failures.append({"member": member, "error": "missing"})
                continue
            data = archive.read(member)
            if digest != record_digest(data) or size != str(len(data)):
                failures.append({"member": member, "error": "digest_or_size"})
    return {"entries": len(record_rows), "verified": len(failures) == 0, "failures": failures}


def validate_elf(root: Path) -> dict[str, object]:
    results = []
    for member in ALL_ELF_MEMBERS:
        runpath, runpath_items, needed = read_dynamic(root / member)
        results.append({
            "member": member,
            "runpath": runpath,
            "needed": needed,
            "absolute_runpath": [item for item in runpath_items if item.startswith("/")],
            "absolute_needed": [item for item in needed if item.startswith("/")],
        })
    return {
        "count": len(results),
        "verified": all(not row["absolute_runpath"] and not row["absolute_needed"] for row in results),
        "members": results,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=None)
    parser.add_argument("--output-dir", type=Path, default=None)
    args = parser.parse_args()
    repo = Path(__file__).resolve().parents[4]
    source = (args.source or repo / "artifacts/pytorch" / WHEEL_NAME).resolve()
    output_dir = (args.output_dir or repo / "artifacts/pytorch/relocatable").resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    output = output_dir / source.name
    if source == output:
        raise RuntimeError("source and output must differ")
    original_sha = sha256(source)
    temp_parent = Path(tempfile.mkdtemp(prefix="repack-wheel-"))
    try:
        with zipfile.ZipFile(source) as archive:
            archive.extractall(temp_parent)
            members = archive.namelist()
        patched = {}
        for member in ELF_MEMBERS:
            patched[member] = patch_runpath(temp_parent / member, member)
        rebuild_record(temp_parent, members)
        with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
            for member in members:
                archive.write(temp_parent / member, member)
        record = validate_record(output)
        elf = validate_elf(temp_parent)
        zip_test = subprocess.run(["unzip", "-t", str(output)], text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        output_sha = sha256(output)
        (output_dir / "SHA256SUMS").write_text(f"{output_sha}  {output.name}\n", encoding="utf-8")
        validation = {
            "status": "pass" if record["verified"] and elf["verified"] and zip_test.returncode == 0 else "fail",
            "scope": "archive ELF/RUNPATH and wheel record validation only",
            "source": str(source),
            "output": str(output),
            "source_sha256": original_sha,
            "output_sha256": output_sha,
            "source_untouched": sha256(source) == original_sha,
            "record": record,
            "zip_test": {"returncode": zip_test.returncode, "verified": zip_test.returncode == 0},
            "patched_elfs": patched,
            "elf": elf,
            "runtime": "pending stable TheRock hipBLASLt integration",
            "gpu_test": False,
        }
        validation_path = output_dir / "wheel-validation.json"
        validation_path.write_text(json.dumps(validation, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(validation, ensure_ascii=False, indent=2))
        return 0 if validation["status"] == "pass" else 1
    finally:
        shutil.rmtree(temp_parent, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())