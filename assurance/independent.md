# Independent business acceptance checks

An independent coding agent wrote the acceptance cases against the public wallet interface before the implementation was available. All orders, receipts, supplier identities and payments are fictional. Tests use separate disposable stores and fresh credentials.

## First run

All 25 submissions returned the decision specified before testing. Five invoices earned an automatic reservation, eight went to review, and twelve were rejected. These outcomes describe submissions. Only a worker can record a mock settlement.

| Measurement | Observed |
| --- | ---: |
| False approvals among the cases that required rejection or review | 0 of 20 |
| False rejections among the cases that should have passed | 0 of 5 |
| Unnecessary referrals of valid invoices | 0 of 5 |
| Median time to submit an invoice | 10.761 ms |
| 95th percentile time to submit an invoice | 34.588 ms |
| Workflow checks in addition to the matrix | 12 of 12 passed |
| Total time including wallet creation and authentication | 78.534 s |

[First run and expanded rerun](independent-results.json) · [Independent test source](../pilot/independent_tests.py)

The expanded run checked each persisted decision against the original response and added the settlement comparison below. The same 25 expected decisions and all 13 workflow checks passed. Median submission time was 8.834 ms and the 95th percentile was 33.113 ms. The full run took 79.361 seconds with Python 3.12.14 and SQLite 3.53.1 on x86-64 Linux.

Four simultaneous submissions for the same invoice produced one reservation. Two invoices competing for the same goods could reserve only the first six of ten units. Two otherwise valid $60 invoices from distinct orders competed for the same $100 budget and only one was reserved.

A worker terminated after committing a settlement and before its caller received the reply. After reopening the wallet, the same request and a fresh request each returned the same payment reference. The ledger still showed one $20 settlement. The damaged-store case truncated a disposable database and verified that it failed to open as a fresh budget.

## Approval and settlement

I added a separate check after the first run to compare the complete transaction across filing, reservation, settlement and a restart. The test independently recalculated the digest for the seven-unit, $14 invoice. The worker refused a request that supplied a new amount. A request with the original payment reference returned the approved transaction unchanged. A second request returned its same receipt, and the audit journal had only one settlement.

The worker accepts only a payment reference. It checks the supplier filing, authorized destination and transaction fingerprint against the stored reservation. The mock settlement and audit record commit in one local transaction. Testing an external processor would require separate checks for an uncertain outcome if the network connection fails during a payout.

The mock assumes the buyer, receiver and supplier accounts represent the right people. A supplier filing proves the authenticated account submitted a document. It cannot establish whether a delivery happened. The stored audit history can detect accidental inconsistency, while a complete restore of an old, internally consistent wallet needs an independent record of the latest accepted state.

## Frozen expectations

The 25 submission cases include five automatic approvals, eight referrals for human review and twelve rejections. The test runner checks the matrix fingerprint before executing it.

```text
352774692fa463dfc8287924b860caa66a38818f9949123792313a17474e186d
```

The baseline buyer orders ten units at $2.00. A 1% unit price tolerance allows $1.98 and $2.02 with sufficient order headroom. A one-cent variance beyond either limit needs review. Even with a 2% unit price tolerance, ten units at $2.03 exceed an authorized $20.29 ceiling. That invoice must be rejected.

The other cases cover full and partial deliveries, completed services, missing records, fabricated bills, changed supplier details, arithmetic, quantities, currency and the $60 gate cap. The suite also checks replays, two products with different available quantities, role separation, manual exceptions, restarts, competing submissions, interrupted processing and damaged storage.

## Reproduce

Run the command from the project root after completing the pilot setup. Test progress goes to standard error. The JSON on standard output records the frozen and observed decisions, timings, failure counts and the number of returned results. The current suite also compares each submission with its exact persisted audit decision.

```sh
python3 -B -m pilot.independent_tests
```

False approvals count approvals where the expected action is a rejection or referral. False rejections count rejections of invoices that should be approved. Unexpected referrals of legitimate invoices are reported separately. Missing decisions are errors and never count as correct. Submission timings include the wallet call after authentication and fixture setup. Percentiles use the nearest rank.

The suite measures the behavior of the selected fixtures on one host. A successful run gives limited evidence for these workflows. It does not estimate a fraud rate in real businesses.

A release checkout based on the public Agent Wallet branch repeated all 14 test methods with the same frozen matrix. All 25 decisions matched. Median submission time was 9.1 ms and the 95th percentile was 13.7 ms. The full run took 72.0 seconds, including fixture and account creation.

## Baseline reproduction

I extracted commit `fb80989e` with `git archive` before testing the pilot. All 34 earlier regression tests passed. Rerunning the original 40 scenarios reproduced 35 passes and five gaps, at case numbers 4, 16, 19, 24 and 25. The 98,263-decision check against `bin/gate` reproduced the saved result file byte for byte, across 20,004 constructed histories.

I recalculated the SHA-256 digest of the fictional audit opening independently and matched the saved Tempo verification record. Changing the receipt by one cent reproduced the saved mismatch digest. That comparison used local records. It made no network requests.
