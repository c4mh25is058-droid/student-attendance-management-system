# STUDENT ATTENDANCE MANAGEMENT SYSTEM

A full-stack web application built with **Python Flask**, **SQLite**, **HTML5/CSS3**, **Bootstrap 5**, **JavaScript**, and **Chart.js** featuring separate **Teacher** and **Student** portals.

## Features

- **Home Page (`/`)**: Modern blue-and-white landing page with Teacher Login and Student Login portals.
- **Teacher Portal (`/teacher/login`, `/teacher/dashboard`)**:
  - **Overview**: Total students, total classes conducted, overall attendance %, today's present/absent counts, charts, and <75% alert list.
  - **Manage Students**: Add, edit, delete (with confirmation), search by name/USN, and filter by department and semester.
  - **Manage Attendance**: Mark Present/Absent by department, semester, subject, and date; prevents duplicate attendance for `(student, subject, date)`; supports editing/correcting previously recorded attendance.
  - **Attendance Reports**: Subject-wise, individual student, daily, and monthly reports with interactive Chart.js charts, CSV export, and print support.
- **Student Portal (`/student/login`, `/student/dashboard`)**:
  - **Profile & Overview**: Total classes conducted, attended, absent, overall attendance percentage with progress bar.
  - **Status Alert**: Green badge/bar for `>= 75%`, red badge/bar with warning message for `< 75%`.
  - **Subject-wise Table & Chart**: Live calculations from SQLite records.
  - **Attendance History**: Read-only daily records with subject and date filters.

## Project Structure

```text
├── .vscode/
│   ├── launch.json
│   └── tasks.json
├── backend/
│   ├── __init__.py
│   ├── app.py
│   ├── auth.py
│   ├── config.py
│   ├── database.py
│   ├── routes_pages.py
│   ├── routes_student.py
│   ├── routes_teacher.py
│   └── seed.py
├── database/
│   └── attendance.db
├── frontend/
│   ├── static/
│   │   ├── css/style.css
│   │   ├── js/
│   │   │   ├── common.js
│   │   │   ├── student.js
│   │   │   └── teacher.js
│   │   └── vendor/
│   │       ├── bootstrap.bundle.min.js
│   │       ├── bootstrap.min.css
│   │       └── chart.umd.min.js
│   └── templates/
│       ├── index.html
│       ├── student_dashboard.html
│       ├── student_login.html
│       ├── teacher_dashboard.html
│       └── teacher_login.html
├── tests/
│   └── test_app.py
├── requirements.txt
└── run.py
```

## How to Run Locally in VS Code

1. Open this folder in VS Code.
2. Run the app using the virtual environment:
   ```powershell
   .\.venv\Scripts\python.exe run.py
   ```
   Or press **F5** in VS Code using the configured `"Run Student Attendance System"` launch configuration.
3. Open your browser to: **http://127.0.0.1:5000**

## Demo Credentials

### Teacher Account
- **Username / Email**: `teacher1` or `teacher@college.edu`
- **Password**: `Password123`

### Student Accounts
- **High Attendance (>= 75% Green)**: USN `1CS23CS001` | Password `Student123`
- **Low Attendance (< 75% Red Warning)**: USN `1CS23CS002` | Password `Student123`

## Deploy to Render

This repository includes [render.yaml](render.yaml) and [Procfile](Procfile) with `gunicorn` in [requirements.txt](requirements.txt).

- **Build Command**: `pip install -r requirements.txt`
- **Start Command**: `gunicorn run:app --bind 0.0.0.0:$PORT`
- **One-click Blueprint URL**: `https://render.com/deploy?repo=https://github.com/c4mh25is058-droid/student-attendance-management-system`
