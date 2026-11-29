import re
import subprocess

TOOL = {'api': 1, 'name': 'Heic2Jpg', 'extensions': ['.heic', '.heif'], 'executables': ['magick']}


def encode(source, dest):
    result = subprocess.run(['magick', f'heic:{source}[0]', '-auto-orient', f'jpg:{dest}'], capture_output=True)
    if result.returncode:
        raise ValueError('Could not decode this image. Check the file and the libheif HEVC decoder.')


def run(ctx):
    formats = subprocess.run(['magick', '-list', 'format'], capture_output=True, text=True)
    if formats.returncode or not re.search(r'^\s*HEIC\*?\s+\S+\s+r', formats.stdout, re.M):
        raise ValueError('Install ImageMagick 7 with the HEIC read delegate (libheif)')
    ctx.batch(lambda p: ctx.produce(f'{p.stem}.jpg', lambda dest: encode(p, dest)))
