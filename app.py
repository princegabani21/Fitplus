import os
import calendar
import base64
from datetime import datetime, date, timedelta
from functools import wraps
from io import BytesIO

from bson import ObjectId
import qrcode
import razorpay
from flask import (
    Flask,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    session,
    url_for,
)
from pymongo import MongoClient
from pymongo.errors import PyMongoError
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
from werkzeug.security import check_password_hash, generate_password_hash

from config import Config
from utils.auth import admin_required, login_required
from utils.calculations import (
    achievement_for_workouts,
    bmi_category,
    calculate_bmi,
    calculate_daily_calorie_target,
    calculate_weight_change,
    compute_streaks,
    daily_goal_progress,
    estimate_calories_burned,
)
from utils.validators import (
    is_valid_email,
    sanitize_string,
    validate_password,
)

# ============================================================
# FLASK APP
# ============================================================

app = Flask(__name__)
app.config.from_object(Config)
app.config["TEMPLATES_AUTO_RELOAD"] = not app.config["IS_PRODUCTION"]


@app.after_request
def add_security_headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault(
        "Referrer-Policy",
        "strict-origin-when-cross-origin",
    )
    response.headers.setdefault(
        "Permissions-Policy",
        "camera=(), microphone=(), geolocation=()",
    )
    if app.config["IS_PRODUCTION"]:
        response.headers.setdefault(
            "Strict-Transport-Security",
            "max-age=31536000; includeSubDomains",
        )
    return response

MEMBERSHIP_PLANS = {
    "monthly": {
        "name": "Monthly",
        "amount": 1500,
        "duration_months": 1,
        "features": ["Gym access", "All premium FitPluse tools"],
    },
    "yearly": {
        "name": "Yearly",
        "amount": 12000,
        "duration_months": 12,
        "features": ["All gym facilities", "Trainer included", "All premium FitPluse tools"],
    },
}

# ============================================================
# MONGODB
# ============================================================

client = MongoClient(
    app.config["MONGO_URI"],
    serverSelectionTimeoutMS=3000,
    connectTimeoutMS=3000,
    socketTimeoutMS=3000,
)

db = client[app.config["MONGO_DB_NAME"]]

# ============================================================
# CONSTANTS
# ============================================================

EXERCISE_OPTIONS = [
    "Push Ups",
    "Squats",
    "Bench Press",
    "Running",
    "Pull Ups",
    "Cycling",
    "Plank",
    "Deadlift",
]

EXERCISE_LIBRARY = [
    {"name": "Push Ups", "category": "Chest", "difficulty": "Beginner"},
    {"name": "Squats", "category": "Legs", "difficulty": "Beginner"},
    {"name": "Running", "category": "Cardio", "difficulty": "Intermediate"},
    {"name": "Cycling", "category": "Cardio", "difficulty": "Beginner"},
    {"name": "Pull Ups", "category": "Back", "difficulty": "Intermediate"},
    {"name": "Bench Press", "category": "Chest", "difficulty": "Intermediate"},
    {"name": "Plank", "category": "Core", "difficulty": "Beginner"},
    {"name": "Deadlift", "category": "Full Body", "difficulty": "Advanced"},
]

HOLIDAYS = {
    "2026-01-01": "New Year",
    "2026-01-26": "Republic Day",
    "2026-03-04": "Holi",
    "2026-08-15": "Independence Day",
    "2026-08-27": "Janmashtami",
    "2026-10-02": "Gandhi Jayanti",
    "2026-10-20": "Dussehra",
    "2026-11-08": "Diwali",
    "2026-11-09": "Govardhan Puja",
    "2026-11-10": "Bhai Dooj",
    "2026-12-25": "Christmas",
    "2027-01-01": "New Year",
    "2027-01-26": "Republic Day",
    "2027-03-22": "Holi",
    "2027-08-15": "Independence Day",
    "2027-10-02": "Gandhi Jayanti",
    "2027-12-25": "Christmas",
    "2028-01-01": "New Year",
    "2028-01-26": "Republic Day",
    "2028-03-11": "Holi",
    "2028-08-15": "Independence Day",
    "2028-10-02": "Gandhi Jayanti",
    "2028-12-25": "Christmas",
    "2029-01-01": "New Year",
    "2029-01-26": "Republic Day",
    "2029-03-01": "Holi",
    "2029-08-15": "Independence Day",
    "2029-10-02": "Gandhi Jayanti",
    "2029-12-25": "Christmas",
    "2030-01-01": "New Year",
    "2030-01-26": "Republic Day",
    "2030-03-21": "Holi",
    "2030-08-15": "Independence Day",
    "2030-10-02": "Gandhi Jayanti",
    "2030-12-25": "Christmas",
    "2031-01-01": "New Year",
    "2031-01-26": "Republic Day",
    "2031-03-11": "Holi",
    "2031-08-15": "Independence Day",
    "2031-10-02": "Gandhi Jayanti",
    "2031-12-25": "Christmas",
}

# ============================================================
# HELPERS
# ============================================================

def mongo_available():
    try:
        client.admin.command("ping")
        return True
    except Exception:
        return False


def safe_object_id(value):
    try:
        return ObjectId(str(value))
    except Exception:
        return None


def current_user_id():
    return safe_object_id(session.get("user_id"))


def get_current_user():
    user_id = current_user_id()

    if not user_id:
        return None

    try:
        return db.users.find_one({"_id": user_id})
    except PyMongoError:
        return None


def membership_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        user_id = current_user_id()
        if not user_id:
            return redirect(url_for("login"))

        try:
            membership = db.user_memberships.find_one({
                "user_id": user_id,
                "status": "active",
                "expires_at": {"$gt": datetime.utcnow()},
            })
        except PyMongoError:
            app.logger.exception("Unable to check membership access")
            flash("Membership access is unavailable right now. Please try again.", "danger")
            return redirect(url_for("membership"))

        if not membership:
            flash("Choose a membership plan to unlock this feature.", "warning")
            return redirect(url_for("membership"))

        return f(*args, **kwargs)

    return decorated_function


def membership_expiration(started_at, duration_months):
    month_index = started_at.month - 1 + duration_months
    year = started_at.year + month_index // 12
    month = month_index % 12 + 1
    day = min(started_at.day, calendar.monthrange(year, month)[1])
    return started_at.replace(year=year, month=month, day=day)


def get_user_profile(user_id=None):
    if user_id is None:
        user_id = session.get("user_id")

    object_id = safe_object_id(user_id)

    if not object_id:
        return None

    try:
        return db.fitness_profiles.find_one(
            {"user_id": object_id}
        )
    except PyMongoError:
        return None


def get_user_workouts(user_id=None):
    if user_id is None:
        user_id = session.get("user_id")

    object_id = safe_object_id(user_id)

    if not object_id:
        return []

    try:
        return list(
            db.workouts.find(
                {"user_id": object_id}
            ).sort(
                [("date", -1), ("time", -1)]
            )
        )
    except PyMongoError:
        return []


def get_user_weight_history(user_id=None):
    if user_id is None:
        user_id = session.get("user_id")

    object_id = safe_object_id(user_id)

    if not object_id:
        return []

    try:
        return list(
            db.weight_progress.find(
                {"user_id": object_id}
            ).sort(
                "created_at", 1
            )
        )
    except PyMongoError:
        return []


def today_string():
    return datetime.utcnow().strftime("%Y-%m-%d")


def build_login_attendance_calendar(user_id, current_date=None):
    current_date = current_date or datetime.utcnow().date()
    month_start = date(current_date.year, current_date.month, 1)
    if current_date.month == 12:
        next_month = date(current_date.year + 1, 1, 1)
    else:
        next_month = date(current_date.year, current_date.month + 1, 1)

    try:
        records = db.login_attendance.find({
            "user_id": user_id,
            "date": {
                "$gte": month_start.isoformat(),
                "$lt": next_month.isoformat(),
            },
        })
        attended_dates = {record.get("date") for record in records}
    except PyMongoError:
        attended_dates = set()

    weeks = []
    for week in calendar.Calendar(firstweekday=0).monthdayscalendar(
        current_date.year, current_date.month
    ):
        calendar_week = []
        for day_number in week:
            if not day_number:
                calendar_week.append({"day": None, "state": "empty"})
                continue

            day_date = date(
                current_date.year,
                current_date.month,
                day_number,
            )
            iso_date = day_date.isoformat()
            if iso_date in attended_dates:
                state = "attended"
            elif day_date > current_date:
                state = "future"
            else:
                state = "missed"

            calendar_week.append({
                "day": day_number,
                "date": iso_date,
                "state": state,
                "is_today": day_date == current_date,
            })
        weeks.append(calendar_week)

    return weeks, len(attended_dates), current_date.strftime("%B %Y")


def parse_workout_dates(workouts):
    dates = []

    for workout in workouts:
        value = workout.get("date")

        if not value:
            continue

        if isinstance(value, datetime):
            dates.append(value)
            continue

        try:
            dates.append(
                datetime.strptime(
                    str(value),
                    "%Y-%m-%d"
                )
            )
        except (ValueError, TypeError):
            continue

    return dates


