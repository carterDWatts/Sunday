"""Read-only shared movement catalogue plus account-owned custom definitions."""
from contextlib import closing
from functools import lru_cache
from pathlib import Path
import sqlite3
import uuid
import json

CATALOGUE = Path(__file__).parent/'data'/'movement-catalogue.sqlite'
if not CATALOGUE.exists():
    CATALOGUE = Path(__file__).parent/'data'/'movements.json'
TYPES = {'weight_reps','reps','duration','distance_duration','assisted_reps'}
BODY_PARTS = {'arms','back','chest','shoulders','core','legs','glutes','hips','full_body'}

def tracking(name, explicit=None):
    if explicit:return explicit
    if name in {'Plank','Handstands','Wall sit','Stretching','Battle Ropes','Boxing'}:return 'duration'
    if name=='Running (Treadmill)':return 'distance_duration'
    if name=='Pull Up (Assisted)':return 'assisted_reps'
    if name in {'Push Up','Wide grip push up','Narrow grip push up','One Hand Pushup','Pseudo Planche Push-ups','Pull Up','Chin Up','Bench Dip','Chest Dip','Triceps Dip','Burpee','Jumping Jack','Crunch','Sit Up','Flat Knee Raise','Flat Leg Raise','Hanging Knee Raise','Hanging Leg Raise'} or '(Bodyweight)' in name:return 'reps'
    return 'weight_reps'

@lru_cache(maxsize=4)
def _shared(path,mtime):
    if Path(path).suffix == '.json':
        return json.loads(Path(path).read_text())
    with closing(sqlite3.connect('file:'+path+'?mode=ro',uri=True)) as db:
        result=[]
        for mid,name,equipment,kind in db.execute('SELECT id,name,equipment,tracking_type FROM movements ORDER BY name COLLATE NOCASE'):
            tags=db.execute('SELECT t.id,t.label,t.kind,mt.role FROM movement_tags mt JOIN tags t ON t.id=mt.tag_id WHERE mt.movement_id=?',(mid,)).fetchall()
            aliases=[r[0] for r in db.execute('SELECT alias FROM movement_aliases WHERE movement_id=?',(mid,))]
            terms=[r[0] for r in db.execute("SELECT DISTINCT a.alias FROM tag_aliases a JOIN movement_tags mt ON mt.tag_id=a.tag_id WHERE mt.movement_id=? AND mt.role IN ('primary','secondary','body_part')",(mid,))]
            detail=db.execute('SELECT description FROM movement_details WHERE movement_id=?',(mid,)).fetchone()
            result.append({'id':mid,'name':name,'equipment':equipment,'tracking_type':tracking(name,kind),'aliases':aliases,
                'body_parts':[t[0].split(':',1)[1] for t in tags if t[2]=='body_part' and t[3]=='body_part'],
                'primary_muscles':[t[1] for t in tags if t[3]=='primary'],'secondary_muscles':[t[1] for t in tags if t[3]=='secondary'],
                'search_terms':terms,'description':detail[0] if detail else '', 'custom':False})
    return result

def listing(s,db,a):
    shared=_shared(str(CATALOGUE),CATALOGUE.stat().st_mtime_ns)
    return sorted([*shared,*s.all(db,'custom_movement')],key=lambda m:m['name'].casefold())

def save(s,db,a):
    from grocery import require
    name=a.get('name','');require(isinstance(name,str) and 0<len(name.strip())<=200,'Name the exercise')
    name=name.strip();kind=a.get('tracking_type','weight_reps');require(kind in TYPES,'Choose an exercise category')
    parts=a.get('body_parts',[]);require(isinstance(parts,list) and 1<=len(parts)<=len(BODY_PARTS) and all(isinstance(p,str) and p in BODY_PARTS for p in parts),'Choose a body part')
    require(not any(m['name'].casefold()==name.casefold() for m in listing(s,db,{})),'An exercise with this name already exists')
    result={'id':'custom:'+str(uuid.uuid4()),'name':name,'body_parts':list(dict.fromkeys(parts)), 'tracking_type':kind,
        'primary_muscles':[],'secondary_muscles':[],'aliases':[],'search_terms':[], 'description':'','custom':True,'equipment':None}
    s.put(db,'custom_movement',result['id'],result);return result
