#!/usr/bin/env python3
"""FusionBox read-only MCP server over stdio (newline-delimited JSON-RPC 2.0).

Exposes four read-only tools to AI agents:
  fusionbox_doctor, fusionbox_status, fusionbox_search, fusionbox_market_catalog.
No writes, no shell interpolation: arguments are passed as argv lists.
"""
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
FUSION = ROOT / 'fusion.sh'
CATALOG = ROOT / 'src' / 'lib' / 'market_apps.py'
try:
    VERSION = (ROOT / 'version.txt').read_text(encoding='utf-8').strip() or 'unknown'
except OSError:
    VERSION = 'unknown'
MAX_TEXT = 200000

TOOLS = [
    {
        'name': 'fusionbox_doctor',
        'description': 'Read-only FusionBox environment self-check (platform, install integrity, '
                       'dependencies, docker, disk, memory). Returns JSON with checks and summary.',
        'inputSchema': {'type': 'object', 'properties': {}, 'additionalProperties': False},
    },
    {
        'name': 'fusionbox_status',
        'description': 'Read-only machine-readable host snapshot (os, cpu, memory, disk, '
                       'dependencies, modules). Returns JSON.',
        'inputSchema': {'type': 'object', 'properties': {}, 'additionalProperties': False},
    },
    {
        'name': 'fusionbox_search',
        'description': 'Search FusionBox help text across all modules by keyword (case-insensitive).',
        'inputSchema': {
            'type': 'object',
            'properties': {'query': {'type': 'string', 'description': 'Keyword to search, e.g. dns or ssh'}},
            'required': ['query'],
            'additionalProperties': False,
        },
    },
    {
        'name': 'fusionbox_market_catalog',
        'description': 'Read-only machine-readable catalog of managed applications '
                       '(declarative + legacy). Returns JSON.',
        'inputSchema': {'type': 'object', 'properties': {}, 'additionalProperties': False},
    },
]


def _env():
    env = dict(os.environ)
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    return env


def build_command(name, arguments):
    if not isinstance(arguments, dict):
        raise ValueError('arguments must be an object')
    if name == 'fusionbox_search':
        query = arguments.get('query')
        if not isinstance(query, str) or not query.strip():
            raise ValueError('query must be a non-empty string')
        return ['cli', 'search', query.strip()]
    if name == 'fusionbox_doctor':
        return ['cli', 'doctor', '--json']
    if name == 'fusionbox_status':
        return ['cli', 'status', '--json']
    if name == 'fusionbox_market_catalog':
        return ['py', 'catalog', '--json']
    raise KeyError(name)


def run_command(spec, timeout=90):
    kind, *args = spec
    if kind == 'py':
        argv = [sys.executable, '-B', str(CATALOG)] + args
    else:
        argv = ['bash', str(FUSION)] + args
    try:
        proc = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, env=_env())
    except subprocess.TimeoutExpired:
        return 124, '', 'timeout'
    return proc.returncode, proc.stdout, proc.stderr


def call_tool(name, arguments):
    try:
        spec = build_command(name, arguments)
    except KeyError:
        return {'content': [{'type': 'text', 'text': 'Unknown tool: ' + str(name)}], 'isError': True}
    except ValueError as exc:
        return {'content': [{'type': 'text', 'text': 'Invalid arguments: ' + str(exc)}], 'isError': True}
    rc, out, err = run_command(spec)
    if rc == 0 and out.strip():
        text = out
    else:
        text = (out + ('\n' if out and err else '') + err).strip() or ('exit code %d' % rc)
    if len(text) > MAX_TEXT:
        text = text[:MAX_TEXT] + '\n...[truncated]'
    return {'content': [{'type': 'text', 'text': text}], 'isError': rc != 0}


def handle(message):
    method = message.get('method')
    params = message.get('params') if isinstance(message.get('params'), dict) else {}
    request_id = message.get('id')
    if method == 'initialize':
        result = {
            'protocolVersion': params.get('protocolVersion') or '2024-11-05',
            'capabilities': {'tools': {}},
            'serverInfo': {'name': 'fusionbox', 'version': VERSION},
        }
    elif method == 'tools/list':
        result = {'tools': TOOLS}
    elif method == 'tools/call':
        result = call_tool(params.get('name'), params.get('arguments') or {})
    elif method == 'ping':
        result = {}
    else:
        return {'jsonrpc': '2.0', 'id': request_id,
                'error': {'code': -32601, 'message': 'Method not found: ' + str(method)}}
    return {'jsonrpc': '2.0', 'id': request_id, 'result': result}


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except ValueError:
            sys.stdout.write(json.dumps({'jsonrpc': '2.0', 'id': None,
                                         'error': {'code': -32700, 'message': 'Parse error'}}) + '\n')
            sys.stdout.flush()
            continue
        if not isinstance(message, dict) or 'id' not in message:
            continue  # notification: accepted, no response
        try:
            response = handle(message)
        except Exception as exc:  # noqa: BLE001
            response = {'jsonrpc': '2.0', 'id': message.get('id'),
                        'error': {'code': -32603, 'message': 'Internal error: ' + str(exc)[:200]}}
        sys.stdout.write(json.dumps(response, ensure_ascii=False) + '\n')
        sys.stdout.flush()


if __name__ == '__main__':
    main()
