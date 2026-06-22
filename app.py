from flask import Flask, render_template, request, jsonify, send_from_directory
from werkzeug.utils import secure_filename
import os
import json
from datetime import datetime, date, timedelta
from dateutil.relativedelta import relativedelta
import math

from database import init_db, Debt, Payment, Expense, Reminder, get_connection
from currency import get_exchange_rate, convert_amount, get_all_rates_for_base
from amortization import calculate_amortization, get_payoff_projection, get_balance_over_time, get_interest_vs_principal_data
from pdf_parser import parse_pdf_statement, parse_excel_statement, parse_date

app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'uploads')
app.config['SCHEDULE_FOLDER'] = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'schedules')
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024

ALLOWED_EXTENSIONS = {'pdf', 'xlsx', 'xls', 'csv'}

os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
os.makedirs(app.config['SCHEDULE_FOLDER'], exist_ok=True)

init_db()

# ============== HELPER FUNCTIONS ==============

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def convert_debt_to_display(debt, display_currency):
    rate = get_exchange_rate(debt['currency'], display_currency)
    converted = dict(debt)
    converted['original_balance_display'] = round(debt['original_balance'] * rate, 2)
    converted['current_balance_display'] = round(debt['current_balance'] * rate, 2)
    converted['monthly_payment_display'] = round((debt['monthly_payment'] or 0) * rate, 2)
    converted['display_currency'] = display_currency
    converted['exchange_rate'] = rate
    return converted

def get_total_debt_summary(display_currency='EUR'):
    debts = Debt.get_all()
    total_original = 0
    total_current = 0
    total_monthly = 0
    total_interest_weighted = 0
    
    for d in debts:
        if d['status'] == 'active':
            rate = get_exchange_rate(d['currency'], display_currency)
            total_original += d['original_balance'] * rate
            total_current += d['current_balance'] * rate
            total_monthly += (d['monthly_payment'] or 0) * rate
            if d['current_balance'] > 0:
                total_interest_weighted += d['interest_rate'] * d['current_balance'] * rate
    
    avg_rate = (total_interest_weighted / total_current) if total_current > 0 else 0
    
    return {
        'total_original': round(total_original, 2),
        'total_current': round(total_current, 2),
        'total_monthly': round(total_monthly, 2),
        'avg_interest_rate': round(avg_rate, 2),
        'debt_count': len(debts),
        'active_count': sum(1 for d in debts if d['status'] == 'active'),
        'display_currency': display_currency
    }

def schedule_file_path(debt_id):
    return os.path.join(app.config['SCHEDULE_FOLDER'], f'schedule_{debt_id}.json')

def save_schedule(debt_id, schedule_rows):
    with open(schedule_file_path(debt_id), 'w', encoding='utf-8') as f:
        json.dump(schedule_rows, f, ensure_ascii=False, indent=2)

def load_schedule(debt_id):
    fp = schedule_file_path(debt_id)
    if os.path.exists(fp):
        with open(fp, 'r', encoding='utf-8') as f:
            return json.load(f)
    return None

def delete_schedule(debt_id):
    fp = schedule_file_path(debt_id)
    if os.path.exists(fp):
        os.remove(fp)

def create_payments_from_schedule(debt_id, schedule_rows, currency):
    today = date.today()
    created = 0
    for row in schedule_rows:
        pd = parse_date(row['payment_date'])
        if not pd:
            continue
        rd = datetime.strptime(pd, '%Y-%m-%d').date()
        if rd > today:
            continue
        total = row.get('total_payment', 0)
        principal = row.get('principal', 0)
        interest = row.get('interest_amount', 0)
        if total <= 0 and principal > 0:
            total = principal + interest
        Payment.create(debt_id, pd, total, principal, interest, row.get('ending_balance', 0), currency)
        created += 1
    return created