# ============================================================
# DATABASE INITIALIZATION
# ============================================================

def initialize_database():
    try:
        client.admin.command("ping")

        db.users.create_index(
            "email",
            unique=True
        )

        db.fitness_profiles.create_index(
            "user_id"
        )

        db.workouts.create_index(
            [("user_id", 1), ("date", -1)]
        )

        db.water_intake.create_index(
            [("user_id", 1), ("date", 1)]
        )

        db.weight_progress.create_index(
            [("user_id", 1), ("created_at", 1)]
        )

        db.diet_plans.create_index(
            "user_id"
        )

        db.membership_orders.create_index(
            "razorpay_order_id",
            unique=True,
        )

        db.user_memberships.create_index(
            "user_id",
            unique=True,
        )

        db.food_logs.create_index(
            [("user_id", 1), ("date", 1)]
        )

        db.login_attendance.create_index(
            [("user_id", 1), ("date", 1)],
            unique=True,
        )

        db.daily_goals.create_index(
            "user_id"
        )

        db.calories_logs.create_index(
            [("user_id", 1), ("created_at", -1)]
        )

        admin_email = app.config.get("ADMIN_EMAIL")
        admin_password = app.config.get("ADMIN_PASSWORD")
        if (
            admin_email
            and admin_password
            and not db.users.find_one({"email": admin_email})
        ):
            db.users.insert_one(
                {
                    "name": app.config.get("ADMIN_NAME") or "Site Admin",
                    "email": admin_email,
                    "password_hash": generate_password_hash(
                        admin_password
                    ),
                    "role": "admin",
                    "created_at": datetime.utcnow(),
                }
            )

    except Exception as exc:
        print(
            f"[FitPulse] MongoDB initialization skipped: {exc}"
        )


initialize_database()

# ============================================================
# GLOBAL TEMPLATE VARIABLES
# ============================================================

@app.context_processor
def inject_globals():
    return {
        "current_user": get_current_user(),
        "mongo_available": mongo_available(),
    }


# ============================================================
# HOME
# ============================================================

@app.route("/")
def index():
    return render_template("index.html")


# ============================================================
# REGISTER
# ============================================================

@app.route("/register", methods=["GET", "POST"])
def register():
    if session.get("user_id"):
        if get_current_user():
            return redirect(url_for("dashboard"))
        session.clear()

    if request.method == "POST":

        name = sanitize_string(
            request.form.get("name", "")
        ).strip()

        email = sanitize_string(
            request.form.get("email", "")
        ).lower().strip()

        password = request.form.get(
            "password",
            ""
        )

        confirm_password = request.form.get(
            "confirm_password",
            ""
        )

        if not name:
            flash(
                "Full name is required.",
                "danger"
            )

        elif not is_valid_email(email) or not email.endswith("@gmail.com"):
            flash(
                "Please enter a valid Gmail address ending with @gmail.com.",
                "danger"
            )
 
        elif len(password) < 8:
            flash(
                "Password must be at least 8 characters long.",
                "danger"
            )

        elif password != confirm_password:
            flash(
                "Passwords do not match.",
                "danger"
            )

        elif not mongo_available():
            flash(
                "MongoDB is unavailable. Please start MongoDB first.",
                "danger"
            )

        else:

            try:

                if db.users.find_one(
                    {"email": email}
                ):

                    flash(
                        "An account with this email already exists.",
                        "danger"
                    )

                else:

                    db.users.insert_one(
                        {
                            "name": name,
                            "email": email,
                            "password_hash": generate_password_hash(
                                password
                            ),
                            "role": "user",
                            "created_at": datetime.utcnow(),
                        }
                    )

                    flash(
                        "Registration successful! Please log in.",
                        "success"
                    )

                    return redirect(
                        url_for("login")
                    )

            except PyMongoError:

                flash(
                    "Unable to save registration. Check MongoDB.",
                    "danger"
                )

    return render_template(
        "register.html"
    )


# ============================================================
# LOGIN
# ============================================================

@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("user_id"):
        if get_current_user():
            return redirect(url_for("dashboard"))
        session.clear()

    if request.method == "POST":

        email = sanitize_string(
            request.form.get("email", "")
        ).lower().strip()

        password = request.form.get(
            "password",
            ""
        )

        if not email or not password:

            flash(
                "Email and password are required.",
                "danger"
            )

            return render_template(
                "login.html"
            )

        try:

            user = db.users.find_one(
                {"email": email}
            )

        except PyMongoError:

            flash(
                "MongoDB is unavailable. Please start MongoDB first.",
                "danger"
            )

            return render_template(
                "login.html"
            )

        if user and check_password_hash(
            user.get("password_hash", ""),
            password
        ):

            session.clear()

            session["user_id"] = str(
                user["_id"]
            )

            session["role"] = user.get(
                "role",
                "user"
            )

            session["name"] = user.get(
                "name",
                "User"
            )

            attendance_date = today_string()
            try:
                db.login_attendance.update_one(
                    {
                        "user_id": user["_id"],
                        "date": attendance_date,
                    },
                    {
                        "$setOnInsert": {
                            "user_id": user["_id"],
                            "date": attendance_date,
                            "created_at": datetime.utcnow(),
                        }
                    },
                    upsert=True,
                )
            except PyMongoError:
                app.logger.exception("Unable to record login attendance")

            flash(
                "Login successful.",
                "success"
            )

            if user.get("role") == "admin":
                return redirect(
                    url_for("admin_dashboard")
                )

            return redirect(
                url_for("dashboard")
            )

        flash(
            "Invalid email or password.",
            "danger"
        )

    return render_template(
        "login.html"
    )


# ============================================================
# LOGOUT
# ============================================================

@app.route("/logout")
def logout():

    session.clear()

    flash(
        "You have been logged out.",
        "success"
    )

    return redirect(
        url_for("login")
    )


# ============================================================
# DASHBOARD
# ============================================================

@app.route("/dashboard")
@login_required
def dashboard():

    user = get_current_user()

    if not user:
        session.clear()
        return redirect(
            url_for("login")
        )

    user_id = current_user_id()

    if not user_id:
        session.clear()
        return redirect(
            url_for("login")
        )

    attendance_calendar, attendance_count, attendance_month = (
        build_login_attendance_calendar(user_id)
    )

    workouts = get_user_workouts(
        user_id
    )

    workout_dates = parse_workout_dates(
        workouts
    )

    profile = get_user_profile(
        user_id
    )

    weight_history = get_user_weight_history(
        user_id
    )

    current_weight = (
        weight_history[-1].get(
            "weight",
            0
        )
        if weight_history
        else (
            profile.get("weight", 0)
            if profile
            else 0
        )
    )

    bmi = 0
    bmi_label = "Not set"

    if profile:

        try:

            bmi = calculate_bmi(
                float(
                    profile.get(
                        "weight",
                        0
                    )
                ),
                float(
                    profile.get(
                        "height",
                        0
                    )
                ),
            )

            bmi_label = bmi_category(
                bmi
            )

        except (
            TypeError,
            ValueError,
            ZeroDivisionError
        ):

            bmi = 0
            bmi_label = "Not set"

    user_today = today_string()

    try:

        water_records = list(
            db.water_intake.find(
                {
                    "user_id": user_id,
                    "date": user_today
                }
            )
        )

    except PyMongoError:

        water_records = []

    water_glasses = max(
        0,
        sum(
            int(
                record.get(
                    "glasses",
                    0
                ) or 0
            )
            for record in water_records
        ),
    )

    water_goal = 8

    water_progress = daily_goal_progress(
        water_glasses,
        water_goal
    )

    streak_current, streak_best = compute_streaks(
        workout_dates
    )

    achievement = achievement_for_workouts(
        len(workouts)
    )

    try:

        daily_goal = (
            db.daily_goals.find_one(
                {"user_id": user_id}
            )
            or {}
        )

    except PyMongoError:

        daily_goal = {}

    diet_goal = (
        profile.get(
            "goal",
            "Not Set"
        )
        if profile
        else "Not Set"
    )

    nutrition_totals = {
        "calories": 0,
        "protein": 0,
        "carbohydrates": 0,
        "fat": 0,
    }

    try:
        food_logs = list(
            db.food_logs.find(
                {"user_id": user_id, "date": user_today}
            )
        )
        nutrition_totals = {
            key: round(
                sum(float(item.get(key, 0) or 0) for item in food_logs),
                1,
            )
            for key in nutrition_totals
        }
    except PyMongoError:
        pass

    calorie_target = calculate_daily_calorie_target(
        profile.get("weight", 70) if profile else 70,
        profile.get("height", 170) if profile else 170,
        profile.get("age", 30) if profile else 30,
        profile.get("gender", "Not specified") if profile else "Not specified",
        profile.get("activity_level", "Moderately Active") if profile else "Moderately Active",
        profile.get("goal", "General Fitness") if profile else "General Fitness",
    )
    calorie_progress = daily_goal_progress(
        nutrition_totals["calories"], calorie_target
    )

    return render_template(
        "dashboard.html",
        user=user,
        profile=profile,
        workouts=workouts,
        workout_count=len(workouts),
        total_workouts=len(workouts),
        current_streak=streak_current,
        workout_streak=streak_current,
        best_streak=streak_best,
        bmi=bmi,
        bmi_label=bmi_label,
        current_weight=current_weight,
        goal=(
            profile.get(
                "goal",
                "General Fitness"
            )
            if profile
            else "General Fitness"
        ),
        diet_goal=diet_goal,
        water_glasses=water_glasses,
        total_water=water_glasses,
        water_goal=water_goal,
        water_progress=water_progress,
        achievement=achievement,
        daily_goal=daily_goal,
        nutrition_totals=nutrition_totals,
        calorie_target=calorie_target,
        calorie_progress=calorie_progress,
        calories_remaining=max(
            0, calorie_target - nutrition_totals["calories"]
        ),
        attendance_calendar=attendance_calendar,
        attendance_count=attendance_count,
        attendance_month=attendance_month,
    )


