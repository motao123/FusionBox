#!/usr/bin/env python3
"""Shared notification dispatcher for FusionBox automation results (Webhook + Telegram).

Reads the existing /etc/fusionbox/notify.conf (same keys as `fusionbox system notify`).
Credentials never appear in argv or output. Missing configuration is not an error for
callers: notify_event() simply reports configured=false.
"""
import argparse
import json
import os
from pathlib import Path
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

CONF_DEFAULT = '/etc/fusionbox/notify.conf'
TIMEOUT = 10
MAX_TEXT = 3500


def conf_path(explicit=None):
    return Path(explicit or os.environ.get('FUSION_NOTIFY_CONF') or CONF_DEFAULT)


def parse_conf(path=None):
    result = {}
    try:
        text = Path(path or conf_path()).read_text(encoding='utf-8', errors='replace')
    except OSError:
        return result
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        key, value = line.split('=', 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
            value = value[1:-1]
        if key in ('TG_BOT_TOKEN', 'TG_CHAT_ID', 'WEBHOOK_URL', 'WEBHOOK_FORMAT'):
            result[key] = value
    return result


def webhook_format(url, fmt='auto'):
    if fmt and fmt != 'auto':
        return fmt if fmt in ('feishu', 'dingtalk', 'wecom', 'ntfy', 'generic') else 'generic'
    try:
        host = (urllib.parse.urlsplit(url).hostname or '').lower()
    except ValueError:
        return 'generic'
    if host in ('open.feishu.cn', 'www.feishu.cn', 'open.larksuite.com'):
        return 'feishu'
    if host == 'oapi.dingtalk.com':
        return 'dingtalk'
    if host == 'qyapi.weixin.qq.com':
        return 'wecom'
    if host == 'ntfy.sh' or host.endswith('.ntfy.sh'):
        return 'ntfy'
    return 'generic'


def _post(url, data, headers, timeout):
    request = urllib.request.Request(url, data=data, headers=headers, method='POST')
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read(65536).decode('utf-8', 'replace')
            return getattr(response, 'status', 200), body
    except urllib.error.HTTPError as error:
        return error.code, ''
    except Exception:  # noqa: BLE001 - network errors are reported as delivery failure
        return None, ''


def _send_telegram(token, chat, text, timeout):
    if not re.fullmatch(r'[0-9]+:[A-Za-z0-9_-]+', token or ''):
        return False
    if not re.fullmatch(r'-?[0-9]+', chat or ''):
        return False
    data = urllib.parse.urlencode({'chat_id': chat, 'text': text}).encode('utf-8')
    status, body = _post('https://api.telegram.org/bot%s/sendMessage' % token, data,
                         {'Content-Type': 'application/x-www-form-urlencoded'}, timeout)
    if status != 200:
        return False
    try:
        payload = json.loads(body)
    except ValueError:
        return False
    return isinstance(payload, dict) and payload.get('ok') is True


def _send_webhook(url, text, fmt, timeout):
    if not re.match(r'^https?://\S+$', url or ''):
        return False
    if any(ch in url for ch in ('"', "'", '\\')):
        return False
    fmt = webhook_format(url, fmt)
    if fmt == 'ntfy':
        data = text.encode('utf-8')
        headers = {'Title': 'FusionBox'}
    else:
        if fmt == 'feishu':
            payload = {'msg_type': 'text', 'content': {'text': text}}
        elif fmt in ('dingtalk', 'wecom'):
            payload = {'msgtype': 'text', 'text': {'content': text}}
        else:
            payload = {'text': text}
        data = json.dumps(payload, ensure_ascii=False).encode('utf-8')
        headers = {'Content-Type': 'application/json'}
    status, body = _post(url, data, headers, timeout)
    if status is None or not 200 <= status < 300:
        return False
    if fmt == 'feishu':
        try:
            payload = json.loads(body)
        except ValueError:
            return False
        return isinstance(payload, dict) and (payload.get('code') == 0 or payload.get('StatusCode') == 0)
    if fmt in ('dingtalk', 'wecom'):
        try:
            payload = json.loads(body)
        except ValueError:
            return False
        return isinstance(payload, dict) and payload.get('errcode') == 0
    return True


def send_message(text, conf=None, timeout=TIMEOUT):
    """Send text through every configured channel; never raises."""
    conf = parse_conf(conf)
    token = conf.get('TG_BOT_TOKEN', '')
    chat = conf.get('TG_CHAT_ID', '')
    url = conf.get('WEBHOOK_URL', '')
    fmt = conf.get('WEBHOOK_FORMAT', 'auto') or 'auto'
    results = []
    if token and chat:
        results.append({'channel': 'telegram', 'sent': _send_telegram(token, chat, text, timeout)})
    if url:
        results.append({'channel': 'webhook', 'sent': _send_webhook(url, text, fmt, timeout)})
    configured = bool(results)
    sent = bool(configured and all(item['sent'] for item in results))
    return {'configured': configured, 'sent': sent,
            'channels': [item['channel'] for item in results if item['sent']],
            'results': results}


def format_text(title=None, body=''):
    if title:
        text = 'FusionBox: ' + str(title)
        if body:
            text += '\n' + str(body)
    else:
        text = str(body or '')
    if len(text) > MAX_TEXT:
        text = text[:MAX_TEXT - 3] + '...'
    return text


def notify_event(title, body='', conf=None, timeout=TIMEOUT):
    text = format_text(title, body)
    try:
        return send_message(text, conf=conf, timeout=timeout)
    except Exception:  # noqa: BLE001 - notifications must never break the caller
        return {'configured': False, 'sent': False, 'channels': [], 'results': []}


def _usage_error(message):
    print('Error: ' + message, file=sys.stderr)
    print('Usage: fusionbox system notify send [--title TITLE] [--stdin] [--json] [TEXT...]', file=sys.stderr)
    return 2


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in ('-h', '--help', 'help'):
        print('Usage: fusionbox system notify send [--title TITLE] [--stdin] [--json] [TEXT...]')
        return 0 if args else 2
    if args[0] != 'send':
        return _usage_error('unsupported action: ' + args[0])
    parser = argparse.ArgumentParser(prog='fusionbox system notify send')
    parser.add_argument('text', nargs='*')
    parser.add_argument('--title', default=None)
    parser.add_argument('--stdin', action='store_true')
    parser.add_argument('--json', action='store_true')
    parsed = parser.parse_args(args[1:])
    if parsed.stdin and parsed.text:
        return _usage_error('--stdin cannot be combined with positional text')
    body = sys.stdin.read() if parsed.stdin else ' '.join(parsed.text)
    body = body.strip()
    if not body:
        return _usage_error('message text is required')
    text = format_text(parsed.title, body)
    result = send_message(text)
    if parsed.json:
        payload = dict(result)
        payload.update({'schema_version': 1, 'tool': 'fusionbox', 'action': 'notify', 'subaction': 'send'})
        print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    elif result['sent']:
        print('Notification sent: ' + ', '.join(result['channels']))
    elif not result['configured']:
        print('Error: no notification target configured (webhook or Telegram)', file=sys.stderr)
    else:
        print('Error: notification delivery failed', file=sys.stderr)
    return 0 if result['sent'] else 1


if __name__ == '__main__':
    sys.exit(main())
