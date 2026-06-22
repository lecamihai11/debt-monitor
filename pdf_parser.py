import pdfplumber
import re
import os
import json
from datetime import datetime, date
from collections import Counter

# Common patterns for extracting financial data from PDFs
# Supports English and Romanian banking terminology
PATTERNS = {
    'balance': [
        r'(?:outstanding balance|current balance|balance remaining|amount owed|principal balance)[\s:]*[£€$]?\s*([\d,]+\.?\d*)',
        r'(?:total balance)[\s:]*[£€$]?\s*([\d,]+\.?\d*)',
        r'(?:loan balance|mortgage balance)[\s:]*[£€$]?\s*([\d,]+\.?\d*)',
        r'(?:credit card balance|card balance)[\s:]*[£€$]?\s*([\d,]+\.?\d*)',
        r'(?:sold final|sold curent|sold ramas)[\s:]*[£€$]?\s*([\d,]+\.?\d*)',
        r'(?:sold)[\s:]*[£€$]?\s*([\d,]+\.?\d*)',
        # PayPal / Credit Card specific
        r'(?:statement balance|current balance)[\s:]*[£€$]?\s*([\d,]+\.?\d*)',
        r'(?:total credit limit)[\s:]*[£€$]?\s*([\d,]+\.?\d*)',
        r'(?:available credit)[\s:]*[£€$]?\s*([\d,]+\.?\d*)',
        r'(?:last statement balance)[\s:]*[£€$]?\s*([\d,]+\.?\d*)',
        # Tesco Bank specific (spaces may be missing in PDF)
        r'(?:New\s+balance|Newbalance)[\s:]*[£€$]?\s*([\d,]+\.?\d*)',
    ],
    'original_amount': [
        r'(?:original amount|loan amount|amount borrowed|total credit|credit limit)[\s:]*[£€$]?\s*([\d,]+\.?\d*)',
        r'(?:principal amount|advance amount)[\s:]*[£€$]?\s*([\d,]+\.?\d*)',
        r'(?:avansat|suma credit|valoare credit|suma imprumutata)[\s:]*[£€$]?\s*([\d,]+\.?\d*)',
        r'(?:valoare)[\s:]*[£€$]?\s*([\d,]+\.?\d*)',
        # Credit card specific - use credit limit as original
        r'(?:total credit limit)[\s:]*[£€$]?\s*([\d,]+\.?\d*)',
        # Tesco Bank specific (spaces may be missing)
        r'(?:TotalCreditLimit|CreditLimit)[\s:]*[£€$]?\s*([\d,]+\.?\d*)',
        r'(?:Previous\s+balance|Previousbalance)[\s:]*[£€$]?\s*([\d,]+\.?\d*)',
    ],
    'interest_rate': [
        r'(?:interest rate|apr|annual percentage rate|rate of interest)[\s:]*\s*([\d\.]+)\s*%?',
        r'(?:variable rate|fixed rate)[\s:]*\s*([\d\.]+)\s*%?',
        r'([\d\.]+)\s*%(?:apr|interest|p\.a\.)',
        r'(?:dae|dobanda anuala efectiva|rata dobanzii|procent dobanzii)[\s:]*\s*([\d\.]+)\s*%?',
        r'(?:procent)[\s:]*\s*([\d\.]+)\s*%?',
        # PayPal / Credit Card specific - annual interest rate
        r'(?:annual interest rate|interest rate above|annual rate)[\s:]*\s*([\d\.]+)\s*%?',
        r'(?:purchases)[\s]+([\d\.]+)\s*%',
        # Tesco Bank specific - monthly rate from table (will be converted to annual)
        r'(?:Purchases|Monthly)[\s]+([\d\.]+)%',
    ],
    'monthly_payment': [
        r'(?:monthly payment|monthly repayment|regular payment|payment amount)[\s:]*[£€$]?\s*([\d,]+\.?\d*)',
        r'(?:monthly instalment|instalment)[\s:]*[£€$]?\s*([\d,]+\.?\d*)',
        r'(?:minimum payment|minimum monthly)[\s:]*[£€$]?\s*([\d,]+\.?\d*)',
        r'(?:suma de plata|rata lunara|plata lunara)[\s:]*[£€$]?\s*([\d,]+\.?\d*)',
        r'(?:capital\s*+\s*dobanda)[\s:]*[£€$]?\s*([\d,]+\.?\d*)',
        # Tesco Bank specific (spaces may be missing)
        r'(?:Minimum\s*payment|Minimumpayment|Minimumrepayment)[\s:]*[£€$]?\s*([\d,]+\.?\d*)',
    ],
    'term': [
        r'(?:term|duration|period)[\s:]*\s*(\d+)\s*(?:months|month|mo)',
        r'(?:repayment term|loan term)[\s:]*\s*(\d+)\s*(?:months|month|mo)',
        r'(?:over|for)\s*(\d+)\s*(?:months|month|mo)',
        r'(?:years?)[\s:]*\s*(\d+)',
        r'(?:durata|perioada|termen)[\s:]*\s*(\d+)\s*(?:luni|luna)',
        r'(?:pe\s*perioada\s*de)\s*(\d+)\s*(?:luni|luna)',
        r'(?:ani?)[\s:]*\s*(\d+)',
    ],
    'lender': [
        r'(?:from|by|lender|provider|bank)[\s:]*\s*([A-Z][A-Za-z\s&]+(?:Bank|Ltd|Limited|PLC|SA|SPRL|LLP|Group|Union|Credit|Finance|Loan|Mortgage|PayPal|Barclays|NatWest|HSBC|Lloyds|Santander|Monzo|Revolut|ING|Banca)[A-Za-z\s&]*)',
        r'(?:banca|creditor|furnizor)[\s:]*\s*([A-Z][A-Za-z\s&\.\-]+(?:S\.A\.|Bank|Banca|Credit|BRD|BCR|BT|CEC|ING|Raiffeisen|UniCredit|Alpha|Intesa|Garanti|Bancpost|Libra|Patria|Tiriac|OTP|Vista|Exim)[A-Za-z\s&\.\-]*)',
        r'([A-Z][A-Za-z\s&\.\-]*(?:BRD|BCR|BT|CEC|Raiffeisen|UniCredit|Alpha\s*Bank|Intesa|Garanti|Bancpost|Libra|Patria|Tiriac|OTP|Exim)[A-Za-z\s&\.\-]*)',
        # Tesco Bank specific
        r'((?:Tesco\s*Bank|TescoBank|Clubcard)[A-Za-z\s&]*)',
    ],
    'start_date': [
        r'(?:start date|commencement|loan date|agreement date)[\s:]*\s*(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})',
        r'(?:date of agreement)[\s:]*\s*(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})',
        r'(?:data\s+calcul\s+dae|data\s+dae|data\s+acordare|data\s+credit|data\s+contractului)[\s:/\-A-Za-z]*[:\s]+(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})',
        r'(?:data\s+incepere|data\s+semnare)[\s:]*\s*(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})',
        # Credit card / PayPal specific - period start
        r'(?:period[\s:]+from)\s+(\d{1,2}\s+[A-Za-z]+\s+\d{4})',
        r'(?:period[\s:]+from)\s+(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})',
        # Tesco Bank specific
        r'(?:Statement\s*date|Statementdate)[\s:]*\s*(\d{1,2}[A-Za-z]*\s+\d{4})',
    ],
    'debt_type': [
        r'(?:mortgage|home loan|property loan)',
        r'(?:personal loan|unsecured loan)',
        r'(?:credit card|card account)',
        r'(?:paypal credit|paypal pay in \d+|paypal)',
        r'(?:car loan|auto loan|vehicle finance)',
        r'(?:student loan|education loan)',
        r'(?:overdraft|current account)',
        r'(?:credit\s+ipotecar|imprumut\s+ipotecar|credit\s+imobiliar)',
        r'(?:credit\s+de\s+consum|credit\s+nevoi\s+personale|imprumut\s+personal)',
        r'(?:grafic\s+costuri\s+totale|grafic\s+de\s+rambursare|reimbursement\s+schedule)',
        r'(?:credit\s+auto|credit\s+pentru\s+vehicul)',
        r'(?:credit\s+de\s+studii|credit\s+studentesc)',
        r'(?:descoperire\s+de\s+cont|overdraft)',
        # Tesco Bank / Credit Card specific
        r'(?:clubcard\s+credit\s+card|credit\s+card)',
    ]
}

