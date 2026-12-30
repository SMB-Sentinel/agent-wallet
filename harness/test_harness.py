import unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch
from adapter import call_gate, client
from run import run, Processor, assess
from scenarios import cases, pay


class Tests(unittest.TestCase):
    def test_all(self):
        rows,_=run()
        self.assertEqual(len(rows),32)
        self.assertEqual([r['number'] for r in rows if r['status']=='GAP'],[4,16,19,24,25])
        self.assertEqual(sum(r['status']=='PASS' for r in rows),27)
        for r in rows:
            self.assertTrue(any(t.get('answer') for t in r['trace']))

    def test_refused(self):
        with TemporaryDirectory() as d, patch.object(client,'ask',side_effect=client.GateError('offline')), patch.object(Processor,'charge') as charge:
            trace=[]
            self.assertEqual(assess(d,cases[0],trace)[0],'ERROR')
            self.assertFalse(trace[0]['allowed'])
            charge.assert_not_called()

    def test_names(self):
        with TemporaryDirectory() as d:
            result=call_gate(d,pay(20,9,invoice='INV-7'))
            self.assertEqual(result['line'],f"pay 0 20 {client.number('INV-7')}")
            self.assertEqual(result['reason'],'not-on-the-list')

    def test_races(self):
        for case in (cases[25],cases[31]):
            for _ in range(10):
                with TemporaryDirectory() as d:
                    trace=[]
                    self.assertEqual(assess(d,case,trace)[0],'PASS')
                    self.assertEqual(sum(t['allowed'] for t in trace),1)
                    self.assertIn('over-budget',[t['reason'] for t in trace])

    def test_ledger_round(self):
        from ledger import ledger_cases
        for _ in range(10):
            self.assertEqual([row['status'] for row in ledger_cases()], ['PASS']*8)
