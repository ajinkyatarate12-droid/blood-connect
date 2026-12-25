import os
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, render_template
from flask_login import current_user

load_dotenv()

from config import Config
from extensions import csrf, db, login_manager
from services.notification_service import get_unread_count


def create_app(config_class=Config) -> Flask:
    """Create and configure the BloodConnect 2.0 Flask application."""
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(config_class)

    # Ensure instance folder exists for SQLite database
    Path(app.instance_path).mkdir(parents=True, exist_ok=True)

    # Initialize extensions
    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)

    # Register Blueprints
    from routes.admin import admin_bp
    from routes.auth import auth_bp
    from routes.blood_bank import blood_bank_bp
    from routes.donor import donor_bp
    from routes.hospital import hospital_bp
    from routes.notifications import notifications_bp
    from routes.public import public_bp

    app.register_blueprint(public_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(donor_bp)
    app.register_blueprint(blood_bank_bp)
    app.register_blueprint(hospital_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(notifications_bp)

    # Register security headers
    @app.after_request
    def apply_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response

    # Context processor for shared template values
    @app.context_processor
    def inject_globals():
        unread = 0
        if current_user.is_authenticated:
            try:
                unread = get_unread_count(current_user.id)
            except Exception:
                unread = 0
        return {
            "app_name": app.config.get("APP_NAME", "BloodConnect"),
            "app_tagline": app.config.get(
                "APP_TAGLINE", "Connecting Donors, Blood Banks and Hospitals."
            ),
            "current_year": datetime.now(timezone.utc).year,
            "unread_notifications_count": unread,
        }

    # Error handlers
    @app.errorhandler(403)
    def forbidden_error(error):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found_error(error):
        return render_template("errors/404.html"), 404

    @app.errorhandler(500)
    def internal_error(error):
        db.session.rollback()
        return render_template("errors/500.html"), 500

    # CLI commands for initializing tables & seeding demo database (SQLite or Supabase Postgres)
    @app.cli.command("init-db")
    def init_db_command():
        db.create_all()
        print("BloodConnect 2.0 database tables initialized.")

    @app.cli.command("seed")
    def seed_command():
        from seed import seed_database

        seed_database()
        print("BloodConnect 2.0 demonstration database seeded.")

    return app


app = create_app()

if __name__ == "__main__":
    with app.app_context():
        db.create_all()
        from models import User

        if User.query.count() == 0:
            from seed import seed_database

            seed_database()
    debug_mode = os.environ.get("FLASK_DEBUG", "0") == "1"
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5001)), debug=debug_mode)
