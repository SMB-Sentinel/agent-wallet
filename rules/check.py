"""Check all wallet proofs using a fresh cache and the selected Rattle checkout."""
import argparse
from collections import Counter
from itertools import product
import json
import os
from pathlib import Path
import re
from shutil import copytree
from subprocess import run
from tempfile import TemporaryDirectory


def compare_lines(work: Path, checker: Path, matcher: Path, env: dict) -> None:
    """Evaluate the same normalized input lines with AnTT and native Blood."""
    rows = []
    for received, prior, quantity, delta, margin in product(
            (0, 2, 4, 5), (0, 2), (1, 3, 5), (-3, -2, 0, 2, 3), (0, 20)):
        price = 200 + delta
        rows.append((5, 200, received, prior, 200 * prior, quantity, price, price * quantity, 100, margin))

    # 2 permits automatic dispatch, 1 requires price review, 0 forbids dispatch.
    names = ('ordered', 'unit', 'delivered', 'previous_units', 'previous_cents',
             'quantity', 'price', 'cents', 'bps', 'margin')
    records = ['classify (record { ' + '; '.join(
        f'{key} = {value}' for key, value in zip(names, row)) + ' })' for row in rows]
    with (work / 'src/Lib.antt').open('a') as library:
        library.write('\npub mod Comparison\n')
    case_file = work / 'src/Comparison.antt'
    case_file.write_text(
        'from Prim.Native.Nat use ℕ\nfrom std.Bool use cond, true, false\n'
        'from std.List use List, [], ◌∷◌\nfrom wallet.Lines use Line, fits\n'
        'abbrev classify : Line → ℕ\n'
        'classify l = cond (fits true l) 2 (cond (fits false l) 1 0)\n'
        'classes : List ℕ\nclasses = [\n  ' + ',\n  '.join(records) + ' ]\n')
    run([checker, 'check', case_file], env=env, cwd=work, check=True)
    result = run([checker, 'nf', case_file, 'classes'], cwd=work, text=True, env=env,
                 capture_output=True, check=True)
    model = [int(n) for n in re.findall(r'\d+', result.stdout.split('note')[0])]
    if len(model) != len(rows):
        raise RuntimeError(f'Expected {len(rows)} AnTT results, got {len(model)}')
    categories = {'APPROVE': 2, 'REVIEW_PRICE': 1, 'REVIEW_QUANTITY': 0, 'REJECT_OVERBILL': 0}
    counts = Counter()
    for row, expected in zip(rows, model):
        execution = run([matcher], input=' '.join(map(str, row)) + '\n', env={}, timeout=5,
                        text=True, capture_output=True, check=True)
        verdict = execution.stdout.strip()
        if categories.get(verdict) != expected:
            raise AssertionError((row, expected, verdict))
        counts[verdict] += 1
    print(f'AnTT and Blood matched on {len(rows)} normalized lines. {dict(counts)}')


def check(rattle: Path, recheck: bool, matcher: Path | None) -> None:
    here = Path(__file__).resolve().parent
    antt = rattle.resolve() / 'antt'
    binaries = antt / 'target' / 'release'
    with TemporaryDirectory(prefix='wallet-check-') as tmp:
        work = Path(tmp)
        copytree(here / 'src', work / 'src')
        project = json.loads((here / 'antt-project.json').read_text())
        project['mounts'] = {'std': str(antt / 'lib'), 'native': str(antt / 'lib' / 'native')}
        (work / 'antt-project.json').write_text(json.dumps(project))
        cache = work / 'cache'
        cache.mkdir()
        env = dict(os.environ, ANTT_CACHE_DIR=str(cache))
        run([binaries / 'antt', 'check', 'src'], check=True, cwd=work, env=env)
        if recheck:
            run([binaries / 'antt-core', '--kernel', 'both', '--allow-native-ext', 'nat',
                 '--show', 'wallet.Invoices.invoices_secure', cache], check=True, cwd=work)
        if matcher:
            compare_lines(work, binaries / 'antt', matcher.resolve(), env)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('rattle', type=Path, help='Root of the Rattle source checkout')
    parser.add_argument('--recheck', action='store_true',
                        help='Also recheck the cached proof terms with both AnTT kernels')
    parser.add_argument('--compare-lines', type=Path, metavar='BLOOD_MATCHER',
                        help='Compare AnTT and the supplied native Blood matcher on a finite line matrix')
    args = parser.parse_args()
    check(args.rattle, args.recheck, args.compare_lines)
