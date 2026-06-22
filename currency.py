import requests
from datetime import datetime, date
from database import ExchangeRate

# Fallback rates in case API fails (approximate, should be updated)
FALLBACK_RATES = {
    'GBP': {'EUR': 1.20, 'RON': 5.85, 'USD': 1.27},
    'EUR': {'GBP': 0.83, 'RON': 4.97, 'USD': 1.08},
    'RON': {'GBP': 0.171, 'EUR': 0.201, 'USD': 0.217},
    'USD': {'GBP': 0.79, 'EUR': 0.93, 'RON': 4.61}
}

def get_exchange_rate(from_currency, to_currency, rate_date=None):
    """Get exchange rate from currency to another. Returns rate that converts FROM -> TO."""
    from_currency = from_currency.upper()
    to_currency = to_currency.upper()
    
    if from_currency == to_currency:
        return 1.0
    
    date_str = rate_date or date.today().isoformat()
    
    # Check cache first
    cached = ExchangeRate.get(from_currency, to_currency, date_str)
    if cached:
        return cached
    
    # Try to fetch from API
    try:
        rate = fetch_from_api(from_currency, to_currency)
        if rate:
            ExchangeRate.save(from_currency, to_currency, rate, date_str)
            # Also save inverse
            ExchangeRate.save(to_currency, from_currency, 1.0/rate, date_str)
            return rate
    except Exception:
        pass
    
    # Try latest cached
    latest = ExchangeRate.get_latest(from_currency, to_currency)
    if latest:
        return latest
    
    # Fallback to hardcoded
    if from_currency in FALLBACK_RATES and to_currency in FALLBACK_RATES[from_currency]:
        return FALLBACK_RATES[from_currency][to_currency]
    
    # Try reverse fallback
    if to_currency in FALLBACK_RATES and from_currency in FALLBACK_RATES[to_currency]:
        return 1.0 / FALLBACK_RATES[to_currency][from_currency]
    
    return 1.0

def fetch_from_api(from_currency, to_currency):
    """Fetch from exchangerate-api.com (free tier available)."""
    try:
        url = f"https://api.exchangerate-api.com/v4/latest/{from_currency}"
        resp = requests.get(url, timeout=10)
        data = resp.json()
        if 'rates' in data and to_currency in data['rates']:
            return data['rates'][to_currency]
    except Exception:
        pass
    
    # Try frankfurter.app (no API key needed, reliable)
    try:
        url = f"https://api.frankfurter.app/latest?from={from_currency}&to={to_currency}"
        resp = requests.get(url, timeout=10)
        data = resp.json()
        if 'rates' in data and to_currency in data['rates']:
            return data['rates'][to_currency]
    except Exception:
        pass
    
    return None

def convert_amount(amount, from_currency, to_currency, rate_date=None):
    """Convert amount from one currency to another."""
    rate = get_exchange_rate(from_currency, to_currency, rate_date)
    return amount * rate

def get_all_rates_for_base(base_currency='EUR'):
    """Get all exchange rates for a base currency."""
    base_currency = base_currency.upper()
    currencies = ['GBP', 'EUR', 'RON', 'USD']
    rates = {}
    for c in currencies:
        if c != base_currency:
            rates[c] = get_exchange_rate(base_currency, c)
    return rates
