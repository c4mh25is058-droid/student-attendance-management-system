"""Protected Teacher API routes for overview, student CRUD, attendance, and reports."""

import csv
import io
import sqlite3
from datetime import date
from flask import Blueprint, Response, jsonify, request, session
from backend.auth import (
    calculate_percentage,
    hash_password,
    is_valid_email,
    is_valid_usn,
    parse_iso_date,
    teacher_required,
)
from backend.database import get_db

teacher_bp = Blueprint("teacher", __name__, url_prefix="/api/teacher")


def _validate_student_payload(data: dict, require_password: bool = True):
    name = (data.get("name") or "").strip()
    usn = (data.get("usn") or "").strip().upper()
    email = (data.get("email") or "").strip().lower()
    department = (data.get("department") or "").strip().upper()
    password = data.get("password") or ""

    try:
        semester = int(data.get("semester"))
    except (TypeError, ValueError):
        semester = 0

    if not name or len(name) < 2:
        return None, "Student name must be at least 2 characters."
    if not is_valid_usn(usn):
        return None, "USN/Student ID must be 4-24 alphanumeric characters (or _ / -)."
    if not is_valid_email(email):
        return None, "Please enter a valid email address."
    if not department:
        return None, "Department is required."
    if semester < 1 or semester > 8:
        return None, "Semester must be between 1 and 8."
    if require_password and len(password) < 6:
        return None, "Password must be at least 6 characters long."
    if not require_password and password and len(password) < 6:
        return None, "New password must be at least 6 characters long."

    return {
        "name": name,
        "usn": usn,
        "email": email,
        "department": department,
        "semester": semester,
        "password": password,
    }, None


@teacher_bp.route("/metadata", methods=["GET"])
@teacher_required
def get_metadata():
    """Return departments, semesters, subjects, and current teacher info."""
    db = get_db()
    teacher = db.execute(
        "SELECT id, name, username, email, department FROM teachers WHERE id = ?",
        (session["user_id"],),
    ).fetchone()
    departments = [
        dict(row)
        for row in db.execute("SELECT code, name FROM departments ORDER BY code").fetchall()
    ]
    subjects = [
        dict(row)
        for row in db.execute(
            "SELECT id, code, name, department, semester FROM subjects ORDER BY department, semester, code"
        ).fetchall()
    ]
    return jsonify({
        "teacher": dict(teacher) if teacher else None,
        "departments": departments,
        "semesters": list(range(1, 9)),
        "subjects": subjects,
    })


