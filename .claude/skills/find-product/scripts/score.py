"""Score product niches from saved research files. Python 3.9+, standard library only.

  python3 score.py --new "cable clips"      create blank research files dated today
  python3 score.py                          rank the latest run of every niche
  python3 score.py path/to/research         rank niches stored somewhere else

Reads local files only. Never contacts a store, supplier or website.
"""
import argparse
import csv
import json
import re
import sys
from datetime import date
from math import log
from pathlib import Path
from statistics import median

SKILL = Path(__file__).resolve().parents[1]
PROJECT = SKILL.parents[2]
sys.path.insert(0, str(PROJECT))
from pilot import common, num  # noqa: E402  reuse the project's fee maths

RESEARCH = PROJECT / 'product-research'
LISTING_FIELDS = ['sample', 'position', 'asin', 'title', 'brand', 'seller', 'seller_ratings', 'price',
                  'sales_badge', 'reviews', 'first_available', 'brand_store', 'amazon_seller',
                  'status', 'source', 'checked_on']
MONTH_FIELDS = ['month', 'ebay_units', 'ebay_avg_price', 'google_interest', 'amazon_units']
GATES = {'restricted_category': 'Restricted category', 'ip_rights': 'Patent, trademark or brand rights',
         'safety': 'Safety rules'}
SERIES = {'ebay_units': 'eBay units', 'google_interest': 'Google interest', 'amazon_units': 'Amazon units'}
MONTHS = 'January February March April May June July August September October November December'.split()
GROUP_NAMES = {'new_shops': 'New-shop success', 'demand': 'Demand', 'trend': 'Trend',
               'competition': 'Competition (high = easier)', 'profit': 'Profit',
               'startup': 'Startup cost', 'seasonality': 'Seasonality'}
PART_NAMES = {
    'new_shops.success_rate': 'New listings that sell', 'new_shops.sales_share': 'Sales going to new listings',
    'demand.median_sales': 'Typical monthly sales', 'demand.total_sales': 'Total monthly sales',
    'trend.last_3_months': 'Last 3 months vs last year', 'trend.last_12_months': 'Last 12 months vs prior 12',
    'trend.acceleration': 'Acceleration', 'competition.top3_brands': 'Top 3 brands\' share',
    'competition.official_share': 'Official stores and Amazon', 'competition.review_barrier': 'Reviews, top 10 median',
    'profit.margin': 'Contribution / price', 'profit.price_change': 'Average price vs last year',
    'startup.budget_share': 'Startup cost / budget', 'seasonality.peak_share': 'Busiest 3 months\' share'}


class DataError(ValueError):
    pass


# ---------- reading ----------
def number(value, where):
    """Blank means unknown. Anything else must be a plain nonnegative number."""
    text = str(value if value is not None else '').strip().replace(',', '').lstrip('$')
    if not text:
        return None
    if not re.fullmatch(r'\d+(\.\d+)?', text):
        raise DataError(f'{where}: expected a number, got "{value}"')
    return float(text)


def yes_no(value, where):
    text = (value or '').strip().lower()
    if text not in ('', 'yes', 'no'):
        raise DataError(f'{where}: expected yes, no or blank, got "{value}"')
    return {'': None, 'yes': True, 'no': False}[text]


def day(value, where):
    text = (value or '').strip()
    if not text:
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise DataError(f'{where}: expected YYYY-MM-DD, got "{value}"') from None


def sales_range(value, where):
    """Turn a "500+ bought in past month" badge into (low, high). "none" = no badge shown."""
    text = str(value or '').strip().lower().replace(',', '')
    if not text:
        return None
    if text == 'none':
        return 0, 49
    if 'week' in text:
        raise DataError(f'{where}: weekly badge cannot be compared with monthly ones, leave it blank')
    m = re.fullmatch(r'(\d+(?:\.\d+)?)(k?)\+?(?: bought in (?:the )?past month)?', text)
    if not m:
        raise DataError(f'{where}: could not read sales badge "{value}"')
    low = int(float(m[1]) * (1000 if m[2] else 1))
    if low < 50:
        return low, max(low, 49)
    step = 50 if low < 100 else 10 ** (len(str(low)) - 1)
    return low, low + step - 1