# ============================================================
# MEMBERSHIP
# ============================================================

@app.route("/membership", methods=["GET", "POST"])
@login_required
def membership():
    user = get_current_user()

    if not user:
        session.clear()
        return redirect(url_for("login"))

    user_id = current_user_id()
    active_membership = None
    membership_status_available = True

    try:
        active_membership = db.user_memberships.find_one({
            "user_id": user_id,
            "status": "active",
            "expires_at": {"$gt": datetime.utcnow()},
        })
    except PyMongoError:
        membership_status_available = False
        flash("Membership status is unavailable right now.", "danger")

    if request.method == "POST":
        if not membership_status_available:
            return redirect(url_for("membership"))

        plan_id = request.form.get("plan_id", "")
        plan = MEMBERSHIP_PLANS.get(plan_id)

        if not plan:
            flash("Choose a valid membership plan.", "danger")
            return redirect(url_for("membership"))

        if active_membership:
            flash("You already have an active membership.", "warning")
            return redirect(url_for("membership"))

        payment_mode = app.config["MEMBERSHIP_PAYMENT_MODE"]
        key_id = app.config.get("RAZORPAY_KEY_ID")
        key_secret = app.config.get("RAZORPAY_KEY_SECRET")
        if payment_mode == "razorpay" and (not key_id or not key_secret):
            flash("Online payment is not configured. Add Razorpay keys to your .env file.", "danger")
            return redirect(url_for("membership"))

        try:
            pending_order = db.membership_orders.find_one({
                "user_id": user_id,
                "status": "created",
                "payment_mode": payment_mode,
                "expires_at": {"$gt": datetime.utcnow()},
            })
            if pending_order:
                if pending_order["plan_id"] != plan_id:
                    flash(
                        "A payment session is already open for another plan. Complete it or wait for it to expire.",
                        "warning",
                    )
                return redirect(url_for(
                    "membership_checkout",
                    order_id=pending_order["razorpay_order_id"],
                ))

            amount_paise = plan["amount"] * 100
            if payment_mode == "demo":
                order_id = f"demo-{ObjectId()}"
            else:
                client = razorpay.Client(auth=(key_id, key_secret))
                order = client.order.create(data={
                    "amount": amount_paise,
                    "currency": "INR",
                    "receipt": f"fp-{ObjectId()}",
                    "notes": {
                        "user_id": str(user_id),
                        "plan_id": plan_id,
                    },
                })
                order_id = order["id"]

            db.membership_orders.insert_one({
                "user_id": user_id,
                "plan_id": plan_id,
                "amount": amount_paise,
                "currency": "INR",
                "razorpay_order_id": order_id,
                "payment_mode": payment_mode,
                "status": "created",
                "created_at": datetime.utcnow(),
                "expires_at": datetime.utcnow() + timedelta(minutes=15),
            })
            return redirect(url_for(
                "membership_checkout",
                order_id=order_id,
            ))
        except PyMongoError:
            app.logger.exception("Unable to check for an existing membership payment")
            flash("Unable to check your payment status. Please try again.", "danger")
            return redirect(url_for("membership"))
        except Exception:
            flash("Could not start payment. Check the Razorpay setup and try again.", "danger")
            return redirect(url_for("membership"))

    qr_code = None
    member_number = None
    if active_membership:
        member_id = str(user["_id"])
        member_number = f"FP-{member_id[-8:].upper()}"
        qr_payload = (
            f"FITPLUSE|MEMBER:{member_id}|MEMBERSHIP:{active_membership['_id']}|"
            f"PLAN:{active_membership['plan_id']}|"
            f"EXPIRES:{active_membership['expires_at'].date().isoformat()}"
        )
        qr_image = qrcode.make(qr_payload)
        image_buffer = BytesIO()
        qr_image.save(image_buffer, format="PNG")
        qr_code = base64.b64encode(image_buffer.getvalue()).decode("ascii")

    return render_template(
        "membership.html",
        user=user,
        plans=MEMBERSHIP_PLANS,
        membership=active_membership,
        member_number=member_number,
        qr_code=qr_code,
        payment_ready=bool(
            membership_status_available
            and (
                app.config["MEMBERSHIP_PAYMENT_MODE"] == "demo"
                or (
                    app.config.get("RAZORPAY_KEY_ID")
                    and app.config.get("RAZORPAY_KEY_SECRET")
                )
            )
        ),
        payment_mode=app.config["MEMBERSHIP_PAYMENT_MODE"],
        membership_status_available=membership_status_available,
    )


@app.route("/membership/checkout/<order_id>")
@login_required
def membership_checkout(order_id):
    user_id = current_user_id()
    try:
        active_membership = db.user_memberships.find_one({
            "user_id": user_id,
            "status": "active",
            "expires_at": {"$gt": datetime.utcnow()},
        })
    except PyMongoError:
        flash("Membership status is unavailable right now.", "danger")
        return redirect(url_for("membership"))

    if active_membership:
        flash("Your membership is already active. No payment is needed right now.", "success")
        return redirect(url_for("membership"))

    try:
        order = db.membership_orders.find_one({
            "user_id": user_id,
            "razorpay_order_id": order_id,
            "status": "created",
            "payment_mode": app.config["MEMBERSHIP_PAYMENT_MODE"],
            "expires_at": {"$gt": datetime.utcnow()},
        })
    except PyMongoError:
        app.logger.exception("Unable to load membership checkout order")
        flash("Checkout is temporarily unavailable. Please try again.", "danger")
        return redirect(url_for("membership"))

    if not order:
        flash("That payment session is no longer available.", "warning")
        return redirect(url_for("membership"))

    plan = MEMBERSHIP_PLANS.get(order.get("plan_id"))
    if not plan or order.get("amount") != plan["amount"] * 100:
        flash("The selected membership plan is unavailable.", "danger")
        return redirect(url_for("membership"))

    user = get_current_user() or {}
    return render_template(
        "membership_checkout.html",
        user=user,
        plan=plan,
        order=order,
        razorpay_key_id=app.config.get("RAZORPAY_KEY_ID"),
        amount_rupees=order["amount"] // 100,
        payment_mode=app.config["MEMBERSHIP_PAYMENT_MODE"],
    )


@app.route("/membership/complete-demo-payment/<order_id>", methods=["POST"])
@login_required
def membership_complete_demo_payment(order_id):
    if app.config["MEMBERSHIP_PAYMENT_MODE"] != "demo":
        return jsonify({"error": "Demo payments are disabled."}), 403

    user_id = current_user_id()
    now = datetime.utcnow()
    try:
        order = db.membership_orders.find_one({
            "user_id": user_id,
            "razorpay_order_id": order_id,
            "payment_mode": "demo",
            "status": "created",
            "expires_at": {"$gt": now},
        })
    except PyMongoError:
        app.logger.exception("Unable to load demo membership payment")
        return jsonify({"error": "Unable to load the payment session. Please try again."}), 503

    if not order:
        return jsonify({"error": "This demo payment session has expired or is invalid."}), 400

    plan = MEMBERSHIP_PLANS.get(order.get("plan_id"))
    if not plan:
        return jsonify({"error": "The selected membership plan is unavailable."}), 400

    payment_id = f"demo-payment-{ObjectId()}"
    expires_at = membership_expiration(now, plan["duration_months"])
    try:
        claim = db.membership_orders.update_one(
            {
                "_id": order["_id"],
                "status": "created",
                "expires_at": {"$gt": now},
            },
            {"$set": {
                "status": "processing",
                "demo_payment_id": payment_id,
            }},
        )
        if not claim.modified_count:
            return jsonify({"error": "This payment session has already been completed."}), 409

        db.user_memberships.update_one(
            {"user_id": user_id},
            {"$set": {
                "user_id": user_id,
                "plan_id": order["plan_id"],
                "plan_name": plan["name"],
                "amount": plan["amount"],
                "status": "active",
                "payment_id": payment_id,
                "payment_mode": "demo",
                "razorpay_order_id": order_id,
                "started_at": now,
                "expires_at": expires_at,
                "updated_at": now,
            }},
            upsert=True,
        )
        completion = db.membership_orders.update_one(
            {"_id": order["_id"], "status": "processing"},
            {"$set": {
                "status": "paid",
                "paid_at": now,
            }},
        )
        if not completion.modified_count:
            app.logger.error("Demo membership order %s could not be marked paid", order_id)
            return jsonify({"error": "Membership was activated, but payment status could not be finalized."}), 503
    except PyMongoError:
        try:
            db.membership_orders.update_one(
                {"_id": order["_id"], "status": "processing"},
                {
                    "$set": {"status": "created"},
                    "$unset": {"demo_payment_id": ""},
                },
            )
        except PyMongoError:
            app.logger.exception("Unable to release failed demo payment")
        app.logger.exception("Unable to activate demo membership")
        return jsonify({"error": "Demo payment could not be completed. Please try again."}), 503

    flash(
        f"Demo payment successful (no real money charged). Your {plan['name'].lower()} "
        f"membership is active until {expires_at.strftime('%d %b %Y')}.",
        "success",
    )
    return jsonify({
        "success": True,
        "message": "Demo payment successful. No real money was charged.",
        "redirect_url": url_for("membership"),
    })


