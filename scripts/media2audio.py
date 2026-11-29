import subprocess

TOOL = {
    'api': 1, 'name': 'Media2Audio', 'executables': ['ffmpeg', 'ffprobe'],
    'extensions': ['.aac', '.avi', '.flac', '.m4a', '.mkv', '.mov', '.mp3', '.mp4',
                   '.ogg', '.opus', '.wav', '.webm'],
    'options': {'format': ['mp3', 'm4a', 'aac', 'flac', 'wav']},
}


def encode(source, dest, fmt):
    probe = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'a:0', '-show_entries',
                            'stream=codec_name', '-of', 'csv=p=0', str(source)], capture_output=True)
    if probe.returncode or not probe.stdout.strip():
        raise ValueError('No readable audio stream')
    codec = {'mp3': ['libmp3lame', '-q:a', '2'], 'flac': ['flac'], 'wav': ['pcm_s16le']}.get(fmt)
    if codec is None:
        codec = ['copy'] if probe.stdout.strip() == b'aac' else ['aac', '-b:a', '192k']
    result = subprocess.run(['ffmpeg', '-v', 'error', '-nostdin', '-n', '-i', str(source),
                             '-map', '0:a:0', '-vn', '-map_metadata', '0', '-c:a', *codec, str(dest)],
                            capture_output=True)
    if result.returncode:
        raise ValueError('FFmpeg could not encode the selected audio format')


def run(ctx):
    fmt = ctx.options['format']
    ctx.batch(lambda p: ctx.produce(f'{p.stem}.{fmt}', lambda dest: encode(p, dest, fmt)))
