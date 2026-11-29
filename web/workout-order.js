/* One ordering model for templates and active workouts; rows keep their identity. */
const workoutOrderKey=row=>row.exercise_group||row.movement_id||row.exercise;
function reorderWorkoutRows(rows,kind,from,to){
 const groups=[];for(const row of rows){const id=workoutOrderKey(row);let group=groups.find(g=>g.id===id);if(!group){group={id,rows:[]};groups.push(group)}group.rows.push(row)}
 if(kind==='exercise'){const source=groups.findIndex(g=>g.id===from);if(source<0||to<0||to>=groups.length)return rows;const [g]=groups.splice(source,1);groups.splice(to,0,g);return groups.flatMap(g=>g.rows)}
 const row=rows[from];if(!row)return rows;const group=groups.find(g=>g.id===workoutOrderKey(row)),index=group.rows.indexOf(row);if(to<0||to>=group.rows.length)return rows;group.rows.splice(index,1);group.rows.splice(to,0,row);let next=0;return rows.map(r=>workoutOrderKey(r)===group.id?group.rows[next++]:r);
}
function workoutOrderHandle(kind,scope,id,label){return `<button type="button" class="workout-order-handle" data-order-kind="${kind}" data-order-scope="${scope}" data-order-id="${E(id)}" aria-label="Reorder ${E(label)}" title="Drag to reorder; tap for move controls"><svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3 5h10M3 8h10M3 11h10"/></svg></button>`}
let workoutOrderDrag=null,workoutOrderMenu=null,workoutOrderSuppress=0;
function workoutOrderOwner(scope){return scope==='live'?liveWorkout():routineDraft}
function workoutOrderContext(button){
 const scope=button.dataset.orderScope,owner=workoutOrderOwner(scope);if(!owner)return null;
 const seen=new Set();for(const row of owner.sets){if(!row.client_set_id||seen.has(row.client_set_id))row.client_set_id=uid();seen.add(row.client_set_id)}
 if(scope==='live')keepLive(owner);else persistTemplate();
 const kind=button.dataset.orderKind,group=kind==='exercise'?liveGroups(owner).find(g=>g.id===button.dataset.orderId):liveGroups(owner).find(g=>g.sets.some(s=>s.index===Number(button.dataset.orderId)));
 if(!group)return null;
 const token=kind==='set'?owner.sets[Number(button.dataset.orderId)].client_set_id:group.id;
 return {scope,kind,token,owner:scope==='live'?owner.id:owner,account:data.account.id,shape:owner.sets.map(r=>r.client_set_id).join('|'),label:button.getAttribute('aria-label').replace(/^Reorder /,''),group:group.id};
}
function workoutOrderPosition(ctx,owner=workoutOrderOwner(ctx.scope)){
 if(!owner)return null;const groups=liveGroups(owner),group=groups.find(g=>g.id===ctx.group);if(!group)return null;
 if(ctx.kind==='exercise')return {from:ctx.token,index:groups.findIndex(g=>g.id===ctx.token),count:groups.length};
 const row=group.sets.find(s=>s.row.client_set_id===ctx.token);return row?{from:row.index,index:group.sets.indexOf(row),count:group.sets.length}:null;
}
function applyWorkoutOrder(ctx,to,focus=false){
 const owner=workoutOrderOwner(ctx.scope);if(!owner||data.account.id!==ctx.account||(ctx.scope==='live'?owner.id:owner)!==ctx.owner||owner.sets.map(r=>r.client_set_id).join('|')!==ctx.shape)return;
 const pos=workoutOrderPosition(ctx,owner);if(!pos||to==='delete'&&ctx.kind!=='set'||to!=='delete'&&(to===pos.index||to<0||to>=pos.count))return;
 const scroller=document.querySelector(ctx.scope==='live'?'#workout-sheet .workout-sheet-body':'#modal .template-body'),top=scroller?.scrollTop||0;
 const rows=to==='delete'?owner.sets.filter(r=>r.client_set_id!==ctx.token):reorderWorkoutRows(owner.sets,ctx.kind,pos.from,to);
 saveSetTools(ctx.scope,rows);
 const container=document.querySelector(ctx.scope==='live'?'#workout-sheet .workout-sheet-body':'#modal .template-body');if(container)container.scrollTop=top;
 if(focus){const id=ctx.kind==='set'?rows.findIndex(r=>r.client_set_id===ctx.token):ctx.token;const handle=[...document.querySelectorAll('[data-order-kind]')].find(b=>b.dataset.orderScope===ctx.scope&&b.dataset.orderKind===ctx.kind&&b.dataset.orderId===String(id));handle?.focus({preventScroll:true})}
}
function openWorkoutOrderMenu(button){const ctx=workoutOrderContext(button),pos=ctx&&workoutOrderPosition(ctx);if(!pos)return;workoutOrderMenu=ctx;actionMenu(ctx.label,`<button type="button" data-order-move="-1" ${pos.index===0?'disabled':''}>${menuIcon('up')}<span>Move up</span></button><button type="button" data-order-move="1" ${pos.index===pos.count-1?'disabled':''}>${menuIcon('down')}<span>Move down</span></button>${ctx.kind==='set'?'<button type="button" class="is-destructive" data-order-move="delete">'+menuIcon('trash')+'<span>Delete set</span></button>':''}`)}
function workoutOrderCandidates(d){if(d.ctx.kind==='exercise')return [...d.container.querySelectorAll(':scope > .template-exercise')];return [...d.section.querySelectorAll(':scope > .swipe-row')]}
function paintWorkoutOrder(d){
 const others=workoutOrderCandidates(d).filter(el=>el!==d.item);let index=others.findIndex(el=>{const b=el.getBoundingClientRect();return d.y<b.top+(d.ctx.kind==='exercise'?Math.min(70,b.height):b.height)/2});if(index<0)index=others.length;d.to=index;
 const target=others[index]||others.at(-1),box=target?.getBoundingClientRect();if(box){const base=d.dialog.getBoundingClientRect();d.marker.style.cssText=`left:${box.left-base.left}px;top:${(index<others.length?box.top:box.bottom)-base.top}px;width:${box.width}px`;d.marker.hidden=false}else d.marker.hidden=true;
 d.ghost.style.transform=`translateY(${d.y-d.startY}px)`;
}
function workoutOrderFrame(){const d=workoutOrderDrag;if(!d?.active)return;if(!d.item.isConnected){finishWorkoutOrder(true);return}const b=d.container.getBoundingClientRect(),edge=48,speed=d.y<b.top+edge?-Math.min(14,(b.top+edge-d.y)/3):d.y>b.bottom-edge?Math.min(14,(d.y-b.bottom+edge)/3):0;if(speed)d.container.scrollTop+=speed;paintWorkoutOrder(d);d.frame=requestAnimationFrame(workoutOrderFrame)}
function startWorkoutOrder(d){
 d.active=true;document.activeElement?.blur();const box=d.item.getBoundingClientRect(),base=d.dialog.getBoundingClientRect();d.ghost=document.createElement('div');d.ghost.className='workout-order-ghost';const clone=(d.ctx.kind==='exercise'?d.item.querySelector('.template-exercise-head'):d.item).cloneNode(true);clone.querySelectorAll('[id]').forEach(e=>e.removeAttribute('id'));clone.querySelectorAll('input').forEach(e=>e.setAttribute('tabindex','-1'));d.ghost.append(clone);d.ghost.setAttribute('aria-hidden','true');d.ghost.inert=true;d.ghost.style.cssText=`left:${box.left-base.left}px;top:${box.top-base.top}px;width:${box.width}px`;d.marker=document.createElement('div');d.marker.className='workout-order-marker';d.marker.setAttribute('aria-hidden','true');(d.dialog.querySelector('.live-workout')||d.dialog).append(d.ghost,d.marker);d.item.classList.add('workout-order-source');d.dialog.classList.add('is-ordering-workout');workoutOrderFrame();
}
function finishWorkoutOrder(cancel=false){const d=workoutOrderDrag;if(!d)return;workoutOrderDrag=null;cancelAnimationFrame(d.frame);d.item.classList.remove('workout-order-source');d.dialog.classList.remove('is-ordering-workout');d.ghost?.remove();d.marker?.remove();if(d.button.hasPointerCapture(d.pointer))d.button.releasePointerCapture(d.pointer);workoutOrderSuppress=performance.now()+450;if(!cancel){if(d.active)applyWorkoutOrder(d.ctx,d.to);else openWorkoutOrderMenu(d.button)}}
document.addEventListener('pointerdown',e=>{
 workoutOrderSuppress=0;const b=e.target.closest('[data-order-kind]');if(!b||e.button!==0||!e.isPrimary)return;finishWorkoutOrder(true);closeRestKeypad();const ctx=workoutOrderContext(b);if(!ctx)return;
 const section=b.closest('.template-exercise'),dialog=b.closest('dialog'),container=dialog.querySelector(ctx.scope==='live'?'.workout-sheet-body':'.template-body'),item=ctx.kind==='exercise'?section:b.closest('.swipe-row');
 if(!item||!container)return;e.preventDefault();e.stopPropagation();workoutOrderDrag={ctx,button:b,section,dialog,container,item,pointer:e.pointerId,startY:e.clientY,startX:e.clientX,y:e.clientY,active:false,frame:0};b.setPointerCapture(e.pointerId);
},true);
document.addEventListener('pointermove',e=>{const d=workoutOrderDrag;if(!d||e.pointerId!==d.pointer)return;e.preventDefault();d.y=e.clientY;if(!d.active&&Math.hypot(e.clientX-d.startX,e.clientY-d.startY)>6)startWorkoutOrder(d);if(d.active)paintWorkoutOrder(d)},{capture:true,passive:false});
document.addEventListener('pointerup',e=>{if(workoutOrderDrag?.pointer!==e.pointerId)return;e.preventDefault();e.stopPropagation();finishWorkoutOrder(false)},true);
document.addEventListener('pointercancel',e=>{if(workoutOrderDrag?.pointer===e.pointerId)finishWorkoutOrder(true)},true);
document.addEventListener('click',e=>{if(performance.now()<workoutOrderSuppress){e.preventDefault();e.stopImmediatePropagation();return}const b=e.target.closest('[data-order-kind]');if(b){openWorkoutOrderMenu(b);return}const move=e.target.closest('[data-order-move]');if(move&&workoutOrderMenu){const ctx=workoutOrderMenu,pos=workoutOrderPosition(ctx);closeDialog($('#action-sheet'));if(pos)applyWorkoutOrder(ctx,move.dataset.orderMove==='delete'?'delete':pos.index+Number(move.dataset.orderMove),true)}},true);
document.addEventListener('keydown',e=>{workoutOrderSuppress=0;if(e.key==='Escape'&&workoutOrderDrag){e.preventDefault();e.stopPropagation();finishWorkoutOrder(true);return}const b=e.target.closest('[data-order-kind]');if(!b||!['ArrowUp','ArrowDown'].includes(e.key))return;e.preventDefault();const ctx=workoutOrderContext(b),pos=ctx&&workoutOrderPosition(ctx);if(pos)applyWorkoutOrder(ctx,pos.index+(e.key==='ArrowUp'?-1:1),true)},true);
window.addEventListener('blur',()=>finishWorkoutOrder(true));
document.addEventListener('visibilitychange',()=>{if(document.hidden)finishWorkoutOrder(true)});
document.addEventListener('contextmenu',e=>{if(e.target.closest('[data-order-kind]'))e.preventDefault()});