def generate_promo_alerts():
    """Generate reminder alerts for promos ending within 90 days."""
    today = date.today()
    debts = Debt.get_all()
    alerts = []
    
    for d in debts:
        if d['promo_end_date'] and d['promo_rate'] is not None and d['promo_rate'] < 1:
            promo_end = datetime.strptime(d['promo_end_date'], '%Y-%m-%d').date()
            days_until = (promo_end - today).days
            
            if days_until <= 90 and days_until >= 0:
                severity = 'danger' if days_until <= 14 else 'warning' if days_until <= 30 else 'info'
                alerts.append({
                    'debt_id': d['id'],
                    'type': 'promo_expiring',
                    'severity': severity,
                    'message': f"0% promo on {d['name']} ends in {days_until} days ({d['promo_end_date']}). Standard rate {d['interest_rate']}% will apply.",
                    'due_date': d['promo_end_date'],
                    'days_until': days_until
                })
    
    return alerts

def get_upcoming_payments(days=90):
    """Generate upcoming payment schedule for the next N days."""
    today = date.today()
    end_date = today + timedelta(days=days)
    debts = Debt.get_all()
    upcoming = []
    
    for d in debts:
        if d['status'] != 'active' or d['monthly_payment'] is None or d['monthly_payment'] <= 0:
            continue
        
        # Determine payment frequency and start point
        start = datetime.strptime(d.get('start_date', today.isoformat()), '%Y-%m-%d').date()
        payments = Payment.get_by_debt(d['id'])
        
        # Find the next payment date
        if payments:
            last_payment = datetime.strptime(payments[-1]['payment_date'], '%Y-%m-%d').date()
            next_date = last_payment + relativedelta(months=1)
        else:
            next_date = start + relativedelta(months=1)
        
        # Generate monthly payments up to end_date
        while next_date <= end_date and next_date <= today + timedelta(days=days):
            if next_date >= today:
                upcoming.append({
                    'date': next_date.isoformat(),
                    'debt_id': d['id'],
                    'debt_name': d['name'],
                    'debt_type': d['debt_type'],
                    'amount': d['monthly_payment'],
                    'currency': d['currency'],
                    'days_until': (next_date - today).days
                })
            next_date += relativedelta(months=1)
    
    # Also add expenses
    expenses = Expense.get_all()
    for e in expenses:
        if e['status'] == 'upcoming' and e['due_date']:
            ed = datetime.strptime(e['due_date'], '%Y-%m-%d').date()
            if today <= ed <= end_date:
                upcoming.append({
                    'date': ed.isoformat(),
                    'expense_id': e['id'],
                    'debt_name': e['name'],
                    'debt_type': 'Expense: ' + e['category'],
                    'amount': e['amount'],
                    'currency': e['currency'],
                    'days_until': (ed - today).days
                })
    
    upcoming.sort(key=lambda x: x['date'])
    return upcoming

