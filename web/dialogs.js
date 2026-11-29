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
 if(control&&!control.closest('#action-sheet'))contextMenuAnchor=control.getBoundingClientRect();
},true);
function positionContextMenu(dialog,anchor=contextMenuAnchor){
 const viewport=window.visualViewport,left=viewport?.offsetLeft||0,top=viewport?.offsetTop||0,width=viewport?.width||innerWidth,height=viewport?.height||innerHeight;
 const box=dialog.getBoundingClientRect(),pad=12;
 const x=anchor?Math.min(anchor.left,left+width-box.width-pad):left+(width-box.width)/2;
 let y=anchor?anchor.bottom+6:top+(height-box.height)/2;
 if(anchor&&y+box.height>top+height-pad)y=anchor.top-box.height-6;
 dialog.style.left=Math.max(left+pad,Math.min(x,left+width-box.width-pad))+'px';
 dialog.style.top=Math.max(top+pad,Math.min(y,top+height-box.height-pad))+'px';
}
function repositionContextMenu(){const d=document.getElementById('action-sheet');if(d?.open)positionContextMenu(d)}
window.addEventListener('resize',repositionContextMenu);
window.visualViewport?.addEventListener('resize',repositionContextMenu);
