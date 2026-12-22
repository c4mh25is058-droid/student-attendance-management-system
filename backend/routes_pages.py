"""HTML page routes and authentication endpoints for Teacher and Student portals."""

from flask import Blueprint, jsonify, redirect, render_template, request, session, url_for
from backend.auth import calculate_percentage, student_required, teacher_required, verify_password
from backend.database import get_db

pages_bp = Blueprint("pages", __name__)


def _get_public_summary(db) -> dict:
    """Fetch non-sensitive aggregate counts for the home page."""
    departments = db.execute("SELECT COUNT(*) AS cnt FROM departments").fetchone()["cnt"]
    subjects = db.execute("SELECT COUNT(*) AS cnt FROM subjects").fetchone()["cnt"]
    students = db.execute("SELECT COUNT(*) AS cnt FROM students").fetchone()["cnt"]
    classes_conducted = db.execute(
        "SELECT COUNT(*) AS cnt FROM (SELECT DISTINCT subject_id, date FROM attendance)"
    ).fetchone()["cnt"]
    att_row = db.execute(
        """
        SELECT
            COUNT(*) AS total,
            SUM(CASE WHEN status = 'Present' THEN 1 ELSE 0 END) AS present
        FROM attendance
        """
    ).fetchone()
    overall_percentage = calculate_percentage(att_row["present"] or 0, att_row["total"] or 0)
    return {
        "departments": departments,
        "subjects": subjects,
        "students": students,
        "classes_conducted": classes_conducted,
        "overall_percentage": overall_percentage,
    }


@pages_bp.route("/")
def home():
    """Render the public landing page with live summary counts."""
    db = get_db()
    summary = _get_public_summary(db)
    return render_template(
        "index.html",
        role=session.get("role"),
        user_name=session.get("name"),
        summary=summary,
    )


@pages_bp.route("/api/public/summary", methods=["GET"])
def public_summary():
    """Return non-sensitive aggregate system counts."""
    return jsonify(_get_public_summary(get_db()))


@pages_bp.route("/teacher/login", methods=["GET"])
def teacher_login():
    """Render the Teacher login page or redirect if already authenticated."""
    if session.get("role") == "teacher" and session.get("user_id"):
        return redirect(url_for("pages.teacher_dashboard"))
    return render_template("teacher_login.html")


@pages_bp.route("/student/login", methods=["GET"])
def student_login():
    """Render the Student login page or redirect if already authenticated."""
    if session.get("role") == "student" and session.get("user_id"):
        return redirect(url_for("pages.student_dashboard"))
    return render_template("student_login.html")


@pages_bp.route("/teacher/dashboard")
@teacher_required
def teacher_dashboard():
    """Render the protected Teacher dashboard."""
    return render_template("teacher_dashboard.html")


@pages_bp.route("/student/dashboard")
@student_required
def student_dashboard():
    """Render the protected Student dashboard."""
    return render_template("student_dashboard.html")


@pages_bp.route("/logout")
def logout_page():
    """Log out the current user and redirect to the landing page."""
    session.clear()
    return redirect(url_for("pages.home"))


@pages_bp.route("/api/auth/teacher/login", methods=["POST"])
def api_teacher_login():
    """Authenticate a teacher using username or email and password."""
    data = request.get_json(silent=True) or {}
    identifier = (data.get("identifier") or data.get("username") or "").strip()
    password = data.get("password") or ""

    if not identifier or not password:
        return jsonify({"error": "Username/email and password are required."}), 400

    db = get_db()
    teacher = db.execute(
        """
        SELECT id, name, username, email, department, password_hash
        FROM teachers
        WHERE LOWER(username) = LOWER(?) OR LOWER(email) = LOWER(?)
        """,
        (identifier, identifier),
    ).fetchone()

    if not teacher or not verify_password(teacher["password_hash"], password):
        return jsonify({"error": "Invalid teacher credentials."}), 401

    session.clear()
    session["role"] = "teacher"
    session["user_id"] = teacher["id"]
    session["name"] = teacher["name"]
    session["username"] = teacher["username"]

    return jsonify({
        "message": "Login successful.",
        "redirect": url_for("pages.teacher_dashboard"),
        "user": {
            "id": teacher["id"],
            "name": teacher["name"],
            "username": teacher["username"],
            "email": teacher["email"],
            "department": teacher["department"],
            "role": "teacher",
        },
    })


@pages_bp.route("/api/auth/student/login", methods=["POST"])
def api_student_login():
    """Authenticate a student using USN/Student ID and password."""
    data = request.get_json(silent=True) or {}
    usn = (data.get("usn") or "").strip().upper()
    password = data.get("password") or ""

    if not usn or not password:
        return jsonify({"error": "USN/Student ID and password are required."}), 400

    db = get_db()
    student = db.execute(
        """
        SELECT id, usn, name, email, department, semester, password_hash
        FROM students
        WHERE UPPER(usn) = ?
        """,
        (usn,),
    ).fetchone()

    if not student or not verify_password(student["password_hash"], password):
        return jsonify({"error": "Invalid USN/Student ID or password."}), 401

    session.clear()
    session["role"] = "student"
    session["user_id"] = student["id"]
    session["name"] = student["name"]
    session["usn"] = student["usn"]

    return jsonify({
        "message": "Login successful.",
        "redirect": url_for("pages.student_dashboard"),
        "user": {
            "id": student["id"],
            "usn": student["usn"],
            "name": student["name"],
            "email": student["email"],
            "department": student["department"],
            "semester": student["semester"],
            "role": "student",
        },
    })


@pages_bp.route("/api/auth/logout", methods=["POST"])
def api_logout():
    """Clear the active session."""
    session.clear()
    return jsonify({"message": "Logged out successfully.", "redirect": url_for("pages.home")})
