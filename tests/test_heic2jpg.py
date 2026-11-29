import shutil
import unittest
from pathlib import Path
from subprocess import CompletedProcess
from unittest.mock import patch

from scripts import heic2jpg
from tests.base import ToolCase


class Heic(ToolCase):
    def test_missing_delegate(self):
        with patch('scripts.heic2jpg.subprocess.run', return_value=CompletedProcess([], 0, stdout='')):
            with self.assertRaisesRegex(ValueError, 'libheif'):
                heic2jpg.run(self.ctx())

    def test_conversion_error(self):
        self.file('corrupt.heic')
        with patch('scripts.heic2jpg.subprocess.run', side_effect=[CompletedProcess([], 0, stdout=' HEIC* HEIC rw+'), CompletedProcess([], 1)]):
            ctx = self.ctx()
            heic2jpg.run(ctx)
            self.assertEqual(len(ctx.errors), 1)
            self.assertEqual(list(self.output.iterdir()), [])

    @unittest.skipUnless(shutil.which('magick'), 'requires ImageMagick 7 with HEIC')
    def test_real_heic_and_corrupt_file(self):
        shutil.copy(Path(__file__).with_name('fixtures') / 'tile.heic', self.input)
        self.file('corrupt.heic', 'not an image')
        ctx = self.ctx()
        heic2jpg.run(ctx)
        self.assertEqual(ctx.outputs, ['tile.jpg'])
        self.assertTrue((self.output / 'tile.jpg').read_bytes().startswith(b'\xff\xd8'))
        self.assertIn('corrupt.heic', ctx.errors[0])
