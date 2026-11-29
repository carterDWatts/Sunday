"""One-time, read-only-source migration into a NEW independent application DB."""
import argparse
import hashlib
import json
import os
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from domain import ensure_schema, cell_value, sheet_date
from grocery import Store, canonical, item_id


def uid(*parts):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, 'carter-health:' + ':'.join(map(str, parts))))


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def import_history(directory, database):
    os.umask(0o077)
    files = {name: json.loads((Path(directory)/(name+'.json')).read_text()) for name in ('recipes','fitness','groceries')}
    fingerprint = digest(files)
    store = Store(database)
    with store.connection() as db:
        db.execute('PRAGMA foreign_keys=ON')
        ensure_schema(db)
        old = db.execute('SELECT manifest FROM import_runs WHERE id=?', (fingerprint,)).fetchone()
        if old:
            return json.loads(old[0])
        if db.execute('SELECT COUNT(*) FROM import_runs').fetchone()[0] or db.execute('SELECT COUNT(*) FROM nutrition_entries').fetchone()[0]:
            raise ValueError('Import requires a fresh database; do not overwrite live records')
        db.execute('BEGIN IMMEDIATE')
        try:
            tabs = {}
            counts = {}
            for category, book in files.items():
                meta = book['metadata']
                book_id = uid('book',meta['spreadsheetId'])
                db.execute('INSERT INTO source_workbooks VALUES(?,?,?,?,?,?)',
                           (book_id,meta['properties']['title'],meta['spreadsheetUrl'],book['captured_at'],canonical(meta),digest(book)))
                for snapshot in book['sheets']:
                    sheet = snapshot['sheets'][0]
                    props = sheet['properties']
                    tab_id = uid('tab',meta['spreadsheetId'],props['sheetId'])
                    rows = {}
                    content_cells = formulas = 0
                    for block in sheet.get('data',[]):
                        for ri, row in enumerate(block.get('rowData',[]), block.get('startRow',0)+1):
                            cells = row.get('values',[])
                            rows[ri] = cells
                            for c in cells:
                                if any(k in c for k in ('userEnteredValue','effectiveValue','note','hyperlink')):
                                    content_cells += 1
                                if 'formulaValue' in c.get('userEnteredValue',{}):
                                    formulas += 1
                    db.execute('INSERT INTO source_tabs VALUES(?,?,?,?,?,?,?,?)',
                               (tab_id,book_id,props['title'],props['sheetId'],canonical(snapshot),content_cells,formulas,digest(snapshot)))
                    tabs[category,props['title']] = (tab_id,rows)
                    counts[category+'/'+props['title']] = {'content_cells':content_cells,'formulas':formulas}

            def records(category, title, start=2):
                tid, rows = tabs[category,title]
                for rn, cells in sorted(rows.items()):
                    if rn < start:
                        continue
                    values = [cell_value(c) for c in cells]
                    if not any(v is not None and v != '' for v in values):
                        continue
                    values += [None] * max(0, 40-len(values))
                    yield uid('row',tid,rn), values, canonical({'tab_id':tid,'row':rn}), cells

            # The operating catalogue is seeded from this captured copy, not connected to Google.
            def plain_rows(title):
                _, rows = tabs['recipes',title]
                return [[cell_value(c) if cell_value(c) is not None else '' for c in cells]
                        for _,cells in sorted(rows.items()) if any(cell_value(c) is not None for c in cells)]
            catalogue = {'spreadsheet_id': files['recipes']['metadata']['spreadsheetId'],
                         'exported_at':files['recipes']['captured_at'], 'recipes':plain_rows('Recipes'),
                         'ingredients':plain_rows('Ingredients'), 'steps':plain_rows('Steps')}
            # Sheet numeric IDs need their canonical string representation.
            for tab in ('recipes','ingredients','steps'):
                for r in catalogue[tab][1:]:
                    r[0] = str(int(r[0])) if isinstance(r[0],(int,float)) else str(r[0])
            store.do_catalogue_import(db, {'catalogue':catalogue})

            recipe_ids = {}
            for rid,v,prov,_ in records('recipes','Recipes'):
                num = int(v[0]); recipe_ids[str(num)] = rid
                db.execute('INSERT INTO recipe_cards VALUES(?,?,?,?,?,?,?,?,?,?)',
                           (rid,num,v[1],v[2],v[3],v[4],v[5],v[6],v[7],prov))
            for rid,v,prov,_ in records('recipes','Ingredients'):
                ingredient_id = uid('ingredient',v[2],v[5] or '',v[4])
                db.execute('INSERT OR IGNORE INTO ingredient_types VALUES(?,?,?,?)',
                           (ingredient_id,v[2],v[5],v[4] or 'unspecified'))
                db.execute('INSERT INTO recipe_components VALUES(?,?,?,?,?,?,?,?,?,?)',
                           (rid,recipe_ids[str(int(v[0]))],ingredient_id,int(v[1]),v[3],v[4],v[5],int(v[6] is True or str(v[6]).upper()=='TRUE'),v[7],prov))
            for rid,v,prov,_ in records('recipes','Steps'):
                db.execute('INSERT INTO recipe_steps VALUES(?,?,?,?,?,?)',
                           (rid,recipe_ids[str(int(v[0]))],int(v[1]),v[2],v[3],prov))

            daily_expected = []
            for rid,v,prov,_ in records('fitness','Daily'):
                if v[0] is None:
                    continue
                day = sheet_date(v[0])
                # Preserve prefilled dates as null-valued days; never turn blank into zero.
                db.execute('''INSERT INTO daily_metrics
                    (day,weight_lb,calories,protein_g,sleep_hours,energy,workout_code,notes,baseline_calories,baseline_protein_g,provenance)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?)''',
                    (day,v[1],v[2],v[3],v[4],v[5],v[6],None,v[2],v[3],prov))
                daily_expected.append([day,v[1],v[2],v[3],v[4],v[5],v[6]])
            for rid,v,prov,_ in records('fitness','Meals'):
                db.execute('''INSERT INTO nutrition_entries
                    (id,day,time_text,description,quantity_text,calories,protein_g,carbs_g,fat_g,notes,origin,included_in_imported_daily,provenance)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                    (rid,sheet_date(v[0]),v[1],v[2],v[3],v[4],v[5],v[6],v[7],v[8],'import',1,prov))

            sessions = {}
            for rid,v,prov,_ in records('fitness','Workouts'):
                db.execute('INSERT INTO workout_sessions VALUES(?,?,?,?,?,?,?,?)',
                           (rid,sheet_date(v[0]),v[1],v[2],v[3],v[4],v[5],prov))
                sessions[v[1]] = rid
            for rid,v,prov,_ in records('fitness','Sets'):
                if v[1] not in sessions:
                    raise ValueError('Set references missing workout: '+str(v[1]))
                db.execute('INSERT INTO training_sets VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                           (rid,sessions[v[1]],sheet_date(v[0]),v[2],v[3],v[4],v[5],v[6],v[7],v[8],v[9],v[10],v[11],v[12],prov))
            for rid,v,prov,_ in records('fitness','DXA Scans'):
                db.execute('INSERT INTO body_scans VALUES('+','.join('?'*19)+')',
                           (rid,sheet_date(v[0]),*v[1:17],prov))

            tid,predrows = tabs['fitness','Predictions']
            settings = [('fat_kcal_per_lb',1,'kcal/lb'),('lean_kcal_per_lb',3,'kcal/lb'),('water_sensitivity_lb',5,'lb'),('lean_update_fraction',10,'fraction')]
            for key,col,unit in settings:
                db.execute('INSERT INTO prediction_settings VALUES(?,?,?,?)',
                           (key,cell_value(predrows[3][col]),unit,canonical({'tab_id':tid,'row':3,'column':col+1})))
            for rid,v,prov,cells in records('fitness','Predictions',start=7):
                rownum = json.loads(prov)['row']
                if rownum >= 110:
                    db.execute('INSERT INTO reference_notes VALUES(?,?,?,?,?)', (rid,'predictions',v[0],v[2],prov))
                else:
                    start = sheet_date(v[3]) if isinstance(v[3],(int,float)) else v[3]
                    end = sheet_date(v[4]) if isinstance(v[4],(int,float)) else v[4]
                    db.execute('INSERT INTO prediction_records VALUES(?,?,?,?,?,?)',
                               (rid,start,end,canonical(v),canonical({str(i+1):c['userEnteredValue']['formulaValue'] for i,c in enumerate(cells) if 'formulaValue' in c.get('userEnteredValue',{})}),prov))

            for category,title in [('recipes','Guide'),('fitness','Guide'),('groceries','Workflow')]:
                for rid,v,prov,_ in records(category,title):
                    db.execute('INSERT INTO reference_notes VALUES(?,?,?,?,?)',(rid,category,v[0],v[1],prov))

            for rid,v,prov,_ in records('groceries','Meal events'):
                db.execute('INSERT INTO historical_grocery_events VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
                           (rid,v[0],sheet_date(v[2]),str(v[3]),v[4],v[5],v[8],v[9],v[10],v[11],canonical(v),prov))
                # Reserve the original identifier without replaying nutrition or stock.
                store.put(db,'event',v[0],{'event_id':v[0],'mode':'legacy','revision':0,'date':sheet_date(v[2]),
                          'recipe_id':str(v[3]),'prepared':v[4],'eaten':v[5],'calories':v[8],'protein':v[9],
                          'stock_status':v[10],'nutrition_status':'imported; already in historical totals',
                          'applied':{},'source_record_id':rid})
            for rid,v,prov,_ in records('groceries','Stock changes'):
                db.execute('INSERT INTO historical_stock_changes VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                           (rid,v[0],v[1],v[3],sheet_date(v[2]),v[4],v[5],v[6],v[7],v[8],v[9],v[12],canonical(v),prov))
            # These tabs currently contain headers only; do not silently lose future populated copies.
            for title in ('Inventory','Weekly plan'):
                if list(records('groceries',title)):
                    raise ValueError(f'{title} gained records; map and reconcile them before migration')

            actual_daily = [list(r) for r in db.execute('SELECT day,weight_lb,calories,protein_g,sleep_hours,energy,workout_code FROM daily_metrics ORDER BY day')]
            expected_daily = sorted(daily_expected)
            if actual_daily != expected_daily:
                raise ValueError('Daily totals/measurements differ from source')
            db.execute('INSERT INTO import_checks VALUES(?,?,?,1)',('daily_values_exact',canonical(expected_daily),canonical(actual_daily)))
            expected_counts = {'recipe_cards':len(list(records('recipes','Recipes'))),
                'recipe_components':len(list(records('recipes','Ingredients'))),'recipe_steps':len(list(records('recipes','Steps'))),
                'nutrition_entries':len(list(records('fitness','Meals'))),'workout_sessions':len(list(records('fitness','Workouts'))),
                'training_sets':len(list(records('fitness','Sets'))),'body_scans':len(list(records('fitness','DXA Scans'))),
                'historical_grocery_events':len(list(records('groceries','Meal events'))),
                'historical_stock_changes':len(list(records('groceries','Stock changes')))}
            for table, expected in expected_counts.items():
                actual=db.execute('SELECT COUNT(*) FROM '+table).fetchone()[0]
                if actual != expected: raise ValueError('Count mismatch: '+table)
                db.execute('INSERT INTO import_checks VALUES(?,?,?,1)',(table+'_count',canonical(expected),canonical(actual)))
            if db.execute('PRAGMA foreign_key_check').fetchall():
                raise ValueError('Broken foreign keys')
            manifest = {'import_id':fingerprint,'imported_at':datetime.now(timezone.utc).isoformat(),
                        'source_workbooks':3,'source_tabs':len(tabs),'daily_calendar_rows':len(daily_expected),
                        'days_with_nutrition':sum(r[2] is not None or r[3] is not None for r in daily_expected),
                        'counts':expected_counts,'tabs':counts,'checks':'all passed','source_writes':False,
                        'formula_handling':'Formula text and cached results preserved; not evaluated as spreadsheet formulas by the app.'}
            db.execute('INSERT INTO import_runs VALUES(?,?,?)',(fingerprint,manifest['imported_at'],canonical(manifest)))
            store.put(db,'meta','history_import',manifest)
            db.commit()
            return manifest
        except Exception:
            db.rollback()
            raise


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--source',required=True)
    p.add_argument('--db',required=True)
    a=p.parse_args()
    print(json.dumps(import_history(a.source,a.db),indent=2))
