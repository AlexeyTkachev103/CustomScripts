import os
import secrets
from pathlib import Path

from flask import Flask, abort, jsonify, render_template, request, send_from_directory
from werkzeug.exceptions import HTTPException

from .discovery import Registry, require
from .runner import Jobs
from .storage import files, publish, valid_name

ROOT = Path(__file__).resolve().parents[1]


def private_input(setting, data):
    value = os.getenv(setting)
    message = f'Set {setting} to an owner-only file outside data/'
    require(value and Path(value).is_absolute(), message)
    path = Path(value)
    require(not path.is_symlink() and path.is_file() and not path.resolve().is_relative_to(data), message)
    if os.name == 'posix':
        stat = path.stat()
        require(stat.st_uid == os.getuid() and not stat.st_mode & 0o077, message)
    return path


def create_app(config=None):
    app = Flask(__name__)
    app.config.from_mapping(DATA_DIR=os.getenv('CUSTOMSCRIPTS_DATA', ROOT / 'data'),
                            SCRIPTS_DIR=ROOT / 'scripts', STATE_DIR=ROOT / 'instance',
                            MAX_CONTENT_LENGTH=256 * 1024 * 1024,
                            TRUSTED_HOSTS=['localhost', '127.0.0.1', '[::1]'])
    app.config.update(config or {})
    data = Path(app.config['DATA_DIR']).resolve()
    inputs, outputs = data / 'input', data / 'output'
    state = Path(app.config['STATE_DIR'])
    for path in (inputs, outputs, state):
        if path.is_symlink():
            raise ValueError('Data and state folders must not be symlinks')
        path.mkdir(parents=True, exist_ok=True)
    registry = Registry(Path(app.config['SCRIPTS_DIR']), state / 'approvals.json')
    jobs, token = Jobs(), secrets.token_urlsafe(32)

    @app.before_request
    def protect_changes():
        if request.method == 'POST' and not secrets.compare_digest(request.headers.get('X-Dashboard-Token', ''), token):
            abort(403)

    @app.after_request
    def headers(response):
        response.headers.update({'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff',
                                 'Content-Security-Policy': "default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'"})
        return response

    @app.errorhandler(HTTPException)
    def http_error(exc):
        return jsonify(error=exc.description), exc.code

    @app.errorhandler(ValueError)
    def bad_input(exc):
        return jsonify(error=str(exc)), 400

    def get_tool(key):
        return registry.tools.get(key) or abort(404)

    @app.get('/')
    def index():
        return render_template('index.html', token=token)

    def payload():
        body = request.get_json()
        require(isinstance(body, dict), 'Expected a JSON object')
        return body

    @app.get('/api/state')
    def dashboard():
        tools = registry.listing()
        for tool in tools:
            env = tool.get('private_input_env')
            if env and tool['status'] == 'ready':
                try:
                    private_input(env, data)
                except (OSError, ValueError):
                    tool.update(status='needs configuration', reason=f'Set {env} to an owner-only file outside data/')
        return jsonify(tools=tools, inputs=[p.name for p in files(inputs)],
                       outputs=[p.name for p in files(outputs)], job=jobs.snapshot())

    @app.post('/api/rescan')
    def rescan():
        registry.scan()
        return jsonify(ok=True)

    @app.get('/api/tools/<key>/source')
    def source(key):
        tool = get_tool(key)
        return jsonify(source=tool.source, digest=tool.digest)

    @app.post('/api/tools/<key>/approve')
    def approve(key):
        get_tool(key)
        registry.approve(key, payload().get('digest'))
        return jsonify(ok=True)

    @app.post('/api/tools/<key>/run')
    def run(key):
        get_tool(key)
        body = payload()
        t = registry.runnable(key, body.get('digest'))
        options = body.get('options', {})
        schema = t.meta['options']
        require(isinstance(options, dict) and options.keys() <= schema.keys(), 'Unknown option')
        choices = {k: options.get(k, v[0]) for k, v in schema.items()}
        require(all(v in schema[k] for k, v in choices.items()), 'Invalid option choice')
        env = t.meta['private_input_env']
        candidates = [private_input(env, data)] if env else files(inputs)
        selected = [p for p in candidates if p.suffix.lower() in t.meta['extensions']]
        require(selected, 'No compatible input files')
        jobs.start(t, selected, outputs, choices)
        return jsonify(ok=True), 202

    @app.post('/api/tools/<key>/upload')
    def upload(key):
        t = get_tool(key)
        require(t.meta and not t.meta['private_input_env'], 'This tool does not accept uploads')
        f = request.files.get('file')
        require(f is not None and valid_name(f.filename), 'Expected one file with a plain filename')
        require(Path(f.filename).suffix.lower() in t.meta['extensions'], 'Not compatible with the selected tool')
        if not publish(inputs, f.filename, f.save):
            abort(409, 'Input already exists')
        return jsonify(ok=True), 201

    @app.get('/output/<name>')
    def download(name):
        if not valid_name(name) or (outputs / name).is_symlink():
            abort(404)
        return send_from_directory(outputs, name, as_attachment=True)

    return app
