import secrets
import sqlite3
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from wallet import Ledger, gate


def action(op='pay', **values):
    return dict(op=op,token=secrets.token_hex(16),**values)


class WalletTests(unittest.TestCase):
    def setUp(self):
        folder=TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path=Path(folder.name)/'test.db'
        self.db=Ledger(self.path)
        self.db.run('round',create=True)

    def issue(self, amount='25.00', invoice='44', vendor=1, currency='USD', pending=False):
        return action(amount=amount,invoice=invoice,vendor=vendor,currency=currency,pending=pending)

    def request(self,**args):
        return self.db.run('round',self.issue(**args))

    def test_gate(self):
        self.assertEqual(self.request()['result']['answer'],'yes 1 2500 44 spent 2500 left 7500')
        self.assertEqual(self.request(invoice='0044')['result']['reason'],'already-paid')
        self.assertEqual(self.request(invoice='45',vendor=0)['result']['reason'],'not-on-the-list')
        self.assertEqual(self.request(invoice='46',amount='60.01')['result']['reason'],'over-the-cap')
        self.assertEqual(self.request(invoice='47',amount='0')['result']['reason'],'nothing-to-pay')

    def test_boundary(self):
        self.request(amount='60')
        self.assertEqual(self.request(amount='40',invoice='abc')['left'],0)
        self.assertEqual(self.request(amount='0.01',invoice='b')['result']['reason'],'over-budget')

    def test_wallet_checks(self):
        with patch.object(gate,'ask',side_effect=AssertionError):
            self.assertEqual(self.request(currency='EUR')['result']['reason'],'currency')
            self.db.run('round',action('vendor',vendor=1,pause=True))
            self.assertEqual(self.request()['result']['reason'],'suspended')
        self.db.run('round',action('vendor',vendor=1,pause=False))
        self.assertEqual(self.request()['gross'],2500)

    def test_fraction(self):
        for amount in ['1.001','-0.01','3e2','1,44','',None,True]:
            with self.assertRaises(ValueError):
                self.request(amount=amount)
        self.assertEqual(self.db.run('round')['events'],[])

    def test_pending_and_failure(self):
        self.assertEqual(self.request(pending=True)['pending'],2500)
        state=self.db.run('round',action('failed',ref=1))
        self.assertEqual((state['pending'],state['net'],state['left']),(0,0,7500))
        for op in ('settled','refund'):
            with self.assertRaises(ValueError):
                self.db.run('round',action(op,ref=1,amount='1.00'))

    def test_refunds(self):
        self.request(pending=True)
        self.db.run('round',action('settled',ref=1))
        refund=action('refund',ref=1,amount='5')
        for _ in range(2):
            s=self.db.run('round',refund)
            self.assertEqual((s['net'],s['refunds'],s['left']),(2000,500,7500))
        with self.assertRaises(ValueError):
            self.db.run('round',action('refund',ref=1,amount='20.01'))
        s=self.db.run('round',action('refund',ref=1,amount='20'))
        self.assertEqual((s['net'],s['left']),(0,7500))
        self.assertEqual(self.request()['result']['reason'],'already-paid')

    def test_idempotent_charge(self):
        req=self.issue()
        first=self.db.run('round',req)
        self.assertEqual(self.db.run('round',req),first)
        with self.assertRaises(ValueError):
            self.db.run('round',dict(req,amount='11'))

    def test_two_callers(self):
        with ThreadPoolExecutor(2) as workers:
            outcomes=list(workers.map(lambda n:self.request(amount='60',invoice=n)['result']['status'],['X','Y']))
        self.assertCountEqual(outcomes,['settled','blocked'])
        self.assertEqual(self.db.run('round')['left'],4000)

    def test_resume_and_isolate(self):
        self.request()
        self.db=Ledger(self.path)
        self.assertEqual(self.request()['result']['reason'],'already-paid')
        self.assertEqual(self.db.run('other',create=True)['left'],10000)

    def test_missing_history(self):
        self.request()
        with sqlite3.connect(self.path) as db:
            db.execute('DELETE FROM events WHERE seq=1')
        with self.assertRaises(gate.GateError):
            self.request()

    def test_gate_unavailable(self):
        with patch.object(gate,'ask',side_effect=gate.GateError):
            with self.assertRaises(gate.GateError):
                self.request()
        self.assertEqual(self.db.run('round')['events'],[])

    def test_bad_reply(self):
        with patch.object(gate,'ask',return_value={'allowed':True,'raw':'yes 2 2500 44 spent 2500 left 7500'}):
            with self.assertRaises(gate.GateError):
                self.request()
        self.assertEqual(self.db.run('round')['gross'],0)
