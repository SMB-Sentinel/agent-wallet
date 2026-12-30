'use strict';

const find = (id) => document.getElementById(id);
const currency = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' });
const tokens = new Map();
const accounts = new Map();
const roles = ['buyer', 'receiver', 'supplier1', 'supplier2', 'supplier3',
  'agent', 'reviewer', 'worker', 'auditor'];
const roleName = {
  buyer: 'Buyer', receiver: 'Receiver', supplier1: 'Supplier', agent: 'Agent',
  reviewer: 'Reviewer', worker: 'Settlement worker',
};

let workflow = [];
let stepIndex = 0;
let results = new Map();
let lastRequest = null;
let busy = false;

function message(text) {
  find('message').textContent = text;
}

async function api(path, { token, data } = {}) {
  const headers = {};
  if (token) headers.Authorization = 'Bearer ' + token;
  if (data !== undefined) headers['Content-Type'] = 'application/json';
  const response = await fetch(path, {
    method: data === undefined ? 'GET' : 'POST',
    headers,
    body: data === undefined ? undefined : JSON.stringify(data),
  });
  const value = await response.json();
  if (!response.ok) throw new Error(value.error);
  return value;
}

async function login(username, password) {
  const { token } = await api('/api/login', { data: { username, password } });
  tokens.set(username, token);
  return token;
}

async function tokenFor(role) {
  if (tokens.has(role)) return tokens.get(role);
  if (!accounts.has(role)) throw new Error('Sign in with the required demo account first.');
  return login(role, accounts.get(role));
}

function startCase() {
  if (busy) return;
  const run = crypto.randomUUID().slice(0, 8).toUpperCase();
  const kind = find('scenario').value;
  const po = 'PO-' + run;
  const sku = kind === 'service' ? 'CLEANING' : 'APPLES';
  const billedPrice = kind === 'variance' ? 204 : 200;
  const order = {
    po, supplier: 1, currency: 'USD', lines: [{ sku, qty: 10, unit: 200 }],
    price_bps: kind === 'variance' ? 100 : 0,
    extra_cents: kind === 'variance' ? 50 : 0,
  };
  const receipt = (n, qty) => ({
    po, receipt: 'GR-' + run + '-' + n, kind: kind === 'service' ? 'service' : 'goods',
    lines: [{ sku, qty }],
  });
  const bill = (n, qty) => ({
    po, supplier: 1, currency: 'USD', invoice: 'INV-' + run + '-' + n,
    lines: [{ sku, qty, unit: billedPrice }], total: qty * billedPrice,
  });
  const step = (id, title, description, role, operation, build) => ({
    id, title, description, role, operation, build: typeof build === 'function' ? build : () => build,
  });
  const filing = (n, qty) => step('file' + n, 'File supplier invoice',
    'This separate account files the authoritative copy of the invoice.', 'supplier1', 'file', bill(n, qty));
  const submit = (id, n, qty, explanation = 'Check this invoice against the authorized order and recorded delivery.') =>
    step(id, 'Submit payment request', explanation, 'agent', 'submit', bill(n, qty));
  const settle = (n, source) => step('settle' + n, 'Settle mock payment',
    'The worker receives the reservation ID. The wallet supplies the amount and destination.',
    'worker', 'settle', () => ({ payment: results.get(source)?.payment ?? '' }));
  workflow = [
    step('order', 'Authorize purchase order', 'The buyer sets the supplier, quantities, and price tolerance.',
      'buyer', 'order', order),
    step('receipt1', kind === 'service' ? 'Record service completion' : 'Record goods receipt',
      'The receiver confirms completed units.', 'receiver', 'receive', receipt(1, kind === 'split' ? 4 : 10)),
  ];
  if (kind === 'unfiled') {
    workflow.push(submit('unfiled', 1, 10, 'The bill matches the purchase and delivery. The supplier has never filed it.'));
  } else if (kind === 'split') {
    workflow.push(filing(1, 4), submit('submit1', 1, 4), settle(1, 'submit1'),
      filing(2, 6), submit('early', 2, 6, 'The supplier filed the remaining units before the second delivery.'),
      step('receipt2', 'Record second delivery', 'The receiver confirms the remaining units.',
        'receiver', 'receive', receipt(2, 6)),
      submit('submit2', 2, 6, 'Recheck the held invoice now that the second delivery is recorded.'),
      settle(2, 'submit2'));
  } else {
    workflow.push(filing(1, 10), submit('submit1', 1, 10));
    if (kind === 'variance') {
      workflow.push(step('review', 'Approve price exception',
        'The price is outside tolerance and within the authorized purchase value.',
        'reviewer', 'review', () => ({ ref: results.get('submit1')?.id ?? 0, allow: true,
          note: 'Buyer confirmed the revised price against the authorized order ceiling.' })),
      settle(1, 'review'));
    } else {
      workflow.push(settle(1, 'submit1'));
    }
  }
  results = new Map();
  lastRequest = null;
  selectStep(0);
}

function displayOutcome(value) {
  const box = find('outcome');
  box.hidden = !value;
  if (!value) return;
  box.className = 'outcome ' + ({
    'APPROVE': 'approve', 'REJECT': 'reject', 'REQUIRE HUMAN REVIEW': 'review',
  }[value.decision] ?? '');
  find('decision').textContent = value.decision;
  find('decision-meta').textContent = 'Audit #' + value.id;
  find('explanation').textContent = value.explanation;
  find('gate-answer').hidden = !value.gate;
  find('gate-answer').textContent = value.gate ?? '';
}

