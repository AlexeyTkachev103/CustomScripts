TOOL = {'api': 1, 'name': 'MarkdownMerge', 'extensions': ['.md']}


def run(ctx):
    sources = sorted((p for p in ctx.input_files if p.name.casefold() != 'union.md'),
                     key=lambda p: (p.stat().st_mtime_ns, p.name.casefold(), p.name))
    if not sources:
        raise ValueError('No Markdown files other than union.md')

    def merge(path):
        with path.open('w', encoding='utf-8') as out:
            for n, source in enumerate(sources, 1):
                text = source.read_text(encoding='utf-8')
                if n > 1:
                    out.write('\n---\n')
                out.write(f'{source.stem}\n{text}')
                if text and not text.endswith('\n'):
                    out.write('\n')
                ctx.progress(n, len(sources))

    ctx.produce('union.md', merge)
