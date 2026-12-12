"""Account-owned workout programs. Scheduling never rewrites workout history."""
from datetime import date, timedelta
from uuid import uuid4
from program_paths import lengths


def state(s, db):
    return s.get(db, 'program_state', 'current', {'revision': 0, 'program_id': None})


def checked_integer(value, minimum, maximum, message):
    from grocery import require
    require(type(value) is int and minimum <= value <= maximum, message)
    return value


def save(s, db, a):
    from grocery import require
    pid = a.get('id') or str(uuid4())
    require(isinstance(pid, str) and 0 < len(pid) <= 150, 'Invalid program ID')
    old = s.get(db, 'training_program', pid)
    require(a.get('expected_revision', 0) == (old or {}).get('revision', 0), 'Program changed. Refresh and try again.')
    name = a.get('name', '')
    require(isinstance(name, str) and 0 < len(name.strip()) <= 100, 'Name your program')
    mode = a.get('mode')
    require(mode in ('cycle', 'weekly', 'flexible'), 'Choose a schedule')
    steps = a.get('steps')
    require(isinstance(steps, list) and 1 <= len(steps) <= 60, 'Add 1–60 days or workouts')
    require(mode != 'weekly' or len(steps) == 7, 'A weekly schedule needs seven days')
    from program_paths import validate, all_steps, choice, steps as path_steps
    clean = validate(s, db, steps, mode)
    require(any(step['routine_id'] for step in all_steps({'steps': clean})), 'Add at least one workout')
    target = a.get('weekly_target') if mode == 'flexible' else None
    if target is not None:
        checked_integer(target, 1, 14, 'Weekly target must be 1–14 workouts')
    reset_days = a.get('reset_days', (old or {}).get('reset_days')) if mode == 'flexible' else None
    if reset_days is not None:
        checked_integer(reset_days, 1, 365, 'Reset period must be 1–365 whole days, or leave it blank')
    notes = a.get('coaching_notes', (old or {}).get('coaching_notes', ''))
    require(isinstance(notes, str) and len(notes) <= 6000, 'Keep coaching notes under 6000 characters')
    result = {'id': pid, 'name': name.strip(), 'mode': mode, 'steps': clean, 'weekly_target': target, 'reset_days': reset_days, 'coaching_notes': notes, 'revision': (old or {}).get('revision', 0) + 1}
    s.put(db, 'training_program', pid, result)
    current = state(s, db)
    if current['program_id'] == pid:
        today = s.current_day(db)
        cursor = flexible_cursor(old, current, today) if old['mode'] == 'flexible' else current['cursor']
        # Retain the current position when editing; do not let an older open workout advance a revised program.
        if old['mode'] != mode:
            current.update(start_date=today, reset_anchor_date=today, start_index=0, cursor=0, reset_period=0, rest_date=None)
        elif old.get('reset_days') != reset_days:
            current.update(start_index=cursor, cursor=cursor, reset_period=period_number(result, current, today))
        elif mode == 'flexible':
            current.update(cursor=cursor, reset_period=period_number(old, current, today))
        if not choice(result):
            current['start_index'] %= len(clean)
            current['cursor'] %= len(clean)
        if old['mode'] != mode or old['steps'] != clean or old.get('reset_days') != reset_days:
            current['progress_epoch'] = str(uuid4())
            current['initial_completed_indices'] = []
            current.update(path_id=None, path_locked=False, sequence_round=0)
            if choice(result): current.update(cursor=0, start_index=0)
        current.update(activation_id=str(uuid4()), revision=current['revision'] + 1)
        s.put(db, 'program_state', 'current', current)
        record_calendar(s, db, result, current)
    return result


