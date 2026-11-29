"""Send an action over SSH using operator-configured connection details."""
import os
import subprocess
import sys

result = subprocess.run(['ssh', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=10',
                         os.environ['SUNDAY_SSH_TARGET'], 'python3', os.environ['SUNDAY_REMOTE_ROOT']+'/grocery.py', 'call'],
                        input=sys.stdin.read(), text=True, capture_output=True, timeout=45)
sys.stdout.write(result.stdout)
sys.stderr.write(result.stderr)
sys.exit(result.returncode)
