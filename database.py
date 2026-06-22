import sqlite3
import os
from datetime import datetime, date

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'debt_tracker.db')

def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def _column_exists(cursor, table, column):
    cursor.execute(f"PRAGMA table_info({table})")
    return any(row[1] == column for row in cursor.fetchall())

def init_db():
    conn = get_connection()
    cursor = conn.cursor()
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS debts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            debt_type TEXT NOT NULL,
            lender TEXT,
            original_balance REAL NOT NULL,
            current_balance REAL NOT NULL,
            interest_rate REAL NOT NULL,
            term_months INTEGER,
            start_date TEXT,
            currency TEXT NOT NULL,
            monthly_payment REAL,
            status TEXT DEFAULT 'active',
            notes TEXT,
            promo_rate REAL,
            promo_end_date TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # Migrate: add new columns if they don't exist
    if not _column_exists(cursor, 'debts', 'notes'):
        cursor.execute('ALTER TABLE debts ADD COLUMN notes TEXT')
    if not _column_exists(cursor, 'debts', 'promo_rate'):
        cursor.execute('ALTER TABLE debts ADD COLUMN promo_rate REAL')
    if not _column_exists(cursor, 'debts', 'promo_end_date'):
        cursor.execute('ALTER TABLE debts ADD COLUMN promo_end_date TEXT')
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS payments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            debt_id INTEGER NOT NULL,
            payment_date TEXT NOT NULL,
            amount REAL NOT NULL,
            principal_paid REAL,
            interest_paid REAL,
            remaining_balance REAL,
            currency TEXT NOT NULL,
            FOREIGN KEY (debt_id) REFERENCES debts(id) ON DELETE CASCADE
        )
    ''')
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS expenses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            category TEXT NOT NULL,
            amount REAL NOT NULL,
            currency TEXT NOT NULL,
            due_date TEXT,
            status TEXT DEFAULT 'upcoming',
            notes TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS reminders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            debt_id INTEGER,
            expense_id INTEGER,
            type TEXT NOT NULL,
            message TEXT NOT NULL,
            due_date TEXT,
            severity TEXT DEFAULT 'info',
            acknowledged INTEGER DEFAULT 0,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS exchange_rates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            from_currency TEXT NOT NULL,
            to_currency TEXT NOT NULL,
            rate REAL NOT NULL,
            date TEXT NOT NULL,
            UNIQUE(from_currency, to_currency, date)
        )
    ''')
    
    conn.commit()
    conn.close()

class Debt:
    @staticmethod
    def create(name, debt_type, lender, original_balance, current_balance, 
               interest_rate, term_months, start_date, currency, monthly_payment, 
               status='active', notes=None, promo_rate=None, promo_end_date=None):
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO debts (name, debt_type, lender, original_balance, current_balance,
                               interest_rate, term_months, start_date, currency, monthly_payment, 
                               status, notes, promo_rate, promo_end_date)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (name, debt_type, lender, original_balance, current_balance,
              interest_rate, term_months, start_date, currency, monthly_payment, 
              status, notes, promo_rate, promo_end_date))
        debt_id = cursor.lastrowid
        conn.commit()
        conn.close()
        return debt_id
    
    @staticmethod
    def get_all():
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM debts ORDER BY created_at DESC')
        debts = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return debts
    
    @staticmethod
    def get_by_id(debt_id):
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM debts WHERE id = ?', (debt_id,))
        row = cursor.fetchone()
        conn.close()
        return dict(row) if row else None
    
    @staticmethod
    def update(debt_id, **kwargs):
        conn = get_connection()
        cursor = conn.cursor()
        fields = ', '.join([f"{k} = ?" for k in kwargs])
        values = list(kwargs.values()) + [debt_id]
        cursor.execute(f'UPDATE debts SET {fields} WHERE id = ?', values)
        conn.commit()
        conn.close()
        return True
    
    @staticmethod
    def delete(debt_id):
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute('DELETE FROM debts WHERE id = ?', (debt_id,))
        conn.commit()
        conn.close()
        return True

