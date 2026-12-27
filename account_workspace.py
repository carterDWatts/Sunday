"""Isolated SQLite workspace for one account. Model statements never run on the live connection."""
import json
import re
import sqlite3
import time
from contextlib import closing, contextmanager

from grocery import Invalid, canonical, require

# Infrastructure is not account content. New domain tables, columns and record kinds
# are discoverable without creating a tool, a projection, or a chat action for each.
INTERNAL = re.compile(r'(^_|^sqlite_|^web_|^google_|^native_login_|^push_|^chat_|^maintenance|'
                      r'^auth(?:_|$)|^account_users$|^requests$|^endurance_coach_state$|'
                      r'^bodyspec_pending_scan$|(?:^|_)(?:private|secrets?|passwords?|'
                      r'credentials?|keys?|tokens?|config|oauth|devices?)(?:_|$))', re.I)
ARCHIVES = {'source_workbooks','source_tabs','import_checks','import_runs'}
DERIVED = {'account_schema','conversation','nutrition_reconciliation'}
RESERVED = DERIVED | {'records','documents'}
JOURNAL = '_account_sql_changes'
# Only stock SQLite functions are registered. Do not allow file I/O, extensions or
# unbounded allocation helpers even on a disposable copy.
UNSAFE_FUNCTIONS = {'load_extension','readfile','writefile','fts3_tokenizer','eval','edit','shell',
                    'randomblob','zeroblob','printf','format','sqlite_compileoption_get','sqlite_compileoption_used'}


def identifier(name):
    return '"' + name.replace('"','""') + '"'


def domain_tables(db):
    return {name:sql for name,sql in db.execute(
        "SELECT name,sql FROM sqlite_schema WHERE type='table' ORDER BY name")
        if name not in RESERVED and not INTERNAL.search(name)
        and sql and not sql.upper().startswith('CREATE VIRTUAL')}


def visible(kind):
    return isinstance(kind,str) and (kind == 'chat_instruction' or not INTERNAL.search(kind))


def editable_kind(kind, key):
    return visible(kind) and kind not in {'chat_instruction','meta','bodyspec_scan_source','bodyspec_scan_revision'}


def record_rows(db):
    # Don't copy operational payloads including private tokens, attachments, or
    # expired integration activity. The conversation projection below is separate.
    for (kind,) in db.execute('SELECT DISTINCT kind FROM documents ORDER BY kind'):
        if not visible(kind):
            continue
        for key,body in db.execute('SELECT id,body FROM documents WHERE kind=? ORDER BY id',(kind,)):
            if kind=='endurance_activity':
                item=json.loads(body)
                if item.get('source')=='strava' and item.get('fetched_at',0)<=time.time()-7*86400:
                    continue
            yield kind,key,body


def schema_summary(db):
    tables = domain_tables(db)
    kinds = [k for (k,) in db.execute('SELECT DISTINCT kind FROM documents ORDER BY kind') if visible(k)]
    return {'tables':{name:[r[1] for r in db.execute('PRAGMA table_info('+identifier(name)+')')]
                      for name in tables}, 'record_kinds':kinds}


def _authorize(readable, writable, touched):
    def check(op, table, column, database, trigger):
        if op in (sqlite3.SQLITE_SELECT,sqlite3.SQLITE_RECURSIVE):
            return sqlite3.SQLITE_OK
        if op == sqlite3.SQLITE_READ and table in readable:
            return sqlite3.SQLITE_OK
        if op == sqlite3.SQLITE_FUNCTION and (column or '').lower() not in UNSAFE_FUNCTIONS:
            return sqlite3.SQLITE_OK
        if op in (sqlite3.SQLITE_INSERT,sqlite3.SQLITE_UPDATE,sqlite3.SQLITE_DELETE) and table in writable and database=='main':
            touched.add(table)
            return sqlite3.SQLITE_OK
        return sqlite3.SQLITE_DENY
    return check