@app.route("/membership/verify-payment", methods=["POST"])
@login_required
def membership_verify_payment():
    payload = request.get_json(silent=True) or {}
    order_id = payload.get("razorpay_order_id", "")
    payment_id = payload.get("razorpay_payment_id", "")
    signature = payload.get("razorpay_signature", "")
    order = db.membership_orders.find_one({
        "user_id": current_user_id(),
        "razorpay_order_id": order_id,
        "payment_mode": "razorpay",
        "status": "created",
        "expires_at": {"$gt": datetime.utcnow()},
    })
    if not order or not payment_id or not signature:
        return jsonify({"error": "Invalid or expired payment session."}), 400

    key_id = app.config.get("RAZORPAY_KEY_ID")
    key_secret = app.config.get("RAZORPAY_KEY_SECRET")
    if not key_id or not key_secret:
        return jsonify({"error": "Payment verification is not configured."}), 503

    try:
        client = razorpay.Client(auth=(key_id, key_secret))
        client.utility.verify_payment_signature({
            "razorpay_order_id": order_id,
            "razorpay_payment_id": payment_id,
            "razorpay_signature": signature,
        })
        payment = client.payment.fetch(payment_id)
        if (
            payment.get("order_id") != order_id
            or payment.get("amount") != order["amount"]
            or payment.get("currency") != "INR"
            or payment.get("status") != "captured"
        ):
            return jsonify({"error": "Payment has not been captured successfully."}), 409

        plan = MEMBERSHIP_PLANS[order["plan_id"]]
        started_at = datetime.utcnow()
        expires_at = membership_expiration(
            started_at,
            plan["duration_months"],
        )
        db.user_memberships.update_one(
            {"user_id": current_user_id()},
            {"$set": {
                "user_id": current_user_id(),
                "plan_id": order["plan_id"],
                "plan_name": plan["name"],
                "amount": plan["amount"],
                "status": "active",
                "payment_id": payment_id,
                "razorpay_order_id": order_id,
                "started_at": started_at,
                "expires_at": expires_at,
                "updated_at": started_at,
            }},
            upsert=True,
        )
        db.membership_orders.update_one(
            {"_id": order["_id"], "status": "created"},
            {"$set": {
                "status": "paid",
                "razorpay_payment_id": payment_id,
                "paid_at": started_at,
            }},
        )
        flash(
            f"Payment successful! Your {plan['name'].lower()} membership is active until "
            f"{expires_at.strftime('%d %b %Y')}.",
            "success",
        )
    except Exception:
        return jsonify({"error": "Payment could not be verified. Contact support before retrying."}), 400

    return jsonify({
        "success": True,
        "message": "Payment successful. Your membership is now active.",
        "redirect_url": url_for("membership"),
    })


# ============================================================
# PROFILE
# ============================================================

@app.route("/profile", methods=["GET", "POST"])
@login_required
def profile():

    user = get_current_user()

    user_id = current_user_id()

    existing = get_user_profile(
        user_id
    )

    if request.method == "POST":

        try:

            height = float(
                request.form.get(
                    "height",
                    0
                ) or 0
            )

            weight = float(
                request.form.get(
                    "weight",
                    0
                ) or 0
            )

            age = int(
                request.form.get(
                    "age",
                    0
                ) or 0
            )

        except (
            ValueError,
            TypeError
        ):

            flash(
                "Please enter valid profile details.",
                "danger"
            )

            return render_template(
                "profile.html",
                user=user,
                profile=existing
            )

        if height <= 0 or weight <= 0:

            flash(
                "Height and weight must be greater than zero.",
                "danger"
            )

            return render_template(
                "profile.html",
                user=user,
                profile=existing
            )

        payload = {
            "user_id": user_id,
            "height": height,
            "weight": weight,
            "goal": sanitize_string(
                request.form.get(
                    "goal",
                    "General Fitness"
                )
            ),
            "activity_level": sanitize_string(
                request.form.get(
                    "activity_level",
                    "Moderately Active"
                )
            ),
            "age": max(
                0,
                age
            ),
            "gender": sanitize_string(
                request.form.get(
                    "gender",
                    "Not specified"
                )
            ),
            "updated_at": datetime.utcnow(),
        }

        payload["bmi"] = calculate_bmi(
            weight,
            height
        )

        payload["bmi_category"] = bmi_category(
            payload["bmi"]
        )

        if existing:

            db.fitness_profiles.replace_one(
                {
                    "_id": existing["_id"]
                },
                {
                    **payload,
                    "_id": existing["_id"]
                },
            )

            flash(
                "Profile updated successfully.",
                "success"
            )

        else:

            payload["created_at"] = datetime.utcnow()

            db.fitness_profiles.insert_one(
                payload
            )

            flash(
                "Profile saved successfully.",
                "success"
            )

        return redirect(
            url_for("profile")
        )

    return render_template(
        "profile.html",
        user=user,
        profile=existing
    )


# ============================================================
# WORKOUT
# ============================================================

@app.route("/workout", methods=["GET", "POST"])
@login_required
@membership_required
def workout():

    if request.method == "POST":

        try:

            workout_date = request.form.get(
                "date",
                today_string()
            )

            datetime.strptime(
                workout_date,
                "%Y-%m-%d"
            )

            sets = max(
                0,
                int(
                    request.form.get(
                        "sets",
                        0
                    ) or 0
                )
            )

            reps = max(
                0,
                int(
                    request.form.get(
                        "reps",
                        0
                    ) or 0
                )
            )

            duration = max(
                0,
                int(
                    request.form.get(
                        "duration",
                        0
                    ) or 0
                )
            )

            calories = max(
                0,
                float(
                    request.form.get(
                        "calories_burned",
                        0
                    ) or 0
                ),
            )

            exercise = sanitize_string(
                request.form.get(
                    "exercise",
                    "Push Ups"
                )
            )

            if exercise not in EXERCISE_OPTIONS:
                exercise = "Push Ups"

            workout_data = {
                "user_id": current_user_id(),
                "date": workout_date,
                "time": request.form.get(
                    "time",
                    datetime.utcnow().strftime("%H:%M")
                ),
                "exercise": exercise,
                "sets": sets,
                "reps": reps,
                "duration": duration,
                "calories_burned": calories,
                "notes": sanitize_string(
                    request.form.get(
                        "notes",
                        ""
                    )
                ),
                "created_at": datetime.utcnow(),
            }

            db.workouts.insert_one(
                workout_data
            )

            flash(
                "Workout added successfully.",
                "success"
            )

            return redirect(
                url_for("workout_history")
            )

        except (
            ValueError,
            TypeError
        ):

            flash(
                "Please enter valid workout values.",
                "danger"
            )

        except PyMongoError:

            flash(
                "Unable to save workout. Check MongoDB.",
                "danger"
            )

    return render_template(
        "workout.html",
        exercises=EXERCISE_OPTIONS
    )


# ============================================================
# DELETE WORKOUT
# ============================================================

@app.route(
    "/workout/delete/<workout_id>",
    methods=["POST"]
)
@login_required
@membership_required
def delete_workout(workout_id):

    object_id = safe_object_id(
        workout_id
    )

    if not object_id:

        flash(
            "Invalid workout.",
            "danger"
        )

        return redirect(
            url_for("workout_history")
        )

    try:

        result = db.workouts.delete_one(
            {
                "_id": object_id,
                "user_id": current_user_id()
            }
        )

        flash(
            "Workout deleted."
            if result.deleted_count
            else "Workout not found.",
            "success"
            if result.deleted_count
            else "danger",
        )

    except PyMongoError:

        flash(
            "Unable to delete workout.",
            "danger"
        )

    return redirect(
        url_for("workout_history")
    )


# ============================================================
# WORKOUT HISTORY
# ============================================================

@app.route("/workout_history")
@login_required
@membership_required
def workout_history():

    return render_template(
        "workout_history.html",
        workouts=get_user_workouts()
    )


# ============================================================
# BMI
# ============================================================

