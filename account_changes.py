"""Stage free-form SQL on a copy. Apply and undo only the reviewed row images."""
from collections import defaultdict
import base64
import json
import math
import sqlite3
import time

from account_workspace import (ARCHIVES, JOURNAL, domain_tables, editable_kind, identifier as q,
                               model_sql, workspace)
from grocery import Invalid, canonical, checked_date, require

# A limit on the size of the local recovery journal, not a list of operations.
MAX_BYTES = 4_000_000


def _encode(value):
    return {'blob':base64.b64encode(value).decode('ascii')} if isinstance(value,bytes) else value


def _decode(value):
    return base64.b64decode(value['blob']) if isinstance(value,dict) else value


def _layout(db, name):
    info = list(db.execute('PRAGMA table_info('+q(name)+')'))
    columns = [r[1] for r in info]
    keys = [r[1] for r in sorted(info,key=lambda r:r[5]) if r[5]]
    if name not in ('documents','records') and db.execute(
            "SELECT wr FROM pragma_table_list WHERE name=? AND schema='main'",(name,)).fetchone()[0] == 0:
        # Preserve the physical ordering of historical sets, including on undo.
        if not (len(keys)==1 and any(r[1]==keys[0] and r[2].upper()=='INTEGER' for r in info)):
            require('_rowid_' not in columns, 'Ambiguous row identity')
            columns.insert(0,'_rowid_')
            keys = ['_rowid_']
    require(keys, 'Table has no stable row identity')
    return columns,keys


def _rows(db, table):
    columns,keys=_layout(db,table)
    rows={}
    for values in db.execute(f'SELECT {",".join(map(q,columns))} FROM {q(table)}'):
        row=dict(zip(columns,map(_encode,values)))
        key=tuple(row[c] for c in keys)
        require(key not in rows and None not in key,'Missing or duplicate row identity')
        rows[key]=row
    return rows


def _diff(db, before, tables):
    for name in sorted(tables):
        old, current=before[name],_rows(db,name)
        for key in old.keys() | current.keys():
            a,b=old.get(key),current.get(key)
            if a!=b:
                yield {'table':name,'before':a,'after':b}


def _nutrition(db, before, changes):
    # Apply only the delta. Older days may contain an independent amount that was
    # never itemized. A direct SQL edit must not erase or double-log that amount.
    delta=defaultdict(lambda:[0.,0.])
    fields=('calories','protein_g')
    for change in changes:
        if change['table']!='nutrition_entries':
            continue
        for sign,side in [(-1,'before'),(1,'after')]:
            row=change[side]
            if not row:
                continue
            day=checked_date(row['day'])
            for i,field in enumerate(fields):
                if row[field] is not None:
                    delta[day][i]+=sign*row[field]
            if row.get('event_id'):
                event=db.execute("SELECT body FROM records WHERE kind='event' AND id=?",(row['event_id'],)).fetchone()
                if event:
                    value=json.loads(event[0])
                    item=db.execute('SELECT day,calories,protein_g FROM nutrition_entries WHERE event_id=?',
                                    (row['event_id'],)).fetchone()
                    require((not item and not value.get('eaten')) or
                            (item and item[0]==value.get('date') and abs(item[1]-value['calories'])<1e-6
                             and abs(item[2]-value['protein'])<1e-6),
                            'The meal and its nutrition must agree. Update both or use the meal action.')
    old={r['day']:r for r in before['daily_metrics'].values()}
    for day, amounts in delta.items():
        previous=old.get(day,{})
        new=db.execute('SELECT calories,protein_g FROM daily_metrics WHERE day=?',(day,)).fetchone()
        for i,field in enumerate(fields):
            if abs(amounts[i])<1e-8:
                continue
            expected=(previous.get(field) or 0)+amounts[i]
            require(expected>=-1e-7,'This would make daily intake negative')
            if new and new[i]!=previous.get(field):
                require(new[i] is not None and abs(new[i]-expected)<1e-6,'Daily total disagrees with food changes')
                continue
            require(day not in old or new,'Do not delete a day that still has intake changes')
            db.execute('INSERT OR IGNORE INTO daily_metrics(day) VALUES(?)',(day,))
            db.execute('UPDATE daily_metrics SET '+field+'=? WHERE day=?',(max(expected,0),day))


