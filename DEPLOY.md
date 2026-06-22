# Debt Monitor - Multi-Currency Debt Tracker

## 🚀 Deploy to Render (Free Live URL)

### Step 1: Create a GitHub Repository

1. Go to [github.com](https://github.com) and sign in (or create a free account)
2. Click **+ → New repository** in the top right
3. Name it `debt-monitor`
4. Click **Create repository**

### Step 2: Upload Your Files

**Option A: Via GitHub website (easiest)**
1. In your new repo, click **"uploading an existing file"**
2. Drag ALL files from your local folder:
   ```
   C:\Users\lecam\Documents\kimi\workspace\debt-tracker\
   ```
3. Make sure to include: `app.py`, `database.py`, `currency.py`, `amortization.py`, `pdf_parser.py`, `requirements.txt`, `render.yml`, `templates/`, `static/`
4. Scroll down and click **"Commit changes"**

**Option B: Via Git (if you know how)**
```bash
cd "C:\Users\lecam\Documents\kimi\workspace\debt-tracker"
git init
git add .
git commit -m "Initial commit"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/debt-monitor.git
git push -u origin main
```

### Step 3: Deploy to Render

1. Go to [render.com](https://render.com) and sign up (free, sign in with GitHub)
2. Click **"New +" → "Web Service"**
3. Connect your GitHub account → find `debt-monitor` → click **Connect**
4. Render will auto-detect settings from `render.yml`. Verify:
   - **Name:** `debt-monitor` (or whatever you want)
   - **Runtime:** Python 3
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `gunicorn app:app --bind 0.0.0.0:$PORT`
5. Click **"Create Web Service"**

### Step 4: Wait 2-3 Minutes

Render will build and deploy your app. You'll see a **live URL** like:
```
https://debt-monitor-xyz.onrender.com
```

**That's your permanent link!** Bookmark it, access it from any device, anywhere.

---

## 🏠 Run Locally (Your Computer)

### Prerequisites
- Python 3.10+ installed

### Install & Run
```bash
cd "C:\Users\lecam\Documents\kimi\workspace\debt-tracker"
pip install -r requirements.txt
python app.py
```

Open **http://127.0.0.1:5000** in your browser.

---

## ✨ Features

| Feature | Description |
|---------|-------------|
| **Multi-Currency** | GBP, EUR, RON, USD with live exchange rates |
| **Statement Upload** | Auto-parse PDF, Excel, CSV from any bank |
| **5 View Modes** | Grid, Detailed, Compact, List, Table |
| **📅 Upcoming Payments** | Calendar of all future payments + expenses |
| **🎉 Life Events** | Track one-off expenses (wedding, holiday, etc.) |
| **💸 Cashflow** | Daily/weekly/monthly diagram of outgoing money |
| **🎯 Suggestions** | Smart recommendations to reduce debt & payments |
| **⚠️ Promo Alerts** | Automatic warnings when 0% promos expire |
| **Amortization** | Full Excel-like tables per debt |
| **Charts** | Balance over time, interest vs principal, payoff progress |

---

## Supported Banks & Formats

- **Romanian Banks:** BRD, BCR, BT, CEC, Raiffeisen, UniCredit, Alpha Bank, ING
- **UK Banks:** Halifax, Barclays, NatWest, Lloyds, Santander, Monzo, Revolut, Tesco Bank
- **International:** PayPal Credit, BNP Paribas, Credit Agricole
- **PDF:** Standard text-based statements (not scanned/image PDFs)
- **Excel:** CSV, XLSX, XLS

---

## Data Model

### Debts
- `name`, `debt_type`, `lender`, `currency`
- `original_balance`, `current_balance`, `interest_rate`
- `term_months`, `start_date`, `monthly_payment`, `status`
- `promo_rate`, `promo_end_date`, `notes`

### Payments
- `debt_id`, `payment_date`, `amount`, `principal_paid`, `interest_paid`, `remaining_balance`

### Expenses (Life Events)
- `name`, `category`, `amount`, `currency`, `due_date`, `status`, `notes`

### Reminders
- `type`, `message`, `due_date`, `severity` (auto-generated for promo expiry)

---

## License
MIT — use freely for personal finances.
