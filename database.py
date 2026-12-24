import sqlite3
from pathlib import Path

SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS users (
 id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, email TEXT UNIQUE NOT NULL,
 password_hash TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('learner','trainer','admin')),
 target_role_id INTEGER, FOREIGN KEY(target_role_id) REFERENCES target_roles(id)
);
CREATE TABLE IF NOT EXISTS skills (
 id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE NOT NULL
);
CREATE TABLE IF NOT EXISTS target_roles (
 id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT UNIQUE NOT NULL, description TEXT
);
CREATE TABLE IF NOT EXISTS role_skills (
 role_id INTEGER NOT NULL, skill_id INTEGER NOT NULL, required_level TEXT DEFAULT 'Beginner',
 PRIMARY KEY(role_id, skill_id), FOREIGN KEY(role_id) REFERENCES target_roles(id),
 FOREIGN KEY(skill_id) REFERENCES skills(id)
);
CREATE TABLE IF NOT EXISTS learner_skills (
 learner_id INTEGER NOT NULL, skill_id INTEGER NOT NULL, level TEXT NOT NULL,
 PRIMARY KEY(learner_id, skill_id), FOREIGN KEY(learner_id) REFERENCES users(id) ON DELETE CASCADE,
 FOREIGN KEY(skill_id) REFERENCES skills(id)
);
CREATE TABLE IF NOT EXISTS courses (
 id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, description TEXT,
 skill_id INTEGER NOT NULL, duration_hours INTEGER DEFAULT 2, content_url TEXT,
 FOREIGN KEY(skill_id) REFERENCES skills(id)
);
CREATE TABLE IF NOT EXISTS enrollments (
 id INTEGER PRIMARY KEY AUTOINCREMENT, learner_id INTEGER NOT NULL, course_id INTEGER NOT NULL,
 status TEXT NOT NULL DEFAULT 'In Progress' CHECK(status IN ('In Progress','Completed')),
 score INTEGER CHECK(score IS NULL OR (score BETWEEN 0 AND 100)), completed_at TEXT,
 UNIQUE(learner_id, course_id), FOREIGN KEY(learner_id) REFERENCES users(id) ON DELETE CASCADE,
 FOREIGN KEY(course_id) REFERENCES courses(id)
);
"""

def get_db(path):
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def init_db(path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    db = get_db(path)
    db.executescript(SCHEMA)
    db.commit()
    db.close()

def seed_demo_data(path):
    from werkzeug.security import generate_password_hash
    db = get_db(path)
    if db.execute("SELECT COUNT(*) FROM users").fetchone()[0] > 0:
        db.close()
        return
    skill_names = ["Python", "SQL", "Statistics", "Power BI", "Excel", "Data Visualization", "Java", "Communication"]
    for name in skill_names:
        db.execute("INSERT OR IGNORE INTO skills(name) VALUES(?)", (name,))
    roles = [
        ("Data Analyst", "Analyze data and communicate business insights."),
        ("Python Developer", "Build and maintain Python applications."),
        ("Business Analyst", "Translate business needs into actionable insights.")
    ]
    for title, desc in roles:
        db.execute("INSERT OR IGNORE INTO target_roles(title, description) VALUES(?,?)", (title, desc))
    db.commit()
    skill_ids = {r["name"]: r["id"] for r in db.execute("SELECT * FROM skills")}
    role_ids = {r["title"]: r["id"] for r in db.execute("SELECT * FROM target_roles")}
    requirements = {
        "Data Analyst": ["Python", "SQL", "Statistics", "Power BI", "Excel", "Data Visualization"],
        "Python Developer": ["Python", "SQL", "Java"],
        "Business Analyst": ["SQL", "Excel", "Communication", "Data Visualization"]
    }
    for role, names in requirements.items():
        for skill in names:
            db.execute("INSERT OR IGNORE INTO role_skills(role_id, skill_id) VALUES(?,?)",
                       (role_ids[role], skill_ids[skill]))
    courses = [
        ("Statistics for Beginners", "Learn descriptive statistics, distributions and basic inference.", "Statistics", 4, "https://www.khanacademy.org/math/statistics-probability"),
        ("Power BI Essentials", "Build reports and interactive dashboards.", "Power BI", 5, "https://learn.microsoft.com/power-bi/"),
        ("Python Fundamentals", "Practice Python syntax, functions and data structures.", "Python", 6, "https://docs.python.org/3/tutorial/"),
        ("SQL Query Practice", "Learn filtering, joins, grouping and subqueries.", "SQL", 4, "https://www.sqlbolt.com/"),
        ("Excel for Analysis", "Use formulas, tables and pivot tables.", "Excel", 3, "https://support.microsoft.com/excel"),
        ("Data Visualization Basics", "Choose charts and communicate insights.", "Data Visualization", 3, "https://www.khanacademy.org/math/statistics-probability")
    ]
    for title, desc, skill, hours, url in courses:
        db.execute("INSERT INTO courses(title, description, skill_id, duration_hours, content_url) VALUES(?,?,?,?,?)",
                   (title, desc, skill_ids[skill], hours, url))
    accounts = [
        ("Demo Learner", "learner@example.com", "learner", "learner123"),
        ("Demo Trainer", "trainer@example.com", "trainer", "trainer123"),
        ("Demo Admin", "admin@example.com", "admin", "admin123")
    ]
    for name, email, role, password in accounts:
        db.execute("INSERT INTO users(name,email,password_hash,role,target_role_id) VALUES(?,?,?,?,?)",
                   (name, email, generate_password_hash(password), role,
                    role_ids["Data Analyst"] if role == "learner" else None))
    learner_id = db.execute("SELECT id FROM users WHERE email='learner@example.com'").fetchone()["id"]
    for skill, level in [("Python", "Intermediate"), ("SQL", "Intermediate"), ("Excel", "Beginner")]:
        db.execute("INSERT INTO learner_skills(learner_id,skill_id,level) VALUES(?,?,?)",
                   (learner_id, skill_ids[skill], level))
    db.commit()
    db.close()


