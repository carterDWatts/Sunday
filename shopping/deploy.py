"""Deploy an isolated shopping worker, preserving operator-owned browser profiles."""
import json
import os
from pathlib import Path
import subprocess

root=Path(os.environ['SUNDAY_DEPLOY_ROOT'])
profiles=Path(os.environ['SUNDAY_SHOPPING_PROFILES'])
if Path(__file__).resolve().parent.parent!=root:raise SystemExit('Run in SUNDAY_DEPLOY_ROOT on the deployment server')
os.umask(0o077)
sockets=root/'runtime/shopping_socket';sockets.mkdir(exist_ok=True)
jobs=root/'runtime/shopping_jobs';jobs.mkdir(exist_ok=True)
image=subprocess.check_output(['docker','image','inspect','python:3.12-slim-bookworm','--format','{{.Id}}'],text=True).strip()
if subprocess.run(['docker','inspect','sunday-shopping-worker'],capture_output=True).returncode==0:
    subprocess.run(['docker','rm','-f','sunday-shopping-worker'],check=True,capture_output=True)
subprocess.run(['docker','run','-d','--name','sunday-shopping-worker','--init','--restart','unless-stopped',
    '--network','host','--user','1000:1000','--read-only','--cap-drop','ALL','--security-opt','no-new-privileges',
    '--memory','256m','--cpus','0.5','--pids-limit','64','--tmpfs','/tmp:rw,nosuid,size=16m',
    '--mount','type=bind,src='+str(root/'shopping/worker.py')+',dst=/worker.py,readonly',
    '--mount','type=bind,src='+str(profiles)+',dst=/profiles,readonly',
    '--mount','type=bind,src='+str(root/'runtime/assistant_socket')+',dst=/assistant',
    '--mount','type=bind,src='+str(sockets)+',dst=/socket',
    '--mount','type=bind,src='+str(jobs)+',dst=/jobs',
    image,'python','/worker.py'],check=True,capture_output=True)
path=root/'runtime/shopping_connections.json'
config=json.loads(path.read_text()) if path.exists() else {}
config['owner']={'socket':'/app/runtime/shopping_socket/shopping.sock','retailer':'amazon'}
path.write_text(json.dumps(config));path.chmod(0o600)
env=root/'runtime/service.env';values=dict(line.split('=',1) for line in env.read_text().splitlines() if '=' in line)
values['SUNDAY_SHOPPING_CONNECTIONS_FILE']='/app/runtime/shopping_connections.json'
env.write_text(''.join(k+'='+v+'\n' for k,v in values.items()));env.chmod(0o600)
print('Private Amazon worker deployed. Purchases disabled. Run deploy.py to activate chat connection.')
