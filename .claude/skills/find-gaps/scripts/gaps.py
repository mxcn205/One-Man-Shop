"""List complaints many buyers share that no product solves. Python 3.9+, standard library only.

  python3 gaps.py --new FOLDER     create blank files
  python3 gaps.py FOLDER           print the candidates and save candidates.json
"""
import argparse
import csv
import json
import sys
from pathlib import Path

MIN_PEOPLE = 5      # different people with the same complaint
MIN_PRODUCTS = 2    # across at least this many named products
MIN_SITES = 2       # on at least this many websites
MIN_CHECKED = 5     # products checked for an existing solution
FILES = {'complaints.csv': ['issue', 'product', 'person', 'url', 'date', 'summary'],
         'issues.csv': ['issue', 'problem', 'design_can_fix', 'idea'],
         'solutions.csv': ['issue', 'product', 'status', 'url', 'note']}
STATUS = ('solves', 'partly', 'no', 'unknown')


class GapError(ValueError):
    pass


def read(folder):
    data = {}
    for name, fields in FILES.items():
        path = folder / name
        if not path.exists():
            raise GapError(f'{path} is missing')
        with path.open(newline='', encoding='utf-8-sig') as f:
            rows = list(csv.DictReader(f))
        for i, row in enumerate(rows, 2):
            if set(fields) - set(row) or None in row or None in row.values():
                raise GapError(f'{name} row {i}: columns must be {", ".join(fields)}')
            row.update({k: row[k].strip() for k in fields})
            row['issue'] = row['issue'].lower()
            for k in (['issue', 'person', 'url'] if name == 'complaints.csv' else ['issue']):
                if not row[k]:
                    raise GapError(f'{name} row {i}: {k} is required')
        data[name] = rows
    return data


def site(url):
    host = url.split('://')[-1].split('/')[0].lower()
    return '.'.join(host.split('.')[-2:])


def find(data):
    issues = {}
    for i, r in enumerate(data['issues.csv'], 2):
        if r['issue'] in issues:
            raise GapError(f'issues.csv row {i}: {r["issue"]} appears twice')
        if r['design_can_fix'].lower() not in ('yes', 'no'):
            raise GapError(f'issues.csv row {i}: design_can_fix must be yes or no')
        issues[r['issue']] = r
    solutions = {}
    for i, r in enumerate(data['solutions.csv'], 2):
        status = r['status'].lower()
        if status not in STATUS:
            raise GapError(f'solutions.csv row {i}: status must be {", ".join(STATUS)}')
        if status != 'unknown' and not r['url']:
            raise GapError(f'solutions.csv row {i}: "{status}" needs a link')
        solutions.setdefault(r['issue'], {})[r['product'].lower()] = {**r, 'status': status}
    missing = {r['issue'] for r in data['complaints.csv']} - set(issues)
    if missing:
        raise GapError(f'issues.csv does not describe: {", ".join(sorted(missing))}')

    candidates, left_out = [], []
    for name, info in issues.items():
        rows = [r for r in data['complaints.csv'] if r['issue'] == name]
        people = {(site(r['url']), r['person'].lower()) for r in rows}
        products = {r['product'].lower() for r in rows} - {'', 'general'}
        sites = {site(r['url']) for r in rows}
        years = sorted(r['date'][:4] for r in rows if r['date'][:4].isdigit())
        checked = {p: s for p, s in solutions.get(name, {}).items() if s['status'] != 'unknown'}
        solved = [s['product'] for s in checked.values() if s['status'] == 'solves']
        if info['design_can_fix'].lower() == 'no':
            left_out.append((name, 'not something a design can fix'))
        elif len(people) < MIN_PEOPLE or len(products) < MIN_PRODUCTS or len(sites) < MIN_SITES:
            left_out.append((name, f'not shared widely enough ({len(people)} people, {len(products)} products, {len(sites)} sites)'))
        elif solved:
            left_out.append((name, f'already solved by {", ".join(solved)}'))
        else:
            candidates.append({'issue': name, 'problem': info['problem'], 'idea': info['idea'],
                               'status': 'OPEN GAP' if len(checked) >= MIN_CHECKED else 'CHECK MORE',
                               'people': len(people), 'products': len(products), 'sites': len(sites),
                               'products_checked': len(checked),
                               'partly_solved_by': [s['product'] for s in checked.values() if s['status'] == 'partly'],
                               'complaint_years': [min(years), max(years)] if years else [],
                               'links': sorted({r['url'] for r in rows})})
    candidates.sort(key=lambda c: (c['status'] != 'OPEN GAP', -c['people'], -c['products'], c['issue']))
    return candidates, left_out


def report(candidates, left_out):
    out = ['# Candidate gaps', '']
    if not candidates:
        out.append('None found.')
    for n, c in enumerate(candidates, 1):
        years = c['complaint_years']
        when = f' Complaints date from {years[0]} to {years[1]}.' if years else ' Complaint dates unknown.'
        partly = f' Partly solved by {", ".join(c["partly_solved_by"])}.' if c['partly_solved_by'] else ''
        out += [f'{n}. **{c["issue"]}** - {c["status"]}', f'   {c["problem"]}',
                f'   {c["people"]} people, {c["products"]} products, {c["sites"]} sites.{when} '
                f'Checked {c["products_checked"]} products for a fix.{partly}',
                f'   Possible fix: {c["idea"] or "none suggested"}']
    if left_out:
        out += ['', 'Left out: ' + '; '.join(f'{n} ({why})' for n, why in left_out)]
    return '\n'.join(out)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('folder', type=Path)
    p.add_argument('--new', action='store_true', help='Create blank files')
    a = p.parse_args()
    try:
        if a.new:
            if a.folder.exists():
                raise GapError(f'{a.folder} already exists, so nothing was changed')
            a.folder.mkdir(parents=True)
            for name, fields in FILES.items():
                with (a.folder / name).open('w', newline='', encoding='utf-8') as f:
                    csv.writer(f).writerow(fields)
            print(f'Created {a.folder}')
            return
        candidates, left_out = find(read(a.folder))
        (a.folder / 'candidates.json').write_text(json.dumps(candidates, indent=2) + '\n', encoding='utf-8')
        print(report(candidates, left_out))
    except GapError as e:
        sys.exit(f'Error: {e}')


if __name__ == '__main__':
    main()