def get_cashflow(start_date, end_date, interval='daily'):
    """Generate cashflow data for a given period."""
    s = datetime.strptime(start_date, '%Y-%m-%d').date()
    e = datetime.strptime(end_date, '%Y-%m-%d').date()
    debts = Debt.get_all()
    expenses = Expense.get_all()
    
    if interval == 'daily':
        labels = []
        outflows = []
        current = s
        while current <= e:
            labels.append(current.strftime('%d %b'))
            day_out = 0
            for d in debts:
                if d['status'] != 'active' or d['monthly_payment'] is None:
                    continue
                # Check if payment falls on this day (monthly, same day as start_date)
                start_day = datetime.strptime(d.get('start_date', s.isoformat()), '%Y-%m-%d').date().day
                if current.day == start_day and current >= s:
                    rate = get_exchange_rate(d['currency'], 'EUR')
                    day_out += d['monthly_payment'] * rate
            for ex in expenses:
                if ex['status'] == 'upcoming' and ex['due_date']:
                    ed = datetime.strptime(ex['due_date'], '%Y-%m-%d').date()
                    if ed == current:
                        rate = get_exchange_rate(ex['currency'], 'EUR')
                        day_out += ex['amount'] * rate
            outflows.append(round(day_out, 2))
            current += timedelta(days=1)
        return {'labels': labels, 'outflows': outflows}
    
    elif interval == 'weekly':
        labels = []
        outflows = []
        current = s
        week = 1
        while current <= e:
            week_end = min(current + timedelta(days=6), e)
            labels.append(f"W{week}")
            week_out = 0
            for d in debts:
                if d['status'] != 'active' or d['monthly_payment'] is None:
                    continue
                start_day = datetime.strptime(d.get('start_date', s.isoformat()), '%Y-%m-%d').date().day
                cd = current
                while cd <= week_end:
                    if cd.day == start_day and cd >= s:
                        rate = get_exchange_rate(d['currency'], 'EUR')
                        week_out += d['monthly_payment'] * rate
                    cd += timedelta(days=1)
            for ex in expenses:
                if ex['status'] == 'upcoming' and ex['due_date']:
                    ed = datetime.strptime(ex['due_date'], '%Y-%m-%d').date()
                    if current <= ed <= week_end:
                        rate = get_exchange_rate(ex['currency'], 'EUR')
                        week_out += ex['amount'] * rate
            outflows.append(round(week_out, 2))
            current = week_end + timedelta(days=1)
            week += 1
        return {'labels': labels, 'outflows': outflows}
    
    else:  # monthly
        labels = []
        outflows = []
        current = s
        while current <= e:
            labels.append(current.strftime('%b %Y'))
            month_end = min(current + relativedelta(months=1, days=-1), e)
            month_out = 0
            for d in debts:
                if d['status'] != 'active' or d['monthly_payment'] is None:
                    continue
                rate = get_exchange_rate(d['currency'], 'EUR')
                month_out += d['monthly_payment'] * rate
            for ex in expenses:
                if ex['status'] == 'upcoming' and ex['due_date']:
                    ed = datetime.strptime(ex['due_date'], '%Y-%m-%d').date()
                    if current <= ed <= month_end:
                        rate = get_exchange_rate(ex['currency'], 'EUR')
                        month_out += ex['amount'] * rate
            outflows.append(round(month_out, 2))
            current += relativedelta(months=1)
        return {'labels': labels, 'outflows': outflows}

def get_payoff_suggestions():
    """Generate suggestions for reducing monthly payments and tackling debts."""
    suggestions = []
    debts = Debt.get_all()
    
    # Suggestion 1: Highest interest rate first (avalanche method)
    high_rate = sorted([d for d in debts if d['status'] == 'active' and d['current_balance'] > 0], 
                       key=lambda x: x['interest_rate'], reverse=True)
    if high_rate:
        d = high_rate[0]
        suggestions.append({
            'priority': 1,
            'type': 'highest_interest',
            'title': f"Pay off {d['name']} first",
            'message': f"This has the highest interest rate at {d['interest_rate']}%. Paying extra here saves the most money. Currently costing you £{d['current_balance'] * d['interest_rate'] / 100 / 12:.2f} per month in interest alone.",
            'debt_id': d['id']
        })
    
    # Suggestion 2: Smallest balance first (snowball method)
    small = sorted([d for d in debts if d['status'] == 'active' and d['current_balance'] > 0], 
                   key=lambda x: x['current_balance'])
    if small:
        d = small[0]
        suggestions.append({
            'priority': 2,
            'type': 'smallest_balance',
            'title': f"Quick win: Clear {d['name']}",
            'message': f"At only £{d['current_balance']:.2f}, this is the smallest balance. Clearing it frees up £{d['monthly_payment'] or 0:.2f}/month and gives you momentum.",
            'debt_id': d['id']
        })
    
    # Suggestion 3: Promo expiring soon - pay before standard rate hits
    for d in debts:
        if d['promo_end_date'] and d['promo_rate'] is not None and d['promo_rate'] < 1:
            days_left = (datetime.strptime(d['promo_end_date'], '%Y-%m-%d').date() - date.today()).days
            if 0 <= days_left <= 60:
                suggestions.append({
                    'priority': 1,
                    'type': 'promo_expiring',
                    'title': f"Urgent: Pay off {d['name']} before promo ends",
                    'message': f"0% promo ends in {days_left} days. At £{d['current_balance']:.2f}, standard rate of {d['interest_rate']}% will cost £{d['current_balance'] * d['interest_rate'] / 100 / 12:.2f}/month in interest. Try to pay this down before {d['promo_end_date']}.",
                    'debt_id': d['id']
                })
    
    # Suggestion 4: Credit card with high utilization
    for d in debts:
        if d['debt_type'] in ('Credit Card', 'PayPal Credit') and d['original_balance'] > 0:
            utilization = (d['original_balance'] - d['current_balance']) / d['original_balance'] * 100 if d['original_balance'] > 0 else 0
            if utilization > 80:
                suggestions.append({
                    'priority': 3,
                    'type': 'high_utilization',
                    'title': f"Reduce {d['name']} utilization",
                    'message': f"Using {utilization:.0f}% of your £{d['original_balance']:.0f} limit. High utilization can hurt your credit score. Try to get below 30%.",
                    'debt_id': d['id']
                })
    
    # Suggestion 5: Consolidate if multiple high-rate cards
    high_rate_cards = [d for d in debts if d['status'] == 'active' and d['interest_rate'] > 15]
    if len(high_rate_cards) >= 2:
        total = sum(d['current_balance'] for d in high_rate_cards)
        suggestions.append({
            'priority': 3,
            'type': 'consolidation',
            'title': "Consider a balance transfer or consolidation loan",
            'message': f"You have {len(high_rate_cards)} debts with rates over 15%, totalling £{total:.2f}. A 0% balance transfer card or a lower-rate personal loan could save significant interest.",
            'debt_id': None
        })
    
    suggestions.sort(key=lambda x: x['priority'])
    return suggestions

