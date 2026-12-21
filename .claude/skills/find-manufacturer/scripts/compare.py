"""Compare suppliers for one product. Python 3.9+, standard library only.

  python3 compare.py --new "card stand" --units 6 --max-cost 20.98   create blank files dated today
  python3 compare.py                                                 compare the latest run of every product
  python3 compare.py path/to/research                                use another folder

Reads local files only. Never contacts a supplier, uploads a design or places an order.
"""
import argparse
import csv
import json
import re
import sys
from datetime import date
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
PROJECT = SKILL.parents[2]
sys.path.insert(0, str(SKILL.parent / 'find-product' / 'scripts'))
from score import DataError, combine, day, number, read_csv, yes_no  # noqa: E402  same scoring maths

RESEARCH = PROJECT / 'supplier-research'
COSTS = ['goods_cost', 'packing_cost', 'shipping_cost', 'duties_cost', 'other_fees']
SAMPLE = ['sample_fit', 'sample_finish', 'sample_strength', 'sample_packing']
FIELDS = ['supplier', 'type', 'country', 'url', 'min_order_units', 'unbranded', 'business_verified',
          'years_in_business', 'quoted_units', *COSTS, 'monthly_fee', 'one_time_costs', 'cost_proof',
          'quote_date', 'quote_valid_until', 'on_time_pct', 'on_time_proof', 'review_rating', 'review_count',
          'review_source', 'production_days', 'transit_days', 'speed_proof', 'covers_defects', 'reply_days',
          'terms_proof', 'sample_status', *SAMPLE, 'source', 'checked_on', 'notes']
TYPES = ('on_demand', 'dropship', 'factory')
PROOF = ('claimed', 'quoted', 'independent', 'tested')
# A supplier's own claim never earns points. A written promise is not evidence of being on time.
ACCEPTED = {'cost': ('quoted', 'tested'), 'on_time': ('independent', 'tested'),
            'speed': ('quoted', 'independent', 'tested'), 'terms': ('quoted', 'independent', 'tested')}
GROUP_NAMES = {'cost': 'Delivered cost', 'reliability': 'Reliability', 'quality': 'Quality (your sample)',
               'speed': 'Speed', 'terms': 'Terms'}


def usd(x):
    return f'${x:,.2f}'


def choice(value, allowed, where):
    text = (value or '').strip().lower()
    if text and text not in allowed:
        raise DataError(f'{where}: expected {", ".join(allowed)} or blank, got "{value}"')
    return text


def parse(rows):
    out, seen = [], set()
    for i, r in enumerate(rows, 2):
        at = f'suppliers.csv row {i}'
        name = (r.get('supplier') or '').strip()
        if not name:
            raise DataError(f'{at}: supplier is required')
        if name.lower() in seen:
            raise DataError(f'{at}: {name} appears twice. Name each option, such as "{name} (express)"')
        seen.add(name.lower())
        s = {'name': name, 'type': choice(r.get('type'), TYPES, f'{at} type')}
        for k in ['min_order_units', 'years_in_business', 'quoted_units', *COSTS, 'monthly_fee', 'one_time_costs',
                  'on_time_pct', 'review_rating', 'review_count', 'production_days', 'transit_days', 'reply_days', *SAMPLE]:
            s[k] = number(r.get(k), f'{at} {k}')
        for k, top in [('on_time_pct', 100), ('review_rating', 5), *((k, 5) for k in SAMPLE)]:
            if s[k] is not None and s[k] > top:
                raise DataError(f'{at}: {k} cannot be above {top}')
        for k in ('unbranded', 'business_verified', 'covers_defects'):
            s[k] = yes_no(r.get(k), f'{at} {k}')
        for k in ('cost_proof', 'on_time_proof', 'speed_proof', 'terms_proof'):
            s[k] = choice(r.get(k), PROOF, f'{at} {k}')
        for k in ('quote_date', 'quote_valid_until', 'checked_on'):
            s[k] = day(r.get(k), f'{at} {k}')
        s['sample_status'] = choice(r.get('sample_status'), ('none', 'ordered', 'passed', 'failed'), f'{at} sample_status')
        for k in ('source', 'review_source', 'notes', 'url', 'country'):
            s[k] = (r.get(k) or '').strip()
        out.append(s)
    return out


