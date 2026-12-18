# FitPluse

FitPluse is a Flask-based smart fitness and diet tracker built for MongoDB. It includes user authentication, fitness profile tracking, workout history, BMI analysis, water tracking, calorie estimation, progress analytics, diet guidance, and an admin portal.

## Features

- User registration and login
- Protected dashboard and routes
- Fitness profile calculations
- Workout tracking and streak analysis
- Water intake tracking
- Daily goals and calorie calculator
- Weight tracking with Chart.js
- Personalized diet plans
- Exercise search
- Admin dashboard and records management
- PDF fitness report generation
- Razorpay membership checkout with payment-verified member QR

## Local setup

1. Create and activate a virtual environment:
   python -m venv .venv
   .venv\Scripts\activate
2. Install dependencies:
   python -m pip install -r requirements.txt
3. Make sure MongoDB is running locally on port 27017.
4. Start the app:
   python app.py
5. Open:
   http://127.0.0.1:5000/

## Production setup

1. Copy `.env.example` to `.env` and set `APP_ENV=production`, a long random `SECRET_KEY`, a production MongoDB URI, and your real domain in `TRUSTED_HOSTS`.
2. Set `ADMIN_EMAIL` and a unique `ADMIN_PASSWORD` before the first database initialization if an admin account must be bootstrapped. The app no longer creates the public `admin/admin123` account.
3. Configure HTTPS at your hosting provider or reverse proxy. Production mode disables debug, requires the secret/database/domain settings, enables secure session cookies, and adds security headers.
4. Install dependencies with `python -m pip install -r requirements.txt`, then run `python app.py`. Production mode uses Waitress on `PORT` (default 8000), which supports Windows.
5. Keep `.env` private and never commit API secrets or passwords.

## Membership payments

Registration and basic tools (dashboard, profile, BMI, calorie calculator, water tracker, and daily goals) are free. Workout logging/history/calendar, diet tools, progress tracking, exercise search, and PDF reports require an active membership. Membership plans are Monthly (INR 1,500) and Yearly (INR 12,000, all facilities and trainer included).

Local development defaults to a clearly labeled demo checkout that activates the chosen plan without charging real money. To use it explicitly, set `MEMBERSHIP_PAYMENT_MODE=demo` in `.env`. For a real checkout, set the mode to `razorpay` and provide Razorpay test or live credentials:

```env
MEMBERSHIP_PAYMENT_MODE=razorpay
RAZORPAY_KEY_ID=rzp_test_your_key_id
RAZORPAY_KEY_SECRET=your_key_secret
```

Production refuses demo payment mode. Use Razorpay test keys before switching to live keys. In real-payment mode, premium features and the membership QR unlock only after the server verifies the payment signature and confirms the payment is captured. Monthly memberships expire on the same calendar date in the following month (or that month's last date); yearly memberships expire on the same calendar date the following year. Expired members can select a plan and pay again. Never commit `.env` or share the key secret.

## MongoDB

- URI: mongodb://localhost:27017/
- Database: fitpulse

## Notes

This project is designed to run with Flask + PyMongo and uses MongoDB as the final database layer.
