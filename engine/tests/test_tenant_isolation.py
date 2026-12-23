import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import projects


class TenantIsolationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.patch = patch.object(projects, "DB_PATH", Path(self.temp.name) / "projects.sqlite3")
        self.patch.start()
        projects.initialize_projects()

    def tearDown(self):
        self.patch.stop()
        self.temp.cleanup()

    def test_project_records_are_account_scoped(self):
        alice = projects.create_project({"title": "Alice film"}, user_id="alice")
        bob = projects.create_project({"title": "Bob film"}, user_id="bob")
        self.assertTrue(projects.project_owned_by(alice["project_id"], "alice"))
        self.assertFalse(projects.project_owned_by(alice["project_id"], "bob"))
        self.assertTrue(projects.project_owned_by(bob["project_id"], "bob"))
        self.assertEqual([p["title"] for p in projects.list_projects("alice")], ["Alice film"])
        self.assertEqual([p["title"] for p in projects.list_projects("bob")], ["Bob film"])

    def test_legacy_unowned_projects_are_not_claimed_by_any_account(self):
        with projects._db() as db:
            db.execute("""INSERT INTO projects
                (project_id,title,description,genre,format,status,data,created_at,updated_at)
                VALUES('legacy','Legacy','','Drama','Feature film','development','{}',1,1)""")
        self.assertFalse(projects.project_owned_by("legacy", "alice"))
        self.assertEqual(projects.list_projects("alice"), [])


if __name__ == "__main__":
    unittest.main()
