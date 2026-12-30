"""Authenticated three-way matching and an atomic, simulated settlement."""

from collections import Counter, defaultdict
from dataclasses import dataclass
import re
import time

from pilot import checks
from pilot.store import Store, encode, fingerprint

APPROVE = 'APPROVE'
REJECT = 'REJECT'
REVIEW = 'REQUIRE HUMAN REVIEW'
SUPPLIERS = {1: 'mock:green-acre', 2: 'mock:bayline', 3: 'mock:palm-linen'}
ACCESS = {
    'order': {'buyer'}, 'receive': {'receiver'}, 'file': {'supplier1', 'supplier2', 'supplier3'},
    'submit': {'agent'}, 'review': {'reviewer'}, 'settle': {'worker'},
}
IDENTIFIER = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,47}')
ACTION_KEY = re.compile(r'[A-Za-z0-9_-]{1,64}')


class Refused(ValueError):
    def __init__(self, reason, explanation):
        self.reason = reason
        super().__init__(explanation)


def need(condition, explanation, reason='invalid-document'):
    if not condition:
        raise Refused(reason, explanation)


def fields(value, required, optional=frozenset()):
    need(type(value) is dict and set(required) <= value.keys() <= set(required) | optional,
         'Provide the required fields and remove any unexpected fields.')


def identifier(value):
    need(type(value) is str and IDENTIFIER.fullmatch(value),
         'Use an identifier of at most 48 ASCII letters, digits, dots, dashes or underscores.')
    return value.upper()


def integer(value, lower, upper):
    need(type(value) is int and lower <= value <= upper,
         f'Use a whole integer between {lower:,} and {upper:,}.')
    return value


def supplier_and_currency(payload):
    need(type(payload['supplier']) is int and payload['supplier'] in SUPPLIERS,
         'The supplier is outside this wallet’s approved supplier list.', 'supplier')
    need(payload['currency'] == 'USD', 'This pilot accepts USD invoices only.', 'currency')
    return dict(supplier=payload['supplier'], currency='USD')


def lines(value, *, priced=True):
    need(type(value) is list and 1 <= len(value) <= 64, 'Provide between 1 and 64 lines.')
    result = {}
    for line in value:
        fields(line, {'sku', 'qty', 'unit'} if priced else {'sku', 'qty'})
        sku = identifier(line['sku'])
        need(sku not in result, f'Combine the repeated lines for {sku}.')
        parsed = dict(sku=sku, qty=integer(line['qty'], 1, 1_000_000))
        if priced:
            parsed['unit'] = integer(line['unit'], 1, 100_000_000)
        result[sku] = parsed
    return [result[sku] for sku in sorted(result)]


def invoice(payload):
    fields(payload, {'po', 'supplier', 'currency', 'invoice', 'lines', 'total'})
    parsed = dict(po=identifier(payload['po']), invoice=identifier(payload['invoice']),
                  **supplier_and_currency(payload), lines=lines(payload['lines']))
    value = line_total(parsed['lines'])
    need(type(payload['total']) is int and payload['total'] == value,
         'The stated invoice total must equal the sum of quantity × unit price.', 'invoice-total')
    return dict(parsed, total=value)


def line_total(items):
    return sum(line['qty'] * line['unit'] for line in items)


def invoice_key(claim):
    return claim['supplier'], claim['invoice']


def payment_for(wallet, filing, claim):
    return dict(payment=f'{wallet}-{filing}', filing=filing, supplier=claim['supplier'],
                invoice=claim['invoice'], po=claim['po'], currency=claim['currency'],
                cents=claim['total'], destination=SUPPLIERS[claim['supplier']], mode='mock',
                invoice_digest=fingerprint(claim))


def answer(decision, reason, explanation, **details):
    return dict(decision=decision, reason=reason, explanation=explanation, **details)


def approve(reason, explanation, **details):
    return answer(APPROVE, reason, explanation, **details)


def hold(reason, explanation):
    return answer(REVIEW, reason, explanation)