class Payment:
    @staticmethod
    def create(debt_id, payment_date, amount, principal_paid, interest_paid, remaining_balance, currency):
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO payments (debt_id, payment_date, amount, principal_paid, interest_paid, remaining_balance, currency)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (debt_id, payment_date, amount, principal_paid, interest_paid, remaining_balance, currency))
        payment_id = cursor.lastrowid
        conn.commit()
        conn.close()
        return payment_id
    
    @staticmethod
    def get_by_debt(debt_id):
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM payments WHERE debt_id = ? ORDER BY payment_date ASC', (debt_id,))
        payments = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return payments
    
    @staticmethod
    def delete(payment_id):
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute('DELETE FROM payments WHERE id = ?', (payment_id,))
        conn.commit()
        conn.close()
        return True
    
    @staticmethod
    def update(payment_id, **kwargs):
        conn = get_connection()
        cursor = conn.cursor()
        fields = ', '.join([f"{k} = ?" for k in kwargs])
        values = list(kwargs.values()) + [payment_id]
        cursor.execute(f'UPDATE payments SET {fields} WHERE id = ?', values)
        conn.commit()
        conn.close()
        return True

class Expense:
    @staticmethod
    def create(name, category, amount, currency, due_date, status='upcoming', notes=None):
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO expenses (name, category, amount, currency, due_date, status, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (name, category, amount, currency, due_date, status, notes))
        expense_id = cursor.lastrowid
        conn.commit()
        conn.close()
        return expense_id
    
    @staticmethod
    def get_all():
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM expenses ORDER BY due_date ASC')
        expenses = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return expenses
    
    @staticmethod
    def get_by_id(expense_id):
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM expenses WHERE id = ?', (expense_id,))
        row = cursor.fetchone()
        conn.close()
        return dict(row) if row else None
    
    @staticmethod
    def update(expense_id, **kwargs):
        conn = get_connection()
        cursor = conn.cursor()
        fields = ', '.join([f"{k} = ?" for k in kwargs])
        values = list(kwargs.values()) + [expense_id]
        cursor.execute(f'UPDATE expenses SET {fields} WHERE id = ?', values)
        conn.commit()
        conn.close()
        return True
    
    @staticmethod
    def delete(expense_id):
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute('DELETE FROM expenses WHERE id = ?', (expense_id,))
        conn.commit()
        conn.close()
        return True

class Reminder:
    @staticmethod
    def create(debt_id, expense_id, type, message, due_date, severity='info'):
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO reminders (debt_id, expense_id, type, message, due_date, severity)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (debt_id, expense_id, type, message, due_date, severity))
        reminder_id = cursor.lastrowid
        conn.commit()
        conn.close()
        return reminder_id
    
    @staticmethod
    def get_all():
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM reminders WHERE acknowledged = 0 ORDER BY due_date ASC')
        reminders = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return reminders
    
    @staticmethod
    def get_by_debt(debt_id):
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM reminders WHERE debt_id = ? AND acknowledged = 0 ORDER BY due_date ASC', (debt_id,))
        reminders = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return reminders
    
    @staticmethod
    def acknowledge(reminder_id):
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute('UPDATE reminders SET acknowledged = 1 WHERE id = ?', (reminder_id,))
        conn.commit()
        conn.close()
        return True
    
    @staticmethod
    def delete(reminder_id):
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute('DELETE FROM reminders WHERE id = ?', (reminder_id,))
        conn.commit()
        conn.close()
        return True

class ExchangeRate:
    @staticmethod
    def save(from_currency, to_currency, rate, date_str):
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute('''
            INSERT OR REPLACE INTO exchange_rates (from_currency, to_currency, rate, date)
            VALUES (?, ?, ?, ?)
        ''', (from_currency, to_currency, rate, date_str))
        conn.commit()
        conn.close()
    
    @staticmethod
    def get(from_currency, to_currency, date_str):
        if from_currency == to_currency:
            return 1.0
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute('''
            SELECT rate FROM exchange_rates 
            WHERE from_currency = ? AND to_currency = ? AND date = ?
        ''', (from_currency, to_currency, date_str))
        row = cursor.fetchone()
        conn.close()
        if row:
            return row['rate']
        return None
    
    @staticmethod
    def get_latest(from_currency, to_currency):
        if from_currency == to_currency:
            return 1.0
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute('''
            SELECT rate FROM exchange_rates 
            WHERE from_currency = ? AND to_currency = ? 
            ORDER BY date DESC LIMIT 1
        ''', (from_currency, to_currency))
        row = cursor.fetchone()
        conn.close()
        if row:
            return row['rate']
        return None
