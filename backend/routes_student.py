"""Protected Student API routes (strictly read-only, scoped to the logged-in student)."""

from flask import Blueprint, jsonify, request, session
from backend.auth import calculate_percentage, parse_iso_date, student_required
from backend.database import get_db

student_bp = Blueprint("student", __name__, url_prefix="/api/student")


@student_bp.route("/dashboard", methods=["GET"])
@student_required
def get_student_dashboard():
    """Return the logged-in student's profile, overall attendance, and subject-wise table."""
    student_id = session["user_id"]
    db = get_db()

    student = db.execute(
        """
        SELECT id, usn, name, email, department, semester, created_at
        FROM students
        WHERE id = ?
        """,
        (student_id,),
    ).fetchone()
    if not student:
        return jsonify({"error": "Student record not found."}), 404

    subject_rows = db.execute(
        """
        SELECT
            s.id AS subject_id,
            s.code AS subject_code,
            s.name AS subject_name,
            COUNT(a.id) AS total_classes,
            SUM(CASE WHEN a.status = 'Present' THEN 1 ELSE 0 END) AS present_classes,
            SUM(CASE WHEN a.status = 'Absent' THEN 1 ELSE 0 END) AS absent_classes
        FROM subjects s
        LEFT JOIN attendance a
            ON a.subject_id = s.id AND a.student_id = ?
        WHERE s.department = ? AND s.semester = ?
        GROUP BY s.id
        ORDER BY s.code
        """,
        (student_id, student["department"], student["semester"]),
    ).fetchall()

    subjects = []
    total_classes = 0
    total_present = 0
    total_absent = 0

    for row in subject_rows:
        tot = row["total_classes"] or 0
        pres = row["present_classes"] or 0
        ab = row["absent_classes"] or 0
        pct = calculate_percentage(pres, tot)
        total_classes += tot
        total_present += pres
        total_absent += ab
        subjects.append({
            "subject_id": row["subject_id"],
            "subject_code": row["subject_code"],
            "subject_name": row["subject_name"],
            "total_classes": tot,
            "present": pres,
            "absent": ab,
            "attendance_percentage": pct,
            "status_color": "green" if (tot == 0 or pct >= 75.0) else "red",
        })

    overall_pct = calculate_percentage(total_present, total_classes)
    is_below_threshold = total_classes > 0 and overall_pct < 75.0

    return jsonify({
        "profile": dict(student),
        "overview": {
            "total_classes": total_classes,
            "present_classes": total_present,
            "absent_classes": total_absent,
            "attendance_percentage": overall_pct,
            "status_color": "red" if is_below_threshold else "green",
            "is_below_threshold": is_below_threshold,
            "warning_message": (
                f"Attendance Warning: Your overall attendance is {overall_pct}%, which is below the required 75% minimum."
                if is_below_threshold
                else None
            ),
        },
        "subjects": subjects,
    })


@student_bp.route("/history", methods=["GET"])
@student_required
def get_student_history():
    """Return daily attendance history for the logged-in student only."""
    student_id = session["user_id"]
    subject_id = request.args.get("subject_id")
    exact_date = parse_iso_date(request.args.get("date"))
    from_date = parse_iso_date(request.args.get("from_date"))
    to_date = parse_iso_date(request.args.get("to_date"))

    conds = ["a.student_id = ?"]
    params = [student_id]

    if subject_id:
        try:
            conds.append("a.subject_id = ?")
            params.append(int(subject_id))
        except ValueError:
            return jsonify({"error": "Invalid subject filter."}), 400
    if exact_date:
        conds.append("a.date = ?")
        params.append(exact_date)
    if from_date:
        conds.append("a.date >= ?")
        params.append(from_date)
    if to_date:
        conds.append("a.date <= ?")
        params.append(to_date)

    db = get_db()
    rows = db.execute(
        f"""
        SELECT
            a.id,
            a.date,
            s.id AS subject_id,
            s.code AS subject_code,
            s.name AS subject_name,
            a.status
        FROM attendance a
        JOIN subjects s ON s.id = a.subject_id
        WHERE {" AND ".join(conds)}
        ORDER BY a.date DESC, s.code ASC
        """,
        params,
    ).fetchall()

    records = [dict(r) for r in rows]
    present_count = sum(1 for r in records if r["status"] == "Present")

    return jsonify({
        "summary": {
            "total": len(records),
            "present": present_count,
            "absent": len(records) - present_count,
            "percentage": calculate_percentage(present_count, len(records)),
        },
        "records": records,
    })
