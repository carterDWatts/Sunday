"""Version 1 of Sunday's opt-in, account-scoped, read-only Bunny Man feed."""
import sqlite3

import endurance
import programs
from account_workspace import isolated_report, model_sql, restrict_report
from chat_data import select
from grocery import canonical, require
from nutrition_audit import create_reconciliation

# These are a disclosure boundary, independent of Sunday's more privileged in-app
# agent. New tables, fields and nested payloads stay private until reviewed.
TABLES = {
    'daily_metrics': 'day weight_lb calories protein_g sleep_hours energy workout_code',
    'nutrition_entries': 'id day time_text description quantity_text calories protein_g carbs_g fat_g recipe_id',
    'workout_sessions': 'id day activity duration_minutes',
    'training_sets': 'id session_id day exercise set_number set_type weight weight_unit reps duration_seconds distance distance_unit rpe',
    'body_scans': ('id day time_text total_mass_lb body_fat_fraction fat_mass_lb lean_mass_lb '
                   'bone_mass_lb visceral_fat_lb visceral_volume_cm3 bmd_g_cm2'),
}


def fields(names, **nested):
    return {**dict.fromkeys(names.split(), 'scalar'), **nested}


SET = fields('exercise set_type weight weight_unit reps duration_seconds distance distance_unit '
             'rest_seconds rpe superset_id completed', rep_range=fields('min max increment unit'))
PATH = fields('id name', steps=[fields('routine_id')])
MEAL = fields('date slot status recipe_id servings', recipe_override=fields('name calories protein'))
RUN = fields('id date distance_m moving_seconds elapsed_seconds elevation_m average_heartrate source')
PRESCRIPTION = fields('name phase intensity duration_seconds run_seconds distance_m target_seconds',
                      steps=[fields('kind seconds distance_m')],
                      pace_target=fields('seconds_per_m fast_seconds_per_m slow_seconds_per_m'))
SCHEDULE = fields('date workout_index projected', prescription=PRESCRIPTION)
RECORDS = {
    'recipe': fields('recipe_id name yield calories protein time instructions',
                     ingredients=[fields('item_id name quantity unit state optional')]),
    'inventory': fields('item_id name quantity unit state prepared_date last_count'),
    'plan': fields('', meals=[MEAL]),
    'routine': fields('id name', sets=[SET]),
    'training_program': fields('id name mode weekly_target reset_days',
                               steps=[fields('routine_id', paths=[PATH])]),
    'program_completion': fields('date program_id routine_id name index path_id'),
    'goal': fields('id metric target exercise target_reps target_date status created_on',
                   baseline=fields('date value source')),
    'endurance_plan': fields('id name kind goal_type target_distance_m training_stage',
                             weekdays=['scalar'], workouts=[PRESCRIPTION]),
}
GENERATED = {
    'targets': fields('date calorie_goal protein_goal_g base_calorie_goal'),
    'run': RUN,
    'run_schedule': SCHEDULE,
}


def project(value, spec):
    """Include only declared keys, including inside arrays. Never pass through blobs."""
    if spec == 'scalar':
        return value if isinstance(value, (str, int, float)) else None
    if isinstance(spec, list):
        return [project(v, spec[0]) for v in value] if isinstance(value, list) else []
    if isinstance(value, dict):
        return {key: project(value[key], child) for key, child in spec.items() if key in value}
    return None