class Records:
    """Rebuild business state from the checked, ordered audit journal."""

    def __init__(self, wallet, events):
        self.wallet = wallet
        self.orders = {}
        self.receipts = set()
        self.received = defaultdict(Counter)
        self.filings = {}
        self.reservations = {}
        self.reserved_invoices = set()
        self.billed_units = defaultdict(Counter)
        self.billed_cents = defaultdict(Counter)
        self.reviews = {}
        self.reviewed = set()
        self.declined = set()
        self.transfers = {}
        for event in events:
            if event['change']:
                self.apply(event['answer']['id'], event['change'])

    def apply(self, seq, change):
        kind = change['kind']
        body = change['record']
        if kind == 'order':
            self.orders[body['po']] = body
        elif kind == 'receipt':
            self.receipts.add(body['receipt'])
            self.received[body['po']].update({line['sku']: line['qty'] for line in body['lines']})
        elif kind == 'filing':
            self.filings[invoice_key(body)] = (seq, body)
        elif kind == 'review-request':
            self.reviews[seq] = body
        elif kind == 'review-denied':
            self.reviewed.add(body['ref'])
            self.declined.add(invoice_key(self.reviews[body['ref']]))
        elif kind == 'reservation':
            transaction = body['transaction']
            key = invoice_key(transaction)
            filing, claim = self.filings[key]
            if (key in self.reserved_invoices or transaction != payment_for(self.wallet, filing, claim)
                    or body['binding'] != fingerprint(transaction)):
                raise RuntimeError('The reservation disagrees with the filed invoice.')
            self.reserved_invoices.add(key)
            self.reservations[transaction['payment']] = body
            for line in claim['lines']:
                self.billed_units[claim['po']][line['sku']] += line['qty']
                self.billed_cents[claim['po']][line['sku']] += line['qty'] * line['unit']
            if 'ref' in body:
                self.reviewed.add(body['ref'])
        elif kind == 'settlement':
            payment = body['transaction']['payment']
            reserved = self.reservations[payment]
            if (payment in self.transfers or body['transaction'] != reserved['transaction']
                    or body['binding'] != reserved['binding']):
                raise RuntimeError('Mock settlement disagrees with its reservation.')
            self.transfers[payment] = body
        else:
            raise RuntimeError('Unknown wallet journal entry.')


def change(kind, record):
    return dict(kind=kind, record=record)


def record_order(state, payload):
    fields(payload, {'po', 'supplier', 'currency', 'lines'}, {'price_bps', 'extra_cents'})
    po = identifier(payload['po'])
    need(po not in state.orders, f'Purchase order {po} is already authorized.', 'duplicate-order')
    details = dict(po=po, **supplier_and_currency(payload), lines=lines(payload['lines']),
                   price_bps=integer(payload.get('price_bps', 0), 0, 10_000),
                   extra_cents=integer(payload.get('extra_cents', 0), 0, 1_000_000_000))
    return approve('order-registered', f'The buyer authorized purchase order {po}.'), change('order', details)


def record_receipt(state, payload):
    fields(payload, {'po', 'receipt', 'lines'}, {'kind'})
    po, receipt = identifier(payload['po']), identifier(payload['receipt'])
    need(po in state.orders, f'Authorize purchase order {po} before receiving it.', 'missing-order')
    need(receipt not in state.receipts, f'Receipt {receipt} is already recorded.', 'duplicate-receipt')
    kind = payload.get('kind', 'goods')
    need(kind in ('goods', 'service'), 'Choose goods receipt or service completion.')
    delivered = lines(payload['lines'], priced=False)
    ordered = {line['sku']: line['qty'] for line in state.orders[po]['lines']}
    for line in delivered:
        sku = line['sku']
        need(state.received[po][sku] + line['qty'] <= ordered.get(sku, 0),
             f'{sku} exceeds the authorized quantity on {po}.', 'receipt-quantity')
    details = dict(po=po, receipt=receipt, kind=kind, lines=delivered)
    return approve('receipt-registered', f'The receiver recorded {receipt} against {po}.'), change('receipt', details)


def record_filing(state, role, payload):
    claim = invoice(payload)
    need(role == f"supplier{claim['supplier']}", 'Sign in as the supplier filing this invoice.', 'supplier-identity')
    prior = state.filings.get(invoice_key(claim))
    if prior is not None:
        need(prior[1] == claim, 'That supplier invoice number already has different filed details.', 'duplicate-filing')
        return approve('already-filed', 'The same supplier invoice is already on file.'), None
    return approve('invoice-filed', f"Supplier invoice {claim['invoice']} is on file."), change('filing', claim)


@dataclass(frozen=True)
class PriceException:
    ref: int
    note: str