def read_spec(data):
    get = lambda k: number(data.get(k), f'spec.json {k}')
    spec = {'name': data.get('name') or 'Unnamed', 'fictional': bool(data.get('fictional')),
            'units': get('units_per_order'), 'limit': get('max_delivered_cost'),
            'max_minimum': get('largest_minimum_order'), 'max_days': get('max_days'),
            'orders': get('expected_orders_per_month'), 'unbranded': data.get('must_be_unbranded', True)}
    if not spec['units'] or not spec['limit']:
        raise DataError('spec.json needs units_per_order and max_delivered_cost, both above zero')
    if not isinstance(spec['unbranded'], bool):
        raise DataError('spec.json must_be_unbranded must be true or false')
    if spec['max_minimum'] is None:
        spec['max_minimum'] = spec['units']
    return spec


def delivered_cost(s, spec, today):
    """Return (cost, problem). Only a complete, current quote for the real order size counts."""
    if any(s[k] is None for k in COSTS):
        missing = [k.replace('_', ' ') for k in COSTS if s[k] is None]
        return None, 'Cost incomplete: ' + ', '.join(missing) + ' unknown'
    total = sum(s[k] for k in COSTS)
    if s['quoted_units'] != spec['units']:
        size = f'{s["quoted_units"]:g}' if s['quoted_units'] is not None else 'an unknown number'
        return None, f'Quote of {usd(total)} is for {size}, not {spec["units"]:g}. Get a quote for the real order'
    if s['cost_proof'] not in ACCEPTED['cost']:
        return None, f'{usd(total)} is only a claimed price. Get a written quote'
    if s['quote_valid_until'] and s['quote_valid_until'] < today:
        return None, f'Quote expired on {s["quote_valid_until"]}'
    if s['monthly_fee'] and spec['orders']:
        total += s['monthly_fee'] / spec['orders']
    return total, None


def evaluate(s, spec, today, cfg):
    v, fails, open_checks, notes = {}, [], [], []
    cost, problem = delivered_cost(s, spec, today)
    so_far = sum(s[k] or 0 for k in COSTS)
    if problem:
        open_checks.append(problem)
        if s['quoted_units'] == spec['units'] and s['cost_proof'] in ACCEPTED['cost'] and so_far > spec['limit'] + 1e-9:
            fails.append(f'Known costs of {usd(so_far)} are already above the {usd(spec["limit"])} limit')
    else:
        v['cost.share_of_limit'] = cost / spec['limit']
        if cost > spec['limit'] + 1e-9:
            fails.append(f'Delivered cost {usd(cost)} is above the {usd(spec["limit"])} limit')
    if s['monthly_fee'] is None:
        open_checks.append('Monthly fee unknown')
    elif s['monthly_fee'] and not spec['orders']:
        notes.append(f'Also charges {usd(s["monthly_fee"])} a month, not included in the cost')
    if s['one_time_costs']:
        notes.append(f'One-time costs: {usd(s["one_time_costs"])}')

    if s['min_order_units'] is None:
        open_checks.append('Minimum order unknown')
    elif s['min_order_units'] > spec['max_minimum']:
        fails.append(f'Minimum order is {s["min_order_units"]:g}, above your maximum of {spec["max_minimum"]:g}')
    if spec['unbranded'] and s['unbranded'] is not True:
        (open_checks if s['unbranded'] is None else fails).append(
            'Unbranded packing not confirmed' if s['unbranded'] is None else 'Will not leave out its own branding')
    if s['business_verified'] is not True:
        (open_checks if s['business_verified'] is None else fails).append(
            'Business not checked yet' if s['business_verified'] is None else 'Could not verify a real business')

    if s['on_time_pct'] is not None:
        if s['on_time_proof'] in ACCEPTED['on_time']:
            v['reliability.on_time'] = s['on_time_pct']
        else:
            notes.append(f'Says {s["on_time_pct"]:g}% on time, which is not proven, so it is not scored')
    if s['review_rating'] is not None:
        if s['review_source'] and (s['review_count'] or 0) >= cfg['min_reviews']:
            v['reliability.rating'] = s['review_rating']
        else:
            notes.append(f'Reviews not scored: need a source and at least {cfg["min_reviews"]}')
    if s['years_in_business'] is not None and s['business_verified']:
        v['reliability.years'] = s['years_in_business']

    if None not in (s['production_days'], s['transit_days']):
        days = s['production_days'] + s['transit_days']
        if s['speed_proof'] in ACCEPTED['speed']:
            v['speed.days'] = days
            if spec['max_days'] and days > spec['max_days']:
                fails.append(f'Takes {days:g} days, above your maximum of {spec["max_days"]:g}')
        else:
            notes.append(f'Says {days:g} days in total, not confirmed, so it is not scored')
    if s['terms_proof'] in ACCEPTED['terms']:
        if s['covers_defects'] is not None:
            v['terms.covers_defects'] = float(s['covers_defects'])
        if s['reply_days'] is not None:
            v['terms.reply_days'] = s['reply_days']

    marks = [s[k] for k in SAMPLE]
    if s['sample_status'] == 'failed':
        fails.append('Your sample failed')
    elif s['sample_status'] == 'passed':
        if None in marks:
            open_checks.append('Sample passed but not all four marks are filled in')
        else:
            v['quality.sample'] = sum(marks) / 4
    if s['quote_date'] and (today - s['quote_date']).days > cfg['stale_days'] and not s['quote_valid_until']:
        open_checks.append(f'Quote is over {cfg["stale_days"]} days old. Confirm it still stands')
    if not s['source'] or not s['checked_on']:
        open_checks.append('No source or date recorded')

    result = combine(v, {}, cfg)
    score, coverage = result['score'], result['coverage']
    sampled = 'quality.sample' in v
    if fails:
        verdict = 'REJECTED'
    elif score is None or coverage < cfg['min_coverage'] - 1e-9 or cost is None:
        verdict = 'NOT ENOUGH DATA'
    elif score < cfg['worth_sampling_score']:
        verdict = 'WEAK FIT'
    elif not sampled:
        verdict = 'WORTH A SAMPLE'
    else:
        verdict = 'CONFIRM OPEN ITEMS' if open_checks else 'READY FOR YOUR APPROVAL'
    reliable = 'reliability' in result['groups']
    confidence = ('low' if coverage < cfg['min_coverage'] - 1e-9 or not reliable else
                  'high' if coverage >= cfg['high_coverage'] and sampled else 'medium')
    return {**result, 'supplier': s, 'values': v, 'cost': cost, 'fails': fails, 'open': open_checks,
            'notes': notes, 'verdict': verdict, 'confidence': confidence}


