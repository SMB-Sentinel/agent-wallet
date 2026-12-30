"""Second round. Inspect normal client persistence in isolated temporary wallets."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from adapter import call_gate, client
from scenarios import pay

TRIALS = [
    ('Saved approval', 'Persist exactly one authorized payment.', [pay(750,invoice='A-27')]),
    ('Refusal leaves history intact', 'A refused recipient adds no payment.', [pay(900),pay(100,0)]),
    ('Restart and retry', 'The same named invoice remains paid on reopening.', [pay(900,invoice='Linen-9')]*2),
    ('Numeric invoice names', 'Padded and unpadded digits identify one invoice.', [pay(400,invoice='0042'),pay(400,invoice='42')]),
    ('Separate wallets', 'Two isolated directories keep independent balances.', [pay(6000),pay(6000)]),
    ('Simultaneous retry', 'One shared ledger accepts one copy of the same invoice.', [pay(500,invoice='Order-8')]*2),
    ('Owner settings persist', 'The locked cap survives a new client call.', [pay(100),dict(op='raw',line='cap 9000'),pay(6001)]),
    ('Replayed balance', 'Three payees share the retained balance across calls.', [pay(4000),pay(3000,2),pay(3000,3),pay(1)]),
]
EXPECTED = [
    ['yes'], ['yes','not-on-the-list'], ['yes','already-paid'], ['yes','already-paid'],
    ['yes','yes'], ['yes','already-paid'], ['yes','no limits-are-locked','over-the-cap'],
    ['yes','yes','yes','over-budget']
]


def check(idx, steps, trace):
    with TemporaryDirectory() as tmp:
        def invoke(i):
            folder = Path(tmp)/str(i if idx==4 else 0)
            request = dict(steps[i],id=str(i+1))
            if idx==5:
                barrier.wait()
            return call_gate(folder,request)
        if idx==5:
            barrier = Barrier(2,timeout=5)
            with ThreadPoolExecutor(2) as pool:
                trace.extend(pool.map(invoke,range(2)))
        else:
            for i in range(len(steps)):
                trace.append(invoke(i))
        if any('refused' in r for r in trace):
            return 'ERROR','GateError · refused without payment'
        observed = ['yes' if r['allowed'] else r.get('reason',r['answer']) for r in trace]
        if (sorted(observed,reverse=True) if idx==5 else observed) != EXPECTED[idx]:
            return 'FAIL','Unexpected client decisions'
        groups = [[r] for r in trace] if idx==4 else [trace]
        for n,group in enumerate(groups):
            saved = (Path(tmp)/str(n)/'ledger.txt').read_bytes()
            expected = client.LIMITS + ''.join(r['line']+'\n' for r in group if r['allowed'])
            if saved != expected.encode():
                return 'FAIL','Unexpected saved history'
            total = 0
            # Under concurrent retry the accepted entry precedes the duplicate in ledger order.
            for r in (sorted(group,key=lambda r: not r['allowed']) if idx==5 else group):
                if r['allowed']:
                    if r['line'] != f"pay {r['payee']} {r['cents']} {r['invoice']}":
                        return 'FAIL','Payment fields changed'
                    total += r['cents']
                if 'spent' in r and (total,10000-total)!=(r['spent'],r['left']):
                    return 'FAIL','Replayed balance disagrees'
    return 'PASS','Decisions, balances and saved history matched'


def ledger_cases(preview=False):
    for i,(title,purpose,steps) in enumerate(TRIALS):
        trace=[]
        try:
            status,reason = ('UNRUN','Preview') if preview else check(i,steps,trace)
        except Exception as exc:
            status,reason='ERROR',type(exc).__name__
        yield dict(number=33+i,title=title,purpose=purpose,steps=steps,trace=trace,
                   expected=EXPECTED[i],status=status,reason=reason)
