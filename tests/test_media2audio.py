import shutil
import subprocess
import unittest
import wave
from unittest.mock import patch

from app.discovery import Tool
from scripts import media2audio
from tests.base import ToolCase


class Audio(ToolCase):
    def test_missing_binary_status(self):
        tool = Tool(self.root / 'tool.py', meta=media2audio.TOOL)
        for missing in ['ffmpeg', 'ffprobe']:
            with patch('shutil.which', side_effect=lambda b: None if b == missing else '/bin/tool'):
                self.assertIn(missing, tool.public(None)['reason'])

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'requires FFmpeg')
    def test_convert_and_same_stem(self):
        with wave.open(str(self.input / 'recording.wav'), 'wb') as f:
            f.setparams((1, 2, 8000, 0, 'NONE', 'not compressed'))
            f.writeframes(bytes(4000))
        shutil.copy(self.input / 'recording.wav', self.input / 'recording.mp4')
        ctx = self.ctx(format='mp3')
        media2audio.run(ctx)
        self.assertEqual(ctx.errors, [])
        self.assertEqual(ctx.outputs, ['recording.mp3'])
        self.assertEqual(ctx.skipped, ctx.outputs)
        result = subprocess.check_output(['ffprobe', '-v', 'error', '-select_streams', 'a', '-show_entries',
                                          'stream=codec_name', '-of', 'csv=p=0', str(self.output / ctx.outputs[0])])
        self.assertEqual(result.strip(), b'mp3')
        again = self.ctx(format='mp3')
        media2audio.run(again)
        self.assertEqual(len(again.skipped), 2)
