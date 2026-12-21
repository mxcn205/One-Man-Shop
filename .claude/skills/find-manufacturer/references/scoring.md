# Scoring and columns

Each part becomes 0-100: `100 x (value - zero) / (hundred - zero)`, limited at both ends, then weighted. Cut-offs are judgements, kept in `settings.json`.

| Group (weight) | Part (share) | Scores 0 | Scores 100 | Proof needed |
|---|---|---|---|---|
| Delivered cost (35) | Cost / limit | 100% | 60% | quoted, tested |
| Reliability (25) | On-time rate (50%) | 90% | 99% | independent, tested |
| | Review rating, 20+ reviews (30%) | 3.5 | 4.8 | a named independent source |
| | Years in business (20%) | 1 | 5 | business verified |
| Quality (15) | Average of four sample marks | 2 | 5 | passed sample |
| Speed (15) | Production + transit days | 14 | 3 | quoted, independent, tested |
| Terms (10) | Covers defects (60%) | no | yes | quoted, independent, tested |
| | Days to reply (40%) | 4 | 1 | quoted, independent, tested |

Missing parts are left out and the rest scaled up. Coverage shows how much of the score has data.

## Proof
- `claimed`: marketing statements, or a price worked out from a public rate card
- `quoted`: a written quote for this order, or the supplier's published policy
- `independent`: reviews or records the supplier does not control
- `tested`: the owner experienced it

## Automatic rejections
Minimum order too large; will not ship unbranded (unless `must_be_unbranded` is false); business checked and not verifiable; delivered cost over the limit; confirmed time over `max_days`; failed sample. Blank means "still to confirm", which blocks approval but not scoring.

## Verdicts

| Verdict | Meaning |
|---|---|
| Ready for your approval | Score 50+, sample passed, nothing left to confirm |
| Confirm open items | Sample passed, but questions remain |
| Worth a sample | Score 50+ with a valid delivered cost |
| Weak fit | Score under 50 |
| Not enough data | No valid delivered cost, or under 60% coverage |
| Rejected | A rule above failed |

Confidence is high only with a scored sample, some reliability evidence and 85%+ coverage. It is low with no reliability evidence.

## Cost columns
All are for **one customer order** of `quoted_units`, in US dollars: `goods_cost`, `packing_cost`, `shipping_cost`, `duties_cost`, `other_fees`. Enter 0 only when confirmed to be zero; blank means unknown. All five are required. For stock bought in bulk, divide freight and duties across the orders and include storage in `other_fees`.

`monthly_fee` is spread over `expected_orders_per_month` if set, otherwise reported separately. `one_time_costs` covers moulds and setup, and is reported but not scored.

`business_verified` is `yes` only after checking a company register, address or comparable independent record. A professional website is not enough.
