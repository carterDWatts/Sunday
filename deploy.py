"""Deploy committed main, retain the previous container, and verify its source."""
import hashlib
import json
import os
from pathlib import Path
import secrets
import sqlite3
import subprocess
import time
import urllib.request

from release import export_source, verified_revision, verify_source


def run(*args, **kwargs):
    return subprocess.check_output(list(args), text=True, **kwargs).strip()


def mount_arguments(source, runtime, catalogue):
    # Docker cannot create nested mount targets under the read-only source mount.
    (source/'runtime').mkdir(exist_ok=True)
    mounts = ['--mount', 'type=bind,src='+str(source)+',dst=/app,readonly',
              '--mount', 'type=bind,src='+str(runtime)+',dst=/app/runtime']
    if catalogue.is_file():
        (source/'data').mkdir(exist_ok=True)
        (source/'data/movement-catalogue.sqlite').touch(exist_ok=True)
        mounts += ['--mount', 'type=bind,src='+str(catalogue.resolve())+',dst=/app/data/movement-catalogue.sqlite,readonly']
    return mounts


def main(root=None):
    root = Path(root).resolve() if root else Path(__file__).resolve().parent
    if str(root) != os.environ.get('SUNDAY_DEPLOY_ROOT'):
        raise SystemExit('Set SUNDAY_DEPLOY_ROOT to this checkout on the deployment server')
    revision = verified_revision(root)
    runtime = (root/'runtime').resolve()
    if not (runtime/'health.sqlite').exists():
        raise SystemExit('Configure the existing runtime directory before deployment')
    os.umask(0o077)
    stamp = time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())
    release = runtime/'releases'/(stamp+'-'+revision[:12])
    manifest = export_source(root, revision, release/'source')
    source = release/'source'
    env = runtime/'service.env'
    values = dict(line.split('=', 1) for line in env.read_text().splitlines() if '=' in line)
    origin = os.environ.get('PUBLIC_ORIGIN') or values.get('PUBLIC_ORIGIN')
    if not origin:
        raise SystemExit('Set PUBLIC_ORIGIN before deployment')
    # Wait for ongoing responses rather than interrupting mutations during a restart.
    databases = [runtime/'health.sqlite', *sorted((runtime/'users').glob('*/health.sqlite'))]
    for path in databases:
        with sqlite3.connect('file:'+str(path)+'?mode=ro', uri=True) as db:
            busy = db.execute("SELECT COUNT(*) FROM documents WHERE kind='chat_job' "
                              "AND json_extract(body,'$.status') IN ('queued','running')").fetchone()[0]
            if busy:
                raise SystemExit('Chat jobs are active; retry after they finish')
            backup = release/'databases'/path.relative_to(runtime)
            backup.parent.mkdir(parents=True, exist_ok=True)
            with sqlite3.connect(backup) as target:
                db.backup(target)
    values.setdefault('GROCERY_TOKEN', secrets.token_urlsafe(48))
    values.update(GROCERY_DB='/app/runtime/health.sqlite', PYTHONDONTWRITEBYTECODE='1',
                  PUBLIC_ORIGIN=origin, SUNDAY_SOURCE_REVISION=revision)
    release_env = release/'service.env'
    release_env.write_text(''.join(k+'='+v+'\n' for k, v in values.items()))
    release_env.chmod(0o600)
    image = os.environ.get('SUNDAY_IMAGE')
    if not image:
        image = run('docker', 'build', '-q', '-f', str(source/'Dockerfile.web'), str(source))
    image = run('docker', 'image', 'inspect', image, '--format', '{{.Id}}')
    catalogue = Path(os.environ.get('SUNDAY_MOVEMENT_CATALOGUE', str(root/'data/movement-catalogue.sqlite')))
    mounts = mount_arguments(source, runtime, catalogue)
    verify_source(source, manifest)
    # Exercise the real image and mount layout before stopping the current service.
    probe = 'import os,web,movements;from pathlib import Path;assert Path(os.environ["GROCERY_DB"]).is_file();assert movements.CATALOGUE.is_file();print("ready")'
    run('docker', 'run', '--rm', '--user', '1000:1000', '--read-only',
        '--env-file', str(release_env), *mounts, '-w', '/app', image, 'python', '-c', probe)
    previous = None
    if subprocess.run(['docker', 'inspect', 'grocery-service'], capture_output=True).returncode == 0:
        previous = 'grocery-service-before-'+stamp
        run('docker', 'stop', '--time', '15', 'grocery-service')
        try:
            run('docker', 'rename', 'grocery-service', previous)
        except BaseException:
            run('docker', 'start', 'grocery-service')
            raise
    command = ['docker', 'run', '-d', '--name', 'grocery-service', '--init', '--restart', 'unless-stopped',
        '--label', 'app=sunday', '--label', 'org.opencontainers.image.revision='+revision,
        '--user', '1000:1000', '--read-only', '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges',
        '--memory', '512m', '--cpus', '0.5', '--pids-limit', '64',
        '--tmpfs', '/tmp:rw,noexec,nosuid,size=16m', '--env-file', str(release_env),
        '-p', '127.0.0.1:8766:8766', *mounts,
        '--health-cmd', 'python -c "import urllib.request; urllib.request.urlopen(\'http://127.0.0.1:8766/health\', timeout=3)"',
        '--health-interval', '30s', '--health-timeout', '5s', '--health-retries', '3', '-w', '/app']
    command += [image, 'python', 'web.py', '--host', '0.0.0.0']
    try:
        run(*command)
        for attempt in range(30):
            try:
                with urllib.request.urlopen('http://127.0.0.1:8766/health', timeout=2) as response:
                    health = json.load(response)
                if health == {'ok': True, 'revision': revision}:
                    break
            except (OSError, ValueError):
                pass
            time.sleep(1)
        else:
            raise RuntimeError('Health check did not confirm the release revision')
        # Check actual container-mounted bytes, not only its environment label.
        script = 'import json;from release import verify_source;verify_source("/app",json.loads(input()));print("verified")'
        run('docker', 'exec', '-i', 'grocery-service', 'python', '-c', script, input=json.dumps(manifest)+'\n')
        for name, digest in manifest['files'].items():
            if not name.startswith('web/'):
                continue
            path = '/' if name == 'web/index.html' else '/'+name[4:]
            with urllib.request.urlopen('http://127.0.0.1:8766'+path, timeout=5) as response:
                if hashlib.sha256(response.read()).hexdigest() != digest:
                    raise RuntimeError('Served asset mismatch: '+name)
    except BaseException:
        subprocess.run(['docker', 'rm', '-f', 'grocery-service'], capture_output=True)
        if previous:
            run('docker', 'rename', previous, 'grocery-service')
            run('docker', 'start', 'grocery-service')
        raise
    record = {'revision': revision, 'image': image, 'previous_container': previous,
              'source': str(source), 'verified_files': len(manifest['files'])}
    (release/'deployment.json').write_text(json.dumps(record, indent=2)+'\n')
    (runtime/'current-release.json').write_text(json.dumps(record, indent=2)+'\n')
    print(json.dumps({'revision': revision, 'verified_files': len(manifest['files']), 'rollback_container': previous}))


if __name__ == '__main__':
    main()
