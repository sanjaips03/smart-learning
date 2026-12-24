import os
import tempfile
import unittest
from app import create_app

class SmartLearningTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        db_path = os.path.join(self.tmp.name, "test.db")
        self.app = create_app({"TESTING": True, "DATABASE": db_path, "SECRET_KEY": "test-secret", "SEED_DEMO": True})
        self.client = self.app.test_client()

    def tearDown(self):
        self.tmp.cleanup()

    def login(self, email="learner@example.com", password="learner123"):
        return self.client.post("/login", data={"email": email, "password": password}, follow_redirects=True)

    def test_home_and_login(self):
        self.assertEqual(self.client.get("/").status_code, 200)
        response = self.login()
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Learning dashboard", response.data)

    def test_invalid_login(self):
        response = self.client.post("/login", data={"email": "bad@example.com", "password": "wrong"})
        self.assertIn(b"Invalid email or password", response.data)

    def test_profile_and_skill_gap(self):
        self.login()
        response = self.client.get("/dashboard")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Statistics", response.data)
        self.assertIn(b"Power BI", response.data)

    def test_enroll_and_complete_course(self):
        self.login()
        response = self.client.get("/courses")
        self.assertEqual(response.status_code, 200)
        # Statistics course is seeded as course id 1.
        response = self.client.post("/enroll/1", follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        with self.client.session_transaction() as sess:
            pass
        from database import get_db
        db = get_db(self.app.config["DATABASE"])
        enrollment = db.execute("SELECT id FROM enrollments").fetchone()
        db.close()
        response = self.client.post(f"/enrollment/{enrollment['id']}/complete", data={"score": "88"}, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Progress saved", response.data)

    def test_trainer_access_control(self):
        response = self.client.get("/manage")
        self.assertEqual(response.status_code, 302)
        self.client.post("/login", data={"email": "trainer@example.com", "password": "trainer123"})
        self.assertEqual(self.client.get("/manage").status_code, 200)

if __name__ == "__main__":
    unittest.main()