# ============== ROUTES ==============

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/api/debts', methods=['GET'])
def get_debts():
    display_currency = request.args.get('display_currency', 'EUR').upper()
    debts = Debt.get_all()
    converted = [convert_debt_to_display(d, display_currency) for d in debts]
    return jsonify({'debts': converted, 'summary': get_total_debt_summary(display_currency)})

@app.route('/api/debts', methods=['POST'])
def create_debt():
    data = request.get_json()
    required = ['name', 'debt_type', 'original_balance', 'current_balance', 'interest_rate', 'currency']
    for field in required:
        if field not in data:
            return jsonify({'error': f'Missing required field: {field}'}), 400
    
    debt_id = Debt.create(
        name=data['name'],
        debt_type=data['debt_type'],
        lender=data.get('lender', ''),
        original_balance=float(data['original_balance']),
        current_balance=float(data['current_balance']),
        interest_rate=float(data['interest_rate']),
        term_months=int(data['term_months']) if data.get('term_months') else None,
        start_date=data.get('start_date', date.today().isoformat()),
        currency=data['currency'].upper(),
        monthly_payment=float(data['monthly_payment']) if data.get('monthly_payment') else None,
        status=data.get('status', 'active'),
        notes=data.get('notes', ''),
        promo_rate=float(data['promo_rate']) if data.get('promo_rate') else None,
        promo_end_date=data.get('promo_end_date') or None
    )
    return jsonify({'id': debt_id, 'message': 'Debt created successfully'}), 201