@app.route("/bmi", methods=["GET", "POST"])
@login_required
def bmi():

    profile = get_user_profile()

    bmi_value = 0

    bmi_label = "Not calculated"

    if request.method == "POST":

        try:

            weight = float(
                request.form.get(
                    "weight",
                    0
                ) or 0
            )

            height = float(
                request.form.get(
                    "height",
                    0
                ) or 0
            )

            if weight <= 0 or height <= 0:
                raise ValueError

            bmi_value = calculate_bmi(
                weight,
                height
            )

            bmi_label = bmi_category(
                bmi_value
            )

        except (
            ValueError,
            TypeError,
            ZeroDivisionError
        ):

            flash(
                "Please enter valid values.",
                "danger"
            )

    elif profile:

        try:

            bmi_value = calculate_bmi(
                profile.get("weight", 0),
                profile.get("height", 0),
            )

            bmi_label = profile.get(
                "bmi_category",
                bmi_category(bmi_value)
            )

        except (
            ValueError,
            TypeError,
            ZeroDivisionError
        ):

            pass

    return render_template(
        "bmi.html",
        bmi_value=bmi_value,
        bmi_label=bmi_label,
        profile=profile,
    )


# ============================================================
# DIET
# ============================================================

@app.route("/diet", methods=["GET", "POST"])
@login_required
@membership_required
def diet():
    user = get_current_user()
    user_id = current_user_id()
    profile = get_user_profile(user_id) or {}
    allowed_goals = [
        "Weight Loss",
        "Weight Gain",
        "Maintain Weight",
        "Build Muscle",
        "General Fitness",
    ]
    meals = ["Breakfast", "Morning Snack", "Lunch", "Evening Snack", "Dinner"]

    if request.method == "POST":
        action = request.form.get("action", "")

        if action == "update_goal":
            goal = request.form.get("goal", "")
            if goal not in allowed_goals:
                flash("Choose a valid fitness goal.", "danger")
            else:
                try:
                    db.fitness_profiles.update_one(
                        {"user_id": user_id},
                        {"$set": {"user_id": user_id, "goal": goal}},
                        upsert=True,
                    )
                    flash("Your diet plan is updated for this goal.", "success")
                except PyMongoError:
                    flash("Your goal could not be saved. Please try again.", "danger")

        elif action == "add_food":
            name = sanitize_string(request.form.get("name", "")).strip()
            meal = request.form.get("meal", "")
            try:
                servings = float(request.form.get("servings", "1"))
                per_serving = {
                    "calories": float(request.form.get("calories", "0")),
                    "protein": float(request.form.get("protein", "0")),
                    "carbohydrates": float(request.form.get("carbohydrates", "0")),
                    "fat": float(request.form.get("fat", "0")),
                }
                if (
                    not name
                    or len(name) > 80
                    or meal not in meals
                    or servings <= 0
                    or servings > 20
                    or any(value < 0 or value > 5000 for value in per_serving.values())
                ):
                    raise ValueError
            except (TypeError, ValueError):
                flash("Enter a food, meal, portion, and valid nutrition values.", "danger")
            else:
                food_log = {
                    "user_id": user_id,
                    "date": today_string(),
                    "meal": meal,
                    "name": name,
                    "servings": servings,
                    "created_at": datetime.utcnow(),
                }
                food_log.update({
                    key: round(value * servings, 1)
                    for key, value in per_serving.items()
                })
                try:
                    db.food_logs.insert_one(food_log)
                    flash(f"{name} added to today's food log.", "success")
                except PyMongoError:
                    flash("Food could not be saved. Please try again.", "danger")

        elif action == "remove_food":
            food_id = safe_object_id(request.form.get("food_id", ""))
            if food_id:
                try:
                    db.food_logs.delete_one({
                        "_id": food_id,
                        "user_id": user_id,
                        "date": today_string(),
                    })
                    flash("Food entry removed.", "success")
                except PyMongoError:
                    flash("Food entry could not be removed.", "danger")

        return redirect(url_for("diet"))

    profile = get_user_profile(user_id) or {}
    goal = profile.get("goal", "General Fitness")
    if goal not in allowed_goals:
        goal = "General Fitness"
    weight = profile.get("weight", 70)
    height = profile.get("height", 170)
    activity_level = profile.get("activity_level", "Moderately Active")
    age = profile.get("age", 30)
    gender = profile.get("gender", "Not specified")

    plans = {

        "Weight Loss": {
            "breakfast": "Oatmeal with berries and chia seeds",
            "morning_snack": "Apple with plain Greek yogurt",
            "lunch": "Grilled chicken salad with leafy greens and quinoa",
            "evening_snack": "Carrot and cucumber sticks with hummus",
            "dinner": "Baked salmon with steamed vegetables",
            "fitness_tips": "Use a modest calorie deficit, keep protein in meals, and include strength training.",
        },

        "Weight Gain": {
            "breakfast": "Banana smoothie with oats, peanut butter, and yogurt",
            "morning_snack": "Trail mix with nuts and dried fruit",
            "lunch": "Rice bowl with chicken, avocado, and beans",
            "evening_snack": "Whole-grain toast with peanut butter and milk",
            "dinner": "Turkey and potato meal with olive oil vegetables",
            "fitness_tips": "Add calorie-dense whole foods and aim for gradual weight gain alongside resistance training.",
        },

        "Build Muscle": {
            "breakfast": "Eggs, whole-grain toast, and fruit",
            "morning_snack": "Cottage cheese with fruit",
            "lunch": "Lean beef and rice with vegetables",
            "evening_snack": "Milk and a banana after training",
            "dinner": "Chicken, sweet potato, and mixed greens",
            "fitness_tips": "Spread protein across meals and pair progressive strength training with enough recovery.",
        },

        "Maintain Weight": {
            "breakfast": "Greek yogurt parfait with nuts and fruit",
            "morning_snack": "Seasonal fruit with a handful of almonds",
            "lunch": "Balanced salad with chicken and grains",
            "evening_snack": "Boiled eggs with whole-grain crackers",
            "dinner": "Fish with rice and roasted vegetables",
            "fitness_tips": "Keep portions and activity consistent, and review your weight trend over several weeks.",
        },

        "General Fitness": {
            "breakfast": "Whole-grain toast with eggs and fruit",
            "morning_snack": "Seasonal fruit or yogurt",
            "lunch": "Chicken wrap with vegetables and hummus",
            "evening_snack": "Nuts or yogurt",
            "dinner": "Lentil curry with brown rice",
            "fitness_tips": "Choose balanced meals, stay active, and prioritize recovery and hydration.",
        },
    }

    selected = plans.get(
        goal,
        plans["General Fitness"]
    )

    plan = {

        "goal": goal,

        "breakfast": selected["breakfast"],

        "morning_snack": selected["morning_snack"],

        "lunch": selected["lunch"],

        "evening_snack": selected["evening_snack"],

        "dinner": selected["dinner"],

        "water_recommendation":
            "Drink 2 to 3 liters of water daily",

        "fitness_tips": selected["fitness_tips"],

        "weight": weight,

        "height": height,

        "activity_level": activity_level,
        "calorie_target": calculate_daily_calorie_target(
            weight, height, age, gender, activity_level, goal
        ),
    }

    today = today_string()
    try:
        food_logs = list(
            db.food_logs.find({"user_id": user_id, "date": today}).sort("created_at", 1)
        )
    except PyMongoError:
        food_logs = []

    nutrition_totals = {
        key: round(sum(float(item.get(key, 0) or 0) for item in food_logs), 1)
        for key in ("calories", "protein", "carbohydrates", "fat")
    }
    calorie_progress = daily_goal_progress(
        nutrition_totals["calories"], plan["calorie_target"]
    )

    try:

        db.diet_plans.update_one(
            {
                "user_id": current_user_id()
            },
            {
                "$set": {
                    "user_id": current_user_id(),
                    "goal": goal,
                    "plan": plan,
                    "updated_at": datetime.utcnow(),
                }
            },
            upsert=True,
        )

    except PyMongoError:

        flash(
            "Diet plan could not be saved, but it is displayed below.",
            "warning"
        )

    return render_template(
        "diet.html",
        plan=plan,
        user=user,
        goal_options=allowed_goals,
        meals=meals,
        food_logs=food_logs,
        nutrition_totals=nutrition_totals,
        calorie_progress=calorie_progress,
        calories_remaining=max(
            0, plan["calorie_target"] - nutrition_totals["calories"]
        ),
    )


# ============================================================
# PROGRESS
# ============================================================

@app.route("/progress", methods=["GET", "POST"])
@login_required
@membership_required
def progress():

    user_id = current_user_id()

    if request.method == "POST":

        try:

            weight = float(
                request.form.get(
                    "weight",
                    0
                ) or 0
            )

            note = sanitize_string(
                request.form.get(
                    "note",
                    ""
                )
            )

            if weight <= 0:
                raise ValueError

            db.weight_progress.insert_one(
                {
                    "user_id": user_id,
                    "weight": weight,
                    "note": note,
                    "created_at": datetime.utcnow(),
                }
            )

            flash(
                "Weight progress recorded.",
                "success"
            )

        except (
            ValueError,
            TypeError
        ):

            flash(
                "Enter a valid weight.",
                "danger"
            )

        except PyMongoError:

            flash(
                "Unable to save weight progress.",
                "danger"
            )

        return redirect(
            url_for("progress")
        )

    history = get_user_weight_history(
        user_id
    )

    profile = get_user_profile(
        user_id
    )

    goal_weight = (
        profile.get(
            "goal_weight",
            profile.get("weight")
        )
        if profile
        else None
    )

    current = (
        history[-1].get(
            "weight",
            0
        )
        if history
        else (
            profile.get(
                "weight",
                0
            )
            if profile
            else 0
        )
    )

    previous = (
        history[-2].get("weight")
        if len(history) > 1
        else None
    )

    delta = calculate_weight_change(
        current,
        previous
    )

    progress_value = 0

    if goal_weight and current and goal_weight != 0:

        progress_value = round(
            (
                abs(
                    goal_weight - current
                )
                / abs(goal_weight)
            )
            * 100,
            1,
        )

    return render_template(
        "progress.html",
        history=history,
        current=current,
        goal_weight=goal_weight,
        delta=delta,
        progress_value=progress_value,
    )


