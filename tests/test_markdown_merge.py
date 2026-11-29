import os

from scripts import markdown_merge
from tests.base import ToolCase


class Markdown(ToolCase):
    def test_order_and_protection(self):
        for name, stamp in [('z', 0), ('b', 10), ('a', 10), ('union', 0)]:
            os.utime(self.file(name + '.md', 'body ' + name), (stamp, stamp))
        ctx = self.ctx()
        markdown_merge.run(ctx)
        result = self.output / 'union.md'
        self.assertEqual(result.read_text(), 'z\nbody z\n\n---\na\nbody a\n\n---\nb\nbody b\n')
        result.write_text('preserve')
        markdown_merge.run(ctx)
        self.assertEqual(result.read_text(), 'preserve')
        self.assertEqual(ctx.skipped, ['union.md'])

    def test_failed_read_leaves_no_output(self):
        self.file('bad.md').write_bytes(b'\xff')
        with self.assertRaises(UnicodeError):
            markdown_merge.run(self.ctx())
        self.assertEqual(list(self.output.iterdir()), [])
