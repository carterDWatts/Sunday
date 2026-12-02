// Menus must not move their underlying page when native dialog focus changes.
// Resolve replaced scroll containers after a render, but never schedule a delayed
// reset that could undo the user's next scroll or intentional navigation.
function captureScrollPositions(root=document,exclude=null,descendants=true){
 const nodes=[...(root instanceof Element?[root]:[]),...(descendants?root.querySelectorAll('*'):[])];
 const positions=nodes.filter(el=>el!==exclude&&!exclude?.contains(el)&&el.getClientRects().length&&(el.scrollHeight>el.clientHeight||el.scrollWidth>el.clientWidth)).map(el=>{
  const path=[];let node=el;
  while(node instanceof Element){if(node.id){path.unshift('#'+CSS.escape(node.id));break}path.unshift(node.tagName.toLowerCase()+':nth-child('+([...node.parentElement?.children||[]].indexOf(node)+1)+')');node=node.parentElement}
  return {el,selector:path.join(' > '),top:el.scrollTop,left:el.scrollLeft};
 });
 return ()=>{for(const p of positions){const el=p.el.isConnected?p.el:document.querySelector(p.selector);if(el){el.scrollTop=p.top;el.scrollLeft=p.left}}};
}
function withStableScroll(change,root=document,exclude=null){const restore=captureScrollPositions(root,exclude);try{return change()}finally{restore()}}
function showDialog(dialog){if(dialog&&!dialog.open)withStableScroll(()=>dialog.showModal(),document,dialog)}
function closeDialog(dialog){if(dialog?.open)withStableScroll(()=>dialog.close(),document,dialog)}
function setDialogContent(dialog,html){withStableScroll(()=>{dialog.innerHTML=html},dialog)}
// Escape/platform dismissals use the native default action rather than closeDialog.
document.addEventListener('cancel',event=>{
 if(!(event.target instanceof HTMLDialogElement))return;
 const restore=captureScrollPositions(document,event.target);
 queueMicrotask(()=>{if(!event.defaultPrevented)restore()});
},true);

// Every native dialog shares backdrop dismissal, including dialogs created later.
// Route through cancel so surfaces with state (such as an active workout) can
// minimize or preserve a draft using the same behavior as the Escape key.
(() => {
  let press = null;
  function outside(event) {
    const dialog = event.target;
    if (!(dialog instanceof HTMLDialogElement) || !dialog.open) return null;
    const box = dialog.getBoundingClientRect();
    return event.clientX < box.left || event.clientX >= box.right ||
      event.clientY < box.top || event.clientY >= box.bottom ? dialog : null;
  }
  document.addEventListener('pointerdown', event => {
    const dialog = outside(event);
    press = dialog && event.isPrimary && event.button === 0
      ? {dialog, id: event.pointerId, x: event.clientX, y: event.clientY} : null;
  }, true);
  document.addEventListener('pointermove', event => {
    if (press && event.pointerId === press.id &&
        Math.hypot(event.clientX - press.x, event.clientY - press.y) > 10) press = null;
  }, true);
  document.addEventListener('pointercancel', () => { press = null; }, true);
  document.addEventListener('close', event => {
    if (press?.dialog === event.target) press = null;
  }, true);
  document.addEventListener('click', event => {
    const dialog = outside(event), started = press;
    press = null;
    if (!dialog || started?.dialog !== dialog) return;
    // Consume the backdrop tap; it must never reach a control underneath.
    event.preventDefault();
    event.stopImmediatePropagation();
    if (dialog.dispatchEvent(new Event('cancel', {cancelable: true}))) closeDialog(dialog);
  }, true);
})();

// Context menus open beside the control that was tapped, including nested menus.
let contextMenuAnchor=null;
document.addEventListener('click',event=>{
 const control=event.target.closest('button,summary');
 if(control&&!control.closest('#action-sheet'))contextMenuAnchor={control,rect:control.getBoundingClientRect()};
},true);
function positionContextMenu(dialog){
 const source=contextMenuAnchor?.control;
 const anchor=source?.getClientRects().length?source.getBoundingClientRect():contextMenuAnchor?.rect;
 const bounds=getComputedStyle(dialog),box=dialog.getBoundingClientRect();
 const left=parseFloat(bounds.left),top=parseFloat(bounds.top);
 const right=innerWidth-parseFloat(bounds.right),bottom=innerHeight-parseFloat(bounds.bottom);
 const x=anchor?anchor.left:(left+right-box.width)/2;
 let y=anchor?anchor.bottom+6:(top+bottom-box.height)/2;
 if(anchor&&y+box.height>bottom)y=anchor.top-box.height-6;
 dialog.style.setProperty('--menu-x',Math.max(0,Math.min(x,right-box.width)-left)+'px');
 dialog.style.setProperty('--menu-y',Math.max(0,Math.min(y,bottom-box.height)-top)+'px');
}

// The iOS keyboard reduces the visual viewport without resizing the layout viewport.
function updateDialogViewport(){
 const viewport=window.visualViewport;
 if(viewport){
  const {offsetLeft,offsetTop,width,height}=viewport;
  const covers={left:offsetLeft,top:offsetTop,right:innerWidth-offsetLeft-width,bottom:innerHeight-offsetTop-height};
  for(const [edge,cover] of Object.entries(covers)){
   document.documentElement.style.setProperty('--viewport-cover-'+edge,Math.max(0,cover)+'px');
  }
 }
 const menu=document.getElementById('action-sheet');
 if(menu?.open)positionContextMenu(menu);
}
updateDialogViewport();
window.addEventListener('resize',updateDialogViewport);
window.visualViewport?.addEventListener('resize',updateDialogViewport);
window.visualViewport?.addEventListener('scroll',updateDialogViewport);
