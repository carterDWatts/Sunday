"""Date-specific nutrition plans. The account's ongoing settings remain the baseline."""
from uuid import uuid4

from grocery import checked_date, number, require

KIND = 'nutrition_target_plan'
METRICS = {'calorie_goal', 'protein_goal_g', 'food_budget_cal'}


def listing(store, db):
    plans = sorted(store.all(db, KIND), key=lambda p: p['days'][0]['date'])
    days = {}
    for plan in plans:
        allowance = plan.get('shared_allowance')
        for row in plan['days']:
            day = row['date']
            fields = {key: row[key] for key in METRICS if key in row}
            if 'food_budget_cal' in row:
                fields.setdefault('calorie_goal', None)
            days[day] = dict(fields, plan_id=plan['id'])
            if allowance and day in allowance['dates']:
                days[day]['shared_allowance'] = allowance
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
        require(isinstance(row, dict) and set(row) <= METRICS | {'date'} and METRICS.intersection(row), 'Choose a calorie, food or protein target')
        day = checked_date(row.get('date'))
        require(day not in days, 'Each date needs one target entry')
        days[day] = {'date': day, **{key: number(row[key], key, 0.1) for key in METRICS if key in row}}
        if 'food_budget_cal' in row and 'calorie_goal' in row:
            require(days[day]['food_budget_cal'] <= days[day]['calorie_goal'], 'Food budget exceeds the total calorie target')
    for other in store.all(db, KIND):
        if other['id'] != plan_id:
            require(not any(r['date'] in days for r in other['days']), 'A target plan already covers this date. Edit that plan.')
    result = {'id': plan_id, 'revision': revision + 1, 'days': [days[d] for d in sorted(days)]}
    allowance = args.get('shared_allowance')
    if allowance is not None:
        require(isinstance(allowance, dict) and set(allowance) == {'dates', 'calories', 'label'}, 'Include allowance dates, calories and a label')
        dates = allowance['dates']
        require(isinstance(dates, list) and len(dates) >= 2, 'Choose at least two dates for a shared allowance')
        dates = [checked_date(d) for d in dates]
        require(len(set(dates)) == len(dates) and all(d in days and 'food_budget_cal' in days[d] and 'calorie_goal' not in days[d] for d in dates), 'Use food budgets on shared dates and leave the calorie split open')
        label = allowance['label']
        require(isinstance(label, str) and 0 < len(label.strip()) <= 80, 'Name the shared allowance')
        result['shared_allowance'] = {'dates': sorted(dates), 'calories': number(allowance['calories'], 'Shared calories', 0.1), 'label': label.strip()}
    store.put(db, KIND, plan_id, result)
    return result
