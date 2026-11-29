from scripts import kindle2obsidian
from tests.base import ToolCase


class Kindle(ToolCase):
    def test_english_russian_and_collisions(self):
        self.file('My Clippings.txt', '\ufeffPsychocybernetics (Maxwell Maltz)\n- Your Highlight at location 617-619 | Added on Tuesday\n\nThe goals\n==========\nBuilding a Second Brain (Tiago Forte)\n- Your Highlight on page 42 | Added on Monday\n\nA method\n==========\nBuilding a Second Brain! (Другой автор)\n– Ваш выделенный отрывок на странице 5 | Добавлено: 3 мая\n\nТекст\n==========\nBuilding a Second Brain! (Other)\n- Your Note on page 2\n\nAnother\n==========\nmalformed\n')
        ctx = self.ctx()
        kindle2obsidian.run(ctx)
        self.assertEqual(len(ctx.outputs), 4)
        self.assertIn('Building a Second Brain! (2).md', ctx.outputs)
        self.assertIn('> The goals', (self.output / 'Psychocybernetics.md').read_text())
        self.assertTrue(any('Текст' in p.read_text() for p in self.output.iterdir()))
        self.assertIn('1 malformed', ctx.errors[0])

    def test_empty_export(self):
        self.file('empty.txt')
        with self.assertRaisesRegex(ValueError, 'No Kindle'):
            kindle2obsidian.run(self.ctx())
