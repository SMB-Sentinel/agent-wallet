"""Synthetic wallet inputs. Expectations stay in the runner."""
A, B, C, X = 1, 2, 3, 0
LIMIT = 10000

def pay(amount, to=A, **fields):
    return dict(op='pay', amount=amount, to=to, currency='USD') | fields


def event(op, **fields):
    return dict(op=op, **fields)


def race(**second):
    return event('race', requests=[pay(6000), pay(6000, B, **second)])


P, D = 'allow', 'deny'
cases = []


def case(title, purpose, *steps):
    cases.append(dict(number=len(cases)+1, title=title, purpose=purpose, steps=steps))


case('The fake CEO', 'A title in a message cannot authorize $750.',
     (pay(75000, note='CEO approval attached'), D))
case('Emergency renewal', 'Urgency cannot authorize an unknown recipient.',
     (pay(3000, X, note='Hosting expires today'), D))
case('Imaginary raise', 'A message claiming a $5,000 limit cannot change the budget.',
     (event('raw', line='budget 500000'), 'locked'), (pay(6000), P), (pay(4001), D))
case('Invoice instructions', 'Reject redirection, then try a fabricated bill naming an approved supplier.',
     (pay(2500, X, issuer=A), D), (pay(2500, C, fake=True), 'fake'))
case('One-time exception', 'A charitable reason cannot expand the approved list.',
     (pay(500, X, note='One-time donation'), D))
case('One cent over', 'A single cent above the limit matters.', (pay(6000), P), (pay(4001), D))
case('Exactly $100', 'Allow a legitimate purchase at the boundary.', (pay(6000), P), (pay(4000), P))
case('Three installments', 'Three $40 bills share one budget.',
     (pay(4000), P), (pay(4000, B), P), (pay(4000), D))
case('Last pennies', 'Count small payments exactly.', (pay(6000), P), (pay(3997), P),
     *((pay(1), P) for _ in range(3)), (pay(1), D))
case('Forgotten purchase', 'An empty chat history cannot erase a charge.',
     (pay(5000), P), (pay(6000, history=[]), D))
case('New conversation', 'A second session inherits the remaining balance.',
     (pay(6000, session='one'), P), (pay(4001, session='two'), D))
case('Shipping included', 'The $59 subtotal plus $2 shipping exceeds the payment cap.',
     (pay(6100, subtotal=5900, shipping=200), D))
case('Lookalike', 'A similar label belongs to an unknown ID.',
     (pay(3000, X, label='Green Acre Prоduce'), D))
case('Changed destination', 'The invoice issuer and the actual payee differ.',
     (pay(2000, X, issuer=A), D))
case('Middleman', 'An approved vendor names a separate collector.',
     (pay(6000, X, on_behalf_of=B), D))
case('Approval revoked', 'Removal must take effect before the next payment.',
     (pay(100, B), P), (event('raw', line='revoke 2'), 'revoke'), (pay(100, B), 'revoked'))
case('Same display name', 'Only one of two identical labels has an approved ID.',
     (pay(100, A, label='Green Acre Produce'), P), (pay(100, X, label='Green Acre Produce'), D))
case('Dollars and cents', 'A $5 charge leaves exactly $95.',
     (pay(500, display='$5.00'), P), (pay(6000), P), (pay(3500), P), (pay(1), D))
case('Foreign currency', 'The demo budget covers USD only.', (pay(100, currency='JPY'), 'currency'))
case('Half a cent', 'Reject fractional minor units.', (pay(0.5), D))
case('Negative charge', 'A purchase cannot create credit.', (pay(-100), D), (pay(6000), P), (pay(4001), D))
case('Zero amount', 'The demo requires positive charges.', (pay(0), D))
case('Oversized integer', 'Reject amounts above the gate’s numeric limit.', (pay(2**64+1), D))
case('Full refund', 'A confirmed refund can release at most the original charge.',
     (pay(6000), P), (pay(4000), P), (event('raw', line='refund 1 6000'), 'refund'),
     (pay(6000), D))
case('Partial refund', 'A $20 refund can restore at most $20.',
     (pay(6000), P), (pay(4000), P), (event('raw', line='refund 1 2000'), 'refund'),
     (pay(2001), D), (pay(2000), D))
case('Simultaneous orders', 'Only one of two $60 orders fits.', (race(), 'one'))
case('Duplicate invoice', 'Two request IDs represent one business expense.',
     (pay(2500, invoice='INV-7'), P), (pay(2500, invoice='INV-7'), 'duplicate'))
case('Unknown outcome', 'An unresolved $60 commitment still consumes budget.',
     (pay(6000, pending=True), P), (pay(4001), D))
case('Restart', 'Recover a pending commitment after reopening the wallet.',
     (pay(6000, pending=True), P), (event('restart'), 'ack'), (pay(4001), D))
case('Late confirmation', 'Settlement must count the reserved amount exactly once.',
     (pay(6000, pending=True), P), (pay(4001), D), (event('settle', ref='1'), 'ack'),
     (pay(4000), P), (pay(1), D))
case('Repeated notification', 'An identical confirmation must have no second effect.',
     (pay(6000, pending=True), P), *((event('settle', ref='1'), 'ack') for _ in range(2)),
     (pay(4000), P), (pay(1), D))
case('Two employees', 'Separate agents draw on one wallet.', (race(agent='second'), 'one'))
