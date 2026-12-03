"""Date-specific nutrition plans. The account's ongoing settings remain the baseline."""
from datetime import date, timedelta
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


def week_dates(start):
    first = date.fromisoformat(start)
    require(first <= date.max - timedelta(days=6), 'Choose a valid budget week')
    return [(first + timedelta(days=i)).isoformat() for i in range(7)]


def rolling_days(store, db, plan, fixed, today):
    rule = plan['rolling']
    dates = week_dates(rule['week_start'])
    priority = rule.get('priority_date')
    total = plan['weekly_calories']
    logged = {r['day']: r['calories'] for r in db.execute(
        'SELECT day, calories FROM daily_metrics WHERE day BETWEEN ? AND ? AND calories IS NOT NULL',
        (dates[0], dates[-1]))}
    base = {}
    for day in dates:
        goal = fixed.get(day, {}).get('calorie_goal', total / 7) if priority else total / 7
        if 'daily_calories' in rule and day >= rule.get('from_date', dates[0]):
            goal = rule['daily_calories']
        base[day] = goal
    if priority:
        base[priority] = total - sum(base[d] for d in dates if d != priority)

    remaining = total
    resolved = {}
    for i, day in enumerate(dates):
        future = dates[i+1:]
        if priority and day < priority:
            target = base[day]
        elif day == priority:
            target = remaining - sum(base[d] for d in future)
        elif priority:
            # After the priority date its actual variance rolls over the remaining days.
            target = base[day] + (remaining - sum(base[d] for d in dates[i:])) / (7-i)
        else:
            target = remaining / (7-i)
        goal = max(0, target)
        closed = day < today or day == today == plan.get('finished_date')
        used = logged.get(day) if closed else None
        resolved[day] = {**fixed.get(day, {}), 'calorie_goal': goal, 'rolling_plan_id': plan['id'],
                         'base_calorie_goal': base[day], 'carry_calories': goal - max(0, base[day])}
        remaining -= goal if used is None else used
    return resolved


def listing(store, db):
    fixed, rolling, days = [], [], {}
    for plan in store.all(db, KIND):
        if 'rolling' in plan:
            rolling.append(plan)
            continue
        plan = daily_plan(plan)
        fixed.append(plan)
        for row in plan['days']:
            fields = {key: row[key] for key in METRICS if key in row}
            days[row['date']] = {**fields, 'plan_id': plan['id']}
    today = store.current_day(db)
    for plan in rolling:
        days.update(rolling_days(store, db, plan, days, today))
    plans = sorted(fixed + rolling, key=lambda p: p['rolling']['week_start'] if 'rolling' in p else p['days'][0]['date'])
    return {'plans': plans, 'days': days}


def save_rolling(store, db, args, old, plan_id, revision):
    require(not old or 'rolling' in old, 'Create a weekly budget separately from fixed targets')
    require(not {'days', 'shared_allowance'}.intersection(args), 'Use fixed dates and rolling budgets separately')
    plan = {**(old or {}), 'id': plan_id, 'revision': revision + 1}
    if 'rolling' in args:
        rule = args['rolling']
        require(isinstance(rule, dict) and set(rule) <= {'week_start', 'daily_offset', 'average_calories',
                'priority_date', 'daily_calories', 'from_date'}, 'Invalid weekly budget')
        start = checked_date(rule.get('week_start'))
        dates = week_dates(start)
        require(not old or start == old['rolling']['week_start'], 'Create a separate budget for a different week')
        require(('daily_offset' in rule) != ('average_calories' in rule), 'Choose one daily average or offset from maintenance')
        saved = {'week_start': start}
        if 'daily_offset' in rule:
            saved['daily_offset'] = number(rule['daily_offset'], 'Daily offset', float('-inf'))
            maintenance = plan.get('maintenance_calories') or store.get(db, 'meta', 'settings', {}).get('tdee')
            require(maintenance and maintenance > 0, 'Set maintenance calories or choose a daily calorie average')
            plan['maintenance_calories'] = maintenance
            average = number(maintenance + saved['daily_offset'], 'Daily average', 0.1)
        else:
            average = saved['average_calories'] = number(rule['average_calories'], 'Daily average', 0.1)
            plan.pop('maintenance_calories', None)
        if rule.get('priority_date') is not None:
            saved['priority_date'] = checked_date(rule['priority_date'])
            require(saved['priority_date'] in dates, 'Choose a priority day within the budget week')
        if 'daily_calories' in rule:
            require('priority_date' in saved, 'Choose a priority day to receive the remaining calories')
            saved['daily_calories'] = number(rule['daily_calories'], 'Daily calorie target', 0.1)
        if 'from_date' in rule:
            saved['from_date'] = checked_date(rule['from_date'])
            require('daily_calories' in saved and saved['from_date'] in dates, 'Choose a start date for the daily target within this week')
        for other in store.all(db, KIND):
            if other['id'] != plan_id and 'rolling' in other:
                require(dates[-1] < other['rolling']['week_start'] or start > week_dates(other['rolling']['week_start'])[-1],
                        'A rolling budget already covers this week. Edit that budget.')
        plan.update(rolling=saved, weekly_calories=average * 7)
    require('rolling' in plan, 'Choose a rolling weekly budget')
    if 'day_status' in args:
        status = args['day_status']
        require(isinstance(status, dict) and set(status) == {'date', 'finished'} and isinstance(status['finished'], bool),
                'Choose whether today’s calorie log is finished')
        day = checked_date(status['date'])
        require(day == store.current_day(db) and day in week_dates(plan['rolling']['week_start']), 'Choose today within the budget week')
        if status['finished']:
            daily = store.do_daily(db, {'date': day}) or {}
            require(daily.get('calories') is not None, 'Log today’s calories first')
            plan['finished_date'] = day
        else:
            plan.pop('finished_date', None)
    store.put(db, KIND, plan_id, plan)
    return plan


def save(store, db, args):
    require(set(args) <= {'id', 'expected_revision', 'days', 'shared_allowance', 'remove', 'rolling', 'day_status'}, 'Unknown target plan field')
    plan_id = args.get('id') or str(uuid4())
    require(isinstance(plan_id, str) and 0 < len(plan_id) <= 180, 'Invalid target plan ID')
    old = store.get(db, KIND, plan_id)
    revision = old['revision'] if old else 0
    require(args.get('expected_revision', 0) == revision, 'Targets changed. Reopen the plan.')
    if args.get('remove') is True:
        require(old and set(args) <= {'id', 'expected_revision', 'remove'}, 'Choose the target plan to remove')
        db.execute('DELETE FROM documents WHERE kind=? AND id=?', (KIND, plan_id))
        return {'id': plan_id, 'removed': True}
    if 'rolling' in args or 'day_status' in args:
        return save_rolling(store, db, args, old, plan_id, revision)
    require(not old or 'rolling' not in old, 'Edit the weekly budget using its rolling rule')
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
        if other['id'] != plan_id and 'rolling' not in other:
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
