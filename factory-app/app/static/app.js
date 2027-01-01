const $ = id => document.getElementById(id);
const form = el => Object.fromEntries(new FormData(el));
let token = sessionStorage.getItem('staff');
let open = null;  // the batch shown in detail

const say = text => { $('status').textContent = text; };

async function request(method, path, body) {
  const headers = {};
  if (token) headers.Authorization = 'Bearer ' + token;
  if (body) headers['Content-Type'] = 'application/json';
  const res = await fetch('/v1' + path, { method, headers, body: body && JSON.stringify(body) });
  if (res.ok) return res;
  if (res.status === 401 && token) setToken(null);
  const data = await res.json().catch(() => null);
  throw new Error(typeof data?.detail === 'string' ? data.detail : 'Check what you entered.');
}
const api = async (...args) => {
  const text = await (await request(...args)).text();
  return text ? JSON.parse(text) : null;
};
const attempt = fn => async event => {
  event?.preventDefault?.();
  const button = event?.submitter || event?.target;
  if (button instanceof HTMLButtonElement) button.disabled = true;
  try { say(''); await fn(event); } catch (e) { say(e.message); }
  if (button instanceof HTMLButtonElement) button.disabled = false;
};

function setToken(value) {
  token = value;
  if (value) sessionStorage.setItem('staff', value); else sessionStorage.removeItem('staff');
  $('signin').hidden = !!value;
  $('home').hidden = $('signout').hidden = !value;
  open = null;
  $('detail').hidden = true;
  if (value) attempt(refresh)();
}

function row(cells, buttons = []) {
  const tr = document.createElement('tr');
  for (const text of cells) tr.insertCell().textContent = text;
  const last = tr.insertCell();
  for (const [text, action, disabled] of buttons) {
    const b = document.createElement('button');
    b.textContent = text;
    b.disabled = !!disabled;
    b.onclick = attempt(action);
    last.append(b);
  }
  return tr;
}

async function refresh() {
  const batches = await api('GET', '/batches');
  $('empty').hidden = batches.length > 0;
  $('batches').replaceChildren(...batches.map(b => {
    return row([b.id, b.model, new Date(b.created_at).toLocaleDateString(), b.total, b.tested, b.ready, b.added, b.blocked], [
      ['Show', () => showBatch(b.id)],
      ['Mark ready', async () => {
        const { marked } = await api('POST', `/batches/${b.id}/ready`);
        await refresh();
        say(marked ? `${marked} bulbs are ready to sell.` : 'No newly tested bulbs in this batch.');
      }],
    ]);
  }));
  if (open) await showBatch(open);
}

const STATUS = b => b.status === 'blocked' ? 'Blocked' : b.added ? 'With a customer'
  : b.status === 'ready' ? 'Ready to sell' : b.tested ? 'Tested' : 'Not tested';

function showBulbs(title, bulbs) {
  $('detail').hidden = false;
  $('detail-title').textContent = title;
  $('bulbs').replaceChildren(...bulbs.map(b => row(
    [b.id, STATUS(b), b.online ? 'Yes' : 'No', b.firmware || '-'],
    [['Block', async () => {
      if (!confirm(`Block ${b.id} for good? It will stop working online and can't be unblocked.`)) return;
      await api('POST', `/bulbs/${b.id}/block`);
      await refresh();
      if (!open) showBulbs(title, [await api('GET', '/bulbs/' + b.id)]);
      say(b.id + ' is blocked.');
    }, b.status === 'blocked']])));
}
async function showBatch(id) {
  const bulbs = await api('GET', `/batches/${id}/bulbs`);
  open = id;
  showBulbs(`Batch ${id}`, bulbs);
}

$('register').onsubmit = attempt(async e => {
  const { model, count } = form(e.target);
  const res = await request('POST', '/batches', { model, count: +count });
  const link = document.createElement('a');
  link.href = URL.createObjectURL(await res.blob());
  link.download = res.headers.get('Content-Disposition').match(/filename="(.+)"/)[1];
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 60000);
  await refresh();
  say(`${count} bulbs registered. Keep ${link.download} safe: it can't be downloaded again.`);
});
$('find').onsubmit = attempt(async e => {
  const id = form(e.target).id.trim().toLowerCase();
  const bulb = await api('GET', '/bulbs/' + encodeURIComponent(id));
  open = null;
  showBulbs(bulb.batch_id ? `${id}, batch ${bulb.batch_id}` : id, [bulb]);
  $('detail').scrollIntoView();
});

async function showStaff() {
  const people = await api('GET', '/staff');
  $('staff').replaceChildren(...people.map(p => {
    const li = document.createElement('li');
    const remove = document.createElement('button');
    remove.textContent = 'Remove';
    remove.onclick = attempt(async () => {
      if (!confirm(`Remove ${p.email}?`)) return;
      await api('DELETE', '/staff/' + p.id);
      await showStaff();
    });
    li.append(p.email + (p.active ? ' ' : ' (invited) '), remove);
    return li;
  }));
}
$('people').ontoggle = attempt(() => $('people').open && showStaff());
$('invite').onsubmit = attempt(async e => {
  const { message } = await api('POST', '/staff', form(e.target));
  e.target.reset();
  await showStaff();
  say(message);
});
$('history').ontoggle = attempt(async () => {
  if (!$('history').open) return;
  $('audit').replaceChildren(...(await api('GET', '/audit')).map(a =>
    row([new Date(a.at).toLocaleString(), a.who, a.action, a.detail])));
});

$('signin').onsubmit = attempt(async e => {
  const result = await api('POST', '/login', form(e.target));
  e.target.reset();
  setToken(result.token);
});
$('signout').onclick = attempt(async () => { await api('POST', '/logout'); setToken(null); });

// An invitation link looks like /#invite=TOKEN
const [kind, invite] = location.hash.slice(1).split('=');
if (kind === 'invite' && invite) {
  history.replaceState(null, '', '/');
  attempt(async () => {
    try {
      const info = await api('POST', '/invite/open', { token: invite });
      $('join-email').textContent = info.email;
      $('secret').textContent = info.secret;
      $('qr').append(document.importNode(new DOMParser().parseFromString(info.qr_svg, 'text/html').querySelector('svg'), true));
      $('join').hidden = false;
    } catch (e) { setToken(token); throw e; }
  })();
  $('join').onsubmit = attempt(async e => {
    const result = await api('POST', '/invite/accept', { token: invite, ...form(e.target) });
    $('join').hidden = true;
    setToken(result.token);
  });
} else {
  setToken(token);
}
setInterval(() => { if (token && !document.hidden) refresh().catch(e => say(e.message)); }, 5000);
