import copy
import subprocess
import sys
import threading
from types import ModuleType

from .storage import publish


class Context:
    def __init__(self, inputs, output, options, update):
        self.input_files = tuple(inputs)
        self.options = options
        self._output, self._update = output, update
        self.outputs, self.skipped, self.errors = [], [], []

    def progress(self, done, total):
        self._update(done=done, total=total)

    def problem(self, message):
        self.errors.append(str(message))
        self._update(errors=self.errors.copy())

    def produce(self, name, writer):
        if publish(self._output, name, writer):
            self.outputs.append(name)
        else:
            self.skipped.append(name)
        self._update(outputs=self.outputs.copy(), skipped=self.skipped.copy())

    def write_text(self, name, text):
        self.produce(name, lambda p: p.write_text(text, encoding='utf-8'))

    def batch(self, convert):
        """Continue other files if one conversion fails."""
        for n, source in enumerate(self.input_files, 1):
            try:
                convert(source)
            except (ValueError, OSError, RuntimeError, subprocess.SubprocessError) as exc:
                self.problem(f'{source.name}: {exc}')
            self.progress(n, len(self.input_files))


class Jobs:
    def __init__(self):
        self.lock = threading.Lock()
        self.state = {'status': 'idle', 'outputs': [], 'skipped': [], 'errors': []}

    def snapshot(self):
        with self.lock:
            return copy.deepcopy(self.state)

    def update(self, **fields):
        with self.lock:
            self.state.update(fields)

    def start(self, tool, inputs, output, options):
        with self.lock:
            if self.state['status'] == 'running':
                raise ValueError('A job is already running')
            self.state = dict(tool=tool.path.stem, status='running', done=0, total=None,
                              outputs=[], skipped=[], errors=[])
        thread = threading.Thread(target=self._work, args=(tool, inputs, output, options), daemon=True)
        thread.start()

    def _work(self, tool, inputs, output, options):
        ctx = Context(inputs, output, options, self.update)
        module = ModuleType('_customscripts_tool_' + tool.path.stem)
        module.__file__ = str(tool.path)
        sys.modules[module.__name__] = module
        try:
            exec(compile(tool.source, module.__file__, 'exec'), module.__dict__)
            module.run(ctx)
        except BaseException as exc:  # Even a plugin calling sys.exit must release the runner.
            ctx.problem('Private input processing failed' if tool.meta['private_input_env'] else str(exc) or type(exc).__name__)
        finally:
            sys.modules.pop(module.__name__, None)
            self.update(status='failed' if ctx.errors else 'done')
