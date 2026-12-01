"""Chat planning shares the same validated running actions and revision checks as the UI."""
from hashlib import sha256
from pathlib import Path
from grocery import require
from endurance import WRITE_ACTIONS, BEGINNER_ID, overview, state, enrollment

ACTIONS=WRITE_ACTIONS - {'endurance_beginner'}

def context(store):
    with store.connection() as db:
        view=overview(store,db);active=view['active']
    # Only account-owned summaries already available in Cardio; never credentials or routes.
    if active:
        active={k:v for k,v in active.items() if k!='attempts'}
        active['attempts']=[{k:r.get(k) for k in ('id','revision','date','activity_id','workout_index','prescription','completion','difficulty','pain','continuous','skipped')}
                            for r in view['active']['attempts']]
    summaries=[{k:r.get(k) for k in ('id','source','name','date','distance_m','moving_seconds','elapsed_seconds','elevation_m','average_heartrate')}
               for r in view['activities']]
    return {'setup':{'mode':'conversation','beginner_available':view['beginner_available'],
                     'using_beginner_default':bool(active and active['plan_id']==BEGINNER_ID)},
            'planning_summary':{
                'selected_plan_id':active['plan_id'] if active else None,
                'status':'paused' if active and active['paused'] else 'selected' if active else 'none',
                'saved_only':[{'id':p['id'],'name':p['name'],'session_count':len(p['workouts'])} for p in view['plans'] if not active or p['id']!=active['plan_id']],
                'upcoming_sessions':active['plan']['workouts'][active['cursor']:active['cursor']+6] if active else [],
                'progression':active.get('progression') if active else None,
                'progression_edit':{'action':'endurance_adjust','mode':'progression',
                                    'supported':bool(active and active['plan'].get('progression_policy')),
                                    'parameters':['distance_m','comfortable_runs','increase_m'],
                                    'keeps_enrollment_and_history':True},
                'rules':{'custom_sessions_repeat':False,'calendar_advances_training':False,
                         'default_comfortable_runs':3,'pace_increases_required':False}},
            'plans':view['plans'],'state':view['state'],'active':active,'activities':summaries,'recovery':view.get('recovery'),'automatic_coaching':view.get('coaching'),
            'pace_profiles':view['pace_profiles'],'run_reviews':view['run_reviews'],'starting_suggestion':view['starting_suggestion']}

def prepare(store,changes,snapshot,request_id):
    selected=[(i,c) for i,c in enumerate(changes) if isinstance(c,dict) and c.get('action') in ACTIONS]
    if not selected:return
    refs={}
    with store.connection() as db:
        db.execute('BEGIN IMMEDIATE')
        try:
            require(state(store,db)['revision']==snapshot['state']['revision'],'Running plan changed while replying. Retry.')
            old_active=enrollment(store,db);shown=snapshot.get('active')
            require((old_active or {}).get('id')==(shown or {}).get('id') and (old_active or {}).get('revision')==(shown or {}).get('revision'),'Running schedule changed while replying. Retry.')
            for p in snapshot['plans']:
                current=store.get(db,'endurance_plan',p['id'])
                require(current and current['revision']==p['revision'],'Running plan changed while replying. Retry.')
            for i,c in selected:
                a=c.get('args');require(isinstance(a,dict),'Invalid running change');a.pop('request_id',None)
                action=c['action']
                if action in ('endurance_plan_save','endurance_plan_delete'):
                    ident=a.get('id');ident=refs.get(ident,ident)
                    old=store.get(db,'endurance_plan',ident) if ident else None
                    require(not ident or old,'Choose an existing running plan')
                    ref=a.pop('ref',None)
                    if not old:
                        require(action.endswith('save'),'Choose a plan to delete')
                        ident='chat-endurance:'+sha256((request_id+':'+str(i)).encode()).hexdigest()[:32]
                        if ref:
                            require(isinstance(ref,str) and len(ref)<=80 and '$'+ref not in refs,'Use a unique new plan reference');refs['$'+ref]=ident
                    a.update(id=ident,expected_revision=old['revision'] if old else 0)
                    if action.endswith('delete'):a['expected_state_revision']=state(store,db)['revision']
                elif action=='endurance_activate':
                    ident=refs.get(a.get('plan_id'),a.get('plan_id'));p=store.get(db,'endurance_plan',ident)
                    require(ident is None or p,'Choose a running plan')
                    a.update(plan_id=ident,expected_revision=state(store,db)['revision'],plan_revision=p['revision'] if p else None)
                elif action=='endurance_adjust':
                    active=enrollment(store,db);require(active,'Choose an active running plan')
                    a.update(enrollment_id=active['id'],expected_revision=active['revision'])
                elif action=='endurance_feedback':
                    row=store.get(db,'endurance_attempt',a.get('id'));require(row,'Choose an existing run review')
                    a['expected_revision']=row['revision']
                elif action=='endurance_start':
                    require(isinstance(a.get('plan'),dict),'Choose a plan')
                    a['plan'].update(id='chat-endurance:'+sha256((request_id+':'+str(i)).encode()).hexdigest()[:32],expected_revision=0)
                    a['expected_state_revision']=state(store,db)['revision']
                elif action=='endurance_run_save':
                    a['id']='manual:chat:'+sha256((request_id+':'+str(i)).encode()).hexdigest()[:32]
                elif action=='endurance_run_review':
                    shown=snapshot['run_reviews'].get(a.get('id'),{'revision':0})
                    a['expected_revision']=shown['revision']
                getattr(store,'do_'+action)(db,a)
        finally:db.rollback()

