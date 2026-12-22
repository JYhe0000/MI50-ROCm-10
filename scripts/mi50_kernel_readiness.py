#!/usr/bin/env python3
"""Inspect Linux amdgpu/KFD and Vega20 firmware readiness without changing state."""

from __future__ import annotations

import argparse
import json
import os
import re
from pathlib import Path
from typing import Any, TypedDict
import platform
import sys


TARGET = "gfx906"
VEGA20_FIRMWARE = (
    "vega20_asd.bin",
    "vega20_ce.bin",
    "vega20_me.bin",
    "vega20_mec.bin",
    "vega20_mec2.bin",
    "vega20_pfp.bin",
    "vega20_rlc.bin",
    "vega20_sdma.bin",
    "vega20_sdma1.bin",
    "vega20_smc.bin",
    "vega20_uvd.bin",
    "vega20_vcn.bin",
)
# Media-engine payloads.  They are not required for HIP/compute execution and
# distributions do not always ship them (this host has uvd/vce but no vcn for
# gfx906), so a gap here is reported without failing compute readiness.
VEGA20_MEDIA_FIRMWARE = frozenset(
    {"vega20_uvd.bin", "vega20_vcn.bin", "vega20_vce.bin"}
)


class _FirmwareInventory(TypedDict):
    root: str
    expected_family: str
    status: str
    found: dict[str, str]
    compressed: list[str]
    missing: list[str]
    missing_core: list[str]
    missing_media: list[str]


