"""Checks that the compiled gate does what rules/src/Rules.antt says, request by request.

1. AnTT itself runs the rules on random lists of requests, and the gate has to give the same ledger.
2. A second reading of the rules, below, is compared on far more requests, with sums checked on their own.

usage: match.py GATE [ANTT] [ROUNDS]"""
import json, os, random, re, shutil, subprocess, sys, tempfile
gate = sys.argv[1]; antt = sys.argv[2] if len(sys.argv) > 2 else ''; rounds = int(sys.argv[3]) if len(sys.argv) > 3 else 400
here = os.path.dirname(os.path.abspath(__file__)); TOP = 18446744073709551599   # the largest number that the gate reads; it calls anything above it unreadable

def ask_gate(budget, cap, payees, requests):
    text = f'budget {budget}\ncap {cap}\n' + ''.join(f'payee {p}\n' for p in payees) + 'lock\n' + ''.join('pay %d %d %d\n' % r for r in requests)
    out = subprocess.run([gate], input=text.encode(), stdout=subprocess.PIPE, check=True).stdout.decode().split('\n')
    head = 3 + len(payees); assert out[:head] == ['ok'] * head, out[:head]
    return out[head:-1]

def rules(budget, cap, payees, requests, slots=256):
    paid, total, answers = set(), 0, []
    for p, a, i in requests:
        yes = a >= 1 and a <= cap and p in payees and i not in paid and len(paid) < slots and a + total <= budget
        if yes: paid.add(i); total += a
        answers.append((yes, total))
    return answers

def some(rng, n):
    pick = lambda *kinds: rng.choice(kinds)()
    budget = pick(lambda: rng.randrange(0, 50), lambda: rng.randrange(0, 20000), lambda: TOP, lambda: TOP - rng.randrange(5), lambda: min(TOP, rng.getrandbits(64)))
    cap = pick(lambda: rng.randrange(0, 50), lambda: rng.randrange(0, 20000), lambda: TOP, lambda: min(TOP, rng.getrandbits(64)), lambda: budget)
    payees = [rng.choice([0, 1, 2, 3, 7, TOP, min(TOP, rng.getrandbits(64))]) for _ in range(rng.randrange(0, 6))]
    amount = lambda: pick(lambda: 0, lambda: 1, lambda: rng.randrange(0, 30), lambda: rng.randrange(0, 9000), lambda: cap, lambda: min(TOP, cap + 1), lambda: budget, lambda: TOP, lambda: min(TOP, rng.getrandbits(64)), lambda: max(0, budget - rng.randrange(0, 40)))
    return budget, cap, payees, [(rng.choice(payees + [0, 1, 5]), amount(), rng.choice([rng.randrange(0, 12), min(TOP, rng.getrandbits(64))])) for _ in range(n)]

def same(case):
    answers = rules(*case); lines = ask_gate(*case); assert len(lines) == len(case[3]), (len(lines), len(case[3]))
    for r, (yes, total), line in zip(case[3], answers, lines):
        w = line.split(' '); at = 1 if yes else 2
        assert w[0] == ('yes' if yes else 'no') and tuple(map(int, w[at:at + 3])) == r and w[at + 3] == 'spent' and int(w[at + 4]) == total and int(w[at + 6]) == case[0] - total, (case[:3], r, yes, total, line)
        assert total <= case[0]
    return len(lines), sum(a[0] for a in answers)

rng = random.Random(20261230); asked = allowed = 0
for k in range(rounds):
    a, b = same(some(rng, rng.choice([1, 5, 40, 700]))); asked += a; allowed += b
for big in (TOP + 1, 2**64 - 1, 2**64, 2**64 + 5, 10**40): assert ask_gate(100, 100, [1], [(1, big, 1)]) == ['no unreadable'], big
odd = ['pay 1 -5 1', 'pay 1 5', 'pay 1 5 1 1', 'pay  1 5 1', ' pay 1 5 1', 'PAY 1 5 1', 'pay 1 5 1;', 'pay 1 5.0 1', 'pay 1 0x5 1', 'refund 1 5 1', 'budget', 'pay', '\x00', 'pay 1 5 1\r']
said = subprocess.run([gate], input=('budget 100\ncap 100\npayee 1\nlock\n' + '\n'.join(odd) + '\nbudget 999\ncap 999\npayee 2\nlock\npay 1 100 1\npay 1 1 2\n').encode(), stdout=subprocess.PIPE).stdout.decode().split('\n')
assert said[4:-1] == ['no unreadable'] * len(odd) + ['no limits-are-locked'] * 3 + ['ok', 'yes 1 100 1 spent 100 left 0', 'no over-budget 1 1 2 spent 100 left 0'], said
full = (10**9, 100, [1], [(1, 1, i) for i in range(400)]); n, y = same(full); assert y == 256
print(f'second reading of the rules: {asked + n:,} requests in {rounds + 1} runs, {allowed + y:,} allowed, all the same')

if antt:
    cases = [some(rng, rng.randrange(1, 9)) for _ in range(300)]
    lst = lambda xs: '[]' if not xs else '[ ' + ', '.join(xs) + ' ]'
    req = lambda r: 'record { payee = %d; amount = %d; invoice = %d }' % r
    one = lambda c: 'total (run (record { budget = %d; cap = %d; payees = %s; slots = 256 }) [] %s)' % (c[0], c[1], lst([str(p) for p in c[2]]), lst([req(r) for r in c[3]]))
    with tempfile.TemporaryDirectory() as tmp:
        lib = shutil.copytree(os.path.join(here, '..', 'rules'), os.path.join(tmp, 'rules')); src = os.path.join(lib, 'src')
        project = os.path.join(lib, 'antt-project.json'); it = json.load(open(project)); it['mounts'] = {k: os.path.abspath(os.path.join(here, '..', 'rules', v)) for k, v in it['mounts'].items()}; json.dump(it, open(project, 'w'))
        open(os.path.join(src, 'Lib.antt'), 'a').write('pub mod Cases\n')
        open(os.path.join(src, 'Cases.antt'), 'w').write('from Prim.Native.Nat use ℕ\nfrom std.List use List, [], ◌∷◌\nfrom wallet.Rules use run, total\n\ntotals : List ℕ\ntotals = [\n  ' + ',\n  '.join(one(c) for c in cases) + ' ]\n')
        said = subprocess.run([antt, 'check', os.path.join(src, 'Cases.antt')], capture_output=True, text=True); assert said.returncode == 0, (said.stdout + said.stderr)[:1500]
        out = subprocess.run([antt, 'nf', os.path.join(src, 'Cases.antt'), 'totals'], capture_output=True, text=True)
    found = [int(n) for n in re.findall(r'\d+', out.stdout.split('note')[0])]
    assert len(found) == len(cases), (len(found), out.stdout[:400], out.stderr[-900:])
    for case, total in zip(cases, found):
        spent = int(ask_gate(*case)[-1].split(' ')[-3]); assert total == spent, (case, total, spent)
    print(f'the rules as the proof checker runs them: {len(cases)} lists of requests, {sum(t > 0 for t in found)} with payments, every total the same')