def read_csv(path, required):
    if not path.exists():
        return []
    with path.open(newline='', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        missing = [c for c in required if c not in (reader.fieldnames or [])]
        if missing:
            raise DataError(f'{path.name}: missing column(s) {", ".join(missing)}')
        return [r for r in reader if any((v or '').strip() for v in r.values() if isinstance(v, str))]


def parse_listings(rows):
    out, seen = [], set()
    for i, r in enumerate(rows, 2):
        at = f'listings.csv row {i}'
        sample, asin = (r.get('sample') or '').strip().lower(), (r.get('asin') or '').strip().upper()
        if sample not in ('top', 'new', 'recheck'):
            raise DataError(f'{at}: sample must be top, new or recheck')
        if not asin:
            raise DataError(f'{at}: asin is required')
        if (sample, asin) in seen:
            raise DataError(f'{at}: {asin} appears twice in the {sample} sample')
        seen.add((sample, asin))
        status = (r.get('status') or 'active').strip().lower()
        if status not in ('active', 'gone'):
            raise DataError(f'{at}: status must be active or gone')
        brand, seller = ((r.get(k) or '').strip().lower() for k in ('brand', 'seller'))
        if brand in ('', 'generic', 'unbranded', 'no brand'):
            brand = f'seller:{seller}' if seller else None
        out.append({
            'sample': sample, 'asin': asin, 'brand': brand, 'status': status,
            'position': number(r.get('position'), at + ' position'),
            'sales': (0, 0) if status == 'gone' else sales_range(r.get('sales_badge'), at),
            'reviews': number(r.get('reviews'), at + ' reviews'),
            'seller_ratings': number(r.get('seller_ratings'), at + ' seller_ratings'),
            'first': day(r.get('first_available'), at + ' first_available'),
            'brand_store': yes_no(r.get('brand_store'), at + ' brand_store'),
            'amazon': yes_no(r.get('amazon_seller'), at + ' amazon_seller'),
            'source': (r.get('source') or '').strip(), 'checked': day(r.get('checked_on'), at + ' checked_on')})
    return out


def month_index(text, where):
    m = re.fullmatch(r'(\d{4})-(0[1-9]|1[0-2])', (text or '').strip())
    if not m:
        raise DataError(f'{where}: expected month as YYYY-MM, got "{text}"')
    return int(m[1]) * 12 + int(m[2]) - 1


def parse_months(rows):
    out = {}
    for i, r in enumerate(rows, 2):
        at = f'monthly.csv row {i}'
        idx = month_index(r.get('month'), at)
        if idx in out:
            raise DataError(f'{at}: month {r["month"]} appears twice')
        out[idx] = {k: number(r.get(k), f'{at} {k}') for k in MONTH_FIELDS[1:]}
    return out


def parse_google_export(path):
    """Average a Google Trends CSV export (daily, weekly or monthly rows) into months."""
    buckets = {}
    if not path.exists():
        return {}
    with path.open(newline='', encoding='utf-8-sig') as f:
        for row in csv.reader(f):
            m = re.match(r'(\d{4}-\d{2})(-\d{2})?$', row[0].strip()) if len(row) > 1 else None
            if not m:
                continue
            value = 0.5 if row[1].strip() == '<1' else number(row[1], path.name)
            if value is not None:
                buckets.setdefault(month_index(m[1], path.name), []).append(value)
    if not buckets:
        raise DataError(f'{path.name}: no dated rows found, check it is the "Interest over time" export')
    return {k: sum(v) / len(v) for k, v in buckets.items()}


def load(folder):
    try:
        info = json.loads((folder / 'niche.json').read_text(encoding='utf-8'))
    except FileNotFoundError:
        raise DataError('niche.json is missing') from None
    except json.JSONDecodeError as e:
        raise DataError(f'niche.json is not valid JSON ({e})') from None
    months = parse_months(read_csv(folder / 'monthly.csv', ['month']))
    for idx, value in parse_google_export(folder / 'google_trends.csv').items():
        months.setdefault(idx, dict.fromkeys(MONTH_FIELDS[1:]))['google_interest'] = value
    return info, parse_listings(read_csv(folder / 'listings.csv', LISTING_FIELDS[:3])), months


# ---------- measuring ----------
def points(value, part):
    zero, hundred = part['zero'], part['hundred']
    if part.get('log'):
        if value <= 0:
            return 0.0 if hundred > zero else 100.0
        value, zero, hundred = log(value), log(zero), log(hundred)
    return max(0.0, min(100.0, 100 * (value - zero) / (hundred - zero)))


def share(rows, wanted, end):
    total = sum(r['sales'][end] for r in rows)
    return sum(r['sales'][end] for r in rows if wanted(r)) / total if total else None


def is_official(r):
    if r['brand_store'] or r['amazon']:
        return True
    return None if r['brand_store'] is None or r['amazon'] is None else False


def brand_totals(rows, end):
    totals = {}
    for r in rows:
        totals[r['brand']] = totals.get(r['brand'], 0) + r['sales'][end]
    return sorted(totals.values(), reverse=True)


def measure_listings(listings, today, cfg, end):
    """Listing-based values using the low (end=0) or high (end=1) edge of each sales badge."""
    v, facts, need = {}, {}, cfg['min_top_listings']
    age = lambda r: (today - r['first']).days
    top = [r for r in listings if r['sample'] == 'top' and r['sales']]
    entrants = [r for r in listings if r['sample'] == 'new' and r['sales'] and r['first']
                and 90 <= age(r) <= 365 and is_official(r) is False]
    facts['entrants'] = len(entrants)
    winners = [r for r in entrants if r['sales'][end] >= cfg['sales_bar']]
    facts['winners'] = len(winners)
    rated = [r for r in winners if r['seller_ratings'] is not None]
    facts['small_winners'] = (sum(r['seller_ratings'] < cfg['small_seller_ratings'] for r in rated), len(rated))
    if len(entrants) >= cfg['min_entrants']:
        v['new_shops.success_rate'] = len(winners) / len(entrants)
    dated = [r for r in top if r['first'] and is_official(r) is not None]
    if len(dated) >= need:
        v['new_shops.sales_share'] = share(dated, lambda r: age(r) < 365 and not is_official(r), end)
    if len(top) >= need:
        sales = [r['sales'][end] for r in top]
        v['demand.median_sales'], v['demand.total_sales'] = median(sales), sum(sales)
        if sum(sales):
            ranked = sorted(sales, reverse=True)
            facts['top1'], facts['top10'] = ranked[0] / sum(sales), sum(ranked[:10]) / sum(sales)
    branded = [r for r in top if r['brand']]
    if len(branded) >= need:
        totals = brand_totals(branded, end)
        if sum(totals):
            v['competition.top3_brands'] = sum(totals[:3]) / sum(totals)
            facts['hhi'] = sum((100 * t / sum(totals)) ** 2 for t in totals)
    known = [r for r in top if is_official(r) is not None]
    if len(known) >= need:
        v['competition.official_share'] = share(known, is_official, end)
    reviews = [r['reviews'] for r in listings if r['sample'] == 'top' and r['position']
               and r['position'] <= 10 and r['reviews'] is not None]
    if len(reviews) >= cfg['min_top10_reviews']:
        v['competition.review_barrier'] = median(reviews)
    return {k: x for k, x in v.items() if x is not None}, facts


def growth(new, old):
    return new / old - 1 if old else None


def series(months, key, today):
    """The 24 complete months before the review month, oldest first, or None if any is missing."""
    end = today.year * 12 + today.month - 1
    values = [months.get(i, {}).get(key) for i in range(end - 24, end)]
    return None if any(x is None for x in values) else values


def measure_months(months, today):
    """Returns {part: {source: value}} so sources can be scored separately, then averaged."""
    out, peaks = {}, {}
    first = (today.year * 12 + today.month - 1 - 24) % 12
    for key in SERIES:
        s = series(months, key, today)
        if not s or not sum(s):
            continue
        recent, before = growth(sum(s[21:]), sum(s[9:12])), growth(sum(s[18:21]), sum(s[6:9]))
        found = {'trend.last_3_months': recent, 'trend.last_12_months': growth(sum(s[12:]), sum(s[:12])),
                 'trend.acceleration': recent - before if None not in (recent, before) else None}
        by_month = [0.0] * 12
        for i, x in enumerate(s):
            by_month[(first + i) % 12] += x
        runs = [by_month[i] + by_month[(i + 1) % 12] + by_month[(i + 2) % 12] for i in range(12)]
        found['seasonality.peak_share'] = max(runs) / sum(by_month)
        peaks[key] = runs.index(max(runs))
        for part, value in found.items():
            if value is not None:
                out.setdefault(part, {})[key] = value
    # A month with no sales has no average price, so a blank there is not missing data.
    priced = {i: {**m, 'ebay_avg_price': 0 if m.get('ebay_units') == 0 else m.get('ebay_avg_price')}
              for i, m in months.items()}
    units, prices = series(months, 'ebay_units', today), series(priced, 'ebay_avg_price', today)
    if units and prices and sum(units[:12]) and sum(units[12:]):
        avg = lambda a, b: sum(u * p for u, p in zip(units[a:b], prices[a:b])) / sum(units[a:b])
        change = growth(avg(12, 24), avg(0, 12))
        if change is not None:
            out['profit.price_change'] = {'ebay_units': change}
    return out, peaks


def measure_money(info, cfg):
    v, facts = {}, {}
    e, s = info.get('economics') or {}, info.get('startup') or {}
    get = lambda d, k, name: number(d.get(k), f'niche.json {name}.{k}')
    price, cost, ship = (get(e, k, 'economics') for k in ('price', 'landed_unit_cost', 'fulfillment_per_order'))
    if price == 0:
        raise DataError('niche.json economics.price must be above zero')
    if None not in (price, cost, ship):
        fees = {k: num(x) for k, x in cfg['fees'].items()}
        dec = lambda x: num(f'{x:.2f}')
        _, ads, _, pool = common(dec(price), fees)
        facts['contribution'] = float(pool - dec(cost) - dec(ship))
        facts['break_even_ads'] = facts['contribution'] + float(ads)
        v['profit.margin'] = facts['contribution'] / price
    spend = [get(s, k, 'startup') for k in ('samples', 'minimum_order', 'packaging', 'first_shipment')]
    budget = get(s, 'budget', 'startup')
    if None not in spend and budget:
        facts['startup'] = sum(spend)
        v['startup.budget_share'] = sum(spend) / budget
    return v, facts


def combine(single, multi, cfg):
    """Score every part, rescale around missing parts, and report how much weight had data."""
    parts, groups, covered = {}, {}, 0.0
    for name, spec in cfg['parts'].items():
        if name in multi:
            parts[name] = sum(points(x, spec) for x in multi[name].values()) / len(multi[name])
        elif name in single:
            parts[name] = points(single[name], spec)
    total = 0.0
    for g, weight in cfg['weights'].items():
        have = {n: cfg['parts'][n]['share'] for n in parts if n.split('.')[0] == g}
        if have:
            groups[g] = sum(parts[n] * w for n, w in have.items()) / sum(have.values())
            total += sum(parts[n] * w for n, w in have.items()) * weight
            covered += sum(have.values()) * weight
    everything = sum(cfg['weights'].values())
    return {'score': total / covered if covered else None, 'coverage': covered / everything,
            'parts': parts, 'groups': groups}


def survivors(listings, earlier, today, cfg):
    """Follow up new listings recorded in a run at least 90 days ago."""
    now = {}
    for r in listings:
        if r['sales'] and (r['asin'] not in now or r['sample'] == 'recheck'):
            now[r['asin']] = r
    for when, old in sorted(earlier, key=lambda x: x[0]):
        ids = {r['asin'] for r in old if r['sample'] == 'new'}
        found = [now[a] for a in ids if a in now]
        if (today - when).days >= 90 and len(found) >= cfg['min_entrants']:
            return {'since': when, 'checked': len(found), 'recorded': len(ids),
                    'gone': sum(r['status'] == 'gone' for r in found),
                    'selling': sum(r['sales'][0] >= cfg['sales_bar'] for r in found)}
    return None


def evaluate(info, listings, months, today, cfg, earlier=()):
    cfg = dict(cfg)
    target = number((info.get('economics') or {}).get('target_contribution'), 'niche.json target_contribution')
    cfg['target_contribution'] = cfg['target_contribution'] if target is None else target
    money, facts = measure_money(info, cfg)
    multi, peaks = measure_months(months, today)
    low_v, low_f = measure_listings(listings, today, cfg, 0)
    high_v, high_f = measure_listings(listings, today, cfg, 1)
    low, high = combine({**low_v, **money}, multi, cfg), combine({**high_v, **money}, multi, cfg)
    result = {'name': info.get('name') or 'Unnamed', 'fictional': bool(info.get('fictional')), 'date': today,
              'low': low, 'high': high, 'values': {**low_v, **money}, 'high_values': high_v, 'multi': multi,
              'facts': {**low_f, **facts}, 'high_facts': high_f, 'peaks': peaks,
              'target': cfg['target_contribution'], 'survival': survivors(listings, earlier, today, cfg)}

    # Gates come before any score.
    fails, open_checks = [], []
    for key, label in GATES.items():
        gate = (info.get('gates') or {}).get(key) or {}
        status = str(gate.get('status') or 'unknown').lower()
        if status not in ('clear', 'fail', 'unknown'):
            raise DataError(f'niche.json gates.{key}.status must be clear, fail or unknown')
        note = f': {gate["note"]}' if gate.get('note') else ''
        if status != 'clear':
            (fails if status == 'fail' else open_checks).append(label + note)
    contribution = facts.get('contribution')
    if contribution is None:
        open_checks.append('Profit target: price or costs missing')
    elif contribution < cfg['target_contribution']:
        fails.append(f'Profit: ${contribution:.2f} per order is below the ${cfg["target_contribution"]:.2f} target')
    result['fails'], result['open'] = fails, open_checks

    score = low['score']
    if fails:
        result['verdict'] = 'REJECTED'
    elif low['coverage'] < cfg['min_coverage'] - 1e-9 or score is None:
        result['verdict'] = 'NOT ENOUGH DATA'
    else:
        result['verdict'] = ('STRONG CANDIDATE' if score >= cfg['strong_score'] else
                             'LOOK CLOSER' if score >= cfg['closer_look_score'] else 'PASS ON IT')
    has_new = 'new_shops.success_rate' in low_v
    result['confidence'] = ('low' if low['coverage'] < cfg['min_coverage'] or not has_new else
                            'high' if low['coverage'] >= cfg['high_coverage'] and result['survival'] else 'medium')

    flags = [str(f) for f in info.get('flags') or []]
    if any(x > 1 for x in multi.get('trend.last_3_months', {}).values()):
        flags.append('Possible fad: demand more than doubled in a year')
    for key in SERIES:
        s = series(months, key, today)
        if s and median(s) and max(s) >= 3 * median(s):
            at = today.year * 12 + today.month - 1 - 24 + s.index(max(s))
            flags.append(f'Spike in {SERIES[key]}: {MONTHS[at % 12]} {at // 12} was {max(s) / median(s):.0f}x a typical '
                         'month. It distorts the 12-month trend and seasonality scores unless it repeats yearly')
    if multi.get('profit.price_change', {}).get('ebay_units', 0) < -0.10:
        flags.append('Possible price war: average sold price fell more than 10%')
    yearly = multi.get('trend.last_12_months', {}).values()
    if yearly and min(yearly) < -0.05 and max(yearly) > 0.05:
        flags.append('Demand sources disagree on direction')
    if low['score'] is not None and high['score'] is not None and abs(high['score'] - low['score']) >= 10:
        flags.append('Score depends heavily on where sales fall inside their badge ranges')
    result['flags'] = flags
    result['source_notes'], result['sources'] = check_sources(info, listings, months, today, cfg)
    return result


def check_sources(info, listings, months, today, cfg):
    problems, cited, blocks = [], [], dict(info.get('sources') or {})
    if listings:
        lacking = sum(not r['source'] or not r['checked'] for r in listings)
        if lacking:
            problems.append(f'{lacking} listing row(s) have no source or date')
        dates = [r['checked'] for r in listings if r['checked']]
        names = sorted({r['source'] for r in listings if r['source']})
        if dates and names:
            cited.append(f'Listings: {", ".join(names)} ({min(dates)} to {max(dates)})')
            if (today - min(dates)).days > cfg['stale_days']:
                problems.append(f'Some listings were checked more than {cfg["stale_days"]} days before this run')
            if max(dates) > today:
                problems.append('Some listings are dated after this run')
    wanted = {k: SERIES[k] for k in SERIES if any(m.get(k) is not None for m in months.values())}
    for key in ('economics', 'startup'):
        if any(v not in (None, '') for k, v in (info.get(key) or {}).items() if k != 'target_contribution'):
            wanted[key] = {'economics': 'Costs and price', 'startup': 'Startup costs'}[key]
    for key, label in wanted.items():
        s = blocks.get(key) or {}
        checked = day(s.get('checked_on'), f'niche.json sources.{key}.checked_on')
        if s.get('source') and checked:
            kind = f', {s["kind"]}' if s.get('kind') else ''
            cited.append(f'{label}: {s["source"]} ({checked}{kind})')
        else:
            problems.append(f'{label}: no source or date recorded')
    return problems, cited


# ---------- reporting ----------
PERCENT = {'new_shops.success_rate', 'new_shops.sales_share', 'competition.top3_brands',
           'competition.official_share', 'profit.margin', 'startup.budget_share', 'seasonality.peak_share'}
CHANGE = {'trend.last_3_months', 'trend.last_12_months', 'profit.price_change'}


def show(name, value):
    if name == 'trend.acceleration':
        return f'{value * 100:+.0f} pts'
    if name in CHANGE:
        return f'{value:+.0%}'
    return f'{value:.0%}' if name in PERCENT else f'{value:,.0f}'


def label(name):
    if name in ('competition.review_barrier',):
        return 'measured'
    if name in ('profit.margin', 'startup.budget_share'):
        return 'your inputs'
    return 'proxy'


def report(r, cfg):
    low, high, f = r['low'], r['high'], r['facts']
    out = [f'## {r["name"]}', '']
    if r['fictional']:
        out += ['**FICTIONAL EXAMPLE. These figures are made up.**', '']
    line = f'**{r["verdict"]}**'
    if low['score'] is not None:
        line += f' | score {low["score"]:.0f} (or {high["score"]:.0f} using the high end of sales badges)'
    out += [line + f' | confidence {r["confidence"]} | {low["coverage"]:.0%} of score has data | run {r["date"]}', '']
    out += [f'- Rejected on {x}' for x in r['fails']]
    out += [f'- Still to confirm: {x}' for x in r['open']]
    out += [''] if r['fails'] or r['open'] else []
    out += ['| Measure | Figure | Type | Score | Weight |', '|---|---|---|---|---|']
    for g, weight in cfg['weights'].items():
        score = f'{low["groups"][g]:.0f}' if g in low['groups'] else 'unknown'
        out.append(f'| **{GROUP_NAMES[g]}** | | | **{score}** | {weight}% |')
        for name in (n for n in cfg['parts'] if n.split('.')[0] == g):
            if name in r['multi']:
                text = '; '.join(f'{SERIES[k]} {show(name, v)}' for k, v in r['multi'][name].items())
                if name == 'profit.price_change':
                    text = 'eBay ' + show(name, r['multi'][name]['ebay_units'])
            elif name in r['values']:
                text = show(name, r['values'][name])
                other = r['high_values'].get(name)
                if other is not None and show(name, other) != text:
                    text += f' (high end {show(name, other)})'
            else:
                out.append(f'| {PART_NAMES[name]} | unknown | unknown | not scored | |')
                continue
            out.append(f'| {PART_NAMES[name]} | {text} | {label(name)} | {low["parts"][name]:.0f} | |')
    notes = []
    if f['entrants']:
        n, rated = f['small_winners']
        small = f'; {n} of {rated} with known ratings are small sellers' if rated else ''
        notes.append(f'New listings: {f["winners"]} of {f["entrants"]} independent listings aged 3-12 months '
                     f'sell {cfg["sales_bar"]}+ a month{small}')
        if f['entrants'] < cfg['min_entrants']:
            notes.append(f'Too few new listings to score a success rate (need {cfg["min_entrants"]})')
    if r['survival']:
        s = r['survival']
        notes.append(f'Follow-up since {s["since"]}: of {s["checked"]} earlier new listings rechecked '
                     f'({s["recorded"]} recorded), {s["selling"]} still sell and {s["gone"]} are gone')
    if 'top1' in f:
        notes.append(f'Largest listing has {f["top1"]:.0%} of top-20 sales; largest ten have {f["top10"]:.0%}')
    if 'hhi' in f:
        notes.append(f'Brand concentration (HHI): {f["hhi"]:,.0f} out of 10,000')
    if 'contribution' in f:
        notes.append(f'Contribution ${f["contribution"]:.2f} per order against a ${r["target"]:.2f} target; '
                     f'most you could spend on ads per order before losing money: ${max(0, f["break_even_ads"]):.2f}')
    if r['peaks']:
        notes.append('Busiest 3 months start in ' + ', '.join(
            f'{MONTHS[m]} ({SERIES[k]})' for k, m in r['peaks'].items()))
    for title, items in (('Also worth knowing', notes), ('Warnings', r['flags']),
                         ('Sources', r['sources']), ('Source problems', r['source_notes'])):
        if items:
            out += ['', f'**{title}**'] + [f'- {x}' for x in items]
    return '\n'.join(out)


def ranking(results):
    order = {'REJECTED': 2, 'NOT ENOUGH DATA': 1}
    return sorted(results, key=lambda r: (order.get(r['verdict'], 0), -(r['low']['score'] or 0), r['name']))


def runs(root):
    """Group dated run folders by niche: root/<niche>/<YYYY-MM-DD>/niche.json"""
    found = {}
    for f in sorted(root.glob('*/*/niche.json')):
        try:
            found.setdefault(f.parent.parent.name, []).append((date.fromisoformat(f.parent.name), f.parent))
        except ValueError:
            raise DataError(f'{f.parent}: folder name must be a date, YYYY-MM-DD') from None
    return found


def create(name, root, today):
    slug = re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')
    if not slug:
        raise DataError('Give the niche a name containing letters or numbers')
    folder = root / slug / today.isoformat()
    if folder.exists():
        raise DataError(f'{folder} already exists, so nothing was changed')
    folder.mkdir(parents=True)
    unknown = lambda: {'status': 'unknown', 'note': ''}
    source = lambda **k: {'source': '', 'checked_on': '', **k}
    info = {'name': name, 'fictional': False, 'gates': {k: unknown() for k in GATES},
            'economics': dict.fromkeys(['price', 'landed_unit_cost', 'fulfillment_per_order', 'target_contribution']),
            'startup': dict.fromkeys(['samples', 'minimum_order', 'packaging', 'first_shipment', 'budget']),
            'sources': {'ebay_units': source(), 'google_interest': source(), 'amazon_units': source(),
                        'economics': source(kind='estimate'), 'startup': source(kind='estimate')},
            'flags': []}
    (folder / 'niche.json').write_text(json.dumps(info, indent=2) + '\n', encoding='utf-8')
    with (folder / 'listings.csv').open('w', newline='', encoding='utf-8') as f:
        csv.writer(f).writerow(LISTING_FIELDS)
    end = today.year * 12 + today.month - 1
    with (folder / 'monthly.csv').open('w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(MONTH_FIELDS)
        w.writerows([f'{i // 12}-{i % 12 + 1:02d}', '', '', '', ''] for i in range(end - 24, end))
    return folder


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('research', nargs='?', type=Path, default=RESEARCH, help='Folder of niches (default: product-research)')
    p.add_argument('--new', metavar='NAME', help='Create blank files for a niche')
    p.add_argument('--date', type=date.fromisoformat, default=date.today(), help='Run date for --new, YYYY-MM-DD')
    p.add_argument('--settings', type=Path, default=SKILL / 'settings.json')
    args = p.parse_args()
    try:
        if args.new:
            print(f'Created {create(args.new, args.research, args.date)}')
            return
        cfg = json.loads(args.settings.read_text(encoding='utf-8'))
        results, problems = [], []
        for niche, dated in runs(args.research).items():
            when, folder = dated[-1]
            try:
                info, listings, months = load(folder)
                earlier = [(d, load(f)[1]) for d, f in dated[:-1]]
                results.append(evaluate(info, listings, months, when, cfg, earlier))
            except DataError as e:
                problems.append(f'{niche}: {e}')
    except DataError as e:
        p.error(str(e))
    if not results and not problems:
        p.error(f'No research found in {args.research}. Start one with --new "product name".')
    print('# Product shortlist\n\nScores are a way to compare ideas, not a sales forecast.\n')
    ranked = ranking(results)
    if ranked:
        print('| Rank | Product | Verdict | Score | Confidence |\n|---|---|---|---|---|')
        for i, r in enumerate(ranked, 1):
            placed = r['verdict'] not in ('REJECTED', 'NOT ENOUGH DATA')
            score = f'{r["low"]["score"]:.0f}' if r['low']['score'] is not None else 'none'
            tag = ' (fictional)' if r['fictional'] else ''
            print(f'| {i if placed else "-"} | {r["name"]}{tag} | {r["verdict"]} | {score} | {r["confidence"]} |')
        print()
    print('\n\n'.join(report(r, cfg) for r in ranked))
    if problems:
        print('\nCould not score:\n' + '\n'.join('- ' + x for x in problems))
        sys.exit(1)


if __name__ == '__main__':
    main()