@app.route('/api/debts/<int:debt_id>', methods=['GET'])
def get_debt(debt_id):
    display_currency = request.args.get('display_currency', 'EUR').upper()
    debt = Debt.get_by_id(debt_id)
    if not debt:
        return jsonify({'error': 'Debt not found'}), 404
    
    payments = Payment.get_by_debt(debt_id)
    converted = convert_debt_to_display(debt, display_currency)
    
    saved_schedule = load_schedule(debt_id)
    
    if saved_schedule:
        amortization_schedule = []
        for row in saved_schedule:
            pd = parse_date(row['payment_date'])
            amortization_schedule.append({
                'month': row['row_num'],
                'payment_date': pd or row['payment_date'],
                'payment': row.get('total_payment', 0),
                'capital_plus_interest': row.get('capital_plus_interest', 0),
                'principal': row.get('principal', 0),
                'interest': row.get('interest_amount', 0),
                'interest_rate': row.get('interest_rate_pct', 0),
                'insurance': row.get('insurance', 0),
                'commission': row.get('commission', 0),
                'remaining_balance': row.get('ending_balance', 0),
                'format': row.get('format', 'unknown')
            })
        
        balance_history = []
        for p in payments:
            balance_history.append({
                'date': p['payment_date'],
                'balance': p['remaining_balance'],
                'type': 'payment',
                'principal_paid': p['principal_paid'],
                'interest_paid': p['interest_paid']
            })
        
        if balance_history and saved_schedule:
            last_date = datetime.strptime(balance_history[-1]['date'], '%Y-%m-%d').date() if balance_history else date.today()
            for row in saved_schedule:
                pd = parse_date(row['payment_date'])
                if pd:
                    rd = datetime.strptime(pd, '%Y-%m-%d').date()
                    if rd > date.today() and row.get('ending_balance', 0) < (balance_history[-1]['balance'] if balance_history else 0):
                        balance_history.append({
                            'date': pd,
                            'balance': row['ending_balance'],
                            'type': 'projected'
                        })
    else:
        amortization_schedule = calculate_amortization(
            debt['current_balance'], debt['interest_rate'],
            debt['term_months'] or 360, debt.get('start_date', date.today().isoformat()), debt['monthly_payment']
        )
        balance_history = get_balance_over_time(debt, payments)
    
    interest_principal = get_interest_vs_principal_data(debt, payments)
    projection = get_payoff_projection(debt, 0)
    
    # Generate promo alerts for this specific debt
    alerts = []
    if debt['promo_end_date'] and debt['promo_rate'] is not None and debt['promo_rate'] < 1:
        promo_end = datetime.strptime(debt['promo_end_date'], '%Y-%m-%d').date()
        days_until = (promo_end - date.today()).days
        if 0 <= days_until <= 90:
            alerts.append({
                'severity': 'danger' if days_until <= 14 else 'warning' if days_until <= 30 else 'info',
                'message': f"0% promo ends in {days_until} days ({debt['promo_end_date']}). Standard rate {debt['interest_rate']}% will apply.",
                'days_until': days_until
            })
    
    return jsonify({
        'debt': converted, 'payments': payments,
        'amortization_schedule': amortization_schedule,
        'balance_history': balance_history,
        'interest_principal': interest_principal,
        'projection': projection,
        'has_schedule': saved_schedule is not None,
        'alerts': alerts
    })

@app.route('/api/debts/<int:debt_id>', methods=['PUT'])
def update_debt(debt_id):
    data = request.get_json()
    if not Debt.get_by_id(debt_id):
        return jsonify({'error': 'Debt not found'}), 404
    
    allowed = ['name', 'debt_type', 'lender', 'original_balance', 'current_balance',
               'interest_rate', 'term_months', 'start_date', 'currency', 'monthly_payment', 
               'status', 'notes', 'promo_rate', 'promo_end_date']
    updates = {k: v for k, v in data.items() if k in allowed}
    
    for f in ['original_balance', 'current_balance', 'interest_rate', 'monthly_payment', 'promo_rate']:
        if f in updates and updates[f] is not None:
            updates[f] = float(updates[f])
    if 'term_months' in updates and updates['term_months']:
        updates['term_months'] = int(updates['term_months'])
    if 'currency' in updates:
        updates['currency'] = updates['currency'].upper()
    
    Debt.update(debt_id, **updates)
    return jsonify({'message': 'Debt updated successfully'})

@app.route('/api/debts/<int:debt_id>', methods=['DELETE'])
def delete_debt(debt_id):
    if not Debt.get_by_id(debt_id):
        return jsonify({'error': 'Debt not found'}), 404
    Debt.delete(debt_id)
    delete_schedule(debt_id)
    return jsonify({'message': 'Debt deleted successfully'})

