"""Offline feasibility and daily order review. Python 3.9+, standard library only.
Run python3 pilot.py or python3 pilot.py --help. Never places an order or sends data.
"""
from decimal import Decimal as D, ROUND_HALF_UP, ROUND_FLOOR
from pathlib import Path
from collections import Counter
import argparse, csv, json, re
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
CENT = D('0.01')
def money(x): return x.quantize(CENT, rounding=ROUND_HALF_UP)
def usd(x): return f'${x:,.2f}' if x >= 0 else f'-${-x:,.2f}'
def num(v):
    if isinstance(v, bool) or not re.fullmatch(r'[0-9]{1,7}(?:\.[0-9]{1,5})?',str(v)):
        raise ValueError('Expected a nonnegative decimal')
    return D(str(v))
def common(price,c):
    fees = money(price*c['fee_rate']+c['fixed_fee'])
    ads = money(price*c['ads_rate'])
    returns = money(price*c['returns_rate'])
    return fees, ads, returns, price-fees-ads-returns
def home_cost(c):
    return (money(c['grams_per_pack']*c['filament_per_kg']/1000)
        +money(c['minutes_per_pack']*c['loaded_hourly_rate']/60)
        +c['packaging']+c['postage']+c['power_wear_waste'])
def review(orders,c,day):
    ids=Counter(o.get('id','') for o in orders)
    seen=set()
    spend=contribution=eligible=revenue=0
    lines=[]
    for o in orders:
        oid=o.get('id','')
        if not oid or re.fullmatch('[A-Za-z0-9_-]{1,40}',oid) is None:
            lines.append('HOLD  Invalid or missing ID')
            continue
        if oid in seen: continue
        seen.add(oid)
        if ids[oid]>1:
            lines.append(f'HOLD  {oid}  Repeated ID. Reconcile all copies.')
            continue
        if o.get('state') in ('shipped','cancelled','submitted'):
            lines.append(f'SKIP  {oid}  {o["state"]}')
            continue
        reasons=[]
        if o.get('state')!='paid': reasons.append('payment or status')
        if o.get('sku')!='STAND6-V1' or o.get('packs')!='1': reasons.append('SKU or quantity')
        if o.get('sample_passed')!='yes': reasons.append('sample approval')
        if o.get('rights_checked')!='yes': reasons.append('design rights')
        try:
            price=num(o['sale_usd'])
            quote=num(o['delivered_quote_usd'])
            if price<=0 or quote<=0 or price!=money(price) or quote!=money(quote): raise ValueError()
            net=common(price,c)[-1]-quote
            if net<c['target']: reasons.append('contribution '+usd(net)+' below target')
            deadline=date.fromisoformat(o['ship_by'])
            promised=date.fromisoformat(o['vendor_ship_date'])
            if not day<=promised<=deadline: reasons.append('ship date')
            if date.fromisoformat(o['quote_valid_through'])<day: reasons.append('expired quote')
            if spend+quote>c['daily_cap']: reasons.append('spending cap')
        except (ValueError,KeyError,TypeError):
            reasons.append('check price, quote and dates')
        if reasons:
            lines.append('HOLD  '+oid+'  '+', '.join(reasons))
        else:
            lines.append(f'PASS  {oid}  Estimated contribution {usd(net)}')
            spend+=quote
            contribution+=net
            eligible+=1
            revenue+=price
    return [f'{eligible} passed | {sum(s.startswith("HOLD") for s in lines)} held | {sum(s.startswith("SKIP") for s in lines)} skipped',
        f'Passed orders only   Sales {usd(revenue)}   Vendor spend {usd(spend)}   Contribution {usd(contribution)}',*lines]
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--orders',type=Path,help='One daily batch, one row per order. No customer details.')
    p.add_argument('--config',type=Path,default=ROOT/'settings.json')
    p.add_argument('--date',type=date.fromisoformat,help='Review date YYYY-MM-DD. Defaults to Chicago today for imported orders.')
    args=p.parse_args()
    c={k:num(v) for k,v in json.loads(args.config.read_text()).items()}
    if c['fee_rate']+c['ads_rate']+c['returns_rate']>=1 or c['price']<=0 or c['hours_per_pack']<=0:
        p.error('Check rates, price and hours per pack.')
    sample=args.orders is None
    day=args.date or (date(2026,12,16) if sample else datetime.now(ZoneInfo('America/Chicago')).date())
    price=c['price']
    fees,ads,returns,pool=common(price,c)
    limit=pool-c['target']
    home=home_cost(c)
    print('ONE MAN SHOP   /   '+('FICTIONAL EXAMPLE' if sample else 'IMPORTED BATCH')+'   /   '+str(day))
    print('Offline only. No orders, messages or payments sent. All amounts in USD.\n')
    print(f'Six-pack delivered {usd(price)}   Fees {usd(fees)}   Ads {usd(ads)}   Returns reserve {usd(returns)}')
    print(f'Target {usd(c["target"])}   Maximum vendor cost including shipping {usd(limit) if limit>=0 else "infeasible"}')
    print(f'Home fulfillment {usd(home)}   Contribution {usd(pool-home)} per pack')
    capacity=int(c['available_hours_month']//c['hours_per_pack'])
    print(f'One printer at {c["available_hours_month"]} useful hours/month and {c["hours_per_pack"]} hours/pack can make at most {capacity} packs.')
    print('Vendor cost     Per order     100 orders     300 orders')
    for q in [D(10),D(12),D(15),D(18),D(23)]:
        x=pool-q
        print(f'{usd(q):<16}{usd(x):<14}{usd(x*100):<15}{usd(x*300)}')
    print('\nOrder review   /   Estimated contribution before fixed costs, owner time and income taxes')
    with (args.orders or ROOT/'example.csv').open(newline='',encoding='utf-8-sig') as f:
        print('\n'.join(review(list(csv.DictReader(f)),c,day)))
if __name__=='__main__': main()
