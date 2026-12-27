#!/usr/bin/python3
"""Apply the single-card profile at boot; never start a GPU workload."""
from pathlib import Path
import re
import time

DEVICE = Path('/sys/bus/pci/devices/0000:06:00.0')
MODE = 'profile_standard'


def apply(device):
    profile = device / 'power_dpm_force_performance_level'
    counters = [device / 'ras' / f'{block}_err_count' for block in ('gfx', 'umc')]
    deadline = time.monotonic() + 60
    while not all(p.exists() for p in [profile, *counters]):
        if time.monotonic() >= deadline:
            raise RuntimeError('DPM or RAS sysfs not ready')
        time.sleep(1)
    ids = tuple((device / name).read_text().strip() for name in ('vendor', 'device'))
    if ids != ('0x1002', '0x66a1') or (device / 'driver').resolve().name != 'amdgpu':
        raise RuntimeError('Unexpected PCI identity or driver')
    for path in counters:
        if re.findall(r'^ue:[ \t]*(.*)$', path.read_text(), re.M) != ['0']:
            raise RuntimeError(f'Nonzero or unreadable UE: {path}')
    profile.write_text(MODE + '\n')
    actual = profile.read_text().strip()
    if actual != MODE:
        raise RuntimeError(f'Expected {MODE}, got {actual!r}')
    print(device.name, actual, flush=True)


if __name__ == '__main__':
    apply(DEVICE)