@teacher_bp.route("/overview", methods=["GET"])
@teacher_required
def get_overview():
    """Return high-level KPIs and chart datasets for the Teacher overview dashboard."""
    db = get_db()
    today_str = date.today().isoformat()

    total_students = db.execute("SELECT COUNT(*) AS cnt FROM students").fetchone()["cnt"]
    total_classes = db.execute(
        "SELECT COUNT(*) AS cnt FROM (SELECT DISTINCT subject_id, date FROM attendance)"
    ).fetchone()["cnt"]

    overall_row = db.execute(
        """
        SELECT
            COUNT(*) AS total_records,
            SUM(CASE WHEN status = 'Present' THEN 1 ELSE 0 END) AS present_count,
            SUM(CASE WHEN status = 'Absent' THEN 1 ELSE 0 END) AS absent_count
        FROM attendance
        """
    ).fetchone()
    total_records = overall_row["total_records"] or 0
    present_count = overall_row["present_count"] or 0
    overall_pct = calculate_percentage(present_count, total_records)

    today_row = db.execute(
        """
        SELECT
            SUM(CASE WHEN status = 'Present' THEN 1 ELSE 0 END) AS present_today,
            SUM(CASE WHEN status = 'Absent' THEN 1 ELSE 0 END) AS absent_today
        FROM attendance
        WHERE date = ?
        """,
        (today_str,),
    ).fetchone()
    present_today = today_row["present_today"] or 0
    absent_today = today_row["absent_today"] or 0

    daily_rows = db.execute(
        """
        SELECT
            date,
            COUNT(*) AS total,
            SUM(CASE WHEN status = 'Present' THEN 1 ELSE 0 END) AS present,
            SUM(CASE WHEN status = 'Absent' THEN 1 ELSE 0 END) AS absent
        FROM attendance
        GROUP BY date
        ORDER BY date DESC
        LIMIT 10
        """
    ).fetchall()
    daily_trend = []
    for row in reversed(daily_rows):
        daily_trend.append({
            "date": row["date"],
            "present": row["present"] or 0,
            "absent": row["absent"] or 0,
            "total": row["total"] or 0,
            "percentage": calculate_percentage(row["present"] or 0, row["total"] or 0),
        })

    subject_rows = db.execute(
        """
        SELECT
            s.id,
            s.code,
            s.name,
            s.department,
            s.semester,
            COUNT(a.id) AS total_records,
            SUM(CASE WHEN a.status = 'Present' THEN 1 ELSE 0 END) AS present,
            SUM(CASE WHEN a.status = 'Absent' THEN 1 ELSE 0 END) AS absent
        FROM subjects s
        LEFT JOIN attendance a ON a.subject_id = s.id
        GROUP BY s.id
        HAVING COUNT(a.id) > 0
        ORDER BY s.department, s.semester, s.code
        """
    ).fetchall()
    subject_summary = []
    for row in subject_rows:
        tot = row["total_records"] or 0
        pres = row["present"] or 0
        ab = row["absent"] or 0
        subject_summary.append({
            "subject_id": row["id"],
            "code": row["code"],
            "name": row["name"],
            "department": row["department"],
            "semester": row["semester"],
            "total_records": tot,
            "present": pres,
            "absent": ab,
            "percentage": calculate_percentage(pres, tot),
        })

    low_rows = db.execute(
        """
        SELECT
            st.id,
            st.usn,
            st.name,
            st.department,
            st.semester,
            COUNT(a.id) AS total_classes,
            SUM(CASE WHEN a.status = 'Present' THEN 1 ELSE 0 END) AS present_classes
        FROM students st
        JOIN attendance a ON a.student_id = st.id
        GROUP BY st.id
        HAVING (CAST(SUM(CASE WHEN a.status = 'Present' THEN 1 ELSE 0 END) AS FLOAT) * 100.0 / COUNT(a.id)) < 75.0
        ORDER BY (CAST(SUM(CASE WHEN a.status = 'Present' THEN 1 ELSE 0 END) AS FLOAT) / COUNT(a.id)) ASC
        LIMIT 8
        """
    ).fetchall()
    low_attendance_students = [
        {
            "id": r["id"],
            "usn": r["usn"],
            "name": r["name"],
            "department": r["department"],
            "semester": r["semester"],
            "total_classes": r["total_classes"],
            "present_classes": r["present_classes"],
            "percentage": calculate_percentage(r["present_classes"], r["total_classes"]),
        }
        for r in low_rows
    ]

    recent_rows = db.execute(
        """
        SELECT
            a.date,
            s.id AS subject_id,
            s.code AS subject_code,
            s.name AS subject_name,
            s.department,
            s.semester,
            COUNT(a.id) AS total,
            SUM(CASE WHEN a.status = 'Present' THEN 1 ELSE 0 END) AS present,
            SUM(CASE WHEN a.status = 'Absent' THEN 1 ELSE 0 END) AS absent
        FROM attendance a
        JOIN subjects s ON s.id = a.subject_id
        GROUP BY a.date, s.id
        ORDER BY a.date DESC, s.code ASC
        LIMIT 8
        """
    ).fetchall()
    recent_sessions = [
        {
            "date": r["date"],
            "subject_id": r["subject_id"],
            "subject_code": r["subject_code"],
            "subject_name": r["subject_name"],
            "department": r["department"],
            "semester": r["semester"],
            "total": r["total"],
            "present": r["present"] or 0,
            "absent": r["absent"] or 0,
            "percentage": calculate_percentage(r["present"] or 0, r["total"] or 0),
        }
        for r in recent_rows
    ]

    return jsonify({
        "today_date": today_str,
        "total_students": total_students,
        "total_classes_conducted": total_classes,
        "overall_attendance_percentage": overall_pct,
        "present_today": present_today,
        "absent_today": absent_today,
        "daily_trend": daily_trend,
        "subject_summary": subject_summary,
        "low_attendance_students": low_attendance_students,
        "recent_sessions": recent_sessions,
    })


@teacher_bp.route("/subjects", methods=["POST"])
@teacher_required
def create_subject():
    """Create a new subject under a department and semester."""
    data = request.get_json(silent=True) or {}
    code = (data.get("code") or "").strip().upper()
    name = (data.get("name") or "").strip()
    department = (data.get("department") or "").strip().upper()
    try:
        semester = int(data.get("semester"))
    except (TypeError, ValueError):
        semester = 0

    if not code or len(code) < 3 or len(code) > 16:
        return jsonify({"error": "Subject code must be 3-16 characters."}), 400
    if not name or len(name) < 2:
        return jsonify({"error": "Subject name must be at least 2 characters."}), 400
    if not department:
        return jsonify({"error": "Department is required."}), 400
    if semester < 1 or semester > 8:
        return jsonify({"error": "Semester must be between 1 and 8."}), 400

    db = get_db()
    if not db.execute("SELECT 1 FROM departments WHERE code = ?", (department,)).fetchone():
        return jsonify({"error": "Selected department does not exist."}), 400

    try:
        cur = db.execute(
            "INSERT INTO subjects (code, name, department, semester) VALUES (?, ?, ?, ?)",
            (code, name, department, semester),
        )
        db.commit()
    except sqlite3.IntegrityError:
        return jsonify({"error": f"Subject code '{code}' already exists."}), 409

    created = db.execute(
        "SELECT id, code, name, department, semester FROM subjects WHERE id = ?",
        (cur.lastrowid,),
    ).fetchone()
    return jsonify({"message": "Subject added successfully.", "subject": dict(created)}), 201


