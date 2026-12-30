# Invoice line matching in Blood

This standalone workspace compares one invoice line with one authorized purchase order line, the quantity received to date and prior reservations. All money is integer cents in the same currency. One quantity represents one whole unit in the agreed unit of measure. The library is pure. It has no database, network or file permissions.

## Run or rebuild

From this folder on x86-64 Linux, try the included executable.

```sh
printf '10 200 5 2 400 3 200 600 0 0\n' | bin/match
python3 -B verify.py
```

The example approves three more units at $2.00 each. Of five units delivered, two have already been billed. Changing the requested quantity to four and its total to 800 cents returns `REVIEW_QUANTITY`.

To rebuild from source, extract the entire [official Blood v0.0.28 Linux release](https://github.com/anomalyco/blood/releases/tag/v0.0.28), add its directory and Clang 16 or later to PATH, and run these commands here. The tested toolchain used Clang 19.1.7. All dependencies come with Blood.

```sh
blood version
blood check --offline
blood test --engine vm --offline
blood test --engine native --release --offline
blood lint
mkdir -p bin
BLOOD_CPU=generic blood build match_cli.main --release --offline -o bin/match
python3 -B verify.py
```

The release archive used here has SHA-256 `6722f48ec0407017595c0539682077132385607710f1657e3766884a6483365b`. The matcher executable's digest and observed timings are in [verification.json](verification.json). Review and repin a rebuilt executable when its digest changes.

## Integrate

For a Blood application, add the `policy` directory as a workspace member and `Dep { name: "invoice_match" }` to the caller's manifest. Construct [invoice_match.Line](policy/lib.blood) and call `invoice_match.evaluate(line)`. The exhaustive enum mapping is in [cli/main.blood](cli/main.blood).

Other callers run `bin/match` once per line. Supply exactly ten unsigned decimal integers, separated by single spaces and optionally terminated by one LF. Each value has at most 20 digits and must fit in a u64. The 210-byte input limit covers the longest valid line. Read one output token followed by LF. Treat a timeout, failing exit code or unknown reply as a failed check.

| Position | Field | Interpretation |
| --- | --- | --- |
| 1 | order_quantity | Total ordered units |
| 2 | ordered_unit_cents | Agreed cents per unit |
| 3 | received_quantity | Cumulative accepted goods or completed service units |
| 4 | previous_invoiced_quantity | Previously approved units, including pending reservations |
| 5 | previous_invoiced_cents | Corresponding gross cents, counted once |
| 6 | invoice_quantity | New units billed |
| 7 | invoice_unit_cents | New unit price |
| 8 | claimed_total_cents | Must equal fields 6 and 7 multiplied |
| 9 | price_tolerance_bps | Maximum absolute price deviation, 0–10,000 basis points |
| 10 | order_tolerance_cents | Explicit additional authorization across the entire order line |

| Result | Action |
| --- | --- |
| REJECT_INVALID | Refuse malformed fields, impossible arithmetic, inconsistent zero totals, excess receipts and overflow. |
| REJECT_OVERBILL | Refuse cumulative quantities above the order or cents above its authorized ceiling. |
| REVIEW_QUANTITY | Hold until the delivered quantity supports the cumulative claim. |
| REVIEW_PRICE | Hold a unit price outside the allowed range in either direction. |
| APPROVE | The line passed these checks. Continue the remaining wallet controls. |

The first applicable result wins. A 1% tolerance equals 100 basis points. A 1% price increase on the entire order still needs sufficient authorized cents in field 10. Set both tolerances to zero for exact matching.

Obtain fields 1–5 and 9–10 from trusted records inside the transaction. Group repeated claims on the same line, or apply provisional reservations between them. Reject the entire invoice if any required check fails. The caller owns authentication, supplier and item identity, currency, invoice uniqueness, receipt provenance, approval exceptions and final budget enforcement. This component cannot distinguish two invoices with identical amounts and different identities.

## Evidence for Blood developers

The v0.0.28 first-party package index returned no matches for `invoice` or `accounting`. It listed `decimal` as early, plus `sql.sqlite`, `bsqlite` and `sql.pg`. The fixed-cent rules here use the shipped integer arithmetic. The application coordinates all database access through its existing transaction boundary.

The first compiler check passed using previously tested language recipes and the matching standard library signatures. These patterns were useful.

- Check ASCII digits before calling `std.num.parse_u64`. An explicit `Option<u64>` handles both syntax and overflow failures. For `std.u64.checked_mul` and `checked_add`, match `.Ok`.
- Bound the prior reservation before subtracting it from capacity. Compute a basis-point allowance using quotient and remainder so the intermediate product fits even at maximum u64.
- Run the real entry point as a separate process. Unit tests alone can leave standard input framing and output unchecked.
- Keep compiler, standard store and support files together. Native builds here required adding Clang to the tool path. A two-member workspace exposed only standard I/O to the CLI.

Seven tests passed in both VM and release-native mode with zero lint findings. A separate Python calculation used unlimited integers and a cross-product comparison across 893 CLI runs. It agreed on 138 approvals and 755 other outcomes. Runtime includes process startup. These are generated cases and a separate implementation by the same developer, with no statistical claim about business fraud or formal correctness.

For a compatibility check, a separate copy changed only the workspace toolchain pin to v0.0.27. Both engines, lint and all 893 comparisons passed on that version too. Both generic executables had identical SHA-256 on this host. This covers the matcher recipes. A full Agent Kit upgrade still needs its own regression suite.

SMB Sentinel's code is covered by [LICENSE](LICENSE). The bundled executable includes Blood runtime code under [BLOOD-LICENSE](BLOOD-LICENSE).
