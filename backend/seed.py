"""Database seeding with sample departments, teachers, subjects, students, and attendance."""

from datetime import date, timedelta
from backend.auth import hash_password
from backend.database import create_connection


def seed_database(db_path: str) -> None:
    """Seed initial sample data only if teachers table is empty."""
    conn = create_connection(db_path)
    try:
        existing_teacher = conn.execute("SELECT COUNT(*) AS cnt FROM teachers").fetchone()
        if existing_teacher and existing_teacher["cnt"] > 0:
            return

        departments = [
            ("CSE", "Computer Science & Engineering"),
            ("ISE", "Information Science & Engineering"),
            ("ECE", "Electronics & Communication Engineering"),
            ("ME", "Mechanical Engineering"),
        ]
        conn.executemany(
            "INSERT OR IGNORE INTO departments (code, name) VALUES (?, ?)",
            departments,
        )

        teachers = [
            (
                "Prof. Rajesh Kumar",
                "teacher1",
                "teacher@college.edu",
                "CSE",
                hash_password("Password123"),
            ),
            (
                "Dr. Ananya Sharma",
                "ananya",
                "ananya@college.edu",
                "ECE",
                hash_password("Password123"),
            ),
        ]
        conn.executemany(
            """
            INSERT INTO teachers (name, username, email, department, password_hash)
            VALUES (?, ?, ?, ?, ?)
            """,
            teachers,
        )
        teacher_id = conn.execute(
            "SELECT id FROM teachers WHERE username = 'teacher1'"
        ).fetchone()["id"]

        subjects = [
            ("CS501", "Database Management Systems", "CSE", 5),
            ("CS502", "Computer Networks", "CSE", 5),
            ("CS503", "Operating Systems", "CSE", 5),
            ("CS504", "Software Engineering", "CSE", 5),
            ("CS301", "Data Structures & Algorithms", "CSE", 3),
            ("IS501", "Web Technologies", "ISE", 5),
            ("EC501", "Microcontrollers", "ECE", 5),
        ]
        conn.executemany(
            """
            INSERT INTO subjects (code, name, department, semester)
            VALUES (?, ?, ?, ?)
            """,
            subjects,
        )

        student_pw = hash_password("Student123")
        students = [
            ("1CS23CS001", "Aarav Patel", "aarav@student.edu", "CSE", 5, student_pw),
            ("1CS23CS002", "Priya Nair", "priya@student.edu", "CSE", 5, student_pw),
            ("1CS23CS003", "Rohan Verma", "rohan@student.edu", "CSE", 5, student_pw),
            ("1CS23CS004", "Sneha Reddy", "sneha@student.edu", "CSE", 5, student_pw),
            ("1CS23CS005", "Karthik Rao", "karthik@student.edu", "CSE", 5, student_pw),
            ("1CS23CS006", "Meera Iyer", "meera@student.edu", "CSE", 5, student_pw),
            ("1CS24CS007", "Vikram Singh", "vikram@student.edu", "CSE", 3, student_pw),
            ("1CS24CS008", "Divya Menon", "divya@student.edu", "CSE", 3, student_pw),
            ("1IS23IS001", "Nikhil Joshi", "nikhil@student.edu", "ISE", 5, student_pw),
            ("1EC23EC001", "Kavya Deshmukh", "kavya@student.edu", "ECE", 5, student_pw),
        ]
        conn.executemany(
            """
            INSERT INTO students (usn, name, email, department, semester, password_hash)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            students,
        )

        subject_rows = conn.execute("SELECT id, code, department, semester FROM subjects").fetchall()
        subject_map = {row["code"]: row for row in subject_rows}

        student_rows = conn.execute("SELECT id, usn, department, semester FROM students").fetchall()
        student_map = {row["usn"]: row for row in student_rows}

        today = date.today()
        # Generate recent class dates up to today (excluding Sundays)
        class_dates: list[date] = []
        cursor = today
        while len(class_dates) < 12:
            if cursor.weekday() != 6:
                class_dates.append(cursor)
            cursor -= timedelta(days=1)
        class_dates.reverse()

        attendance_rows = []
        cse5_students = [
            "1CS23CS001",
            "1CS23CS002",
            "1CS23CS003",
            "1CS23CS004",
            "1CS23CS005",
            "1CS23CS006",
        ]
        cse5_subjects = ["CS501", "CS502", "CS503", "CS504"]

        for d_idx, class_date in enumerate(class_dates):
            date_str = class_date.isoformat()
            # On today's date, seed 2 subjects so teacher can still test marking CS503/CS504 fresh if desired
            active_subjects = cse5_subjects[:2] if class_date == today else cse5_subjects
            for s_idx, sub_code in enumerate(active_subjects):
                sub_id = subject_map[sub_code]["id"]
                for stu_idx, usn in enumerate(cse5_students):
                    stu_id = student_map[usn]["id"]
                    if usn == "1CS23CS001":
                        # ~88% attendance (green)
                        status = "Absent" if (d_idx + s_idx) % 9 == 4 else "Present"
                    elif usn == "1CS23CS002":
                        # ~62% attendance (red warning)
                        status = "Absent" if (d_idx + s_idx) % 3 == 0 else "Present"
                    elif usn == "1CS23CS004":
                        # ~70% attendance (red warning)
                        status = "Absent" if (d_idx + s_idx) % 3 == 1 else "Present"
                    else:
                        status = "Absent" if (d_idx + s_idx + stu_idx) % 7 == 0 else "Present"

                    attendance_rows.append((stu_id, sub_id, date_str, status, teacher_id))

        # Seed CSE Sem 3 records
        for d_idx, class_date in enumerate(class_dates[:8]):
            date_str = class_date.isoformat()
            sub_id = subject_map["CS301"]["id"]
            for stu_idx, usn in enumerate(["1CS24CS007", "1CS24CS008"]):
                stu_id = student_map[usn]["id"]
                status = "Absent" if (d_idx + stu_idx) % 6 == 0 else "Present"
                attendance_rows.append((stu_id, sub_id, date_str, status, teacher_id))

        # Seed ISE & ECE records
        for d_idx, class_date in enumerate(class_dates[:8]):
            date_str = class_date.isoformat()
            for sub_code, usn in [("IS501", "1IS23IS001"), ("EC501", "1EC23EC001")]:
                status = "Absent" if d_idx % 5 == 0 else "Present"
                attendance_rows.append(
                    (student_map[usn]["id"], subject_map[sub_code]["id"], date_str, status, teacher_id)
                )

        conn.executemany(
            """
            INSERT OR IGNORE INTO attendance (student_id, subject_id, date, status, marked_by)
            VALUES (?, ?, ?, ?, ?)
            """,
            attendance_rows,
        )
        conn.commit()
    finally:
        conn.close()
