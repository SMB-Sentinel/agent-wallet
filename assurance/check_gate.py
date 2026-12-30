"""Bounded conformance checks for the unmodified gate, using the published demo policy."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import json
import subprocess

ROOT = Path(__file__).resolve().parents[1]
BIN = ROOT / "bin/gate"
POLICY = "budget 10000\ncap 6000\npayee 1\npayee 2\npayee 3\nlock\n"


def check_sequence(requests, stats):
    """Compute every expected line independently. No reference result authorizes a payment."""
    paid = set()
    total = 0
    expected = ["ok"] * 6
    lines = []
    for vendor, cents, invoice in requests:
        if cents == 0:
            reason = "nothing-to-pay"
        elif cents > 6000:
            reason = "over-the-cap"
        elif vendor not in {1, 2, 3}:
            reason = "not-on-the-list"
        elif invoice in paid:
            reason = "already-paid"
        elif len(paid) >= 256:
            reason = "ledger-full"
        elif total + cents > 10000:
            reason = "over-budget"
        else:
            reason = ""
            paid.add(invoice)
            total += cents
        label = "no " + reason if reason else "yes"
        data = f"{vendor} {cents} {invoice}"
        lines.append("pay " + data)
        expected.append(f"{label} {data} spent {total} left {10000-total}")
        stats[reason or "approved"] += 1
    response = subprocess.run([str(BIN)], input=POLICY+"\n".join(lines)+"\n",
                              capture_output=True, text=True, check=True, timeout=5, env={})
    actual = response.stdout.splitlines()
    if actual != expected:
        raise AssertionError(f"Unmatched gate response at sequence {stats['sequences'] + 1}")
    stats['sequences'] += 1
    stats['payments_checked'] += len(requests)


def verify():
    digest = sha256(BIN.read_bytes()).hexdigest()
    if digest != "e2a2d23da80609198e2581f81154fe2bb21f8e3a4fd59345929b489073100af6":
        raise RuntimeError("Unexpected executable")
    if (ROOT/"owner/limits.txt").read_text() != POLICY:
        raise RuntimeError("Unexpected demo settings")
    stats = Counter()
    for left in range(10001):
        # Set up one representative history at each possible remaining balance.
        spend = 10000 - left
        setup = []
        if spend:
            setup.append((1, min(6000, spend), 1))
        if spend > 6000:
            setup.append((2, spend-6000, 2))
        maximum = min(6000, left)
        items = [(1, 0, 3), (0, 1, 4), (2, maximum+1, 5)]
        if setup:
            items.append((3, 1, 1))
        if maximum:
            # A refusal should leave both the invoice and funds available.
            items.extend([(2, maximum, 5), (3, maximum, 5)])
        if left > maximum:
            items.append((3, left-maximum, 6))
        items.append((1, 1, 7))
        check_sequence(setup+items, stats)
        stats["balances"] += 1
    for cents in range(10002):
        # Every first-payment amount in [0, budget+1], independently funded.
        check_sequence([(1+cents%3, cents, 1)], stats)
        stats["first_amounts"] += 1
    # Check the 256-slot boundary while there is still plenty of money.
    check_sequence([(1+i%3, 1, i) for i in range(1, 258)], stats)
    return {"gate_sha256":digest,"mismatches":0, **stats}


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2))