@teacher_bp.route("/subjects/<int:subject_id>", methods=["DELETE"])
@teacher_required
def delete_subject(subject_id: int):
    """Delete a subject and its attendance records."""
    db = get_db()
    existing = db.execute("SELECT id, code, name FROM subjects WHERE id = ?", (subject_id,)).fetchone()
    if not existing:
        return jsonify({"error": "Subject not found."}), 404
    db.execute("DELETE FROM subjects WHERE id = ?", (subject_id,))
    db.commit()
    return jsonify({"message": f"Deleted subject {existing['code']} - {existing['name']}."})


@teacher_bp.route("/students", methods=["GET"])
@teacher_required
def list_students():
    """List students with optional search, department, and semester filters."""
    search = (request.args.get("search") or "").strip()
    department = (request.args.get("department") or "").strip().upper()
    semester = request.args.get("semester")

    query = """
        SELECT
            st.id,
            st.usn,
            st.name,
            st.email,
            st.department,
            st.semester,
            st.created_at,
            COUNT(a.id) AS total_classes,
            SUM(CASE WHEN a.status = 'Present' THEN 1 ELSE 0 END) AS present_classes,
            SUM(CASE WHEN a.status = 'Absent' THEN 1 ELSE 0 END) AS absent_classes
        FROM students st
        LEFT JOIN attendance a ON a.student_id = st.id
        WHERE 1 = 1
    """
    params = []

    if search:
        query += " AND (LOWER(st.name) LIKE LOWER(?) OR LOWER(st.usn) LIKE LOWER(?) OR LOWER(st.email) LIKE LOWER(?))"
        like = f"%{search}%"
        params.extend([like, like, like])
    if department:
        query += " AND st.department = ?"
        params.append(department)
    if semester:
        try:
            sem_int = int(semester)
            query += " AND st.semester = ?"
            params.append(sem_int)
        except ValueError:
            return jsonify({"error": "Invalid semester filter."}), 400

    query += " GROUP BY st.id ORDER BY st.department, st.semester, st.usn"

    db = get_db()
    rows = db.execute(query, params).fetchall()
    students = []
    for row in rows:
        tot = row["total_classes"] or 0
        pres = row["present_classes"] or 0
        ab = row["absent_classes"] or 0
        students.append({
            "id": row["id"],
            "usn": row["usn"],
            "name": row["name"],
            "email": row["email"],
            "department": row["department"],
            "semester": row["semester"],
            "created_at": row["created_at"],
            "total_classes": tot,
            "present_classes": pres,
            "absent_classes": ab,
            "attendance_percentage": calculate_percentage(pres, tot),
        })

    return jsonify({"students": students})


