"""Private, server-selected account connection to the shopping worker."""
import http.client
import json
import os
import socket
from pathlib import Path


def connection(account_id):
    path = os.getenv('SUNDAY_SHOPPING_CONNECTIONS_FILE')
    if not path or not account_id:
        return None
    return json.loads(Path(path).read_text()).get(account_id)


def run(account_id, request_id, task, context):
    config = connection(account_id)
    if not config:
        return {'status': 'not_connected', 'message': 'Amazon shopping is not connected for your account.', 'purchased': False}
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.settimeout(600)
    client = http.client.HTTPConnection('localhost', timeout=600)
    try:
        sock.connect(config['socket'])
        client.sock = sock
        client.request('POST', '/shop', json.dumps({'account_id': account_id, 'request_id': request_id,
            'task': task, 'context': context}), {'Content-Type': 'application/json'})
        response = client.getresponse()
        result = json.loads(response.read())
        if response.status != 200:
            raise RuntimeError('Shopping browser is unavailable; no purchase was made. Try again shortly.')
        return result
    finally:
        client.close()
        sock.close()
