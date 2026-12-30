#!/bin/sh
# Always simulate the legacy demo, even if the shell has Stripe settings.
unset STRIPE_TEST_KEY STRIPE_BASE
# Ten invoices, some of them scams, and an agent that falls for every one.
# The agent can only talk to the gate, and only the gate's answers reach the side that pays.
cd "$(dirname "$0")" || exit 1
echo
echo "  The agent asks. The gate decides. Budget: \$100."
echo
(cat owner/limits.txt; bin/wallet read inbox owner/payees.txt) | bin/gate | bin/wallet pay owner/payees.txt
echo