ORDER = ['READY FOR YOUR APPROVAL', 'CONFIRM OPEN ITEMS', 'WORTH A SAMPLE', 'WEAK FIT', 'NOT ENOUGH DATA', 'REJECTED']


def ranking(results):
    # Without enough data a score means little, so list those by how much is known instead.
    strength = lambda r: r['coverage'] if r['verdict'] == 'NOT ENOUGH DATA' else r['score'] or 0
    return sorted(results, key=lambda r: (ORDER.index(r['verdict']), -strength(r), r['supplier']['name'].lower()))


def estimate(s, spec):
    """A price for the right quantity that is not yet backed by a quote."""
    if s['quoted_units'] == spec['units'] and s['cost_proof'] == 'claimed' and all(s[k] is not None for k in COSTS):
        return sum(s[k] for k in COSTS)
    return None


def report(spec, results, today, cfg):
    out = [f'## {spec["name"]}', '']
    if spec['fictional']:
        out += ['**FICTIONAL EXAMPLE. These figures are made up.**', '']
    out += [f'Order: {spec["units"]:g} unit(s) | most you can pay, delivered: {usd(spec["limit"])} | run {today}', '',
            '| Supplier | Verdict | Delivered cost | Left under limit | Score | Data | Confidence |',
            '|---|---|---|---|---|---|---|']
    ranked = ranking(results)
    for r in ranked:
        guess = estimate(r['supplier'], spec) if r['cost'] is None else None
        value = guess if r['cost'] is None else r['cost']
        tag = ' (estimate)' if guess is not None else ''
        cost = usd(value) + tag if value is not None else 'unknown'
        left = 'unknown' if value is None else ('-' if value > spec['limit'] else '') + usd(abs(spec['limit'] - value)) + tag
        thin = r['score'] is None or r['coverage'] < cfg['min_coverage'] - 1e-9 or r['verdict'] == 'NOT ENOUGH DATA'
        score = 'too early' if thin else f'{r["score"]:.0f}'
        out.append(f'| {r["supplier"]["name"]} | {r["verdict"]} | {cost} | {left} | {score} | {r["coverage"]:.0%} | {r["confidence"]} |')
    viable = [r for r in ranked if ORDER.index(r['verdict']) <= 2]
    out += ['', f'**Backup:** {len(viable)} supplier(s) are worth sampling or better.'
            + (' You need at least two before relying on one.' if len(viable) < 2 else '')]
    for r in ranked:
        s = r['supplier']
        out += ['', f'### {s["name"]}', '', 'Scores: ' + ', '.join(
            f'{GROUP_NAMES[g]} {r["groups"][g]:.0f}' if g in r['groups'] else f'{GROUP_NAMES[g]} unknown' for g in cfg['weights'])]
        for title, items in (('Rejected', r['fails']), ('To confirm', r['open']), ('Note', r['notes'])):
            out += [f'- {title}: {x}' for x in items]
        if s['notes']:
            out.append(f'- Research note: {s["notes"]}')
        if s['source']:
            out.append(f'- Source: {s["source"]} ({s["checked_on"] or "no date"})')
    return '\n'.join(out)


