"""Private grocery service. Standard-library only; all mutations are transactional."""
import argparse
import hashlib
import json
import math
import os
import re
import secrets
import sqlite3
import sys
from contextlib import contextmanager
from datetime import datetime, date, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from domain import ensure_schema, apply_meal

def pantry_staple(name):
    return bool(re.search(r'\b(bouillon|mustard|mayonnaise|mayo|ketchup|dressing|marinara|salsa|oil|vinegar|seasoning|salt|black pepper|garlic powder|onion powder|chili powder|paprika|cumin|oregano|cinnamon)\b', name, re.I))

ROOT = Path(__file__).resolve().parent
TZ = ZoneInfo('America/Los_Angeles')
UNITS = {'oz': ('weight', 1), 'lb': ('weight', 16), 'g': ('weight', 1/28.349523125),
         'kg': ('weight', 1000/28.349523125), 'tsp': ('volume', 1),
         'tbsp': ('volume', 3), 'US cup': ('volume', 48), 'fl oz': ('volume', 6),
         'ml': ('volume', 1/4.92892159375), 'each': ('each', 1),
         'slice': ('slice', 1), 'can': ('can', 1), 'clove': ('clove', 1)}


class Invalid(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise Invalid(message)


def number(value, name, minimum=0):
    require(not isinstance(value, bool), f'{name} must be numeric')
    try:
        value = float(value)
    except (TypeError, ValueError):
        raise Invalid(f'{name} must be numeric')
    require(math.isfinite(value) and value >= minimum, f'Invalid {name}')
    return value


def recipe_nutrition(args, required=False):
    """Calculate per-serving totals from each ingredient's explicit portion basis."""
    lines=args.get('ingredients')
    enabled=required or args.get('nutrition_basis')=='ingredients_v1' or any('nutrition' in x for x in (lines or []))
    if not enabled:return None  # Legacy imports and explicit manual totals remain readable/editable.
    require(isinstance(lines,list) and bool(lines),'Recipe nutrition requires every ingredient')
    servings=number(args.get('yield',1),'yield',.25)
    calories=protein=0;breakdown=[]
    for line in lines:
        name=line.get('name','Ingredient');n=line.get('nutrition')
        require(isinstance(n,dict),f'{name}: include ingredient nutrition, not an inherited recipe total')
        require(isinstance(n.get('source'),str) and bool(n['source'].strip()),f'{name}: nutrition source or estimate assumptions required')
        require(isinstance(n.get('estimated'),bool),f'{name}: mark nutrition as estimated or label-based')
        require(n.get('basis_unit')==line.get('unit'),f'{name}: nutrition basis unit must match ingredient unit')
        basis=number(n.get('basis_quantity'),f'{name} nutrition basis quantity',.000001)
        kcal=number(n.get('calories'),f'{name} calories');grams=number(n.get('protein_g'),f'{name} protein')
        amount=line.get('quantity')
        if amount is None:
            require(n['estimated'] and isinstance(n.get('assumption'),str) and bool(n['assumption'].strip()),f'{name}: unmeasured amount requires an explicit estimated portion assumption')
            amount=number(n.get('assumed_quantity'),f'{name} assumed quantity',.000001)
        else:amount=number(amount,f'{name} quantity',.000001)
        included=n.get('included',True)
        require(isinstance(included,bool) and (included or line.get('optional') is True),f'{name}: only optional ingredients may be excluded')
        scale=amount/basis if included else 0
        line_kcal=kcal*scale;line_protein=grams*scale
        calories+=line_kcal;protein+=line_protein
        breakdown.append({'name':name,'quantity':amount,'unit':line['unit'],'included':included,
                          'calories':round(line_kcal/servings,3),'protein_g':round(line_protein/servings,3),
                          'source':n['source'],'estimated':n['estimated']})
    return {'calories':round(calories/servings,2),'protein':round(protein/servings,2),'nutrition_breakdown':breakdown,'nutrition_basis':'ingredients_v1'}


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def today():
    return datetime.now(TZ).date().isoformat()


def checked_date(value):
    try:
        return date.fromisoformat(value).isoformat()
    except (TypeError, ValueError):
        raise Invalid('Expected YYYY-MM-DD date')


def instant(value):
    try:
        result = datetime.fromisoformat(value)
        require(result.tzinfo is not None, 'Delivery times need a UTC offset')
        return result
    except (TypeError, ValueError):
        raise Invalid('Expected ISO timestamp with timezone offset')


def convert(qty, source, target):
    if source == target:
        return qty
    require(source in UNITS and target in UNITS and UNITS[source][0] == UNITS[target][0],
            f'Incompatible units: {source} and {target}; provide an explicit product conversion')
    return qty * UNITS[source][1] / UNITS[target][1]


def item_id(name, state, unit):
    # Preparation cuts do not change raw stock. Raw/cooked/dry remain distinct.
    state = state.lower()
    kind = ('fully cooked' if 'fully cooked' in state else 'ready to eat' if 'ready' in state
            else 'raw' if 'raw' in state else 'dry' if 'dry' in state else state)
    return re.sub('[^a-z0-9]+', '-', f'{name} {kind} {UNITS.get(unit, (unit,))[0]}'.lower()).strip('-')


BASE_GROUPED_ACTIONS = {'personal_record','goal_save','nutrition_target_plan','nutrition_edit','plan_slot','routine_save','health_log','profile_update','scan_save','count','pantry_confirm','stock_change','run_receive','workout_save','workout_preferences','recipe_save','nutrition_preferences','food_log','meal','report_order'}


class Store:
    def __init__(self, path, *, read_only=False):
        self.path = str(path)
        self.read_only = read_only
        if read_only:
            self.source_books = {}
            return
        source_config = Path(path).parent / 'source-books.json'
        self.source_books = json.loads(source_config.read_text()) if source_config.exists() else {}
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as db:
            ensure_schema(db)
            db.executescript('''
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS documents(kind TEXT, id TEXT, body TEXT NOT NULL,
                    PRIMARY KEY(kind,id));
                CREATE TABLE IF NOT EXISTS requests(id TEXT PRIMARY KEY, fingerprint TEXT NOT NULL,
                    response TEXT NOT NULL, created TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS changes(id INTEGER PRIMARY KEY, event_id TEXT,
                    item_id TEXT, quantity REAL, before REAL, after REAL, reason TEXT, created TEXT);
            ''')

    @contextmanager
    def connection(self):
        db = (sqlite3.connect(Path(self.path).resolve().as_uri() + '?mode=ro', uri=True, timeout=5)
              if self.read_only else sqlite3.connect(self.path, timeout=30))
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        try:
            yield db
        finally:
            db.close()

    @staticmethod
    def get(db, kind, key, default=None):
        row = db.execute('SELECT body FROM documents WHERE kind=? AND id=?', (kind, str(key))).fetchone()
        return json.loads(row[0]) if row else default

    @staticmethod
    def put(db, kind, key, body):
        db.execute('INSERT INTO documents VALUES(?,?,?) ON CONFLICT(kind,id) DO UPDATE SET body=excluded.body',
                   (kind, str(key), canonical(body)))

    @staticmethod
    def all(db, kind):
        return [json.loads(r[0]) for r in db.execute('SELECT body FROM documents WHERE kind=? ORDER BY id', (kind,))]

    def dispatch(self, action, args=None):
        args = dict(args or {})
        require(action in ACTIONS, 'Unknown action')
        readonly = action in READ_ACTIONS
        request_id = args.pop('request_id', None)
        if not readonly:
            require(isinstance(request_id, str) and 0 < len(request_id) <= 240,
                    'Every mutation requires a stable request_id from the original user message')
        fingerprint = hashlib.sha256(canonical([action, args]).encode()).hexdigest()
        with self.connection() as db:
            db.execute('BEGIN' if readonly else 'BEGIN IMMEDIATE')
            try:
                if not readonly:
                    prior = db.execute('SELECT * FROM requests WHERE id=?', (request_id,)).fetchone()
                    if prior:
                        require(prior['fingerprint'] == fingerprint, 'request_id already used with different arguments')
                        return json.loads(prior['response'])
                result = getattr(self, 'do_' + action)(db, args)
                if not readonly:
                    evidence_actions={'endurance_feedback','endurance_run_save','endurance_run_review'}
                    if action in evidence_actions or action=='batch_update' and any(c.get('action') in evidence_actions for c in args.get('changes',[])):
                        from cardio_coach import enqueue
                        enqueue(self,db)
                    db.execute('INSERT INTO requests VALUES(?,?,?,?)',
                               (request_id, fingerprint, canonical(result), datetime.now(TZ).isoformat()))
                db.commit()
                return result
            except Exception:
                db.rollback()
                raise

    def current_day(self, db):
        return datetime.now(ZoneInfo(self.get(db,'meta','settings',{}).get('timezone','UTC'))).date().isoformat()

    def do_personal_record(self, db, a):
        """Free-form user data lives outside the namespaces used for app state."""
        require(set(a) <= {'id','collection','data','remove','expected_revision'},'Unknown personal record option')
        key = a.get('id')
        require(isinstance(key,str) and 0 < len(key) <= 180, 'Choose a personal record')
        old = self.get(db,'personal_record',key)
        revision = old['revision'] if old else 0
        require(a.get('expected_revision') == revision,'Personal record changed. Read it again.')
        if a.get('remove') is True:
            require(old and 'data' not in a and 'collection' not in a,'Choose an existing record to remove')
            db.execute("DELETE FROM documents WHERE kind='personal_record' AND id=?", (key,))
            return {'id':key,'removed':True}
        require(a.get('remove',False) is False,'Use true to remove a record')
        collection = a.get('collection',(old or {}).get('collection'))
        data = a.get('data')
        require(isinstance(collection,str) and 0 < len(collection.strip()) <= 100,'Name the collection')
        require(isinstance(data,dict) and data and len(canonical(data)) <= 32000,'Provide a nonempty data object up to 32,000 characters')
        record = {'id':key,'collection':collection.strip(),'data':data,'revision':revision+1}
        self.put(db,'personal_record',key,record)
        return record

    def do_batch_update(self, db, a):
        changes=a.get('changes')
        require(isinstance(changes,list) and 1<=len(changes)<=30,'Choose 1–30 changes')
        allowed=BASE_GROUPED_ACTIONS.copy()
        from chat_training import ACTIONS as training_actions
        from endurance import WRITE_ACTIONS
        allowed |= training_actions | WRITE_ACTIONS
        seen=set();results=[];updated_slots={}
        for change in changes:
            require(isinstance(change,dict) and change.get('action') in allowed and isinstance(change.get('args'),dict),'Unsupported grouped change')
            args=dict(change['args']);require('request_id' not in args,'Grouped changes share one request ID')
            if change['action']=='recipe_save':
                rid=str(args['recipe_id']);require(rid not in seen,'Combine edits to the same recipe');seen.add(rid)
            # A meal can consume a variation created earlier in this same transaction.
            # Keep the original stale-snapshot check, then use the just-saved slot.
            key=(args.get('date',self.current_day(db)),args.get('plan_slot'))
            if change['action']=='meal' and key in updated_slots:
                before,after=updated_slots[key]
                require('expected_plan' not in args or args['expected_plan']==before,'Planned meal changed; refresh before logging it')
                args['expected_plan']=after
            if change['action']=='plan_slot':
                slot_key=(args.get('date',self.current_day(db)),args.get('slot'))
                plan=self.get(db,'plan',self.week(slot_key[0]),{'meals':[]})
                before=next((m for m in plan['meals'] if (m['date'],m['slot'])==slot_key),None)
            try:
                result=getattr(self,'do_'+change['action'])(db,args)
            except (Invalid, KeyError) as error:
                error.grouped_action=change['action']
                error.grouped_position=len(results)+1
                raise
            results.append({'action':change['action'],'result':result})
            if change['action']=='plan_slot':
                plan=self.get(db,'plan',self.week(slot_key[0]),{'meals':[]})
                after=next((m for m in plan['meals'] if (m['date'],m['slot'])==slot_key),None)
                updated_slots[slot_key]=(updated_slots.get(slot_key,(before,None))[0],after)
        return {'results':results,'saved_count':len(results)}

    def do_report_order(self, db, a):
        require(a.get('user_reported_ordered') is True,'Record only an order the user says they placed')
        run=self.get(db,'run',a.get('run_id'))
        require(run,'Choose a grocery run')
        if run['status'] in ('ordered','awaiting_delivery','partially_received','received'):
            if not run.get('order_id'):return run
            order=self.get(db,'order',run['order_id'])
            updates={k:a[k] for k in ('retailer','confirmation','total','notes','receipt_attachment_ids') if k in a}
            if 'total' in updates and updates['total'] is not None:updates['total']=number(updates['total'],'total')
            if 'notes' in updates:updates['notes']=str(updates['notes'])[:12000]
            if 'receipt_attachment_ids' in updates:
                ids=updates['receipt_attachment_ids']
                require(isinstance(ids,list) and len(ids)<=12 and all(isinstance(x,str) and self.get(db,'chat_attachment',x) for x in ids),'Receipts must belong to this account')
                updates['receipt_attachment_ids']=list(dict.fromkeys(order.get('receipt_attachment_ids',[])+ids))
            if any(order.get(k)!=v for k,v in updates.items()):
                require(a.get('expected_revision')==run['revision'],'Run changed; refresh before updating the order')
                order.update(updates);order['updated_at']=datetime.now(TZ).isoformat()
                self.put(db,'order',order['order_id'],order)
                run.update(revision=run['revision']+1,updated_at=order['updated_at'])
                self.put(db,'run',run['run_id'],run)
            return self.stock_reported_order(db,run)
        require(run['status']=='planning','Choose an unplaced grocery run')
        require(a.get('expected_revision')==run['revision'],'Run changed; refresh before reporting the order')
        oid='reported:'+run['run_id']
        require(not self.get(db,'order',oid),'This order is already recorded')
        order={'order_id':oid,'run_id':run['run_id'],'kind':'user_reported','status':'ordered',
               'retailer':a.get('retailer') or None,'confirmation':a.get('confirmation') or None,
               'total':number(a['total'],'total') if a.get('total') is not None else None,
               'notes':str(a.get('notes',''))[:3000], 'reported_at':datetime.now(TZ).isoformat(),
               'receipt_pending':True,'recipe_snapshot':[self.get(db,'recipe',m['recipe_id']) for m in run['meals']]}
        self.put(db,'order',oid,order)
        run.update(status='ordered',order_id=oid,revision=run['revision']+1,received={},updated_at=datetime.now(TZ).isoformat())
        self.put(db,'run',run['run_id'],run)
        return self.stock_reported_order(db,run)

    def stock_reported_order(self, db, run):
        order=self.get(db,'order',run['order_id'])
        if order.get('stock_applied') or run['status'] in ('received','partially_received'):
            return order
        lines=[]
        for row in self.do_shopping(db,{'meals':run['meals']})['items']:
            item=self.get(db,'inventory',row['item_id'])
            if pantry_staple(item['name']) or not row.get('product'):
                if row['shortage']==0 and not row['unmeasured'] and item['quantity'] is not None and not pantry_staple(item['name']):
                    continue
                old=item['quantity']
                item.update(quantity=None,pantry_available=True,quantity_estimated=False)
                if pantry_staple(item['name']):item['tracking']='on_hand'
                self.put(db,'inventory',item['item_id'],item)
                db.execute('INSERT INTO changes(event_id,item_id,quantity,before,after,reason,created) VALUES(?,?,?,?,?,?,?)',(order['order_id'],item['item_id'],None,old,None,'ordered; pack quantity unknown',datetime.now(TZ).isoformat()))
                lines.append({'item_id':item['item_id'],'quantity':None,'unit':item['unit'],'estimated':False})
                continue
            qty=row.get('packs',0)*row['product']['pack_quantity']
            if qty>0:
                if item['quantity'] is None:
                    self.do_count(db,{'item_id':item['item_id'],'quantity':qty,'source':order['order_id']})
                else:
                    self.change(db,item['item_id'],qty,order['order_id'],'ordered groceries added to stock')
                item=self.get(db,'inventory',item['item_id'])
                item['quantity_estimated']=not bool(row.get('product'))
                run.setdefault('received',{})[item['item_id']]=qty
            if qty>0 or row['unmeasured']:
                item['pantry_available']=True
                self.put(db,'inventory',item['item_id'],item)
                lines.append({'item_id':item['item_id'],'quantity':qty if qty>0 else None,'unit':item['unit'],'estimated':not bool(row.get('product'))})
        order.update(stock_applied=True,stock_lines=lines,receipt_pending=False)
        run.update(stock_applied=True,revision=run['revision']+1)
        self.put(db,'order',order['order_id'],order)
        self.put(db,'run',run['run_id'],run)
        return order

    def do_nutrition_targets(self, db, a):
        from nutrition_targets import listing
        return listing(self, db)

    def do_nutrition_target_plan(self, db, a):
        from nutrition_targets import save
        return save(self, db, a)

    def do_day_plan(self,db,a):
        day=checked_date(a.get('date',self.current_day(db)))
        plan=self.get(db,'plan',self.week(day),{'meals':[]})
        slots=[m for m in plan['meals'] if m['date']==day]
        actual=self.do_daily(db,{'date':day}) or {}
        settings=self.get(db,'meta','settings',{})
        remaining=[]
        for m in slots:
            if m['status']!='planned':continue
            r=m.get('recipe_override') or self.get(db,'recipe',m['recipe_id'])
            remaining.append({**m,'name':r['name'],'calories':r['calories']*m['servings'],'protein_g':r['protein']*m['servings']})
        kcal=(actual.get('calories') or 0)+sum(m['calories'] for m in remaining)
        protein=(actual.get('protein_g') or 0)+sum(m['protein_g'] for m in remaining)
        override=self.do_nutrition_targets(db,{})['days'].get(day,{})
        targets={**settings,**override}
        goal=targets.get('calorie_goal');pgoal=targets.get('protein_goal_g')
        return {'date':day,'temporary_targets':override or None,'logged_food':self.do_nutrition(db,{'date':day}),
                'logged_calories':actual.get('calories') or 0,'logged_protein_g':actual.get('protein_g') or 0,
                'remaining_planned_meals':remaining,'resolved_slots':[m for m in slots if m['status']!='planned'],
                'projected_calories':kcal,'projected_protein_g':protein,'calorie_goal':goal,'protein_minimum_g':pgoal,
                'calories_over_goal':max(0,kcal-goal) if goal is not None else None,
                'protein_shortfall_g':max(0,pgoal-protein) if pgoal is not None else None,
                'extras_reserve':settings.get('calorie_reserve',0),
                'basis':'Logged intake plus still-planned meals. Reconcile superseded slots; do not count eaten meals twice. Reserve is within the daily goal, not additional calories.'}

    def do_plan_assessments(self, db, a):
        settings=self.get(db,'meta','settings',{});reserve=settings.get('calorie_reserve') or 0
        overrides=self.do_nutrition_targets(db,{})['days']
        result=[]
        for plan in self.all(db,'plan'):
            days=[]
            from datetime import timedelta
            for i in range(7):
                day=(date.fromisoformat(plan['week'])+timedelta(days=i)).isoformat()
                targets={**settings,**overrides.get(day,{})}
                calories=targets.get('calorie_goal')
                budget=max(0,calories-reserve) if calories is not None else None
                protein=targets.get('protein_goal_g')
                meals=[m for m in plan['meals'] if m['date']==day and m['status']=='planned']
                kcal=p=0;pending=[]
                for m in meals:
                    r=m.get('recipe_override') or self.get(db,'recipe',m['recipe_id']);kcal+=r['calories']*m['servings'];p+=r['protein']*m['servings']
                    if r.get('nutrition_note'):pending.append(r['recipe_id'])
                days.append({'date':day,'calories':kcal,'protein_g':p,'meal_calorie_budget':budget,
                    'protein_shortfall':max(0,protein-p) if protein is not None else None,
                    'over_meal_budget':max(0,kcal-budget) if budget is not None else None,
                    'open_slots':[slot for slot in ('lunch','dinner') if not any(m['slot']==slot for m in meals)],
                    'nutrition_review_recipes':pending})
            result.append({'week':plan['week'],'days':days,'basis':'Planned meals only; actual intake and meals out are separate'})
        return result

    def do_recipe_save(self, db, a):
        rid=str(a['recipe_id'])
        require(rid.isdigit() and 0<int(rid)<100000,'Recipe number must be 1–99999')
        old=self.get(db,'recipe',rid)
        require(a.get('expected_revision',0)==(old.get('revision',1) if old else 0),'Recipe changed; refresh before editing')
        recipe=self.build_recipe(db,a,rid,old.get('revision',1)+1 if old else 1)
        self.put(db,'recipe',rid,recipe)
        return recipe

    def build_recipe(self,db,a,rid,revision=1,required=False):
        require(isinstance(a.get('name'),str) and a['name'].strip(),'Recipe name required')
        require(isinstance(a.get('ingredients'),list) and a['ingredients'],'Add ingredients')
        calculated=recipe_nutrition(a,required=required)
        ingredients=[]
        for line in a['ingredients']:
            require(all(isinstance(line.get(k),str) and line[k].strip() for k in ('name','unit')),'Ingredient name and unit required')
            state=line.get('state','');iid=item_id(line['name'],state,line['unit'])
            quantity=None if line.get('quantity') is None else number(line['quantity'],'ingredient quantity',.000001)
            ingredients.append({'item_id':iid,'name':line['name'],'quantity':quantity,'unit':line['unit'],'state':state,'optional':line.get('optional') is True,'notes':line.get('notes','')})
            if calculated:ingredients[-1]['nutrition']=dict(line['nutrition'])
            if not self.get(db,'inventory',iid):
                self.put(db,'inventory',iid,{'item_id':iid,'name':line['name'],'unit':line['unit'],'state':state,'quantity':None,'location':None,'last_count':None})
        recipe={'recipe_id':rid,'name':a['name'].strip(),'yield':number(a.get('yield',1),'yield',.25),
                'calories':number(a['calories'],'calories'),'protein':number(a['protein'],'protein'),
                'time':a.get('time',''),'instructions':a.get('instructions',''),'ingredients':ingredients,
                'revision':revision,'nutrition_note':str(a.get('nutrition_note',''))[:2000]}
        if calculated:recipe.update(calculated)
        return recipe

    def dashboard(self, db):
        # The same read path verifies proposed data before it can reach the app.
        return {'today':self.current_day(db),'recipes':self.do_recipes(db,{}),
                'inventory':self.do_inventory(db,{}),'daily':self.do_daily(db,{}),
                'nutrition':self.do_nutrition(db,{}),'endurance':self.do_endurance(db,{}),
                'goals':self.do_goals(db,{}),'training':self.do_training(db,{}),
                'workouts':self.do_workouts(db,{}),'scans':self.do_scans(db,{'for_display':True}),
                'nutrition_targets':self.do_nutrition_targets(db,{}),
                'meal_variations':self.do_meal_variations(db,{}),
                'plan_assessments':self.do_plan_assessments(db,{}),'plans':self.all(db,'plan'),
                'runs':self.do_runs(db,{}),'events':self.do_events(db,{}),
                'settings':self.get(db,'meta','settings',{})}

    def do_status(self, db, a):
        inventory = self.all(db, 'inventory')
        return {'service': 'grocery', 'timezone': self.get(db,'meta','settings',{}).get('timezone','UTC'), 'today': self.current_day(db),
                'recipes': len(self.all(db, 'recipe')), 'known_inventory_items': sum(i['quantity'] is not None for i in inventory),
                'nutrition_entries': db.execute('SELECT COUNT(*) FROM nutrition_entries').fetchone()[0],
                'catalogue': self.get(db, 'meta', 'catalogue'),
                'settings': self.get(db, 'meta', 'settings', {}), 'books': self.source_books if self.get(db,'meta','history_import') else {},
                'history_import': self.get(db, 'meta', 'history_import'),
                'checkout_enabled': False, 'sheet_connection': 'none; sources preserved, all new writes are database-only',
                'retailer_connection': 'manual reviewed cart; no autonomous retailer adapter'}

    def do_catalogue_import(self, db, a):
        require(not self.get(db, 'meta', 'history_import'), 'Initial migration is complete; source Sheets are frozen. Edit app records independently.')
        source = a['catalogue']
        if self.source_books.get('recipes'):
            require(source.get('spreadsheet_id') == self.source_books['recipes'], 'Wrong recipe source')
        require(isinstance(source.get('recipes'), list) and len(source['recipes']) > 1, 'Missing recipes')
        ingredients = {}
        for row in source['ingredients'][1:]:
            row = row + [''] * (8 - len(row))
            if not row[0]:
                continue
            rid, order, name, qty, unit, state, optional, notes = row[:8]
            require(bool(name), 'Ingredient name missing')
            iid = item_id(name, state, unit)
            line = {'item_id': iid, 'name': name, 'quantity': None if qty == '' else number(qty, 'quantity'),
                    'unit': unit, 'state': state, 'optional': str(optional).upper() == 'TRUE', 'notes': notes}
            ingredients.setdefault(str(rid), []).append(line)
            if not self.get(db, 'inventory', iid):
                self.put(db, 'inventory', iid, {'item_id': iid, 'name': name, 'unit': unit,
                         'state': state, 'quantity': None, 'location': None, 'last_count': None})
        recipes = []
        for row in source['recipes'][1:]:
            if not row or not row[0]:
                continue
            require(len(row) >= 8, 'Recipe row incomplete')
            rid, name, servings, time, kcal, protein, text, steps = row[:8]
            require(str(rid) in ingredients, f'Recipe {rid} has no structured ingredients')
            recipe = {'recipe_id': str(rid), 'name': name, 'yield': number(servings, 'yield', 0.001),
                      'calories': number(kcal, 'calories'), 'protein': number(protein, 'protein'),
                      'time': time, 'ingredients': ingredients[str(rid)], 'instructions': steps}
            self.put(db, 'recipe', rid, recipe)
            recipes.append(str(rid))
        self.put(db, 'meta', 'catalogue', {'imported_at': datetime.now(TZ).isoformat(),
                 'source_exported_at': source.get('exported_at'), 'recipe_ids': recipes})
        return {'imported': len(recipes)}

    def do_recipes(self, db, a):
        if 'recipe_id' in a:
            result = self.get(db, 'recipe', a['recipe_id'])
            require(result is not None, 'Unknown recipe')
            return result
        return sorted(self.all(db, 'recipe'), key=lambda r: int(r['recipe_id']))

    def do_inventory(self, db, a):
        if not a.get('prepared_only'):
            return self.all(db, 'inventory')
        items = []
        for body, made in db.execute("""
            SELECT i.body, json_extract(e.body, '$.prepared')
            FROM documents AS i
            LEFT JOIN documents AS e ON i.id LIKE 'batch:%' AND e.kind='event' AND e.id=substr(i.id,7)
            WHERE i.kind='inventory' AND json_extract(i.body,'$.state')='prepared'
              AND json_extract(i.body,'$.quantity')>0 ORDER BY i.id
        """):
            item = json.loads(body)
            if made is not None:
                item['servings_made'] = made
            items.append(item)
        return items

    def change(self, db, iid, qty, event, reason, allow_unknown=False):
        item = self.get(db, 'inventory', iid)
        require(item is not None, f'Unknown item {iid}')
        old = item['quantity']
        if old is None:
            require(allow_unknown, f'Unknown starting quantity for {iid}; count it first')
            new = None
        else:
            new = old + qty
            require(new >= -1e-8, f'Insufficient stock for {iid}')
            new = max(0, new)
            item['quantity'] = new
            self.put(db, 'inventory', iid, item)
        db.execute('INSERT INTO changes(event_id,item_id,quantity,before,after,reason,created) VALUES(?,?,?,?,?,?,?)',
                   (event, iid, qty, old, new, reason, datetime.now(TZ).isoformat()))
        return item

    def do_count(self, db, a):
        iid = a['item_id']
        item = self.get(db, 'inventory', iid)
        if 'expected_inventory' in a:require(item==a['expected_inventory'],'Pantry changed; request an updated proposal')
        if not item:
            require(all(a.get(k) for k in ('name', 'unit', 'state')), 'New items need name, unit, and state')
            item = {'item_id': iid, 'name': a['name'], 'unit': a['unit'], 'state': a['state'], 'quantity': None}
        if str(iid).startswith('batch:'):
            require(item.get('recipe_snapshot') and item.get('state')=='prepared', 'Unknown prepared batch')
            require('quantity' in a and 'purchased_package' not in a, 'Give the remaining servings in this batch')
        if 'purchased_package' in a:
            package=a['purchased_package']
            require(isinstance(package,dict) and package.get('unit'),'Package needs quantity and unit')
            item['purchased_package']={'quantity':number(package.get('quantity'),'package quantity'),'unit':str(package['unit'])[:80],'date':checked_date(package['date'])}
            item['pantry_available']=True
            if 'quantity' not in a:
                self.put(db,'inventory',iid,item)
                return item
        old = item['quantity']
        qty = convert(number(a['quantity'], 'quantity'), a.get('unit', item['unit']), item['unit'])
        item.update(quantity=qty, pantry_available=qty>0, quantity_estimated=False, location=a.get('location', item.get('location')), last_count=datetime.now(TZ).isoformat())
        self.put(db, 'inventory', iid, item)
        db.execute('INSERT INTO changes(event_id,item_id,quantity,before,after,reason,created) VALUES(?,?,?,?,?,?,?)',
                   (a.get('source', 'count'), iid, qty - old if old is not None else qty, old, qty,
                    'count correction' if old is not None else 'opening count', datetime.now(TZ).isoformat()))
        return item

    def do_stock_change(self, db, a):
        require(a.get('kind') in ('purchase', 'waste', 'remove'), 'Choose purchase, waste, or remove')
        item = self.get(db, 'inventory', a['item_id'])
        if 'expected_inventory' in a:require(item==a['expected_inventory'],'Pantry changed; request an updated proposal')
        require(item is not None, 'Unknown item')
        require(item.get('quantity') is not None, 'Count the stock before adjusting it')
        if a.get('quantity')=='remaining':
            require(a['kind'] in ('remove','waste'), 'Use remaining only when removing stock')
            qty=item['quantity']
        else:
            qty=convert(number(a.get('quantity'), 'quantity', 0.000001), a.get('unit',item['unit']),item['unit'])
        delta=qty if a['kind']=='purchase' else -qty
        return self.change(db,a['item_id'],delta,a['event_id'],a['kind'])

    def do_meal(self, db, a):
        eid = a['event_id']
        require(isinstance(eid, str) and re.fullmatch(r'[A-Za-z0-9_.:-]{1,200}', eid), 'Invalid event_id; use letters, numbers, dot, colon, underscore or hyphen')
        old = self.get(db, 'event', eid)
        expected = a.get('expected_revision', 0)
        require(expected == (old['revision'] if old else 0), 'Event revision changed; read event before correcting')
        require(not old or old.get('mode') != 'legacy', 'Historical sheet event: correct through the existing sheet workflow')
        mode = a.get('mode', 'fresh')
        require(mode in ('fresh', 'leftover'), 'mode must be fresh or leftover')
        require(not old or mode == old['mode'], 'Correct within the original mode; reverse before changing mode')
        eaten = number(a.get('eaten', 1), 'eaten')
        prepared = number(a.get('prepared', 1 if mode == 'fresh' else 0), 'prepared')
        event_date = checked_date(a.get('date', old['date'] if old else self.current_day(db)))
        planned=None
        slot=a.get('plan_slot') if not old else old.get('plan_slot')
        if slot:
            plan=self.get(db,'plan',self.week(event_date),{'meals':[]})
            planned=next((m for m in plan['meals'] if m['date']==event_date and m['slot']==slot),None)
            if not old:
                require(planned and planned['status']=='planned','Planned meal changed; refresh before logging it')
                require('expected_plan' not in a or a['expected_plan']==planned,'Planned meal changed; refresh before logging it')
                require(str(a.get('recipe_id',planned['recipe_id']))==planned['recipe_id'],'Planned recipe changed')
        if mode == 'leftover':
            require(prepared == 0, 'Leftover eating cannot prepare raw ingredients')
            batch = self.get(db, 'inventory', a['batch_id'])
            require(batch and batch.get('recipe_snapshot'), 'Unknown prepared batch')
            require(old or not batch.get('prepared_date') or event_date >= batch['prepared_date'], 'Choose the date the batch was made or later')
            recipe = batch['recipe_snapshot']
            if planned and not old:
                expected_recipe = planned.get('recipe_override') or self.get(db,'recipe',planned['recipe_id'])
                require(recipe == expected_recipe,'This batch differs from the planned recipe')
        else:
            require(prepared >= eaten, 'Fresh event eaten cannot exceed prepared; use a leftover event')
            if old:
                recipe = old['recipe_snapshot']
            elif planned:
                recipe = planned.get('recipe_override') or self.get(db,'recipe',planned['recipe_id'])
            elif a.get('variation_id'):
                variation = self.do_meal_variations(db,{'id':a['variation_id']})
                require(str(a.get('recipe_id',variation['base_recipe_id'])) == variation['base_recipe_id'], 'Variation belongs to another recipe')
                recipe = variation['recipe']
            else:
                recipe = self.get(db, 'recipe', a['recipe_id'])
            require(recipe is not None, 'Unknown recipe')
            require(not old or str(a.get('recipe_id', recipe['recipe_id'])) == recipe['recipe_id'],
                    'Recipe cannot change on an existing event; reverse and create a new event')
        event_date = checked_date(a.get('date', old['date'] if old else self.current_day(db)))
        require(not old or event_date == old['date'], 'Date correction requires reversal and a new dated event')
        # Apply only differences, preserving later consumption from prepared batches.
        previous_effects = old['applied'] if old else {}
        applied, unresolved = {}, []
        if mode == 'fresh':
            requirements = {}
            for line in recipe['ingredients']:
                if line['optional']:
                    continue
                if line['quantity'] is None:
                    if prepared:
                        unresolved.append({'item_id': line['item_id'], 'reason': 'unmeasured ingredient', 'unit': line['unit']})
                    continue
                item = self.get(db, 'inventory', line['item_id'])
                needed = convert(line['quantity'] * prepared / recipe['yield'], line['unit'], item['unit'])
                requirements[item['item_id']] = requirements.get(item['item_id'], 0) + needed
            for iid, needed in requirements.items():
                item = self.get(db, 'inventory', iid)
                before_effect = previous_effects.get(iid, 0)
                delta = -needed - before_effect
                if delta and (item['quantity'] is None or item['quantity'] + delta < -1e-8):
                    unresolved.append({'item_id': item['item_id'], 'needed': needed, 'unit': item['unit'],
                                       'reason': 'unknown stock' if item['quantity'] is None else 'insufficient stock'})
                    if before_effect:
                        applied[iid] = before_effect
                else:
                    if delta:
                        self.change(db, iid, delta, eid, 'cooking correction' if old else 'cooking')
                    if needed:
                        applied[iid] = -needed
            bid = 'batch:' + eid
            batch = self.get(db, 'inventory', bid)
            if not batch:
                batch = {'item_id': bid, 'name': recipe['name'], 'unit': 'serving', 'state': 'prepared',
                         'quantity': 0, 'location': a.get('location', 'fridge'), 'last_count': None,
                         'recipe_snapshot': recipe, 'prepared_date': event_date}
                self.put(db, 'inventory', bid, batch)
            remainder = prepared - eaten
            batch_delta = remainder - previous_effects.get(bid, 0)
            if batch_delta:
                self.change(db, bid, batch_delta, eid, 'prepared leftovers')
            if remainder:
                applied[bid] = remainder
        else:
            bid = a['batch_id']
            require(not old or bid == old['batch_id'], 'Cannot change batch on an existing leftover event')
            delta = -eaten - previous_effects.get(bid, 0)
            if delta:
                self.change(db, bid, delta, eid, 'leftover eaten')
            applied[bid] = -eaten
        revision = expected + 1
        nutrition=(old or {}).get('nutrition_override',recipe)
        kcal, protein = nutrition['calories'] * eaten, nutrition['protein'] * eaten
        event = {'event_id': eid, 'revision': revision, 'date': event_date, 'mode': mode,
                 'recipe_id': recipe['recipe_id'], 'recipe_snapshot': recipe, 'prepared': prepared,
                 'eaten': eaten, 'calories': kcal, 'protein': protein, 'batch_id': bid,
                 'applied': applied, 'unresolved': unresolved,
                 'stock_status': 'needs reconciliation' if unresolved else 'complete'}
        source = old or planned or (a if mode=='fresh' else {})
        variation_id = source.get('variation_id')
        if variation_id:event['variation_id']=variation_id
        if slot:
            event['plan_slot']=slot
            event['planned_snapshot']=json.loads(canonical((old or {}).get('planned_snapshot',planned)))
            if planned:
                original=event['planned_snapshot']
                same=all(planned.get(k)==original.get(k) for k in ('date','slot','recipe_id','servings','recipe_override'))
                if same and (prepared>0 or eaten>0) and planned['status']=='planned':
                    planned['status']='cooked';self.put(db,'plan',self.week(event_date),plan)
                elif old and same and not prepared and not eaten and planned['status']=='cooked':
                    planned['status']='planned';self.put(db,'plan',self.week(event_date),plan)
        if old and old.get('nutrition_override'):event['nutrition_override']=old['nutrition_override']
        self.put(db, 'event', eid, event)
        event['daily_totals'] = apply_meal(db, event, old)
        event['nutrition_status'] = 'complete in independent database'
        self.put(db, 'event', eid, event)
        return event

    def do_events(self, db, a):
        if a.get('event_id'):
            return self.get(db, 'event', a['event_id'])
        return self.all(db, 'event')

    def do_meal_variations(self,db,a):
        if a.get('id'):
            record=self.get(db,'meal_variation',a['id'])
            require(record is not None,'Unknown saved meal variation')
            return record
        return sorted(self.all(db,'meal_variation'),key=lambda v:(v['created_at'],v['id']),reverse=True)

    def remember_meal_variation(self,db,meal):
        # Immutable content-addressed versions survive later plan replacements.
        snapshot=meal['recipe_override']
        vid='variation:'+hashlib.sha256(canonical({'base_recipe_id':meal['recipe_id'],'recipe':snapshot}).encode()).hexdigest()[:32]
        record=self.get(db,'meal_variation',vid)
        if record is None:
            record={'id':vid,'base_recipe_id':meal['recipe_id'],'recipe':snapshot,
                    'created_at':datetime.now(TZ).isoformat(),'planned_for':[]}
        occurrence={'date':meal['date'],'slot':meal['slot']}
        if occurrence not in record['planned_for']:record['planned_for'].append(occurrence)
        self.put(db,'meal_variation',vid,record)
        return vid

    def do_plan_slot(self,db,a):
        day=checked_date(a['date']);week=self.week(day)
        old=self.get(db,'plan',week,{'week':week,'meals':[]})
        slot=a['slot'];require(slot in ('breakfast','lunch','dinner','snack','backup'),'Unknown meal slot')
        current=next((m for m in old['meals'] if m['date']==day and m['slot']==slot),None)
        if 'expected_slot' in a:require(a['expected_slot']==current,'This meal changed; refresh the plan first')
        row={'date':day,'slot':slot,'recipe_id':str(a.get('recipe_id') or (current or {}).get('recipe_id','')),'servings':a.get('servings',(current or {}).get('servings',1)),'status':a.get('status','planned')}
        if a.get('variation_id'):
            require(not a.get('recipe_override'),'Choose a saved variation or supply a new variation, not both')
            remembered=self.do_meal_variations(db,{'id':a['variation_id']})
            require(not a.get('recipe_id') or str(a['recipe_id'])==remembered['base_recipe_id'],'Saved variation belongs to a different recipe')
            row['recipe_id']=remembered['base_recipe_id']
            a={**a,'recipe_override':remembered['recipe']}
        override=a.get('recipe_override') if 'recipe_override' in a else (current or {}).get('recipe_override') if row['recipe_id']==(current or {}).get('recipe_id') else None
        if override is not None:row['recipe_override']=override
        meals=[m for m in old['meals'] if not(m['date']==day and m['slot']==slot)]+[row]
        return self.do_plan(db,{'week':week,'meals':sorted(meals,key=lambda m:(m['date'],m['slot']))})

    def do_plan(self, db, a):
        if 'meals' not in a:
            return self.get(db, 'plan', a.get('week', self.week(self.current_day(db))), {'meals': []})
        meals = []
        week = checked_date(a['week'])
        require(week == self.week(week), 'Week must start Sunday')
        slots = set()
        whole_servings=self.get(db,'meta','settings',{}).get('whole_serving_plans',False)
        for m in a['meals']:
            day = checked_date(m['date'])
            require(self.week(day) == week, 'Meal falls outside requested week')
            require(m['slot'] in ('breakfast', 'lunch', 'dinner', 'snack', 'backup'), 'Unknown meal slot')
            key = (day, m['slot'])
            require(key not in slots, 'Duplicate planned slot')
            slots.add(key)
            require(self.get(db, 'recipe', m['recipe_id']) is not None, 'Unknown recipe')
            status = m.get('status', 'planned')
            require(status in ('planned', 'cooked', 'skipped'), 'Invalid plan status')
            if whole_servings:require(number(m.get('servings',1),'servings',1).is_integer(),'Your meal plans use whole servings only; choose 1, 2, or another whole number')
            meals.append({'date': day, 'slot': m['slot'], 'recipe_id': str(m['recipe_id']),
                          'servings': number(m.get('servings', 1), 'servings', 0.001), 'status': status})
            if m.get('recipe_override') is not None:
                require(isinstance(m['recipe_override'],dict),'Meal variation must be a complete recipe')
                meals[-1]['recipe_override']=self.build_recipe(db,m['recipe_override'],str(m['recipe_id']),required=True)
                meals[-1]['variation_id']=self.remember_meal_variation(db,meals[-1])
        plan = {'week': week, 'meals': meals}
        self.put(db, 'plan', week, plan)
        return plan

    @staticmethod
    def week(day):
        d = date.fromisoformat(day)
        return (d - timedelta(days=(d.weekday() + 1) % 7)).isoformat()

    def do_nutrition_preferences(self, db, a):
        require(bool(a) and set(a)<= {'calorie_goal','protein_goal_g','calorie_reserve','tdee','calorie_offset'},'Only nutrition goals and calorie reserve can be changed here')
        self.do_settings(db,a)
        settings=self.get(db,'meta','settings',{})
        return {k:settings.get(k) for k in ('calorie_goal','protein_goal_g','calorie_reserve','tdee','calorie_offset')}

    def do_settings(self, db, a):
        settings = self.get(db, 'meta', 'settings', {})
        allowed = {'unit_system','office_area','home_area','theme','chat_auto_save','tdee','calorie_offset','retailer', 'budget', 'home_windows', 'substitution_policy', 'delivery_notes', 'shopping_day', 'timezone', 'dietary_restrictions', 'display_name', 'calorie_goal', 'protein_goal_g', 'sleep_goal_hours', 'calorie_reserve', 'whole_serving_plans'}
        require(set(a) <= allowed, 'Unsupported setting')
        for key in ('office_area','home_area'):
            if key in a:
                require(isinstance(a[key],str) and len(a[key])<=300,'Location must be an area or nearby intersection, up to 300 characters')
                a[key]=a[key].strip()
        if 'unit_system' in a:require(a['unit_system'] in ('imperial','metric'),'Invalid unit system')
        if 'theme' in a:require(a['theme'] in ('sunday','evil-winter'),'Invalid theme')
        if 'chat_auto_save' in a:require(isinstance(a['chat_auto_save'],bool),'Automatic saving must be true or false')
        for goal in ('calorie_goal','protein_goal_g','sleep_goal_hours'):
            if goal in a and a[goal] is not None:
                a[goal]=number(a[goal],goal,0.1)
                if goal=='sleep_goal_hours': require(a[goal]<=24,'Sleep goal must be at most 24 hours')
        if 'whole_serving_plans' in a:require(isinstance(a['whole_serving_plans'],bool),'Whole-serving preference must be true or false')
        if 'calorie_reserve' in a and a['calorie_reserve'] is not None:
            a['calorie_reserve']=number(a['calorie_reserve'],'calorie reserve',0)
        if 'tdee' in a and a['tdee'] is not None:a['tdee']=number(a['tdee'],'TDEE',0.1)
        if 'calorie_offset' in a and a['calorie_offset'] is not None:a['calorie_offset']=number(a['calorie_offset'],'Calorie offset',-100000)
        merged={**settings,**a}
        if 'tdee' in a or 'calorie_offset' in a:
            require((merged.get('tdee') is None)==(merged.get('calorie_offset') is None),'Enter both TDEE and calorie offset')
            target=None if merged.get('tdee') is None else number(merged['tdee']+merged['calorie_offset'],'Daily calorie target',0.1)
            require('calorie_goal' not in a or a['calorie_goal']==target,'Calorie target must equal TDEE plus offset')
            a['calorie_goal']=target;merged['calorie_goal']=target
        elif 'calorie_goal' in a and settings.get('tdee') is not None:
            require(a['calorie_goal'] is not None,'Clear TDEE and offset together to clear this target')
            a['calorie_offset']=a['calorie_goal']-settings['tdee'];merged['calorie_offset']=a['calorie_offset']
        if merged.get('calorie_goal') is not None and merged.get('calorie_reserve') is not None:
            require(merged['calorie_reserve']<merged['calorie_goal'],'Calorie reserve must be smaller than the daily calorie goal')
        if 'timezone' in a:
            try: ZoneInfo(a['timezone'])
            except (ZoneInfoNotFoundError,ValueError,TypeError): raise Invalid('Choose a valid IANA timezone')
        if 'shopping_day' in a:
            require(a['shopping_day'] in ('Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday'),'Invalid shopping day')
        if 'dietary_restrictions' in a:
            require(isinstance(a['dietary_restrictions'],str) and len(a['dietary_restrictions'])<=2000,'Invalid dietary restrictions')
        if 'budget' in a:
            a['budget'] = number(a['budget'], 'budget', 0.01)
        if 'home_windows' in a:
            require(isinstance(a['home_windows'], list), 'home_windows must be an array')
            for w in a['home_windows']:
                require(instant(w['start']) < instant(w['end']), 'Home window start must precede end')
        settings.update(a)
        self.put(db, 'meta', 'settings', settings)
        return settings

    def do_shopping_briefs(self, db, a):
        rows=[self.get(db,'shopping_brief',a['id'])] if a.get('id') else self.all(db,'shopping_brief')
        for brief in rows:
            if not brief:continue
            snap=brief['snapshot'];run=self.get(db,'run',snap['run_id'])
            brief['stale']=not run or run['revision']!=snap['run_revision'] or any(self.get(db,'recipe',r['recipe_id'])!=r for r in snap['recipes'])
        return rows[0] if a.get('id') else rows

    def do_shopping_handoff(self, db, a):
        from handoff import save
        return save(self, db, a)

    def do_runs(self, db, a):
        return self.get(db, 'run', a['run_id']) if a.get('run_id') else sorted(self.all(db, 'run'), key=lambda r:r['updated_at'], reverse=True)

    def do_run_save(self, db, a):
        rid = a['run_id']
        require(isinstance(rid,str) and re.fullmatch(r'[A-Za-z0-9_.:-]{1,200}',rid), 'Invalid run ID')
        old = self.get(db,'run',rid)
        require(a.get('expected_revision',0)==(old['revision'] if old else 0),'Run changed on another device. Refresh and try again.')
        require(not old or old['status']=='planning','A placed order cannot change its meal selection')
        meals=[]
        seen=set()
        for m in a.get('meals',old['meals'] if old else []):
            recipe_id=str(m['recipe_id'])
            require(recipe_id not in seen,'Duplicate recipe in run')
            seen.add(recipe_id)
            require(self.get(db,'recipe',recipe_id) is not None,'Unknown recipe')
            meals.append({'recipe_id':recipe_id,'servings':number(m.get('servings',1),'servings',.25)})
        run={**(old or {}),'run_id':rid,'date':checked_date(a.get('date',old['date'] if old else self.current_day(db))),
             'meals':meals,'step':a.get('step',old.get('step',0) if old else 0),'status':'planning',
             'revision':(old['revision'] if old else 0)+1,'updated_at':datetime.now(TZ).isoformat()}
        require(run['step'] in (0,1,2,3),'Invalid planning step')
        if old and ('meals' in a or 'date' in a):
            run.pop('plan_approved',None)
        self.put(db,'run',rid,run)
        return run

    def do_grocery_plan(self, db, a):
        # A week and its shopping run change together, never touching stock.
        current=self.get(db,'plan',a['week'],{'meals':[]})
        require(a.get('expected_plan')==current,'Weekly plan changed. Ask for a refreshed proposal.')
        preferences=a.get('preferences',{})
        require(isinstance(preferences,dict) and set(preferences)<= {'retailer','budget','home_windows','substitution_policy','delivery_notes'},'Unsupported planning preference')
        if preferences:self.do_settings(db,preferences)
        plan=self.do_plan(db,{'week':a['week'],'meals':a['meals']})
        require(plan['meals'],'Choose at least one meal')
        totals={}
        for meal in plan['meals']:
            if meal['status']=='planned':totals[meal['recipe_id']]=totals.get(meal['recipe_id'],0)+meal['servings']
        require(totals,'Choose at least one planned meal')
        run=self.do_run_save(db,{'run_id':a['run_id'],'expected_revision':a['expected_revision'],
            'date':a.get('date',self.current_day(db)),'step':1,
            'meals':[{'recipe_id':key,'servings':value} for key,value in totals.items()]})
        run['schedule']=plan['meals'];run['week']=plan['week']
        self.put(db,'run',run['run_id'],run)
        return {'plan':plan,'run':run,'shopping':self.do_shopping(db,{'meals':run['meals']}),'checkout_enabled':False}

    def do_run_approve(self, db, a):
        run=self.get(db,'run',a['run_id'])
        require(run and run['status']=='planning' and run['meals'],'Choose meals before approving')
        require(a.get('expected_revision')==run['revision'],'Run changed. Refresh before approving.')
        run.update(plan_approved={'at':datetime.now(TZ).isoformat(),'meals':run['meals'],'date':run['date']},
                   revision=run['revision']+1,updated_at=datetime.now(TZ).isoformat())
        self.put(db,'run',run['run_id'],run)
        return run

    def do_run_order(self, db, a):
        run=self.get(db,'run',a['run_id'])
        require(run and run['status']=='planning','Start a grocery run before recording an order')
        require(a.get('expected_revision')==run['revision'],'Run changed. Refresh and try again.')
        require(run['meals'],'Choose meals first')
        settings=self.get(db,'meta','settings',{})
        start,end=instant(a['window']['start']),instant(a['window']['end'])
        require(datetime.now(TZ)<start<end,'Delivery window must be in the future')
        require(any(instant(w['start'])<=start and end<=instant(w['end']) for w in settings.get('home_windows',[])),
                'Entire delivery window must fit a confirmed time at home')
        require(isinstance(a.get('confirmation'),str) and a['confirmation'].strip(),'Enter the retailer confirmation')
        require(a.get('reviewed_by_user') is True,'Confirm the order was placed at the retailer')
        total=number(a['total'],'order total',.01)
        require('budget' not in settings or total<=settings['budget'],'Order exceeds your saved budget; update it explicitly first')
        retailer=a.get('retailer',settings.get('retailer'))
        require(isinstance(retailer,str) and retailer.strip(),'Choose the retailer')
        run.update(status='ordered',retailer=retailer,total=total,confirmation=a['confirmation'].strip(),
                   window=a['window'],revision=run['revision']+1,received={},updated_at=datetime.now(TZ).isoformat())
        self.put(db,'run',run['run_id'],run)
        return run

    def do_run_receive(self, db, a):
        run=self.get(db,'run',a['run_id'])
        require(run and run['status'] in ('ordered','awaiting_delivery','partially_received'),'Record the retailer order first')
        require(not run.get('stock_applied'),'This order is already in stock; correct pantry counts for missing or substituted items')
        require(a.get('expected_revision')==run['revision'],'Run changed. Refresh and try again.')
        require(a.get('label_checked') is True and (a.get('dietary_suitable') is True or a.get('peanut_suitable') is True),'Check received product and substitution labels first')
        allowed={i['item_id'] for i in self.do_shopping(db,{'meals':run['meals']})['items']}
        require(a.get('lines'),'Enter what actually arrived')
        seen=set()
        for line in a['lines']:
            iid=line['item_id']
            require(iid in allowed and iid not in seen,'Invalid or duplicate received ingredient')
            seen.add(iid)
            item=self.get(db,'inventory',iid)
            cumulative=convert(number(line['total_received_quantity'],'received quantity'),line.get('unit',item['unit']),item['unit'])
            previous=run['received'].get(iid,0)
            require(cumulative>=previous,'Receipt amount cannot be reduced; use a stock correction')
            if cumulative>previous:
                self.change(db,iid,cumulative-previous,run['run_id'],'received grocery run')
                item=self.get(db,'inventory',iid)
                item['location']=line.get('location',item.get('location'))
                self.put(db,'inventory',iid,item)
            run['received'][iid]=cumulative
        run.update(status='received' if a.get('finished') is True else 'partially_received',
                   revision=run['revision']+1,updated_at=datetime.now(TZ).isoformat())
        self.put(db,'run',run['run_id'],run)
        if run.get('order_id'):
            order=self.get(db,'order',run['order_id']);order.update(status=run['status'],receipt_pending=run['status']!='received');self.put(db,'order',order['order_id'],order)
        return run

    def do_pantry_confirm(self, db, a):
        item = self.get(db, 'inventory', a['item_id'])
        if 'expected_inventory' in a:require(item==a['expected_inventory'],'Pantry changed; request an updated proposal')
        require(item is not None, 'Unknown item')
        require(a.get('available') in (True, False), 'available must be a boolean')
        item['pantry_available'] = a['available']
        item['pantry_checked'] = datetime.now(TZ).isoformat()
        self.put(db, 'inventory', a['item_id'], item)
        return item

    def do_product(self, db, a):
        require(self.get(db, 'inventory', a['item_id']) is not None, 'Unknown inventory item')
        item = self.get(db, 'inventory', a['item_id'])
        qty = convert(number(a['pack_quantity'], 'pack_quantity', 0.000001), a['unit'], item['unit'])
        require(a.get('label_checked') is True and (a.get('dietary_suitable') is True or a.get('peanut_suitable') is True),
                'Product requires a current label check and confirmed suitability for the user’s dietary restrictions')
        require(a.get('label_source') and a.get('url') and a.get('retailer'), 'Product needs retailer, URL and label source')
        product = {'product_id': a['product_id'], 'item_id': a['item_id'], 'name': a['name'],
                   'retailer': a['retailer'], 'url': a['url'], 'pack_quantity': qty, 'unit': item['unit'],
                   'price': number(a['price'], 'price'), 'label_source': a['label_source'],
                   'label_checked_at': datetime.now(TZ).isoformat(), 'peanut_suitable': True}
        self.put(db, 'product', a['product_id'], product)
        return product

    def do_shopping(self, db, a):
        meals = a.get('meals')
        if meals is None:
            meals = self.get(db, 'plan', a.get('week', self.week(self.current_day(db))), {'meals': []})['meals']
        needs = {}
        for m in meals:
            if m.get('status', 'planned') != 'planned':
                continue
            recipe = self.get(db, 'recipe', m['recipe_id'])
            require(recipe is not None, 'Unknown recipe')
            servings = number(m.get('servings', 1), 'servings', 0.001)
            for line in recipe['ingredients']:
                if line['optional']:
                    continue
                item = self.get(db, 'inventory', line['item_id'])
                row = needs.setdefault(item['item_id'], {'item_id': item['item_id'], 'name': item['name'],
                        'unit': item['unit'], 'required': 0, 'unmeasured': False})
                if line['quantity'] is None:
                    row['unmeasured'] = True
                else:
                    row['required'] += convert(line['quantity'] * servings / recipe['yield'], line['unit'], item['unit'])
        products = self.all(db, 'product')
        retailer = a.get('retailer', self.get(db, 'meta', 'settings', {}).get('retailer'))
        for iid, row in needs.items():
            item = self.get(db, 'inventory', iid)
            row['on_hand'] = item['quantity']
            row['shortage'] = None if item['quantity'] is None else max(0, row['required'] - item['quantity'])
            row['status'] = ('confirm quantity' if item['quantity'] is None else
                             'confirm unmeasured use' if row['unmeasured'] else
                             'needs product' if row['shortage'] > 0 else 'stocked')
            if (item.get('tracking')=='on_hand' or (row['unmeasured'] and row['required']==0)) and item.get('pantry_available') is True:
                row['status'] = 'stocked'
            elif row['unmeasured'] and row['required'] == 0 and item.get('pantry_available') is False:
                row['status'] = 'buy pantry item'
            candidates = [p for p in products if p['item_id'] == iid and (not retailer or p['retailer'] == retailer)]
            if row['shortage'] is not None and row['shortage'] > 0 and not row['unmeasured'] and candidates:
                p = min(candidates, key=lambda p: math.ceil(row['shortage']/p['pack_quantity']) * p['price'])
                packs = math.ceil(round(row['shortage']/p['pack_quantity'], 10))
                row.update(product=p, packs=packs, cost=round(packs*p['price'], 2), status='ready',
                           expected_remaining=item['quantity'] + packs*p['pack_quantity'] - row['required'])
        return {'items': list(needs.values()), 'retailer': retailer,
                'ready': bool(needs) and all(r['status'] in ('ready', 'stocked') for r in needs.values()),
                'known_subtotal': round(sum(r.get('cost', 0) for r in needs.values()), 2),
                'note': 'Unknown quantities and unmeasured pantry ingredients require confirmation; never assumed zero.'}

    def do_order_draft(self, db, a):
        require(not self.get(db, 'order', a['order_id']), 'Order already exists')
        require(a.get('lines'), 'Order needs product lines')
        lines = []
        retailer = a['retailer']
        seen = set()
        for line in a['lines']:
            pid = line['product_id']
            require(pid not in seen, 'Combine duplicate products into one line')
            seen.add(pid)
            p = self.get(db, 'product', pid)
            require(p is not None and p['retailer'] == retailer, 'Product missing or retailer differs')
            packs = number(line['packs'], 'packs', 1)
            require(packs.is_integer(), 'Retail pack count must be an integer')
            lines.append({'product': p, 'packs': int(packs), 'received_quantity': 0})
        start, end = instant(a['window']['start']), instant(a['window']['end'])
        require(datetime.now(TZ) < start < end, 'Delivery window must be in the future')
        settings = self.get(db, 'meta', 'settings', {})
        require(any(instant(w['start']) <= start and end <= instant(w['end']) for w in settings.get('home_windows', [])),
                'Entire delivery window must fit a confirmed home window')
        subtotal = round(sum(l['packs'] * l['product']['price'] for l in lines), 2)
        require(all(k in a for k in ('fees', 'tax', 'tip')), 'Confirm fees, tax and tip explicitly, including zero')
        charges = {k: number(a[k], k) for k in ('fees', 'tax', 'tip')}
        total = round(subtotal + sum(charges.values()), 2)
        require('budget' not in settings or total <= settings['budget'], 'Order exceeds confirmed budget')
        order = {'order_id': a['order_id'], 'retailer': retailer, 'lines': lines, 'window': a['window'],
                 'subtotal': subtotal, **charges, 'total': total, 'status': 'draft',
                 'checkout_enabled': False, 'delivery_notes': settings.get('delivery_notes', '')}
        self.put(db, 'order', a['order_id'], order)
        return order

    def do_order_placed(self, db, a):
        order = self.get(db, 'order', a['order_id'])
        require(order and order['status'] == 'draft', 'Order must be an existing draft')
        require(a.get('confirmation'), 'Retailer order confirmation is required')
        require(a.get('reviewed_by_user') is True, 'User must review the actual cart before checkout')
        require(number(a['actual_total'], 'actual_total') == order['total'], 'Total changed; prepare a new reviewed draft')
        order.update(status='placed', confirmation=a['confirmation'])
        self.put(db, 'order', a['order_id'], order)
        return order

    def do_receive(self, db, a):
        order = self.get(db, 'order', a['order_id'])
        require(order and order['status'] in ('placed', 'partially_received'), 'Order must be placed before receipt')
        require(a.get('lines'), 'List only products actually received')
        seen = set()
        for received in a['lines']:
            pid = received['product_id']
            require(pid not in seen, 'Duplicate receipt product')
            seen.add(pid)
            line = next((l for l in order['lines'] if l['product']['product_id'] == pid), None)
            require(line is not None, 'Substitution requires a new checked product and separate purchase event')
            p = line['product']
            cumulative = convert(number(received['total_received_quantity'], 'received quantity'), received.get('unit', p['unit']), p['unit'])
            require(line['received_quantity'] <= cumulative <= line['packs']*p['pack_quantity'], 'Invalid cumulative receipt quantity')
            delta = cumulative - line['received_quantity']
            if delta:
                self.change(db, p['item_id'], delta, a['order_id'], 'delivery')
                item = self.get(db, 'inventory', p['item_id'])
                item['location'] = received.get('location', item.get('location'))
                self.put(db, 'inventory', p['item_id'], item)
            line['received_quantity'] = cumulative
        order['status'] = 'received' if all(l['received_quantity'] == l['packs']*l['product']['pack_quantity'] for l in order['lines']) else 'partially_received'
        self.put(db, 'order', a['order_id'], order)
        return order

    def do_orders(self, db, a):
        return self.get(db, 'order', a['order_id']) if a.get('order_id') else self.all(db, 'order')

    def do_daily(self, db, a):
        if a.get('date'):
            row = db.execute('SELECT * FROM daily_metrics WHERE day=?', (checked_date(a['date']),)).fetchone()
            return dict(row) if row else None
        return [dict(r) for r in db.execute('SELECT * FROM daily_metrics ORDER BY day')]

    def do_food_log(self, db, a):
        require(set(a)<= {'event_id','date','description','quantity_text','calories','protein_g','notes','replaces_planned_slot'},'Unsupported food field; use nutrition_edit with id for an existing entry')
        day=checked_date(a.get('date',self.current_day(db)))
        require(isinstance(a.get('description'),str) and a['description'].strip(),'Food description required')
        replacement=a.get('replaces_planned_slot')
        if replacement:
            require(isinstance(replacement,dict) and set(replacement)=={'slot','recipe_id'},'Identify the planned slot and recipe being replaced')
            week=self.week(day);plan=self.get(db,'plan',week,{'meals':[]})
            matched=[m for m in plan['meals'] if m['date']==day and m['slot']==replacement['slot']]
            require(len(matched)==1 and matched[0]['status'] in ('planned','skipped') and matched[0]['recipe_id']==str(replacement['recipe_id']),'Planned meal changed; refresh before replacing it')
            matched[0]['status']='skipped'
            self.put(db,'plan',week,plan)
        eid=a['event_id'];require(isinstance(eid,str) and re.fullmatch(r'[A-Za-z0-9_.:-]{1,200}',eid),'Invalid event ID')
        require(not db.execute('SELECT 1 FROM nutrition_entries WHERE event_id=?',(eid,)).fetchone(),'Food already logged')
        calories=number(a['calories'],'calories');protein=number(a['protein_g'],'protein')
        db.execute('INSERT INTO nutrition_entries(id,day,description,quantity_text,calories,protein_g,notes,event_id,origin) VALUES(?,?,?,?,?,?,?,?,?)',
                   (eid,day,a['description'],a.get('quantity_text'),calories,protein,a.get('notes'),eid,'app'))
        db.execute('INSERT OR IGNORE INTO daily_metrics(day) VALUES(?)',(day,))
        db.execute('UPDATE daily_metrics SET calories=COALESCE(calories,0)+?,protein_g=COALESCE(protein_g,0)+? WHERE day=?',(calories,protein,day))
        return {'event_id':eid,'date':day,'calories':calories,'protein_g':protein,'description':a['description']}

    def do_nutrition_edit(self, db, a):
        require(set(a)<= {'id','expected_entry','calories','protein_g','description','quantity_text','notes','remove'},'Unsupported nutrition correction field')
        row=db.execute('SELECT * FROM nutrition_entries WHERE id=?',(a.get('id'),)).fetchone()
        require(row is not None,'Choose an existing nutrition entry')
        old=dict(row)
        require(a.get('expected_entry')==old,'Nutrition entry changed; refresh before correcting')
        event=self.get(db,'event',old.get('event_id')) if old.get('event_id') else None
        remove=a.get('remove',False)
        require(isinstance(remove,bool),'Remove must be true or false')
        require(not remove or not event,'Use meal correction to undo a cooked meal; removing nutrition alone cannot reverse stock')
        require(remove or bool(set(a)&{'calories','protein_g','description','quantity_text','notes'}),'Provide a correction')
        calories=0 if remove else number(a.get('calories',old['calories']),'calories')
        protein=0 if remove else number(a.get('protein_g',old['protein_g']),'protein')
        daily=self.do_daily(db,{'date':old['day']}) or {}
        totals=((daily.get('calories') or 0)+calories-(old['calories'] or 0),(daily.get('protein_g') or 0)+protein-(old['protein_g'] or 0))
        require(min(totals)>=-1e-7,'Correction would make daily totals negative')
        db.execute('UPDATE daily_metrics SET calories=?,protein_g=? WHERE day=?',(*totals,old['day']))
        if remove:
            db.execute('DELETE FROM nutrition_entries WHERE id=?',(old['id'],))
        else:
            revision=(old.get('revision') or 1)+1
            description=a.get('description',old['description'])
            require(isinstance(description,str) and description.strip(),'Food description required')
            db.execute('UPDATE nutrition_entries SET calories=?,protein_g=?,description=?,quantity_text=?,notes=?,revision=? WHERE id=?',(calories,protein,description,a.get('quantity_text',old['quantity_text']),a.get('notes',old['notes']),revision,old['id']))
            if event:
                require(event['eaten']>0,'Cannot assign nutrition to a meal with no intake')
                event.update(calories=calories,protein=protein,revision=event['revision']+1,nutrition_override={'calories':calories/event['eaten'],'protein':protein/event['eaten']})
                event['daily_totals']={'calories':totals[0],'protein_g':totals[1],'semantics':'reported cumulative; completeness unknown'}
                self.put(db,'event',event['event_id'],event)
        self.put(db,'nutrition_correction',secrets.token_hex(16),{'before':old,'changes':{k:v for k,v in a.items() if k!='expected_entry'}})
        return {'id':old['id'],'date':old['day'],'removed':remove,'calories':calories,'protein_g':protein,'daily_totals':{'calories':totals[0],'protein_g':totals[1]}}

    def do_health_log(self, db, a):
        a=dict(a);expected=a.pop('expected_daily',None)
        day=checked_date(a.get('date',self.current_day(db)))
        fields={'weight_lb','sleep_hours','energy','notes'}
        require(set(a)<=(fields|{'date'}) and bool(set(a)&fields),'Choose weight, sleep, energy or notes')
        current=self.do_daily(db,{'date':day})
        if expected is not None:
            require(all((current or {}).get(k)==expected.get(k) for k in fields if k in a),'Daily measurements changed; refresh the proposal')
        if a.get('sleep_hours') is not None:require(number(a['sleep_hours'],'sleep')<=24,'Sleep must be 0–24 hours')
        if a.get('weight_lb') is not None:require(number(a['weight_lb'],'weight')>0,'Weight must be positive')
        return self.do_daily_update(db,{**a,'date':day})

    def do_profile_update(self, db, a):
        a=dict(a);expected=a.pop('expected_settings',None)
        if expected is not None:require(self.get(db,'meta','settings',{})==expected,'Settings changed; refresh the proposal')
        return self.do_settings(db,a)

    def do_scan_save(self, db, a):
        a=dict(a);sid=a.pop('id');expected=a.pop('expected_scan',None)
        if 'bodyspec_import_id' in a:
            from bodyspec import save_import
            return save_import(self, db, a['bodyspec_import_id'], sid)
        current=db.execute('SELECT * FROM body_scans WHERE id=?',(sid,)).fetchone()
        if (current and expected is None and isinstance(sid, str) and sid.startswith('bodyspec:')
                and a.get('report_reference') == current['report_reference'] == 'BodySpec ' + sid.removeprefix('bodyspec:')):
            return dict(current)
        require((dict(current) if current else None)==expected,'Scan changed; refresh the proposal')
        numeric={'total_mass_lb','body_fat_fraction','fat_mass_lb','lean_mass_lb','bone_mass_lb','visceral_fat_lb','visceral_volume_cm3','bmd_g_cm2','creatine_g_day'}
        text={'time_text','location','creatine_changes','food_hydration','recent_exercise','notes','report_reference'}
        require(set(a)<=numeric|text|{'day'},'Unknown scan field')
        row=dict(current) if current else {'id':sid}
        row.update(a);row['day']=checked_date(row.get('day'))
        for k in numeric:
            if row.get(k) is not None:row[k]=number(row[k],k)
        require(row.get('body_fat_fraction') is None or row['body_fat_fraction']<=1,'Body fat must be a fraction between 0 and 1')
        cols=list(row)
        db.execute('INSERT OR REPLACE INTO body_scans ('+','.join(cols)+') VALUES ('+','.join('?' for _ in cols)+')',[row[k] for k in cols])
        return row

    def do_daily_update(self, db, a):
        day = checked_date(a.get('date', self.current_day(db)))
        allowed = {'weight_lb', 'calories', 'protein_g', 'sleep_hours', 'energy', 'workout_code', 'notes'}
        require(set(a) <= allowed | {'date'}, 'Unknown daily field')
        db.execute('INSERT OR IGNORE INTO daily_metrics(day) VALUES(?)', (day,))
        for field, value in a.items():
            if field == 'date':
                continue
            if field not in ('workout_code','notes') and value is not None:
                value = number(value, field)
                if field == 'energy': require(value in (1,2,3,4), 'Energy must be 1–4')
            if field == 'workout_code': require(value in (None,'','A','B','C','D'), 'Workout code must be A–D')
            db.execute('UPDATE daily_metrics SET '+field+'=? WHERE day=?', (value, day))
        return self.do_daily(db, {'date':day})

    def do_nutrition(self, db, a):
        if a.get('date'):
            return [dict(r) for r in db.execute('SELECT * FROM nutrition_entries WHERE day=? ORDER BY id', (checked_date(a['date']),))]
        return [dict(r) for r in db.execute('SELECT * FROM nutrition_entries ORDER BY day,id')]

    def do_goals(self,db,a):
        from goals import listing
        return listing(self,db,a)

    def do_goal_save(self,db,a):
        from goals import save
        return save(self,db,a)

    def do_movements(self,db,a):
        from movements import listing
        return listing(self,db,a)

    def do_movement_save(self,db,a):
        from movements import save
        return save(self,db,a)

    def do_training(self,db,a):
        from training import routine_values,library,last_performed_sets
        from programs import overview,start_context
        runs=sorted(self.all(db,'training_run'),key=lambda r:(r['date'],r['finished_at']))
        latest={r['routine_id']:r for r in runs if r.get('routine_id')}
        routines=self.all(db,'routine')
        previous={r['id']:last_performed_sets(self,db,latest[r['id']],r['sets']) for r in routines if r['id'] in latest}
        return {'previous_sets':previous,'routines':[routine_values(self,db,r,previous.get(r['id'],[]),latest.get(r['id'])) for r in routines],'active':self.get(db,'active_workout','current'),'offline_contexts':{r['id']:start_context(self,db,r['id']) for r in self.all(db,'routine')},'library':library(self,db),**overview(self,db)}

    def do_program_save(self,db,a):
        from programs import save
        return save(self,db,a)

    def do_program_activate(self,db,a):
        from programs import activate
        return activate(self,db,a)

    def do_program_delete(self,db,a):
        from programs import delete
        return delete(self,db,a)

    def do_program_rest(self,db,a):
        from programs import rest
        return rest(self,db,a)

    def do_training_library(self,db,a):
        from training import library_save
        return library_save(self,db,a)

    def do_routine_save(self,db,a):
        from training import routine_save
        return routine_save(self,db,a)

    def do_routine_delete(self,db,a):
        from training import routine_delete
        return routine_delete(self,db,a)

    def do_training_session(self,db,a):
        from training import session
        return session(self,db,a)

    def do_workout_save(self,db,a):
        from workouts import save
        return save(self,db,a)

    def do_workout_preferences(self,db,a):
        from workouts import preferences
        return preferences(self,db,a)

    def do_workouts(self, db, a):
        from workouts import set_record,restore_set_slots
        if a.get('session_id'):
            row = db.execute('SELECT * FROM workout_sessions WHERE id=? OR original_id=?', (a['session_id'],a['session_id'])).fetchone()
            if not row: return None
            result={**dict(row),**self.get(db,'workout_meta',row['id'],{'revision':1}),'sets':[set_record(r) for r in db.execute('SELECT * FROM training_sets WHERE session_id=? ORDER BY rowid', (row['id'],))]}
            return restore_set_slots(result,self.get(db,'training_run',row['id']),result['revision'])
        sessions = [dict(r) for r in db.execute('SELECT * FROM workout_sessions ORDER BY day')]
        grouped = {}
        for r in db.execute('SELECT * FROM training_sets ORDER BY rowid'):
            grouped.setdefault(r['session_id'], []).append(set_record(r))
        runs={r['id']:r for r in self.all(db,'training_run')}
        revisions={r['id']:r.get('revision',1) for r in self.all(db,'workout_meta')}
        for session in sessions:
            session['sets'] = grouped.get(session['id'], [])
            restore_set_slots(session,runs.get(session['id']),revisions.get(session['id'],1))
        return sessions

    def do_scans(self, db, a):
        display = a.get('for_display')
        if not (a.get('include_source') or display):
            return [dict(r) for r in db.execute('SELECT * FROM body_scans ORDER BY day')]
        from bodyspec import SCAN_SOURCE, report_measurements
        ids = a.get('ids')
        require(ids is None or isinstance(ids, list) and all(isinstance(i, str) for i in ids),
                'Choose saved scan IDs')
        query = 'SELECT s.*, d.body FROM body_scans s LEFT JOIN documents d ON d.kind=? AND d.id=s.id'
        params = [SCAN_SOURCE]
        if ids is not None:
            query += ' WHERE s.id IN (' + ','.join('?' for _ in ids) + ')'
            params += ids
        scans = []
        for saved in db.execute(query + ' ORDER BY s.day,s.id', params):
            row = dict(saved)
            body = row.pop('body')
            source = json.loads(body) if body else None
            if display and source:
                # Keep document pages out of the app-wide state and its offline snapshot.
                reports = [{'attachment_id': r['attachment_id'], 'page_count': len(r.get('pages', []))}
                           for r in source.get('reports', []) if r.get('type') == 'original_pdf' and r.get('attachment_id')]
                row['dxa'] = {'mcp': source.get('mcp', {}), 'api': source.get('api', {}), 'reports': reports,
                              'report_measurements': report_measurements(source.get('reports', []), row['day'])}
            elif not display:
                row['source'] = source
            scans.append(row)
        return scans

    def do_endurance(self, db, a):
        from endurance import overview
        return overview(self, db, a)

    def do_endurance_start(self, db, a):
        from endurance import start
        return start(self, db, a)

    def do_endurance_beginner(self, db, a):
        from endurance import beginner
        return beginner(self, db, a)

    def do_endurance_plan_save(self, db, a):
        from endurance import plan_save
        return plan_save(self, db, a)

    def do_endurance_plan_delete(self, db, a):
        from endurance import plan_delete
        return plan_delete(self, db, a)

    def do_endurance_activate(self, db, a):
        from endurance import activate
        return activate(self, db, a)

    def do_endurance_adjust(self, db, a):
        from endurance import adjust
        return adjust(self, db, a)

    def do_endurance_feedback(self, db, a):
        from endurance import feedback
        return feedback(self, db, a)

    def do_endurance_run_save(self, db, a):
        from endurance import run_save
        return run_save(self, db, a)

    def do_endurance_run_review(self, db, a):
        from endurance import run_review
        return run_review(self, db, a)

    def do_endurance_preview(self, db, a):
        from endurance import preview
        return preview(self, db, a)

    def do_predictions(self, db, a):
        return {'settings':[dict(r) for r in db.execute('SELECT * FROM prediction_settings')],
                'imported_snapshots':[dict(r) for r in db.execute('SELECT * FROM prediction_records')],
                'status':'Original formulas and cached values preserved. Live app prediction calculations are not implemented.'}

    def do_history(self, db, a):
        return {'imports':[json.loads(r[0]) for r in db.execute('SELECT manifest FROM import_runs')],
                'source_tabs':[dict(r) for r in db.execute('SELECT id,workbook_id,title,content_cells,formula_cells,sha256 FROM source_tabs')],
                'reference_notes':[dict(r) for r in db.execute('SELECT * FROM reference_notes')],
                'grocery_events':[dict(r) for r in db.execute('SELECT * FROM historical_grocery_events')],
                'stock_changes':[dict(r) for r in db.execute('SELECT * FROM historical_stock_changes')]}

    def do_source(self, db, a):
        row = db.execute('SELECT snapshot_json FROM source_tabs WHERE id=?',(a['tab_id'],)).fetchone()
        require(row is not None, 'Unknown archived tab; obtain IDs from history')
        start,end = a.get('start_row',1),a.get('end_row',20)
        require(isinstance(start,int) and isinstance(end,int) and 1<=start<=end and end-start<100,
                'Read at most 100 archived rows at a time')
        snapshot=json.loads(row[0])
        blocks=snapshot['sheets'][0].get('data',[])
        return {'sheet':snapshot['sheets'][0]['properties'],'rows':[
            {'row':i,'cells':r.get('values',[])} for b in blocks
            for i,r in enumerate(b.get('rowData',[]),b.get('startRow',0)+1) if start<=i<=end]}

    def do_export(self, db, a):
        return {'body_scans': self.do_scans(db, {'include_source': True}),
                'nutrition_target_plans': self.all(db,'nutrition_target_plan'), 'books': self.source_books if self.get(db,'meta','history_import') else {}, 'inventory': self.all(db, 'inventory'), 'events': self.all(db, 'event'),
                'stock_changes': [dict(r) for r in db.execute('SELECT * FROM changes ORDER BY id')],
                'plans': self.all(db, 'plan'), 'orders': self.all(db, 'order'),
                'nutrition_entries': [dict(r) for r in db.execute('SELECT * FROM nutrition_entries ORDER BY day,id')]}


READ_ACTIONS = {'nutrition_targets','endurance_preview','endurance','movements','meal_variations','goals','day_plan','training','plan_assessments', 'shopping_briefs', 'status', 'recipes', 'inventory', 'events', 'shopping', 'orders', 'export', 'daily', 'nutrition', 'workouts', 'scans', 'predictions', 'history', 'source', 'runs'}
ACTIONS = READ_ACTIONS | BASE_GROUPED_ACTIONS | {'endurance_beginner','endurance_run_review','endurance_start','endurance_plan_save','endurance_plan_delete','endurance_activate','endurance_adjust','endurance_feedback','endurance_run_save','program_save','program_activate','program_delete','program_rest','routine_delete','training_library','movement_save','training_session','batch_update','shopping_handoff','catalogue_import','plan','settings',
                          'product', 'order_draft', 'order_placed', 'receive', 'pantry_confirm', 'daily_update', 'run_save', 'run_order', 'run_receive', 'run_approve', 'recipe_save', 'food_log', 'grocery_plan'}


def serve(store, host, port, token):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass  # Never log authorization headers or meal payloads.

        def send_json(self, code, value):
            data = canonical(value).encode()
            self.send_response(code)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path == '/health':
                self.send_json(200, {'ok': True})
            else:
                self.send_json(404, {'error': 'not found'})

        def do_POST(self):
            if not secrets.compare_digest(self.headers.get('Authorization', ''), 'Bearer ' + token):
                return self.send_json(401, {'error': 'unauthorized'})
            if self.path != '/action':
                return self.send_json(404, {'error': 'not found'})
            try:
                length = int(self.headers.get('Content-Length', '0'))
                require(0 < length <= 2_000_000, 'Invalid request size')
                self.connection.settimeout(10)
                request = json.loads(self.rfile.read(length))
                self.send_json(200, {'result': store.dispatch(request['action'], request.get('args', {}))})
            except (Invalid, KeyError, TypeError, ValueError) as e:
                self.send_json(400, {'error': str(e)})
            except Exception:
                self.send_json(500, {'error': 'Internal error; read current state before retrying'})
    ThreadingHTTPServer((host, port), Handler).serve_forever()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--db', default=os.getenv('GROCERY_DB', str(ROOT / 'runtime' / 'health.sqlite')))
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('call', help='Read one action JSON object from stdin')
    init = sub.add_parser('import-catalogue')
    init.add_argument('--file', default=str(ROOT / 'data' / 'catalogue.json'))
    server = sub.add_parser('serve')
    server.add_argument('--host', default='127.0.0.1')
    server.add_argument('--port', default=8766, type=int)
    args = parser.parse_args()
    os.umask(0o077)
    store = Store(args.db)
    try:
        if args.command == 'serve':
            token = os.environ.get('GROCERY_TOKEN', '')
            require(len(token) >= 32, 'Set a strong GROCERY_TOKEN (32+ characters)')
            serve(store, args.host, args.port, token)
        elif args.command == 'import-catalogue':
            source = json.loads(Path(args.file).read_text())
            digest = hashlib.sha256(canonical(source).encode()).hexdigest()
            print(canonical(store.dispatch('catalogue_import', {'request_id': 'catalogue:' + digest, 'catalogue': source})))
        else:
            req = json.load(sys.stdin)
            print(canonical({'result': store.dispatch(req['action'], req.get('args', {}))}))
    except (Invalid, KeyError, TypeError, ValueError) as e:
        print(canonical({'error': str(e)}))
        sys.exit(1)


if __name__ == '__main__':
    main()
