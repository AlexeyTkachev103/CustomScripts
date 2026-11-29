import subprocess

TOOL = {'api': 1, 'name': 'WebM2MP4', 'extensions': ['.webm'], 'executables': ['ffmpeg']}


def encode(source, dest):
    result = subprocess.run(['ffmpeg', '-v', 'error', '-nostdin', '-n', '-i', str(source),
                             '-map', '0:v:0', '-map', '0:a:0?', '-c:v', 'libx264',
                             '-vf', 'pad=ceil(iw/2)*2:ceil(ih/2)*2', '-pix_fmt', 'yuv420p',
                             '-c:a', 'aac', '-movflags', '+faststart', str(dest)], capture_output=True)
    if result.returncode:
        raise ValueError('FFmpeg could not convert this video (requires libx264)')


def run(ctx):
    ctx.batch(lambda p: ctx.produce(f'{p.stem}.mp4', lambda dest: encode(p, dest)))
