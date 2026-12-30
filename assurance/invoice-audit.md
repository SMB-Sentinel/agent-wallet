# Invoice wallet audit

## Baseline inspected

The public Agent Wallet `main` at `0a94966` runs a $100 simulation. Its Linux edition replays a ledger into `bin/gate`. Its browser challenge uses the compiled gate in a Blood emulator. The gate accepts an amount, payee number and invoice number. It has no purchase order, delivery record, invoice content, currency or receiving identity. The original scoreboard records 27 passes and five documented gaps across 32 requests and eight further client and ledger passes. [Agent Wallet v0.2](https://github.com/SMB-Sentinel/agent-wallet/tree/0a94966d9703f72fd4378320d88800e99e246e3e)

In a direct local comparison, v0.2 recorded a $20.00 mock settlement for invoice `INV-1` from supplier 1 using only the submitted payment details. The pilot’s frozen case used the same supplier and amount with a matching purchase order and receipt. It returned `REQUIRE HUMAN REVIEW` and reserved zero cents because the supplier had not independently filed the invoice.

The prior private prototype protected a single invoice per order through a trusted static book and exercised a mock confirmation and an audit digest. Its separate Tempo testnet fixture shows that a known checkpoint validates the original record and differs from a one-cent edit. It provides evidence about a recorded version. Its source inputs and the freshness of the ledger still need defenses. [Prior fictional testnet checkpoint](https://explore.testnet.tempo.xyz/tx/0x3aedf53869f1bd218469b799261590f093a32b3ea1dab2740a70ce2299063b14)

The existing Blood SMTP project at `e5b8919` exercises MIME construction and local TLS from Blood. Its treatment of a lost reply after acceptance is directly relevant to uncertain settlement. The demo does not need SMTP or live integrations. [Blood SMTP](https://github.com/SMB-Sentinel/blood-smtp/tree/e5b891937c0213caec9f801d0ebbea87fd2eae95)

## Component choice

Blood v0.0.28 was the latest official release checked on December 30, 2026. The first-party index includes SQLite packages and an early decimal package. The inspected packages did not include an invoice matcher. Whole cents make matching arithmetic explicit. We extracted the line policy as a compiled Blood workspace and checked compiler behavior on 0.0.27 and 0.0.28. [Official Blood release](https://github.com/anomalyco/blood/releases/tag/v0.0.28) · [Reusable matcher](../blood/match/GUIDE.md)

The checked Rattle source is Anthropic’s initial research release at `3237c14`, with no Git tag or published release. We kept the existing gate executable and added proofs to the AnTT model. The pilot uses Python’s SQLite binding and a local HTTP facade because the existing wallet already has a Python/SQLite boundary. The new pilot brings the authenticated records, commitments and simulated settlement into one transaction. This preserves a single writer during policy evaluation while making the Blood matcher portable to another application. [Rattle source](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56) · [Proof details](formal.md)

## Evidence by layer

| Layer | Evidence |
| --- | --- |
| Gate and invoice specification | Both AnTT kernels rechecked the project. All 50 wallet declarations passed with zero holes. The derived invariants apply to the modeled record and serialized history under the documented assumptions. |
| Compiled gate | The independent rerun reproduced 267,919 matching requests against the Python reference and reproduced the earlier 98,263-decision sweep. The checker and compiled gate also agreed on final totals in 300 generated histories. |
| Compiled Blood code | Both compiler versions passed VM and native tests. The compiled matcher agreed with an integer oracle in 893 cases. AnTT and Blood agreed in 240 normalized line cases on whether automatic, reviewer-authorized or blocked settlement was eligible. |
| Full wallet | All 25 frozen decisions matched. There were zero false approvals among 20 holds or refusals and zero false rejections among five valid invoices. Thirteen independent workflows also passed. Rates describe the fixtures. |
| Local browser/API | Chromium exercised 24 actions across four interactive examples, including exact request replay, the unfiled bill and manual review. API checks refused a cross-origin request and unauthenticated audit access. The layout also fit a 390 px viewport. |
| Recovery | Four supplemental checks passed, including a worker exit after writing before commit, journal corruption, unavailable policy and stale review decisions. |

[Independent test results](independent.md) · [Architecture and remaining risks](../pilot/ARCHITECTURE.md)