# ============================================================
# PROGRESS CHART
# ============================================================

@app.route("/progress_chart")
@login_required
@membership_required
def progress_chart():

    return render_template(
        "progress_chart.html",
        history=get_user_weight_history()
    )


# ============================================================
# WATER TRACKER
# ============================================================

@app.route(
    "/water_tracker",
    methods=["GET", "POST"]
)
@login_required
def water_tracker():

    user_id = current_user_id()

    today = today_string()

    goal = 8

    if request.method == "POST":

        try:

            action = request.form.get(
                "action",
                "add"
            )

            glasses = max(
                1,
                int(
                    request.form.get(
                        "glasses",
                        1
                    ) or 1
                )
            )

            if action == "remove":
                glasses = -glasses

            elif action != "add":
                raise ValueError

            db.water_intake.insert_one(
                {
                    "user_id": user_id,
                    "date": today,
                    "glasses": glasses,
                    "created_at": datetime.utcnow(),
                }
            )

            flash(
                "Water update saved.",
                "success"
            )

        except (
            ValueError,
            TypeError
        ):

            flash(
                "Invalid glass count.",
                "danger"
            )

        except PyMongoError:

            flash(
                "Unable to save water update.",
                "danger"
            )

        return redirect(
            url_for("water_tracker")
        )

    try:

        records = list(
            db.water_intake.find(
                {
                    "user_id": user_id,
                    "date": today
                }
            ).sort(
                "created_at",
                -1
            )
        )

    except PyMongoError:

        records = []

    total = max(
        0,
        sum(
            int(
                record.get(
                    "glasses",
                    0
                ) or 0
            )
            for record in records
        ),
    )

    progress_value = daily_goal_progress(
        total,
        goal
    )

    return render_template(
        "water_tracker.html",
        total=total,
        goal=goal,
        progress=progress_value,
        records=records,
    )


# ============================================================
# CALORIES
# ============================================================

@app.route("/calories", methods=["GET", "POST"])
@login_required
def calories():

    estimate = 0

    if request.method == "POST":

        try:

            exercise = request.form.get(
                "exercise",
                "Running"
            )

            duration = float(
                request.form.get(
                    "duration",
                    0
                ) or 0
            )

            weight = float(
                request.form.get(
                    "weight",
                    0
                ) or 0
            )

            if (
                not exercise
                or duration <= 0
                or weight <= 0
            ):
                raise ValueError

            estimate = estimate_calories_burned(
                exercise,
                duration,
                weight
            )

            db.calories_logs.insert_one(
                {
                    "user_id": current_user_id(),
                    "exercise": exercise,
                    "duration": duration,
                    "weight": weight,
                    "estimated_calories": estimate,
                    "created_at": datetime.utcnow(),
                }
            )

            flash(
                "Estimated calories burned calculated.",
                "success"
            )

        except (
            ValueError,
            TypeError
        ):

            flash(
                "Please enter valid values.",
                "danger"
            )

        except PyMongoError:

            flash(
                "Unable to save calorie log.",
                "danger"
            )

    return render_template(
        "calories.html",
        estimate=estimate,
        exercises=EXERCISE_OPTIONS,
    )


# ============================================================
# DAILY GOAL
# ============================================================

@app.route(
    "/daily_goal",
    methods=["GET", "POST"]
)
@login_required
def daily_goal():

    user_id = current_user_id()

    today = today_string()

    if request.method == "POST":

        try:

            payload = {

                "user_id": user_id,

                "workout_goal": max(
                    1,
                    int(
                        request.form.get(
                            "workout_goal",
                            1
                        ) or 1
                    )
                ),

                "water_goal": max(
                    1,
                    int(
                        request.form.get(
                            "water_goal",
                            8
                        ) or 8
                    )
                ),

                "calories_goal": max(
                    1,
                    int(
                        request.form.get(
                            "calories_goal",
                            300
                        ) or 300
                    )
                ),

                "updated_at": datetime.utcnow(),
            }

            db.daily_goals.update_one(
                {
                    "user_id": user_id
                },
                {
                    "$set": payload
                },
                upsert=True,
            )

            flash(
                "Daily goals updated.",
                "success"
            )

        except (
            ValueError,
            TypeError
        ):

            flash(
                "Please enter valid goal values.",
                "danger"
            )

        except PyMongoError:

            flash(
                "Unable to save daily goals.",
                "danger"
            )

        return redirect(
            url_for("daily_goal")
        )

    try:

        goals = (
            db.daily_goals.find_one(
                {"user_id": user_id}
            )
            or {}
        )

        workouts_today = db.workouts.count_documents(
            {
                "user_id": user_id,
                "date": today
            }
        )

        water_records = list(
            db.water_intake.find(
                {
                    "user_id": user_id,
                    "date": today
                }
            )
        )

        start_today = datetime.utcnow().replace(
            hour=0,
            minute=0,
            second=0,
            microsecond=0
        )

        calories = sum(
            float(
                log.get(
                    "estimated_calories",
                    0
                ) or 0
            )
            for log in db.calories_logs.find(
                {
                    "user_id": user_id,
                    "created_at": {
                        "$gte": start_today
                    },
                }
            )
        )

    except PyMongoError:

        goals = {}

        workouts_today = 0

        water_records = []

        calories = 0

    goals = {

        "workout_goal": goals.get(
            "workout_goal",
            1
        ),

        "water_goal": goals.get(
            "water_goal",
            8
        ),

        "calories_goal": goals.get(
            "calories_goal",
            300
        ),
    }

    water_total = max(
        0,
        sum(
            int(
                record.get(
                    "glasses",
                    0
                ) or 0
            )
            for record in water_records
        ),
    )

    workout_pct = daily_goal_progress(
        workouts_today,
        goals["workout_goal"]
    )

    water_pct = daily_goal_progress(
        water_total,
        goals["water_goal"]
    )

    calories_pct = daily_goal_progress(
        calories,
        goals["calories_goal"]
    )

    return render_template(
        "daily_goal.html",
        goals=goals,
        workout_pct=workout_pct,
        water_pct=water_pct,
        calories_pct=calories_pct,
        workouts_today=workouts_today,
        water_total=water_total,
        calories=calories,
    )


# ============================================================
# WORKOUT CALENDAR
# ============================================================

@app.route("/workout_calendar")
@login_required
@membership_required
def workout_calendar():

    user_id = current_user_id()

    today = date.today()

    try:

        year = int(
            request.args.get(
                "year",
                today.year
            )
        )

        month = int(
            request.args.get(
                "month",
                today.month
            )
        )

    except (
        TypeError,
        ValueError
    ):

        year = today.year
        month = today.month

    while month < 1:
        month += 12
        year -= 1

    while month > 12:
        month -= 12
        year += 1

    minimum_date = date(
        today.year - 5,
        today.month,
        1
    )

    maximum_date = date(
        today.year + 5,
        today.month,
        1
    )

    selected_date = date(
        year,
        month,
        1
    )

    if selected_date < minimum_date:

        year = minimum_date.year
        month = minimum_date.month

    elif selected_date > maximum_date:

        year = maximum_date.year
        month = maximum_date.month

    selected_date = date(
        year,
        month,
        1
    )

    total_days = calendar.monthrange(
        year,
        month
    )[1]

    first_day = selected_date.weekday()

    calendar_month_name = selected_date.strftime(
        "%B %Y"
    )

    try:

        workouts = list(
            db.workouts.find(
                {
                    "user_id": user_id
                },
                {
                    "date": 1
                }
            )
        )

    except PyMongoError:

        workouts = []

    active_days = set()

    for workout_data in workouts:

        workout_date = workout_data.get(
            "date"
        )

        if not workout_date:
            continue

        try:

            if isinstance(
                workout_date,
                datetime
            ):

                workout_date_obj = (
                    workout_date.date()
                )

            else:

                workout_date_obj = datetime.strptime(
                    str(workout_date),
                    "%Y-%m-%d"
                ).date()

            if (
                workout_date_obj.year == year
                and workout_date_obj.month == month
            ):

                active_days.add(
                    workout_date_obj.day
                )

        except (
            ValueError,
            TypeError
        ):

            continue

    month_holidays = {}

    for day_number in range(
        1,
        total_days + 1
    ):

        key = (
            f"{year:04d}-"
            f"{month:02d}-"
            f"{day_number:02d}"
        )

        if key in HOLIDAYS:

            month_holidays[
                day_number
            ] = HOLIDAYS[key]

    if month == 1:

        previous_year = year - 1
        previous_month = 12

    else:

        previous_year = year
        previous_month = month - 1

    if month == 12:

        next_year = year + 1
        next_month = 1

    else:

        next_year = year
        next_month = month + 1

    previous_date = date(
        previous_year,
        previous_month,
        1
    )

    next_date = date(
        next_year,
        next_month,
        1
    )

    can_previous = (
        previous_date >= minimum_date
    )

    can_next = (
        next_date <= maximum_date
    )

    is_current_month = (
        year == today.year
        and month == today.month
    )

    return render_template(
        "workout_calendar.html",
        year=year,
        month=month,
        calendar_month_name=calendar_month_name,
        total_days=total_days,
        days_in_month=total_days,
        first_day=first_day,
        first_weekday=first_day,
        active_days=sorted(active_days),
        holidays=month_holidays,
        today=today,
        today_day=(
            today.day
            if is_current_month
            else 0
        ),
        is_current_month=is_current_month,
        previous_year=previous_year,
        previous_month=previous_month,
        next_year=next_year,
        next_month=next_month,
        can_previous=can_previous,
        can_next=can_next,
        remaining_days=(
            7 - (
                (
                    first_day
                    + total_days
                ) % 7
            )
        ) % 7,
    )


