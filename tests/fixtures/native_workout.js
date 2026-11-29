// Synthetic data only. Never connects to the production API.
localStorage.clear();sessionStorage.clear();
const fixtureSetCount=new URLSearchParams(location.search).get('sets')==='12'?12:3;
const sampleSets=Array.from({length:fixtureSetCount},(_,i)=>({exercise:'Bench Press',movement_id:'bench',exercise_group:'bench',tracking_type:'weight_reps',weight:135,weight_unit:'lb',reps:8,rest_seconds:120,completed:false}));
const nativeState={today:'2026-11-18',account:{id:'native-workout-test'},settings:{display_name:'Tester',theme:'evil-winter',calorie_goal:2200,protein_goal_g:120},runs:[],recipes:[],inventory:[],plans:[],daily:[],nutrition:[],workouts:[],scans:[],events:[],training:{active:null,routines:[{id:'push',name:'Push day',revision:1,sets:sampleSets}]}};
if(new URLSearchParams(location.search).has('library')){
 nativeState.training.routines=[['push','Push day'],['pull','Pull day'],['legs','Leg day']].map(([id,name])=>({id,name,revision:1,sets:structuredClone(sampleSets)}));
 nativeState.training.library={revision:0,folders:[{id:'weekly',name:'Weekly',routine_ids:['push','pull']},{id:'extras',name:'Extras',routine_ids:['legs']},{id:'travel',name:'Travel',routine_ids:[]}]};
}
const nativeChat={enabled:true,turns:[{id:'hello',seq:1,user:'Let’s train.',assistant:'Ready when you are.',status:'complete'}]};
const nativeRequests=new Map();
window.fetch=async(path,options)=>{
 let result={};
 if(path==='/api/state')result=nativeState;
 else if(path==='/api/chat')result=nativeChat;
 else if(path==='/api/action'){
  const {action,args}=JSON.parse(options.body);
  if(action==='movements')return {ok:true,json:async()=>({result:[]})};
  if(action==='training_library'){nativeState.training.library={folders:structuredClone(args.folders),revision:args.expected_revision+1};return {ok:true,json:async()=>({result:structuredClone(nativeState.training.library)})};}
  if(action==='routine_delete'){nativeState.training.routines=nativeState.training.routines.filter(r=>r.id!==args.id);for(const f of nativeState.training.library.folders)f.routine_ids=f.routine_ids.filter(id=>id!==args.id);nativeState.training.library.revision++;return {ok:true,json:async()=>({result:{deleted:args.id,library:structuredClone(nativeState.training.library)}})};}
  if(action!=='training_session')throw Error('Unsupported test action');
  if(nativeRequests.has(args.request_id))return {ok:true,json:async()=>({result:structuredClone(nativeRequests.get(args.request_id))})};
  if(args.mode==='start'){
   nativeState.training.active={id:crypto.randomUUID(),revision:1,routine_id:args.routine_id,activity:'Push day',date:nativeState.today,started_at:new Date().toISOString(),sets:structuredClone(sampleSets)};result=nativeState.training.active;
  }else{
   if(!nativeState.training.active||args.id!==nativeState.training.active.id||args.expected_revision!==nativeState.training.active.revision)return {ok:false,status:409,json:async()=>({error:'Workout revision changed'})};
   if(args.mode==='save'){nativeState.training.active={...args,revision:args.expected_revision+1};result=nativeState.training.active}
   else if(args.mode==='discard'){nativeState.training.active=null;result={discarded:true}}
   else if(args.mode==='finish'){result={id:args.id,day:args.date,activity:args.activity,sets:args.sets.filter(s=>s.completed)};nativeState.workouts.push(result);nativeState.training.active=null}
  }
  nativeRequests.set(args.request_id,structuredClone(result));result={result};
 }
 return {ok:true,json:async()=>structuredClone(result)};
};
