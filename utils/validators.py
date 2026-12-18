import re
from email.utils import parseaddr


def is_valid_email(email):
    if not email or not isinstance(email, str):
        return False
    return bool(re.match(r"^[A-Za-z0-9_.+-]+@[A-Za-z0-9-]+\.[A-Za-z0-9.-]+$", email.strip()))


def sanitize_string(value):
    if value is None:
        return ""
    return str(value).strip()


def validate_password(password):
    return isinstance(password, str) and len(password) >= 6