# ============================================================
# EXERCISE SEARCH
# ============================================================

@app.route(
    "/exercise_search",
    methods=["GET"]
)
@login_required
@membership_required
def exercise_search():

    query = sanitize_string(
        request.args.get(
            "q",
            ""
        )
    ).strip()

    category = sanitize_string(
        request.args.get(
            "category",
            ""
        )
    ).strip()

    difficulty = sanitize_string(
        request.args.get(
            "difficulty",
            ""
        )
    ).strip()

    results = EXERCISE_LIBRARY

    if query:

        query_lower = query.lower()

        results = [
            item
            for item in results
            if (
                query_lower
                in item["name"].lower()
            )
            or (
                query_lower
                in item["category"].lower()
            )
        ]

    if category:

        results = [
            item
            for item in results
            if item["category"] == category
        ]

    if difficulty:

        results = [
            item
            for item in results
            if item["difficulty"] == difficulty
        ]

    return render_template(
        "exercise_search.html",
        exercises=results,
        query=query,
        category=category,
        difficulty=difficulty,
    )


# ============================================================
# FORGOT PASSWORD
# ============================================================

@app.route(
    "/forgot_password",
    methods=["GET", "POST"]
)
def forgot_password():

    if request.method == "POST":

        email = sanitize_string(
            request.form.get(
                "email",
                ""
            )
        ).lower().strip()

        if not email:

            flash(
                "Please enter your email address.",
                "danger"
            )

            return render_template(
                "forgot_password.html"
            )

        if not is_valid_email(email):

            flash(
                "Please enter a valid email address.",
                "danger"
            )

            return render_template(
                "forgot_password.html"
            )

        try:

            user = db.users.find_one(
                {
                    "email": email
                }
            )

        except PyMongoError:

            flash(
                "MongoDB is unavailable. Please start MongoDB first.",
                "danger"
            )

            return render_template(
                "forgot_password.html"
            )

        if not user:

            flash(
                "No account found with that email.",
                "danger"
            )

            return render_template(
                "forgot_password.html"
            )

        # Store the user ID temporarily
        # for password reset
        session["reset_user_id"] = str(
            user["_id"]
        )

        return redirect(
            url_for("reset_password")
        )

    return render_template(
        "forgot_password.html"
    )


# ============================================================
# RESET PASSWORD
# ============================================================

@app.route(
    "/reset_password",
    methods=["GET", "POST"]
)
def reset_password():

    reset_user_id = safe_object_id(
        session.get(
            "reset_user_id"
        )
    )

    # No reset request
    if not reset_user_id:

        flash(
            "Reset request is invalid. Please try again.",
            "danger"
        )

        return redirect(
            url_for("forgot_password")
        )

    try:

        user = db.users.find_one(
            {
                "_id": reset_user_id
            }
        )

    except PyMongoError:

        flash(
            "MongoDB is unavailable. Please start MongoDB first.",
            "danger"
        )

        return redirect(
            url_for("forgot_password")
        )

    if not user:

        session.pop(
            "reset_user_id",
            None
        )

        flash(
            "Account not found. Please try again.",
            "danger"
        )

        return redirect(
            url_for("forgot_password")
        )

    # ========================================================
    # NEW PASSWORD SUBMISSION
    # ========================================================

    if request.method == "POST":

        new_password = request.form.get(
            "new_password",
            ""
        )

        confirm_password = request.form.get(
            "confirm_password",
            ""
        )

        # Password validation
        if not validate_password(
            new_password
        ):

            flash(
                "Password must be at least 6 characters long.",
                "danger"
            )

            return render_template(
                "reset_password.html",
                user=user
            )

        # Confirm password
        if new_password != confirm_password:

            flash(
                "New passwords do not match.",
                "danger"
            )

            return render_template(
                "reset_password.html",
                user=user
            )

        try:

            # Update password in MongoDB
            result = db.users.update_one(
                {
                    "_id": reset_user_id
                },
                {
                    "$set": {
                        "password_hash":
                            generate_password_hash(
                                new_password
                            )
                    }
                }
            )

            if result.matched_count == 0:

                flash(
                    "Password could not be changed. Please try again.",
                    "danger"
                )

                return render_template(
                    "reset_password.html",
                    user=user
                )

            # Clear reset session
            session.pop(
                "reset_user_id",
                None
            )

            flash(
                "Password reset successfully! "
                "Please login with your new password.",
                "success"
            )

            return redirect(
                url_for("login")
            )

        except PyMongoError:

            flash(
                "Unable to reset password. Please try again.",
                "danger"
            )

            return render_template(
                "reset_password.html",
                user=user
            )

    return render_template(
        "reset_password.html",
        user=user
    )


# ============================================================
# CHANGE PASSWORD
# ============================================================

@app.route(
    "/change_password",
    methods=["GET", "POST"]
)
@login_required
def change_password():

    if request.method == "POST":

        current_password = request.form.get(
            "current_password",
            ""
        )

        new_password = request.form.get(
            "new_password",
            ""
        )

        confirm_password = request.form.get(
            "confirm_password",
            ""
        )

        user = get_current_user()

        if (
            not user
            or not check_password_hash(
                user.get(
                    "password_hash",
                    ""
                ),
                current_password
            )
        ):

            flash(
                "Current password is incorrect.",
                "danger"
            )

            return render_template(
                "change_password.html"
            )

        if not validate_password(
            new_password
        ):

            flash(
                "New password must be at least 6 characters long.",
                "danger"
            )

            return render_template(
                "change_password.html"
            )

        if new_password != confirm_password:

            flash(
                "New passwords do not match.",
                "danger"
            )

            return render_template(
                "change_password.html"
            )

        db.users.update_one(
            {
                "_id": current_user_id()
            },
            {
                "$set": {
                    "password_hash":
                        generate_password_hash(
                            new_password
                        )
                }
            },
        )

        flash(
            "Password changed successfully.",
            "success"
        )

        return redirect(
            url_for("dashboard")
        )

    return render_template(
        "change_password.html"
    )


# ============================================================
# ADMIN LOGIN
# ============================================================

@app.route(
    "/admin_login",
    methods=["GET", "POST"]
)
def admin_login():

    if request.method == "POST":

        email = sanitize_string(
            request.form.get(
                "email",
                ""
            )
        ).lower().strip()

        password = request.form.get(
            "password",
            ""
        )

        try:

            user = db.users.find_one(
                {
                    "email": email,
                    "role": "admin"
                }
            )

        except PyMongoError:

            flash(
                "MongoDB is unavailable. Please start MongoDB first.",
                "danger"
            )

            return render_template(
                "admin_login.html"
            )

        if user and check_password_hash(
            user.get(
                "password_hash",
                ""
            ),
            password
        ):

            session.clear()

            session["user_id"] = str(
                user["_id"]
            )

            session["role"] = "admin"

            session["name"] = user.get(
                "name",
                "Admin"
            )

            flash(
                "Admin login successful.",
                "success"
            )

            return redirect(
                url_for("admin_dashboard")
            )

        flash(
            "Invalid admin credentials.",
            "danger"
        )

    return render_template(
        "admin_login.html"
    )


# ============================================================
# ADMIN
# ============================================================

@app.route("/admin")
@admin_required
def admin_redirect():

    return redirect(
        url_for("admin_dashboard")
    )


@app.route("/admin_dashboard")
@admin_required
def admin_dashboard():

    return render_template(
        "admin_dashboard.html",
        total_users=db.users.count_documents({}),
        total_admins=db.users.count_documents(
            {"role": "admin"}
        ),
        total_workouts=db.workouts.count_documents({}),
        total_diet_plans=db.diet_plans.count_documents({}),
        active_users=db.users.count_documents(
            {"role": "user"}
        ),
    )