def today(store, db, day):
    food = store.do_day_plan(db, {'date': day})
    scheduled = programs.overview(store, db)['scheduled_workout']
    cardio = store.do_endurance(db, {})
    active = cardio['active'] or {}
    return {
        'nutrition': {
            **project(food, fields('logged_calories logged_protein_g projected_calories projected_protein_g '
                                   'calorie_goal protein_minimum_g',
                                   logged_food=[fields(TABLES['nutrition_entries'])],
                                   remaining_planned_meals=[fields('slot name servings calories protein_g')])),
            'temporary_targets': bool(food['temporary_targets']),
        },
        'lifting': {
            'scheduled': project(scheduled, fields('program_id program_name mode status name routine_id '
                                                   'start_date next_name reset_date days_remaining period_completed '
                                                   'length weekly_target path_id', paths=[PATH])),
            'in_progress': project(store.get(db, 'active_workout', 'current'), fields('name date routine_id')),
            'completed': [dict(r) for r in db.execute(
                'SELECT id,day,activity,duration_minutes FROM workout_sessions WHERE day=? ORDER BY id', (day,))],
        },
        'cardio': {
            'plan': project(active.get('plan'), fields('id name goal_type target_distance_m')),
            'paused': active.get('paused'), 'complete': active.get('complete'),
            'scheduled': [project(r, SCHEDULE) for r in active.get('schedule', []) if r['date'] == day],
            'completed': [project(r, RUN) for r in cardio['activities'] if r['date'] == day],
        },
    }


def records(store, db, day):
    for kind, spec in RECORDS.items():
        for row in store.all(db, kind):
            yield kind, row
    for date, override in store.do_nutrition_targets(db, {})['days'].items():
        yield 'targets', {**override, 'date': date}
    for row in endurance.activities(store, db, day).values():
        yield 'run', row
    active = store.do_endurance(db, {})['active'] or {}
    for row in active.get('schedule', []):
        yield 'run_schedule', row


def query(store, db, day, sql):
    require(isinstance(sql, str) and 0 < len(sql) <= 12000, 'Supply one SQLite SELECT.')
    with isolated_report() as report:
        report.execute('BEGIN')
        for table, names in TABLES.items():
            # SQL identifiers are constants above. The caller's SQL runs only after
            # the source has been projected into a separate, read-only connection.
            columns = names.split()
            info = {r[1]: r[2] for r in db.execute(f'PRAGMA table_info({table})')}
            ddl = ','.join(f'{c} {info[c]}' for c in columns)
            report.execute(f'CREATE TABLE {table} ({ddl})')
            report.executemany(f'INSERT INTO {table} VALUES ({",".join("?" for _ in columns)})',
                               db.execute(f'SELECT {",".join(columns)} FROM {table}'))
        report.execute('CREATE TABLE records(kind TEXT, body TEXT)')
        specs = RECORDS | GENERATED
        report.executemany('INSERT INTO records VALUES (?,?)',
                           ((k, canonical(project(v, specs[k]))) for k, v in records(store, db, day)))
        create_reconciliation(report, source=db)
        report.commit()
        restrict_report(report)
        report.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 512_000)
        with model_sql(report, set(TABLES) | {'records', 'nutrition_reconciliation'}):
            return select(report, sql, budget=24000, limit=100)


def read(store, body):
    action = body.get('action')
    require(action in ('today', 'schema', 'query'), 'Choose today, schema or query.')
    require(set(body) == ({'action', 'sql'} if action == 'query' else {'action'}), 'Unexpected read options.')
    require(store.read_only, 'Use a read-only account connection.')
    with store.connection() as db:
        db.execute('BEGIN')
        day = store.current_day(db)
        settings = store.get(db, 'meta', 'settings', {})
        if action == 'today':
            data = today(store, db, day)
        elif action == 'schema':
            data = {
                'tables': {**{k: v.split() for k, v in TABLES.items()}, 'records': ['kind', 'body'],
                           'nutrition_reconciliation': 'day daily_calories daily_protein_g item_count item_calories item_protein_g difference_calories difference_protein_g original_difference_calories original_difference_protein_g status'.split()},
                'record_shapes': RECORDS | GENERATED,
                'usage': ('records.body is JSON. targets contains dated overrides. run_schedule includes projections. '
                          'Use daily_metrics for totals, nutrition_entries for detail and nutrition_reconciliation '
                          'to check gaps. Never add both totals. Daily weight and DXA scans are independent.'),
            }
        else:
            data = query(store, db, day, body['sql'])
        result = {'version': 1, 'date': day, 'timezone': settings.get('timezone', 'UTC'),
                  'units': settings.get('unit_system', 'imperial'), 'data': data}
        require(len(canonical(result)) <= 96000, 'Narrow the requested data.')
        return result
