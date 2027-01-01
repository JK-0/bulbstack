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
}

$('signin').onsubmit = attempt(async e => {
  e.preventDefault();
  const form = Object.fromEntries(new FormData(e.target));
  const { token: value } = await api('POST', '/' + (e.submitter?.value || 'login'), form);
  e.target.reset();
  setToken(value);
});
$('claim').onsubmit = attempt(async e => {
  e.preventDefault();
  await api('POST', '/devices', Object.fromEntries(new FormData(e.target)));
  e.target.reset();
  $('add').open = false;
  await refresh();
});
$('signout').onclick = attempt(async () => { await api('POST', '/logout'); setToken(null); });

setToken(token);
setInterval(() => { if (token && !document.hidden) refresh().catch(e => say(e.message)); }, 2000);
