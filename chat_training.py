"""Prepare account-local training changes, including references within one atomic batch."""
from hashlib import sha256
from grocery import require

ACTIONS = {'routine_save', 'routine_delete', 'program_save', 'program_delete',
           'program_activate', 'program_rest', 'training_library', 'training_session'}


def link_new_movements(sets, catalogue):
    """Resolve omitted IDs only for unambiguous canonical names in this account."""
    by_name = {}
    for values in catalogue['rows']:
        move = dict(zip(catalogue['columns'], values))
        by_name.setdefault(move['name'].casefold(), []).append(move['id'])
    for row in sets:
        if row.get('movement_id') is None:
            matches = by_name.get(str(row.get('exercise', '')).strip().casefold(), [])
            if len(matches) == 1:
                row['movement_id'] = matches[0]


def prepare(store, changes, context, request_id):
    selected = [(i, c) for i, c in enumerate(changes) if isinstance(c, dict) and c.get('action') in ACTIONS]
    if not selected:
        return
    snapshot = context['training']
    references = {}
    with store.connection() as db:
        db.execute('BEGIN IMMEDIATE')
        try:
            # Check the snapshot the model actually saw, before deriving subsequent batch revisions.
            for kind, rows in [('routine', snapshot['routines']), ('training_program', snapshot.get('programs', []))]:
                for row in rows:
                    current = store.get(db, kind, row['id'])
                    require(current and current['revision'] == row['revision'], 'Training changed while replying. Please retry.')
            from programs import state
            from training import library
            require(state(store, db)['revision'] == snapshot.get('program_state', {'revision': 0})['revision'], 'Active program changed. Please retry.')
            require(library(store, db)['revision'] == snapshot['library']['revision'], 'Workout folders changed. Please retry.')
            active = store.get(db, 'active_workout', 'current')
            shown = snapshot.get('active')
            require((active or {}).get('id') == (shown or {}).get('id') and (active or {}).get('revision') == (shown or {}).get('revision'), 'Active workout changed. Please retry.')

            def resolve(value, kind):
                if isinstance(value, str) and value.startswith('$'):
                    require(value in references and references[value][0] == kind, 'Unknown new workout or program reference')
                    return references[value][1]
                return value

            for i, change in selected:
                action, args = change['action'], change.get('args')
                require(isinstance(args, dict), 'Invalid training change')
                args.pop('request_id', None)
                if action in ('routine_save', 'routine_delete', 'program_save', 'program_delete'):
                    kind = 'routine' if action.startswith('routine') else 'training_program'
                    args['id'] = resolve(args.get('id'), kind)
                    old = store.get(db, kind, args['id']) if args['id'] else None
                    require(not args['id'] or old, 'Choose an existing workout or program to edit')
                    require(action.endswith('save') or old, 'Choose a workout or program to delete')
                    ref = args.pop('ref', None)
                    if ref is not None:
                        require(not old and action.endswith('save') and isinstance(ref, str) and 0 < len(ref) <= 80 and '$'+ref not in references, 'Use a unique reference for each new record')
                    if not old:
                        args['id'] = 'chat-training:' + sha256((request_id+':'+str(i)).encode()).hexdigest()[:32]
                        if ref is not None:
                            references['$'+ref] = (kind, args['id'])
                    args['expected_revision'] = old['revision'] if old else 0
                    if action == 'routine_save':
                        # Edits can omit unchanged fields; explicit set arrays replace the plan.
                        if old:
                            from training import routine_values
                            effective = routine_values(store, db, old)
                            args.setdefault('name', old['name']); args.setdefault('sets', effective['sets'])
                            # Prescriptions belong in coaching notes, never in remembered inputs.
                            from training import exercise_key, set_slots
                            previous = {}
                            for row in effective['sets']:
                                previous.setdefault(exercise_key(row), []).append(row)
                            for row in args['sets']:
                                # Reuse identity when a model omits the UI's grouping metadata.
                                candidates = [r for r in effective['sets'] if
                                              (row.get('movement_id') and r.get('movement_id') == row['movement_id']) or
                                              r['exercise'].casefold() == str(row.get('exercise', '')).casefold()]
                                if candidates and not row.get('exercise_group'):
                                    groups = {r.get('exercise_group') for r in candidates}
                                    if len(groups) == 1:
                                        for field in ('exercise_group', 'movement_id', 'tracking_type'):
                                            if field in candidates[0]: row.setdefault(field, candidates[0][field])
                            # Preserve a stored type on edits that keep the existing layout.
                            from collections import Counter
                            sizes = Counter(map(exercise_key, args['sets']))
                            positions = Counter()
                            for row in args['sets']:
                                key = exercise_key(row)
                                prior = previous.get(key, [])
                                if len(prior) == sizes[key] and prior[positions[key]].get('set_type'):
                                    row.setdefault('set_type', prior[positions[key]]['set_type'])
                                positions[key] += 1
                            by_slot = dict(zip(set_slots(effective['sets']), effective['sets']))
                            for row, slot in zip(args['sets'], set_slots(args['sets'])):
                                remembered = by_slot.get(slot)
                                if remembered:
                                    for field in ('weight', 'weight_unit', 'reps', 'duration_seconds', 'distance', 'distance_unit'):
                                        if field in remembered: row[field] = remembered[field]
                                    for field in ('rest_seconds','rep_range','set_type','superset_id'):
                                        if field in remembered: row.setdefault(field, remembered[field])
                                else:
                                    row['weight'] = None
                        else:
                            link_new_movements(args.get('sets', []), context['movement_catalogue'])
                            for row in args.get('sets', []): row['weight'] = None
                        # An explicitly chosen first-use value is a template default,
                        # not performance. It may fill unknown inputs, never replace
                        # remembered values or manufacture a workout log.
                        for row in args.get('sets', []):
                            starting = row.pop('starting_values', None)
                            if starting is None:
                                continue
                            require(isinstance(starting, dict) and starting and
                                    set(starting) <= {'weight', 'weight_unit', 'reps'},
                                    'Starting values need weight and/or reps')
                            require('weight' in starting or 'reps' in starting,
                                    'Enter a starting weight or reps')
                            for field in ('weight', 'reps'):
                                if field in starting:
                                    require(starting[field] is not None and
                                            (row.get(field) is None or row[field] == starting[field]),
                                            'Starting values cannot replace remembered performance. Use an in-workout adjustment instead.')
                            if 'weight' in starting:
                                unit = starting.get('weight_unit', row.get('weight_unit', 'lb'))
                                require(row.get('weight') is None or unit == row.get('weight_unit', 'lb'),
                                        'Starting values cannot change remembered weight units')
                                row['weight_unit'] = unit
                            row.update({field: starting[field] for field in ('weight', 'reps') if field in starting})
                    if action == 'program_save':
                        if old:
                            for key in ('name', 'mode', 'steps', 'weekly_target', 'reset_days'):
                                args.setdefault(key, old.get(key))
                        from program_paths import all_steps
                        for step in all_steps({'steps':args.get('steps', [])}):
                            require(isinstance(step, dict), 'Choose a workout or rest day')
                            step['routine_id'] = resolve(step.get('routine_id'), 'routine')
                elif action == 'program_activate':
                    require('program_id' in args, 'Choose a program or explicitly deactivate it')
                    args['program_id'] = resolve(args['program_id'], 'training_program')
                    program = store.get(db, 'training_program', args['program_id']) if args['program_id'] else None
                    require(args['program_id'] is None or program, 'Program not found')
                    args['expected_revision'] = state(store, db)['revision']
                    if program: args['program_revision'] = program['revision']
                elif action == 'program_rest':
                    args['expected_revision'] = state(store, db)['revision']
                elif action == 'training_library':
                    args['expected_revision'] = library(store, db)['revision']
                    for folder in args.get('folders', []):
                        folder['routine_ids'] = [resolve(rid, 'routine') for rid in folder.get('routine_ids', [])]
                elif action == 'training_session':
                    # Chat adjusts an in-progress plan; completion stays an explicit workout UI action.
                    require(args.get('mode') == 'save', 'Chat can edit an active workout; finish or discard it in the workout sheet')
                    current = store.get(db, 'active_workout', 'current')
                    require(current and args.get('id') == current['id'], 'Choose the active workout')
                    args['expected_revision'] = current['revision']
                getattr(store, 'do_'+action)(db, args)
        finally:
            db.rollback()