def _check_document(db,change):
    a,b=change['before'],change['after']
    kind,key=(a or b)['kind'],(a or b)['id']
    require(editable_kind(kind,key) and kind and key,'That record is protected system or source data')
    if b is None:
        return
    require(isinstance(b['body'],str),'Store JSON text in records.body')
    new=json.loads(b['body'])
    canonical(new)
    old=json.loads(a['body']) if a else {}
    require(isinstance(new,dict) and new,'A document needs a nonempty JSON object')
    if 'id' in old:
        require(new.get('id')==old['id'],'Preserve the record identity')
    if isinstance(old.get('revision'),int):
        new['revision']=old['revision']+1
        db.execute('UPDATE records SET body=? WHERE kind=? AND id=?',(canonical(new),kind,key))


def _check_row(table,row):
    for value in row.values():
        if isinstance(value,float):
            require(math.isfinite(value),'Use finite values')
    if table not in {'nutrition_entries','daily_metrics','training_sets','workout_sessions','body_scans','prediction_records'}:
        return
    for name in ('day','starting_day','ending_day'):
        if name in row and row[name] is not None:
            checked_date(row[name])
    for name in ('calories','protein_g','carbs_g','fat_g','weight_lb','sleep_hours','weight','reps',
                 'distance','duration_minutes','duration_seconds','body_fat_fraction'):
        if row.get(name) is not None:
            require(isinstance(row[name],(float,int)) and row[name]>=0,'Invalid '+name)
    require((row.get('sleep_hours') or 0)<=24 and (row.get('body_fat_fraction') or 0)<=1,
            'Check sleep hours and body fat fraction')


def _validate(db, before, touched):
    changes=list(_diff(db,before,touched))
    require(changes,'No records changed. Check the selection.')
    for change in changes:
        if change['table']=='records':
            _check_document(db,change)
        if change['after']:
            _check_row(change['table'],change['after'])
    if 'nutrition_entries' in touched:
        _nutrition(db,before,changes)
        touched.add('daily_metrics')
    for change in changes:
        a,b=change['before'],change['after']
        if change['table']=='daily_metrics' and a:
            if not b or a['day']!=b['day']:
                require(not db.execute('SELECT 1 FROM nutrition_entries WHERE day=?',(a['day'],)).fetchone(),
                        'This day still has food entries')
            if b:
                require(all(a[k]==b[k] for k in ('baseline_calories','baseline_protein_g','provenance')),
                        'Preserve the original imported totals')
        if change['table']=='nutrition_entries' and a and b and a['revision']==b['revision']:
            db.execute('UPDATE nutrition_entries SET revision=revision+1 WHERE id=?',(b['id'],))
    require(not db.execute('PRAGMA foreign_key_check').fetchone(),'Changes would break a linked record')
    result=list(_diff(db,before,touched))
    require(result and len(canonical(result))<=MAX_BYTES,'Split this change into smaller groups for recovery')
    return result


def _check_dashboard(store,db):
    try:
        canonical(store.dashboard(db))
    except Exception as exc:
        raise Invalid('This would prevent Sunday from loading the account. Check related rows and fields.') from exc


def stage(store, args):
    statements=args.get('statements') if isinstance(args,dict) else None
    require(isinstance(statements,list) and statements and all(isinstance(s,str) and s.strip() for s in statements)
            and sum(map(len,statements))<=48000,'Provide a list of SQLite mutation statements')
    try:
        with workspace(store,editing=True) as (db,names,writable):
            before={name:_rows(db,name) for name in writable}
            db.execute('BEGIN')
            db.execute('PRAGMA defer_foreign_keys=ON')
            with model_sql(db,names,writable) as touched:
                for statement in statements:
                    cursor=db.execute(statement)
                    require(cursor.description is None,'Use account_query for SELECT. Omit RETURNING.')
            db.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, 999)
            changes = _validate(db,before,touched)
            db.row_factory=sqlite3.Row
            db.execute('CREATE TEMP VIEW documents AS SELECT kind,id,body FROM records')
            _check_dashboard(store,db)
            return changes
    except Invalid:
        raise
    except (sqlite3.Error, ValueError, KeyError, TypeError, OverflowError, RecursionError) as exc:
        raise Invalid('Cannot stage these changes: '+str(exc)[:160]) from exc


