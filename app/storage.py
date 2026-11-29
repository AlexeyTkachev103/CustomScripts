"""Flat shared directories; publish complete files without clobbering names."""
import os
import re
import tempfile
from pathlib import Path


def valid_name(name):
    return (isinstance(name, str) and bool(name) and not name.startswith('.')
            and not name.endswith((' ', '.')) and len(name.encode()) <= 255
            and not re.search(r'[<>:"/\\|?*\x00-\x1f\x7f]', name)
            and not re.fullmatch(r'(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(\..*)?', name, re.I))


def files(directory):
    return sorted((p for p in directory.iterdir() if valid_name(p.name)
                   and not p.is_symlink() and p.is_file()), key=lambda p: (p.name.casefold(), p.name))


def publish(directory, name, writer):
    """Run writer(path); return False on collision, even across simultaneous writers."""
    if not valid_name(name):
        raise ValueError('Invalid destination filename')
    target = directory / name
    if os.path.lexists(target):
        return False
    with tempfile.TemporaryDirectory(prefix='.staging-', dir=directory) as tmp:
        staged = Path(tmp) / name
        writer(staged)
        if staged.is_symlink() or not staged.is_file():
            raise ValueError('Tool did not create a regular output file')
        try:
            os.link(staged, target)
        except FileExistsError:
            return False
    return True
