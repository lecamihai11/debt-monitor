# Debt Monitor - Multi-Currency Debt Tracker

A simple, functional, and easy-to-use web platform to monitor all your debts across multiple countries, currencies, and formats. Upload statements, track payments, visualize payoff progress, and see everything in your chosen currency.

---

## Features

| Feature | Description |
|---------|-------------|
| **Multi-Currency** | Debts in GBP, EUR, RON, USD. Display total in any chosen currency with live exchange rates. |
| **Statement Upload** | Upload PDF, Excel, or CSV statements. The app auto-parses loan details (balance, rate, term, lender). |
| **All Debt Types** | Mortgages, personal loans, credit cards, auto loans, PayPal Credit, student loans, overdrafts. |
| **Per-Debt Graphs** | Balance over time, interest vs principal paid, payoff progress doughnut chart. |
| **Amortization Tables** | Excel-like month-by-month breakdown of payment, principal, interest, and remaining balance. |
| **Payment Tracking** | Record actual payments and watch your balance update automatically. |
| **Dashboard Summary** | Total debt, monthly outflow, average interest rate, active debt count — all in one view. |
| **Currency Conversion** | Real-time exchange rates via free APIs (Frankfurter + ExchangeRate-API). |
| **Sample Data** | One-click load of sample debts to explore the platform instantly. |

---

## Quick Start (Local)

### 1. Install Dependencies

```bash
cd debt-tracker
pip install -r requirements.txt
```

### 2. Run the App

```bash
python app.py
```

The app will start on **http://localhost:5000**

### 3. Explore

- Click **"Load Samples"** to see 5 pre-configured debts (GBP, RON, EUR)
- Click **"Add Debt"** to add your own manually
- Drag & drop a PDF statement to auto-parse it
- Click any debt card to see detailed graphs and amortization tables
- Use the currency selector to switch between EUR, GBP, RON, USD

---

## Cloud Deployment Options

### Option A: Render (Free Tier)

1. Push this folder to GitHub
2. Go to [render.com](https://render.com) → New Web Service
3. Connect your GitHub repo
4. Settings:
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `gunicorn app:app --bind 0.0.0.0:$PORT`
5. Add `gunicorn` to `requirements.txt`:
   ```
   gunicorn==21.2.0
   ```
6. Deploy

### Option B: PythonAnywhere (Free)

1. Upload files via SFTP or Git
2. Create a web app with **Flask** + Python 3.10+
3. Set WSGI file to point to `app.py`
4. Update `app.py` line `app.run(...)` to:
   ```python
   if __name__ == '__main__':
       app.run()
   ```
5. Reload web app

### Option C: Railway / Fly.io

Both support Python/Flask deployments from GitHub with minimal config.

---

## Project Structure

```
debt-tracker/
├── app.py              # Main Flask application (API + routes)
├── database.py         # SQLite database models
├── currency.py         # Exchange rate fetching & conversion
├── amortization.py     # Loan amortization calculator
├── pdf_parser.py       # PDF/Excel statement parser
├── requirements.txt    # Python dependencies
├── debt_tracker.db     # SQLite database (auto-created)
├── uploads/            # Uploaded statements
├── static/
│   ├── css/style.css   # App styling
│   └── js/app.js       # Frontend logic & charts
└── templates/
    └── index.html      # Single-page app template
```

---

## How Statement Upload Works

When you upload a PDF or Excel statement, the app:

1. **Extracts text** from the document (PDF via `pdfplumber`, Excel via `openpyxl`)
2. **Scans for patterns** like:
   - `Outstanding Balance: £198,500`
   - `Interest Rate: 4.85%`
   - `Monthly Payment: £1,425.50`
   - `Term: 300 months`
3. **Detects currency** from symbols (£, €, lei, $)
4. **Detects debt type** from keywords (mortgage, credit card, loan, etc.)
5. **Auto-creates a debt** with all extracted fields

> **Note:** PDF parsing accuracy depends on the statement format. For best results, statements with clear text tables work best. Scanned/image-based PDFs may need manual entry.

---

## Supported Currencies

| Currency | Symbol | Notes |
|----------|--------|-------|
| GBP | £ | British Pound |
| EUR | € | Euro |
| RON | lei | Romanian Leu |
| USD | $ | US Dollar (fallback) |

Exchange rates are fetched from:
- **Frankfurter.app** (free, no API key, reliable)
- **ExchangeRate-API** (free tier, fallback)
- Hardcoded fallback rates if both APIs are unavailable

---

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/debts` | List all debts (with currency conversion) |
| POST | `/api/debts` | Create a new debt |
| GET | `/api/debts/<id>` | Get debt detail + amortization + charts data |
| PUT | `/api/debts/<id>` | Update a debt |
| DELETE | `/api/debts/<id>` | Delete a debt |
| POST | `/api/debts/<id>/payments` | Record a payment |
| DELETE | `/api/debts/<id>/payments/<pid>` | Delete a payment |
| POST | `/api/upload` | Upload & parse a statement |
| GET | `/api/currency/rates` | Get exchange rates |
| GET | `/api/currency/convert` | Convert amount between currencies |
| GET | `/api/summary` | Get total debt summary |
| POST | `/api/sample-data` | Load sample debts |

---

## Data Model

### Debt
- `name`, `debt_type`, `lender`
- `original_balance`, `current_balance`
- `interest_rate` (annual %)
- `term_months` (null = open-ended like credit cards)
- `start_date`, `currency`
- `monthly_payment`, `status`

### Payment
- `debt_id`, `payment_date`, `amount`
- `principal_paid`, `interest_paid`, `remaining_balance`

---

## Customization Ideas

- **Add more currencies:** Edit `currency.py` → `FALLBACK_RATES` and add to the frontend dropdowns
- **More debt types:** Add to the `<select id="debtType">` in `index.html`
- **Better PDF parsing:** Extend `PATTERNS` in `pdf_parser.py` for your specific bank statements
- **Dark mode:** Add a CSS toggle in `style.css`
- **Email reminders:** Add a cron job to check upcoming payment dates

---

## License

MIT — use it freely for your personal finances.