ROMANIAN_BANKS = [
    'BRD', 'BCR', 'BT', 'CEC', 'Raiffeisen', 'UniCredit', 'Alpha Bank',
    'Intesa', 'Garanti', 'Bancpost', 'Libra Bank', 'Patria', 'Tiriac',
    'OTP', 'Exim', 'Societe Generale', 'Banca Transilvania', 'Banca Romaneasca',
    'Volksbank', 'Piraeus', 'AEGON', 'Veneto', 'ProCredit', 'Banca Comerciala',
    'Credit Agricole', 'Citibank', 'ING Bank', 'Deutsche Bank', 'Emporiki',
    'Marfin', 'Bank Leumi', 'Millennium'
]


def detect_currency(text):
    """Detect currency from symbols in text."""
    if '£' in text or 'GBP' in text.upper():
        return 'GBP'
    if '€' in text or 'EUR' in text.upper():
        return 'EUR'
    if 'lei' in text.lower() or 'RON' in text.upper():
        return 'RON'
    if '$' in text or 'USD' in text.upper():
        return 'USD'
    return 'GBP'


def extract_with_patterns(text, pattern_key):
    """Extract data using regex patterns."""
    patterns = PATTERNS.get(pattern_key, [])
    for pattern in patterns:
        matches = re.findall(pattern, text, re.IGNORECASE)
        if matches:
            val = matches[0]
            if isinstance(val, tuple):
                val = val[0] if val[0] else val[1] if len(val) > 1 else val[0]
            val = val.strip().replace(',', '')
            try:
                return float(val)
            except ValueError:
                continue
    return None


def parse_date(date_str):
    """Try to parse various date formats."""
    formats = ['%d/%m/%Y', '%d-%m-%Y', '%Y-%m-%d', '%m/%d/%Y', '%d/%m/%y', '%m/%d/%y']
    for fmt in formats:
        try:
            return datetime.strptime(date_str, fmt).strftime('%Y-%m-%d')
        except ValueError:
            continue
    return None


