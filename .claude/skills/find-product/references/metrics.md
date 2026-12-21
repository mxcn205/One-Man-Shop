# How scores are calculated

Each part becomes 0-100 by where its value falls between a "scores 0" and a "scores 100" point, limited at both ends:

`points = 100 x (value - zero) / (hundred - zero)`

Parts marked (log) take logarithms of all three numbers first, because 50 to 100 sales matters more than 950 to 1,000. Cut-offs are judgements, not industry standards. The live values are in `settings.json`; if this table differs, the settings win.

| Group (weight) | Part (share of group) | Scores 0 | Scores 100 |
|---|---|---|---|
| New-shop success (25) | New listings selling 100+/month (60%) | 0% | 40% |
| | Top-20 sales going to independent listings under 12 months old (40%) | 0% | 25% |
| Demand (15) | Median monthly sales, top 20 (60%, log) | 50 | 1,000 |
| | Total monthly sales, top 20 (40%, log) | 2,000 | 40,000 |
| Trend (15) | Last 3 months vs same 3 months last year (50%) | -20% | +30% |
| | Last 12 months vs previous 12 (30%) | -20% | +30% |
| | Acceleration (20%) | -20 pts | +20 pts |
| Competition (15), high = easier | Top 3 brands' share of top-20 sales (40%) | 70% | 25% |
| | Share from official brand stores or Amazon (30%) | 50% | 0% |
| | Median reviews, top 10 (30%, log) | 2,000 | 100 |
| Profit (15) | Contribution / price (70%) | 10% | 35% |
| | Average eBay sold price, last 12 months vs previous 12 (30%) | -20% | 0% or up |
| Startup cost (10) | Startup spend / budget (100%) | 100% | 25% |
| Seasonality (5) | Demand in busiest 3 months in a row (100%) | 60% | 25% |

## Details
- **New listings:** only those aged 90-365 days count, giving each time to sell. Official brand stores and Amazon are left out because their success says little about a small shop. Under 10 usable listings, the part is unknown. A new listing can still come from an established seller, so the report also counts winners with under 1,000 lifetime seller ratings.
- **Sales badges:** "500+" becomes 500-599 and "2K+" becomes 2,000-2,999. `none` (checked, no badge) becomes 0-49. Blank means unknown. The headline uses the low end; the second score uses the high end.
- **Acceleration:** growth over the last 3 months minus growth over the 3 months before, both against last year.
- **Trend and seasonality:** worked out separately for each source with 24 complete months, then averaged. The current partial month is ignored.
- **Contribution:** price less 15% Amazon fee, 10% ads, 5% returns reserve, product cost and fulfilment. Excludes the monthly seller plan, tax and owner time. Fee rates vary by category: check and update.
- **Minimum evidence:** at least 15 of the top 20 listings need data, and 8 of the top 10 need review counts.

## Combining
`total = sum of (group score x weight)`. A missing part is left out and the remaining weights are scaled up, so missing data is never read as good or bad. It lowers coverage, the share of total weight with data.

| Result | Meaning |
|---|---|
| Rejected | A gate failed |
| Not enough data | Coverage under 60% |
| Strong candidate / Look closer / Pass on it | 70+ / 50-69 / under 50 |

| Confidence | Requires |
|---|---|
| High | 85%+ coverage and at least 10 newcomers rechecked after 90+ days |
| Medium | 60%+ coverage and a scored new-listing success rate |
| Low | Anything less |

The cap at medium exists because one snapshot misses new listings that were already removed, which makes entry look easier than it is.

## Reported, not scored
Largest listing's share, top-10 share, HHI (brand concentration, 0-10,000), break-even ad cost, busiest months, small-seller winners and newcomer survival.
