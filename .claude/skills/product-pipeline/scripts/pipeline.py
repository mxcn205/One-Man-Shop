"""Start a product run, or show how far one has got. Reads local files only.

  python3 pipeline.py --new "card stand" --niche "trading cards" --price 15-40 --max-size 100x100x100
  python3 pipeline.py product-runs/card-stand/2026-12-21
"""
import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path

SKILLS = Path(__file__).resolve().parents[2]
PROJECT = SKILLS.parents[1]
sys.path[:0] = [str(SKILLS / s / 'scripts') for s in ('design-product', 'find-manufacturer', 'find-product')]
MATERIALS = ('PLA', 'PETG', 'ABS', 'ASA', 'TPU', 'PETG-CF', 'OPM')
STAGES = ('product', 'gaps', 'design', 'manufacturer')


class RunError(ValueError):
    pass


def price_range(text):
    m = re.fullmatch(r'\$?(\d+(?:\.\d+)?)-\$?(\d+(?:\.\d+)?)', text)
    if not m or not 0 < float(m[1]) <= float(m[2]):
        raise argparse.ArgumentTypeError('use low-high, such as 15-40')
    return [float(m[1]), float(m[2])]


def size(text):
    parts = text.lower().split('x')
    try:
        values = [float(p) for p in parts]
    except ValueError:
        values = []
    if len(values) != 3 or min(values) <= 0:
        raise argparse.ArgumentTypeError('use width x depth x height in mm, such as 100x100x100')
    return values


def max_cost(price, profit):
    """Most that can be paid to make and deliver one order, after marketplace costs."""
    f = json.loads((SKILLS / 'find-product/settings.json').read_text(encoding='utf-8'))['fees']
    return round(price * (1 - f['fee_rate'] - f['ads_rate'] - f['returns_rate']) - f['fixed_fee'] - profit, 2)