def activate(s, db, a):
    from grocery import require, checked_date
    current = state(s, db)
    require(a.get('expected_revision') == current['revision'], 'Active program changed. Refresh and try again.')
    pid = a.get('program_id')
    if pid is None:
        result = {'program_id': None, 'revision': current['revision'] + 1}
    else:
        program = s.get(db, 'training_program', pid)
        require(program is not None, 'Program not found')
        require(a.get('program_revision') == program['revision'], 'Program changed. Refresh and try again.')
        start = checked_date(a.get('start_date', s.current_day(db)))
        from program_paths import choice, steps as path_steps
        path_id = a.get('path_id')
        branch = choice(program)
        require(path_id is None or (branch and any(p['id']==path_id for p in branch['paths'])), 'Choose a valid path')
        rows = path_steps(program, path_id)
        index = checked_integer(a.get('start_index', 0), 0, len(rows) - 1, 'Choose a valid starting position')
        require(not branch or path_id is not None or index <= next(i for i,r in enumerate(rows) if 'paths' in r), 'Choose the path before starting beyond it')
        result = {'program_id': pid, 'activation_id': str(uuid4()), 'start_date': start, 'start_index': index if program['mode'] != 'weekly' else 0,
                  'cursor': index if program['mode'] != 'weekly' else 0, 'reset_period': 0, 'enabled_date': s.current_day(db), 'rest_date': None, 'revision': current['revision'] + 1}
        anchor = checked_date(a.get('reset_anchor_date', start))
        require(not program.get('reset_days') or anchor <= start, 'The first period must begin on or before the program start date')
        result['reset_anchor_date'] = anchor
        result['reset_period'] = period_number(program, result, max(start, s.current_day(db)))
        result.update(path_id=path_id, path_locked=False, sequence_round=0)
        done = a.get('completed_indices', [])
        require(isinstance(done, list) and len(done) <= len(rows) and all(type(i) is int and 0 <= i < len(rows) and 'paths' not in rows[i] for i in done) and len(done) == len(set(done)), 'Choose valid completed workouts')
        require(not done or (program['mode'] == 'flexible' and program.get('reset_days') and start <= s.current_day(db)), 'Already-completed workouts need a current flexible period')
        if branch and path_id is None:
            require(not any(i >= next(j for j,r in enumerate(rows) if 'paths' in r) for i in done), 'Choose the path for completed branch workouts')
        result['path_locked'] = bool(path_id and any(i >= next(j for j,r in enumerate(program['steps']) if 'paths' in r) for i in done))
        result['initial_completed_indices'] = sorted(done)
        result['initial_period'] = result['reset_period']
        result['progress_epoch'] = result['activation_id']
    s.put(db, 'program_state', 'current', result)
    record_calendar(s, db, program if pid is not None else None, result)
    return result


def delete(s, db, a):
    from grocery import require
    program = s.get(db, 'training_program', a.get('id'))
    require(program is not None, 'Program not found')
    require(a.get('expected_revision') == program['revision'], 'Program changed. Refresh and try again.')
    current = state(s, db)
    if current['program_id'] == program['id']:
        activate(s, db, {'program_id': None, 'expected_revision': current['revision']})
    db.execute("DELETE FROM documents WHERE kind='training_program' AND id=?", (program['id'],))
    return {'deleted': program['id']}


def rest(s, db, a):
    from grocery import require
    current = state(s, db)
    require(a.get('expected_revision') == current['revision'], 'Program changed. Refresh and try again.')
    program = s.get(db, 'training_program', current['program_id'])
    require(program and program['mode'] == 'flexible', 'Rest today is available for flexible programs')
    require(type(a.get('rest')) is bool, 'Choose whether today is a rest day')
    current.update(rest_date=s.current_day(db) if a['rest'] else None, revision=current['revision'] + 1)
    s.put(db, 'program_state', 'current', current)
    return current