PROMPT = """TRAINING DESIGN AND EDITING
You can design, improve, create, edit, reorder and delete workout templates and programs directly in chat. Use account training, recent_workouts, goals, movement_catalogue and the training reference below. Do not tell users program editing is unavailable or send them to a form for supported changes.
Distinguish recorded performance from future prescriptions. Never invent completed sets or change workout history to implement a plan. Advice, comparisons and hypothetical questions alone have no proposal. An explicit request to design/create/improve their actual program authorizes planned changes; preserve unrequested choices and active status. Follow the account auto-save setting. Offer a concrete next-session target and a simple progression rule, not a generic lecture. Ask only for essential unknown constraints, not information already in context. Confirm changes in 1–2 short sentences; keep full plans, research and record internals out of routine confirmations.
Use catalogue movement IDs, canonical names and tracking types. Reuse the user's equipment and movements; do not silently substitute machine variants. Unknown starting weights stay null, not invented PRs. Decline Crunch weight is ADDED weight (0 is meaningful). Unitless weights use account units; retain explicit units and exercise_group IDs on edits.
Supported proposal actions (also in atomic batch_update; ordered changes, maximum 30):
routine_save {id? existing,ref? for NEW,name,sets:[{exercise,movement_id,exercise_group?,weight?,weight_unit:lb|kg,reps?,starting_values?:{weight?,weight_unit:lb|kg,reps?},rest_seconds?,set_type?:normal|warmup|drop|failure,superset_id?:string,rpe?:number,rep_range?:{min,max,increment,unit:lb|kg}|null,duration_seconds?,distance?,distance_unit?}],coaching_notes?}. Each row is one planned set. Optional set_type marks warm-ups or drop sets; use the same superset_id on every row of paired exercises. Effort (rpe, 1–10) is actual reported effort, never an invented rating. Preserve set types and supersets on unrelated edits. training.program_volume gives working sets by primary muscle group and completed sets for the active cycle; do not infer completed volume from setup checkmarks. Supply the COMPLETE set list when changing sets; preserve unaffected rows and metadata. Name/sets can be omitted on an existing template to leave them unchanged. coaching_notes stores qualitative progression guidance, effort targets, plateau and deload rules. A requested rep range belongs in the structured set fields. The weight/reps entry fields must show the last performed values for that specific template, never a future prescribed weight. Store an optional rep_range on EVERY set of that movement with identical min/max (1–100), increment (the available weight step, >0 and <=100) and unit. Use the movement’s existing increment if known. When the equipment step is unknown, ask the user for it before saving the requested range or template. Answer any independent question in the same reply. Never silently omit the range, substitute a note, or invent an increment. For reps-only movements omit increment/unit. Set rep_range:null on all its rows to disable. Preserve omitted ranges on edits. The workout UI offers an increase after all sets reach the maximum, or a decrease for remaining sets after falling below the minimum. Apply/Dismiss is explicit; only accepting a suggestion may change current inputs. Do not treat suggestions as completed performance. Other progression guidance belongs in coaching_notes. For new exercises without recorded weight, set weight to null; don't prefill an unsolicited suggested load. EXCEPTION: when the user explicitly chooses an initial weight/reps for a new movement (e.g. 'let’s start that at 70 lb, 6 reps'), put starting_values:{weight:70,weight_unit:'lb',reps:6} on each affected set. This fills only unknown template inputs, never replaces remembered performance, never logs completion, and must NOT be stored only in coaching_notes. Preserve unrelated movements and sets. Once actual performance exists, that remains the next session's default. If the user asks to change a known load, offer an explicit in-workout adjustment instead. Do not increase every exercise automatically just because one improved.
routine_delete {id}. If used in programs, update those programs first in the SAME batch. History is preserved.
program_save {id? existing,ref? for NEW,name,mode:cycle|weekly|flexible,steps:[{routine_id:string|null}],weekly_target?,reset_days?,coaching_notes?}. A flexible sequence may contain ONE choice node {paths:[{id:string,name:string,steps:[{routine_id:string}]}]} among its shared workouts. Provide 2–5 paths of 1–30 workouts, with no nested choices and at most 60 slots across all paths. Example A, B, C, then paths Combined:[D1] and Split:[D2,E2]. These are alternatives, not five consecutive workouts. When scheduled_workout.length is null, no path has been selected; min_length/max_length describe the possible totals, and status:choice means Today should offer the alternatives. The path is chosen when its first workout starts, locked by its first completion, and cleared at the next reset or full untimed round. Discarding the first branch workout reopens the choice. Shared workouts after the choice are supported. Partial edits of existing programs preserve omitted fields. A cycle has 1–60 calendar-day slots, including null rest days; a weekly program has EXACTLY 7 slots Monday first; flexible is an ordered workout sequence with NO null slots and optional weekly_target (1–14). Flexible rest days are chosen as needed, not scheduled. Optional reset_days (integer 1–365, or null for no reset) restarts the sequence at workout ONE every N calendar days from start_date, even if unfinished. The initial start_index only offsets the first period. With no reset_days, it continues across week boundaries. For a timed flexible sequence, aim to complete EVERY listed workout within each period; use scheduled_workout.period_completed, length, days_remaining and reset_date to track coverage and suggest recovery-aware adjustments. Do not force a catch-up marathon or fabricate completions. Weekly targets and reset periods are distinct. Program calendar windows start only when enabled and never color future dates; do not backfill historical program adherence. Do not mistake a flexible weekly frequency goal for a fixed weekday schedule. Full steps arrays replace ordering. Editing an active program preserves its position by index; if the user wants a particular next workout after rearranging, include program_activate with its new index. Changing mode resets its position.
program_activate {program_id,start_date?:YYYY-MM-DD,reset_anchor_date?:YYYY-MM-DD,start_index?:zero-based,completed_indices?:[zero-based indices],path_id?:string|null}; null program_id deactivates. For branching programs, path_id chooses the path for this period during setup; start_index and completed_indices refer to the expanded selected sequence. If no path is chosen, only shared steps before the choice and the choice itself may be the next workout; branch workouts cannot be marked done until their path is chosen. Do not silently choose a path when designing a program. Use this to select a program or explicitly change its start/position. For flexible programs, start_date is when the user starts using the program. reset_anchor_date independently anchors repeating periods (e.g. the most recent Sunday, on or before start_date). It defaults to start_date only when omitted. start_index is the NEXT workout now, even when joining partway through a period. For a Sunday-to-Sunday program, set reset_days:7 in program_save AND set reset_anchor_date to the most recent Sunday in program_activate; weekly_target alone does NOT schedule resets. Preserve the existing reset anchor when changing the next workout or use-from date. For another weekly boundary use that weekday; for a custom window use reset_days:N and the desired anchor. completed_indices records workouts the user explicitly says are already done in the CURRENT period, without inventing workout logs, sets or weights. It expires on the next reset. Preserve current completed_indices when adjusting an active period unless the user corrects them. Ask the user in chat which workouts are already done when unclear; do not assume that an offset means they were completed. Flexible reset_days may be any integer 1–365, not just seven. A seven-day Sunday-anchored period resets each Sunday; other lengths reset every N days from the anchor. Never activate a newly designed alternative unless requested. weekly uses calendar weekdays regardless of start_index.
program_rest {rest:true|false} marks/unmarks TODAY as rest in a flexible program without advancing it.
program_delete {id} deletes the program and deactivates it if active, keeping templates and history.
training_library {folders:[{id,name,routine_ids:[...]}]} rearranges folders/templates; preserve other folders and ordering.
training_session {mode:save,id:active workout ID,activity?,sets:[...]} adjusts the current session only when requested. Preserve completed sets and their completed flags/values unless explicitly correcting them. Reusable-template edits alone never change an already open workout. Starting, checking off, finishing or discarding a workout remain workout-sheet actions; don't claim those were done through chat.
For several NEW records in one batch, give each routine_save/program_save a unique ref, e.g. ref:"push", then reference it as "$push" in a later program step. Similarly program_save ref:"ppl" followed by program_activate program_id:"$ppl". Never invent existing IDs or revision numbers; the server supplies revisions. Put new routines before programs and activation last. Save a complete plan atomically so a failed step cannot leave half a program.
training.scheduled_workout is today's expected/rest/completed workout. A flexible sequence advances only after the expected workout is completed in the app; do not fabricate history to move it. Use program_activate for a requested position change. Keep the user's goals, available days, recent performance and recovery central. Cite a relevant reference link when explaining research or when asked, without adding a bibliography to simple confirmations.
"""
