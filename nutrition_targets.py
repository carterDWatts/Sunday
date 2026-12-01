"""Date-specific nutrition plans. The account's ongoing settings remain the baseline."""
from uuid import uuid4

from grocery import checked_date, number, require

KIND = 'nutrition_target_plan'
METRICS = {'calorie_goal', 'protein_goal_g'}


def unified_day(row):
    fields = {key: row[key] for key in METRICS if key in row}
    if 'food_budget_cal' in row:
        fields.setdefault('calorie_goal', row['food_budget_cal'])
    return {'date': row['date'], **fields}


def daily_plan(plan):
    # Resolve legacy records without rewriting them. A shared amount is included
    # in the dated totals exactly once, including when dates span multiple weeks.
    prior = plan.get('shared_allowance') or {}
    dates = prior.get('dates', [])
    rows = [unified_day(row) for row in plan['days']]
    for row in rows:
        if row['date'] in dates:
            row['calorie_goal'] = row.get('calorie_goal', 0) + prior['calories'] / len(dates)
    return {'id': plan['id'], 'revision': plan['revision'], 'days': rows}


def listing(store, db):
    plans = sorted((daily_plan(p) for p in store.all(db, KIND)), key=lambda p: p['days'][0]['date'])
    days = {}
    for plan in plans:
        for row in plan['days']:
            fields = {key: row[key] for key in METRICS if key in row}
            days[row['date']] = {**fields, 'plan_id': plan['id']}
    return {'plans': plans, 'days': days}


def save(store, db, args):
    require(set(args) <= {'id', 'expected_revision', 'days', 'shared_allowance', 'remove'}, 'Unknown target plan field')
    plan_id = args.get('id') or str(uuid4())
    require(isinstance(plan_id, str) and 0 < len(plan_id) <= 180, 'Invalid target plan ID')
    old = store.get(db, KIND, plan_id)
    revision = old['revision'] if old else 0
    require(args.get('expected_revision', 0) == revision, 'Targets changed. Reopen the plan.')
    if args.get('remove') is True:
        require(old and 'days' not in args and 'shared_allowance' not in args, 'Choose the target plan to remove')
        db.execute('DELETE FROM documents WHERE kind=? AND id=?', (KIND, plan_id))
        return {'id': plan_id, 'removed': True}
    rows = args.get('days')
    require(isinstance(rows, list) and 1 <= len(rows) <= 366, 'Choose 1–366 dates')
    days = {}
    for row in rows:
        require(isinstance(row, dict) and set(row) <= METRICS | {'date','food_budget_cal'} and 'date' in row, 'Choose a dated calorie or protein target')
        row = unified_day(row)
        day = checked_date(row['date'])
        require(day not in days, 'Each date needs one target entry')
        days[day] = {'date': day, **{key: number(row[key], key, 0.1) for key in METRICS if key in row}}
    for other in store.all(db, KIND):
        if other['id'] != plan_id:
            require(not any(r['date'] in days for r in other['days']), 'A target plan already covers this date. Edit that plan.')
    result = {'id': plan_id, 'revision': revision + 1, 'days': [days[d] for d in sorted(days)]}
    allowance = args.get('shared_allowance')
    shared_dates = []
    if allowance is not None:
        require(isinstance(allowance, dict) and {'dates', 'calories'} <= set(allowance) <= {'dates','calories','label'}, 'Include the dates and total shared calories')
        dates = allowance['dates']
        require(isinstance(dates, list) and len(dates) >= 2, 'Choose at least two dates for a shared allowance')
        shared_dates = [checked_date(d) for d in dates]
        require(len(set(shared_dates)) == len(shared_dates) and all(d in days for d in shared_dates), 'Include each shared date once in the plan')
        result['shared_allowance'] = {'dates': sorted(shared_dates), 'calories': number(allowance['calories'], 'Shared calories', 0.1)}
    require(all(METRICS.intersection(row) or date in shared_dates for date,row in days.items()), 'Choose a calorie or protein target for each date')
    result = daily_plan(result)
    store.put(db, KIND, plan_id, result)
    return result