def period_number(program, current, day):
    days = program.get('reset_days') if program['mode'] == 'flexible' else None
    elapsed = (date.fromisoformat(day) - date.fromisoformat(current.get('reset_anchor_date', current['start_date']))).days
    return max(0, elapsed // days) if days else 0


def flexible_cursor(program, current, day):
    # Derive resets from the account's date, even when the app has been closed for weeks.
    if program.get('reset_days') and period_number(program, current, day) != current.get('reset_period', 0):
        return 0
    return current['cursor']


def position(program, current, day):
    elapsed = (date.fromisoformat(day) - date.fromisoformat(current['start_date'])).days
    if elapsed < 0:
        return None
    if program['mode'] == 'weekly':
        return date.fromisoformat(day).weekday()
    if program['mode'] == 'cycle':
        return (elapsed + current['start_index']) % len(program['steps'])
    from program_paths import choice
    cursor = flexible_cursor(program, current, day)
    return cursor if choice(program) else cursor % len(program['steps'])


def expected(s, db, day=None):
    current = state(s, db)
    program = s.get(db, 'training_program', current['program_id'])
    if not program:
        return None
    day = day or s.current_day(db)
    index = position(program, current, day)
    result = {'program_id': program['id'], 'program_name': program['name'], 'mode': program['mode'], 'date': day,
              'start_date': current['start_date'], 'index': index, 'length': len(program['steps']), 'weekly_target': program.get('weekly_target'), 'reset_days': program.get('reset_days')}
    if program.get('reset_days') and index is not None:
        period = period_number(program, current, day)
        start = date.fromisoformat(current.get('reset_anchor_date', current['start_date'])) + timedelta(days=period * program['reset_days'])
        result.update(period=period, period_start=start.isoformat(), reset_date=(start+timedelta(days=program['reset_days'])).isoformat())
        result['days_remaining'] = (date.fromisoformat(result['reset_date']) - date.fromisoformat(day)).days
    if index is None:
        return {**result, 'status': 'upcoming', 'routine_id': None, 'name': program['name']}
    from program_paths import choice, selected, steps as path_steps, lengths
    branch = choice(program)
    rows = path_steps(program, selected(program,current,day))
    if branch:
        low,high=lengths(program);path_id=selected(program,current,day)
        result.update(path_id=path_id, length=len(rows) if path_id else None, min_length=low, max_length=high,
                      sequence_round=0 if program.get('reset_days') and period_number(program,current,day)!=current.get('reset_period',0) else current.get('sequence_round',0))
        if index>=len(rows):return {**result,'status':'rest','routine_id':None,'name':'All workouts complete'}
        if 'paths' in rows[index]:
            paths=[{**p,'workouts':[s.get(db,'routine',r['routine_id'])['name'] for r in p['steps']]} for p in branch['paths']]
            return {**result,'status':'choice','routine_id':None,'name':'Choose a path','paths':paths}
    rid = rows[index]['routine_id']
    routine = s.get(db, 'routine', rid) if rid else None
    return {**result, 'routine_id': rid, 'name': routine['name'] if routine else 'Rest day', 'status': 'workout' if routine else 'rest'}


def overview(s, db):
    current = state(s, db)
    today = expected(s, db)
    if today and today['status'] != 'upcoming':
        events = [e for e in s.all(db, 'program_completion') if e['program_id'] == today['program_id']]
        week_start = (date.fromisoformat(today['date']) - timedelta(days=(date.fromisoformat(today['date']).weekday()+1)%7)).isoformat()
        today['weekly_completed'] = sum(week_start <= e['date'] <= today['date'] for e in events)
        if today.get('reset_days'):
            epoch = current.get('progress_epoch', current['activation_id'])
            done = sorted({e['index'] for e in events if e.get('progress_epoch', e['activation_id']) == epoch
                           and e.get('period', 0) == today['period'] and today['period_start'] <= e['date'] <= today['date']})
            if current.get('initial_period') == today['period']:
                done = sorted(set(done) | set(current.get('initial_completed_indices', [])))
            today.update(period_completed=len(done), completed_indices=done)
        completed = [e for e in events if e['activation_id'] == current['activation_id'] and (e['date'] == today['date'] if today['mode'] == 'flexible' else e['scheduled_day'] == today['date'])]
        if completed:
            last = max(completed, key=lambda e: e['finished_at'])
            today = {**today, 'status': 'completed', 'next_name': today['name'] if today['mode'] == 'flexible' else None,
                     'name': last['name'], 'routine_id': last['routine_id']}
        elif today['mode'] == 'flexible' and current.get('rest_date') == today['date']:
            today = {**today, 'status': 'rest', 'next_name': today['name'], 'name': 'Rest day'}
        if today.get('reset_days') and today.get('length') is not None and today.get('period_completed', 0) >= today['length']:
            today.update(status='rest', name='All workouts complete', next_name='New period starts '+today['reset_date'])
    from training_volume import overview as volume
    programs=s.all(db,'training_program')
    return {'programs': programs, 'program_volume': volume(s,db,programs,current), 'program_state': current, 'scheduled_workout': today,
            'program_calendar': calendar_windows(s, db)}


def start_context(s, db, routine_id, path_id=None, commit=False):
    from program_paths import choice, context
    current = state(s,db)
    program = s.get(db,'training_program',current.get('program_id'))
    if program and choice(program): return context(s,db,program,current,routine_id,path_id,commit)
    planned = expected(s, db)
    if not planned or not routine_id or planned['routine_id'] != routine_id or planned['status'] != 'workout':
        return None
    current = state(s, db)
    program = s.get(db, 'training_program', current['program_id'])
    return {'program_id': current['program_id'], 'activation_id': current['activation_id'], 'cursor': flexible_cursor(program, current, planned['date']),
            'period': period_number(program, current, planned['date']),
            'progress_epoch': current.get('progress_epoch', current['activation_id']),
            'index': planned['index'], 'scheduled_day': planned['date']}


def completed(s, db, workout, saved):
    context = workout.get('program_context')
    if not context:
        return
    current = state(s, db)
    if current.get('activation_id') != context['activation_id'] or current['program_id'] != context['program_id']:
        return
    program = s.get(db, 'training_program', current['program_id'])
    event = {**context, 'id': saved['id'], 'date': saved.get('day', workout['date']), 'routine_id': workout['routine_id'],
             'name': workout['activity'], 'finished_at': datetime_now()}
    s.put(db, 'program_completion', saved['id'], event)
    from program_paths import choice, advance
    if choice(program):
        advance(s,db,program,current,workout,context)
        return
    if program['mode'] == 'flexible':
        today = s.current_day(db)
        period = period_number(program, current, today)
        if period != context.get('period', 0) or flexible_cursor(program, current, today) != context['cursor']:
            return
        if program.get('reset_days') and (workout['date'] > today or workout['date'] < current['start_date'] or period_number(program, current, workout['date']) != period):
            return
        cursor = context['cursor'] + 1
        # Joining mid-period can leave gaps. Do not send someone back to a workout
        # they explicitly marked done during setup. No performance logs are created.
        initial = current.get('initial_completed_indices', []) if current.get('initial_period') == period else []
        for _ in program['steps']:
            if cursor % len(program['steps']) not in initial: break
            cursor += 1
        current.update(cursor=cursor, reset_period=period, rest_date=None, revision=current['revision'] + 1)
        s.put(db, 'program_state', 'current', current)



def record_calendar(s, db, program, current):
    """Snapshot enabled windows; later edits cannot relabel earlier calendar dates."""
    today = s.current_day(db)
    for window in s.all(db, 'program_calendar'):
        if window.get('until') is None:
            window['until'] = today  # Exclusive. A replacement owns today's marker.
            s.put(db, 'program_calendar', window['id'], window)
    if program is None:
        return
    routines = {r['id']: r['name'] for r in s.all(db, 'routine')}
    window = {'id': current['activation_id'], 'program_id': program['id'], 'name': program['name'],
              'mode': program['mode'], 'reset_days': program.get('reset_days'),
              'from': max(today, current['start_date']), 'until': None,
              'anchor_date': current.get('reset_anchor_date', current['start_date']) if program['mode'] == 'flexible' else current['start_date'], 'start_index': current['start_index'],
              'workout_count_range': lengths(program),
              'steps': [routines.get(step.get('routine_id'), 'Choose a path' if 'paths' in step else 'Rest day') for step in program['steps']]}
    s.put(db, 'program_calendar', window['id'], window)


def calendar_windows(s, db):
    today = s.current_day(db)
    windows = s.all(db, 'program_calendar')
    # Old activations have no reliable enabled date; do not invent historical coverage.
    current = state(s, db)
    program = s.get(db, 'training_program', current['program_id'])
    if program and not any(w['id'] == current['activation_id'] for w in windows):
        routines = {r['id']: r['name'] for r in s.all(db, 'routine')}
        windows.append({'id': current['activation_id'], 'program_id': program['id'], 'name': program['name'],
                        'mode': program['mode'], 'reset_days': program.get('reset_days'),
                        'from': max(today, current['start_date']), 'until': None,
                        'anchor_date': current.get('reset_anchor_date', current['start_date']) if program['mode'] == 'flexible' else current['start_date'], 'start_index': current['start_index'],
                        'workout_count_range': lengths(program),
              'steps': [routines.get(step.get('routine_id'), 'Choose a path' if 'paths' in step else 'Rest day') for step in program['steps']]})
    return sorted([w for w in windows if w['from'] <= today and (w['until'] is None or w['until'] > w['from'])], key=lambda w: w['from'])


def datetime_now():
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat()


def offline_context(s, db, workout):
    """Validate the cached program association without relabeling another activation."""
    context=workout.get('program_context')
    if not isinstance(context,dict):return None
    current=state(s,db)
    if context.get('activation_id')!=current.get('activation_id') or context.get('program_id')!=current.get('program_id'):return None
    program=s.get(db,'training_program',current['program_id'])
    day=workout['date'];index=context.get('index');cursor=context.get('cursor')
    if not program or day<current['start_date'] or day!=context.get('scheduled_day'):return None
    if context.get('progress_epoch')!=current.get('progress_epoch',current['activation_id']):return None
    if context.get('period')!=period_number(program,current,day):return None
    if 'scheduled_routine_id' in context and (not context['scheduled_routine_id'] or not workout.get('routine_id')):return None
    from program_paths import choice, offline_context as path_context
    if choice(program):return path_context(s,db,program,current,workout)
    if type(index) is not int or not 0<=index<len(program['steps']) or program['steps'][index]['routine_id']!=context.get('scheduled_routine_id',workout.get('routine_id')):return None
    if program['mode']=='flexible':
        if type(cursor) is not int or cursor<0 or cursor%len(program['steps'])!=index:return None
    elif index!=position(program,current,day):return None
    return context
