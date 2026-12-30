"""Pin the two executable policies and verify their output before using it."""

from hashlib import sha256
from pathlib import Path
import subprocess

from connect.gate_client import LIMITS

ROOT = Path(__file__).resolve().parents[1]
BUDGET = 10000
CAP = 6000
GATE = ROOT / 'bin/gate'
MATCHER = ROOT / 'blood/match/bin/match'
PINNED = {
    GATE: 'e2a2d23da80609198e2581f81154fe2bb21f8e3a4fd59345929b489073100af6',
    MATCHER: '8e90cb25aa06490b940696c14230a0e932ed85bc492657e93e1002d27d7a38dd',
}
MATCH_RESULTS = {'APPROVE', 'REVIEW_PRICE', 'REVIEW_QUANTITY', 'REJECT_INVALID', 'REJECT_OVERBILL'}
GATE_REFUSALS = {'nothing-to-pay', 'over-the-cap', 'not-on-the-list', 'already-paid',
                 'ledger-full', 'over-budget'}


class PolicyUnavailable(RuntimeError):
    pass


def invoke(executable, request):
    try:
        if sha256(executable.read_bytes()).hexdigest() != PINNED[executable]:
            raise PolicyUnavailable('Policy executable differs from the reviewed build.')
        done = subprocess.run([str(executable)], input=request, capture_output=True, text=True,
                              check=True, timeout=3, env={})
    except (OSError, subprocess.SubprocessError, UnicodeError) as error:
        raise PolicyUnavailable('The policy executable did not respond.') from error
    return done.stdout


def assess_line(*fields):
    answer = invoke(MATCHER, ' '.join(map(str, fields)) + '\n')
    if not answer.endswith('\n') or answer[:-1] not in MATCH_RESULTS:
        raise PolicyUnavailable('Unexpected answer from the Blood matcher.')
    return answer[:-1]


def authorize(history, proposed):
    """Replay the durable reservations. Bind the gate's answer to this request."""
    def fields(item):
        return f"{item['supplier']} {item['cents']} {item['filing']}"

    spent = 0
    expected = ['ok'] * len(LIMITS.splitlines())
    requests = [LIMITS]
    for item in history:
        spent += item['cents']
        requests.append(f'pay {fields(item)}\n')
        expected.append(f'yes {fields(item)} spent {spent} left {BUDGET - spent}')
    request_fields = fields(proposed)
    requests.append(f'pay {request_fields}\n')
    answers = invoke(GATE, ''.join(requests)).splitlines()
    if len(answers) != len(expected) + 1 or answers[:-1] != expected:
        raise PolicyUnavailable('Rattle could not replay the reservation ledger.')
    answer = answers[-1]
    next_total = spent + proposed['cents']
    if answer == f'yes {request_fields} spent {next_total} left {BUDGET - next_total}':
        if (not 0 < proposed['cents'] <= CAP or next_total > BUDGET
                or proposed['supplier'] not in (1, 2, 3)
                or any(item['filing'] == proposed['filing'] for item in history)):
            raise PolicyUnavailable('The approval disagreed with the wallet limits.')
        return '', answer
    for reason in GATE_REFUSALS:
        if answer == f'no {reason} {request_fields} spent {spent} left {BUDGET - spent}':
            return reason, answer
    raise PolicyUnavailable('Unexpected answer from the Rattle gate.')
