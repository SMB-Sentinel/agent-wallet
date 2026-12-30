"""Check a compiled invoice matcher against integer arithmetic in Python."""
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
from statistics import median
import subprocess
from time import perf_counter_ns

PROGRAM = Path(__file__).resolve().parent / "bin/match"
MAX = (1 << 64) - 1


def reference(fields):
    """Python integers let us compare cross-products without machine overflow."""
    ordered, unit, delivered, prior, spent, current, price, billed, bps, margin = fields
    if (not all(0 <= n <= MAX for n in fields) or min(ordered, unit, current, price) == 0
            or delivered > ordered or bool(prior) != bool(spent) or bps > 10_000
            or ordered * unit + margin > MAX or billed != current * price):
        return "REJECT_INVALID"
    if prior + current > ordered or spent + billed > ordered * unit + margin:
        return "REJECT_OVERBILL"
    if prior + current > delivered:
        return "REVIEW_QUANTITY"
    if abs(price - unit) * 10_000 > bps * unit:
        return "REVIEW_PRICE"
    return "APPROVE"


def examples():
    for delivered, prior, quantity, unit, delta, margin in product(
            (0, 2, 5), (0, 1, 4), (1, 2, 5), (999, 1000, 1001), (-2, -1, 0, 1, 2), (0, 5)):
        price = unit + delta
        yield (5, unit, delivered, prior, prior * unit, quantity, price, quantity * price, 10, margin)
    for price, bps, margin in product((1, MAX - 1, MAX), (0, 1, 9999, 10_000), (0, 1)):
        yield (1, MAX, 1, 0, 0, 1, price, price, bps, margin)
    for n in (0, 1, 10_001, MAX, MAX + 1):
        for index in range(10):
            row = [10, 100, 10, 2, 200, 3, 100, 300, 0, 0]
            row[index] = n
            yield row


def main():
    counts = Counter()
    durations = []

    def check(data, expected):
        start = perf_counter_ns()
        run = subprocess.run([str(PROGRAM)], input=data, capture_output=True, timeout=3, env={})
        durations.append((perf_counter_ns() - start) / 1_000_000)
        if run.returncode or run.stderr or run.stdout != (expected + "\n").encode():
            raise AssertionError((data, expected, run.returncode, run.stdout, run.stderr))
        counts[expected] += 1

    for fields in examples():
        check((" ".join(map(str, fields)) + "\n").encode(), reference(fields))
    valid = b"10 100 10 0 0 1 100 100 0 0"
    for malformed in (b"", valid + b" ", valid + b"\n" + valid, valid + b"\n\n",
                      valid + b"\0", b"1" * 211, b"\xff", b"-" + valid, b"+" + valid):
        check(malformed, "REJECT_INVALID")
    print(json.dumps(dict(binary_sha256=sha256(PROGRAM.read_bytes()).hexdigest(),
                          cases=sum(counts.values()), counts=counts, mismatches=0,
                          median_ms_with_process_start=round(median(durations), 3),
                          p95_ms_with_process_start=round(sorted(durations)[len(durations)*95//100], 3)),
                     indent=2))


if __name__ == "__main__":
    main()
