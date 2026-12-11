window.sundayBodySpec = (() => {
 function chatButton(turn) {
  if (data.bodyspec?.connected) {
   return turn.bodyspec_requested ? '<button type="button" class="btn secondary small" data-bodyspec="import">Import latest scan</button>' : '';
  }
  return '<button type="button" class="btn secondary small" data-bodyspec="connect">Connect BodySpec</button>';
 }

 function accountRow(provider) {
  return provider?.available ? `<button type="button" class="settings-link" data-bodyspec="${provider.connected ? 'manage' : 'connect'}"><span>BodySpec</span><span class="strava-status">${provider.connected ? 'Connected' : 'Connect'} <span aria-hidden="true">›</span></span></button>` : '';
 }

 async function finish(params) {
  try {
   if (!params.get('code')) throw new Error('BodySpec sign-in was cancelled.');
   const status = await request('/api/bodyspec/finish', {state: params.get('bodyspec'), code: params.get('code')});
   if (data) {
    data.bodyspec = status;
    render();
   }
   toast('BodySpec connected.');
  } catch (error) { toast(error.message, true); }
 }

 document.addEventListener('click', async event => {
  const button = event.target.closest('[data-bodyspec]');
  if (!button || button.disabled) return;
  button.disabled = true;
  try {
   const action = button.dataset.bodyspec;
   if (action === 'import') {
    const account = data.account.id;
    const req = {request_id: uid(), message: button.textContent, attachment_ids: [], started_at: Date.now()};
    queueChatRequest(req, account); addQueuedChatTurn(req); chatNotificationCommand('sent');
    render({chatEnd:true});
    await flushChatOutbox(account);
    if (data?.account.id === account) await syncChat();
   } else if (action === 'manage') {
    modal('BodySpec', '<button type="button" class="settings-link" data-bodyspec="disconnect">Disconnect BodySpec</button>');
   } else if (action === 'disconnect') {
    const account = data.account.id;
    const status = await request('/api/bodyspec/disconnect', {account_id: account});
    if (data?.account.id !== account) return;
    data.bodyspec = status;
    closeDialog($('#modal')); render();
   } else {
    const native = !!window.webkit?.messageHandlers?.sunday;
    if (native && !window.sundayNativeBodySpec) throw new Error('Update Sunday in TestFlight to connect BodySpec.');
    const account = data.account.id;
    const {url} = await request('/api/bodyspec/start', {account_id: account, native});
    if (data?.account.id !== account) return;
    if (native) window.webkit.messageHandlers.sunday.postMessage({action:'bodyspec', url});
    else location.assign(url);
   }
  } catch (error) { toast(error.message, true); }
  finally { button.disabled = false; }
 });
 return {accountRow, chatButton, finish};
})();
