# Agent Wallet invoice pilot architecture

```mermaid
flowchart LR
    B[Buyer] --> PO[Authorized purchase order]
    R[Receiver] --> GR[Goods receipt or service completion]
    S[Supplier] --> INV[Filed invoice]
    A[Agent] --> W[Wallet request]
    PO --> W
    GR --> W
    INV --> W
    H[Reviewer] --> W
    W --> M[Blood line policy]
    M --> G[Rattle spending gate]
    G --> RES[Durable reservation]
    RES --> P[Mock settlement worker]
    W --> J[SQLite audit journal]
    RES --> J
    P --> J
```

## Authority and matching

An invoice must match the filed document from the authenticated supplier. The order fixes the supplier, currency, items and maximum authorized value. Receivers confirm quantities independently. Agents can submit claims using existing records. They cannot create those records or run settlement.

| Account role | Authorized action | Evidence created |
| --- | --- | --- |
| Buyer | Authorize a purchase order | Supplier, currency, quantities, unit prices and permitted variance |
| Receiver | Record goods or completed service | A unique receipt ID and cumulative quantities per order item |
| Supplier | File an invoice for its assigned supplier ID | One immutable canonical invoice per supplier and invoice number |
| Agent | Request payment | Decision, explanation and reservation when allowed |
| Reviewer | Decide an open price exception | Review outcome and a required note |
| Worker | Settle a reservation by ID | Mock receipt and the exact reserved transaction |
| Auditor | Read balances and journal | Read-only access to recorded actions |

Use integer cents and whole units. Normalize ASCII identifiers to uppercase and store invoices by supplier and invoice number. For each item, compare new and previously reserved units with ordered and received units. Check the line total, sum the invoice, and check cumulative value against both the line and purchase order ceilings. A purchase order may support multiple receipts and separate invoices. Each accepted invoice is reserved in full once. Earlier reservations count while pending and after settlement.

The buyer may set symmetric price tolerance in basis points and explicit extra cents for the order. A reviewer may waive an out-of-tolerance unit price within the hard ceiling. The wallet rereads the order, filing, cumulative receipt and reservation state when a reviewer acts. A price exception cannot waive delivery, an altered filing, duplicate identity, currency or the hard limits. A missing filing or receipt can be resolved by recording the genuine evidence and submitting a new request.

## Execution and recovery

1. Acquire a SQLite write transaction with `BEGIN IMMEDIATE`. Verify the audit journal, identify the caller and check the idempotency key. The same account, key and request replay the original answer. Changed input with the same key receives an audited refusal.
2. Assemble inputs for the compiled Blood matcher from the authoritative record. Replay every prior reservation through the pinned Rattle gate and check the gate’s reply, including the numeric invoice identifier and updated balances. One immutable supplier filing supplies one gate number. The $100 wallet budget and $60 payment cap apply to all reservations.
3. Commit the exact payment instruction and its digest in the same journal entry as the decision. The instruction binds the invoice document, amount, currency, supplier and locally configured mock destination. The worker can provide only the reservation ID. Settlement reconstructs the instruction from the same filing, checks its digest and writes an idempotent mock receipt inside SQLite.
4. Read balances from the journal. A worker exit before commit leaves the earlier reservation. A worker exit after commit leaves the original receipt available for replay. The database uses WAL and full synchronous commits.

Independent races exercised the same invoice, overlapping quantities on separate invoices, and separate orders competing for the last budget. A serial transaction permits one approval where two requests would fit separate empty snapshots. The supplemental fault test terminates the worker after writing its settlement event and before commit. That test and the independent lost-reply test cover both sides of the commit boundary.

## Security boundaries

This is a single-wallet loopback service with local credentials and a simulated processor. Each account has a salted scrypt password verifier. Session tokens are stored as hashes and expire after eight hours. The interactive training bundle grants its holder all demo roles. Use independently provisioned identities and accounts for any supervised business pilot.

A valid supplier filing establishes which authenticated account submitted the record. Physical delivery, correct ERP data, real legal identity and staff independence require trusted integrations and operational controls. Colluding or compromised evidence sources can still support a fraudulent claim. The invoice identity rule handles case differences but cannot identify duplicate economic claims filed under unrelated numbers for independently authorized orders.

SQLite checks and the chained journal detect ordinary corruption and inconsistent edits. A filesystem administrator can replace a complete valid snapshot or rewrite the database and its hashes. An external checkpoint can help detect stale history when an independently retained latest checkpoint is available. This pilot assumes a trusted local host, filesystem and canonical database. Database read or integrity failure stops financial actions. When storage is unavailable the wallet cannot durably record a decision.

The server assumes a single host and a local disk. It projects history for each operation and holds the writer transaction while running the policy executables. The published transaction proofs assume authentic evidence, verified bindings and serialized reservations. They do not certify the operating system, compiler output, SQLite, role setup or external settlement. The prior Tempo testnet checkpoint can verify the earlier fictional fixture. The invoice pilot runs entirely locally.

## Next milestones

1. Load purchase orders and receipt records from independently authenticated procurement and delivery systems. Add supplier onboarding and approved destination changes that require an authorized operator.
2. Add correction, credit, cancellation and retention workflows with their own tested accounting rules. The current pilot supports one currency, whole units and immutable records. It keeps all reserved amounts in the gross budget.
3. Before testing a separate external worker, implement a durable outbox, stable provider correlation IDs and an independent recovery check for restored ledgers. Exercise unknown outcomes and recovery with a sandbox provider.
4. Run a paired Agent Kit trial across several unseen tasks to measure first compile success and repair time. Validate each compiler update and publish the trusted software versions and proof assumptions.