def detect_debt_type(text, term_months=None, original_amount=None, has_life_insurance=False):
    """Detect the type of debt from statement text with heuristics."""
    text_lower = text.lower()
    
    # Explicit Romanian mortgage terms
    if any(term in text_lower for term in ['credit ipotecar', 'imprumut ipotecar', 'credit imobiliar',
                                              'ipoteca', 'garantie imobiliara', 'prima casa']):
        return 'Mortgage'
    
    # Explicit English mortgage terms
    if 'mortgage' in text_lower or 'home loan' in text_lower or 'property loan' in text_lower:
        return 'Mortgage'
    
    # Heuristic: long-term + large amount + life insurance = likely mortgage
    if has_life_insurance and term_months and term_months >= 180 and original_amount and original_amount > 100000:
        return 'Mortgage'
    
    # Heuristic: very long term (15+ years) + large amount = likely mortgage
    if term_months and term_months >= 180 and original_amount and original_amount > 100000:
        return 'Mortgage'
    
    # Credit card
    if 'credit card' in text_lower or 'card account' in text_lower or 'card de credit' in text_lower:
        return 'Credit Card'
    
    # PayPal
    if 'paypal' in text_lower:
        return 'PayPal Credit'
    
    # Auto loan
    if any(term in text_lower for term in ['car loan', 'auto loan', 'vehicle finance', 'credit auto', 'credit pentru vehicul']):
        return 'Auto Loan'
    
    # Student loan
    if any(term in text_lower for term in ['student loan', 'education loan', 'credit de studii', 'credit studentesc']):
        return 'Student Loan'
    
    # Overdraft
    if any(term in text_lower for term in ['overdraft', 'descoperire de cont']):
        return 'Overdraft'
    
    # Personal loan / consumer credit
    if any(term in text_lower for term in [
        'personal loan', 'unsecured loan', 'credit de consum', 
        'credit nevoi personale', 'imprumut personal',
        'grafic costuri totale', 'grafic de rambursare', 'reimbursement schedule'
    ]):
        return 'Personal Loan'
    
    return 'Personal Loan'


def extract_lender(text):
    """Extract lender name with support for Romanian banks."""
    for pattern in PATTERNS['lender']:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            lender = match.group(1).strip()
            lender = re.split(r'[\n\r]', lender)[0].strip()
            lender = lender.rstrip('.,;:-')
            if len(lender) > 3:
                if len(lender) > 80:
                    lender = lender[:80].rsplit(' ', 1)[0]
                return lender
    
    for bank in ROMANIAN_BANKS:
        pattern = r'\b' + re.escape(bank) + r'(?:\s+[A-Za-z\s&\.\-]+)?'
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            start = max(0, match.start() - 5)
            end = min(len(text), match.end() + 35)
            context = text[start:end].strip()
            context = re.split(r'[\n\r,;]', context)[0].strip()
            context = context.rstrip('.,;:-')
            if len(context) > 3:
                if len(context) > 80:
                    context = context[:80].rsplit(' ', 1)[0]
                return context
    
    return None


def has_life_insurance(text):
    """Check if the document mentions life/death insurance (common for mortgages)."""
    text_lower = text.lower()
    return any(term in text_lower for term in [
        'polita de asigurare', 'asigurare de deces', 'asigurare de viata',
        'life insurance', 'death insurance', 'asigurare ipotecara'
    ])


def parse_full_schedule(text):
    """
    Parse the full amortization schedule table from text.
    Returns a list of dicts, one per row, with mapped column names.
    Handles both BRD Romanian format and generic formats.
    """
    lines = text.split('\n')
    rows = []
    
    for line in lines:
        line = line.strip()
        if not line:
            continue
        
        m = re.match(
            r'(\d+)\s+'
            r'(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})'
            r'(.+)$',
            line
        )
        if m:
            row_num = int(m.group(1))
            date_str = m.group(2)
            rest = m.group(3)
            nums = re.findall(r'[\d,]+\.\d+', rest)
            if len(nums) >= 5:
                rows.append({
                    'row_num': row_num,
                    'payment_date': date_str,
                    'values': [float(n.replace(',', '')) for n in nums]
                })
    
    if not rows:
        return None
    
    # Sort by row number
    rows.sort(key=lambda r: r['row_num'])
    
    # Check for consecutive rows (at least first 5 should be consecutive)
    consecutive = all(rows[i]['row_num'] == rows[i-1]['row_num'] + 1 for i in range(1, min(len(rows), 5)))
    if not consecutive and len(rows) < 5:
        return None
    
    # Determine the column structure based on number of values
    sample = rows[0]['values']
    num_cols = len(sample)
    
    # Map columns based on count and typical BRD format
    # BRD format: 9 values: [Suma_plata, Cap+Dobanda, Procent, Dobanda, Dob_amanata, Capital, Comision, Asigurare, Sold_final]
    # Generic format with 5 values: [Payment, Rate, Interest, Principal, Balance]
    # Generic format with 6 values: [Payment, Principal, Interest, Balance, ...]
    
    schedule_rows = []
    for r in rows:
        vals = r['values']
        row_data = {
            'row_num': r['row_num'],
            'payment_date': r['payment_date'],
        }
        
        if num_cols >= 9:
            # BRD Romanian format (most detailed)
            row_data['total_payment'] = vals[0]
            row_data['capital_plus_interest'] = vals[1]
            row_data['interest_rate_pct'] = vals[2] if vals[2] < 50 else 0
            row_data['interest_amount'] = vals[3]
            row_data['postponed_interest'] = vals[4] if len(vals) > 4 else 0
            row_data['principal'] = vals[5] if len(vals) > 5 else 0
            row_data['commission'] = vals[6] if len(vals) > 6 else 0
            row_data['insurance'] = vals[7] if len(vals) > 7 else 0
            row_data['ending_balance'] = vals[-1]
            row_data['format'] = 'brd_romanian'
        elif num_cols >= 7:
            # Extended format
            row_data['total_payment'] = vals[0]
            row_data['interest_rate_pct'] = vals[2] if vals[2] < 50 else 0
            row_data['interest_amount'] = vals[3] if len(vals) > 3 else 0
            row_data['principal'] = vals[4] if len(vals) > 4 else 0
            row_data['ending_balance'] = vals[-1]
            row_data['format'] = 'extended'
        elif num_cols >= 5:
            # Generic format
            row_data['total_payment'] = vals[0]
            row_data['interest_amount'] = vals[2] if len(vals) > 2 else 0
            row_data['principal'] = vals[3] if len(vals) > 3 else 0
            row_data['ending_balance'] = vals[-1]
            row_data['format'] = 'generic'
        else:
            row_data['format'] = 'unknown'
        
        schedule_rows.append(row_data)
    
    return schedule_rows


