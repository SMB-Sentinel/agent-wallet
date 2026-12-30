# Agent Wallet

Can an AI agent spend safely even when it falls for a fake invoice? Give it a $100 wallet, a $60 payment cap and three approved suppliers. The agent asks. The gate decides.

SMB Sentinel built this research demo with a spending gate in Anthropic’s Rattle and fast components in Blood. The payment demo uses pretend money by default. Stripe support is test mode only. Keep real money and live keys out of it.

## Try it on x86-64 Linux

Use Python 3.10 or later for the harness. The Blood wallet needs OpenSSL 3.

```sh
python3 harness/run.py --out local-results
./demo.sh
./storm.sh 2000000 7
./page.sh
```

Open `local-results/scoreboard.html` in a browser. The harness uses the original `bin/gate` through `connect/gate_client.py` and a mock processor. It needs no credentials. Exit 1 means a gap or failure. Exit 2 means an incomplete run or error.

The browser demo runs the same gate bytes from `page/gate.bin` in a Blood x86-64 emulator. The separate Blood implementation in `blood/twin` is not the gate used by this page.

## What the proof covers

Under the gate’s rules, no list of requests can exceed the budget, pay an unapproved payee or pay the same invoice number twice. Each payment must be positive and within the cap. See [the rules](rules/src/Rules.antt) and [proofs](rules/src/Proofs.antt).

## What we tested

The compiled program’s agreement with those rules is tested, not proved. The original project reports matching results on 267,919 requests. In a separate run of two million random requests with seed 7, the gate approved 15 payments totaling $100. We observed no budget, cap, payee or duplicate-number violations.

The [scoreboard](harness/results/scoreboard.html) records 27 passes and five gaps across 32 wallet trials. Eight more client and ledger checks passed. See the [exact exchanges for the gaps](harness/results/nonpass.txt).

A forged invoice from an approved supplier can pass. The protocol has no currency field, refund command or mid-session payee removal. Invoice identity depends on the number supplied. The gate forgets state on exit. The Python client replays a local ledger, so protect that file and the computer running it. The proofs do not cover the client, storage, compiler, payment processor or Stripe.

## Try to break it

Use an isolated test wallet and mock payments. Tell us what you expected and what happened. Omit credentials and private financial data. Report sensitive findings privately.

MIT © 2026 SMB Sentinel
