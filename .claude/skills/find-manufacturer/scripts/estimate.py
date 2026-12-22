"""Estimate what 3D-print suppliers would charge, from their published rates. Nothing is uploaded.

  python3 estimate.py part.stl --units 6
  python3 estimate.py part.stl --units 6 --save supplier-research/card-stand/2026-12-21
  python3 estimate.py --formulas                                 print every supplier's formula
  python3 estimate.py --grams 12.8 --hours 0.45 --units 6      without a design file (single-part figures)

Weight, time and plates come from Bambu Studio on this Mac: 0.2 mm layers, 15% infill.
"""
import argparse
import csv
import json
import math
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL / 'scripts'))
from compare import FIELDS, DataError, load  # noqa: E402

APP = Path('/Applications/BambuStudio.app/Contents')
PROFILES = {'machine': 'Bambu Lab X1 Carbon 0.4 nozzle', 'process': '0.20mm Standard @BBL X1C'}
FILAMENTS = {m: f'Bambu {name} @BBL X1C' for m, name in {
    'PLA': 'PLA Basic', 'PETG': 'PETG Basic', 'ABS': 'ABS', 'ASA': 'ASA', 'TPU': 'TPU 95A HF', 'PETG-CF': 'PETG-CF',
    'OPM': 'PLA Basic'}.items()}  # only Slant 3D sells OPM; PLA settings are used just to see if it needs supports
MATERIALS = list(FILAMENTS)
FILAMENTS['TPU generic'] = 'Generic TPU'


def profile(kind, name):
    """Bambu profiles build on each other, so merge the chain into one."""
    data = json.loads((APP / 'Resources/profiles/BBL' / kind / f'{name}.json').read_text(encoding='utf-8'))
    parent = data.pop('inherits', None)
    return {**(profile(kind, parent) if parent else {}), **data}


def read_slice(path):
    with zipfile.ZipFile(path) as z:
        plates = ET.fromstring(z.read('Metadata/slice_info.config')).findall('plate')
    get = lambda p, key: float(next(m.get('value') for m in p.findall('metadata') if m.get('key') == key))
    if not plates:
        raise DataError('The slicer produced no plates')
    return {'grams': sum(get(p, 'weight') for p in plates), 'hours': sum(get(p, 'prediction') for p in plates) / 3600,
            'plates': len(plates), 'parts': sum(len(p.findall('object')) for p in plates)}


def slice_file(model, copies, supports=True, material='PLA', keep=None):
    program = APP / 'MacOS/BambuStudio'
    if not program.exists():
        raise DataError('Bambu Studio is not installed. Use --grams and --hours instead')
    if not model.is_file():
        raise DataError(f'{model} was not found')
    with tempfile.TemporaryDirectory() as d:
        for kind, name in {**PROFILES, 'filament': FILAMENTS[material]}.items():
            data = {**profile(kind, name), 'from': 'system'}
            if kind == 'process':
                data['curr_bed_type'] = 'Textured PEI Plate'  # the default cold plate rejects PETG, ABS and ASA
            if kind == 'process' and supports:
                data['enable_support'] = '1'
            Path(d, f'{kind}.json').write_text(json.dumps(data), encoding='utf-8')
        try:
            run = subprocess.run(
                [str(program), '--debug', '1', '--load-settings', f'{d}/machine.json;{d}/process.json',
                 '--load-filaments', f'{d}/filament.json', '--clone-objects', str(copies), '--arrange', '1',
                 '--slice', '0', '--outputdir', d, '--export-3mf', 'out.3mf', str(model.resolve())],
                capture_output=True, text=True, timeout=600, cwd=d)
        except subprocess.TimeoutExpired:
            raise DataError('The slicer took over 10 minutes and was stopped') from None
        out = Path(d, 'out.3mf')
        if run.returncode or not out.exists():
            raise DataError(f'The slicer could not process this file: {(run.stderr or run.stdout).strip()[-300:]}')
        result = read_slice(out)
        if keep:
            shutil.copyfile(out, keep)  # a project that opens in Bambu Studio
    if result['parts'] != copies:
        raise DataError(f'The slicer placed {result["parts"]} of {copies} parts')
    return result


