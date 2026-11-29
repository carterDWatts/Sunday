/* One compact connection surface; recorded runs stay separate from lifting. */
window.sundayStrava = (() => {
 let poll=null, generation=0;
 const duration=seconds=>{const s=Math.round(seconds);return Math.floor(s/60)+':'+String(s%60).padStart(2,'0')};
 function accountRow(connection){
  if(!connection?.available)return '';
  return `<section class="account-group"><h2>Connections</h2><button type="button" class="settings-link" data-strava-open><span>Strava</span><span class="strava-status">${connection.connected?'Connected':'Reconnect'} <span aria-hidden="true">›</span></span></button></section>`;
 }
 function content(connection){
  const status=!connection.connected?'Reconnect Strava':connection.error|| (connection.syncing?'Syncing…':connection.automatic?'Automatic imports on':'Automatic imports pending');
  const rows=(connection.activities||[]).map(run=>{
   const distance=distanceValue(run.distance_m,'m'),pace=distance>0?duration(run.moving_seconds/distance)+' /'+distanceUnit():null;
   return `<li><div>${E(run.name)}</div><small>${E(dateLabel(run.date))}</small><div class="strava-metrics"><span>${num(distance)} ${distanceUnit()}</span><span>${duration(run.moving_seconds)}</span>${pace?`<span>${pace}</span>`:''}</div><a href="https://www.strava.com/activities/${encodeURIComponent(run.source_id)}" target="_blank" rel="noopener noreferrer">View on Strava</a></li>`;
  }).join('');
  return `<section class="strava-connection"><div class="strava-connection-status" role="status">${E(status)}</div><div class="strava-sync-row"><small>${connection.last_sync?'Last synced '+E(new Date(connection.last_sync*1000).toLocaleTimeString([], {hour:'numeric',minute:'2-digit'})):'Not synced yet'}</small><button type="button" class="btn secondary small" data-strava-sync ${!connection.connected||connection.syncing?'disabled':''}>Sync now</button></div><h3>Runs <span class="strava-count">${connection.count||0}</span></h3><small>Last ${connection.history_days||90} days</small>${rows?`<ul class="strava-runs">${rows}</ul>`:'<div class="strava-empty">No runs</div>'}</section>`;
 }
 async function open(){
  const account=data?.account.id,token=++generation;
  const connection=await request('/api/strava');
  if(token!==generation||account!==data?.account.id)return;
  if(!connection.available)throw new Error('Strava is not connected to this account.');
  data.strava=connection;
  modal('Strava',content(connection));
  const section=$('.strava-connection');section.dataset.account=account;
  if(connection.syncing)watch(section,account,token);
 }
 function watch(section,account,token){
  clearTimeout(poll);
  poll=setTimeout(async()=>{
   if(token!==generation||!section.isConnected||!$('#modal').open||account!==data?.account.id)return;
   try{
    const connection=await request('/api/strava');
    if(token!==generation||!section.isConnected||!$('#modal').open||account!==data?.account.id)return;
    data.strava=connection;
    const container=document.createElement('div');container.innerHTML=content(connection);
    withStableScroll(()=>{section.innerHTML=container.firstElementChild.innerHTML},$('#modal'));
    if(connection.syncing)watch(section,account,token);
   }catch{}
  },1500);
 }
 document.addEventListener('click',async event=>{
  const button=event.target.closest('[data-strava-open],[data-strava-sync]');
  if(!button||button.disabled)return;
  event.preventDefault();
  try{
   if(button.hasAttribute('data-strava-open'))await open();
   else{
    const section=button.closest('.strava-connection'),account=section?.dataset.account;
    if(!account||account!==data?.account.id)return;
    button.disabled=true;
    await request('/api/strava/sync',{account_id:account});
    if(section.isConnected&&account===data?.account.id){section.querySelector('[role=status]').textContent='Syncing…';watch(section,account,generation)}
   }
  }catch(error){button.disabled=false;toast(error.message,true)}
 });
 document.addEventListener('close',event=>{if(event.target.id==='modal'){generation++;clearTimeout(poll)}},true);
 return {accountRow};
})();
