import os
import calendar
from datetime import datetime, timedelta


def ensure_reports_dir():
    directory = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'reports')
    os.makedirs(directory, exist_ok=True)
    return directory


def month_calendar(workout_dates):
    now = datetime.now()
    days = {}
    for d in workout_dates:
        if hasattr(d, 'date'):
            key = d.date().isoformat()
        else:
            key = str(d).split('T')[0]
        days[key] = True
    return now.month, now.year, days


def get_user_workout_dates(workouts):
    return [datetime.strptime(workout['date'], '%Y-%m-%d') for workout in workouts if 'date' in workout]


def get_this_month_workouts(workouts):
    month = datetime.now().month
    year = datetime.now().year
    return [w for w in workouts if datetime.strptime(w['date'], '%Y-%m-%d').month == month and datetime.strptime(w['date'], '%Y-%m-%d').year == year]