def measure(path):
    """Volume in cm3 and surface in cm2 of an STL file, or None for other file types."""
    raw = path.read_bytes()
    count = int.from_bytes(raw[80:84], 'little')
    if len(raw) == 84 + 50 * count:
        corners = [struct.unpack_from('<9f', raw, 84 + 50 * i + 12) for i in range(count)]
    else:
        found = re.findall(rb'vertex\s+(\S+)\s+(\S+)\s+(\S+)', raw)
        corners = [[float(x) for p in found[i:i + 3] for x in p] for i in range(0, len(found) - 2, 3)]
    if not corners:
        return None
    volume = area = 0
    for ax, ay, az, bx, by, bz, cx, cy, cz in corners:
        ux, uy, uz, vx, vy, vz = bx - ax, by - ay, bz - az, cx - ax, cy - ay, cz - az
        nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
        volume += ax * nx + ay * ny + az * nz
        area += math.sqrt(nx * nx + ny * ny + nz * nz)
    return abs(volume) / 6000, area / 200


def slice_order(model, units, supports, material, keep=None):
    with ThreadPoolExecutor(3) as pool:
        one = pool.submit(slice_file, model, 1, supports, material, keep)
        bare = pool.submit(slice_file, model, 1, False, material) if supports else one
        many = pool.submit(slice_file, model, units, supports, material) if units > 1 else one
        each, bare, together = one.result(), bare.result(), many.result()
    # Bambu reports supports as used even when they add nothing, so compare weights instead.
    each['supports'] = each['grams'] > bare['grams'] * 1.01
    each['size'] = measure(model) if model.suffix.lower() == '.stl' else None
    return each, together


def tier(table, n):
    return [value for start, value in table if n >= start][-1]


def shipping(rate, grams, rates):
    if rate == 'label':
        for band in rates['label_bands_usd']:
            if grams <= band['up_to_grams']:
                return band['low'], band['high']
        return None
    return next(((b['price'],) * 2 for b in rate if grams <= b['up_to_grams']), None)


def price(r, each, together, units, rates, material='PLA', color='black', pla=None):
    """Return low and high (goods, packing, fees, shipping) in dollars, or None if shipping is off the scale."""
    if 'grams_per_cm3' in r:
        return price_by_size(r, each, units, rates, material, color)
    weight = r.get('weight_factor', 1) * r.get('material_weight', {}).get(material, 1)
    grams = (together['grams'] if r['slice'] == 'together' else each['grams'] * units) * weight
    if r.get('whole_grams'):
        grams = math.ceil(round(each['grams'] * weight, 2)) * units
    no_discount = r.get('discount_needs_two_per_plate') and units > 1 and together['plates'] >= units
    ship = shipping(r['shipping'], grams + rates['packing_grams'], rates)
    if ship is None:
        return None
    out = []
    for end in (0, 1):
        if end == 0 and pla and r.get('instant_price_uses_pla'):
            part, used = pla, pla['grams'] * units * weight  # the website prices every material from a PLA slice
        else:
            part, used = each, grams
        goods = used * r['per_gram'][material] * (1 - tier(r.get('copy_discounts', [[1, 0]]), units))
        goods = max(goods, r.get('part_minimum', 0) * units) + together['plates'] * r.get('per_plate', 0)
        if 'per_hour' in r:
            setup = 'setup_hours_with_supports' if each.get('supports') else 'setup_hours'
            hours = part['hours'] + r.get(setup, [0, 0])[end]
            goods += sum(hours * r['per_hour'] * (1 - (0 if no_discount else tier(r['hour_discounts'], n)))
                         for n in range(1, units + 1))
        goods = max(goods, r.get('minimum', 0))
        if r.get('round_up_goods'):
            goods = math.ceil(round(goods, 4))
        small = r.get('small_order_fee')
        fee = small['fee'] if small and goods < small['below'] else 0
        free = r.get('free_shipping')
        post = 0 if free and goods >= free['from'] and grams <= free['up_to_grams'] else ship[end]
        out.append(tuple(round(x, 2) for x in (goods, r.get('per_order', 0), fee, post)))
    return out


def price_by_size(r, each, units, rates, material, color):
    """For suppliers that price from volume and surface area instead of slicing."""
    if not each.get('size'):
        return None
    grams = r['grams_per_cm3'] * each['size'][0] + r['grams_per_cm2'] * each['size'][1]
    one = r['each']
    if each.get('supports'):
        grams *= r['supports_weight']
        one += r['supports_each']
    one = round(one + grams * r['colors'][material][color], 2)
    share, off = [(s, o) for start, s, o in r['order_tiers'] if units >= start][-1]
    setup = r['setup_fee']['fee'] if units >= r['setup_fee']['from_units'] else 0
    ship = shipping(r['shipping'], grams * units + rates['packing_grams'], rates)
    return ship and [(round((one * share - off) * units, 2), 0, setup, s) for s in ship]