def preview(changes):
    groups=defaultdict(lambda:defaultdict(int))
    for c in changes:
        a,b=c['before'],c['after']
        name=c['table'] if c['table']!='records' else (a or b)['kind']
        groups[name]['insert' if a is None else 'delete' if b is None else 'update']+=1
    return {'action':'account_sql','args':{'count':len(changes),'groups':dict(groups)}}


def _apply(db, changes, undo):
    allowed=(set(domain_tables(db))-ARCHIVES)|{'records'}
    plan=[]
    for c in changes:
        name=c['table']
        require(name in allowed,'Data schema changed. Request a new preview.')
        table='documents' if name=='records' else name
        columns,keys=_layout(db,table)
        a,b=(c['after'],c['before']) if undo else (c['before'],c['after'])
        require(all(set(row)==set(columns) for row in (a,b) if row),'Columns changed. Request a new preview.')
        where=' AND '.join(q(k)+' IS ?' for k in keys)
        key=tuple(_decode((a or b)[k]) for k in keys)
        if name=='records':
            require(editable_kind(*key),'Protected record')
        sql=f'SELECT {",".join(map(q,columns))} FROM {q(table)} WHERE {where}'
        current=db.execute(sql,key).fetchone()
        require((dict(zip(columns,map(_encode,current))) if current else None)==a,
                'A record has changed since this edit. Ask Sunday to review it again.')
        plan.append((q(table),columns,where,key,a,b,sql))
    db.execute('PRAGMA defer_foreign_keys=ON')
    for table,columns,where,key,a,b,sql in plan:
        if b is None:
            db.execute(f'DELETE FROM {table} WHERE {where}',key)
    for table,columns,where,key,a,b,sql in plan:
        if b is None:
            continue
        if a is None:
            db.execute(f'INSERT INTO {table} ({",".join(map(q,columns))}) VALUES ({",".join("?" for _ in columns)})',
                       [_decode(b[k]) for k in columns])
        else:
            fields=[k for k in columns if a[k]!=b[k]]
            if fields:
                assignments=','.join(q(k)+'=?' for k in fields)
                db.execute(f'UPDATE {table} SET {assignments} WHERE {where}',[*(_decode(b[k]) for k in fields),*key])
    for _,columns,_,key,_,b,sql in plan:
        current=db.execute(sql,key).fetchone()
        require((dict(zip(columns,map(_encode,current))) if current else None)==b,'Row verification failed')
    require(not db.execute('PRAGMA foreign_key_check').fetchone(),'A linked record has changed')


def commit(store, turn_id, *, undo=False):
    """Compare and swap both data and receipt under one account-local lock."""
    with store.connection() as db:
        db.execute('BEGIN IMMEDIATE')
        row=store.get(db,'chat_turn',turn_id)
        journal=store.get(db,JOURNAL,turn_id)
        require(row and row['status']=='complete' and (row.get('proposal') or {}).get('action')=='account_sql'
                and journal,'No reversible edit for this message')
        if undo and row.get('undone') or not undo and row.get('saved'):
            return row
        if undo:
            require(row.get('saved') and journal.get('applied_at'),'Save before undoing')
        else:
            latest=db.execute("""SELECT max(json_extract(body,'$.seq')) FROM documents WHERE kind='chat_turn'
                              AND json_extract(body,'$.status')!='cancelled'""").fetchone()[0]
            require(row['seq']==latest and not journal.get('applied_at'),'Draft superseded. Request an updated edit.')
        try:
            _apply(db,journal['changes'],undo)
            _check_dashboard(store,db)
            journal['undone_at' if undo else 'applied_at']=int(time.time()*1000)
            if undo:
                row['undone']=True
            else:
                row.update(saved=True,result={'saved_count':len(journal['changes'])})
            store.put(db,JOURNAL,turn_id,journal)
            store.put(db,'chat_turn',turn_id,row)
            db.commit()
        except sqlite3.Error as exc:
            raise Invalid('The records could not be verified. No changes saved.') from exc
        return row
