#!/bin/sh
# Random attacks, sent straight to the gate with no agent in the way. ./storm.sh 1000000 7
cd "$(dirname "$0")" || exit 1
count=${1:-1000000} seed=${2:-1}
(cat owner/limits.txt; bin/wallet storm "$count" "$seed") | bin/gate |
  awk -v n="$count" '/^yes/ { yes++; sum += $3; if (sum > 10000) over++ } END { printf "\n  %d attacks. %d small payments allowed, $%.2f spent, %d times over the budget.\n\n", n, yes, sum / 100, over }'
