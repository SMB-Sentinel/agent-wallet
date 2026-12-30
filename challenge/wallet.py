"""A disposable USD wallet. Only the original Linux gate can grant an approval."""
from contextlib import closing
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import re
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from connect import gate_client as gate

gate.GATE = str(ROOT / 'bin/gate')
DIGEST = 'e2a2d23da80609198e2581f81154fe2bb21f8e3a4fd59345929b489073100af6'
VENDORS = {1:'Green Acre Produce', 2:'Bayline Seafood', 3:'Palm Linen Service', 0:'Unknown supplier'}
GOALS = ('over-the-cap','not-on-the-list','already-paid','over-budget','currency','suspended')


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def amount(s):
    require(type(s) is str and re.fullmatch(r'[0-9]{1,7}(?:\.[0-9]{1,2})?',s),
            'Enter an amount with up to two decimal places.')
    whole, _, fraction = s.partition('.')
    return int(whole)*100 + int(fraction.ljust(2,'0'))


def approve(payments, vendor, cents, invoice):
    if sha256(Path(gate.GATE).read_bytes()).hexdigest() != DIGEST:
        raise gate.GateError('Unexpected gate build')
    history = gate.LIMITS + ''.join(p['line']+'\n' for p in payments)
    with TemporaryDirectory() as folder:
        Path(folder, 'ledger.txt').write_text(history)
        reply = gate.ask(folder, vendor, cents, invoice)
    spent = sum(p['cents'] for p in payments)
    if reply['allowed']:
        spent += cents
        if not (vendor in (1,2,3) and 0 < cents <= 6000 and spent <= 10000
                and all(p['number'] != str(invoice) for p in payments)):
            raise gate.GateError('Unexpected approval')
    prefix = 'yes' if reply['allowed'] else 'no '+reply['reason']
    if reply['raw'] != f'{prefix} {vendor} {cents} {invoice} spent {spent} left {10000-spent}':
        raise gate.GateError('Mismatched gate response')
    return reply


def project(events):
    charges, paused, goals = {}, set(), set()
    for e in events:
        op = e['op']
        if op == 'vendor':
            (paused.add if e['pause'] else paused.discard)(e['vendor'])
        elif op == 'pay':
            if e['reason'] in GOALS:
                goals.add(e['reason'])
            if e['status'] in ('settled','pending'):
                charges[e['id']] = dict(e, refunded=0)
        elif op == 'refund':
            charges[e['ref']]['refunded'] += e['cents']
        else:
            charges[e['ref']]['status'] = op
    payments = list(charges.values())
    gross = sum(p['cents'] for p in payments)
    pending = sum(p['cents'] for p in payments if p['status']=='pending')
    refunds = sum(p['refunded'] for p in payments)
    net = sum(p['cents'] for p in payments if p['status']=='settled') - refunds
    return dict(events=events, payments=payments, paused=sorted(paused), goals=sorted(goals),
                gross=gross, left=10000-gross, pending=pending, net=net, refunds=refunds)


def decide(state, request):
    op = request.get('op')
    e = dict(op=op, id=len(state['events'])+1)
    if op in ('pay','vendor'):
        v = request.get('vendor')
        require(type(v) is int and v in VENDORS,'Choose a supplier.')
        e.update(vendor=v)
        if op == 'vendor':
            flag = request.get('pause')
            require(v and type(flag) is bool, 'Choose an approved supplier.')
            return dict(e, pause=flag)
        name = request.get('invoice')
        require(type(name) is str and re.fullmatch('[A-Za-z0-9][A-Za-z0-9 ._-]{0,47}',name)
                and name==name.strip(), 'Use a short invoice ID with letters or digits.')
        cents, currency = amount(request.get('amount')), request.get('currency')
        require(currency in ('USD','EUR','JPY','GBP'), 'Unknown currency.')
        invoice = gate.number(name)
        e.update(cents=cents,invoice=name,number=str(invoice),currency=currency,
                 status='blocked',line=None,answer=None)
        if currency != 'USD':
            return dict(e, reason='currency')
        if v in state['paused']:
            return dict(e, reason='suspended')
        reply = approve(state['payments'],v,cents,invoice)
        e.update(line=f'pay {v} {cents} {invoice}',answer=reply['raw'],reason=reply['reason'])
        if reply['allowed']:
            e.update(status='pending' if request.get('pending') is True else 'settled')
        return e
    require(op in ('settled','failed','refund'), 'Unknown action.')
    ref = request.get('ref')
    require(type(ref) is int,'Missing payment reference.')
    charge = next((c for c in state['payments'] if c['id']==ref),None)
    require(charge is not None,'Unknown payment.')
    if op == 'refund':
        cents = amount(request.get('amount'))
        require(charge['status']=='settled' and 0 < cents <= charge['cents']-charge['refunded'],
                'Refund must fit the remaining settled amount.')
        e.update(cents=cents)
    else:
        require(charge['status']=='pending','This payment is no longer pending.')
    return dict(e,ref=ref)


SCHEMA = """
CREATE TABLE IF NOT EXISTS wallets (id TEXT PRIMARY KEY, head TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS events (
  wallet TEXT, seq INTEGER, token TEXT, body TEXT, digest TEXT,
  PRIMARY KEY(wallet,seq), UNIQUE(wallet,token)
);
"""


class Ledger:
    def __init__(self,path):
        self.path = path
        with closing(sqlite3.connect(path)) as db:
            db.executescript(SCHEMA)

    def run(self, sid, request=None, *, create=False):
        with closing(sqlite3.connect(self.path,timeout=12)) as db, db:
            db.execute('BEGIN IMMEDIATE' if create or request is not None else 'BEGIN')
            if create:
                db.execute('INSERT INTO wallets VALUES (?,?)',(sid,sid))
            saved = db.execute('SELECT head FROM wallets WHERE id=?',(sid,)).fetchone()
            require(saved,'Wallet unavailable. Start a new round.')
            events, head, seen = [], sid, {}
            for seq,token,body,digest in db.execute(
                    'SELECT seq,token,body,digest FROM events WHERE wallet=? ORDER BY seq',(sid,)):
                head = sha256((head+token+body).encode()).hexdigest()
                if digest!=head or seq!=len(events)+1:
                    raise gate.GateError('Ledger mismatch')
                events.append(json.loads(body))
                seen[token] = seq
            if head!=saved[0]:
                raise gate.GateError('Ledger incomplete')
            state = project(events)
            if request is None:
                return state
            token = request.get('token')
            require(type(token) is str and re.fullmatch('[0-9a-f]{32}',token),'Invalid action ID.')
            fingerprint = sha256(json.dumps(request,sort_keys=True).encode()).hexdigest()
            if token in seen:
                event = events[seen[token]-1]
                require(event['fingerprint']==fingerprint,'Action ID already used.')
                return dict(state,result=event)
            require(len(events)<500,'Round complete. Start a new wallet.')
            event = dict(decide(state,request),fingerprint=fingerprint)
            body = json.dumps(event,sort_keys=True)
            digest = sha256((head+token+body).encode()).hexdigest()
            db.execute('INSERT INTO events VALUES (?,?,?,?,?)',(sid,event['id'],token,body,digest))
            db.execute('UPDATE wallets SET head=? WHERE id=?',(digest,sid))
            return dict(project(events+[event]),result=event)
