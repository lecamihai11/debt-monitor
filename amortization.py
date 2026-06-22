import math
from datetime import datetime, date
from dateutil.relativedelta import relativedelta

def calculate_amortization(balance, annual_rate, term_months, start_date, monthly_payment=None):
    """
    Calculate full amortization schedule.
    Returns list of dicts with month, payment_date, payment, principal, interest, remaining_balance.
    """
    if balance <= 0 or term_months <= 0:
        return []
    
    monthly_rate = annual_rate / 100 / 12
    
    # Calculate required monthly payment if not provided
    if monthly_payment is None or monthly_payment <= 0:
        if monthly_rate > 0:
            monthly_payment = balance * (monthly_rate * (1 + monthly_rate) ** term_months) / \
                             ((1 + monthly_rate) ** term_months - 1)
        else:
            monthly_payment = balance / term_months
    else:
        monthly_payment = float(monthly_payment)
    
    schedule = []
    remaining = balance
    
    try:
        start = datetime.strptime(start_date, '%Y-%m-%d').date()
    except (ValueError, TypeError):
        start = date.today()
    
    for month in range(1, term_months + 1):
        if remaining <= 0:
            break
            
        interest = remaining * monthly_rate
        principal = monthly_payment - interest
        
        if principal <= 0:
            # Minimum payment doesn't cover interest - warn but continue
            principal = 0.01
            monthly_payment = interest + principal
        
        if principal > remaining:
            principal = remaining
            monthly_payment = principal + interest
        
        remaining -= principal
        if remaining < 0:
            remaining = 0
        
        payment_date = start + relativedelta(months=month)
        
        schedule.append({
            'month': month,
            'payment_date': payment_date.isoformat(),
            'payment': round(monthly_payment, 2),
            'principal': round(principal, 2),
            'interest': round(interest, 2),
            'remaining_balance': round(remaining, 2)
        })
    
    return schedule

def get_payoff_projection(debt, extra_payment=0):
    """Get projected payoff with optional extra monthly payment."""
    schedule = calculate_amortization(
        debt['current_balance'],
        debt['interest_rate'],
        debt['term_months'] or 360,
        debt.get('start_date', date.today().isoformat()),
        (debt['monthly_payment'] or 0) + extra_payment
    )
    
    total_interest = sum(p['interest'] for p in schedule)
    payoff_months = len(schedule)
    
    return {
        'schedule': schedule,
        'total_interest': round(total_interest, 2),
        'payoff_months': payoff_months,
        'total_payments': round(sum(p['payment'] for p in schedule), 2)
    }

def get_balance_over_time(debt, payments=None):
    """Generate balance history: original balance -> after each recorded payment -> projected."""
    if not payments:
        payments = []
    
    history = []
    balance = debt['original_balance']
    history.append({'date': debt.get('start_date', date.today().isoformat()), 'balance': balance, 'type': 'start'})
    
    for p in payments:
        balance = p['remaining_balance']
        history.append({
            'date': p['payment_date'],
            'balance': balance,
            'type': 'payment',
            'principal_paid': p['principal_paid'],
            'interest_paid': p['interest_paid']
        })
    
    # Project forward from current balance
    if debt['current_balance'] > 0 and debt['monthly_payment'] and debt['monthly_payment'] > 0:
        monthly_rate = debt['interest_rate'] / 100 / 12
        remaining = debt['current_balance']
        monthly_payment = debt['monthly_payment']
        
        # Project 12 months ahead or until paid off
        last_date = datetime.strptime(history[-1]['date'], '%Y-%m-%d').date() if history else date.today()
        for m in range(1, 13):
            if remaining <= 0:
                break
            interest = remaining * monthly_rate
            principal = monthly_payment - interest
            if principal <= 0:
                break
            if principal > remaining:
                principal = remaining
                monthly_payment = principal + interest
            remaining -= principal
            proj_date = last_date + relativedelta(months=m)
            history.append({
                'date': proj_date.isoformat(),
                'balance': round(remaining, 2),
                'type': 'projected'
            })
    
    return history

def get_interest_vs_principal_data(debt, payments=None):
    """Get cumulative interest and principal paid over time."""
    if not payments:
        payments = []
    
    data = []
    total_principal = 0
    total_interest = 0
    
    for p in payments:
        total_principal += p['principal_paid'] or 0
        total_interest += p['interest_paid'] or 0
        data.append({
            'date': p['payment_date'],
            'principal': round(total_principal, 2),
            'interest': round(total_interest, 2)
        })
    
    return data
