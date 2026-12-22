"""Price a checked design at every known supplier and choose one, plus a backup.

  python3 choose.py DESIGN_FOLDER --max-cost 20.98
  python3 choose.py DESIGN_FOLDER --max-cost 20.98 --facts supplier-research/card-stand/2026-12-21

Slices on this Mac and uses saved rates. Never contacts a supplier, uploads a design or orders anything.
"""
import argparse
import csv
import json
import sys
from datetime import date
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(SKILL / 'scripts'), str(SKILL.parent / 'design-product' / 'scripts')]
from compare import COSTS, FIELDS, RESEARCH, DataError, create, evaluate, latest, load, usd  # noqa: E402
from estimate import price_all, save  # noqa: E402

# Belongs to the supplier rather than to one product, so it can be carried over.
FACTS = ['supplier', 'type', 'country', 'url', 'min_order_units', 'unbranded', 'business_verified', 'years_in_business',
         'monthly_fee', 'on_time_pct', 'on_time_proof', 'review_rating', 'review_count', 'review_source',
         'production_days', 'transit_days', 'speed_proof', 'covers_defects', 'reply_days', 'terms_proof', 'source', 'checked_on']


def carry_facts(old, new):
    with (old / 'suppliers.csv').open(newline='', encoding='utf-8-sig') as f:
        rows = [{k: r[k] for k in FACTS} for r in csv.DictReader(f)]
    for r in rows:
        r.update(sample_status='none', notes='Supplier facts carried over from an earlier product. Prices are new.')
    with (new / 'suppliers.csv').open('w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, FIELDS, restval='')
        w.writeheader()
        w.writerows(rows)


def choose(spec, suppliers, today, cfg):
    """Cheapest at the high end of its price, among suppliers with nothing against them."""
    ranked, out = [], []
    for s in suppliers:
        r = evaluate(s, spec, today, cfg)
        cost = None if any(s[k] is None for k in COSTS) or s['quoted_units'] != spec['units'] else sum(s[k] for k in COSTS)
        real = r['cost'] is not None
        cost = r['cost'] if real else cost
        if r['fails']:
            out.append((s['name'], '; '.join(r['fails'])))
        elif cost is None:
            out.append((s['name'], 'no price for this order'))
        elif cost > spec['limit'] + 1e-9:
            out.append((s['name'], f'{usd(cost)} is above the {usd(spec["limit"])} limit'))
        else:
            # Close prices are a tie, because estimates are not exact. More evidence then wins.
            ranked.append({'supplier': s['name'], 'delivered': round(cost, 2), 'left_over': round(spec['limit'] - cost, 2),
                           'price_is': 'a real quote' if real else 'an estimate', 'evidence': r['coverage'], 'to_confirm': r['open']})
    ranked.sort(key=lambda r: r['delivered'])
    if ranked:
        near = [r for r in ranked if r['delivered'] <= ranked[0]['delivered'] * (1 + cfg['tie_margin'])]
        best = max(near, key=lambda r: (r['price_is'] == 'a real quote', r['evidence'], -r['delivered']))
        ranked = [best] + [r for r in ranked if r is not best]
    return ranked, out


def main():
    from check import DesignError, approved, fingerprint
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('design', type=Path)
    p.add_argument('--max-cost', type=float, required=True, help='Most you can pay for one delivered order')
    p.add_argument('--color', type=str.lower, default='black')
    p.add_argument('--facts', type=Path, help='Earlier supplier run to take reviews, speed and terms from')
    p.add_argument('--research', type=Path, default=RESEARCH)
    p.add_argument('--date', type=date.fromisoformat, default=date.today())
    a = p.parse_args()
    try:
        design = approved(a.design)
        units, material = design['units_per_order'], design['material']
        cfg = json.loads((SKILL / 'settings.json').read_text(encoding='utf-8'))
        rates = json.loads((SKILL / 'rates.json').read_text(encoding='utf-8'))
        existing = {f: load(f)[0] for _, f in latest(a.research).values()} if a.research.exists() else {}
        folder = next((f for f, s in existing.items() if s['name'] == design['name'] and f.name == a.date.isoformat()), None)
        if folder is None:
            folder = create(design['name'], units, a.max_cost, a.research, a.date)
            if a.facts:
                carry_facts(a.facts, folder)
        elif abs(existing[folder]['limit'] - a.max_cost) > 0.005 or existing[folder]['units'] != units:
            raise DataError(f'{folder}/spec.json has a different limit or order size. Update it first')
        prices, details = price_all(a.design / 'print.stl', units, rates, material, a.color, design['supports_allowed'])
        save(folder, {n: v for n, v in prices.items() if v}, rates, units, a.date)
        spec, suppliers = load(folder)
        ranked, out = choose(spec, suppliers, a.date, cfg)
        result = {'design': design['name'], 'design_fingerprint': fingerprint(a.design), 'date': a.date.isoformat(), 'units': units,
                  'material': material, 'color': a.color, 'max_cost': a.max_cost, 'chosen': ranked[0] if ranked else None,
                  'backup': ranked[1] if len(ranked) > 1 else None, 'others': ranked[2:], 'ruled_out': out,
                  'status': 'provisional until a real quote and a sample confirm it' if ranked else 'no supplier fits'}
        (a.design / 'manufacturer.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    except (DataError, DesignError) as e:
        p.error(str(e))
    print(f'{design["name"]}: {units} {a.color} {material}, {details["grams"]:.0f} g in total, limit {usd(a.max_cost)} delivered\n')
    if not ranked:
        print('No supplier fits.')
    else:
        print('| | Supplier | Delivered (high end) | Left over | Price is |\n|---|---|---|---|---|')
        for i, r in enumerate(ranked):
            print(f'| {["**Chosen**", "Backup"][i] if i < 2 else ""} | {r["supplier"]} | {usd(r["delivered"])} | {usd(r["left_over"])} | {r["price_is"]} |')
        print(f'\nProvisional. Before relying on {ranked[0]["supplier"]}, confirm:')
        print('\n'.join(f'- {x}' for x in ranked[0]['to_confirm']))
    for name, why in out:
        print(f'\nRuled out {name}: {why}')
    print(f'\nSaved {a.design / "manufacturer.json"} and {folder / "suppliers.csv"}')


if __name__ == '__main__':
    main()
