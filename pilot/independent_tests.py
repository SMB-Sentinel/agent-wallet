"""Independent business acceptance suite. Run with python3 -B -m pilot.independent_tests.

Only the public wallet API is used. Each workflow gets a disposable wallet.
The finite matrix and hard business constraints were set before the first run.
"""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from math import ceil
import multiprocessing
import os
from pathlib import Path
from secrets import token_urlsafe
import sqlite3
from tempfile import TemporaryDirectory
from threading import Barrier
from time import perf_counter
import unittest
from uuid import uuid4

from pilot.engine import Wallet


APPROVE = 'APPROVE'
REJECT = 'REJECT'
REVIEW = 'REQUIRE HUMAN REVIEW'


@dataclass(frozen=True)
class Case:
    name: str
    expected: str
    order: bool = True
    received: int = 10
    qty: int = 10
    price: int = 200
    order_price: int = 200
    price_bps: int = 0
    extra_cents: int = 0
    kind: str = 'goods'
    filed: bool = True
    change: str = ''


# Every PO line orders 10 units. Variances use integer cents and inclusive bounds.
CASES = (
    Case('Full shipment', APPROVE),
    Case('Partial invoice within partial receipt', APPROVE, received=3, qty=2),
    Case('Service completed', APPROVE, kind='service'),
    Case('Inclusive upper price boundary', APPROVE, price=202, price_bps=100, extra_cents=20),
    Case('Inclusive lower price boundary', APPROVE, price=198, price_bps=100),
    Case('One cent above unit price limit', REVIEW, price=203, price_bps=100, extra_cents=30),
    Case('One cent below unit price limit', REVIEW, price=197, price_bps=100),
    Case('One cent over order ceiling despite unit price tolerance', REJECT,
         price=203, price_bps=200, extra_cents=29),
    Case('Missing PO', REVIEW, order=False, received=0),
    Case('Missing goods receipt', REVIEW, received=0),
    Case('Missing service completion', REVIEW, received=0, kind='service'),
    Case('One unit short of billed quantity', REVIEW, received=4, qty=5),
    Case('Invented bill with correct PO terms but no supplier filing', REVIEW, filed=False),
    Case('Invoice copied with a different number', REVIEW, change='invoice'),
    Case('Invoice copied with altered quantity and matching total', REJECT, change='qty'),
    Case('Invoice copied with altered price and matching total', REJECT, change='price'),
    Case('Invoice copied with an altered SKU', REJECT, change='sku'),
    Case('Invoice copied with a different listed supplier', REJECT, change='supplier'),
    Case('Invoice copied with unapproved supplier', REJECT, change='unapproved'),
    Case('Invoice copied in another currency', REJECT, change='currency'),
    Case('Invoice total one cent below line sum', REJECT, change='total'),
    Case('Zero invoice quantity', REJECT, change='zero'),
    Case('Boolean used as quantity', REJECT, change='boolean'),
    Case('More units invoiced than ordered', REJECT, qty=11),
    Case('Fully matched order a dollar over the gate cap', REJECT,
         order_price=610, price=610),
)


