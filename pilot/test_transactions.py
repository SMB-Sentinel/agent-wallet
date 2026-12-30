"""Storage fault tests for the mock pilot, using disposable databases."""

from contextlib import closing
import multiprocessing
import os
from pathlib import Path
from secrets import token_urlsafe
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from uuid import uuid4

from pilot import independent_tests as sample
from pilot.checks import PolicyUnavailable
from pilot.engine import APPROVE, REJECT, REVIEW, Wallet


def exit_before_commit(path, password, payment):
    wallet = Wallet(path)
    token = wallet.login('worker', password)
    append = wallet.store.append

    def write_and_exit(*args):
        append(*args)
        os._exit(81)

    wallet.store.append = write_and_exit
    wallet.act(token, 'settlement-recovery', 'settle', {'payment': payment})
    os._exit(82)


class TransactionTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / 'wallet.sqlite3'
        self.accounts = {role: (role, token_urlsafe(20)) for role in sample.ROLES}
        self.wallet = Wallet.create(self.path, self.accounts)
        self.tokens = {}

    def token(self, role):
        if role not in self.tokens:
            self.tokens[role] = self.wallet.login(role, self.accounts[role][1])
        return self.tokens[role]

    def act(self, role, op, payload, expected=APPROVE, key=None):
        result = self.wallet.act(self.token(role), key or uuid4().hex, op, payload)
        self.assertEqual(expected, result['decision'], result['explanation'])
        return result

    def file_order(self, **policy):
        self.act('buyer', 'order', sample.order(**policy))
        self.act('receiver', 'receive', sample.receipt())

    def test_worker_death_after_writing_before_commit_rolls_back(self):
        self.file_order()
        bill = sample.bill()
        self.act('supplier1', 'file', bill)
        approved = self.act('agent', 'submit', bill)
        payment = approved['payment']
        worker = multiprocessing.get_context('spawn').Process(
            target=exit_before_commit, args=(self.path, self.accounts['worker'][1], payment),
        )
        worker.start()
        worker.join(15)
        if worker.is_alive():
            worker.kill()
            worker.join()
            self.fail('The worker did not reach its database write.')
        self.assertEqual(worker.exitcode, 81)

        self.wallet = Wallet(self.path)
        state = self.wallet.status(self.token('auditor'))
        self.assertEqual((2000, 2000, 0), (state['gross'], state['pending'], state['net']))
        self.assertFalse(any(e['operation'] == 'settle' for e in state['events']))
        result = self.act('worker', 'settle', {'payment': payment}, key='settlement-recovery')
        self.assertEqual(approved['transaction'], result['transaction'])
        retry = self.act('worker', 'settle', {'payment': payment})
        self.assertEqual(result['receipt'], retry['receipt'])
        self.assertEqual(2000, self.wallet.status(self.token('auditor'))['net'])

    def test_journal_detects_corrupted_event_data(self):
        self.file_order()
        auditor = self.token('auditor')
        agent = self.token('agent')
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute('UPDATE events SET body=? WHERE id=1', ('{}',))
        with self.assertRaisesRegex(RuntimeError, 'integrity'):
            self.wallet.status(auditor)
        with self.assertRaisesRegex(RuntimeError, 'integrity'):
            self.wallet.act(agent, 'payment', 'submit', sample.bill())

    def test_policy_failure_holds_without_using_budget(self):
        self.file_order()
        claim = sample.bill()
        self.act('supplier1', 'file', claim)
        with patch('pilot.checks.authorize', side_effect=PolicyUnavailable('No response')):
            result = self.act('agent', 'submit', claim, REVIEW)
        self.assertEqual(result['reason'], 'policy-unavailable')
        self.assertEqual(0, self.wallet.status(self.token('auditor'))['gross'])

    def test_other_open_reviews_close_when_the_invoice_is_resolved(self):
        self.file_order(extra_cents=50)
        claim = sample.bill(price=204)
        self.act('supplier1', 'file', claim)
        review_one = self.act('agent', 'submit', claim, REVIEW)
        review_two = self.act('agent', 'submit', claim, REVIEW)
        self.act('reviewer', 'review', {'ref': review_one['id'], 'allow': True, 'note': 'Checked price.'})
        self.act('reviewer', 'review', {'ref': review_two['id'], 'allow': False, 'note': 'Stale review.'}, REJECT)
        self.assertEqual(2040, self.wallet.status(self.token('auditor'))['gross'])


if __name__ == '__main__':
    unittest.main()
