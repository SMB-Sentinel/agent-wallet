# What the wallet proofs cover

## Upstream and build

On December 30, 2026 the official [Rattle repository](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56) advertised the December 17 initial release at commit `3237c1496bb7566637d2bacf51c67d8c984d4e56`. The Git tag list and [published releases](https://github.com/anthropics/rattle/releases) were empty. Anthropic describes Rattle and [AnTT](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/antt/README.md) as unmaintained research previews.

AnTT is Rattle's proof assistant. The wallet contains [an AnTT specification](../rules/src/Rules.antt), [inductive proofs](../rules/src/Proofs.antt) and [a separate Rattle implementation](../gate/src/main.rt). The [build script](../gate/build.sh) uses stage zero with `--unproved`. The mathematical statements apply to the specification. Executable agreement requires separate evidence.

## Reading the claims

| Claim | Scope |
| --- | --- |
| Spending stays within budget | `wallet.Proofs.always_safe` covers all finite serial histories from an empty ledger under one fixed policy. Each accepted payment is positive and at most the cap. |
| Suppliers are approved | Each accepted numeric payee belongs to the fixed list. The mapping to an authenticated business and account is an application responsibility. |
| Invoices are unique | The original `NoRepeats` invariant covers the numeric invoice identifier. The pilot assigns one gate number per immutable filing. Each partial bill uses a distinct filing. Recognizing two spellings of a business invoice and preserving the ledger across restarts require additional controls. |
| Invoice and purchase authority | [The extended model](../rules/src/Invoices.antt) requires the dispatched amount to equal the filed total and fit the supplied remaining order allowance. Correct calculation of that allowance from line items and earlier reservations is an input assumption. |
| Invoice lines | [The line model](../rules/src/Lines.antt) checks each amount against quantity times unit price. Billed units including prior reservations must fit delivered and ordered quantities. Billed cents including reservations must fit the line ceiling. The sum must agree with the invoice amount. |
| Evidence and review | An automatic dispatch needs the order, filing, receipt and SKU checks, and unit prices within the configured basis-point tolerance. Manual dispatch still needs the hard checks and a review decision. The model assumes authentic document flags, distinct matched SKUs, correct prior balances and a reviewer decision bound to this invoice. |
| Approval matches dispatch | The modeled payee, invoice, amount, currency, destination and document identifier must all agree. A processor that executes a different transaction or executes twice violates the model's assumptions. |
| Concurrent approvals | The serial theorem applies to a deployment only when every outcome can be placed into one consistent order and each decision sees preceding reservations. Rechecking invoice evidence, calling the gate, reserving the budget and consuming line capacity must all share the same transaction. In `same_snapshot`, two separate $60 requests each fit an empty $100 wallet. Serial processing accepts only the first. Database scheduling, locks and recovery sit outside this proof. |

The proof models accepted reservations. It assumes one durable history, trusted evidence for the exact instruction, unique identifiers, integer cents and a fixed policy. The audit checkpoint can show whether a disclosed record changed since publication. It cannot establish that a supplier delivered the goods.

## Reproduce

Use a clean x86-64 Linux checkout, Python 3.10+, a C compiler and Rust's pinned `nightly-2026-08-15`. Start in the wallet root. The following layout places the Rattle source next to the wallet so the historical comparison script can resolve its standard library mounts.

```sh
git clone https://github.com/anthropics/rattle.git ../rattle
git -C ../rattle checkout --detach 3237c1496bb7566637d2bacf51c67d8c984d4e56
(cd ../rattle/antt && cargo build --locked --release -p antt -p antt-core)
python3 -B rules/check.py ../rattle --recheck --compare-lines blood/match/bin/match
python3 -B tests/match.py bin/gate ../rattle/antt/target/release/antt 1500
```

`rules/check.py` uses a fresh private project and cache, mounts the selected checkout's libraries, and checks the whole source directory. The optional second pass invokes `antt-core` with both kernels and the native natural-number extension. The two kernels share dependencies. See the [upstream trust model](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/antt/docs/core-checker.md).

## Observations

- The local build uses Rust `1.99.0-nightly (d453bdd8f 2026-08-14)` with upstream's lockfile. To shorten the build I set `CARGO_PROFILE_RELEASE_LTO=false`, `CARGO_PROFILE_RELEASE_CODEGEN_UNITS=16` and `CARGO_PROFILE_RELEASE_OPT_LEVEL=1`. Release overflow checks stayed enabled.
- AnTT 0.0.0 accepted all 50 wallet declarations across five modules with zero rejected declarations and zero holes. Both kernels passed the second check. The report listed 5,483 items including dependencies. For `wallet.Invoices.invoices_secure`, the checker reported no axioms and 43 items that used native code. The trusted arithmetic extension was `nat`.
- I reran the Python reference comparison against the supplied `bin/gate` with 1,500 seeded random runs plus the slot-limit run. All 267,919 payment requests matched the expected decisions, echoed fields, spent and remaining balances. The gate approved 15,638. The comparison also checked malformed input and locked settings. This is a replay of the original benchmark, so it should be counted once.
- AnTT evaluated the original rules on 300 additional generated histories. The final totals matched the compiled Rattle gate in all 300, including 151 histories with payments. This check compares final totals only.
- AnTT and the compiled Blood matcher agreed on the permitted route for 240 normalized lines. Blood returned 52 approvals, 34 price reviews, 98 quantity reviews and 56 overbill rejections. The comparison groups the last two as ineligible for immediate dispatch even with a price waiver. It covers neither malformed input nor the difference between unbounded model arithmetic and machine overflow. See [the matcher checks](../blood/match/GUIDE.md) for separate test coverage.

[Recorded checker output and file fingerprints](../rules/evidence.json)
