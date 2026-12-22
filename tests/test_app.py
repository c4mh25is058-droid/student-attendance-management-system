"""Comprehensive integration tests for Student Attendance Management System."""

import os
import tempfile
import unittest
from datetime import date, timedelta

from backend.app import create_app
from backend.database import create_connection


class AttendanceSystemTestCase(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "test_attendance.db")
        self.app = create_app({"TESTING": True, "DATABASE_PATH": self.db_path})
        self.client = self.app.test_client()

    def tearDown(self):
        self.temp_dir.cleanup()

    def login_teacher(self, identifier="teacher1", password="Password123"):
        return self.client.post(
            "/api/auth/teacher/login",
            json={"identifier": identifier, "password": password},
        )

    def login_student(self, usn="1CS23CS001", password="Student123"):
        return self.client.post(
            "/api/auth/student/login",
            json={"usn": usn, "password": password},
        )

    def test_public_pages_and_auth_guards(self):
        res_home = self.client.get("/")
        self.assertEqual(res_home.status_code, 200)
        self.assertIn(b"STUDENT ATTENDANCE MANAGEMENT SYSTEM", res_home.data)

        pub_sum = self.client.get("/api/public/summary")
        self.assertEqual(pub_sum.status_code, 200)
        self.assertEqual(pub_sum.get_json()["subjects"], 7)

        self.assertEqual(self.client.get("/teacher/login").status_code, 200)
        self.assertEqual(self.client.get("/student/login").status_code, 200)

        self.assertEqual(self.client.get("/teacher/dashboard").status_code, 302)
        self.assertEqual(self.client.get("/student/dashboard").status_code, 302)
        self.assertEqual(self.client.get("/api/teacher/overview").status_code, 401)
        self.assertEqual(self.client.get("/api/student/dashboard").status_code, 401)

    def test_seven_subjects_and_subject_crud(self):
        self.login_teacher()
        meta = self.client.get("/api/teacher/metadata").get_json()
        self.assertEqual(len(meta["subjects"]), 7)

        add_sub = self.client.post(
            "/api/teacher/subjects",
            json={"code": "CS599", "name": "Compiler Design", "department": "CSE", "semester": 5},
        )
        self.assertEqual(add_sub.status_code, 201)
        sub_id = add_sub.get_json()["subject"]["id"]

        del_sub = self.client.delete(f"/api/teacher/subjects/{sub_id}")
        self.assertEqual(del_sub.status_code, 200)

    def test_teacher_and_student_role_isolation(self):
        # Teacher login by email works and blocks student portal
        res = self.login_teacher("teacher@college.edu", "Password123")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(self.client.get("/teacher/dashboard").status_code, 200)
        self.assertEqual(self.client.get("/api/student/dashboard").status_code, 403)
        self.assertEqual(self.client.get("/student/dashboard").status_code, 302)

        # Student login works and blocks all teacher APIs/pages
        res = self.login_student("1CS23CS001", "Student123")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(self.client.get("/student/dashboard").status_code, 200)
        self.assertEqual(self.client.get("/api/teacher/students").status_code, 403)
        self.assertEqual(
            self.client.post("/api/teacher/students", json={"name": "Hack"}).status_code,
            403,
        )
        self.assertEqual(
            self.client.post("/api/teacher/attendance", json={}).status_code,
            403,
        )
        self.assertEqual(self.client.get("/teacher/dashboard").status_code, 302)

    def test_student_crud_search_filter_and_persistence(self):
        self.login_teacher()

        # Create student
        create_res = self.client.post(
            "/api/teacher/students",
            json={
                "name": "Test Student",
                "usn": "1CS23CS099",
                "email": "test99@student.edu",
                "department": "CSE",
                "semester": 5,
                "password": "Pass9999",
            },
        )
        self.assertEqual(create_res.status_code, 201)
        student_data = create_res.get_json()["student"]
        self.assertNotIn("password_hash", student_data)
        student_id = student_data["id"]

        # Duplicate USN rejected
        dup_res = self.client.post(
            "/api/teacher/students",
            json={
                "name": "Dup Student",
                "usn": "1CS23CS099",
                "email": "other@student.edu",
                "department": "CSE",
                "semester": 5,
                "password": "Pass9999",
            },
        )
        self.assertEqual(dup_res.status_code, 409)

        # Search by USN
        search_res = self.client.get("/api/teacher/students?search=1CS23CS099")
        self.assertEqual(search_res.status_code, 200)
        self.assertEqual(len(search_res.get_json()["students"]), 1)

        # Edit student
        edit_res = self.client.put(
            f"/api/teacher/students/{student_id}",
            json={
                "name": "Test Student Updated",
                "usn": "1CS23CS099",
                "email": "test99@student.edu",
                "department": "CSE",
                "semester": 5,
                "password": "",
            },
        )
        self.assertEqual(edit_res.status_code, 200)
        self.assertEqual(edit_res.get_json()["student"]["name"], "Test Student Updated")

        # Persistence across new app instance
        restarted_app = create_app({"TESTING": True, "DATABASE_PATH": self.db_path})
        restarted_client = restarted_app.test_client()
        restarted_client.post(
            "/api/auth/student/login",
            json={"usn": "1CS23CS099", "password": "Pass9999"},
        )
        dash = restarted_client.get("/api/student/dashboard")
        self.assertEqual(dash.status_code, 200)
        self.assertEqual(dash.get_json()["profile"]["name"], "Test Student Updated")

        # Delete student as teacher
        del_res = self.client.delete(f"/api/teacher/students/{student_id}")
        self.assertEqual(del_res.status_code, 200)

    def test_attendance_marking_duplicate_prevention_correction_and_percentage(self):
        self.login_teacher()

        # Find CS503 subject id (not seeded on today's date in seed.py)
        meta = self.client.get("/api/teacher/metadata").get_json()
        cs503 = next(s for s in meta["subjects"] if s["code"] == "CS503")
        today_str = date.today().isoformat()

        sheet = self.client.get(
            f"/api/teacher/attendance?department=CSE&semester=5&subject_id={cs503['id']}&date={today_str}"
        ).get_json()
        self.assertFalse(sheet["already_marked"])
        students = sheet["students"]
        self.assertGreaterEqual(len(students), 6)

        # Mark all Present except first student Absent
        records = [
            {
                "student_id": s["student_id"],
                "status": "Absent" if idx == 0 else "Present",
            }
            for idx, s in enumerate(students)
        ]

        save_res = self.client.post(
            "/api/teacher/attendance",
            json={
                "department": "CSE",
                "semester": 5,
                "subject_id": cs503["id"],
                "date": today_str,
                "records": records,
            },
        )
        self.assertEqual(save_res.status_code, 201)

        # Duplicate POST for same subject and date MUST fail with 409
        dup_post = self.client.post(
            "/api/teacher/attendance",
            json={
                "department": "CSE",
                "semester": 5,
                "subject_id": cs503["id"],
                "date": today_str,
                "records": records,
            },
        )
        self.assertEqual(dup_post.status_code, 409)

        # Future date rejected
        future_date = (date.today() + timedelta(days=2)).isoformat()
        future_res = self.client.post(
            "/api/teacher/attendance",
            json={
                "department": "CSE",
                "semester": 5,
                "subject_id": cs503["id"],
                "date": future_date,
                "records": records,
            },
        )
        self.assertEqual(future_res.status_code, 400)

        # Check student 1 (1CS23CS001) CS503 percentage before update
        self.login_student("1CS23CS001", "Student123")
        before_dash = self.client.get("/api/student/dashboard").get_json()
        cs503_before = next(s for s in before_dash["subjects"] if s["subject_code"] == "CS503")

        # Teacher corrects student 1's attendance on today_str from Absent -> Present
        self.login_teacher()
        corrected_records = [
            {"student_id": s["student_id"], "status": "Present"} for s in students
        ]
        upd_res = self.client.put(
            "/api/teacher/attendance",
            json={
                "department": "CSE",
                "semester": 5,
                "subject_id": cs503["id"],
                "date": today_str,
                "records": corrected_records,
            },
        )
        self.assertEqual(upd_res.status_code, 200)

        # Verify no duplicate rows exist in SQLite for (student_1, cs503, today_str)
        conn = create_connection(self.db_path)
        try:
            row_cnt = conn.execute(
                """
                SELECT COUNT(*) AS cnt
                FROM attendance
                WHERE student_id = ? AND subject_id = ? AND date = ?
                """,
                (students[0]["student_id"], cs503["id"], today_str),
            ).fetchone()["cnt"]
            self.assertEqual(row_cnt, 1)
        finally:
            conn.close()

        # Verify automatic percentage recalculation
        self.login_student("1CS23CS001", "Student123")
        after_dash = self.client.get("/api/student/dashboard").get_json()
        cs503_after = next(s for s in after_dash["subjects"] if s["subject_code"] == "CS503")
        self.assertEqual(cs503_after["total_classes"], cs503_before["total_classes"])
        self.assertEqual(cs503_after["present"], cs503_before["present"] + 1)
        expected_pct = round((cs503_after["present"] / cs503_after["total_classes"]) * 100, 1)
        self.assertEqual(cs503_after["attendance_percentage"], expected_pct)

    def test_student_shortage_warning_and_reports_csv(self):
        # 1CS23CS002 has <75% attendance in seed data
        self.login_student("1CS23CS002", "Student123")
        dash = self.client.get("/api/student/dashboard").get_json()
        self.assertTrue(dash["overview"]["is_below_threshold"])
        self.assertEqual(dash["overview"]["status_color"], "red")
        self.assertIsNotNone(dash["overview"]["warning_message"])

        # History endpoint scoped strictly to logged-in student
        hist = self.client.get("/api/student/history").get_json()
        self.assertGreater(len(hist["records"]), 0)

        # Teacher reports & CSV export
        self.login_teacher()
        self.assertEqual(self.client.get("/api/teacher/reports/overview").status_code, 200)
        self.assertEqual(self.client.get("/api/teacher/reports/daily").status_code, 200)
        self.assertEqual(self.client.get("/api/teacher/reports/monthly").status_code, 200)
        csv_res = self.client.get("/api/teacher/reports/export?type=subject")
        self.assertEqual(csv_res.status_code, 200)
        self.assertIn("text/csv", csv_res.content_type)
        self.assertIn(b"Subject Code", csv_res.data)


if __name__ == "__main__":
    unittest.main()
