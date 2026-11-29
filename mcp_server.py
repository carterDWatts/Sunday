"""MCP stdio adapter; launch over SSH for an agent with access to Valley."""
import json
import os
import sys
import urllib.request
import urllib.error
from pathlib import Path
from grocery import Store, ACTIONS, READ_ACTIONS, Invalid, ROOT

os.umask(0o077)
endpoint=os.environ.get('SUNDAY_URL','').rstrip('/')
agent_token=os.environ.get('SUNDAY_TOKEN','')
store = None if endpoint else Store(os.environ.get('GROCERY_DB', str(ROOT/'runtime/health.sqlite')))

def dispatch(action,args):
    if not endpoint:return store.dispatch(action,args)
    if not endpoint.startswith('https://'):raise Invalid('SUNDAY_URL must use HTTPS')
    if not agent_token:raise Invalid('Set the account-scoped SUNDAY_TOKEN')
    request=urllib.request.Request(endpoint+'/action',data=json.dumps({'action':action,'args':args}).encode(),headers={'Content-Type':'application/json','Authorization':'Bearer '+agent_token})
    try:
        with urllib.request.urlopen(request,timeout=30) as response:return json.load(response)['result']
    except urllib.error.HTTPError as e:
        try:message=json.load(e).get('error','Service request failed')
        except Exception:message='Service request failed'
        raise Invalid(message)



def handle(req):
    method, params = req.get('method'), req.get('params', {})
    if method == 'initialize':
        requested = params.get('protocolVersion')
        version = requested if requested in ('2024-11-05', '2025-03-26', '2025-06-18', '2025-11-25') else '2025-11-25'
        return {'protocolVersion': version, 'capabilities': {'tools': {}},
                'serverInfo': {'name': 'sunday-groceries', 'version': '0.1.0'},
                'instructions': 'Read grocery_instructions before taking any action. Whole numbered meal is the default. All new writes go only to the independent database. Never write back to the source Sheets.'}
    if method == 'ping':
        return {}
    if method == 'tools/list':
        return {'tools': [
            {'name': 'grocery_instructions', 'description': 'Read the grocery workflow and exact action arguments before using grocery_action.',
             'inputSchema': {'type': 'object', 'properties': {}, 'additionalProperties': False},
             'annotations': {'readOnlyHint': True}},
            {'name': 'grocery_action', 'description': 'Call the shared grocery service. Read grocery_instructions first. All mutations require a stable request_id. No action purchases groceries.',
             'inputSchema': {'type': 'object', 'properties': {'action': {'type': 'string', 'enum': sorted(ACTIONS)},
                             'args': {'type': 'object'}}, 'required': ['action'], 'additionalProperties': False},
             'annotations': {'readOnlyHint': False, 'destructiveHint': False, 'openWorldHint': False}}]}
    if method == 'tools/call':
        try:
            if params['name'] == 'grocery_instructions':
                text = (ROOT/'docs/AGENT.md').read_text()
            elif params['name'] == 'grocery_action':
                a = params.get('arguments', {})
                text = json.dumps(dispatch(a['action'], a.get('args', {})), allow_nan=False)
            else:
                raise Invalid('Unknown tool')
            return {'content': [{'type': 'text', 'text': text}], 'isError': False}
        except (Invalid, KeyError, TypeError, ValueError) as e:
            return {'content': [{'type': 'text', 'text': str(e)}], 'isError': True}
    raise Invalid('Method not found')


for line in sys.stdin:
    request = None
    try:
        request = json.loads(line)
        if 'id' not in request:
            continue
        response = {'jsonrpc': '2.0', 'id': request['id'], 'result': handle(request)}
    except Exception as e:
        response = {'jsonrpc': '2.0', 'id': request.get('id') if isinstance(request, dict) else None,
                    'error': {'code': -32601 if isinstance(e, Invalid) else -32603,
                              'message': str(e) if isinstance(e, Invalid) else 'Invalid request or internal error'}}
    print(json.dumps(response), flush=True)