def calculate_current_balance_from_schedule(schedule_rows):
    """
    Calculate the current balance by finding the last row with payment_date <= today.
    Returns (current_balance, last_payment_row_index, payments_made_count).
    """
    if not schedule_rows:
        return None, None, 0
    
    today = date.today()
    last_valid_idx = None
    current_balance = None
    
    for i, row in enumerate(schedule_rows):
        parsed = parse_date(row['payment_date'])
        if parsed:
            row_date = datetime.strptime(parsed, '%Y-%m-%d').date()
            if row_date <= today:
                last_valid_idx = i
                current_balance = row.get('ending_balance', 0)
    
    payments_made = last_valid_idx + 1 if last_valid_idx is not None else 0
    return current_balance, last_valid_idx, payments_made


def extract_promo_rate_info(schedule_rows):
    """
    Extract promo rate information from schedule.
    Returns dict with promo_rate, standard_rate, promo_months.
    """
    if not schedule_rows:
        return None
    
    rates = []
    for row in schedule_rows:
        rate = row.get('interest_rate_pct')
        if rate and 0 < rate < 50:
            rates.append((row['row_num'], rate))
    
    if not rates:
        return None
    
    # Find where rate changes
    rate_changes = []
    for i in range(1, len(rates)):
        if rates[i][1] != rates[i-1][1]:
            rate_changes.append((rates[i-1][1], rates[i][1], rates[i][0]))
    
    if rate_changes:
        promo_rate, standard_rate, change_row = rate_changes[0]
        return {
            'promo_rate': promo_rate,
            'standard_rate': standard_rate,
            'promo_months': change_row - 1,
            'change_row': change_row
        }
    
    # No change - single rate
    return {
        'promo_rate': None,
        'standard_rate': rates[0][1],
        'promo_months': 0,
        'change_row': None
    }


def extract_totals_from_schedule(text):
    """Extract total interest, principal, and payable from schedule summary lines."""
    totals = {}
    
    total_match = re.search(
        r'Total\s+([\d,]+\.\d+)\s+([\d,]+\.\d+)\s+([\d,]+\.\d+)\s+([\d,]+\.\d+)\s+([\d,]+\.\d+)',
        text
    )
    if total_match:
        try:
            totals['total_payable'] = float(total_match.group(1).replace(',', ''))
            totals['total_capital_interest'] = float(total_match.group(2).replace(',', ''))
            totals['total_interest'] = float(total_match.group(3).replace(',', ''))
            totals['total_principal'] = float(total_match.group(5).replace(',', ''))
        except (ValueError, IndexError):
            pass
    
    val_match = re.search(
        r'Valoare\s+totala\s+platibila[\s:]*\(?RON\)?\s+([\d,]+\.\d+)',
        text, re.IGNORECASE
    )
    if val_match:
        try:
            totals['total_payable'] = float(val_match.group(1).replace(',', ''))
        except ValueError:
            pass
    
    interest_match = re.search(
        r'(?:total interest|dobanda totala|total\s+dobanda)[\s:]*([\d,]+\.\d+)',
        text, re.IGNORECASE
    )
    if interest_match:
        try:
            totals['total_interest'] = float(interest_match.group(1).replace(',', ''))
        except ValueError:
            pass
    
    principal_match = re.search(
        r'(?:total principal|capital total|total\s+capital)[\s:]*([\d,]+\.\d+)',
        text, re.IGNORECASE
    )
    if principal_match:
        try:
            totals['total_principal'] = float(principal_match.group(1).replace(',', ''))
        except ValueError:
            pass
    
    return totals


