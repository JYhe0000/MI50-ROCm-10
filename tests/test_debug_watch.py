import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts' / 'mi50_debug_watch.py'


class WatchTests(unittest.TestCase):
    def test_record_is_visible_and_synced_before_close(self):
        self.assertTrue(SCRIPT.exists(), 'streaming monitor is missing')
        spec = importlib.util.spec_from_file_location('watch', SCRIPT)
        assert spec is not None and spec.loader is not None
        watch = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(watch)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'events.jsonl'
            writer = watch.Writer(path, echo=False)
            writer.emit('test', {'value': 42})
            record = json.loads(path.read_text())
            self.assertEqual(record['data']['value'], 42)
            self.assertIn('boot_id', record)
            self.assertIn('monotonic_s', record)
            writer.close()


if __name__ == '__main__':
    unittest.main()