PROMPT='''CARDIO GOALS: Cardio is a separate main tab. Sunday plans running; the user records in Strava on their phone. Automatic imports run on the server without Sunday being open. Plan context includes stored plans, current/original schedules, milestones and recorded run summaries and explicit user reviews. Imported activity totals are observations, not proof of prescribed interval completion. Credentials and route geometry are unavailable. Never invent completion, continuous running, pace, heart rate, VO2 max or readiness from a calendar. Logged runs need an As planned/Shortened review; effort is optional (1 Very hard, 2 Kinda hard, 3 Kinda easy, 4 Very easy). Current progression repeats shortened/difficult easy sessions and steps back after repeated very hard ratings; reported pain pauses the plan until explicitly resumed. Calendar changes retain rest days. Original schedule stays unchanged. Projected dates are conditional, not promises. Do not increase calorie budgets or alter nutrition, DXA or scale records as a side effect of running. Running plans, schedules and progression are independent of lifting. Never adjust lifting records or use a lifting program to control a running schedule.
RUNNING SETUP HAPPENS IN THIS CONVERSATION, not in app forms. First use starts a Beginner 5K with short run/walk intervals on Monday, Wednesday and Friday. This is a starter default, not an assessment of the user. Cardio displays the program, upcoming runs and growth; its Adjust in chat action brings the user here. Tailor the goal, comfortable starting ability, run days and upcoming training using the actions below. Use what the user already told you and the supplied records; ask one short, specific question only when a material detail is missing. Never send them to a goal wizard or ask them to fill in setup forms. If they have no preference, keep the beginner default instead of blocking on a questionnaire. For a changed goal or starting ability, create and activate a new goal while retaining prior plans, enrollment snapshots and recorded runs; do not delete their history. For run-day changes or upcoming-session edits, update the existing plan. Do not restart an existing program merely because the user opened Cardio. Prefer an ongoing distance goal over a preset plan. New goals use kind:goal, goal_type:mile|two_miles|5k|10k|half|marathon|distance, target_distance_m for a custom distance, distance_units:imperial|metric matching the account, and starting_point:{mode:new|run_walk|time|distance|practice,seconds? for time/run_walk,distance_m? for distance/practice}. When personalizing, ask for current comfortable ability if it matters and is unknown; the beginner default needs no ability claim. starting_suggestion is recent evidence for the user to confirm, not automatic ability: never silently select it or assume a mixed run was continuous. Goal generation places run/walk and time starts within the NHS foundation; explicit continuous-distance starts use rounded distances and easier sessions between longer ones. Placement and distance progression are Sunday heuristics, not an NHS distance plan. Completion reviews adapt upcoming training. The foundation leads into distance training after a confirmed run-only recording; if active.needs_distance, ask for current comfortable continuous distance and use endurance_adjust {mode:baseline,distance_m}. Thirty minutes never proves a distance goal. Goal milestones require recorded run-only distance. Change goals by creating a new goal, preserving past records. Valid actions (also in batch_update): endurance_plan_save {id? or ref?, name?, kind:goal|foundation|5k|10k|custom, baseline_m? for distance plans, weekdays:[0=Monday..6=Sunday] (2–3 nonconsecutive days), workouts?:[{name,intensity:easy|steady|hard,steps:[{kind:run|walk,seconds:positive OR distance_m:positive}]}], goals?:[{title,metric:continuous_seconds|continuous_distance_m,target}]}. Custom plans require workouts and goals. Foundation is an NHS-based 27-session run/walk plan ending at 30 continuous minutes, NOT an assumed 5 km. Distance plans use a stated continuous-distance baseline; ask if unknown. Custom workouts support intervals and measurable milestones; modify upcoming sessions without rewriting completed sessions. Revision fields are supplied server-side. endurance_activate {plan_id:$ref or existing ID, start_date?, start_index:zero-based, paused?:bool}; null plan_id deactivates. endurance_start {plan:{same as new plan_save},start_date?,start_index?,paused?:bool} creates and activates atomically. endurance_adjust {mode:move,workout_index,date} cascades later dates; mode:skip skips the date, NOT a progression level; mode:pause|resume. endurance_plan_delete {id} removes a plan, retaining actual run history. endurance_run_save {date,name?,distance_m,moving_seconds,continuous?:bool,intensity?:easy|steady|hard} records only a run actually reported by the user. endurance_feedback {id,completion:completed|shortened,difficulty?:1..4,pain?:bool,continuous?:bool} updates a supplied existing review. endurance_run_review {id,continuous:bool,intensity:easy|steady|hard,pain?:bool,difficulty?:1..4} records feedback for an unlinked activity. Pace targets use up to five recent run-only recordings per intensity, with difficult easy runs slowing the estimate; they are suggestions, not guaranteed abilities. Use the supplied pace_profiles/pace_target and account unit_system (min/mi or min/km); never invent a starting pace or treat walking-inclusive totals as running pace. Only set continuous when the user explicitly reports no walking in the whole recording. Do not fabricate imported-run IDs. New proposals follow the existing review/auto-save policy.'''


PROMPT += '\n'+(Path(__file__).parent/'cardio-reference.md').read_text()
