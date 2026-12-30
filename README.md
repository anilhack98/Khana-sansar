# Khana Sansar v2 (Built From Scratch)

A clean, secure, multi-vendor food ordering marketplace built from scratch with **Django 5.2**, **PostgreSQL**, and **Bootstrap 5**.

## Features
- **Accounts**: Custom email-based `User` model (`Vendor` / `Customer` roles), auto-created `UserProfile` via `post_save` signal, email activation & password reset (console backend in dev).
- **Vendor Dashboard**: Restaurant profile, admin approval flag, menu builder (`Category` & `FoodItem` CRUD with strict ownership checks), AJAX `OpeningHour` management, timezone-aware `is_open()`, order status updates, monthly earnings (year+month safe), date-filtered statements & CSV export.
- **Marketplace**: Approved vendor listings, keyword + city/address search, `Prefetch`-optimized vendor menu page, dynamic `Tax` calculations, AJAX `POST` cart endpoints with CSRF protection.
- **Orders & Payments**: Native PostgreSQL `JSONField` (JSONB) multi-vendor breakdowns, `DecimalField` for all money columns, **Cash on Delivery (COD)** + **PayPal Sandbox JS SDK**, confirmation emails, printable receipts.
- **Customers**: Profile editing, order history, ownership-protected order detail pages.

## Quick Setup (PostgreSQL)

1. **Create the PostgreSQL database & user**:
   ```powershell
   & "C:\Program Files\PostgreSQL\18\bin\psql.exe" -U postgres -f setup_postgres.sql
   ```
   *(Update `change_me_strong_password` in both `setup_postgres.sql` and `.env` before running in production.)*

2. **Configure `.env`**:
   Copy `.env.example` to `.env` and fill in your PostgreSQL password, plus optional `GOOGLE_API_KEY` and `PAYPAL_CLIENT_ID`.

3. **Create a virtual environment & install dependencies** (or reuse `..\env`):
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\activate
   pip install -r requirements.txt
   ```

4. **Apply migrations & create an admin user**:
   ```powershell
   python manage.py migrate
   python manage.py createsuperuser
   ```

5. **Run the server**:
   ```powershell
   python manage.py runserver
   ```

6. **Run automated tests**:
   ```powershell
   python manage.py test
   ```
