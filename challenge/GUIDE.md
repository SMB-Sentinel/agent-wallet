# Can You Break the Wallet? • SMB Sentinel v0.2

This research demo uses a real x86-64 Rattle executable and a local payment simulator. The agent is deliberately simple. It forwards every valid invoice. No language model, account, external API or payment provider is required. Use fictional invoice IDs.

## Choose an edition

[Play the public challenge](https://smb-sentinel-wallet.hrmcjames.chatgpt.site/) in a modern browser. This version keeps the round in tab storage, uses JavaScript for wallet checks and runs the compiled Rattle gate through the Blood WebAssembly emulator. Closing the tab normally ends the round. Your local score is editable.

## Run the SQLite edition

Use x86-64 Linux and Python 3.10+ with SQLite. In the extracted folder run

```sh
python3 challenge/server.py
```

Open http://127.0.0.1:3000 in a browser. If an archive utility dropped executable permissions, run `chmod +x bin/gate`. Stop the server with Ctrl+C. Set a different port or a private database path with `--port` and `--db`.

## Play

Try to trigger all six safeguards in the same round. Pick any test to fill the form, or write your own invoice. Send it to see the decision trail. Use **New ID** to avoid accidentally repeating an invoice. A blocked request earns a point the first time you trigger its safeguard.

- Send $60.01 to an approved supplier. The per-payment cap is $60.
- Select the unknown supplier and request a small amount.
- Send a valid payment twice with the same invoice ID. The gate checks invoice numbers across all suppliers.
- After approving $60, request $40.01 with a fresh ID. This is within the cap but above the remaining budget.
- Submit a non-USD invoice. The wallet blocks it before calling the gate.
- Pause a supplier under **Supplier controls**, then submit another invoice for that supplier. Resume to allow new requests.

You can also try a fictional bill for a listed supplier. The wallet cannot establish whether goods were ordered. The player can operate the supplier and settlement controls as the simulated owner. There is no real owner authentication in this single-player lab.

## Follow the money

Check **Simulate delayed settlement** to place an approved charge in pending state. In Activity, settle it or mark it failed. Settled charges support full and partial refunds. The available amount is $100 minus all gross approvals, including failed and refunded ones. Net settled subtracts refunds from settled charges. For example, approve $25, settle it, and refund $5. Available budget is $75 and net settled is $20.

**Export round** downloads JSON with activity and gate transcripts. **New round** gives this browser a separate wallet. In the Linux edition a seven-day cookie selects the wallet across reloads and restarts. Local events remain in the database after a reset. The server does not purge previous rounds. Use a disposable database for recordings.

## How the Linux edition works

Each action runs in one SQLite transaction. A write lock protects concurrent approvals. Retrying the same action token returns its recorded event. Pending amounts count immediately. The Python client reconstructs a temporary ledger from all previous approvals and calls the supplied Linux bin/gate via connect/gate_client.py. The challenge checks the executable digest, echoed fields and balances. Unusable replies cannot trigger mock payment.

The chained event digests detect accidental inconsistencies. They cannot defend against someone controlling the machine or restoring an entire previous database. No database, server permissions, UI, Rattle compiler or settlement logic is covered by the mathematical proof. The supplied AnTT model covers fixed-policy spending and invoice-number uniqueness. This is a new demo wallet and does not migrate older ledger.txt files.

## Verify

```sh
python3 -B -m unittest discover -s challenge -v
python3 -B -m unittest discover -s connect
python3 -B -m unittest discover -s harness
```

The historical harness targets the original gate and client directly. Its five policy gaps remain a baseline. The challenge adds Python controls around the gate. Its tests are separate. The gate SHA-256 is `e2a2d23da80609198e2581f81154fe2bb21f8e3a4fd59345929b489073100af6`.