@app.route("/admin_users")
@admin_required
def admin_users():

    users = list(
        db.users.find({}).sort(
            "created_at",
            -1
        )
    )

    return render_template(
        "admin_users.html",
        users=users
    )


@app.route(
    "/admin_user_details/<user_id>"
)
@admin_required
def admin_user_details(user_id):

    object_id = safe_object_id(
        user_id
    )

    if not object_id:

        flash(
            "Invalid user.",
            "danger"
        )

        return redirect(
            url_for("admin_users")
        )

    user = db.users.find_one(
        {
            "_id": object_id
        }
    )

    if not user:

        flash(
            "User not found.",
            "danger"
        )

        return redirect(
            url_for("admin_users")
        )

    workouts = list(
        db.workouts.find(
            {
                "user_id": object_id
            }
        ).sort(
            "date",
            -1
        )
    )

    profile = db.fitness_profiles.find_one(
        {
            "user_id": object_id
        }
    )

    weight_history = list(
        db.weight_progress.find(
            {
                "user_id": object_id
            }
        ).sort(
            "created_at",
            1
        )
    )

    return render_template(
        "admin_user_details.html",
        user=user,
        workouts=workouts,
        profile=profile,
        weight_history=weight_history,
    )


@app.route("/admin_workouts")
@admin_required
def admin_workouts():

    workouts = list(
        db.workouts.find({}).sort(
            "date",
            -1
        )
    )

    return render_template(
        "admin_workouts.html",
        workouts=workouts
    )


@app.route("/admin_diet")
@admin_required
def admin_diet():

    diet_plans = list(
        db.diet_plans.find({}).sort(
            "updated_at",
            -1
        )
    )

    return render_template(
        "admin_diet.html",
        diet_plans=diet_plans
    )


@app.route(
    "/admin_diet/add",
    methods=["POST"]
)
@admin_required
def admin_diet_add():

    goal = sanitize_string(
        request.form.get(
            "goal",
            "General Fitness"
        )
    )

    breakfast = sanitize_string(
        request.form.get(
            "breakfast",
            "Balanced breakfast"
        )
    )

    lunch = sanitize_string(
        request.form.get(
            "lunch",
            "Healthy lunch"
        )
    )

    dinner = sanitize_string(
        request.form.get(
            "dinner",
            "Nutritious dinner"
        )
    )

    db.diet_plans.insert_one(
        {
            "user_id": None,
            "goal": goal,
            "plan": {
                "goal": goal,
                "breakfast": breakfast,
                "lunch": lunch,
                "dinner": dinner,
            },
            "breakfast": breakfast,
            "lunch": lunch,
            "dinner": dinner,
            "updated_at": datetime.utcnow(),
        }
    )

    flash(
        "Diet plan added.",
        "success"
    )

    return redirect(
        url_for("admin_diet")
    )


@app.route(
    "/admin_diet/delete/<plan_id>",
    methods=["POST"]
)
@admin_required
def admin_diet_delete(plan_id):

    object_id = safe_object_id(
        plan_id
    )

    if not object_id:

        flash(
            "Invalid diet plan.",
            "danger"
        )

        return redirect(
            url_for("admin_diet")
        )

    try:

        result = db.diet_plans.delete_one(
            {
                "_id": object_id
            }
        )

        if result.deleted_count:

            flash(
                "Diet plan deleted.",
                "success"
            )

        else:

            flash(
                "Diet plan not found.",
                "danger"
            )

    except PyMongoError:

        flash(
            "Unable to delete diet plan.",
            "danger"
        )

    return redirect(
        url_for("admin_diet")
    )


@app.route(
    "/admin/users/delete/<user_id>",
    methods=["POST"]
)
@admin_required
def admin_delete_user(user_id):

    object_id = safe_object_id(
        user_id
    )

    if not object_id:

        flash(
            "Invalid user.",
            "danger"
        )

        return redirect(
            url_for("admin_users")
        )

    try:

        user = db.users.find_one(
            {
                "_id": object_id
            }
        )

        if not user:

            flash(
                "User not found.",
                "danger"
            )

            return redirect(
                url_for("admin_users")
            )

        if user.get("role") == "admin":

            flash(
                "Admin account cannot be deleted here.",
                "danger"
            )

            return redirect(
                url_for("admin_users")
            )

        db.users.delete_one(
            {
                "_id": object_id
            }
        )

        for collection_name in [
            "fitness_profiles",
            "workouts",
            "water_intake",
            "weight_progress",
            "diet_plans",
            "daily_goals",
            "calories_logs",
        ]:

            db[collection_name].delete_many(
                {
                    "user_id": object_id
                }
            )

        flash(
            "User deleted.",
            "success"
        )

    except PyMongoError:

        flash(
            "Unable to delete user.",
            "danger"
        )

    return redirect(
        url_for("admin_users")
    )


# ============================================================
# PDF REPORT
# ============================================================

@app.route("/report")
@login_required
@membership_required
def generate_report():

    if not mongo_available():

        flash(
            "MongoDB is unavailable. Please start MongoDB first.",
            "danger"
        )

        return redirect(
            url_for("dashboard")
        )

    user = get_current_user()

    profile = get_user_profile()

    workouts = get_user_workouts()

    weight_history = get_user_weight_history()

    user_id = current_user_id()

    water_records = list(
        db.water_intake.find(
            {
                "user_id": user_id
            }
        )
    )

    plan = (
        db.diet_plans.find_one(
            {
                "user_id": user_id
            }
        )
        or {}
    )

    workout_dates = parse_workout_dates(
        workouts
    )

    streak_current, streak_best = compute_streaks(
        workout_dates
    )

    buffer = BytesIO()

    pdf = canvas.Canvas(
        buffer,
        pagesize=letter
    )

    pdf.setTitle(
        "FitPulse Fitness Report"
    )

    pdf.setFont(
        "Helvetica-Bold",
        18
    )

    pdf.drawString(
        70,
        760,
        "FITPULSE FITNESS REPORT"
    )

    pdf.setFont(
        "Helvetica",
        11
    )

    name = (
        user.get("name", "N/A")
        if user
        else "N/A"
    )

    email = (
        user.get("email", "N/A")
        if user
        else "N/A"
    )

    pdf.drawString(
        70,
        730,
        f"User Name: {name}"
    )

    pdf.drawString(
        70,
        715,
        f"Email: {email}"
    )

    bmi_report = 0

    if profile:

        try:

            bmi_report = calculate_bmi(
                profile.get(
                    "weight",
                    0
                ),
                profile.get(
                    "height",
                    0
                ),
            )

        except (
            ValueError,
            TypeError,
            ZeroDivisionError
        ):

            bmi_report = 0

    current_report_weight = (
        weight_history[-1].get(
            "weight",
            "N/A"
        )
        if weight_history
        else (
            profile.get(
                "weight",
                "N/A"
            )
            if profile
            else "N/A"
        )
    )

    goal = (
        profile.get(
            "goal",
            "N/A"
        )
        if profile
        else "N/A"
    )

    activity = (
        profile.get(
            "activity_level",
            "N/A"
        )
        if profile
        else "N/A"
    )

    total_water_report = max(
        0,
        sum(
            int(
                r.get(
                    "glasses",
                    0
                ) or 0
            )
            for r in water_records
        ),
    )

    plan_goal = plan.get(
        "goal"
    )

    if not plan_goal:

        plan_goal = plan.get(
            "plan",
            {}
        ).get(
            "goal",
            "General Fitness"
        )

    report_lines = [

        f"BMI: {bmi_report}",

        f"Current Weight: {current_report_weight}",

        f"Fitness Goal: {goal}",

        f"Activity Level: {activity}",

        f"Total Workouts: {len(workouts)}",

        f"Workout Streak: {streak_current}",

        f"Best Streak: {streak_best}",

        f"Achievement: {achievement_for_workouts(len(workouts))}",

        f"Water Progress: {total_water_report}/8 glasses",

        f"Diet Recommendation: {plan_goal}",

        "Generated by FitPulse smart fitness tracker.",
    ]

    y = 700

    for line in report_lines:

        pdf.drawString(
            70,
            y,
            line
        )

        y -= 15

    pdf.save()

    buffer.seek(0)

    return send_file(
        buffer,
        mimetype="application/pdf",
        as_attachment=True,
        download_name="fitpulse-report.pdf"
    )


# ============================================================
# ERROR HANDLERS
# ============================================================

@app.errorhandler(404)
def page_not_found(error):

    return render_template(
        "404.html"
    ), 404


@app.errorhandler(500)
def internal_server_error(error):

    return render_template(
        "error.html",
        error_message=(
            "An unexpected server error occurred. "
            "Please check the terminal for the actual error."
        ),
    ), 500


# ============================================================
# RUN
# ============================================================

if __name__ == "__main__":
    if app.config["IS_PRODUCTION"]:
        from waitress import serve

        serve(
            app,
            host="0.0.0.0",
            port=int(os.getenv("PORT", "8000")),
        )
    else:
        app.run(
            host="127.0.0.1",
            port=int(os.getenv("PORT", "5000")),
            debug=app.config["DEBUG"],
        )