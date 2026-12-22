"""Entry point for running the Student Attendance Management System locally."""

from backend.app import create_app

app = create_app()

if __name__ == "__main__":
    print("Starting Student Attendance Management System at http://127.0.0.1:5000")
    app.run(host="127.0.0.1", port=5000, debug=True)
