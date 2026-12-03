"""Release the existing isolated chat adapter from clean, published main."""
import hashlib
import http.client
import json
import os
from pathlib import Path
import socket
import sqlite3
import subprocess
import time
from release import export_source, verified_revision, verify_source


def run(*args, **kwargs):
    return subprocess.check_output(list(args), text=True, **kwargs).strip()


def main():
    root=Path(__file__).resolve().parent
    if os.getenv('SUNDAY_DEPLOY_ROOT')!=str(root):raise SystemExit('Set SUNDAY_DEPLOY_ROOT to this checkout')
    revision=verified_revision(root)
    runtime=(root/'runtime').resolve()
    info=json.loads(run('docker','inspect','sunday-codex'))[0]
    mounts={m['Destination']:m['Source'] for m in info['Mounts'] if m['Type']=='bind'}
    for path in ('/usr/local/bin/codex','/usr/local/bin/codex-code-mode-host','/codex-home','/socket'):
        if path not in mounts:raise SystemExit('Existing adapter mount missing: '+path)
    if bin_dir := os.getenv('SUNDAY_CODEX_BIN_DIR'):
        for name in ('codex', 'codex-code-mode-host'):
            executable = Path(bin_dir).resolve() / name
            if not executable.is_file() or not os.access(executable, os.X_OK):
                raise SystemExit('Missing Codex executable: '+str(executable))
            mounts['/usr/local/bin/'+name] = str(executable)
    stamp=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())
    release=runtime/'adapter-releases'/(stamp+'-'+revision[:12])
    manifest=export_source(root,revision,release/'source');source=release/'source'
    verify_source(source,manifest)
    # Preserve the existing subscription and socket when switching client versions.
    args=['docker','run','-d','--name','sunday-codex','--init','--restart','unless-stopped',
          '--label','org.opencontainers.image.revision='+revision,'--user','1000:1000','--read-only',
          '--cap-drop','ALL','--security-opt','no-new-privileges','--memory','768m','--cpus','1',
          '--pids-limit','128','--tmpfs','/tmp:rw,nosuid,size=128m,mode=1777',
          '-e','CODEX_HOME=/codex-home','-e','HOME=/tmp','-e','PYTHONDONTWRITEBYTECODE=1',
          '-e','SUNDAY_SOURCE_REVISION='+revision]
    for target in ('/usr/local/bin/codex','/usr/local/bin/codex-code-mode-host','/codex-home','/socket'):
        args+=['--mount','type=bind,src='+mounts[target]+',dst='+target+(',readonly' if target.startswith('/usr/local/') else '')]
    args+=['--mount','type=bind,src='+str(source/'codex_bridge.py')+',dst=/bridge.py,readonly',
           '-w','/tmp',info['Image'],'python','/bridge.py']
    for path in [runtime/'health.sqlite',*sorted((runtime/'users').glob('*/health.sqlite'))]:
        with sqlite3.connect('file:'+str(path)+'?mode=ro',uri=True) as db:
            if db.execute("SELECT count(*) FROM documents WHERE kind='chat_job' AND json_extract(body,'$.status') IN ('queued','running')").fetchone()[0]:
                raise SystemExit('Chat jobs are active; retry after they finish')
    previous='sunday-codex-before-'+stamp
    run('docker','stop','--time','15','sunday-codex')
    try:run('docker','rename','sunday-codex',previous)
    except BaseException:
        run('docker','start','sunday-codex');raise
    try:
        run(*args)
        for attempt in range(30):
            try:
                conn=http.client.HTTPConnection('localhost',timeout=2)
                sock=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM);sock.settimeout(2)
                sock.connect(str(Path(mounts['/socket'])/'codex.sock'));conn.sock=sock
                conn.request('GET','/health');response=conn.getresponse();health=json.loads(response.read());conn.close()
                if health=={'ok':True,'revision':revision}:break
            except (OSError,ValueError,http.client.HTTPException):pass
            time.sleep(.25)
        else:raise RuntimeError('Adapter health did not confirm revision')
        expected=manifest['files']['codex_bridge.py']
        actual=run('docker','exec','sunday-codex','python','-c',"import hashlib;print(hashlib.sha256(open('/bridge.py','rb').read()).hexdigest())")
        if actual!=expected:raise RuntimeError('Adapter source mismatch')
        client_version=run('docker','exec','sunday-codex','/usr/local/bin/codex','--version')
    except BaseException:
        subprocess.run(['docker','rm','-f','sunday-codex'],capture_output=True)
        run('docker','rename',previous,'sunday-codex');run('docker','start','sunday-codex');raise
    record={'revision':revision,'source':str(source),'rollback_container':previous,'verified_sha256':expected,'codex_version':client_version}
    (release/'deployment.json').write_text(json.dumps(record,indent=2)+'\n')
    (runtime/'current-adapter-release.json').write_text(json.dumps(record,indent=2)+'\n')
    print(json.dumps(record))

if __name__=='__main__':main()
