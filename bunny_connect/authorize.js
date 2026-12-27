'use strict';
// Stay out of the main app. No dashboard, history, or connection key is loaded here.
const login = document.querySelector('#login');
const google = document.querySelector('#google');
const decision = document.querySelector('#decision');
const allow = decision.querySelector('[value="approve"]');
const access = document.querySelector('#access');
const error = document.querySelector('#error');
const params = new URLSearchParams(location.search);
for (const [name, value] of params) {
  const field = document.createElement('input');
  field.type = 'hidden';
  field.name = name;
  field.value = value;
  decision.append(field);
}

function showError(message) {
  error.textContent = message;
  error.hidden = false;
}
function signIn() {
  access.hidden = allow.hidden = true;
  login.hidden = false;
}
async function request(action) {
  const body = new URLSearchParams(params);
  body.set('decision', action);
  const response = await fetch(decision.action, {method: 'POST', body});
  if (!response.ok) throw new Error();
  return response.json();
}
async function prepare() {
  // A same-origin request picks up Sunday's Strict cookie after an external launch.
  const account = await request('prepare');
  google.hidden = !account.google;
  decision.hidden = false;
  if (!account.signed_in) return signIn();
  document.querySelector('#username').textContent = account.username;
  decision.elements.consent.value = account.consent;
  login.hidden = true;
  access.hidden = allow.hidden = false;
}

google.onclick = async () => {
  google.disabled = true;
  try {
    location.assign((await request('google')).url);
  } catch {
    google.disabled = false;
    showError('Google sign-in failed. Try again.');
  }
};
document.querySelector('#switch').onclick = () => {
  signIn();
  login.elements.username.focus();
};
login.onsubmit = async event => {
  event.preventDefault();
  const submit = login.querySelector('button');
  if (submit.disabled) return;
  submit.disabled = true;
  error.hidden = true;
  try {
    const response = await fetch(login.action, {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(Object.fromEntries(new FormData(login)))
    });
    if (!response.ok) return showError((await response.json()).error);
    login.reset();
    await prepare();
    if (!login.hidden) showError('Allow cookies to sign in to Sunday.');
  } catch {
    showError('Couldn’t reach Sunday. Try again.');
  } finally {
    submit.disabled = false;
  }
};
window.addEventListener('pageshow', event => {
  if (event.persisted) location.reload();
});
if (location.hash === '#google_error=1') showError('Google sign-in failed. Try again.');
prepare().catch(() => showError('Couldn’t load your account. Reconnect from Bunny Man.'));