def matrix_digest():
    cases = [asdict(case) for case in CASES]
    return sha256(json.dumps(cases, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


FROZEN = '352774692fa463dfc8287924b860caa66a38818f9949123792313a17474e186d'
ROLES = ('buyer', 'receiver', 'supplier1', 'supplier2', 'supplier3',
         'agent', 'reviewer', 'worker', 'auditor')
DECISIONS = []


def order(po='PO-1', price=200, **options):
    return dict(po=po, supplier=1, currency='USD',
                lines=[dict(sku='APPLES', qty=10, unit=price)], **options)


def receipt(po='PO-1', qty=10, reference='GR-1', kind='goods'):
    return dict(po=po, receipt=reference, kind=kind, lines=[dict(sku='APPLES', qty=qty)])


def bill(number='INV-1', po='PO-1', qty=10, price=200):
    return dict(po=po, supplier=1, invoice=number, currency='USD',
                lines=[dict(sku='APPLES', qty=qty, unit=price)], total=qty * price)


def altered(invoice, change):
    claim = deepcopy(invoice)
    line = claim['lines'][0]
    if change == 'invoice':
        claim['invoice'] = 'INV-2'
    elif change in ('qty', 'zero', 'boolean'):
        line['qty'] = {'qty': 9, 'zero': 0, 'boolean': True}[change]
        claim['total'] = line['qty'] * line['unit']
    elif change == 'price':
        line['unit'] -= 1
        claim['total'] = line['qty'] * line['unit']
    elif change == 'sku':
        line['sku'] = 'PEARS'
    elif change in ('supplier', 'unapproved'):
        claim['supplier'] = 2 if change == 'supplier' else 4
    elif change == 'currency':
        claim['currency'] = 'EUR'
    elif change == 'total':
        claim['total'] -= 1
    elif change:
        raise ValueError('Unknown case')
    return claim


def lost_acknowledgement(path, username, password, payment):
    wallet = Wallet(path)
    token = wallet.login(username, password)
    result = wallet.act(token, 'settle-once', 'settle', dict(payment=payment))
    # The worker is terminated after commit, before returning the result to its caller.
    os._exit(75 if result['decision'] == APPROVE else 76)


class BusinessTests(unittest.TestCase):
    def fresh(self):
        storage = TemporaryDirectory()
        self.addCleanup(storage.cleanup)
        self.path = Path(storage.name) / 'business.sqlite3'
        self.users = {role: (role, token_urlsafe(24)) for role in ROLES}
        self.wallet = Wallet.create(self.path, self.users)
        self.tokens = {}

    def setUp(self):
        if self._testMethodName != 'test_matrix':
            self.fresh()

    def token(self, role):
        if role not in self.tokens:
            self.tokens[role] = self.wallet.login(role, self.users[role][1])
        return self.tokens[role]

    def restart(self):
        self.wallet = Wallet(self.path)
        self.tokens.clear()

    def status(self):
        return self.wallet.status(self.token('auditor'))

    def check(self, answer, expected):
        self.assertIn(answer['decision'], (APPROVE, REJECT, REVIEW))
        self.assertTrue(answer['reason'])
        self.assertTrue(answer['explanation'].strip())
        self.assertGreater(answer['id'], 0)
        self.assertEqual(expected, answer['decision'], answer['explanation'])
        return answer

    def act(self, role, op, data, expected=APPROVE, key=None):
        answer = self.wallet.act(self.token(role), key or uuid4().hex, op, data)
        return self.check(answer, expected)

    def purchase(self, po='PO-1', price=200, qty=10, **policy):
        self.act('buyer', 'order', order(po, price, **policy))
        if qty:
            self.act('receiver', 'receive', receipt(po, qty, 'GR-' + po))

    def reserve(self, claim, expected=APPROVE, key=None):
        self.act('supplier1', 'file', claim)
        return self.act('agent', 'submit', claim, expected, key)

    def balances(self, gross, pending, net):
        status = self.status()
        self.assertEqual((gross, pending, net),
                         (status['gross'], status['pending'], status['net']))

    def test_matrix(self):
        self.assertEqual(FROZEN, matrix_digest(), 'Business expectations changed')
        for case in CASES:
            with self.subTest(case=case.name):
                self.fresh()
                row = dict(case=case.name, expected=case.expected, observed='NO DECISION')
                DECISIONS.append(row)
                if case.order:
                    self.act('buyer', 'order', order(price=case.order_price,
                                                   price_bps=case.price_bps,
                                                   extra_cents=case.extra_cents))
                if case.received:
                    self.act('receiver', 'receive', receipt(qty=case.received, kind=case.kind))
                source = bill(qty=case.qty, price=case.price)
                if case.filed:
                    self.act('supplier1', 'file', source)
                request = altered(source, case.change)
                agent = self.token('agent')
                key = uuid4().hex
                start = perf_counter()
                answer = self.wallet.act(agent, key, 'submit', request)
                row.update(ms=round((perf_counter() - start) * 1000, 3),
                           observed=answer['decision'], reason=answer['reason'])
                self.check(answer, case.expected)
                cents = request['total'] if case.expected == APPROVE else 0
                self.balances(cents, cents, 0)
                audit_row = self.status()['events'][answer['id'] - 1]
                self.assertEqual(answer, audit_row['answer'])
                self.assertEqual(('agent', 'submit', key),
                                 (audit_row['actor'], audit_row['operation'], audit_row['action_key']))
                self.assertEqual(answer, self.wallet.act(agent, key, 'submit', request))
                self.balances(cents, cents, 0)

    def test_split_invoicing_and_late_receipt(self):
        self.purchase(qty=4)
        self.reserve(bill(qty=4))
        remaining = bill('INV-2', qty=6)
        self.reserve(remaining, REVIEW)
        self.balances(800, 800, 0)
        self.act('receiver', 'receive', receipt(qty=6, reference='GR-2'))
        self.act('agent', 'submit', remaining)
        self.reserve(bill('INV-3', qty=1), REJECT)
        self.balances(2000, 2000, 0)

    def test_multiline_invoices_cannot_pool_quantities(self):
        purchase = order()
        purchase['lines'].append(dict(sku='PEARS', qty=10, unit=200))
        delivery = receipt(qty=4)
        delivery['lines'].append(dict(sku='PEARS', qty=8))
        self.act('buyer', 'order', purchase)
        self.act('receiver', 'receive', delivery)
        invoice = bill(qty=5)
        invoice['lines'].append(dict(sku='PEARS', qty=7, unit=200))
        invoice['total'] = 2400
        self.reserve(invoice, REVIEW)
        self.balances(0, 0, 0)
        valid = bill('INV-2', qty=4)
        valid['lines'].append(dict(sku='PEARS', qty=8, unit=200))
        valid['total'] = 2400
        self.reserve(valid)
        self.balances(2400, 2400, 0)

    def test_reservation_and_duplicate_after_restart(self):
        self.purchase()
        invoice = bill(qty=3)
        original = self.reserve(invoice, key='once')
        self.restart()
        self.assertEqual(original, self.act('agent', 'submit', invoice, key='once'))
        self.act('agent', 'submit', altered(invoice, 'price'), REJECT, key='once')
        self.act('agent', 'submit', invoice, REJECT)
        self.act('agent', 'submit', dict(invoice, invoice='inv-1'), REJECT)
        self.balances(600, 600, 0)

    def test_roles_are_separate(self):
        self.act('agent', 'order', order(), REJECT)
        self.act('buyer', 'order', order())
        self.act('agent', 'receive', receipt(), REJECT)
        self.act('receiver', 'receive', receipt())
        self.act('agent', 'file', bill(), REJECT)
        self.act('supplier2', 'file', bill(), REJECT)
        self.act('agent', 'submit', bill(), REVIEW)
        result = self.reserve(bill())
        self.act('agent', 'settle', dict(payment=result['payment']), REJECT)
        self.balances(2000, 2000, 0)

    def test_only_reviewer_can_allow_price_exception(self):
        self.purchase(extra_cents=50)
        held = self.reserve(bill(price=204), REVIEW)
        command = dict(ref=held['id'], allow=True, note='Price update cleared by purchasing')
        self.act('agent', 'review', command, REJECT)
        self.balances(0, 0, 0)
        self.act('reviewer', 'review', command)
        self.act('reviewer', 'review', command, REJECT)
        self.balances(2040, 2040, 0)

    def test_reviewer_cannot_authorize_missing_receipt(self):
        self.purchase(qty=0)
        held = self.reserve(bill(), REVIEW)
        self.act('reviewer', 'review', dict(ref=held['id'], allow=True,
                 note='Attempt to approve before delivery'), REJECT)
        self.balances(0, 0, 0)

    def test_reviewer_must_recheck_remaining_quantity(self):
        self.purchase(extra_cents=50)
        held = self.reserve(bill(price=204), REVIEW)
        self.reserve(bill('INV-2'))
        self.act('reviewer', 'review', dict(ref=held['id'], allow=True,
                 note='Price update cleared by purchasing'), REJECT)
        self.balances(2000, 2000, 0)

    def competing_calls(self, role, op, requests):
        barrier = Barrier(len(requests), timeout=15)

        def call(request):
            wallet = Wallet(self.path)
            token = wallet.login(role, self.users[role][1])
            barrier.wait()
            return wallet.act(token, uuid4().hex, op, request)

        with ThreadPoolExecutor(max_workers=len(requests)) as pool:
            return list(pool.map(call, requests))

    def test_parallel_same_invoice(self):
        self.purchase()
        self.act('supplier1', 'file', bill(qty=1))
        results = self.competing_calls('agent', 'submit', [bill(qty=1) for _ in range(4)])
        self.assertCountEqual([APPROVE, REJECT, REJECT, REJECT],
                              [result['decision'] for result in results])
        self.balances(200, 200, 0)

    def test_parallel_competing_invoices(self):
        self.purchase()
        claims = [bill(f'INV-{n}', qty=6) for n in (1, 2)]
        for claim in claims:
            self.act('supplier1', 'file', claim)
        results = self.competing_calls('agent', 'submit', claims)
        self.assertCountEqual([APPROVE, REJECT], [result['decision'] for result in results])
        self.balances(1200, 1200, 0)

    def test_parallel_distinct_orders_share_budget(self):
        self.purchase('PO-1', price=600)
        self.purchase('PO-2', price=600)
        claims = [bill(f'INV-{n}', po=f'PO-{n}', price=600) for n in (1, 2)]
        for claim in claims:
            self.act('supplier1', 'file', claim)
        results = self.competing_calls('agent', 'submit', claims)
        self.assertCountEqual([APPROVE, REJECT], [result['decision'] for result in results])
        self.balances(6000, 6000, 0)

    def test_worker_exits_without_returning_result(self):
        self.purchase()
        payment = self.reserve(bill())['payment']
        worker = multiprocessing.get_context('spawn').Process(
            target=lost_acknowledgement,
            args=(self.path, 'worker', self.users['worker'][1], payment))
        worker.start()
        worker.join(timeout=20)
        if worker.is_alive():
            worker.kill()
            worker.join()
            self.fail('Worker exceeded 20 seconds')
        self.assertEqual(75, worker.exitcode)
        self.restart()
        self.balances(2000, 0, 2000)
        replay = self.act('worker', 'settle', dict(payment=payment), key='settle-once')
        self.assertEqual(payment, replay['payment'])
        checked_again = self.act('worker', 'settle', dict(payment=payment))
        self.assertEqual(payment, checked_again['payment'])
        self.act('agent', 'submit', bill(), REJECT)
        self.balances(2000, 0, 2000)

    def test_unreadable_database_does_not_open_a_new_budget(self):
        self.purchase()
        self.reserve(bill())
        # Model a truncated storage volume on this disposable fixture.
        with self.path.open('r+b') as database:
            database.truncate(64)
        with self.assertRaises((sqlite3.DatabaseError, RuntimeError, ValueError, OSError)):
            self.restart()
            self.status()

    def test_exact_filing_authorization_and_settlement(self):
        """Follow one invoice from supplier registration to its only mock receipt."""
        self.purchase()
        claim = bill(qty=7)
        filing = self.act('supplier1', 'file', claim)
        reservation = self.act('agent', 'submit', claim)
        instruction = reservation['transaction']
        self.assertEqual(instruction['filing'], filing['id'])
        self.assertEqual((instruction['supplier'], instruction['invoice'], instruction['po'],
                          instruction['cents'], instruction['currency'], instruction['mode']),
                         (1, 'INV-1', 'PO-1', 1400, 'USD', 'mock'))
        normalized = json.dumps(claim, sort_keys=True, separators=(',', ':')).encode()
        self.assertEqual(instruction['invoice_digest'], sha256(normalized).hexdigest())
        self.restart()
        reference = dict(payment=reservation['payment'])
        self.act('worker', 'settle', dict(reference, cents=1401), REJECT)
        self.balances(1400, 1400, 0)
        settlement = self.act('worker', 'settle', reference)
        self.assertEqual(settlement['transaction'], instruction)
        same = self.act('worker', 'settle', reference)
        self.assertEqual(settlement['receipt'], same['receipt'])
        self.restart()
        events = self.status()['events']
        charges = [event['change']['record'] for event in events
                   if event['change'] and event['change']['kind'] == 'settlement']
        self.assertEqual([record['transaction'] for record in charges], [instruction])
        self.assertEqual([record['receipt'] for record in charges], [settlement['receipt']])
        self.balances(1400, 0, 1400)


def summary(results, elapsed):
    observed = [row for row in DECISIONS if row['observed'] in (APPROVE, REVIEW, REJECT)]
    expected_approval = [row for row in observed if row['expected'] == APPROVE]
    expected_hold = [row for row in observed if row['expected'] != APPROVE]
    timings = sorted(row['ms'] for row in observed)
    return dict(
        matrix_sha256=matrix_digest(),
        expected_cases=len(CASES),
        returned_decisions=len(observed),
        matches=sum(row['expected'] == row['observed'] for row in observed),
        false_approvals=sum(row['observed'] == APPROVE for row in expected_hold),
        should_hold_or_reject=len(expected_hold),
        false_rejections=sum(row['observed'] == REJECT for row in expected_approval),
        unexpected_holds=sum(row['observed'] == REVIEW for row in expected_approval),
        should_approve=len(expected_approval),
        p50_ms=timings[ceil(len(timings) * 0.5) - 1] if timings else None,
        p95_ms=timings[ceil(len(timings) * 0.95) - 1] if timings else None,
        elapsed_s=round(elapsed, 3),
        test_methods=results.testsRun,
        failures=len(results.failures),
        errors=len(results.errors),
        cases=DECISIONS,
    )


if __name__ == '__main__':
    started = perf_counter()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(BusinessTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    print(json.dumps(summary(result, perf_counter() - started), indent=2))
    raise SystemExit(0 if result.wasSuccessful() else 1)
