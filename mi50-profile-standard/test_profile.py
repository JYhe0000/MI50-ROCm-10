import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch


class BootProfile(unittest.TestCase):
    def test_start(self):
        self.assertTrue(Path(__file__).with_name('mi50-standard.py').exists(), 'missing boot helper')
        import runpy
        apply = runpy.run_path(str(Path(__file__).with_name('mi50-standard.py')))['apply']
        with TemporaryDirectory() as tmp:
            d = Path(tmp)
            mode = d / 'power_dpm_force_performance_level'
            mode.write_text('auto')
            (d/'vendor').write_text('0x1002')
            (d/'device').write_text('0x66a1')
            (d/'driver').symlink_to('amdgpu')
            (d/'ras').mkdir()
            for block in ('gfx', 'umc'):
                (d/'ras'/f'{block}_err_count').write_text('ue: 0\nce: 0\n')
            apply(d)
            self.assertEqual(mode.read_text(), 'profile_standard\n')
            mode.write_text('manual')
            with patch.object(Path, 'write_text', return_value=0):
                with self.assertRaises(RuntimeError): apply(d)
            for file, bad in [('device','0x66af'), ('ras/gfx_err_count','ue: 2'), ('ras/umc_err_count','unknown')]:
                old = (d/file).read_text()
                (d/file).write_text(bad)
                with self.assertRaises(RuntimeError): apply(d)
                self.assertEqual(mode.read_text(), 'manual')
                (d/file).write_text(old)


if __name__ == '__main__':
    unittest.main()
