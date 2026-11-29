"""Install an operator's isolated ChatGPT adapter after device login."""
import json
import os
from pathlib import Path
import subprocess

ROOT=Path(os.environ['SUNDAY_DEPLOY_ROOT'])
BINARY=Path(os.environ['SUNDAY_CODEX_BINARY'])
AUTH_DIR=Path(os.environ['SUNDAY_CODEX_AUTH_DIR'])

def main():
    if Path(__file__).resolve().parent!=ROOT:raise SystemExit('Run in SUNDAY_DEPLOY_ROOT on the deployment server')
    subprocess.run([str(BINARY),'login','status'],check=True)
    os.umask(0o077)
    sockets=ROOT/'runtime/assistant_socket';sockets.mkdir(exist_ok=True)
    image=subprocess.check_output(['docker','image','inspect','python:3.12-slim-bookworm','--format','{{.Id}}'],text=True).strip()
    if subprocess.run(['docker','inspect','sunday-codex'],capture_output=True).returncode==0:
        subprocess.run(['docker','rm','-f','sunday-codex'],check=True,capture_output=True)
    subprocess.run(['docker','run','-d','--name','sunday-codex','--init','--restart','unless-stopped',
        '--user','1000:1000','--read-only','--cap-drop','ALL','--security-opt','no-new-privileges',
        '--memory','768m','--cpus','1','--pids-limit','128','--tmpfs','/tmp:rw,nosuid,size=128m,mode=1777',
        '-e','CODEX_HOME=/codex-home','-e','HOME=/tmp','-e','PYTHONDONTWRITEBYTECODE=1',
        '--mount','type=bind,src='+str(BINARY)+',dst=/usr/local/bin/codex,readonly',
        '--mount','type=bind,src='+str(BINARY.with_name('codex-code-mode-host'))+',dst=/usr/local/bin/codex-code-mode-host,readonly',
        '--mount','type=bind,src='+str(AUTH_DIR)+',dst=/codex-home',
        '--mount','type=bind,src='+str(sockets)+',dst=/socket',
        '--mount','type=bind,src='+str(ROOT/'codex_bridge.py')+',dst=/bridge.py,readonly',
        '-w','/tmp',image,'python','/bridge.py'],check=True,capture_output=True)
    # Activate only after a successful real inference through the isolated adapter.
    import socket,http.client,time
    for _ in range(20):
        if (sockets/'codex.sock').exists():break
        time.sleep(.25)
    conn=http.client.HTTPConnection('localhost',timeout=165)
    sock=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM);sock.settimeout(165)
    for attempt in range(40):
        try:
            sock.connect(str(sockets/'codex.sock'));break
        except (FileNotFoundError,ConnectionRefusedError):
            if attempt==39:raise
            time.sleep(.25)
    conn.sock=sock
    conn.request('POST','/chat',json.dumps({'messages':[{'role':'system','content':'Return JSON with message and proposal:null.'},{'role':'user','content':'Reply with message: Sunday connection ready.'}]}),{'Content-Type':'application/json'})
    response=conn.getresponse();reply=json.loads(response.read());conn.close()
    if response.status!=200 or not isinstance(reply.get('message'),str):raise SystemExit('Live Astra check failed; app connection was not activated')
    path=ROOT/'runtime/chat_connections.json'
    config=json.loads(path.read_text()) if path.exists() else {}
    config['owner']={'provider':'codex','socket':'/app/runtime/assistant_socket/codex.sock','name':'Astra · your ChatGPT plan'}
    path.write_text(json.dumps(config));path.chmod(0o600)
    env=ROOT/'runtime/service.env'
    values=dict(line.split('=',1) for line in env.read_text().splitlines() if '=' in line)
    values['SUNDAY_CHAT_CONNECTIONS_FILE']='/app/runtime/chat_connections.json'
    env.write_text(''.join(k+'='+v+'\n' for k,v in values.items()));env.chmod(0o600)
    print('Astra inference verified. Owner connection configured. Run deploy.py to activate in Sunday.')

if __name__=='__main__':main()