def reserve(state, claim, exception=None):
    po = claim['po']
    key = invoice_key(claim)
    need(key not in state.reserved_invoices,
         'A payment has already reserved this supplier invoice number.', 'duplicate-invoice')
    need(key not in state.declined, 'A reviewer declined this supplier invoice.', 'review-declined')
    order = state.orders.get(po)
    if order is None:
        return hold('missing-order', f'No authorized purchase order {po} is on file.'), None
    need(order['supplier'] == claim['supplier'], 'The invoice supplier differs from the one on the purchase order.',
         'supplier-mismatch')
    filing = state.filings.get(key)
    if filing is None:
        return hold('missing-filing', 'The authenticated supplier has yet to file a matching invoice.'), None
    filing_id, filed = filing
    need(claim == filed, 'The submitted invoice differs from the supplier’s filed record.', 'filed-invoice-mismatch')

    ceiling = line_total(order['lines']) + order['extra_cents']
    prior = sum(state.billed_cents[po].values())
    need(prior + claim['total'] <= ceiling,
         'This invoice plus previous reservations exceeds the authorized order value.', 'order-value')
    products = {line['sku']: line for line in order['lines']}
    short, variable = [], []
    for item in claim['lines']:
        sku = item['sku']
        need(sku in products, f'{sku} was never ordered on {po}.', 'unlisted-line')
        ordered = products[sku]
        assessed = checks.assess_line(ordered['qty'], ordered['unit'], state.received[po][sku],
                                      state.billed_units[po][sku], state.billed_cents[po][sku],
                                      item['qty'], item['unit'], item['qty'] * item['unit'],
                                      order['price_bps'], order['extra_cents'])
        need(assessed != 'REJECT_INVALID', f'{sku} has invalid quantities or arithmetic.', 'invalid-line')
        need(assessed != 'REJECT_OVERBILL', f'{sku} exceeds the ordered quantity or authorized value.', 'overbilling')
        if assessed == 'REVIEW_QUANTITY':
            short.append(sku)
        if assessed == 'REVIEW_PRICE':
            variable.append(sku)
    if short:
        return hold('receipt-quantity', 'The recorded delivery or completion is short for ' + ', '.join(short) + '.'), None

    transaction = payment_for(state.wallet, filing_id, filed)
    # Check the fixed budget and per-payment cap even on the manual review route.
    history = [p['transaction'] for p in state.reservations.values()]
    refusal, trace = checks.authorize(history, transaction)
    if refusal:
        explanations = {
            'over-the-cap': 'This invoice exceeds the wallet’s $60 per-payment cap.',
            'over-budget': 'This invoice exceeds the remaining $100 wallet budget.',
            'ledger-full': 'The gate’s approved invoice register is full.',
            'already-paid': 'The gate already reserved this filed invoice.',
            'nothing-to-pay': 'The requested amount must be positive.',
            'not-on-the-list': 'The gate does not authorize this supplier.',
        }
        return answer(REJECT, refusal, explanations[refusal], gate=trace), None
    if variable and exception is None:
        return (hold('price-variance', 'The unit price is outside tolerance for ' + ', '.join(variable) + '.'),
                change('review-request', claim))

    binding = fingerprint(transaction)
    details = dict(transaction=transaction, binding=binding)
    if exception is not None:
        details.update(ref=exception.ref, note=exception.note)
    return (approve('reserved', 'The wallet reserved the exact invoice amount for mock settlement.',
                    payment=transaction['payment'], transaction=transaction, gate=trace),
            change('reservation', details))


def review(state, payload):
    fields(payload, {'ref', 'allow', 'note'})
    ref = integer(payload['ref'], 1, 2**63 - 1)
    note = payload['note']
    need(type(payload['allow']) is bool and type(note) is str and 4 <= len(note.strip()) <= 500,
         'Choose approve or decline and write an explanation of 4–500 characters.')
    need(ref in state.reviews and ref not in state.reviewed,
         'Only an open price-variance decision can receive a manual exception.', 'review-ineligible')
    claim = state.reviews[ref]
    key = invoice_key(claim)
    need(key not in state.reserved_invoices and key not in state.declined,
         'This invoice has already been resolved.', 'review-ineligible')
    if not payload['allow']:
        return (answer(REJECT, 'review-declined', 'The reviewer declined the invoice.'),
                change('review-denied', dict(ref=ref, note=note.strip())))
    return reserve(state, claim, PriceException(ref, note.strip()))