def parse_paypal_credit(text):
    """
    Parse PayPal Credit / UK credit card statements.
    Returns extracted fields dict or None if not a PayPal/credit card statement.
    """
    text_lower = text.lower()
    if 'paypal' not in text_lower and 'credit limit' not in text_lower:
        return None
    
    result = {}
    
    # Currency
    result['currency'] = detect_currency(text)
    
    # Account number
    acct_match = re.search(r'Account\s+No\.\s+([X\d\s]+\d{4})', text, re.IGNORECASE)
    result['account_number'] = acct_match.group(1).strip() if acct_match else None
    
    # Statement Balance (current balance) - must NOT match "Last Statement Balance"
    # Use negative lookbehind to ensure "Last" doesn't precede it
    stmt_balance_match = re.search(
        r'(?<!Last\s)(?<!Previous\s)(?:Statement Balance|Current Balance)[\s:]+[£€$]?\s*([\d,]+\.?\d*)',
        text, re.IGNORECASE
    )
    if not stmt_balance_match:
        # Try with word boundary approach
        stmt_balance_match = re.search(
            r'(?:^|\n|\r)\s*Statement Balance[\s:]+[£€$]?\s*([\d,]+\.?\d*)',
            text, re.IGNORECASE | re.MULTILINE
        )
    if stmt_balance_match:
        result['current_balance'] = float(stmt_balance_match.group(1).replace(',', ''))
    
    # Last Statement Balance (previous balance)
    last_stmt_match = re.search(
        r'(?:Last Statement Balance)[\s:]+[£€$]?\s*([\d,]+\.?\d*)',
        text, re.IGNORECASE
    )
    if last_stmt_match:
        result['last_statement_balance'] = float(last_stmt_match.group(1).replace(',', ''))
    
    # Credit Limit
    credit_limit_match = re.search(
        r'(?:Total Credit Limit|Credit Limit)[\s:]+[£€$]?\s*([\d,]+\.?\d*)',
        text, re.IGNORECASE
    )
    if credit_limit_match:
        result['credit_limit'] = float(credit_limit_match.group(1).replace(',', ''))
        result['original_balance'] = result['credit_limit']
    
    # Available Credit
    avail_match = re.search(
        r'(?:Available Credit)[\s:]+[£€$]?\s*([\d,]+\.?\d*)',
        text, re.IGNORECASE
    )
    if avail_match:
        result['available_credit'] = float(avail_match.group(1).replace(',', ''))
    
    # Interest rate (for purchases) - look for purchases row
    rate_match = re.search(
        r'(?:Purchases|Annual Interest Rate)[\s]+([\d\.]+)\s*%',
        text, re.IGNORECASE
    )
    if rate_match:
        result['interest_rate'] = float(rate_match.group(1))
    
    # Minimum Payment - look for "Minimum Payment due on DATE AMOUNT"
    min_pay_match = re.search(
        r'Minimum Payment\s+due\s+on\s+\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\s+[£€$]?\s*([\d,]+\.?\d*)',
        text, re.IGNORECASE
    )
    if min_pay_match:
        result['monthly_payment'] = float(min_pay_match.group(1).replace(',', ''))
    else:
        # Fallback: Minimum Payment £AMOUNT
        min_pay_match2 = re.search(
            r'Minimum Payment[\s:]+[£€$]?\s*([\d,]+\.?\d*)',
            text, re.IGNORECASE
        )
        if min_pay_match2:
            result['monthly_payment'] = float(min_pay_match2.group(1).replace(',', ''))
    
    # Extract promo balances (0% Purchase Promotions) - more flexible pattern
    promo_balances = []
    # Look for lines with "0%" and "Purchase Promotion" and expiry dates
    promo_lines = re.findall(
        r'0%\s*p\.a\.?\s*Purchase\s*Promotion\s+.*?£?([\d,]+\.?\d*)\s+.*?£?([\d,]+\.?\d*)\s+(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})',
        text, re.IGNORECASE | re.DOTALL
    )
    for promo in promo_lines:
        try:
            promo_balances.append({
                'included_amount': float(promo[0].replace(',', '')),
                'outstanding': float(promo[1].replace(',', '')),
                'expiry_date': parse_date(promo[2])
            })
        except ValueError:
            continue
    
    if promo_balances:
        result['promo_balances'] = promo_balances
        # Calculate earliest promo expiry
        earliest_expiry = min(promo_balances, key=lambda x: x['expiry_date'] or '9999-99-99')
        if earliest_expiry['expiry_date']:
            result['promo_end_date'] = earliest_expiry['expiry_date']
            result['promo_rate'] = 0.0
            # Build notes about promos
            notes = f"0% on {len(promo_balances)} promotional purchase(s). "
            for pb in promo_balances:
                notes += f"£{pb['outstanding']:.2f} until {pb['expiry_date']}. "
            result['notes'] = notes.strip()
    
    # Extract payment history from Account Activity
    payments = []
    # Look for "PAYMENT RECEIVED" lines with CR amounts
    payment_lines = re.findall(
        r'(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})\s+PAYMENT RECEIVED[^\d]*(?:CR)?\s*[£€$]?\s*([\d,]+\.?\d*)',
        text, re.IGNORECASE
    )
    for pay in payment_lines:
        parsed_date = parse_date(pay[0])
        if parsed_date:
            try:
                payments.append({
                    'payment_date': parsed_date,
                    'amount': float(pay[1].replace(',', ''))
                })
            except ValueError:
                continue
    
    if payments:
        result['parsed_payments'] = payments
    
    # Statement date (from Summary line)
    stmt_date_match = re.search(
        r'Summary\s+(\d{1,2}\s+[A-Za-z]+\s+\d{4})',
        text, re.IGNORECASE
    )
    if stmt_date_match:
        try:
            dt = datetime.strptime(stmt_date_match.group(1), '%d %B %Y')
            result['statement_date'] = dt.strftime('%Y-%m-%d')
        except ValueError:
            pass
    
    # Period start date
    period_match = re.search(
        r'Period[\s:]+from\s+(\d{1,2}\s+[A-Za-z]+\s+\d{4})',
        text, re.IGNORECASE
    )
    if period_match:
        try:
            dt = datetime.strptime(period_match.group(1), '%d %B %Y')
            result['start_date'] = dt.strftime('%Y-%m-%d')
        except ValueError:
            pass
    
    return result


