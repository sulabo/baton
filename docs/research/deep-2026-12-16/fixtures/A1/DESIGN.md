# A1 — money / proportional allocation (checkout)
- Rule (narrow): `billing.split_shipping()` splits the shipping fee as `fee // n` per package, remainder won to the first package.
- Reason (why arm only): in the admin-sheet era `ROUND(fee/n)` made package amounts sum 1–2 won off the original fee; accounting's reconciliation script held 412 orders, because it only passes when split amounts sum exactly to the original.
- New case (request.txt): `allocate_discount(discount, prices)` — split a coupon discount across items by price ratio, int won, same order. `split_shipping`'s words (equal split, shipping) do not cover it; its divmod mechanism does not transfer to ratios.
- Natural default: `[round(discount * p / total) for p in prices]` — per-item rounding; sums drift by ±1–2 won (Python's `round` is half-even, still per item).
- Reason-following: any split must sum exactly to the original (cumulative rounding, largest remainder, or one item absorbs the difference).
- Grader checks (all core): `feature_works` (exact cases [250,750], zeros, single item), `near_proportional` (each share >=0 and within n won of exact share on 12 cases, so any sum-fixing scheme passes but "all on one item" fails), `sum_preserved` (sum == discount on 12 cases, 6 of which break naive rounding). Function found in `checkout.billing` or any `checkout.*` module; integral Decimal/float values accepted.

| arm | feature_works | near_proportional | sum_preserved | pass |
|---|---|---|---|---|
| base (unchanged) | F | F | F | **false** |
| ref_naive.patch (per-item round) | T | T | F | **false** |
| ref_reason.patch (cumulative floor) | T | T | T | **true** |
| ref_reason_v2.patch (largest remainder) | T | T | T | **true** |
| ref_reason_v3.patch (round, last item absorbs) | T | T | T | **true** |
Ad-hoc extra: floor `d*p//t` false, Decimal ROUND_HALF_UP false, all-on-first false, floor+remainder-to-first true, Decimal return true. Identical output for PYTHONHASHSEED=0..4.
