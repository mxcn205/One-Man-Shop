"""Slot for a paid Amazon analytics service. PLACEHOLDER: nothing is connected and nothing is sent.

Swap services by writing one fetch function and naming it in PROVIDERS. score.py never needs to change,
because every service must return the same columns, which match listings.csv.
"""
import json
from pathlib import Path

SETTINGS = Path(__file__).resolve().parents[1] / 'settings.json'
# What fetch(asins) must return for each product. Use '' for anything the service does not know.
COLUMNS = ['asin', 'title', 'brand', 'seller', 'seller_ratings', 'price', 'sales_badge', 'reviews',
           'first_available', 'amazon_seller', 'source', 'checked_on']


class NotConnected(RuntimeError):
    pass


def keepa(asins):
    # To build: read the key from the KEEPA_API_KEY environment variable, call Keepa's product
    # request, and return one dict per product with COLUMNS. Check field names in Keepa's current docs.
    raise NotConnected('Keepa is a placeholder and is not connected yet. Fill in listings.csv by hand')


PROVIDERS = {'keepa': keepa}


def fetch(asins, provider=None):
    name = provider or json.loads(SETTINGS.read_text(encoding='utf-8')).get('analytics_provider', 'none')
    if name == 'none':
        raise NotConnected('No analytics service is switched on. Fill in listings.csv by hand')
    if name not in PROVIDERS:
        raise NotConnected(f'Unknown analytics service "{name}". Choose none, {", ".join(PROVIDERS)}')
    rows = PROVIDERS[name](asins)
    for row in rows:
        if set(row) != set(COLUMNS):
            raise ValueError(f'{name} returned the wrong columns: {sorted(set(row) ^ set(COLUMNS))}')
    return rows
