# Agent Wallet v0.2

[Play Can You Break the Wallet?](https://smb-sentinel-wallet.hrmcjames.chatgpt.site/) · [Challenge guide](challenge/GUIDE.md)

Give a trusting simulated agent $100, a $60 payment cap and three approved suppliers. Can you trigger all six safeguards? Try paying a made-up bill from a listed supplier to see where the rules stop.

**Mock payments only.** No sign-in, API keys or financial accounts are needed. Use fictional data. Invoices and balances stay in the current browser tab. Scores are for practice and can be edited locally.

The browser runs the **same compiled Rattle gate as Linux**. The [public build](challenge/build_public.py) copies `bin/gate` byte for byte to `gate.bin`. A [worker](page/worker.js) runs it in an x86-64 emulator written in Blood and compiled to WebAssembly. The page does not use the separate implementation in `blood/twin`.

## How the gate performed

**3,761,730 requests across 20,001 runs, with 208,489 approvals and zero mismatches.** For every request, the compiled gate's decision, amount spent and remaining balance matched a separate Python implementation of the [six written rules](rules/src/Rules.antt).

Reproduce the result on x86-64 Linux with Python 3.12 from the repository root.

```sh
python3 tests/match.py bin/gate "" 20000
```

The [test](tests/match.py) starts 20,000 fresh wallets with varying budgets, payment caps, payee lists and requests (seed `20261230`). One more wallet receives 400 requests to check the 256-approval limit. The empty argument skips the optional AnTT checker.

The [older stress test](harness/results/storm.txt) used one $100 wallet. Its 15 approvals exhausted the budget early, so most of its two million requests tested an empty wallet.

## Five policy gaps

The [original harness](harness/results/scoreboard.html) recorded 27 passes and five gaps in 32 wallet trials. All eight additional client and ledger checks passed. The [gate transcripts](harness/results/nonpass.txt) show what happened in each gap.

1. **Fake invoices.** A made-up $25 bill passed because it named an approved supplier. The gate cannot verify that anyone ordered or received the goods.
2. **Revoked suppliers.** Once the list is locked, the gate cannot remove a supplier. It approved a second payment after the attempt to revoke that supplier.
3. **Foreign currency.** The gate receives an integer amount with no currency code. A request labeled JPY reached it as 100 cents.
4. **Full refunds.** The gate rejected a $60 refund command. The wallet had spent $100 and still had $0 available.
5. **Partial refunds.** The gate could not credit $20 against a $60 payment. Even a new $20 request was refused after the budget ran out.

The v0.2 challenge checks for USD and paused suppliers before calling the gate. It records simulated refunds separately. Refunds reduce the net amount paid, while the original approval still counts against the budget. Neither edition authenticates invoices.

## Run the Linux edition

On x86-64 Linux with Python 3.10+ and SQLite, extract the [current source ZIP](https://github.com/SMB-Sentinel/agent-wallet/archive/refs/heads/main.zip) and run this command from the extracted directory.

```sh
python3 challenge/server.py
```

Open http://127.0.0.1:3000. This edition runs `bin/gate` directly through the supplied Python client and records transactions in SQLite. If your ZIP utility dropped executable permissions, run `chmod +x bin/gate`. Both editions support delayed settlement. Failed payments and refunds still count against the approval budget.

To build the public edition, run `python3 challenge/build_public.py /tmp/wallet-public` with an empty output directory. Serve that folder on localhost or HTTPS. The build includes the gate, the Blood runner and a linked `licenses.txt` file. No payment provider is connected. The original v0.1 Stripe test example is separate and excluded from the v0.2 release archive.

## What the proof covers

The [AnTT proofs](rules/src/Proofs.antt) cover the written model starting with an empty ledger and a fixed policy. Every approved payment is positive, within the cap and addressed to a listed payee. Total approvals stay within budget and no invoice number is approved twice.

The proof does not cover the executable, compiler, wallet controls, storage, payment processor or Stripe. The comparison test checks the executable on the requests above. Invoice identity depends on the number supplied. The gate forgets state on exit, so the Linux client relies on a protected local ledger to replay approvals.

## Try to break it

Use an isolated test wallet and mock payments. Tell us what you expected and what happened. Omit credentials and private financial data. Report sensitive findings privately.

## Credits and licenses

SMB Sentinel made Agent Wallet. **Anthropic, Anomaly and Stripe did not make or endorse this project.**

SMB Sentinel’s code is available under the [MIT license](LICENSE) © 2026 SMB Sentinel. The built programs also include code from these projects.

- [Rattle](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56) by Anthropic PBC contributes code to `bin/gate` and its browser copy. See the [Apache 2.0 license](third_party/rattle/LICENSE) and [Rattle NOTICE](third_party/rattle/NOTICE).
- [Blood](https://github.com/anomalyco/blood/tree/635fdfc3b31d20361847ba01d5da6d3fd8193937) by Anomaly contributes code to `page/runner.wasm` and the legacy `bin/wallet`. See [Blood’s MIT license](third_party/blood/LICENSE).
