#!/usr/bin/env python3
"""Validate a measured TunableOp profile and export its PyTorch CSV."""

import argparse
import csv
import json
import os
import tempfile
from pathlib import Path


_ENTRY_FIELDS = {
    "dtype",
    "m",
    "n",
    "k",
    "lda",
    "ldb",
    "ldc",
    "solution",
    "evidence",
}
_DIMENSION_FIELDS = ("m", "n", "k", "lda", "ldb", "ldc")


def _read_json(path: Path):
    try:
        with path.open("r", encoding="utf-8") as stream:
            return json.load(stream)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read JSON {path}: {exc}") from exc


def _validate_validators(validators):
    if not isinstance(validators, dict) or not validators:
        raise ValueError("validators must be a non-empty object")
    if any(not isinstance(key, str) or not key for key in validators):
        raise ValueError("validator keys must be non-empty strings")
    if any(not isinstance(value, str) or not value for value in validators.values()):
        raise ValueError("validator values must be non-empty strings")


def _validate_entry(entry):
    if not isinstance(entry, dict) or set(entry) != _ENTRY_FIELDS:
        raise ValueError(f"entry must have exactly {_ENTRY_FIELDS}")
    if entry["dtype"] not in ("fp32", "fp16"):
        raise ValueError("dtype must be fp32 or fp16")
    for field in _DIMENSION_FIELDS:
        value = entry[field]
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise ValueError(f"{field} must be a positive integer")
    if entry["lda"] < entry["m"] or entry["ldb"] < entry["k"] or entry["ldc"] < entry["m"]:
        raise ValueError("leading dimension is too small for N,N layout")
    solution = entry["solution"]
    if isinstance(solution, bool) or not isinstance(solution, int) or solution >= -10:
        raise ValueError("solution must be an integer less than -10")
    if not isinstance(entry["evidence"], str) or not entry["evidence"]:
        raise ValueError("evidence must be a non-empty string")


def _validated_profile(profile, runtime_validators):
    if not isinstance(profile, dict) or set(profile) != {"schema_version", "validators", "entries"}:
        raise ValueError("profile must have exactly schema_version, validators, and entries")
    if type(profile["schema_version"]) is not int or profile["schema_version"] != 1:
        raise ValueError("unsupported schema_version")
    _validate_validators(profile["validators"])
    _validate_validators(runtime_validators)
    if profile["validators"] != runtime_validators:
        raise ValueError("profile validators do not match runtime validators")
    if not isinstance(profile["entries"], list):
        raise ValueError("entries must be an array")

    seen = set()
    for entry in profile["entries"]:
        _validate_entry(entry)
        op = "float" if entry["dtype"] == "fp32" else "Half"
        key = (op, tuple(entry[field] for field in _DIMENSION_FIELDS))
        if key in seen:
            raise ValueError("duplicate GEMM key")
        seen.add(key)
    return profile


def _csv_rows(profile):
    rows = [["Validator", key, value] for key, value in profile["validators"].items()]
    for entry in profile["entries"]:
        op = "float" if entry["dtype"] == "fp32" else "Half"
        dimensions = "_".join(str(entry[field]) for field in ("m", "n", "k"))
        strides = "_".join(str(entry[field]) for field in ("lda", "ldb", "ldc"))
        rows.append(
            [
                f"GemmTunableOp_{op}_NN",
                f"nn_{dimensions}_ld_{strides}",
                f"Gemm_Rocblas_{entry['solution']}",
                "0",
            ]
        )
    return rows


def _write_atomic(path: Path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="", dir=path.parent, delete=False
        ) as stream:
            temporary = Path(stream.name)
            csv.writer(stream, lineterminator="\n").writerows(rows)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()


def export_profile(profile_path, runtime_validators_path, output_path):
    profile_path = Path(profile_path)
    runtime_validators_path = Path(runtime_validators_path)
    output_path = Path(output_path)
    profile = _read_json(profile_path)
    runtime_validators = _read_json(runtime_validators_path)
    profile = _validated_profile(profile, runtime_validators)
    _write_atomic(output_path, _csv_rows(profile))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile")
    parser.add_argument("runtime_validators")
    parser.add_argument("output")
    args = parser.parse_args(argv)
    try:
        export_profile(args.profile, args.runtime_validators, args.output)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
