import json
import re
from collections import defaultdict

TOOL = {'api': 1, 'name': 'Kindle2Obsidian', 'extensions': ['.txt']}


def parse(text):
    for block in re.split(r'(?m)^={10,}\s*$', text):
        if not block.strip():
            continue
        lines = block.strip().splitlines()
        if len(lines) < 2 or not lines[1].lstrip().startswith(('-', '–', '—')):
            yield None
            continue
        title = lines[0].strip().lstrip('\ufeff')
        match = re.fullmatch(r'(.*?)\s*\(([^()]*)\)', title)
        book = (match[1].strip(), match[2].strip()) if match else (title, 'Unknown')
        yield book, lines[1].lstrip('-–— '), '\n'.join(lines[2:]).strip()


def run(ctx):
    books = defaultdict(list)
    for n, path in enumerate(ctx.input_files, 1):
        bad = 0
        for item in parse(path.read_text(encoding='utf-8-sig')):
            if item is None:
                bad += 1
            else:
                book, metadata, content = item
                books[book].append((metadata, content))
        if bad:
            ctx.problem(f'{path.name}: {bad} malformed clipping(s) ignored')
        ctx.progress(n, len(ctx.input_files))
    if not books:
        raise ValueError('No Kindle clippings found')
    used = set()
    for (title, author), entries in sorted(books.items()):
        # Leave space for a numeric suffix even for long Unicode titles.
        stem = re.sub(r'[<>:"/\\|?*\x00-\x1f\x7f]', '', title).strip(' .')[:55] or 'Untitled'
        if re.match(r'^(con|prn|aux|nul|com[1-9]|lpt[1-9])(\.|$)', stem, re.I):
            stem = '_' + stem
        name, i = stem, 1
        while name.casefold() in used:
            i += 1
            name = f'{stem} ({i})'
        used.add(name.casefold())
        quote = lambda s: json.dumps(s, ensure_ascii=False)
        lines = ['---', f'title: {quote(title)}', f'author: {quote(author)}', 'type: book',
                 'tags: [book, highlights]', '---', '', f'# {title}', '']
        for idx, (meta, content) in enumerate(entries, 1):
            lines.extend([f'## {idx}. {meta}', '', *(f'> {s}' for s in content.splitlines()), ''])
        ctx.write_text(name + '.md', '\n'.join(lines))
