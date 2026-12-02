// Voice shares the normal account-local outbox and chat history. Audio is ephemeral.
window.SundayVoice=(()=>{
 let session=null,account=null,ready=false,muted=false,speaking=false,transcript='',level=0;
 let queued=[],waiting=null,audioTurn=null,clips=0,audioEpoch=0,sending=false,loadingSpeech=false,lastTheme=null;
 const skipped=new Set();
 const icon='<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="9" y="3" width="6" height="12" rx="3"/><path d="M6 10v2a6 6 0 0 0 12 0v-2M12 18v3m-3 0h6"/></svg>';
 function command(command,extra={}){if(session)window.webkit?.messageHandlers?.sunday.postMessage({action:'voice',session,command,...extra})}
 function button(){return window.sundayNativeVoice?`<button type="button" class="voice-button" data-voice="start" aria-label="Start voice conversation">${icon}</button>`:''}
 function panel(){return '<div class="voice-strip" hidden aria-label="Voice conversation"><span class="voice-indicator" aria-hidden="true"></span><div class="voice-copy"><span class="voice-status" role="status"></span><span class="voice-transcript"></span></div><button type="button" data-voice="mute" aria-label="Mute microphone">Mute</button><button type="button" data-voice="stop" aria-label="End voice conversation">End</button></div>'}
 function paint(){
  const strip=document.querySelector('.voice-strip'),button=document.querySelector('.voice-button');
  if(button){button.hidden=!!session;button.disabled=!data?.account||!chatState.enabled}
  if(!strip)return;strip.hidden=!session;if(!session)return;
  strip.dataset.state=muted?'muted':speaking?'speaking':waiting||sending||loadingSpeech?'thinking':'listening';
  strip.style.setProperty('--voice-level',String(1+Math.min(1,level)*.4));
  const statusText=!ready?'Connecting…':muted?'Microphone muted':speaking?'Speaking':waiting||sending||loadingSpeech?'Thinking…':'Listening';
  const statusNode=strip.querySelector('.voice-status');if(statusNode.textContent!==statusText)statusNode.textContent=statusText;
  const transcriptText=transcript||queued.map(q=>q.message).join(' '),transcriptNode=strip.querySelector('.voice-transcript');if(transcriptNode.textContent!==transcriptText)transcriptNode.textContent=transcriptText;
  const mute=strip.querySelector('[data-voice=mute]');mute.textContent=muted?'Unmute':'Mute';mute.setAttribute('aria-label',muted?'Unmute microphone':'Mute microphone');mute.setAttribute('aria-pressed',String(muted));
 }
 function start(){
  if(session||!window.sundayNativeVoice||!data?.account||!chatState.enabled)return;
  session=crypto.randomUUID();account=data.account.id;lastTheme=data.settings.theme;ready=false;muted=false;speaking=false;queued=[];waiting=null;audioTurn=null;clips=0;skipped.clear();
  dismissChatKeyboard();command('start');paint();
 }
 function stop(){
  if(!session)return;command('stop');session=null;account=null;++audioEpoch;queued=[];waiting=null;audioTurn=null;clips=0;loadingSpeech=false;ready=false;speaking=false;transcript='';paint();
 }
 function interrupt(){
  ++audioEpoch;clips=0;loadingSpeech=false;speaking=false;
  if(waiting)skipped.add(waiting);if(audioTurn)skipped.add(audioTurn);audioTurn=null;
 }
 function receive(event){
  if(!session||event.session!==session)return;
  if(event.type==='state'){
   if(ready&&!event.active){stop();return}
   ready=event.ready;muted=event.muted;speaking=event.speaking;transcript=event.transcript||'';level=event.level||0;
  }else if(event.type==='ended'){stop();return}
  else if(event.type==='interrupt')interrupt();
  else if(event.type==='clipFinished')clips=Math.max(0,clips-1);
  else if(event.type==='error'){toast(event.message||'Voice couldn’t connect.',true);stop();return}
  else if(event.type==='utterance'){
   const text=String(event.text||'').trim().slice(0,8000);if(!text)return;
   interrupt();command('silence');transcript='';
   if(['stop','quiet','stop talking','wait','hold on'].includes(text.toLowerCase().replace(/[^a-z ]/g,'').trim())){command('finished');paint();return}
   const req={request_id:uid(),message:text,attachment_ids:[],started_at:Date.now()};
   if(chatDraftContext&&!chatDraft.trim()&&!chatPhotos.length&&!chatEditing){
    req.chat_context=chatDraftContext;chatDraftContext=null;persistChatDraft();
   }
   queued.push(req);
   void pump();
  }
  paint();
 }
 const delay=ms=>new Promise(resolve=>setTimeout(resolve,ms));
 async function readReply(turn){
  const activeSession=session,epoch=++audioEpoch;audioTurn=turn.id;clips=0;loadingSpeech=true;
  try{
   for(let index=0;index<200;index++){
    while(session===activeSession&&audioEpoch===epoch&&clips>=2)await delay(100);
    if(session!==activeSession||audioEpoch!==epoch)return;
    const part=await request('/api/voice/speech',{turn_id:turn.id,index});
    if(session!==activeSession||audioEpoch!==epoch)return;
    loadingSpeech=false;++clips;command('audio',{audio:part.audio,text:part.text});
    if(part.last){command('finished');return}
   }
  }catch(error){if(session===activeSession&&audioEpoch===epoch){loadingSpeech=false;command('finished');toast('Speech couldn’t play. The reply is still in chat.',true)}}
 }
 async function pump(){
  if(!session)return;
  if(!data?.account||data.account.id!==account||view!=='chat'||(document.hidden&&ready)){stop();return}
  if(data.settings.theme!==lastTheme){interrupt();command('silence');command('finished');lastTheme=data.settings.theme}
  if(waiting){
   const turn=chatState.turns.find(t=>t.id===waiting);
   if(turn&&!['pending','queued'].includes(turn.status)){
    const skip=skipped.has(waiting)||queued.length;waiting=null;
    if(turn.status==='complete'&&!turn.save_error&&!skip&&turn.assistant?.trim())void readReply(turn);
    else command('finished');
   }
  }
  if(sending||waiting||!queued.length||chatState.turns.some(t=>t.status==='pending')||localStorage.getItem(chatOutboxKey())){paint();return}
  const req=queued.shift(),activeAccount=account,activeSession=session;waiting=req.request_id;sending=true;command('thinking');
  queueChatRequest(req);addQueuedChatTurn(req);render({chatEnd:true});
  try{await flushChatOutbox(activeAccount);if(session===activeSession)await syncChat()}
  catch(error){if(session===activeSession){toast(error.message,true);stop()}}
  finally{sending=false;paint()}
 }
 document.addEventListener('click',event=>{
  const action=event.target.closest('[data-voice]')?.dataset.voice;if(!action)return;
  if(action==='start')start();else if(action==='stop')stop();else if(action==='mute'){muted=!muted;command('mute',{muted});paint()}
 });
 document.addEventListener('visibilitychange',()=>{if(document.hidden&&ready)stop()});
 window.addEventListener('pagehide',stop);
 setInterval(()=>{if(typeof data==='undefined')return;void pump();paint()},250);
 return {button,panel,start,stop,receive};
})();