function renderSteps() {
  const list = find('steps');
  list.replaceChildren();
  workflow.forEach((step, index) => {
    const row = document.createElement('li');
    const button = document.createElement('button');
    button.type = 'button';
    button.textContent = step.title;
    if (index === stepIndex) button.setAttribute('aria-current', 'step');
    if (results.has(step.id)) {
      const mark = document.createElement('span');
      mark.textContent = { 'APPROVE': 'Done', 'REJECT': 'Refused',
        'REQUIRE HUMAN REVIEW': 'Held' }[results.get(step.id).decision];
      button.append(mark);
    }
    button.addEventListener('click', () => { if (!busy) selectStep(index); });
    row.append(button);
    list.append(row);
  });
}

function selectStep(index) {
  stepIndex = index;
  const step = workflow[index];
  find('step-title').textContent = step.title;
  find('step-description').textContent = step.description;
  find('assigned-role').textContent = roleName[step.role];
  find('username').value = step.role;
  find('password').value = '';
  find('payload').value = JSON.stringify(step.build(), null, 2);
  find('next').disabled = index === workflow.length - 1;
  find('retry').disabled = lastRequest === null;
  displayOutcome(results.get(step.id));
  renderSteps();
  message('');
}

async function refresh() {
  if (!(tokens.has('auditor') || accounts.has('auditor'))) return;
  const token = await tokenFor('auditor');
  const state = await api('/api/status', { token });
  find('remaining').textContent = currency.format(state.remaining / 100);
  find('pending').textContent = currency.format(state.pending / 100);
  find('settled').textContent = currency.format(state.net / 100);
  const rows = find('audit-rows');
  rows.replaceChildren();
  if (!state.events.length) {
    const status = rows.insertRow().insertCell();
    status.colSpan = 5;
    status.textContent = 'Wallet ready. Run a workflow step to record the first decision.';
  }
  for (const event of state.events.slice(-15).reverse()) {
    const row = rows.insertRow();
    for (const value of [event.answer.id, event.actor || 'Guest', event.operation,
      event.answer.decision, event.answer.explanation]) {
      row.insertCell().textContent = value;
    }
  }
}

async function perform(request) {
  if (busy) return;
  busy = true;
  lastRequest = request;
  find('submit-action').disabled = true;
  find('retry').disabled = true;
  find('scenario').disabled = true;
  message('');
  try {
    const token = await tokenFor(request.role);
    const value = await api('/api/action', { token, data: request.data });
    if (value.reason === 'authenticate') tokens.delete(request.role);
    results.set(request.step, value);
    displayOutcome(value);
    renderSteps();
    await refresh();
  } catch (error) {
    message(error.message);
  } finally {
    busy = false;
    find('submit-action').disabled = false;
    find('retry').disabled = false;
    find('scenario').disabled = false;
  }
}

find('accounts').addEventListener('change', async (event) => {
  const [file] = event.target.files;
  if (!file) return;
  try {
    if (file.size > 4096) throw new Error('Select the local demo account JSON file.');
    const imported = JSON.parse(await file.text());
    if (!roles.every((role) => typeof imported?.[role] === 'string' && imported[role].length >= 12)) {
      throw new Error('Select the demo account file generated by this wallet.');
    }
    accounts.clear();
    tokens.clear();
    roles.forEach((role) => accounts.set(role, imported[role]));
    await refresh();
    find('accounts-status').textContent = 'Demo accounts loaded for this tab.';
    find('sign-in').hidden = true;
    message('');
  } catch (error) {
    accounts.clear();
    tokens.clear();
    find('accounts-status').textContent = error.message;
    find('sign-in').hidden = false;
  }
  event.target.value = '';
});

find('sign-in').addEventListener('submit', async (event) => {
  event.preventDefault();
  const username = find('username').value;
  try {
    await login(username, find('password').value);
    message('Signed in as ' + username + '.');
    await refresh();
  } catch (error) {
    message(error.message);
  } finally {
    find('password').value = '';
  }
});

find('request').addEventListener('submit', (event) => {
  event.preventDefault();
  try {
    const step = workflow[stepIndex];
    const payload = JSON.parse(find('payload').value);
    perform({ step: step.id, role: step.role, data: {
      key: crypto.randomUUID(), operation: step.operation, payload,
    } });
  } catch {
    message('Check the request details. They must contain a valid JSON object.');
  }
});
find('new-case').addEventListener('click', startCase);
find('scenario').addEventListener('change', startCase);
find('retry').addEventListener('click', () => { if (lastRequest) perform(lastRequest); });
find('next').addEventListener('click', () => { if (!busy && stepIndex + 1 < workflow.length) selectStep(stepIndex + 1); });
find('refresh').addEventListener('click', async () => {
  if (!(tokens.has('auditor') || accounts.has('auditor'))) {
    find('sign-in').hidden = false;
    find('username').value = 'auditor';
    find('password').focus();
    message('Sign in as an auditor to view the ledger.');
    return;
  }
  try {
    await refresh();
  } catch (error) {
    message(error.message);
  }
});
startCase();