def settle(state, payload):
    fields(payload, {'payment'})
    payment = payload['payment']
    need(type(payment) is str and payment in state.reservations,
         'Choose a known wallet reservation.', 'unknown-payment')
    reservation = state.reservations[payment]
    transaction = reservation['transaction']
    filing, claim = state.filings[invoice_key(transaction)]
    if transaction != payment_for(state.wallet, filing, claim) or fingerprint(transaction) != reservation['binding']:
        raise RuntimeError('The payment does not match its approval.')
    previous = state.transfers.get(payment)
    if previous is not None:
        return approve('already-settled', 'This mock payment already settled once.',
                       payment=payment, receipt=previous['receipt'], transaction=transaction), None
    receipt = f'mock-{payment}'
    return (approve('settled', 'Recorded one simulated settlement of the reserved invoice.',
                    payment=payment, receipt=receipt, transaction=transaction),
            change('settlement', dict(transaction=transaction, binding=reservation['binding'], receipt=receipt)))


class Wallet:
    def __init__(self, path):
        self.store = Store(path)

    @classmethod
    def create(cls, path, users):
        wallet = cls(path)
        wallet.store.initialize(users)
        return wallet

    def login(self, username, password):
        return self.store.login(username, password)

    def logout(self, token):
        self.store.logout(token)

    @staticmethod
    def _dispatch(state, role, operation, payload):
        if operation == 'file':
            return record_filing(state, role, payload)
        if operation == 'submit':
            return reserve(state, invoice(payload))
        handler = {'order': record_order, 'receive': record_receipt, 'review': review, 'settle': settle}
        return handler[operation](state, payload)

    def act(self, token, key, operation, payload):
        op = operation if type(operation) is str and operation in ACCESS else 'unknown'
        try:
            canonical = encode([op, payload])
            valid_payload = len(canonical) <= 32768
            request_hash = fingerprint(canonical) if valid_payload else ''
        except (TypeError, ValueError, RecursionError):
            valid_payload, request_hash = False, ''

        with self.store.transaction(write=True) as db:
            wallet, head, events = self.store.journal(db)
            identity = self.store.identify(db, token)
            actor, role = identity or ('', '')
            key_valid = type(key) is str and ACTION_KEY.fullmatch(key)
            retry_key = key if identity and key_valid and valid_payload else None
            old = next((event for event in events if retry_key is not None
                        and event['actor'] == actor and event['action_key'] == retry_key), None)
            delta = None
            if old is not None:
                if old['request_hash'] == request_hash:
                    return old['answer']
                response = answer(REJECT, 'idempotency-conflict', 'Use a new request key for changed input.')
                retry_key = None
            elif identity is None:
                response = answer(REJECT, 'authenticate', 'Sign in before submitting an action.')
            elif not key_valid or not valid_payload:
                response = answer(REJECT, 'invalid-request', 'Provide a valid request key and a bounded JSON document.')
            elif role not in ACCESS.get(op, ()):
                response = answer(REJECT, 'permission', 'The signed-in role cannot perform this action.')
            else:
                state = Records(wallet, events)
                try:
                    response, delta = self._dispatch(state, role, op, payload)
                except Refused as refusal:
                    response = answer(REJECT, refusal.reason, str(refusal))
                except checks.PolicyUnavailable:
                    response = hold('policy-unavailable', 'The wallet cannot verify its policy tools. '
                                    'Restore the approved executables before trying again.')

            seq = len(events) + 1
            if delta:
                state.apply(seq, delta)
            response['id'] = seq
            self.store.append(db, head, seq, actor, retry_key, request_hash,
                              dict(operation=op, at=int(time.time()), answer=response, change=delta))
            return response

    def status(self, token):
        with self.store.transaction() as db:
            identity = self.store.identify(db, token)
            if identity is None or identity[1] != 'auditor':
                raise PermissionError('Sign in as an auditor to inspect the wallet.')
            wallet, head, events = self.store.journal(db)
            state = Records(wallet, events)
        payments = [dict(p['transaction'], status='settled' if ref in state.transfers else 'reserved')
                    for ref, p in state.reservations.items()]
        gross = sum(p['cents'] for p in payments)
        net = sum(p['transaction']['cents'] for p in state.transfers.values())
        return dict(wallet=wallet, mode='mock', budget=checks.BUDGET, gross=gross, pending=gross - net,
                    net=net, remaining=checks.BUDGET - gross, payments=payments, events=events, audit_head=head)
