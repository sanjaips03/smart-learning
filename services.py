def analyze_skill_gaps(learner_skills, target_role_id, database_path):
    """Return target-role skills not yet present in the learner profile."""
    if not target_role_id:
        return []
    import sqlite3
    db = sqlite3.connect(database_path)
    db.row_factory = sqlite3.Row
    required = db.execute("""SELECT s.id, s.name, rs.required_level FROM role_skills rs
                             JOIN skills s ON s.id=rs.skill_id WHERE rs.role_id=? ORDER BY s.name""",
                          (target_role_id,)).fetchall()
    db.close()
    present = {row["name"].lower() for row in learner_skills}
    return [{"skill_id": row["id"], "name": row["name"], "required_level": row["required_level"]}
            for row in required if row["name"].lower() not in present]

def recommend_courses(gaps, courses):
    gap_ids = {gap["skill_id"] for gap in gaps}
    return [course for course in courses if course["skill_id"] in gap_ids]

def calculate_progress(enrollments):
    total = len(enrollments)
    completed = sum(1 for item in enrollments if item["status"] == "Completed")
    average = round(sum(item["score"] for item in enrollments if item["score"] is not None) /
                    max(1, sum(1 for item in enrollments if item["score"] is not None)), 1)
    return {"total": total, "completed": completed,
            "percentage": round(completed * 100 / total) if total else 0,
            "average_score": average if any(item["score"] is not None for item in enrollments) else None}
