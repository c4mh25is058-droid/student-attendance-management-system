"""Flask application factory for Student Attendance Management System."""

from flask import Flask, jsonify
from backend.config import Config, STATIC_DIR, TEMPLATE_DIR
from backend.database import close_db, init_db
from backend.routes_pages import pages_bp
from backend.routes_student import student_bp
from backend.routes_teacher import teacher_bp
from backend.seed import seed_database


def create_app(test_config: dict | None = None) -> Flask:
    """Create and configure the Flask application instance."""
    app = Flask(
        __name__,
        template_folder=TEMPLATE_DIR,
        static_folder=STATIC_DIR,
    )
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)

    init_db(app.config["DATABASE_PATH"])
    seed_database(app.config["DATABASE_PATH"])

    app.teardown_appcontext(close_db)

    app.register_blueprint(pages_bp)
    app.register_blueprint(teacher_bp)
    app.register_blueprint(student_bp)

    @app.errorhandler(404)
    def handle_404(err):
        return jsonify({"error": "Resource not found."}), 404

    @app.errorhandler(405)
    def handle_405(err):
        return jsonify({"error": "Method not allowed."}), 405

    return app