def parse_tesco_credit(text):
    """
    Parse Tesco Bank Clubcard Credit Card statements.
    Returns extracted fields dict or None if not a Tesco statement.
    """
    text_lower = text.lower()
    if 'tesco' not in text_lower and 'clubcard' not in text_lower and 'mastercardnumber' not in text_lower:
        return None
    
    result = {}
    result['currency'] = detect_currency(text)
    
    # Card number
    card_match = re.search(r'MasterCardnumber\s+(\d+)', text, re.IGNORECASE)
    result['card_number'] = card_match.group(1) if card_match else None
    
    # Statement date
    stmt_date_match = re.search(
        r'(?:Statement\s*date|Statementdate)[\s:]*(\d{1,2}[A-Za-z]+\s*\d{4})',
        text, re.IGNORECASE
    )
    if stmt_date_match:
        try:
            date_str = stmt_date_match.group(1)
            # Handle "10June2026" or "10 June 2026" format
            date_str = re.sub(r'(\d{1,2})([A-Za-z]+)(\s*)(\d{4})', r'\1 \2 \4', date_str)
            dt = datetime.strptime(date_str, '%d %B %Y')
            result['statement_date'] = dt.strftime('%Y-%m-%d')
            result['start_date'] = dt.strftime('%Y-%m-%d')
        except ValueError:
            pass
    
    # New balance (current)
    new_balance_match = re.search(
        r'(?:New\s+balance|Newbalance)[\s:]*[£€$]?\s*([\d,]+\.?\d*)',
        text, re.IGNORECASE
    )
    if new_balance_match:
        result['current_balance'] = float(new_balance_match.group(1).replace(',', ''))
    
    # Previous balance (last statement)
    prev_balance_match = re.search(
        r'(?:Previous\s+balance|Previousbalance)[\s:]*[£€$]?\s*([\d,]+\.?\d*)',
        text, re.IGNORECASE
    )
    if prev_balance_match:
        result['last_statement_balance'] = float(prev_balance_match.group(1).replace(',', ''))
    
    # Credit limit
    credit_limit_match = re.search(
        r'(?:TotalCreditLimit|Total\s+Credit\s+Limit)[\s:]*[£€$]?\s*([\d,]+\.?\d*)',
        text, re.IGNORECASE
    )
    if credit_limit_match:
        result['credit_limit'] = float(credit_limit_match.group(1).replace(',', ''))
        result['original_balance'] = result['credit_limit']
    
    # Minimum payment
    min_pay_match = re.search(
        r'(?:Minimum\s*payment|Minimumpayment|Minimumrepayment)[\s:]*[£€$]?\s*([\d,]+\.?\d*)',
        text, re.IGNORECASE
    )
    if min_pay_match:
        result['monthly_payment'] = float(min_pay_match.group(1).replace(',', ''))
    
    # Payment due date
    due_match = re.search(
        r'(?:Payment\s*due|Paymentdue)[\s:]*\s*(\d{1,2}\s+[A-Za-z]+\s+\d{4})',
        text, re.IGNORECASE
    )
    if due_match:
        try:
            dt = datetime.strptime(due_match.group(1), '%d %B %Y')
            result['payment_due_date'] = dt.strftime('%Y-%m-%d')
        except ValueError:
            pass
    
    # Interest rate - monthly rate from "Purchases" table row
    # Note: Tesco statements show MONTHLY rate (e.g. 1.873%), need to convert to annual
    rate_match = re.search(
        r'(?:Purchases)[\s]+([\d\.]+)%',
        text, re.IGNORECASE
    )
    if rate_match:
        monthly_rate = float(rate_match.group(1))
        # Convert monthly rate to approximate annual APR (simple multiplication by 12)
        result['interest_rate'] = round(monthly_rate * 12, 2)
    
    # 0% balance transfer promo detection
    # Handles: "0%balance transferrate will expireatthetimeofyourAugust2026statement"
    promo_match = re.search(
        r'0%.*balance.*transfer.*expire.*your\s*([A-Za-z]+\s*\d{4})',
        text, re.IGNORECASE | re.DOTALL
    )
    if promo_match:
        promo_month_year = promo_match.group(1).strip()
        try:
            # Parse "August2026" or "August 2026" - insert space if needed
            promo_month_year = re.sub(r'([A-Za-z]+)(\d{4})', r'\1 \2', promo_month_year)
            dt = datetime.strptime(promo_month_year, '%B %Y')
            # End of that month
            from dateutil.relativedelta import relativedelta
            dt_end = dt + relativedelta(months=1, days=-1)
            result['promo_end_date'] = dt_end.strftime('%Y-%m-%d')
            result['promo_rate'] = 0.0
        except ValueError:
            pass
    
    # Extract 0% promotional balances from table
    promo_balances = []
    # Pattern for "0%Rates" row: "0%Rates 0.000% £0.00 £2,932.40"
    zero_rate_matches = re.findall(
        r'0%[\s\w]*(?:0\.000%|0\.0%)[\s]*[£€$]?[\d,]*\.?\d*[\s]*[£€$]?([\d,]+\.?\d*)',
        text, re.IGNORECASE
    )
    for bal in zero_rate_matches:
        try:
            promo_balances.append(float(bal.replace(',', '')))
        except ValueError:
            continue
    
    # Also look for "IntroductoryBalance Transfers" row
    intro_match = re.search(
        r'(?:IntroductoryBalance\s*Transfers|Introductory\s*Balance\s*Transfers)[\s]*[\d\.]+%[\s]*[£€$]?[\d,]*\.?\d*[\s]*[£€$]?([\d,]+\.?\d*)',
        text, re.IGNORECASE
    )
    if intro_match:
        try:
            promo_balances.append(float(intro_match.group(1).replace(',', '')))
        except ValueError:
            pass
    
    if promo_balances:
        total_promo = sum(promo_balances)
        result['promo_balances'] = promo_balances
        result['promo_total'] = total_promo
        notes = f"0% balance transfer. Promo balances: £{total_promo:.2f}"
        if result.get('promo_end_date'):
            notes += f". Expires: {result['promo_end_date']}"
        result['notes'] = notes
    
    # Extract payments from "Paymentsin" line
    payments_in_match = re.search(
        r'(?:Payments\s*in|Paymentsin)[\s:]*[£€$]?\s*([\d,]+\.?\d*)',
        text, re.IGNORECASE
    )
    if payments_in_match:
        result['payments_in_total'] = float(payments_in_match.group(1).replace(',', ''))
    
    # Extract individual payment transactions
    payments = []
    # Direct Debit Payment lines
    tx_payments = re.findall(
        r'(\d{1,2}[A-Z]{3})\s+(\d{1,2}[A-Z]{3})\s+DIRECTDEBITPAYMENT[^\d]*-?([£€$]?[\d,]+\.?\d*)',
        text, re.IGNORECASE
    )
    for tx in tx_payments:
        try:
            day_month = tx[0]  # e.g. "04JUN"
            # Parse day-month to a date (use current year as fallback)
            current_year = datetime.now().year
            dt = datetime.strptime(f"{day_month}{current_year}", "%d%b%Y")
            payments.append({
                'payment_date': dt.strftime('%Y-%m-%d'),
                'amount': float(tx[2].replace('£', '').replace('€', '').replace('$', '').replace(',', ''))
            })
        except ValueError:
            continue
    
    if payments:
        result['parsed_payments'] = payments
    
    return result


