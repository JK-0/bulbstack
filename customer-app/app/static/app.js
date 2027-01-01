const $ = id => document.getElementById(id);
const toHex = c => '#' + c.map(v => v.toString(16).padStart(2, '0')).join('');
const toRgb = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16));
const cards = new Map();
let token = sessionStorage.getItem('token');

const say = text => { $('status').textContent = text; };

async function api(method, path, body) {
  const headers = {};
  if (token) headers.Authorization = 'Bearer ' + token;
  if (body) headers['Content-Type'] = 'application/json';
  const res = await fetch('/v1' + path, { method, headers, body: body && JSON.stringify(body) });
  const text = await res.text();
  const data = text ? JSON.parse(text) : null;
  if (res.status === 401 && token) setToken(null);
  if (!res.ok) throw new Error(typeof data?.detail === 'string' ? data.detail : 'Check what you entered.');
  return data;
}

function setToken(value) {
  token = value;
  if (value) sessionStorage.setItem('token', value); else sessionStorage.removeItem('token');
  $('signin').hidden = !!value;
  $('home').hidden = !value;
  cards.clear();
  $('bulbs').replaceChildren();
  if (value) refresh();
}

const attempt = fn => async (...args) => {
  try { say(''); await fn(...args); } catch (e) { say(e.message); }
};

function addCard(id) {
  const el = $('bulb').content.cloneNode(true).firstElementChild;
  const q = s => el.querySelector(s);
  const card = { el, q, state: null, touched: 0 };
  const send = attempt(changes => {
    card.touched = Date.now();
    Object.assign(card.state, changes);
    draw(card);
    return api('POST', `/devices/${id}/state`, changes);
  });
  q('.power').onclick = () => send({ on: !card.state.on });
  q('.brightness').onchange = e => send({ brightness: +e.target.value });
  q('.kelvin').onchange = e => send({ mode: 'white', kelvin: +e.target.value });
  q('.color').onchange = e => send({ mode: 'color', color: toRgb(e.target.value) });
  q('.remove').onclick = attempt(async () => {
    if (!confirm('Remove this bulb from your account?')) return;
    await api('DELETE', '/devices/' + id);
    await refresh();
  });
  $('bulbs').append(el);
  cards.set(id, card);
  return card;
}

function draw({ q, state }) {
  if (!state) return;
  q('.power').textContent = state.on ? 'On' : 'Off';
  q('.power').setAttribute('aria-pressed', state.on);
  q('.brightness').value = state.brightness;
  q('.kelvin').value = state.kelvin;
  q('.color').value = toHex(state.color);
}

async function refresh() {
  const list = await api('GET', '/devices');
  for (const [id, card] of cards) {
    if (!list.some(d => d.id === id)) { card.el.remove(); cards.delete(id); }
  }
  for (const d of list) {
    const card = cards.get(d.id) || addCard(d.id);
    card.q('h2').textContent = `${d.name} (${d.id})`;
    card.q('.offline').hidden = d.online;
    card.q('fieldset').disabled = !d.online || !d.state;
    // Give the bulb time to report back before overwriting what was just set.
    if (Date.now() - card.touched > 2500 && !card.el.contains(document.activeElement?.closest('input'))) {
      card.state = d.state;
      draw(card);
    }
  }
  $('add').open ||= !list.length;
  const claim = sessionStorage.getItem('claim');
  if (claim) {  // scanned a QR code, maybe before signing in
    sessionStorage.removeItem('claim');
    [$('claim').elements.id.value, $('claim').elements.code.value] = claim.split('.');
    $('add').open = true;
    say('Check the details, then choose Add.');
  }
}

$('signin').onsubmit = attempt(async e => {
  e.preventDefault();
  const form = Object.fromEntries(new FormData(e.target));
  const result = await api('POST', '/' + (e.submitter?.value || 'login'), form);
  e.target.reset();
  if (result.token) setToken(result.token); else say(result.message);
});
$('forgot').onclick = attempt(async () => {
  const email = $('signin').elements.email;
  if (!email.reportValidity()) return;
  say((await api('POST', '/password/forgot', { email: email.value })).message);
});
$('reset').onsubmit = attempt(async e => {
  e.preventDefault();
  await api('POST', '/password/reset', { token: linkToken, password: e.target.elements.password.value });
  e.target.reset();
  $('reset').hidden = true;
  setToken(null);
  say('Password saved. Sign in with it.');
});
$('change').onsubmit = attempt(async e => {
  e.preventDefault();
  await api('POST', '/password/change', Object.fromEntries(new FormData(e.target)));
  e.target.reset();
  say('Password changed. Your other devices are signed out.');
});
$('export').onclick = attempt(async () => {
  const link = document.createElement('a');
  link.href = URL.createObjectURL(new Blob([JSON.stringify(await api('GET', '/account/export'), null, 2)]));
  link.download = 'smart-bulb-data.json';
  link.click();
  URL.revokeObjectURL(link.href);
});
$('delete').onclick = attempt(async () => {
  if (!confirm('Delete your account and remove all your bulbs from it?')) return;
  await api('DELETE', '/account');
  setToken(null);
  say('Account deleted.');
});
$('claim').onsubmit = attempt(async e => {
  e.preventDefault();
  await api('POST', '/devices', Object.fromEntries(new FormData(e.target)));
  e.target.reset();
  $('add').open = false;
  await refresh();
});
$('signout').onclick = attempt(async () => { await api('POST', '/logout'); setToken(null); });

// Links in emails look like /#verify=TOKEN and /#reset=TOKEN.
// The QR code on a bulb opens /#claim=ID.CODE
const [linkKind, linkToken] = location.hash.slice(1).split('=');
if (linkToken) history.replaceState(null, '', '/');
if (linkKind === 'claim' && linkToken) sessionStorage.setItem('claim', linkToken);
if (linkKind === 'reset' && linkToken) {
  $('reset').hidden = false;
} else {
  setToken(token);
  if (linkKind === 'verify' && linkToken) {
    attempt(async () => {
      await api('POST', '/email/verify', { token: linkToken });
      say('Email confirmed. You can sign in now.');
    })();
  }
}
setInterval(() => { if (token && !document.hidden) refresh().catch(e => say(e.message)); }, 2000);