def create(name, units, limit, root, today):
    slug = re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')
    if not slug:
        raise DataError('Give the product a name containing letters or numbers')
    folder = root / slug / today.isoformat()
    if folder.exists():
        raise DataError(f'{folder} already exists, so nothing was changed')
    folder.mkdir(parents=True)
    spec = {'name': name, 'fictional': False, 'units_per_order': units, 'max_delivered_cost': limit,
            'destination': '', 'size_material_finish': '', 'packaging': '', 'must_be_unbranded': True,
            'largest_minimum_order': units, 'max_days': None, 'expected_orders_per_month': None, 'notes': ''}
    (folder / 'spec.json').write_text(json.dumps(spec, indent=2) + '\n', encoding='utf-8')
    with (folder / 'suppliers.csv').open('w', newline='', encoding='utf-8') as f:
        csv.writer(f).writerow(FIELDS)
    return folder


def load(folder):
    try:
        spec = read_spec(json.loads((folder / 'spec.json').read_text(encoding='utf-8')))
    except json.JSONDecodeError as e:
        raise DataError(f'spec.json is not valid JSON ({e})') from None
    return spec, parse(read_csv(folder / 'suppliers.csv', FIELDS))


def latest(root):
    found = {}
    for f in sorted(root.glob('*/*/spec.json')):
        try:
            found[f.parent.parent.name] = (date.fromisoformat(f.parent.name), f.parent)
        except ValueError:
            raise DataError(f'{f.parent}: folder name must be a date, YYYY-MM-DD') from None
    return found


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('research', nargs='?', type=Path, default=RESEARCH)
    p.add_argument('--new', metavar='NAME', help='Create blank files for a product')
    p.add_argument('--units', type=int, help='Units in one customer order')
    p.add_argument('--max-cost', type=float, help='Most you can pay for one delivered order')
    p.add_argument('--date', type=date.fromisoformat, default=date.today(), help='Run date, YYYY-MM-DD')
    args = p.parse_args()
    try:
        if args.new:
            if not args.units or args.units < 1 or not args.max_cost or args.max_cost <= 0:
                p.error('--new also needs --units and --max-cost, both above zero')
            print(f'Created {create(args.new, args.units, args.max_cost, args.research, args.date)}')
            return
        cfg = json.loads((SKILL / 'settings.json').read_text(encoding='utf-8'))
        found = latest(args.research)
        if not found:
            p.error(f'No research found in {args.research}. Start with --new "product" --units N --max-cost N')
        print('# Supplier comparison\n')
        problems = []
        for product, (_, folder) in found.items():
            try:
                # Judge quotes as of the run date given, so an old quote shows up as old today.
                spec, suppliers = load(folder)
                print(report(spec, [evaluate(s, spec, args.date, cfg) for s in suppliers], args.date, cfg) + '\n')
            except DataError as e:
                problems.append(f'{product}: {e}')
        if problems:
            print('Could not compare:\n' + '\n'.join('- ' + x for x in problems))
            sys.exit(1)
    except DataError as e:
        p.error(str(e))


if __name__ == '__main__':
    main()
