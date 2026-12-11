"""Register Sunday's callback once for an installation. Run on the Sunday server."""
import argparse
import json
import os
from pathlib import Path
import urllib.request
from urllib.parse import urlsplit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('origin', help='Sunday public HTTPS origin')
    parser.add_argument('--output', type=Path, default=Path('runtime/bodyspec-client.json'))
    args = parser.parse_args()
    origin = urlsplit(args.origin)
    if origin.scheme != 'https' or not origin.hostname or origin.path.strip('/') or origin.query or origin.fragment or origin.username:
        parser.error('Supply the HTTPS origin of your Sunday installation')
    callback = args.origin.rstrip('/') + '/auth/bodyspec/callback'
    if args.output.exists():
        if callback in json.loads(args.output.read_text()).get('redirect_uris', []):
            print('BodySpec is already registered for this callback.')
            return
        parser.error('The existing registration belongs to another origin')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    body = {'client_name':'Sunday', 'redirect_uris':[callback], 'response_types':['code'],
            'grant_types':['authorization_code','refresh_token'], 'token_endpoint_auth_method':'client_secret_basic'}
    endpoint = 'https://auth.bodyspec.com/realms/bodyspec/clients-registrations/openid-connect'
    req = urllib.request.Request(endpoint, json.dumps(body).encode(), {'Content-Type':'application/json'})
    with urllib.request.urlopen(req, timeout=10) as response:
        registration = json.load(response)
    if not registration.get('client_id') or not registration.get('client_secret') or callback not in registration.get('redirect_uris', []):
        raise SystemExit('BodySpec did not register the callback')
    with os.fdopen(os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'w') as output:
        json.dump({k:registration[k] for k in ('client_id','client_secret','redirect_uris')}, output)
    print('Registered the BodySpec callback.')


if __name__ == '__main__':
    main()
