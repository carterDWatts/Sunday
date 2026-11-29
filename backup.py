"""Consistent per-database snapshots for the registry/owner and every user."""
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
os.umask(0o077)
root=Path(__file__).resolve().parent/'runtime'
stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
for path in [root/'health.sqlite',*sorted((root/'users').glob('*/health.sqlite'))]:
    if not path.is_file():continue
    dest=root/'backups'/stamp/path.relative_to(root)
    dest.parent.mkdir(parents=True,exist_ok=True)
    with sqlite3.connect(path) as source,sqlite3.connect(dest) as target:source.backup(target)
print(root/'backups'/stamp)
