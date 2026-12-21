# Where the data comes from
Checked 2026-12-21. Recheck terms and prices before relying on them.

## Free sources used now

**Amazon listing pages, copied by the owner** (`listings.csv`)
- `sales_badge`: copy as shown, e.g. `500+`. Write `none` if you looked and there was no badge. Leave blank if unsure or if it says "past week". It is a broad estimate of customers, not units, and may cover one size or colour.
- `first_available`: "Date First Available" in product details, as YYYY-MM-DD.
- `reviews`: total ratings. `seller_ratings`: lifetime ratings on the seller's profile page.
- `brand_store`: `yes` if the brand is a major one selling through its official store. A small brand that merely has a store page is `no`; note the judgement.
- `amazon_seller`: `yes` if Amazon itself is the seller.
- `position`: search rank, skipping sponsored results. Count size and colour variants as one listing.
- New sample: use the "Newest Arrivals" sort and go down to listings at least 90 days old. Take them in order, whether or not they sell. Picking only successful ones ruins the measure.

**eBay Product Research** (`ebay_units`, `ebay_avg_price`)
- Seller Hub > Research, for anyone with Seller Hub access. Up to 3 years of sales. Set one month at a time, or read the trend chart if it gives monthly figures. Keep filters identical every month.
- https://www.ebay.com/help/selling/selling-tools/research?id=4853

**Google Trends** (`google_trends.csv`)
- Past 5 years, United States, download "Interest over time". Shows relative interest, not searches or sales. The official API is a limited alpha.

**Amazon Product Opportunity Explorer** (optional, Professional plan)
- Search growth, click share, return reasons and review themes. Useful for warnings. Older guides describe new-launch success figures; confirm these exist in the live tool. No API found.

## Later options

| Source | Adds | Limits |
|---|---|---|
| Keepa API (paid, reportedly from EUR 49/month) | Sales, rank and review history, listing dates, winning sellers, offer counts | Monthly sales blank for most products; listing date sometimes missing; seller "tracked since" is not their opening date |
| Amazon seller API | Current rank, offers, seller feedback, fee estimates | No sales, review counts or history for others' products |
| Amazon Brand Analytics | Click and purchase share by search term | Likely needs Brand Registry |
| Etsy API | Shop opening date with total sales; review dates | **Off.** Terms reportedly bar automated analysis without written permission, with AI limits tightened 16 Dec 2026 |

### Keepa placeholder
`scripts/analytics.py` holds a slot for a paid analytics service. Keepa is named there but **switched off**: no request is sent and no key is needed. `analytics_provider` in `settings.json` chooses the service (`none` or `keepa`).

To connect Keepa, or a better service found later:
1. Fill in one `fetch(asins)` function that returns the columns listed in `analytics.py`, and add it to `PROVIDERS`.
2. Check its field names, price and terms against its current documentation.
3. Keep the key in an environment variable, never in a file. The owner subscribes and sets it.
4. Set `analytics_provider`. The scoring does not change.

## Labels
- **Measured:** read directly, such as a review count.
- **Proxy:** stands in for Amazon sales, such as badges, eBay units or search interest.
- **Your inputs:** costs, marked estimate or quote.
- **Unknown:** no usable figure. Never guess.

No source gives exact sales for a competitor's shop.
