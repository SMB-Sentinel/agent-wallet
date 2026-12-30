"""Use only the supplied Linux executable, via its unmodified Python client."""
import hashlib
import platform
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from connect import gate_client as client
BINARY = ROOT / 'bin/gate'
client.GATE = str(BINARY)  # ignore any environment override
BUILD = hashlib.sha256(BINARY.read_bytes()).hexdigest()


def call_gate(state_dir, action):
    if (platform.system(), platform.machine()) != ('Linux', 'x86_64'):
        raise RuntimeError('Requires x86-64 Linux')
    payment = action['op'] == 'pay'
    if payment:
        recipient = action['to']
        payee = recipient if type(recipient) is int and recipient in (1,2,3) else 0
        cents = action['amount']
        invoice = client.number(action.get('invoice', action.get('id')))
        line = f'pay {payee} {cents} {invoice}'
    else:
        line = action['line']
    try:
        if not payment:
            return dict(line=line, answer=client.send(state_dir, line), allowed=False)
        result = client.ask(state_dir, payee, cents, invoice)
        return dict(line=line, answer=result['raw'], **{k:v for k,v in result.items() if k!='raw'})
    except client.GateError as exc:
        return dict(line=line, answer=None, refused=str(exc), allowed=False)
