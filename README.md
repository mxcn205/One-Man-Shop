# One Man Shop: Six stands for a card show vendor

This is a feasibility experiment. Nothing connects to a store, printer, supplier or payment account. The pass flags and order data in the example are fictional. No design clearance, sample inspection or supplier quote has taken place.

## 1 · Try a sample

Open Dimensions.png to see the geometry. CounterStand.stl is ONE stand, in millimeters, resting on its flat side. In a slicer confirm a 60 × 29.8 mm footprint and 46 mm print height. CounterStand.scad is the editable OpenSCAD source. The mesh was checked for paired edges and dimensions. The part is untested in the real world.

Get a sample price and a separate quote for six identical parts in one package delivered to a customer. Include handling, material, setup, postage and any supplier fees. Test multiple shipping zones. Ask if the supplier will pack exactly six together, use your seller identity, supply tracking, and replace defective parts. The supplier's price for six parts shipped separately could be very different.

Use an inexpensive dummy case first. Check fit with a roughly 6.3 mm case, stability with light bumps, readability of the price slip, surface scuffs, sharp edges and table wobble. Check the material under expected transport conditions. Avoid raw cards. Do not claim universal compatibility. Revise the design yourself and verify platform eligibility and rights before listing. Photograph an actual sample. If selling on Etsy, check original design requirements, partner disclosure and shipping origin.

## 2 · Test economics

Run python3 pilot.py from this folder using Python 3.9+ with time zone data. Example-report.txt shows the output. The settings are illustrative. Fee assumptions use standard US Etsy charges on a single listing sold as one set, simplified to 9.5% plus $0.45. Actual payment fees can also apply to taxes. Reconcile with the store payout and include any extra ad fees, setup charges, subscriptions and owner time separately. Change settings.json to test new figures. Run python3 test_pilot.py against the original defaults.

For a delivered price of $29.99, reserve $3 for acquisition and $1.50 for returns. After $3.30 of estimated fees, $22.19 remains for production, shipping and contribution. A $10 contribution goal leaves $12.19 for the complete order. With $6 postage that leaves about $1.03 per part for printing, packing and handling. The home estimate includes 120 g of filament at $20/kg, 12 minutes at $22/hour, $0.75 packaging, $6 postage and $1 for power, wear and waste. Measure time and weight with a slicer and a trial run. Printer purchase, fixed overhead, owner management and taxes are excluded. Monthly volumes are scenarios. At $10 contribution, each $1,000 of fixed costs requires 100 additional orders to recover.

Try for 20 paid orders from independent customers in 30 days. Track actual fees, refunds, delivery dates, customer acquisition and minutes of owner involvement. Check at least 19 on-time shipments, average contribution of $10 or more and no more than 5 minutes of owner time per order. These are proposed pilot criteria. A small trial cannot establish long-term demand. Before buying equipment, compare actual savings per order to setup costs divided by expected order volume.

## 3 · Review a batch

Make a copy of example.csv. Keep its header. Supply one row per order, no addresses or customer names. Use python3 pilot.py --orders batch.csv --date 2026-12-16 with your own review date. Without a date an imported batch uses Chicago time. The sale is a delivered pretax price. The quote is for the entire delivered set. Use USD, ISO dates, and yes only after the relevant approvals. The ship dates refer to carrier handoff. Only paid single-pack orders with SKU STAND6-V1 can pass. The model reserves spend in file order and checks duplicates within a single batch only. No state persists. A pass is informational. Do not connect this directly to payments or shipping.

For live use, connect one approved marketplace and one vendor. Verify payment and cancellation status, persist unique order IDs and vendor submission receipts, and reconcile prior spending before every retry. Designate one system to submit orders. If native automatic fulfillment bypasses cost review, disable it and use a controlled submission process. Hold new designs, rights issues, unknown supplier responses, missing tracking, late orders or margin exceptions. A daily summary should show paid, held, submitted, shipped, refunded, late, projected contribution and actual payouts net of costs. Keep customer details out of notifications.

## Public reference points

- Pair of stands, cumulative sold count only — https://www.ebay.com/itm/386991235992
- Wide customized stand — https://www.ebay.com/itm/205575954978
- US seller fees — https://www.etsy.com/sell
- Etsy standards — https://www.etsy.com/legal/creativity/
- Supplier integration — https://www.slant3d.com/teleport
- Supplier API — https://www.slant3d.com/api
- Historical sales research — https://www.ebay.com/help/selling/selling-tools/research?id=4853