@app.route('/api/debts/<int:debt_id>/payments', methods=['POST'])
def add_payment(debt_id):
    debt = Debt.get_by_id(debt_id)
    if not debt:
        return jsonify({'error': 'Debt not found'}), 404
    
    data = request.get_json()
    amount = float(data['amount'])
    payment_date = data.get('payment_date', date.today().isoformat())
    
    monthly_rate = debt['interest_rate'] / 100 / 12
    interest = debt['current_balance'] * monthly_rate
    principal = amount - interest
    if principal < 0:
        principal = 0
        interest = amount
    new_balance = max(0, debt['current_balance'] - principal)
    
    Payment.create(debt_id, payment_date, amount, principal, interest, new_balance, debt['currency'])
    Debt.update(debt_id, current_balance=new_balance)
    
    return jsonify({'message': 'Payment recorded', 'new_balance': round(new_balance, 2)})

@app.route('/api/debts/<int:debt_id>/payments/<int:payment_id>', methods=['DELETE'])
def delete_payment(debt_id, payment_id):
    Payment.delete(payment_id)
    payments = Payment.get_by_debt(debt_id)
    if payments:
        Debt.update(debt_id, current_balance=payments[-1]['remaining_balance'])
    return jsonify({'message': 'Payment deleted'})

# ============== EXPENSES ==============

@app.route('/api/expenses', methods=['GET'])
def get_expenses():
    display_currency = request.args.get('display_currency', 'EUR').upper()
    expenses = Expense.get_all()
    for e in expenses:
        e['amount_display'] = round(e['amount'] * get_exchange_rate(e['currency'], display_currency), 2)
    return jsonify({'expenses': expenses})

@app.route('/api/expenses', methods=['POST'])
def create_expense():
    data = request.get_json()
    expense_id = Expense.create(
        name=data['name'],
        category=data['category'],
        amount=float(data['amount']),
        currency=data['currency'].upper(),
        due_date=data.get('due_date'),
        status=data.get('status', 'upcoming'),
        notes=data.get('notes', '')
    )
    return jsonify({'id': expense_id, 'message': 'Expense created'}), 201

@app.route('/api/expenses/<int:expense_id>', methods=['PUT'])
def update_expense(expense_id):
    data = request.get_json()
    if not Expense.get_by_id(expense_id):
        return jsonify({'error': 'Not found'}), 404
    allowed = ['name', 'category', 'amount', 'currency', 'due_date', 'status', 'notes']
    updates = {k: v for k, v in data.items() if k in allowed}
    if 'amount' in updates:
        updates['amount'] = float(updates['amount'])
    if 'currency' in updates:
        updates['currency'] = updates['currency'].upper()
    Expense.update(expense_id, **updates)
    return jsonify({'message': 'Expense updated'})

@app.route('/api/expenses/<int:expense_id>', methods=['DELETE'])
def delete_expense(expense_id):
    if not Expense.get_by_id(expense_id):
        return jsonify({'error': 'Not found'}), 404
    Expense.delete(expense_id)
    return jsonify({'message': 'Expense deleted'})

# ============== UPCOMING PAYMENTS ==============

@app.route('/api/upcoming', methods=['GET'])
def get_upcoming():
    display_currency = request.args.get('display_currency', 'EUR').upper()
    days = int(request.args.get('days', 90))
    upcoming = get_upcoming_payments(days)
    
    for u in upcoming:
        u['amount_display'] = round(u['amount'] * get_exchange_rate(u['currency'], display_currency), 2)
    
    total_out = sum(u['amount'] * get_exchange_rate(u['currency'], display_currency) for u in upcoming)
    
    return jsonify({
        'upcoming': upcoming,
        'total_outgoing': round(total_out, 2),
        'display_currency': display_currency,
        'days': days
    })

# ============== ALERTS ==============

@app.route('/api/alerts', methods=['GET'])
def get_alerts():
    alerts = generate_promo_alerts()
    suggestions = get_payoff_suggestions()
    return jsonify({'alerts': alerts, 'suggestions': suggestions})

# ============== CASHFLOW ==============