def start(name, options, root, today):
    slug = re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')
    if not slug:
        raise RunError('Give the run a name containing letters or numbers')
    folder = root / slug / today.isoformat()
    if (folder / 'run.json').exists():
        raise RunError(f'{folder} already has a run, so nothing was changed')
    folder.mkdir(parents=True, exist_ok=True)
    run = {'name': name, 'product': None, 'research': None, 'selling_price': None, 'gap': None, 'options': options}
    (folder / 'run.json').write_text(json.dumps(run, indent=2) + '\n', encoding='utf-8')
    return folder


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def status(folder):
    """Return (finished stages, problems, next step)."""
    from check import DesignError, approved, fingerprint
    if not (folder / 'run.json').exists():
        raise RunError(f'{folder} has no run.json. Start with --new')
    run = read(folder / 'run.json')
    o, done, problems = run['options'], [], []
    price = run['selling_price']
    if not run['product'] or not price or not run['research']:
        return done, problems, 'find-product: choose a product, then fill in product, research and selling_price in run.json'
    if not (PROJECT / run['research'] / 'niche.json').exists():
        problems.append(f'{run["research"]} has no product research')
    if o['price'] and not o['price'][0] <= price <= o['price'][1]:
        problems.append(f'Selling price ${price:g} is outside ${o["price"][0]:g}-${o["price"][1]:g}')
    limit = max_cost(price, o['profit'])
    if limit <= 0:
        problems.append('That price leaves nothing to make the product with')
    if problems:
        return done, problems, 'find-product: fix the problems above'
    done.append('product')

    gaps = folder / 'gaps/candidates.json'
    if o['gap'] == 'skip':
        done.append('gaps')
    elif o['stop_after'] == 'product':
        return done, problems, 'stopped after product, as asked'
    elif not gaps.exists():
        return done, problems, f'find-gaps: write to {folder / "gaps"}'
    else:
        found = [c['issue'] for c in read(gaps) if c['status'] == 'OPEN GAP']
        if o['gap'] == 'required' and not found:
            return done, ['A gap is required, but no open gap was found'], 'ask the owner how to go on'
        if run['gap'] and run['gap'] not in found:
            problems.append(f'"{run["gap"]}" is not an open gap')
        done.append('gaps')
    if o['stop_after'] in ('product', 'gaps'):
        return done, problems, f'stopped after {o["stop_after"]}, as asked'

    design = folder / 'design'
    try:
        spec = approved(design)
    except (DesignError, FileNotFoundError) as e:
        return done, problems, f'design-product: write to {design} ({e})'
    if o['max_size'] and any(m > limit_ for m, limit_ in zip(sorted(spec['max_size']), sorted(o['max_size']))):
        problems.append('The design spec allows a bigger part than this run does')
    if o['max_grams'] and spec['max_grams'] > o['max_grams']:
        problems.append('The design spec allows a heavier part than this run does')
    for key, wanted in (('material', o['material']), ('units_per_order', o['units'])):
        if spec[key] != wanted:
            problems.append(f'Design {key.replace("_", " ")} is {spec[key]}, but the run says {wanted}')
    if o['gap'] == 'required' and not run['gap']:
        problems.append('A gap is required, but run.json does not name one')
    if run['gap'] and spec['gap_addressed'] != run['gap']:
        problems.append(f'The design does not say it addresses "{run["gap"]}"')
    if problems:
        return done, problems, 'design-product: fix the problems above and check again'
    done.append('design')
    if o['stop_after'] == 'design':
        return done, problems, 'stopped after design, as asked'

    path = design / 'manufacturer.json'
    command = f'choose.py {design} --max-cost {limit:g} --color {o["color"]}'
    if not path.exists():
        return done, problems, f'find-manufacturer: {command}'
    m = read(path)
    if m['design_fingerprint'] != fingerprint(design) or abs(m['max_cost'] - limit) > 0.005 or m['color'] != o['color']:
        return done, ['The design, price or color changed after a manufacturer was chosen'], f'find-manufacturer: {command}'
    if not m['chosen']:
        return done, ['No supplier fits the cost limit'], 'design-product: make the part lighter or quicker to print'
    done.append('manufacturer')
    if not m['backup']:
        problems.append('There is no backup supplier')
    c = m['chosen']
    return done, problems, f'report to the owner. Chosen: {c["supplier"]} at ${c["delivered"]:.2f} delivered ({c["price_is"]})'


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('run', nargs='?', type=Path)
    p.add_argument('--new', metavar='NAME')
    p.add_argument('--niche', default='')
    p.add_argument('--price', type=price_range)
    p.add_argument('--max-size', type=size)
    p.add_argument('--max-grams', type=float)
    p.add_argument('--material', choices=MATERIALS, default='PLA')
    p.add_argument('--color', type=str.lower, default='black')
    p.add_argument('--units', type=int, default=1)
    p.add_argument('--max-startup', type=float)
    p.add_argument('--profit', type=float, default=0.01)
    p.add_argument('--avoid', default='')
    p.add_argument('--gap', choices=('required', 'optional', 'skip'), default='optional')
    p.add_argument('--stop-after', choices=STAGES[:3])
    p.add_argument('--root', type=Path, default=PROJECT / 'product-runs')
    p.add_argument('--date', type=date.fromisoformat, default=date.today())
    a = p.parse_args()
    if bool(a.new) == bool(a.run):
        p.error('give either --new NAME or an existing run folder')
    if a.units < 1:
        p.error('--units must be at least 1')
    try:
        if a.new:
            keys = ('niche', 'price', 'max_size', 'max_grams', 'material', 'color', 'units', 'max_startup', 'profit', 'avoid', 'gap', 'stop_after')
            print(f'Created {start(a.new, {k: getattr(a, k) for k in keys}, a.root, a.date) / "run.json"}')
            return
        done, problems, following = status(a.run)
    except RunError as e:
        p.error(str(e))
    for s in STAGES:
        print(f'[{"x" if s in done else " "}] {s}')
    for x in problems:
        print(f'Problem: {x}')
    print(f'Next: {following}')


if __name__ == '__main__':
    main()
