"""Deploy on the explicitly configured server; preserves database and auth token."""
import os
import pathlib
import secrets
import subprocess
import sys

root=pathlib.Path(__file__).resolve().parent
if str(root) != os.environ.get('SUNDAY_DEPLOY_ROOT'):
    sys.exit('Set SUNDAY_DEPLOY_ROOT to this directory on the deployment server')
if not (root/'runtime/health.sqlite').exists():
    sys.exit('Import and verify the independent database before deployment')
os.umask(0o077)
env=root/'runtime/service.env'
values={}
if env.exists():
    values=dict(line.split('=',1) for line in env.read_text().splitlines() if '=' in line)
values.setdefault('GROCERY_TOKEN',secrets.token_urlsafe(48))
origin=os.environ.get('PUBLIC_ORIGIN') or values.get('PUBLIC_ORIGIN')
if not origin:sys.exit('Set PUBLIC_ORIGIN before deployment')
values.update(GROCERY_DB='/app/runtime/health.sqlite',PYTHONDONTWRITEBYTECODE='1',PUBLIC_ORIGIN=origin)
env.write_text(''.join(k+'='+v+'\n' for k,v in values.items()))
env.chmod(0o600)
subprocess.run(['docker','build','-q','-f',str(root/'Dockerfile.web'),'-t','sunday-web:local',str(root)],check=True,capture_output=True)
image=subprocess.check_output(['docker','image','inspect','sunday-web:local','--format','{{.Id}}'],text=True).strip()
exists=subprocess.run(['docker','inspect','grocery-service'],capture_output=True).returncode==0
if exists:
    subprocess.run(['docker','stop','--time','3','grocery-service'],check=True,capture_output=True)
    subprocess.run(['docker','rm','grocery-service'],check=True,capture_output=True)
subprocess.run(['docker','run','-d','--name','grocery-service','--init','--restart','unless-stopped',
    '--label','app=sunday','--user','1000:1000','--read-only','--cap-drop','ALL',
    '--security-opt','no-new-privileges','--memory','512m','--cpus','0.5','--pids-limit','64',
    '--tmpfs','/tmp:rw,noexec,nosuid,size=16m','--env-file',str(env),'-p','127.0.0.1:8766:8766',
    '--mount','type=bind,src='+str(root)+',dst=/app,readonly',
    '--mount','type=bind,src='+str(root/'runtime')+',dst=/app/runtime',
    '--health-cmd','python -c "import urllib.request; urllib.request.urlopen(\'http://127.0.0.1:8766/health\', timeout=3)"',
    '--health-interval','30s','--health-timeout','5s','--health-retries','3','-w','/app',image,
    'python','web.py','--host','0.0.0.0'],check=True,capture_output=True)
print('Deployed grocery-service using independent runtime/health.sqlite; source Sheets disconnected.')