@app.route('/api/cashflow', methods=['GET'])
def get_cashflow():
    start = request.args.get('start', date.today().isoformat())
    end = request.args.get('end', (date.today() + timedelta(days=30)).isoformat())
    interval = request.args.get('interval', 'daily')  # daily, weekly, monthly
    
    data = get_cashflow(start, end, interval)
    total = sum(data['outflows'])
    
    return jsonify({
        'labels': data['labels'],
        'outflows': data['outflows'],
        'total': round(total, 2),
        'display_currency': 'EUR',
        'start': start,
        'end': end,
        'interval': interval
    })

# ============== SUGGESTIONS ==============

@app.route('/api/suggestions', methods=['GET'])
def get_suggestions():
    suggestions = get_payoff_suggestions()
    return jsonify({'suggestions': suggestions})

# ============== UPLOAD ==============

@app.route('/api/upload', methods=['POST'])
def upload_statement():
    try:
        if 'file' not in request.files:
            return jsonify({'error': 'No file provided'}), 400
        
        file = request.files['file']
        if file.filename == '':
            return jsonify({'error': 'Empty filename'}), 400
        
        if file and allowed_file(file.filename):
            filename = secure_filename(file.filename)
            filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(filepath)
            
            ext = filename.rsplit('.', 1)[1].lower()
            
            if ext == 'pdf':
                result = parse_pdf_statement(filepath)
            elif ext in ('xlsx', 'xls', 'csv'):
                result = parse_excel_statement(filepath)
            else:
                return jsonify({'error': 'Unsupported file type'}), 400
            
            if result and 'error' not in result:
                # Build debt fields
                debt_fields = {
                    'name': result.get('name', 'Imported Debt'),
                    'debt_type': result.get('debt_type', 'Personal Loan'),
                    'lender': result.get('lender', 'Unknown'),
                    'original_balance': float(result.get('original_balance', 0) or 0),
                    'current_balance': float(result.get('current_balance', 0) or 0),
                    'interest_rate': float(result.get('interest_rate', 0) or 0),
                    'term_months': int(result['term_months']) if result.get('term_months') else None,
                    'start_date': result.get('start_date') or datetime.now().strftime('%Y-%m-%d'),
                    'currency': result.get('currency', 'GBP').upper(),
                    'monthly_payment': float(result.get('monthly_payment', 0) or 0) if result.get('monthly_payment') else None,
                    'status': result.get('status', 'active'),
                    'notes': result.get('notes', '')
                }
                
                promo_info = result.get('promo_info')
                if promo_info and promo_info['promo_rate'] is not None:
                    debt_fields['promo_rate'] = promo_info['promo_rate']
                    start = datetime.strptime(debt_fields['start_date'], '%Y-%m-%d')
                    debt_fields['promo_end_date'] = (start + relativedelta(months=int(promo_info['promo_months']))).strftime('%Y-%m-%d')
                
                if 'promo_rate' in result and result['promo_rate'] is not None:
                    debt_fields['promo_rate'] = result['promo_rate']
                if 'promo_end_date' in result and result['promo_end_date']:
                    debt_fields['promo_end_date'] = result['promo_end_date']
                
                debt_id = Debt.create(**debt_fields)
                result['debt_id'] = debt_id
                result['auto_created'] = True
                
                # Auto-create payments from schedule
                schedule_rows = result.get('schedule_rows')
                if schedule_rows:
                    created = create_payments_from_schedule(debt_id, schedule_rows, debt_fields['currency'])
                    result['payments_auto_created'] = created
                    save_schedule(debt_id, schedule_rows)
                
                # Auto-create payments from parsed credit card payments
                parsed_payments = result.get('parsed_payments')
                if parsed_payments:
                    sorted_payments = sorted(parsed_payments, key=lambda x: x['payment_date'])
                    last_balance = result.get('last_statement_balance') or debt_fields['current_balance']
                    running_balance = last_balance
                    
                    for p in sorted_payments:
                        running_balance -= p['amount']
                        Payment.create(debt_id, p['payment_date'], p['amount'], p['amount'], 0, max(0, running_balance), debt_fields['currency'])
                    
                    new_balance = max(0, running_balance)
                    Debt.update(debt_id, current_balance=new_balance)
                    result['current_balance'] = new_balance
                    result['payments_auto_created'] = len(parsed_payments)
            
            return jsonify(result)
        
        return jsonify({'error': 'Invalid file type'}), 400
    except Exception as e:
        import traceback
        return jsonify({'error': str(e), 'traceback': traceback.format_exc()}), 500

