import tempfile
import unittest
from pathlib import Path

from app.runner import Context


class ToolCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.input = self.root / 'input'
        self.output = self.root / 'output'
        self.input.mkdir()
        self.output.mkdir()

    def file(self, name, text=''):
        path = self.input / name
        path.write_text(text, encoding='utf-8')
        return path

    def ctx(self, **options):
        return Context(sorted(self.input.iterdir()), self.output, options, lambda **kw: None)
