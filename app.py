import os
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash, abort
from werkzeug.security import generate_password_hash, check_password_hash
from database import init_db, get_db, seed_demo_data
from services import analyze_skill_gaps, recommend_courses, calculate_progress

def create_app(test_config=None):
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=os.environ.get("SECRET_KEY", "dev-change-this-secret"),
        DATABASE=os.environ.get("DATABASE_PATH", os.path.join(app.instance_path, "learning.db")),
    )
    if test_config:
        app.config.update(test_config)
    os.makedirs(os.path.dirname(app.config["DATABASE"]), exist_ok=True)
    init_db(app.config["DATABASE"])
    if app.config.get("SEED_DEMO", True):
        seed_demo_data(app.config["DATABASE"])

    def login_required(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if "user_id" not in session:
                return redirect(url_for("login"))
            return fn(*args, **kwargs)
        return wrapper

    def roles_required(*roles):
        def decorator(fn):
            @wraps(fn)
            def wrapper(*args, **kwargs):
                if "user_id" not in session:
                    return redirect(url_for("login"))
                if session.get("role") not in roles:
                    abort(403)
                return fn(*args, **kwargs)
            return wrapper
        return decorator

    @app.context_processor
    def inject_user():
        return {"current_user": session.get("name"), "current_role": session.get("role")}

    @app.route("/")
    def index():
        if "user_id" in session:
            return redirect(url_for("dashboard"))
        return render_template("index.html")

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")
            db = get_db(app.config["DATABASE"])
            user = db.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
            db.close()
            if user and check_password_hash(user["password_hash"], password):
                session.update(user_id=user["id"], name=user["name"], role=user["role"])
                return redirect(url_for("dashboard"))
            flash("Invalid email or password.", "error")
        return render_template("login.html")

    @app.route("/logout")
    def logout():
        session.clear()
        return redirect(url_for("index"))

    @app.route("/dashboard")
    @login_required
    def dashboard():
        db = get_db(app.config["DATABASE"])
        learner_id = session["user_id"]
        learner = db.execute("SELECT * FROM users WHERE id=?", (learner_id,)).fetchone()
        skills = db.execute("""SELECT s.name, ls.level FROM learner_skills ls
                               JOIN skills s ON s.id=ls.skill_id WHERE ls.learner_id=? ORDER BY s.name""",
                            (learner_id,)).fetchall()
        roles = db.execute("SELECT * FROM target_roles ORDER BY title").fetchall()
        courses = db.execute("SELECT * FROM courses ORDER BY title").fetchall()
        enrollments = db.execute("""SELECT e.id, e.status, e.score, e.completed_at, c.title, c.skill_id,
                                    s.name AS skill_name FROM enrollments e JOIN courses c ON c.id=e.course_id
                                    JOIN skills s ON s.id=c.skill_id WHERE e.learner_id=? ORDER BY c.title""",
                                 (learner_id,)).fetchall()
        db.close()
        target = next((r for r in roles if learner["target_role_id"] == r["id"]), None)
        gaps = analyze_skill_gaps(skills, target["id"] if target else None, app.config["DATABASE"])
        progress = calculate_progress(enrollments)
        return render_template("dashboard.html", learner=learner, skills=skills, roles=roles,
                               target=target, gaps=gaps, courses=courses, enrollments=enrollments,
                               progress=progress)

    @app.route("/profile", methods=["GET", "POST"])
    @login_required
    def profile():
        db = get_db(app.config["DATABASE"])
        if request.method == "POST":
            name = request.form.get("name", "").strip()
            target_role_id = request.form.get("target_role_id") or None
            if not name:
                flash("Name is required.", "error")
            else:
                db.execute("UPDATE users SET name=?, target_role_id=? WHERE id=?",
                           (name, target_role_id, session["user_id"]))
                db.execute("DELETE FROM learner_skills WHERE learner_id=?", (session["user_id"],))
                for skill_id in request.form.getlist("skill_ids"):
                    level = request.form.get(f"level_{skill_id}", "Beginner")
                    db.execute("INSERT OR REPLACE INTO learner_skills(learner_id, skill_id, level) VALUES(?,?,?)",
                               (session["user_id"], skill_id, level))
                db.commit()
                session["name"] = name
                flash("Profile updated.", "success")
                db.close()
                return redirect(url_for("dashboard"))
        learner = db.execute("SELECT * FROM users WHERE id=?", (session["user_id"],)).fetchone()
        skills = db.execute("SELECT * FROM skills ORDER BY name").fetchall()
        selected = {r["skill_id"]: r["level"] for r in db.execute(
            "SELECT skill_id, level FROM learner_skills WHERE learner_id=?", (session["user_id"],)).fetchall()}
        roles = db.execute("SELECT * FROM target_roles ORDER BY title").fetchall()
        db.close()
        return render_template("profile.html", learner=learner, skills=skills, selected=selected, roles=roles)

    @app.route("/courses")
    @login_required
    def courses():
        db = get_db(app.config["DATABASE"])
        rows = db.execute("""SELECT c.*, s.name AS skill_name FROM courses c
                             JOIN skills s ON s.id=c.skill_id ORDER BY s.name, c.title""").fetchall()
        enrolled = {r["course_id"] for r in db.execute(
            "SELECT course_id FROM enrollments WHERE learner_id=?", (session["user_id"],)).fetchall()}
        db.close()
        return render_template("courses.html", courses=rows, enrolled=enrolled)

    @app.route("/enroll/<int:course_id>", methods=["POST"])
    @login_required
    def enroll(course_id):
        db = get_db(app.config["DATABASE"])
        course = db.execute("SELECT id FROM courses WHERE id=?", (course_id,)).fetchone()
        if not course:
            db.close()
            abort(404)
        db.execute("INSERT OR IGNORE INTO enrollments(learner_id, course_id) VALUES(?,?)",
                   (session["user_id"], course_id))
        db.commit()
        db.close()
        flash("Course added to your learning plan.", "success")
        return redirect(url_for("courses"))

    @app.route("/enrollment/<int:enrollment_id>/complete", methods=["POST"])
    @login_required
    def complete_course(enrollment_id):
        score = request.form.get("score", type=int)
        if score is None or not 0 <= score <= 100:
            flash("Assessment score must be between 0 and 100.", "error")
            return redirect(url_for("dashboard"))
        db = get_db(app.config["DATABASE"])
        result = db.execute("UPDATE enrollments SET status='Completed', score=?, completed_at=CURRENT_TIMESTAMP WHERE id=? AND learner_id=?",
                            (score, enrollment_id, session["user_id"]))
        db.commit()
        db.close()
        if result.rowcount == 0:
            abort(404)
        flash("Progress saved.", "success")
        return redirect(url_for("dashboard"))

    @app.route("/report")
    @login_required
    def report():
        db = get_db(app.config["DATABASE"])
        learner = db.execute("SELECT * FROM users WHERE id=?", (session["user_id"],)).fetchone()
        target = db.execute("SELECT * FROM target_roles WHERE id=?", (learner["target_role_id"],)).fetchone() if learner["target_role_id"] else None
        skills = db.execute("""SELECT s.name, ls.level FROM learner_skills ls JOIN skills s ON s.id=ls.skill_id
                               WHERE ls.learner_id=? ORDER BY s.name""", (session["user_id"],)).fetchall()
        enrollments = db.execute("""SELECT e.*, c.title, s.name AS skill_name FROM enrollments e
                                    JOIN courses c ON c.id=e.course_id JOIN skills s ON s.id=c.skill_id
                                    WHERE e.learner_id=? ORDER BY c.title""", (session["user_id"],)).fetchall()
        db.close()
        gaps = analyze_skill_gaps(skills, target["id"] if target else None, app.config["DATABASE"])
        return render_template("report.html", learner=learner, target=target, skills=skills,
                               gaps=gaps, enrollments=enrollments, progress=calculate_progress(enrollments))

    @app.route("/manage")
    @roles_required("trainer", "admin")
    def manage():
        db = get_db(app.config["DATABASE"])
        learners = db.execute("SELECT id, name, email FROM users WHERE role='learner' ORDER BY name").fetchall()
        roles = db.execute("SELECT * FROM target_roles ORDER BY title").fetchall()
        courses = db.execute("""SELECT c.title, s.name AS skill_name FROM courses c JOIN skills s ON s.id=c.skill_id
                                ORDER BY c.title""").fetchall()
        db.close()
        return render_template("manage.html", learners=learners, roles=roles, courses=courses)

    return app

app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=False)
