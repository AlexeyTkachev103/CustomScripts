import io
import os
import re
import shutil
import threading
import time
from pathlib import Path
from unittest.mock import patch

from app import ROOT, create_app
from app.runner import Context
from tests.base import ToolCase


class Dashboard(ToolCase):
    def setUp(self):
        super().setUp()
        self.scripts = self.root / 'scripts'
        shutil.copytree(ROOT / 'scripts', self.scripts, ignore=shutil.ignore_patterns('__pycache__'))
        self.config = dict(TESTING=True, SCRIPTS_DIR=self.scripts, DATA_DIR=self.root, STATE_DIR=self.root / 'instance')
        self.connect()

    def connect(self):
        self.client = create_app(self.config).test_client()
        html = self.client.get('/').get_data(as_text=True)
        self.headers = {'X-Dashboard-Token': re.search(r'name="dashboard-token" content="([^"]+)"', html)[1]}

    def state(self):
        return self.client.get('/api/state').json

    def tool(self, key):
        return next(t for t in self.state()['tools'] if t['id'] == key)

    def post(self, path, **kwargs):
        return self.client.post('/api/' + path, headers=self.headers, **kwargs)

    def approve(self, key):
        digest = self.client.get(f'/api/tools/{key}/source').json['digest']
        self.assertEqual(self.post(f'tools/{key}/approve', json={'digest': digest}).status_code, 200)
        return digest

    def run_job(self, key, digest, **options):
        return self.post(f'tools/{key}/run', json=dict(digest=digest, options=options))

    def wait(self):
        for _ in range(200):
            j = self.state()['job']
            if j['status'] != 'running':
                return j
            time.sleep(.01)
        self.fail('Job timed out')

    def test_migration_has_working_manifests_and_test_files(self):
        tools = self.state()['tools']
        for t in tools:
            with self.subTest(t=t['id']):
                self.assertNotEqual(t['status'], 'invalid', t['reason'])
                self.assertTrue((ROOT / 'tests' / f"test_{t['id']}.py").is_file())
        self.assertTrue({'heic2jpg', 'kindle2obsidian', 'markdown_merge', 'media2audio', 'webm2mp4'} <= {t['id'] for t in tools})

    def test_disk_upload_run_download_and_restart(self):
        self.file('disk.md', 'from disk')
        upload = lambda: self.post('tools/markdown_merge/upload', data={'file': (io.BytesIO(b'uploaded'), 'web.md')})
        self.assertEqual(upload().status_code, 201)
        self.assertEqual(upload().status_code, 409)
        self.assertEqual((self.input / 'web.md').read_bytes(), b'uploaded')
        self.assertEqual(self.state()['inputs'], ['disk.md', 'web.md'])
        key = 'markdown_merge'
        digest = self.tool(key)['digest']
        self.assertEqual(self.run_job(key, digest).status_code, 400)
        self.approve(key)
        self.assertEqual(self.run_job(key, digest).status_code, 202)
        self.assertEqual(self.wait()['done'], 2)
        with self.client.get('/output/union.md') as r:
            self.assertIn('attachment', r.headers['Content-Disposition'])
            self.assertIn(b'uploaded', r.data)
            self.assertEqual(r.data, (self.output / 'union.md').read_bytes())
        self.connect()
        self.assertEqual(self.tool(key)['status'], 'ready')
        self.assertEqual(self.state()['outputs'], ['union.md'])

    def test_discovery_is_static_and_revision_bound(self):
        marker = self.root / 'executed'
        p = self.scripts / 'future.py'
        p.write_text(f"from pathlib import Path\nPath({str(marker)!r}).touch()\nTOOL = {{'api':1,'name':'Future','extensions':['.txt']}}\ndef run(ctx): ctx.write_text('future.txt', 'ok')\n")
        (self.scripts / 'invalid.py').write_text('def incomplete(!!!')
        self.post('rescan')
        self.assertEqual(self.tool('invalid')['status'], 'invalid')
        self.assertIn('incomplete', self.client.get('/api/tools/invalid/source').json['source'])
        digest = self.approve('future')
        self.assertFalse(marker.exists())
        self.file('sample.txt')
        p.write_text(p.read_text() + '# edited')
        self.assertEqual(self.run_job('future', digest).status_code, 400)
        self.post('rescan')
        self.assertEqual(self.tool('future')['status'], 'needs approval')
        self.assertEqual(self.post('tools/future/approve', json={'digest': digest}).status_code, 400)
        self.assertFalse(marker.exists())
        self.assertEqual(self.run_job('future', self.approve('future')).status_code, 202)
        self.assertEqual(self.wait()['outputs'], ['future.txt'])
        self.assertTrue(marker.exists())

    def test_readme_example_and_cross_tool_collision(self):
        snippet = (ROOT / 'README.md').read_text().split('```python\n', 1)[1].split('```', 1)[0]
        for key in ['uppercase_text', 'other']:
            (self.scripts / (key + '.py')).write_text(snippet)
        self.post('rescan')
        self.file('example.txt', 'hello')
        self.run_job('uppercase_text', self.approve('uppercase_text'))
        self.assertEqual(self.wait()['outputs'], ['example.upper.txt'])
        self.file('example.txt', 'edited')
        self.run_job('other', self.approve('other'))
        self.assertEqual(self.wait()['skipped'], ['example.upper.txt'])
        self.assertEqual((self.output / 'example.upper.txt').read_text(), 'HELLO')

    def test_busy_progress_and_snapshot(self):
        key = 'markdown_merge'
        self.file('first.md')
        digest = self.approve(key)
        started, release = threading.Event(), threading.Event()
        original = Context.progress

        def pause(ctx, done, total):
            original(ctx, done, total)
            started.set()
            release.wait(3)

        with patch.object(Context, 'progress', pause):
            self.run_job(key, digest)
            try:
                self.assertTrue(started.wait(2))
                self.assertEqual(self.state()['job']['total'], 1)
                self.assertEqual(self.state()['outputs'], [])
                self.file('later.md')
                self.assertIn('already running', self.run_job(key, digest).json['error'])
            finally:
                release.set()
            self.assertEqual(self.wait()['status'], 'done')
        self.assertNotIn('later', (self.output / 'union.md').read_text())

    def test_upload_and_download_boundaries(self):
        self.assertEqual(self.client.post('/api/rescan').status_code, 403)
        self.assertEqual(self.client.get('/', headers={'Host': 'unrelated.example'}).status_code, 400)
        (self.output / 'link.txt').symlink_to(self.scripts / 'markdown_merge.py')
        self.assertEqual(self.state()['outputs'], [])
        self.assertEqual(self.client.get('/output/link.txt').status_code, 404)
        for name in ['../evil.md', 'illegal.py', '.hidden.md']:
            self.assertEqual(self.post('tools/markdown_merge/upload', data={'file': (io.BytesIO(b''), name)}).status_code, 400)
        self.assertEqual(self.state()['inputs'], [])

    def test_private_input_and_redacted_result(self):
        # Exercise private-input support without depending on an installed tool.
        key = 'private_preview'
        (self.scripts / f'{key}.py').write_text(
            "TOOL = {'api': 1, 'name': 'Private preview', 'extensions': ['.csv'], "
            "'private_input_env': 'CUSTOMSCRIPTS_PRIVATE_CSV'}\n"
            "def run(ctx):\n"
            "    rows = ctx.input_files[0].read_text().splitlines()[1:]\n"
            "    ctx.write_text('preview.txt', f'rows: {len(rows)}')\n"
        )
        self.post('rescan')
        self.assertEqual(self.post(f'tools/{key}/upload', data={'file': (io.BytesIO(b''), 'pw.csv')}).status_code, 400)
        digest = self.approve(key)
        path = self.file('unsafe.csv')
        path.chmod(0o600)
        with patch.dict(os.environ, CUSTOMSCRIPTS_PRIVATE_CSV=str(path)):
            self.assertEqual(self.run_job(key, digest).status_code, 400)
        # Move outside the dedicated data root; never use a real password store.
        self.config['DATA_DIR'] = self.root / 'shared'
        self.connect()
        path.write_text('title,login,password,notes\nsite,user,SECRET,note\n')
        with patch.dict(os.environ, CUSTOMSCRIPTS_PRIVATE_CSV=str(path)):
            self.assertEqual(self.run_job(key, digest).status_code, 202)
            self.assertEqual(self.wait()['status'], 'done')
        with self.client.get('/output/preview.txt') as r:
            self.assertEqual(r.data, b'rows: 1')
        self.assertEqual(self.state()['inputs'], [])