@teacher_bp.route("/students", methods=["POST"])
@teacher_required
def create_student():
    """Create a new student account."""
    data = request.get_json(silent=True) or {}
    parsed, err = _validate_student_payload(data, require_password=True)
    if err:
        return jsonify({"error": err}), 400

    db = get_db()
    dept = db.execute(
        "SELECT code FROM departments WHERE code = ?",
        (parsed["department"],),
    ).fetchone()
    if not dept:
        return jsonify({"error": "Selected department does not exist."}), 400

    try:
        cursor = db.execute(
            """
            INSERT INTO students (usn, name, email, department, semester, password_hash)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                parsed["usn"],
                parsed["name"],
                parsed["email"],
                parsed["department"],
                parsed["semester"],
                hash_password(parsed["password"]),
            ),
        )
        db.commit()
    except sqlite3.IntegrityError as exc:
        msg = str(exc).lower()
        if "usn" in msg:
            return jsonify({"error": f"USN '{parsed['usn']}' is already registered."}), 409
        if "email" in msg:
            return jsonify({"error": f"Email '{parsed['email']}' is already registered."}), 409
        return jsonify({"error": "Duplicate student record."}), 409

    created = db.execute(
        "SELECT id, usn, name, email, department, semester, created_at FROM students WHERE id = ?",
        (cursor.lastrowid,),
    ).fetchone()
    return jsonify({"message": "Student added successfully.", "student": dict(created)}), 201


@teacher_bp.route("/students/<int:student_id>", methods=["PUT"])
@teacher_required
def update_student(student_id: int):
    """Update an existing student's details."""
    db = get_db()
    existing = db.execute("SELECT id FROM students WHERE id = ?", (student_id,)).fetchone()
    if not existing:
        return jsonify({"error": "Student not found."}), 404

    data = request.get_json(silent=True) or {}
    parsed, err = _validate_student_payload(data, require_password=False)
    if err:
        return jsonify({"error": err}), 400

    dept = db.execute(
        "SELECT code FROM departments WHERE code = ?",
        (parsed["department"],),
    ).fetchone()
    if not dept:
        return jsonify({"error": "Selected department does not exist."}), 400

    try:
        if parsed["password"]:
            db.execute(
                """
                UPDATE students
                SET usn = ?, name = ?, email = ?, department = ?, semester = ?, password_hash = ?
                WHERE id = ?
                """,
                (
                    parsed["usn"],
                    parsed["name"],
                    parsed["email"],
                    parsed["department"],
                    parsed["semester"],
                    hash_password(parsed["password"]),
                    student_id,
                ),
            )
        else:
            db.execute(
                """
                UPDATE students
                SET usn = ?, name = ?, email = ?, department = ?, semester = ?
                WHERE id = ?
                """,
                (
                    parsed["usn"],
                    parsed["name"],
                    parsed["email"],
                    parsed["department"],
                    parsed["semester"],
                    student_id,
                ),
            )
        db.commit()
    except sqlite3.IntegrityError as exc:
        msg = str(exc).lower()
        if "usn" in msg:
            return jsonify({"error": f"USN '{parsed['usn']}' belongs to another student."}), 409
        if "email" in msg:
            return jsonify({"error": f"Email '{parsed['email']}' belongs to another student."}), 409
        return jsonify({"error": "Conflict updating student details."}), 409

    updated = db.execute(
        "SELECT id, usn, name, email, department, semester, created_at FROM students WHERE id = ?",
        (student_id,),
    ).fetchone()
    return jsonify({"message": "Student updated successfully.", "student": dict(updated)})


@teacher_bp.route("/students/<int:student_id>", methods=["DELETE"])
@teacher_required
def delete_student(student_id: int):
    """Delete a student and their associated attendance records."""
    db = get_db()
    existing = db.execute(
        "SELECT id, usn, name FROM students WHERE id = ?",
        (student_id,),
    ).fetchone()
    if not existing:
        return jsonify({"error": "Student not found."}), 404

    db.execute("DELETE FROM students WHERE id = ?", (student_id,))
    db.commit()
    return jsonify({"message": f"Deleted student {existing['name']} ({existing['usn']})."})


def _validate_attendance_session(db, data: dict):
    """Validate department, semester, subject, date, and attendance records payload."""
    department = (data.get("department") or "").strip().upper()
    date_str = parse_iso_date(data.get("date"))
    records = data.get("records")

    try:
        semester = int(data.get("semester"))
    except (TypeError, ValueError):
        return None, "Valid semester (1-8) is required."

    try:
        subject_id = int(data.get("subject_id"))
    except (TypeError, ValueError):
        return None, "Valid subject is required."

    if not department:
        return None, "Department is required."
    if semester < 1 or semester > 8:
        return None, "Semester must be between 1 and 8."
    if not date_str:
        return None, "Valid date in YYYY-MM-DD format is required."
    if date_str > date.today().isoformat():
        return None, "Attendance date cannot be in the future."
    if not isinstance(records, list) or len(records) == 0:
        return None, "At least one student attendance record is required."

    subject = db.execute(
        "SELECT id, code, name, department, semester FROM subjects WHERE id = ?",
        (subject_id,),
    ).fetchone()
    if not subject:
        return None, "Selected subject was not found."
    if subject["department"] != department or subject["semester"] != semester:
        return None, "Selected subject does not belong to the chosen department and semester."

    valid_students = {
        row["id"]: row
        for row in db.execute(
            "SELECT id, usn, name FROM students WHERE department = ? AND semester = ?",
            (department, semester),
        ).fetchall()
    }

    seen_student_ids = set()
    cleaned_records = []
    for rec in records:
        if not isinstance(rec, dict):
            return None, "Invalid record format."
        try:
            sid = int(rec.get("student_id"))
        except (TypeError, ValueError):
            return None, "Invalid student ID in attendance list."

        status = (rec.get("status") or "").strip().capitalize()
        if status not in ("Present", "Absent"):
            return None, "Attendance status must be 'Present' or 'Absent'."
        if sid in seen_student_ids:
            return None, "Duplicate student entry detected in attendance submission."
        if sid not in valid_students:
            return None, "One or more students do not belong to the selected department and semester."

        seen_student_ids.add(sid)
        cleaned_records.append({"student_id": sid, "status": status})

    return {
        "department": department,
        "semester": semester,
        "subject": dict(subject),
        "date": date_str,
        "records": cleaned_records,
    }, None


@teacher_bp.route("/attendance", methods=["GET"])
@teacher_required
def load_attendance_sheet():
    """Load students and any existing attendance records for (dept, sem, subject, date)."""
    department = (request.args.get("department") or "").strip().upper()
    date_str = parse_iso_date(request.args.get("date"))
    try:
        semester = int(request.args.get("semester"))
        subject_id = int(request.args.get("subject_id"))
    except (TypeError, ValueError):
        return jsonify({"error": "Department, semester, subject, and date are required."}), 400

    if not department or not date_str or semester < 1 or semester > 8:
        return jsonify({"error": "Invalid department, semester, or date."}), 400

    db = get_db()
    subject = db.execute(
        "SELECT id, code, name, department, semester FROM subjects WHERE id = ?",
        (subject_id,),
    ).fetchone()
    if not subject or subject["department"] != department or subject["semester"] != semester:
        return jsonify({"error": "Selected subject does not match department and semester."}), 400

    rows = db.execute(
        """
        SELECT
            st.id AS student_id,
            st.usn,
            st.name,
            st.email,
            a.id AS attendance_id,
            a.status AS existing_status,
            a.updated_at
        FROM students st
        LEFT JOIN attendance a
            ON a.student_id = st.id AND a.subject_id = ? AND a.date = ?
        WHERE st.department = ? AND st.semester = ?
        ORDER BY st.usn
        """,
        (subject_id, date_str, department, semester),
    ).fetchall()

    students = []
    already_marked = False
    for row in rows:
        if row["existing_status"] is not None:
            already_marked = True
        students.append({
            "student_id": row["student_id"],
            "usn": row["usn"],
            "name": row["name"],
            "email": row["email"],
            "attendance_id": row["attendance_id"],
            "status": row["existing_status"] or "Present",
            "recorded": row["existing_status"] is not None,
            "updated_at": row["updated_at"],
        })

    return jsonify({
        "department": department,
        "semester": semester,
        "subject": dict(subject),
        "date": date_str,
        "already_marked": already_marked,
        "students": students,
    })


@teacher_bp.route("/attendance", methods=["POST"])
@teacher_required
def save_attendance():
    """Create new attendance records while preventing duplicate entries."""
    db = get_db()
    data = request.get_json(silent=True) or {}
    parsed, err = _validate_attendance_session(db, data)
    if err:
        return jsonify({"error": err}), 400

    subject_id = parsed["subject"]["id"]
    date_str = parsed["date"]
    student_ids = [r["student_id"] for r in parsed["records"]]
    placeholders = ",".join("?" for _ in student_ids)

    existing = db.execute(
        f"""
        SELECT st.usn, st.name
        FROM attendance a
        JOIN students st ON st.id = a.student_id
        WHERE a.subject_id = ? AND a.date = ? AND a.student_id IN ({placeholders})
        LIMIT 1
        """,
        [subject_id, date_str, *student_ids],
    ).fetchone()

    if existing:
        return jsonify({
            "error": (
                f"Duplicate prevented: attendance is already recorded for {parsed['subject']['code']} "
                f"on {date_str} (e.g., {existing['usn']}). Use 'Update Attendance' to make corrections."
            )
        }), 409

    teacher_id = session["user_id"]
    try:
        db.executemany(
            """
            INSERT INTO attendance (student_id, subject_id, date, status, marked_by)
            VALUES (?, ?, ?, ?, ?)
            """,
            [
                (r["student_id"], subject_id, date_str, r["status"], teacher_id)
                for r in parsed["records"]
            ],
        )
        db.commit()
    except sqlite3.IntegrityError:
        db.rollback()
        return jsonify({"error": "Duplicate attendance record prevented."}), 409

    present_count = sum(1 for r in parsed["records"] if r["status"] == "Present")
    absent_count = len(parsed["records"]) - present_count

    return jsonify({
        "message": (
            f"Attendance saved for {parsed['subject']['code']} on {date_str} "
            f"({present_count} Present, {absent_count} Absent)."
        ),
        "present": present_count,
        "absent": absent_count,
    }), 201


@teacher_bp.route("/attendance", methods=["PUT"])
@teacher_required
def update_attendance():
    """Update or correct previously recorded attendance for a subject and date."""
    db = get_db()
    data = request.get_json(silent=True) or {}
    parsed, err = _validate_attendance_session(db, data)
    if err:
        return jsonify({"error": err}), 400

    subject_id = parsed["subject"]["id"]
    date_str = parsed["date"]
    teacher_id = session["user_id"]

    existing_count = db.execute(
        "SELECT COUNT(*) AS cnt FROM attendance WHERE subject_id = ? AND date = ?",
        (subject_id, date_str),
    ).fetchone()["cnt"]
    if existing_count == 0:
        return jsonify({
            "error": "No existing attendance session found for this subject and date. Use Save Attendance first."
        }), 404

    db.executemany(
        """
        INSERT INTO attendance (student_id, subject_id, date, status, marked_by, updated_at)
        VALUES (?, ?, ?, ?, ?, datetime('now'))
        ON CONFLICT(student_id, subject_id, date)
        DO UPDATE SET
            status = excluded.status,
            marked_by = excluded.marked_by,
            updated_at = datetime('now')
        """,
        [
            (r["student_id"], subject_id, date_str, r["status"], teacher_id)
            for r in parsed["records"]
        ],
    )
    db.commit()

    present_count = sum(1 for r in parsed["records"] if r["status"] == "Present")
    absent_count = len(parsed["records"]) - present_count

    return jsonify({
        "message": (
            f"Attendance updated for {parsed['subject']['code']} on {date_str} "
            f"({present_count} Present, {absent_count} Absent)."
        ),
        "present": present_count,
        "absent": absent_count,
    })


def _build_report_filters():
    department = (request.args.get("department") or "").strip().upper()
    semester = request.args.get("semester")
    subject_id = request.args.get("subject_id")

    conditions = ["1 = 1"]
    params = []
    if department:
        conditions.append("s.department = ?")
        params.append(department)
    if semester:
        try:
            conditions.append("s.semester = ?")
            params.append(int(semester))
        except ValueError:
            pass
    if subject_id:
        try:
            conditions.append("s.id = ?")
            params.append(int(subject_id))
        except ValueError:
            pass
    return " AND ".join(conditions), params


@teacher_bp.route("/reports/overview", methods=["GET"])
@teacher_required
def reports_overview():
    """Return subject-wise, student-wise, and monthly summary reports."""
    db = get_db()
    where_sql, params = _build_report_filters()

    subject_rows = db.execute(
        f"""
        SELECT
            s.id AS subject_id,
            s.code,
            s.name,
            s.department,
            s.semester,
            COUNT(DISTINCT a.date) AS total_classes,
            COUNT(a.id) AS total_records,
            SUM(CASE WHEN a.status = 'Present' THEN 1 ELSE 0 END) AS present,
            SUM(CASE WHEN a.status = 'Absent' THEN 1 ELSE 0 END) AS absent
        FROM subjects s
        LEFT JOIN attendance a ON a.subject_id = s.id
        WHERE {where_sql}
        GROUP BY s.id
        ORDER BY s.department, s.semester, s.code
        """,
        params,
    ).fetchall()

    subject_wise = []
    for r in subject_rows:
        tot_rec = r["total_records"] or 0
        pres = r["present"] or 0
        ab = r["absent"] or 0
        subject_wise.append({
            "subject_id": r["subject_id"],
            "code": r["code"],
            "name": r["name"],
            "department": r["department"],
            "semester": r["semester"],
            "total_classes": r["total_classes"] or 0,
            "total_records": tot_rec,
            "present": pres,
            "absent": ab,
            "percentage": calculate_percentage(pres, tot_rec),
        })

    # Student summary matching department/semester/subject filters
    stu_conds = ["1 = 1"]
    stu_params = []
    att_join_extra = ""
    dept = (request.args.get("department") or "").strip().upper()
    sem = request.args.get("semester")
    sub_id = request.args.get("subject_id")
    if dept:
        stu_conds.append("st.department = ?")
        stu_params.append(dept)
    if sem:
        try:
            stu_conds.append("st.semester = ?")
            stu_params.append(int(sem))
        except ValueError:
            pass
    if sub_id:
        try:
            att_join_extra = " AND a.subject_id = ?"
            stu_params.insert(0, int(sub_id))
        except ValueError:
            pass

    stu_rows = db.execute(
        f"""
        SELECT
            st.id,
            st.usn,
            st.name,
            st.email,
            st.department,
            st.semester,
            COUNT(a.id) AS total_classes,
            SUM(CASE WHEN a.status = 'Present' THEN 1 ELSE 0 END) AS present,
            SUM(CASE WHEN a.status = 'Absent' THEN 1 ELSE 0 END) AS absent
        FROM students st
        LEFT JOIN attendance a ON a.student_id = st.id {att_join_extra}
        WHERE {" AND ".join(stu_conds)}
        GROUP BY st.id
        ORDER BY st.department, st.semester, st.usn
        """,
        stu_params,
    ).fetchall()

    student_summary = []
    for r in stu_rows:
        tot = r["total_classes"] or 0
        pres = r["present"] or 0
        ab = r["absent"] or 0
        student_summary.append({
            "id": r["id"],
            "usn": r["usn"],
            "name": r["name"],
            "email": r["email"],
            "department": r["department"],
            "semester": r["semester"],
            "total_classes": tot,
            "present": pres,
            "absent": ab,
            "percentage": calculate_percentage(pres, tot),
        })

    return jsonify({
        "subject_wise": subject_wise,
        "student_summary": student_summary,
    })


@teacher_bp.route("/reports/student/<int:student_id>", methods=["GET"])
@teacher_required
def report_individual_student(student_id: int):
    """Return individual student's full attendance report."""
    db = get_db()
    student = db.execute(
        "SELECT id, usn, name, email, department, semester FROM students WHERE id = ?",
        (student_id,),
    ).fetchone()
    if not student:
        return jsonify({"error": "Student not found."}), 404

    subject_rows = db.execute(
        """
        SELECT
            s.id AS subject_id,
            s.code,
            s.name,
            COUNT(a.id) AS total_classes,
            SUM(CASE WHEN a.status = 'Present' THEN 1 ELSE 0 END) AS present,
            SUM(CASE WHEN a.status = 'Absent' THEN 1 ELSE 0 END) AS absent
        FROM subjects s
        LEFT JOIN attendance a ON a.subject_id = s.id AND a.student_id = ?
        WHERE s.department = ? AND s.semester = ?
        GROUP BY s.id
        ORDER BY s.code
        """,
        (student_id, student["department"], student["semester"]),
    ).fetchall()

    subjects = []
    tot_all = 0
    pres_all = 0
    for r in subject_rows:
        tot = r["total_classes"] or 0
        pres = r["present"] or 0
        ab = r["absent"] or 0
        tot_all += tot
        pres_all += pres
        subjects.append({
            "subject_id": r["subject_id"],
            "code": r["code"],
            "name": r["name"],
            "total_classes": tot,
            "present": pres,
            "absent": ab,
            "percentage": calculate_percentage(pres, tot),
        })

    history = [
        dict(r)
        for r in db.execute(
            """
            SELECT
                a.date,
                s.code AS subject_code,
                s.name AS subject_name,
                a.status
            FROM attendance a
            JOIN subjects s ON s.id = a.subject_id
            WHERE a.student_id = ?
            ORDER BY a.date DESC, s.code ASC
            """,
            (student_id,),
        ).fetchall()
    ]

    return jsonify({
        "student": dict(student),
        "overview": {
            "total_classes": tot_all,
            "present": pres_all,
            "absent": tot_all - pres_all,
            "percentage": calculate_percentage(pres_all, tot_all),
        },
        "subjects": subjects,
        "history": history,
    })


@teacher_bp.route("/reports/daily", methods=["GET"])
@teacher_required
def report_daily():
    """Return daily attendance records filtered by date, department, semester, and subject."""
    date_str = parse_iso_date(request.args.get("date")) or date.today().isoformat()
    department = (request.args.get("department") or "").strip().upper()
    semester = request.args.get("semester")
    subject_id = request.args.get("subject_id")

    conds = ["a.date = ?"]
    params = [date_str]
    if department:
        conds.append("st.department = ?")
        params.append(department)
    if semester:
        try:
            conds.append("st.semester = ?")
            params.append(int(semester))
        except ValueError:
            return jsonify({"error": "Invalid semester filter."}), 400
    if subject_id:
        try:
            conds.append("s.id = ?")
            params.append(int(subject_id))
        except ValueError:
            return jsonify({"error": "Invalid subject filter."}), 400

    db = get_db()
    rows = db.execute(
        f"""
        SELECT
            a.id,
            a.date,
            st.id AS student_id,
            st.usn,
            st.name AS student_name,
            st.department,
            st.semester,
            s.code AS subject_code,
            s.name AS subject_name,
            a.status
        FROM attendance a
        JOIN students st ON st.id = a.student_id
        JOIN subjects s ON s.id = a.subject_id
        WHERE {" AND ".join(conds)}
        ORDER BY s.code, st.usn
        """,
        params,
    ).fetchall()

    records = [dict(r) for r in rows]
    present = sum(1 for r in records if r["status"] == "Present")
    absent = len(records) - present

    return jsonify({
        "date": date_str,
        "summary": {
            "total": len(records),
            "present": present,
            "absent": absent,
            "percentage": calculate_percentage(present, len(records)),
        },
        "records": records,
    })


@teacher_bp.route("/reports/monthly", methods=["GET"])
@teacher_required
def report_monthly():
    """Return monthly attendance breakdown for YYYY-MM."""
    month = (request.args.get("month") or date.today().strftime("%Y-%m")).strip()
    if len(month) != 7 or month[4] != "-":
        return jsonify({"error": "Month must be in YYYY-MM format."}), 400

    department = (request.args.get("department") or "").strip().upper()
    semester = request.args.get("semester")
    subject_id = request.args.get("subject_id")

    conds = ["strftime('%Y-%m', a.date) = ?"]
    params = [month]
    if department:
        conds.append("st.department = ?")
        params.append(department)
    if semester:
        try:
            conds.append("st.semester = ?")
            params.append(int(semester))
        except ValueError:
            return jsonify({"error": "Invalid semester filter."}), 400
    if subject_id:
        try:
            conds.append("s.id = ?")
            params.append(int(subject_id))
        except ValueError:
            return jsonify({"error": "Invalid subject filter."}), 400

    where_clause = " AND ".join(conds)
    db = get_db()

    student_rows = db.execute(
        f"""
        SELECT
            st.id AS student_id,
            st.usn,
            st.name AS student_name,
            st.department,
            st.semester,
            COUNT(a.id) AS total_classes,
            SUM(CASE WHEN a.status = 'Present' THEN 1 ELSE 0 END) AS present,
            SUM(CASE WHEN a.status = 'Absent' THEN 1 ELSE 0 END) AS absent
        FROM attendance a
        JOIN students st ON st.id = a.student_id
        JOIN subjects s ON s.id = a.subject_id
        WHERE {where_clause}
        GROUP BY st.id
        ORDER BY st.department, st.semester, st.usn
        """,
        params,
    ).fetchall()

    students = []
    for r in student_rows:
        tot = r["total_classes"] or 0
        pres = r["present"] or 0
        students.append({
            "student_id": r["student_id"],
            "usn": r["usn"],
            "student_name": r["student_name"],
            "department": r["department"],
            "semester": r["semester"],
            "total_classes": tot,
            "present": pres,
            "absent": r["absent"] or 0,
            "percentage": calculate_percentage(pres, tot),
        })

    daily_rows = db.execute(
        f"""
        SELECT
            a.date,
            COUNT(a.id) AS total,
            SUM(CASE WHEN a.status = 'Present' THEN 1 ELSE 0 END) AS present,
            SUM(CASE WHEN a.status = 'Absent' THEN 1 ELSE 0 END) AS absent
        FROM attendance a
        JOIN students st ON st.id = a.student_id
        JOIN subjects s ON s.id = a.subject_id
        WHERE {where_clause}
        GROUP BY a.date
        ORDER BY a.date ASC
        """,
        params,
    ).fetchall()

    daily_breakdown = [
        {
            "date": r["date"],
            "total": r["total"] or 0,
            "present": r["present"] or 0,
            "absent": r["absent"] or 0,
            "percentage": calculate_percentage(r["present"] or 0, r["total"] or 0),
        }
        for r in daily_rows
    ]

    return jsonify({
        "month": month,
        "students": students,
        "daily_breakdown": daily_breakdown,
    })


@teacher_bp.route("/reports/export", methods=["GET"])
@teacher_required
def export_report_csv():
    """Export subject-wise, daily, monthly, or student attendance report as CSV."""
    report_type = (request.args.get("type") or "subject").strip().lower()
    output = io.StringIO()
    writer = csv.writer(output)
    filename = f"attendance_{report_type}_report.csv"

    if report_type == "daily":
        payload = report_daily().get_json()
        writer.writerow(["Date", "USN", "Student Name", "Department", "Semester", "Subject Code", "Subject Name", "Status"])
        for r in payload.get("records", []):
            writer.writerow([
                r["date"], r["usn"], r["student_name"], r["department"],
                r["semester"], r["subject_code"], r["subject_name"], r["status"]
            ])
        filename = f"daily_attendance_{payload.get('date', 'report')}.csv"

    elif report_type == "monthly":
        payload = report_monthly().get_json()
        writer.writerow(["Month", "USN", "Student Name", "Department", "Semester", "Total Classes", "Present", "Absent", "Attendance %"])
        for r in payload.get("students", []):
            writer.writerow([
                payload["month"], r["usn"], r["student_name"], r["department"],
                r["semester"], r["total_classes"], r["present"], r["absent"], f"{r['percentage']}%"
            ])
        filename = f"monthly_attendance_{payload.get('month', 'report')}.csv"

    elif report_type == "student":
        student_id = request.args.get("student_id")
        if not student_id:
            return jsonify({"error": "student_id is required for student export."}), 400
        resp = report_individual_student(int(student_id))
        if isinstance(resp, tuple):
            return resp
        payload = resp.get_json()
        st = payload["student"]
        writer.writerow(["Student", st["name"], "USN", st["usn"], "Department", st["department"], "Semester", st["semester"]])
        writer.writerow([])
        writer.writerow(["Subject Code", "Subject Name", "Total Classes", "Present", "Absent", "Attendance %"])
        for s in payload.get("subjects", []):
            writer.writerow([s["code"], s["name"], s["total_classes"], s["present"], s["absent"], f"{s['percentage']}%"])
        writer.writerow([])
        writer.writerow(["Date", "Subject Code", "Subject Name", "Status"])
        for h in payload.get("history", []):
            writer.writerow([h["date"], h["subject_code"], h["subject_name"], h["status"]])
        filename = f"student_attendance_{st['usn']}.csv"

    else:
        payload = reports_overview().get_json()
        writer.writerow(["Subject Code", "Subject Name", "Department", "Semester", "Classes Conducted", "Total Records", "Present", "Absent", "Attendance %"])
        for s in payload.get("subject_wise", []):
            writer.writerow([
                s["code"], s["name"], s["department"], s["semester"],
                s["total_classes"], s["total_records"], s["present"], s["absent"], f"{s['percentage']}%"
            ])
        filename = "subject_attendance_report.csv"

    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )
