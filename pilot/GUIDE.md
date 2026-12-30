# Run the Agent Wallet invoice pilot

Use the supplied x86-64 Linux checkout or release archive with Python 3.10 or later. The two included executables run the reviewed Blood matcher and Rattle gate. The pilot needs no external services, financial accounts, or Python packages.

```sh
python3 -B -m pilot.server --data /tmp/sentinel-invoice-demo --port 3040
```

Open `http://127.0.0.1:3040` and import the `demo-accounts.json` file whose path the server prints. The first run creates the private directory, generates local training credentials and starts a $100 mock wallet. The import lets a single operator switch between the training roles in the browser. Keep this file inside the demo environment. The process listens on loopback. Try a different free port if needed.

Stop the server with Ctrl+C and use the same data path to resume. The invoice registry, reservations, settled receipts and audit log survive. Use a different new data path for a fresh simulated budget. Copying an older wallet file does not establish a valid recovery point.

## Four business workflows

| Example | Expected result |
| --- | --- |
| Partial delivery and invoicing | The buyer orders ten units at $2.00. The receiver logs four units and the supplier bills four. The worker settles $8.00. The next invoice for six units waits for the remaining delivery. After receipt, it reserves and settles $12.00. |
| Invented supplier invoice | The buyer and receiver provide matching terms and quantities. The agent invents an invoice number. The wallet returns **REQUIRE HUMAN REVIEW** because the supplier has never filed that invoice. The balance stays unchanged. |
| Unit price exception | The purchase order allows 1% price variance and $0.50 additional value. Ten units at $2.04 are outside tolerance and inside the $20.50 ceiling. A reviewer records a reason, the wallet rechecks the evidence and the worker settles the approved $20.40. |
| Completed service | The receiver records completed units as a service record. The supplier files the invoice and the agent submits it for the same approval path. |

Select an example and run each step. Use **Retry same request** to replay the same key and see the original audit record. Use **Run action** again to send a new key and see the duplicate-invoice decision on an already reserved invoice. **New** generates fresh order and invoice identifiers within the same budget.

The API accepts `POST /api/login`, `POST /api/logout`, `POST /api/action` and the auditor-only `GET /api/status`. Use `Authorization: Bearer <token>` on authenticated calls. For schema, roles and guarantees, see the [architecture](ARCHITECTURE.md). For examples of every action in use, see the [independent workflow tests](independent_tests.py).

## Checks and reproducibility

```sh
python3 -B -m pilot.independent_tests
python3 -B -m unittest pilot.test_transactions
python3 -B blood/match/verify.py
python3 -B -m unittest discover -s challenge
python3 -B -m unittest discover -s connect
python3 -B -m unittest discover -s harness
```

The independent suite takes about 80 seconds on the development host. See [the independent findings](../assurance/independent.md) for case counts, measured latency and scope. Rebuild the Blood executable with the [matcher guide](../blood/match/GUIDE.md). Recheck the AnTT model with the [formal build instructions](../assurance/formal.md).