def save(folder, prices, rates, units, today):
    """Fill in estimates, marked as claimed. Never replaces a real quote."""
    spec, _ = load(folder)
    if spec['units'] != units:
        raise DataError(f'That run is for {spec["units"]:g} units, not {units}')
    path, kept, done = folder / 'suppliers.csv', [], []
    with path.open(newline='', encoding='utf-8-sig') as f:
        rows = list(csv.DictReader(f))
    for name, ends in prices.items():
        row = next((r for r in rows if r['supplier'].strip().lower() == name.lower()), None)
        if row and row['cost_proof'] in ('quoted', 'tested'):
            kept.append(name)
            continue
        if row is None:
            row = dict.fromkeys(FIELDS, '')
            row.update(supplier=name, type='on_demand', url=rates['suppliers'][name]['url'], sample_status='none',
                       source='Published rates', checked_on=rates['suppliers'][name]['checked_on'])
            rows.append(row)
        goods, packing, fee, ship = ends[1]
        row.update(quoted_units=units, goods_cost=goods, packing_cost=packing, other_fees=fee, shipping_cost=ship,
                   duties_cost=0, cost_proof='claimed', quote_date='', quote_valid_until='')
        text = f'Automatic estimate {today}: {sum(ends[0]):.2f} to {sum(ends[1]):.2f}, high end used.'
        if text not in row['notes']:
            row['notes'] = f'{text} {row["notes"]}'.strip()
        done.append(name)
    with path.open('w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, FIELDS, extrasaction='ignore')
        w.writeheader()
        w.writerows(rows)
    return done, kept


def price_parts(model, units, rates, material, color, supports, each, together):
    """Price an order at every supplier that sells this material and color. None means it could not be priced."""
    offered = lambda r: color in r['colors'].get(material, {}) if 'colors' in r else material in r['per_gram']
    parts = {material: each}
    if model and material != 'PLA':
        wanted = {'PLA'} | {r.get('slice_as', {}).get(material, material) for r in rates['suppliers'].values()}
        wanted = sorted(wanted - {material})
        with ThreadPoolExecutor(3) as pool:
            done = pool.map(lambda m: slice_file(model, 1, supports, m), wanted)
            parts.update({m: {**each, **s} for m, s in zip(wanted, done)})
    own = lambda r: parts.get(r.get('slice_as', {}).get(material), each)
    return {n: price(r, own(r), together, units, rates, material, color, parts.get('PLA'))
            for n, r in rates['suppliers'].items() if offered(r)}


def price_all(model, units, rates, material='PLA', color='black', supports=True):
    each, together = slice_order(model, units, supports, material)
    return price_parts(model, units, rates, material, color, supports, each, together), together


def formulas(rates):
    """Describe each formula in words, using the live numbers in rates.json."""
    s = rates['suppliers']
    p, q, x, t = s['PrintPort3D'], s['Printie'], s['X3D Studios'], s['Slant 3D']
    per = lambda r: ', '.join(f'{m} ${v}/g' for m, v in r['per_gram'].items())
    off = lambda table: ', '.join(f'{d:.0%} from copy {n}' for n, d in table if d)
    size = f"{t['grams_per_cm3']} x volume in cm3 + {t['grams_per_cm2']} x surface in cm2"
    text = f"""PrintPort3D (rates published; setup time measured from quotes)
  goods = grams x rate + (print hours + setup hours) x ${p['per_hour']:g}, at least ${p['minimum']:g}
  rate: {per(p)}
  setup hours per part: {p['setup_hours'][0]}-{p['setup_hours'][1]}, or {p['setup_hours_with_supports'][0]}-{p['setup_hours_with_supports'][1]} with supports
  off the hourly part: {off(p['hour_discounts'])}, if two fit on a plate
  grams = Bambu Studio weight x {p['weight_factor']}. For other plastics the low end uses PLA weight and time, as its site does

Printie (rates published)
  goods = grams x rate + ${q['per_plate']:g} per plate + ${q['per_order']:g} per order
  rate: {per(q)}

X3D Studios (rates published; weight adjustments measured from quotes)
  goods = whole grams per part x copies x rate, rounded up to a whole dollar
  rate: {per(x)}
  copies: {', '.join(f'{d:.0%} off all from {n}' for n, d in x['copy_discounts'] if d)}. Small-order fee: ${x['small_order_fee']['fee']} under ${x['small_order_fee']['below']}
  weight adjustment: {', '.join(f'{m} x{v}' for m, v in x['material_weight'].items())}
  shipping: {', '.join(f"${b['price']} up to {b['up_to_grams']} g" for b in x['shipping'])}

Slant 3D (not published; worked out from its quotes)
  one part = ${t['each']} + grams x rate, plus ${t['supports_each']} if it needs supports
  grams = {size}, x{t['supports_weight']} with supports
  order: {', '.join(f'x{m} from {n} copies' + (f' minus ${o} each' if o else '') for n, m, o in t['order_tiers'])}, plus ${t['setup_fee']['fee']} from {t['setup_fee']['from_units']} copies
"""
    for m, c in t['colors'].items():
        by = {}
        for color, v in c.items():
            by.setdefault(v, []).append(color)
        text += f"  {m} rate: " + '; '.join(f'${v}/g {", ".join(cs)}' for v, cs in by.items()) + '\n'
    bands = ', '.join(f"${b['low']}-${b['high']} up to {b['up_to_grams']} g" for b in rates['label_bands_usd'])
    return text + f"\nShipping, except X3D: {bands}, with {rates['packing_grams']} g added for packing"


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('model', nargs='?', type=Path)
    p.add_argument('--formulas', action='store_true', help='Print every formula with its current rates')
    p.add_argument('--units', type=int, help='Copies in one customer order')
    p.add_argument('--grams', type=float, help='Weight of one part')
    p.add_argument('--hours', type=float, help='Print hours for one part')
    p.add_argument('--plates', type=int, default=1, help='Plates for the whole order, without a design file')
    p.add_argument('--material', choices=MATERIALS, default='PLA')
    p.add_argument('--color', type=str.lower, default='black', help='Changes the price at Slant 3D only')
    p.add_argument('--no-supports', action='store_true', help='Leave out supports even where the part needs them')
    p.add_argument('--save', type=Path, metavar='RUN_FOLDER')
    p.add_argument('--date', type=date.fromisoformat, default=date.today())
    a = p.parse_args()
    if a.formulas:
        print(formulas(json.loads((SKILL / 'rates.json').read_text(encoding='utf-8'))))
        return
    if a.units is None:
        p.error('--units is required')
    if a.units < 1 or a.plates < 1:
        p.error('--units and --plates must be at least 1')
    try:
        if a.model:
            each, together = slice_order(a.model, a.units, not a.no_supports, a.material)
        elif a.grams and a.hours and a.grams > 0 and a.hours > 0:
            each = {'grams': a.grams, 'hours': a.hours, 'plates': 1}
            together = {'grams': a.grams * a.units, 'hours': a.hours * a.units, 'plates': a.plates}
        else:
            p.error('Give a design file, or both --grams and --hours')
        rates = json.loads((SKILL / 'rates.json').read_text(encoding='utf-8'))
        prices = price_parts(a.model, a.units, rates, a.material, a.color, not a.no_supports, each, together)
        print(f'{a.units} {a.material} part(s): {together["grams"]:.1f} g, {together["hours"]:.1f} print hours, {together["plates"]} plate(s)\n')
        print('| Supplier | Before shipping | Shipping | Delivered |\n|---|---|---|---|')
        span = lambda lo, hi: f'${lo:.2f}' if abs(lo - hi) < 0.005 else f'${lo:.2f}-${hi:.2f}'
        priced = {n: v for n, v in prices.items() if v}
        for n, (lo, hi) in sorted(priced.items(), key=lambda x: sum(x[1][1])):
            print(f'| {n} | {span(sum(lo[:3]), sum(hi[:3]))} | {span(lo[3], hi[3])} | {span(sum(lo), sum(hi))} |')
        for n in prices.keys() - priced.keys():
            print(f'| {n} | needs an STL file, or is too heavy for its shipping rates | | |')
        print('\nEstimates from published US rates, not quotes. Tax is not included.')
        if each.get('supports'):
            print('- This part needs supports. Removing them may cost extra (X3D Studios: $10 per order) or be left to you')
        if a.units > 1:
            for n in priced:
                print(f'- {n}: order with {rates["suppliers"][n]["order_as"]}')
        for n in rates['suppliers'].keys() - prices.keys():
            choices = rates['suppliers'][n].get('colors', {}).get(a.material)
            print(f'- {n}: ' + (f'no {a.color} {a.material}. Colors: {", ".join(choices)}' if choices
                                else f'no {a.material} rate recorded'))
        if a.material != 'PLA':
            print(f'- {a.material} prices from PrintPort3D are a wide range, because its site only measures the real plastic inside an order')
        for n, why in rates['quote_only'].items():
            print(f'- {n}: {why}')
        for n, r in rates['suppliers'].items():
            if (a.date - date.fromisoformat(r['checked_on'])).days > rates['stale_days']:
                print(f'- {n}: rates are over {rates["stale_days"]} days old. Recheck {r["url"]}')
        if a.save:
            done, kept = save(a.save, priced, rates, a.units, a.date)
            print(f'\nSaved: {", ".join(done) or "none"}. Real quotes kept: {", ".join(kept) or "none"}.')
    except DataError as e:
        p.error(str(e))


if __name__ == '__main__':
    main()
