#!/usr/bin/env python3
"""Stream fsynced JSONL telemetry and kernel messages without GPU workloads."""
import argparse
import datetime
import json
import os
from pathlib import Path
import signal
import subprocess
import threading
import time


class Writer:
    def __init__(self, path, echo=True):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.file = path.open('a', encoding='utf-8')
        self.echo = echo
        self.lock = threading.Lock()
        self.boot_id = Path('/proc/sys/kernel/random/boot_id').read_text().strip()
        directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)

    def emit(self, kind, data):
        record = {'time': datetime.datetime.now().astimezone().isoformat(),
                  'monotonic_s': time.monotonic(), 'boot_id': self.boot_id,
                  'kind': kind, 'data': data}
        line = json.dumps(record, ensure_ascii=False)
        with self.lock:
            self.file.write(line + '\n')
            self.file.flush()
            os.fsync(self.file.fileno())
            if self.echo:
                try:
                    print(line, flush=True)
                except BrokenPipeError:
                    self.echo = False

    def close(self):
        self.file.close()


def read_text(path):
    try:
        return Path(path).read_text().strip()
    except OSError as error:
        return {'error': str(error)}


def sample(device):
    paths = {'gpu_busy_percent': device / 'gpu_busy_percent',
             'vram_used_bytes': device / 'mem_info_vram_used',
             'vram_total_bytes': device / 'mem_info_vram_total',
             'sclk_states': device / 'pp_dpm_sclk',
             'mclk_states': device / 'pp_dpm_mclk',
             'performance_level': device / 'power_dpm_force_performance_level',
             'gpu_metrics': device / 'ras' / 'features'}
    for hwmon in (device / 'hwmon').glob('hwmon*'):
        for pattern in ('temp*_input', 'temp*_label', 'power*_average', 'power*_input',
                        'power*_cap', 'fan*_input', 'in*_input', 'freq*_input'):
            for path in hwmon.glob(pattern):
                paths['gpu_' + path.name] = path
    for path in (device / 'ras').glob('*_err_count'):
        paths['ras_' + path.name] = path
    for path in Path('/sys/class/hwmon').glob('hwmon*'):
        if read_text(path / 'name') == 'coretemp':
            for sensor in path.glob('temp*_input'):
                paths['cpu_' + path.name + '_' + sensor.name] = sensor
    data = {name: read_text(path) for name, path in paths.items()}
    data['loadavg'] = read_text('/proc/loadavg')
    data['meminfo'] = read_text('/proc/meminfo')
    data['cpu_stat'] = read_text('/proc/stat').split('\n')[0]
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--device', type=Path, default=Path('/sys/class/drm/card1/device'))
    parser.add_argument('--log', type=Path, required=True)
    parser.add_argument('--interval', type=float, default=1.0)
    parser.add_argument('--duration', type=float, default=0, help='Seconds, zero means continuous')
    args = parser.parse_args()
    if args.interval <= 0 or args.duration < 0:
        parser.error('interval must be positive and duration nonnegative')
    if not args.device.exists():
        parser.error('GPU device directory does not exist')
    writer = Writer(args.log)
    stop = threading.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop.set())
    writer.emit('start', {'pid': os.getpid(), 'device': str(args.device.resolve()),
                          'interval_s': args.interval, 'units': 'raw sysfs: temperature millidegrees C, power microwatts, freq Hz',
                          'kernel': os.uname().release})
    journal = subprocess.Popen(['journalctl', '-k', '-b', '-n', '30', '-f', '-o', 'short-iso-precise', '--no-pager'],
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

    def follow():
        assert journal.stdout is not None
        for line in journal.stdout:
            writer.emit('kernel', line.rstrip())
        writer.emit('journal_exit', {'returncode': journal.wait()})

    thread = threading.Thread(target=follow, daemon=True)
    thread.start()
    start = time.monotonic()
    try:
        while not stop.is_set():
            writer.emit('sample', sample(args.device))
            if journal.poll() is not None:
                raise RuntimeError('kernel journal follower exited')
            if args.duration and time.monotonic() - start >= args.duration:
                break
            stop.wait(args.interval)
    finally:
        journal.terminate()
        try:
            journal.wait(timeout=3)
        except subprocess.TimeoutExpired:
            journal.kill()
            journal.wait()
        thread.join(timeout=3)
        writer.emit('stop', {'elapsed_s': time.monotonic() - start})
        writer.close()


if __name__ == '__main__':
    main()
