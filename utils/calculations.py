from datetime import datetime


def calculate_bmi(weight, height_cm):
    if not weight or not height_cm:
        return 0.0
    height_m = height_cm / 100
    if height_m <= 0:
        return 0.0
    return round(weight / (height_m ** 2), 2)


def bmi_category(bmi):
    if bmi < 18.5:
        return 'Underweight'
    if bmi < 25:
        return 'Normal Weight'
    if bmi < 30:
        return 'Overweight'
    return 'Obesity'


def compute_streaks(workout_dates):
    if not workout_dates:
        return 0, 0

    unique_dates = sorted({d.date().isoformat() for d in workout_dates})
    current_streak = 0
    best_streak = 0
    previous = None

    for each_date in unique_dates:
        day = datetime.strptime(each_date, '%Y-%m-%d').date()
        if previous is None:
            current_streak = 1
        else:
            delta = (day - previous).days
            if delta == 1:
                current_streak += 1
            elif delta > 1:
                current_streak = 1
        best_streak = max(best_streak, current_streak)
        previous = day

    if unique_dates:
        today = datetime.now().date()
        latest = datetime.strptime(unique_dates[-1], '%Y-%m-%d').date()
        if (today - latest).days <= 1:
            current_streak = current_streak
        else:
            current_streak = 0

    return current_streak, best_streak


def achievement_for_workouts(count):
    if count >= 100:
        return 'Fitness Legend'
    if count >= 50:
        return 'Gym Warrior'
    if count >= 20:
        return 'Fitness Pro'
    if count >= 10:
        return 'Fitness Warrior'
    if count >= 5:
        return 'Fitness Beginner'
    if count >= 1:
        return 'First Workout'
    return 'No Achievements Yet'


def estimate_calories_burned(exercise, duration_minutes, weight_kg):
    exercise = (exercise or '').lower()
    rates = {
        'push ups': 8,
        'squats': 7,
        'bench press': 6,
        'running': 10,
        'pull ups': 9,
        'cycling': 8,
        'plank': 4,
        'deadlift': 9,
    }
    rate = rates.get(exercise, 6)
    calories = (rate * duration_minutes * weight_kg) / 30
    return round(calories, 2)


def daily_goal_progress(current, goal):
    if goal <= 0:
        return 0
    return min(100, round((current / goal) * 100, 1))


def calculate_daily_calorie_target(weight_kg, height_cm, age, gender, activity_level, goal):
    activity_multipliers = {
        'Sedentary': 1.2,
        'Lightly Active': 1.375,
        'Moderately Active': 1.55,
        'Very Active': 1.725,
    }
    goal_adjustments = {
        'Weight Loss': -300,
        'Weight Gain': 300,
        'Build Muscle': 200,
    }

    weight_kg = float(weight_kg or 70)
    height_cm = float(height_cm or 170)
    age = int(age or 30)
    age = min(max(age, 15), 100)
    gender_offset = {
        'Male': 5,
        'Female': -161,
    }.get(gender, -78)

    bmr = (10 * weight_kg) + (6.25 * height_cm) - (5 * age) + gender_offset
    maintenance = bmr * activity_multipliers.get(activity_level, 1.55)
    target = maintenance + goal_adjustments.get(goal, 0)
    return max(1200, int(round(target / 50) * 50))


def calculate_weight_change(current_weight, previous_weight):
    if previous_weight is None:
        return 0.0
    return round(current_weight - previous_weight, 2)
