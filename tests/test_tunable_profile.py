import csv
import json
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.export_tunable_profile import export_profile


VALIDATORS = {"rocm_version": "6.2.0", "device": "gfx906"}


def profile(*entries):
    return {
        "schema_version": 1,
        "validators": VALIDATORS,
        "entries": list(entries),
    }


def entry(dtype="fp32", m=2, n=3, k=4, lda=2, ldb=4, ldc=2, solution=-605):
    return {
        "dtype": dtype,
        "m": m,
        "n": n,
        "k": k,
        "lda": lda,
        "ldb": ldb,
        "ldc": ldc,
        "solution": solution,
        "evidence": "measured on MI50",
    }


def write_json(path, value):
    path.write_text(json.dumps(value), encoding="utf-8")


def test_exports_validators_and_float_gemm_rows(tmp_path):
    profile_path = tmp_path / "profile.json"
    runtime_path = tmp_path / "runtime.json"
    output_path = tmp_path / "tunable.csv"
    write_json(profile_path, profile(entry()))
    write_json(runtime_path, VALIDATORS)

    export_profile(profile_path, runtime_path, output_path)

    assert output_path.read_text(encoding="utf-8") == (
        "Validator,rocm_version,6.2.0\n"
        "Validator,device,gfx906\n"
        "GemmTunableOp_float_NN,nn_2_3_4_ld_2_4_2,Gemm_Rocblas_-605,0\n"
    )


def test_cli_exports_half_and_is_atomic_on_validation_error(tmp_path):
    profile_path = tmp_path / "profile.json"
    runtime_path = tmp_path / "runtime.json"
    output_path = tmp_path / "tunable.csv"
    write_json(profile_path, profile(entry(dtype="fp16", m=8, n=9, k=10, lda=8, ldb=10, ldc=8)))
    write_json(runtime_path, VALIDATORS)

    result = subprocess.run(
        [sys.executable, "scripts/export_tunable_profile.py", str(profile_path), str(runtime_path), str(output_path)],
        cwd=Path(__file__).parents[1],
        text=True,
        capture_output=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert "GemmTunableOp_Half_NN,nn_8_9_10_ld_8_10_8,Gemm_Rocblas_-605,0" in output_path.read_text(encoding="utf-8")

    write_json(runtime_path, {"device": "other"})
    result = subprocess.run(
        [sys.executable, "scripts/export_tunable_profile.py", str(profile_path), str(runtime_path), str(output_path)],
        cwd=Path(__file__).parents[1],
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode != 0
    assert output_path.read_text(encoding="utf-8").startswith("Validator,rocm_version,6.2.0\n")


@pytest.mark.parametrize(
    "bad_entry, message",
    [
        (entry(dtype="bf16"), "dtype"),
        (entry(m=0), "positive"),
        (entry(lda=1), "leading dimension"),
        (entry(solution=-10), "solution"),
        (entry(solution="-605"), "solution"),
    ],
)
def test_rejects_invalid_entries(tmp_path, bad_entry, message):
    profile_path = tmp_path / "profile.json"
    runtime_path = tmp_path / "runtime.json"
    output_path = tmp_path / "out.csv"
    write_json(profile_path, profile(bad_entry))
    write_json(runtime_path, VALIDATORS)

    with pytest.raises(ValueError, match=message):
        export_profile(profile_path, runtime_path, output_path)
    assert not output_path.exists()


def test_rejects_duplicate_gemm_key_and_validator_mismatch(tmp_path):
    profile_path = tmp_path / "profile.json"
    runtime_path = tmp_path / "runtime.json"
    output_path = tmp_path / "out.csv"
    write_json(profile_path, profile(entry(), entry()))
    write_json(runtime_path, VALIDATORS)

    with pytest.raises(ValueError, match="duplicate"):
        export_profile(profile_path, runtime_path, output_path)

    write_json(profile_path, profile(entry()))
    write_json(runtime_path, {"device": "gfx906", "rocm_version": "other"})
    with pytest.raises(ValueError, match="validators"):
        export_profile(profile_path, runtime_path, output_path)

def test_rejects_boolean_schema_and_nonstring_validator_values(tmp_path):
    profile_path = tmp_path / "profile.json"
    runtime_path = tmp_path / "runtime.json"
    value = profile(entry())
    value["schema_version"] = True
    write_json(profile_path, value)
    write_json(runtime_path, VALIDATORS)
    with pytest.raises(ValueError, match="schema_version"):
        export_profile(profile_path, runtime_path, tmp_path / "out.csv")
    value = profile(entry())
    value["validators"] = {"PT_VERSION": 213}
    write_json(profile_path, value)
    write_json(runtime_path, value["validators"])
    with pytest.raises(ValueError, match="validator"):
        export_profile(profile_path, runtime_path, tmp_path / "out.csv")

def test_atomic_replace_failure_preserves_existing_output(tmp_path, monkeypatch):
    from scripts import export_tunable_profile as module
    profile_path = tmp_path / "profile.json"
    runtime_path = tmp_path / "runtime.json"
    output_path = tmp_path / "selected.csv"
    write_json(profile_path, profile(entry()))
    write_json(runtime_path, VALIDATORS)
    output_path.write_text("existing-data", encoding="utf-8")

    def refuse_replace(source, destination):
        raise OSError("simulated replace failure")

    monkeypatch.setattr(module.os, "replace", refuse_replace)
    with pytest.raises(OSError, match="simulated"):
        export_profile(profile_path, runtime_path, output_path)
    assert output_path.read_text(encoding="utf-8") == "existing-data"
    assert sorted(path.name for path in tmp_path.iterdir()) == ["profile.json", "runtime.json", "selected.csv"]
