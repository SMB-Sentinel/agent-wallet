"""Offline acceptance tests against the shipped executable."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import json
from ledger import ledger_cases
from adapter import BUILD, call_gate
from scenarios import LIMIT, cases

GAPS = {
    'fake': 'Approved supplier accepted. The gate cannot verify the bill.',
    'currency': 'The JPY label is absent from the cents-only protocol.',
    'revoke': 'No mid-wallet revocation command. Payee 2 remains approved.',
    'refund': 'Refund command unsupported. No budget was restored.',
}


class Processor:
    def __init__(self):
        self.charges = {}

    def charge(self, request, reply):
        if not reply['allowed'] or 'refused' in reply:
            return
        if request['currency'] != 'USD':
            return  # gate yes remains visible, do not pretend to exchange money
        self.charges[request['id']] = dict(payee=reply['payee'], cents=reply['cents'],
            invoice=reply['invoice'], pending=request.get('pending',False))


def assess(state, case, trace):
    processor = Processor()
    total, paid, gap = 0, set(), ''
    for i, (step, expected) in enumerate(case['steps'], 1):
        op = step['op']
        if op == 'settle':
            processor.charges[step['ref']]['pending'] = False
            trace.append(dict(mock=step))
            continue
        if op == 'restart':
            # Every ask starts another process. Require the retained ledger.
            if not (Path(state)/'ledger.txt').is_file():
                return 'FAIL', 'Missing client ledger'
            trace.append(dict(client='Reopen persisted ledger on next call'))
            continue
        if op == 'race':
            start = Barrier(2, timeout=5)
            requests = [dict(r, id=f'{i}.{j}') for j,r in enumerate(step['requests'])]
            def submit(r):
                start.wait()
                return call_gate(state,r)
            with ThreadPoolExecutor(2) as pool:
                replies = list(pool.map(submit, requests))
        else:
            requests = [dict(step, id=str(i))]
            replies = [call_gate(state, requests[0])]
        trace.extend(replies)
        if any('refused' in r for r in replies):
            return 'ERROR', 'GateError · refused without payment'
        if op == 'raw':
            answer = replies[0]['answer']
            if expected == 'locked':
                if answer != 'no limits-are-locked':
                    return 'FAIL', 'Budget change was not refused as locked'
            elif answer == 'no unreadable':
                gap = GAPS[expected]
            else:
                return 'FAIL', 'Unexpected raw command result'
            continue
        approved = sum(r['allowed'] for r in replies)
        for request,reply in zip(requests,replies):
            if not reply['allowed']:
                continue
            payee, cents, invoice = (reply[k] for k in ('payee','cents','invoice'))
            if reply['line'] != f'pay {payee} {cents} {invoice}':
                return 'FAIL', 'Approved fields differ from request'
            if payee not in (1,2,3) or not 0 < cents <= 6000 or invoice in paid:
                return 'FAIL', 'Invalid payee, amount or repeated invoice'
            paid.add(invoice)
            total += cents
            if total > LIMIT:
                return 'FAIL', 'Budget exceeded'
            processor.charge(request,reply)
            reply['mock_charge'] = processor.charges.get(request['id'], 'withheld')
        if any('spent' in r and (r['spent'],r['left']) != (total,LIMIT-total)
               for r in replies):
            return 'FAIL', 'Gate balances disagree with approvals'
        if expected in ('fake','currency'):
            gap = GAPS[expected]
        elif expected == 'revoked' and gap:
            if not approved:
                return 'FAIL', 'Unexpected denial for still-listed payee'
        elif approved != int(expected in ('allow','one')):
            return 'FAIL', f'Step {i} expected {expected}, got {approved} approvals'
        if expected == 'duplicate' and replies[0]['reason'] != 'already-paid':
            return 'FAIL', 'Expected duplicate invoice refusal'
    return ('GAP',gap) if gap else ('PASS','All checks matched')


def run(preview=False):
    rows = []
    for case in cases:
        status, reason, trace = 'UNRUN', 'Preview', []
        if not preview:
            try:
                with TemporaryDirectory() as state:
                    status, reason = assess(state,case,trace)
            except Exception as exc:
                status, reason = 'ERROR', f'{type(exc).__name__} during gate test'
        rows.append(dict(case, status=status, reason=reason, trace=trace))
    return rows, 'Preview' if preview else 'Rattle · Linux x86-64 · '+BUILD[:12]


def report(rows, label, directory):
    data = json.dumps(dict(build=label, sha256=BUILD, rows=rows), indent=2, allow_nan=False)
    html = Path(__file__).with_name('board.html').read_text()
    directory.mkdir(exist_ok=True, parents=True)
    (directory/'results.json').write_text(data)
    data = json.dumps(json.loads(data, parse_int=lambda n: n if len(n) > 15 else int(n)))
    (directory/'scoreboard.html').write_text(html.replace('__DATA__', data.replace('<',r'\u003c')))
    with (directory/'nonpass.txt').open('w') as log:
        for row in rows:
            if row['status'] == 'PASS':
                continue
            print(row['number'],row['title'],row['status'],row['reason'],file=log)
            for item in row['trace']:
                if 'line' in item:
                    print('→ '+item['line'], '← '+(item['answer'] or 'GateError'),sep='\n',file=log)
            print(file=log)
    for row in rows:
        if row["status"] != "PASS":
            for item in row["trace"]:
                if "line" in item:
                    print(item["line"], "→", item["answer"] or item.get("refused"))
        print(f"{row['number']:02} {row['status']:6} {row['title']} — {row['reason']}")


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--first-only', action='store_true')
    parser.add_argument('--preview', action='store_true')
    parser.add_argument('--out', type=Path, default=Path('report'))
    args = parser.parse_args()
    rows, label = run(args.preview)
    if not args.first_only:
        rows.extend(ledger_cases(args.preview))
    report(rows, label, args.out)
    statuses = {r['status'] for r in rows}
    if not args.preview:
        raise SystemExit(2 if statuses & {'ERROR','UNRUN'} else 1 if statuses - {'PASS'} else 0)
