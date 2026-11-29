"""Install Sunday's private CPU speech worker on the configured deployment server."""
import os
from pathlib import Path
import subprocess
root=Path(__file__).resolve().parent
if str(root)!=os.environ.get('SUNDAY_DEPLOY_ROOT'):raise SystemExit('Run in SUNDAY_DEPLOY_ROOT on the deployment server')
python=root/'runtime/voice-env/bin/python'
if not python.exists():raise SystemExit('Create runtime/voice-env and install requirements-voice.txt first')
units=Path.home()/'.config/systemd/user';units.mkdir(parents=True,exist_ok=True)
(units/'sunday-voice.service').write_text(f'''[Unit]
Description=Sunday private Pocket speech
After=network-online.target
[Service]
ExecStart={python} {root}/voice_worker.py
Environment=SUNDAY_VOICE_SOCKET={root}/runtime/voice/tts.sock
Environment=PYTHONDONTWRITEBYTECODE=1
Environment=HF_HUB_DISABLE_TELEMETRY=1
WorkingDirectory={root}
Restart=on-failure
RestartSec=10
UMask=0077
MemoryMax=3G
CPUQuota=200%
NoNewPrivileges=true
[Install]
WantedBy=default.target
''')
subprocess.run(['loginctl','enable-linger',Path.home().name],check=True)
subprocess.run(['systemctl','--user','daemon-reload'],check=True)
subprocess.run(['systemctl','--user','enable','--now','sunday-voice.service'],check=True)