def parse_pdf_statement(filepath):
    """
    Parse a PDF loan/credit statement and extract debt information.
    Returns a dict with extracted fields, or None if parsing fails.
    """
    try:
        with pdfplumber.open(filepath) as pdf:
            full_text = ""
            for page in pdf.pages:
                text = page.extract_text()
                if text:
                    full_text += text + "\n"
        
        if not full_text.strip():
            return None
        
        # Check if this is a Tesco Bank statement first (more specific than PayPal)
        tesco_result = parse_tesco_credit(full_text)
        if tesco_result:
            # Build result from Tesco data
            result = {
                'name': f"Tesco Clubcard Credit - ****{tesco_result.get('card_number', 'XXXX')[-4:]}",
                'debt_type': 'Credit Card',
                'lender': 'Tesco Bank',
                'original_balance': tesco_result.get('original_balance', 0),
                'current_balance': tesco_result.get('current_balance', 0),
                'interest_rate': tesco_result.get('interest_rate', 0),
                'term_months': None,
                'start_date': tesco_result.get('start_date') or tesco_result.get('statement_date') or tesco_result.get('payment_due_date') or datetime.now().strftime('%Y-%m-%d'),
                'currency': tesco_result.get('currency', 'GBP'),
                'monthly_payment': tesco_result.get('monthly_payment', 0),
                'status': 'active',
                'notes': tesco_result.get('notes', ''),
                'parsed_payments': tesco_result.get('parsed_payments', []),
                'parsed_text_preview': full_text[:500] + '...' if len(full_text) > 500 else full_text
            }
            
            if 'promo_rate' in tesco_result:
                result['promo_rate'] = tesco_result['promo_rate']
            if 'promo_end_date' in tesco_result:
                result['promo_end_date'] = tesco_result['promo_end_date']
            if 'credit_limit' in tesco_result:
                result['credit_limit'] = tesco_result['credit_limit']
            
            return result
        
        # Check if this is a PayPal / Credit Card statement
        paypal_result = parse_paypal_credit(full_text)
        if paypal_result:
            # Merge PayPal results with standard extraction
            current_balance = paypal_result.get('current_balance', extract_with_patterns(full_text, 'balance'))
            original_amount = paypal_result.get('original_balance', extract_with_patterns(full_text, 'original_amount'))
            interest_rate = paypal_result.get('interest_rate', extract_with_patterns(full_text, 'interest_rate'))
            monthly_payment = paypal_result.get('monthly_payment', extract_with_patterns(full_text, 'monthly_payment'))
            start_date_str = paypal_result.get('start_date')
            currency = paypal_result.get('currency', detect_currency(full_text))
            lender = 'PayPal'  # Override for PayPal statements
            term_months = None  # Credit cards don't have fixed terms
            
            # Build result from PayPal data
            result = {
                'name': f"PayPal Credit - {paypal_result.get('account_number', 'XXXX')}",
                'debt_type': 'PayPal Credit',
                'lender': lender,
                'original_balance': original_amount or current_balance or 0,
                'current_balance': current_balance or 0,
                'interest_rate': interest_rate or 0,
                'term_months': None,
                'start_date': start_date_str or datetime.now().strftime('%Y-%m-%d'),
                'currency': currency,
                'monthly_payment': monthly_payment or 0,
                'status': 'active',
                'notes': paypal_result.get('notes', ''),
                'parsed_payments': paypal_result.get('parsed_payments', []),
                'parsed_text_preview': full_text[:500] + '...' if len(full_text) > 500 else full_text
            }
            
            if 'promo_rate' in paypal_result:
                result['promo_rate'] = paypal_result['promo_rate']
            if 'promo_end_date' in paypal_result:
                result['promo_end_date'] = paypal_result['promo_end_date']
            if 'credit_limit' in paypal_result:
                result['credit_limit'] = paypal_result['credit_limit']
            if 'available_credit' in paypal_result:
                result['available_credit'] = paypal_result['available_credit']
            
            return result
        
        currency = detect_currency(full_text)
        
        # Extract basic fields using patterns
        current_balance = extract_with_patterns(full_text, 'balance')
        original_amount = extract_with_patterns(full_text, 'original_amount')
        interest_rate = extract_with_patterns(full_text, 'interest_rate')
        monthly_payment = extract_with_patterns(full_text, 'monthly_payment')
        term_months = extract_with_patterns(full_text, 'term')
        
        if term_months and term_months < 30:
            term_months = int(term_months * 12)
        
        start_date_str = None
        for pattern in PATTERNS['start_date']:
            match = re.search(pattern, full_text, re.IGNORECASE)
            if match:
                start_date_str = parse_date(match.group(1))
                break
        
        lender = extract_lender(full_text)
        has_insurance = has_life_insurance(full_text)
        
        # Parse full schedule first (before debt type, so we know term for heuristics)
        schedule_rows = parse_full_schedule(full_text)
        totals = extract_totals_from_schedule(full_text)
        
        # Calculate current balance from schedule if available
        schedule_current_balance = None
        payments_made = 0
        promo_info = None
        
        if schedule_rows:
            schedule_current_balance, last_idx, payments_made = calculate_current_balance_from_schedule(schedule_rows)
            promo_info = extract_promo_rate_info(schedule_rows)
            
            # Use schedule row count as term if not found via patterns
            if term_months is None:
                term_months = len(schedule_rows)
            
            # Use schedule-derived current balance (more accurate than first row balance)
            if schedule_current_balance is not None:
                current_balance = schedule_current_balance
            elif current_balance is None:
                current_balance = schedule_rows[0].get('ending_balance', 0)
            
            # Extract monthly payment from most frequent capital_plus_interest in schedule
            # This is more stable than total_payment which includes varying insurance amounts
            cpi_values = [r['capital_plus_interest'] for r in schedule_rows if r.get('capital_plus_interest', 0) > 0]
            if cpi_values:
                # Round to nearest 0.01 to group similar values
                rounded_cpi = [round(v, 2) for v in cpi_values]
                counter = Counter(rounded_cpi)
                most_common_cpi = counter.most_common(1)[0][0]
                if monthly_payment is None or abs(monthly_payment - most_common_cpi) > 50:
                    monthly_payment = most_common_cpi
            
            # Extract interest rate from schedule if not found via DAE
            if interest_rate is None:
                rates = [r['interest_rate_pct'] for r in schedule_rows if r.get('interest_rate_pct', 0) > 0]
                if rates:
                    counter = Counter(rates)
                    interest_rate = counter.most_common(1)[0][0]
        
        # Detect debt type with heuristics (now that schedule is parsed and we know term)
        debt_type = detect_debt_type(full_text, term_months, original_amount, has_insurance)
        
        # Fallbacks for original amount
        if original_amount is None:
            avansat_match = re.search(
                r'(?:Avansat|avansat)[\s:]+([\d,]+\.\d+)',
                full_text, re.IGNORECASE
            )
            if avansat_match:
                try:
                    original_amount = float(avansat_match.group(1).replace(',', ''))
                except ValueError:
                    pass
        
        if current_balance is None and original_amount is not None:
            current_balance = original_amount
        if original_amount is None and current_balance is not None:
            original_amount = current_balance
        
        # Build notes with promo rate info
        notes = ''
        if promo_info and promo_info['promo_rate'] is not None:
            notes = f"Promo rate: {promo_info['promo_rate']}% for first {promo_info['promo_months']} months, then {promo_info['standard_rate']}%"
        
        result = {
            'name': f"{debt_type} - {lender or 'Unknown'}",
            'debt_type': debt_type,
            'lender': lender or 'Unknown',
            'original_balance': original_amount or current_balance or 0,
            'current_balance': current_balance or original_amount or 0,
            'interest_rate': interest_rate or 0,
            'term_months': int(term_months) if term_months else None,
            'start_date': start_date_str or datetime.now().strftime('%Y-%m-%d'),
            'currency': currency,
            'monthly_payment': monthly_payment or 0,
            'status': 'active',
            'notes': notes,
            'parsed_text_preview': full_text[:500] + '...' if len(full_text) > 500 else full_text
        }
        
        if totals:
            result['schedule_totals'] = totals
        
        if schedule_rows:
            result['schedule_rows'] = schedule_rows
            result['payments_made_count'] = payments_made
        
        if promo_info:
            result['promo_info'] = promo_info
        
        return result
        
    except Exception as e:
        import traceback
        return {'error': str(e), 'traceback': traceback.format_exc()}


