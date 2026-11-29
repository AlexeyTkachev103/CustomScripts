import shutil
import subprocess
import unittest

from scripts import webm2mp4
from tests.base import ToolCase


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'requires FFmpeg')
class WebM(ToolCase):
    def test_batch_with_and_without_audio_and_corrupt_input(self):
        for name in ('silent', 'sound'):
            cmd = ['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'color=s=32x32:r=5']
            if name == 'sound':
                cmd.extend(['-f', 'lavfi', '-i', 'sine', '-c:a', 'libopus'])
            subprocess.run([*cmd, '-c:v', 'libvpx', '-t', '0.4', str(self.input / (name + '.webm'))], check=True)
        self.file('broken.webm', 'bad')
        ctx = self.ctx()
        webm2mp4.run(ctx)
        self.assertEqual(ctx.outputs, ['silent.mp4', 'sound.mp4'])
        self.assertIn('broken.webm', ctx.errors[0])
        self.assertFalse((self.output / 'broken.mp4').exists())
        for name in ctx.outputs:
            codecs = subprocess.check_output(['ffprobe', '-v', 'error', '-show_entries', 'stream=codec_name',
                                              '-of', 'csv=p=0', str(self.output / name)]).splitlines()
            self.assertIn(b'h264', codecs)
            self.assertEqual(b'aac' in codecs, name == 'sound.mp4')