def _read(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8", errors="replace").strip()
    except (OSError, UnicodeError):
        return None


def _uevent(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    content = _read(path / "uevent")
    if content:
        for line in content.splitlines():
            if "=" in line:
                key, value = line.split("=", 1)
                values[key] = value
    return values


def _drm_devices(sysfs_root: Path) -> list[dict[str, object]]:
    drm_root = sysfs_root / "class" / "drm"
    devices: list[dict[str, object]] = []
    if not drm_root.is_dir():
        return devices
    for card in sorted(drm_root.iterdir()):
        if not re.fullmatch(r"card\d+", card.name):
            continue
        device = card / "device"
        if not device.exists():
            continue
        values = _uevent(device)
        driver = values.get("DRIVER")
        if not driver and device.joinpath("driver").exists():
            try:
                driver = device.joinpath("driver").resolve().name
            except OSError:
                pass
        devices.append(
            {
                "card": card.name,
                "driver": driver,
                "pci_id": values.get("PCI_ID"),
                "pci_class": values.get("PCI_CLASS"),
                "pci_subsys_id": values.get("PCI_SUBSYS_ID"),
                "uevent": values,
            }
        )
    return devices


def _firmware_file(location: Path, name: str) -> Path | None:
    """Return ``name`` or its compressed ``.zst`` form, if present.

    Modern Linux distributions ship amdgpu firmware compressed (the kernel
    decompresses it via the firmware loader), so requiring the plain ``.bin``
    name would report a healthy Vega20 card as missing firmware.
    """

    for candidate in (location / name, location / f"{name}.zst"):
        if candidate.is_file():
            return candidate
    return None


def _firmware_inventory(firmware_root: Path, *, amdgpu_present: bool) -> _FirmwareInventory:
    locations = (firmware_root / "amdgpu", firmware_root)
    found: dict[str, str] = {}
    missing: list[str] = []
    for name in VEGA20_FIRMWARE:
        resolved: Path | None = None
        for location in locations:
            resolved = _firmware_file(location, name)
            if resolved is not None:
                break
        if resolved is None:
            missing.append(name)
        else:
            found[name] = str(resolved)
    missing_core = [name for name in missing if name not in VEGA20_MEDIA_FIRMWARE]
    missing_media = [name for name in missing if name in VEGA20_MEDIA_FIRMWARE]
    if not amdgpu_present:
        status = "not-evaluable-without-amdgpu"
    elif missing_core:
        status = "missing"
    else:
        status = "pass"
    return {
        "root": str(firmware_root),
        "expected_family": "Vega20/gfx906",
        "status": status,
        "found": found,
        # Names whose firmware is only available compressed; reported so a
        # consumer can tell compressed from uncompressed payloads.
        "compressed": sorted(name for name, path in found.items() if path.endswith(".zst")),
        "missing": missing,
        "missing_core": missing_core,
        "missing_media": missing_media,
    }


def collect_readiness(
    *,
    sysfs_root: Path = Path("/sys"),
    firmware_root: Path = Path("/lib/firmware"),
    dev_root: Path = Path("/dev"),
) -> dict[str, Any]:
    """Return a host-only readiness report; no command or device is modified."""

    sysfs_root = sysfs_root.resolve()
    firmware_root = firmware_root.resolve()
    dev_root = dev_root.resolve()
    drm_devices = _drm_devices(sysfs_root)
    amdgpu_devices = [device for device in drm_devices if device.get("driver") == "amdgpu"]
    amdgpu_module = sysfs_root / "module" / "amdgpu"
    kfd_module = sysfs_root / "module" / "kfd"
    kfd_device = (dev_root / "kfd").exists()
    dri_device = (dev_root / "dri").is_dir()
    errors: list[str] = []
    overrides = [
        key
        for key in ("HSA_OVERRIDE_GFX_VERSION", "ROCR_OVERRIDE_GFX_VERSION")
        if os.environ.get(key)
    ]
    if overrides:
        errors.append("ISA override is set: " + ", ".join(overrides))

    firmware = _firmware_inventory(firmware_root, amdgpu_present=bool(amdgpu_devices))
    if amdgpu_devices and not amdgpu_module.is_dir():
        errors.append("DRM reports amdgpu-bound devices but /sys/module/amdgpu is absent")
    # /dev/kfd is what userspace actually needs; /sys/module/kfd is absent
    # when KFD is built into the kernel, so accept either as evidence.
    kfd_available = kfd_device or kfd_module.is_dir()
    if amdgpu_devices and not kfd_available:
        errors.append(
            "amdgpu devices are present but KFD is unavailable "
            "(no /dev/kfd and no /sys/module/kfd)"
        )
    if amdgpu_devices and firmware["missing_core"]:
        errors.append(
            "missing expected Vega20 firmware: " + ", ".join(firmware["missing_core"])
        )
    warnings: list[str] = []
    if amdgpu_devices and firmware["missing_media"]:
        warnings.append(
            "media firmware missing (not required for compute): "
            + ", ".join(firmware["missing_media"])
        )

    if errors:
        status = "fail"
    elif not amdgpu_devices or not kfd_device:
        status = "GPU-test-pending"
    else:
        status = "ready-for-rocr"
    return {
        "schema_version": 1,
        "target": TARGET,
        "platform": {"system": platform.system(), "release": platform.release()},
        "status": status,
        "errors": errors,
        "warnings": warnings,
        "modules": {
            "amdgpu": {"loaded": amdgpu_module.is_dir(), "version": _read(amdgpu_module / "version")},
            "kfd": {"loaded": kfd_module.is_dir()},
        },
        "devices": {"/dev/kfd": kfd_device, "/dev/dri": dri_device},
        "drm_devices": drm_devices,
        "amdgpu_devices": amdgpu_devices,
        "firmware": firmware,
        "policy": {
            "required_driver": "Linux amdgpu + KFD",
            "required_architecture": TARGET,
            "isa_override_allowed": False,
            "runtime_claim": "readiness only; native MI50 execution still requires the full hardware test suite",
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sysfs-root", type=Path, default=Path("/sys"))
    parser.add_argument("--firmware-root", type=Path, default=Path("/lib/firmware"))
    parser.add_argument("--dev-root", type=Path, default=Path("/dev"))
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    report = collect_readiness(
        sysfs_root=args.sysfs_root,
        firmware_root=args.firmware_root,
        dev_root=args.dev_root,
    )
    payload = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(payload, encoding="utf-8")
    else:
        sys.stdout.write(payload)
    return 1 if report["status"] == "fail" else 0


if __name__ == "__main__":
    raise SystemExit(main())
