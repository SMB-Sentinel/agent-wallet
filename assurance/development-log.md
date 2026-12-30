# Development log for a video walkthrough

## Show the original gap

Start with a fictional invoice from an approved supplier. It is below the payment cap and the wallet has enough money. The old gate accepts those numbers because they satisfy its spending rules. The system has yet to establish that the supplier issued the invoice or that anyone actually received the goods.

## Follow one order through the new wallet

Use **Partial delivery and invoicing**. A buyer authorizes ten units. A receiver signs off on four. The supplier files an invoice for those four and the agent requests payment. The Blood code checks the quantity and pricing. Rattle grants the spending reservation, and the settlement worker records an $8 mock receipt.

File the remaining six units before they arrive. Point to **REQUIRE HUMAN REVIEW** and the explanation about the short delivery. Record the second delivery and submit the same filed invoice with a new request key. Settle the $12 balance. Replay the same request and show the same audit record.

## Try the plausible fabrication

Choose **Invented supplier invoice**. Enter a bill that matches the order and receipt. The wallet holds it because the authenticated supplier did not file it. Show the balance and the audit row together. Then show **Unit price exception**, where a reviewer can allow a price difference within the order’s authorized ceiling.

## Explain the proof and the reliability tests

Say that the mathematical model covers modeled spending, line limits and the binding between approval and dispatch, assuming authentic input records and serialized decisions. Show the proof report. Follow with the separate implementation results. An independent agent froze 25 expected invoice decisions and the wallet matched all of them. Workers were interrupted on both sides of commit to check whether the reservation or receipt survives correctly.

## Close on what a business would still need

Every payment in the walkthrough is simulated. A supervised business pilot would need independently authenticated purchasing and receiving records, verified supplier destinations and a tested recovery process for a restored ledger. The audit journal and testnet example help a reviewer compare versions of evidence. Verification of actual deliveries still comes from the business.