def _copy(db, report):
    tables = domain_tables(db)
    report.execute('BEGIN')
    for name,ddl in tables.items():
        report.execute(ddl)
        table = identifier(name)
        fields = [identifier(r[1]) for r in db.execute('PRAGMA table_info('+table+')')]
        if not re.search(r'\bWITHOUT\s+ROWID\b',ddl,re.I):
            fields.insert(0,'rowid')
        cols = ','.join(fields)
        report.executemany(f'INSERT INTO {table} ({cols}) VALUES ({",".join("?" for _ in fields)})',
                           db.execute(f'SELECT {cols} FROM {table}'))
    for name,ddl in db.execute("SELECT tbl_name,sql FROM sqlite_schema WHERE type='index' AND sql IS NOT NULL"):
        if name in tables:
            report.execute(ddl)
    report.execute('CREATE TABLE records(kind TEXT NOT NULL,id TEXT NOT NULL,body TEXT NOT NULL,PRIMARY KEY(kind,id))')
    report.executemany('INSERT INTO records VALUES (?,?,?)',record_rows(db))
    report.execute('CREATE TABLE conversation(seq INTEGER,user TEXT,assistant TEXT,saved INTEGER)')
    report.executemany('INSERT INTO conversation VALUES (?,?,?,?)',db.execute("""
        SELECT json_extract(body,'$.seq'),json_extract(body,'$.user'),json_extract(body,'$.assistant'),
               CASE WHEN json_extract(body,'$.undone') THEN 0 ELSE coalesce(json_extract(body,'$.saved'),0) END FROM documents
        WHERE kind='chat_turn' AND json_extract(body,'$.status')='complete'"""))
    from nutrition_audit import create_reconciliation
    create_reconciliation(report)
    report.execute('CREATE TABLE account_schema(name TEXT, definition TEXT, writable INTEGER)')
    writable = (set(tables) | {'records'}) - ARCHIVES
    definitions = report.execute("SELECT name,sql FROM sqlite_schema WHERE type IN ('table','view')").fetchall()
    report.executemany('INSERT INTO account_schema VALUES (?,?,?)',[(n,s,int(n in writable)) for n,s in definitions])
    report.commit()
    return set(tables) | {'records'} | DERIVED, writable


@contextmanager
def isolated_report():
    with closing(sqlite3.connect(':memory:', isolation_level=None, cached_statements=0)) as report:
        report.execute('PRAGMA temp_store=MEMORY')
        report.execute('PRAGMA trusted_schema=OFF')
        yield report


def restrict_report(report, *, editing=False):
    for table in ('json_each','json_tree'):
        report.execute(f"SELECT 1 FROM {table}('[]')").fetchall()
    report.execute('PRAGMA foreign_keys=ON')
    pages=report.execute('PRAGMA page_count').fetchone()[0]
    report.execute(f'PRAGMA max_page_count={pages+1024}')
    if not editing:
        report.execute('PRAGMA query_only=ON')
    for limit, value in [('LENGTH', 16000000), ('SQL_LENGTH', 48000), ('COLUMN', 256),
                         ('EXPR_DEPTH', 80), ('COMPOUND_SELECT', 32), ('VDBE_OP', 60000),
                         ('ATTACHED', 0), ('LIKE_PATTERN_LENGTH', 512), ('VARIABLE_NUMBER', 999)]:
        report.setlimit(getattr(sqlite3, 'SQLITE_LIMIT_'+limit), value)


@contextmanager
def workspace(store, *, editing=False):
    with isolated_report() as report:
        with store.connection() as db:
            db.execute('BEGIN')
            names, writable = _copy(db, report)
        restrict_report(report, editing=editing)
        yield report, names, writable


@contextmanager
def model_sql(report, names, writable=()):
    touched=set()
    report.set_authorizer(_authorize(names|{'json_each','json_tree'},writable,touched))
    deadline=time.monotonic()+1.5
    report.set_progress_handler(lambda: time.monotonic()>deadline,1000)
    try:
        yield touched
    except (sqlite3.Error, OverflowError, MemoryError, ValueError, TypeError) as exc:
        raise Invalid('SQL failed: '+(str(exc)[:200] or 'reduce query complexity')) from exc
    finally:
        report.set_progress_handler(None,0)
        report.set_authorizer(None)


@contextmanager
def snapshot(store):
    with workspace(store) as (db,names,_), model_sql(db,names):
        yield db
