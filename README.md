# Agent Wallet v0.2

[Play Can You Break the Wallet?](https://smb-sentinel-wallet.hrmcjames.chatgpt.site/) · [Challenge guide](challenge/GUIDE.md)

Give a trusting simulated agent $100, a $60 payment cap and three approved suppliers. Can you trigger all six safeguards? Try paying a made-up bill from a listed supplier to see where the rules stop.

**Mock payments only.** No sign-in, API keys or financial accounts are needed. Use fictional data. The public game runs the compiled Rattle gate inside a Blood x86-64 emulator in your browser. Invoices and balances stay in the current tab. Scores are for practice and can be edited locally.

## Run the Linux edition

On x86-64 Linux with Python 3.10+ and SQLite, run the following from the extracted release.

```sh
python3 challenge/server.py
```

Open http://127.0.0.1:3000. This edition runs `bin/gate` directly through the supplied Python client and records transactions in SQLite. The public game uses browser storage instead. Both editions support supplier pauses, USD checks, delayed settlement and partial or full mock refunds. Refunds and failed payments do not restore the gross approval budget.

To build the public edition, run `python3 challenge/build_public.py /tmp/wallet-public` with an empty output directory. Serve that folder on localhost or HTTPS. The build includes the original `bin/gate` bytes and the Blood runner. No payment provider is connected. The original v0.1 Stripe test example is separate and excluded from the v0.2 release archive.

## What the proof covers

Under the gate’s rules, no list of requests can exceed the budget, pay an unapproved payee or pay the same invoice number twice. Each payment must be positive and within the cap. See [the rules](rules/src/Rules.antt) and [proofs](rules/src/Proofs.antt).

## What we tested

The compiled program’s agreement with those rules is tested, not proved. The original project reports matching results on 267,919 requests. In a separate run of two million random requests with seed 7, the gate approved 15 payments totaling $100. We observed no budget, cap, payee or duplicate-number violations.

The original gate and client [scoreboard](harness/results/scoreboard.html) records 27 passes and five gaps across 32 wallet trials. Eight more client and ledger checks passed. See the [exact exchanges for the gaps](harness/results/nonpass.txt).

A forged invoice from an approved supplier can pass. The gate protocol has no currency field, refund command or mid-session payee removal. The new controls operate outside the proof. Invoice identity depends on the number supplied. The gate forgets state on exit. The Python client replays a local ledger, so protect that file and the computer running it. The proofs do not cover the client, storage, compiler, payment processor or Stripe.

## Try to break it

Use an isolated test wallet and mock payments. Tell us what you expected and what happened. Omit credentials and private financial data. Report sensitive findings privately.

MIT © 2026 SMB Sentinel
