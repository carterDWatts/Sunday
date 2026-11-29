const vm=require('node:vm'),fs=require('node:fs'),assert=require('node:assert/strict');
const ctx=vm.createContext({document:{addEventListener(){}},structuredClone,console});vm.runInContext(fs.readFileSync('web/program-paths.js','utf8'),ctx);
const p={id:'p',mode:'flexible',reset_days:7,steps:[{routine_id:'a'},{paths:[{id:'short',name:'Combined',steps:[{routine_id:'d1'}]},{id:'long',name:'Split',steps:[{routine_id:'d2'},{routine_id:'e2'}]}]}]};
const state={program_id:'p',activation_id:'act',progress_epoch:'act',revision:1,start_date:'2026-11-18',reset_anchor_date:'2026-11-15',cursor:1,reset_period:0,sequence_round:0,initial_period:0,initial_completed_indices:[0]};let queue=[];
ctx.workoutOutbox=()=>queue;ctx.data={training:{scheduled_workout:{period:0,completed_indices:[0]}}};
function get(rid,path,day='2026-11-18'){return ctx.pathOfflineContext(p,state,day,rid,path)}
assert.equal(get('d2','long').path_started,true);assert.equal(get('e2'),null);assert.throws(()=>get('d1','long'));
const first=get('d2','long');queue=[{intent:'finish',workout:{program_context:first}}];assert.equal(get('e2').path_id,'long');assert.equal(get('e2').index,2);assert.equal(get('d1'),null);
queue.push({intent:'finish',workout:{program_context:get('e2')}});assert.equal(get('a'),null,'timed cycle must stay complete');assert.equal(get('a',null,'2026-11-22').index,0,'Sunday reset ignores old outbox');
queue=[{intent:'discard',workout:{program_context:first}}];assert.equal(get('d1','short').path_started,true);
Object.assign(state,{path_id:'long',path_locked:false});assert.equal(get('d1','short').path_started,true,'discard clears pending server choice');state.path_id=null;
p.reset_days=null;queue=[{intent:'finish',workout:{program_context:first}}];queue.push({intent:'finish',workout:{program_context:get('e2')}});assert.equal(get('a').sequence_round,1);assert.equal(get('a').path_id,null);
queue.push({intent:'finish',workout:{program_context:get('a')}});assert.equal(get('d1','short').sequence_round,1,'next round can choose differently');
console.log('Offline path selection, ordering, completion, discard, reset and round permutations passed');