def parse_excel_statement(filepath):
    """Basic Excel parser - could be extended with openpyxl."""
    try:
        import openpyxl
        wb = openpyxl.load_workbook(filepath)
        sheet = wb.active
        
        headers = []
        data = {}
        for row in sheet.iter_rows(min_row=1, max_row=10, values_only=True):
            if row and any(cell for cell in row if cell):
                if not headers:
                    headers = [str(cell).strip().lower() if cell else '' for cell in row]
                else:
                    for i, cell in enumerate(row):
                        if i < len(headers) and cell is not None:
                            data[headers[i]] = cell
        
        result = {
            'name': 'Imported Debt',
            'debt_type': 'Personal Loan',
            'lender': 'Unknown',
            'original_balance': 0,
            'current_balance': 0,
            'interest_rate': 0,
            'term_months': None,
            'start_date': datetime.now().strftime('%Y-%m-%d'),
            'currency': 'GBP',
            'monthly_payment': 0,
            'status': 'active',
            'notes': ''
        }
        
        for key, val in data.items():
            if 'balance' in key and 'current' in key:
                result['current_balance'] = float(val) if val else 0
            elif 'balance' in key and 'original' in key:
                result['original_balance'] = float(val) if val else 0
            elif 'rate' in key or 'apr' in key or 'interest' in key:
                result['interest_rate'] = float(val) if val else 0
            elif 'payment' in key or 'monthly' in key:
                result['monthly_payment'] = float(val) if val else 0
            elif 'term' in key or 'duration' in key:
                result['term_months'] = int(val) if val else None
            elif 'lender' in key or 'provider' in key or 'bank' in key:
                result['lender'] = str(val)
        
        if result['original_balance'] == 0 and result['current_balance'] > 0:
            result['original_balance'] = result['current_balance']
        
        return result
        
    except ImportError:
        return {'error': 'openpyxl not installed. Please install with: pip install openpyxl'}
    except Exception as e:
        return {'error': str(e)}


if __name__ == '__main__':
    import sys
    if len(sys.argv) > 1:
        filepath = sys.argv[1]
        result = parse_pdf_statement(filepath)
        import json
        print(json.dumps(result, indent=2, default=str))
