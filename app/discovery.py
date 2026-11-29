"""Inspect literal metadata. Never import plugins during discovery."""
import ast
import hashlib
import json
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from threading import RLock


def require(condition, message):
    if not condition:
        raise ValueError(message)


def strings(value):
    return isinstance(value, list) and all(isinstance(s, str) and s for s in value)


def metadata(source, filename):
    tree = ast.parse(source, filename)
    compile(tree, filename, 'exec')  # Also catches e.g. top-level return.
    assignments = [node.value for node in tree.body if isinstance(node, ast.Assign)
                   and any(isinstance(t, ast.Name) and t.id == 'TOOL' for t in node.targets)]
    require(len(assignments) == 1, 'Declare one literal TOOL dictionary')
    m = ast.literal_eval(assignments[0])
    require(isinstance(m, dict) and m.get('api') == 1, 'Expected TOOL api: 1')
    require(isinstance(m.get('name'), str) and m['name'].strip(), 'Missing tool name')
    exts = m.get('extensions')
    require(strings(exts) and exts and all(re.fullmatch(r'\.[a-z0-9]+', e) for e in exts),
            'Declare lowercase extensions, e.g. [".txt"]')
    bins = m.get('executables', [])
    require(strings(bins) and all(re.fullmatch(r'[\w.+-]+', b) for b in bins), 'Invalid executables list')
    opts = m.get('options', {})
    require(isinstance(opts, dict) and all(isinstance(k, str) and strings(v) and v for k, v in opts.items()),
            'Options must map names to nonempty lists of choices')
    env = m.get('private_input_env')
    require(env is None or isinstance(env, str) and re.fullmatch(r'CUSTOMSCRIPTS_[A-Z0-9_]+', env),
            'Invalid private input setting')
    funcs = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'run']
    require(len(funcs) == 1, 'Define run(ctx)')
    args = funcs[0].args
    require(len(args.posonlyargs + args.args) == 1 and not args.kwonlyargs and not args.vararg and not args.kwarg,
            'run must accept one context argument')
    return dict(name=m['name'], extensions=exts, executables=bins, options=opts, private_input_env=env)


@dataclass
class Tool:
    path: Path
    source: str = ''
    digest: str = ''
    meta: dict = field(default_factory=dict)
    error: str = ''

    def public(self, approved):
        missing = [b for b in self.meta.get('executables', []) if not shutil.which(b)]
        status = ('invalid' if self.error else 'missing dependency' if missing else
                  'ready' if approved == self.digest else 'needs approval')
        return {**self.meta, 'id': self.path.stem, 'digest': self.digest, 'status': status,
                'reason': self.error or (f"Install on PATH: {', '.join(missing)}" if missing else '')}


class Registry:
    def __init__(self, directory, state):
        self.directory, self.state = directory, state
        self.lock = RLock()
        self.approvals = json.loads(state.read_text()) if state.exists() else {}
        self.scan()

    def scan(self):
        with self.lock:
            tools = {}
            for path in sorted(self.directory.glob('*.py')):
                t = tools[path.stem] = Tool(path)
                try:
                    require(not path.is_symlink() and path.is_file(), 'Expected regular script file')
                    raw = path.read_bytes()
                    t.source = raw.decode('utf-8')
                    t.digest = hashlib.sha256(raw).hexdigest()
                    require(re.fullmatch(r'[a-z][a-z0-9_]*', path.stem), 'Use a lowercase script id')
                    t.meta = metadata(t.source, path.name)
                except (OSError, ValueError, SyntaxError, TypeError, RecursionError) as exc:
                    t.error = str(exc)
            self.tools = tools

    def listing(self):
        with self.lock:
            return [v.public(self.approvals.get(k)) for k, v in self.tools.items()]

    def checked(self, key, digest):
        t = self.tools.get(key)
        require(t is not None, 'Script no longer available')
        require(not t.error and t.digest == digest and t.path.is_file() and not t.path.is_symlink()
                and hashlib.sha256(t.path.read_bytes()).hexdigest() == digest,
                'Script changed or invalid. Rescan and review its source.')
        return t

    def approve(self, key, digest):
        with self.lock:
            self.checked(key, digest)
            updated = {**self.approvals, key: digest}
            tmp = self.state.with_suffix('.tmp')
            tmp.write_text(json.dumps(updated))
            tmp.replace(self.state)
            self.approvals = updated

    def runnable(self, key, digest):
        with self.lock:
            t = self.checked(key, digest)
            info = t.public(self.approvals.get(key))
            require(info['status'] == 'ready', info['reason'] or 'Review and approve this version first')
            return t  # Worker executes this exact reviewed source, never reimports from disk.
