"""Authentication helpers, password hashing, validation, and role guards."""

import re
from datetime import datetime
from functools import wraps
from flask import jsonify, redirect, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
USN_REGEX = re.compile(r"^[A-Za-z0-9_-]{4,24}$")


def hash_password(password: str) -> str:
    """Hash a plaintext password using Werkzeug's PBKDF2/scrypt implementation."""
    return generate_password_hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    """Verify a plaintext password against its stored hash."""
    if not password_hash or not password:
        return False
    return check_password_hash(password_hash, password)


def is_valid_email(email: str) -> bool:
    return bool(email and EMAIL_REGEX.match(email.strip()))


def is_valid_usn(usn: str) -> bool:
    return bool(usn and USN_REGEX.match(usn.strip()))


def parse_iso_date(date_str: str) -> str | None:
    """Validate YYYY-MM-DD date string and return normalized string or None."""
    if not date_str or not isinstance(date_str, str):
        return None
    cleaned = date_str.strip()
    try:
        parsed = datetime.strptime(cleaned, "%Y-%m-%d")
        return parsed.strftime("%Y-%m-%d")
    except ValueError:
        return None


def calculate_percentage(present: int, total: int) -> float:
    """Calculate attendance percentage rounded to 1 decimal place."""
    if total <= 0:
        return 0.0
    return round((present / total) * 100.0, 1)


def _is_api_request() -> bool:
    return request.path.startswith("/api/")


def teacher_required(view_func):
    """Ensure the current session belongs to an authenticated teacher."""
    @wraps(view_func)
    def wrapped(*args, **kwargs):
        if session.get("role") != "teacher" or not session.get("user_id"):
            if _is_api_request():
                return jsonify({
                    "error": "Unauthorized. Teacher login required."
                }), 401 if not session.get("role") else 403
            return redirect(url_for("pages.teacher_login"))
        return view_func(*args, **kwargs)
    return wrapped


def student_required(view_func):
    """Ensure the current session belongs to an authenticated student."""
    @wraps(view_func)
    def wrapped(*args, **kwargs):
        if session.get("role") != "student" or not session.get("user_id"):
            if _is_api_request():
                return jsonify({
                    "error": "Unauthorized. Student login required."
                }), 401 if not session.get("role") else 403
            return redirect(url_for("pages.student_login"))
        return view_func(*args, **kwargs)
    return wrapped