# ============== CURRENCY ==============

@app.route('/api/currency/rates', methods=['GET'])
def get_currency_rates():
    base = request.args.get('base', 'EUR').upper()
    rates = get_all_rates_for_base(base)
    return jsonify({'base': base, 'rates': rates})

@app.route('/api/currency/convert', methods=['GET'])
def convert_currency():
    amount = float(request.args.get('amount', 0))
    from_c = request.args.get('from', 'EUR').upper()
    to_c = request.args.get('to', 'GBP').upper()
    converted = convert_amount(amount, from_c, to_c)
    return jsonify({'amount': amount, 'from': from_c, 'to': to_c, 'result': round(converted, 2)})

@app.route('/api/summary', methods=['GET'])
def get_summary():
    display_currency = request.args.get('display_currency', 'EUR').upper()
    return jsonify(get_total_debt_summary(display_currency))

@app.route('/api/sample-data', methods=['POST'])
def load_sample_data():
    samples = [
        {'name': 'UK Mortgage - Halifax', 'debt_type': 'Mortgage', 'lender': 'Halifax', 'original_balance': 250000, 'current_balance': 198500, 'interest_rate': 4.85, 'term_months': 300, 'start_date': '2020-03-15', 'currency': 'GBP', 'monthly_payment': 1425.50, 'status': 'active', 'notes': ''},
        {'name': 'Credit Card - Revolut', 'debt_type': 'Credit Card', 'lender': 'Revolut', 'original_balance': 8500, 'current_balance': 6200, 'interest_rate': 19.9, 'term_months': None, 'start_date': '2024-01-10', 'currency': 'GBP', 'monthly_payment': 250, 'status': 'active', 'notes': ''},
        {'name': 'Personal Loan - BCR', 'debt_type': 'Personal Loan', 'lender': 'Banca Comerciala Romana', 'original_balance': 150000, 'current_balance': 98500, 'interest_rate': 8.5, 'term_months': 60, 'start_date': '2023-06-01', 'currency': 'RON', 'monthly_payment': 3150, 'status': 'active', 'notes': ''},
        {'name': 'Car Loan - BNP Paribas', 'debt_type': 'Auto Loan', 'lender': 'BNP Paribas', 'original_balance': 35000, 'current_balance': 22400, 'interest_rate': 5.9, 'term_months': 48, 'start_date': '2024-09-20', 'currency': 'EUR', 'monthly_payment': 685, 'status': 'active', 'notes': ''},
        {'name': 'PayPal Credit', 'debt_type': 'PayPal Credit', 'lender': 'PayPal', 'original_balance': 3200, 'current_balance': 1850, 'interest_rate': 23.9, 'term_months': None, 'start_date': '2025-01-05', 'currency': 'EUR', 'monthly_payment': 150, 'status': 'active', 'notes': ''}
    ]
    
    created_ids = []
    for s in samples:
        debt_id = Debt.create(**s)
        created_ids.append(debt_id)
    
    # Add a sample expense
    Expense.create('Wedding Dress', 'Wedding', 1500, 'GBP', '2027-06-15', 'upcoming', 'Wedding dress for wife')
    Expense.create('Wedding Suit', 'Wedding', 400, 'GBP', '2027-06-15', 'upcoming', 'Groom suit')
    Expense.create('Wedding Venue Deposit', 'Wedding', 5000, 'GBP', '2027-03-01', 'upcoming', 'Venue booking deposit')
    
    return jsonify({'message': f'Created {len(created_ids)} sample debts and 3 expenses', 'ids': created_ids})

# ============== STATIC ==============

@app.route('/static/<path:filename>')
def serve_static(filename):
    return send_from_directory('static', filename)

# ============== MAIN ==============

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=os.environ.get('FLASK_DEBUG', 'False') == 'True')
