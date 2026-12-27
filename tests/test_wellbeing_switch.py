"""The wellbeing check-in is off unless an admin turns it on."""
import unittest

from .helpers import AppCase, STANDARD

WEEK = "2026-09-21"


class WellbeingSwitch(AppCase, unittest.TestCase):
    def turn_off(self):
        self.repo().update("settings", "wellbeing_enabled", dict(setting_value="no"), "t")

    def test_on_in_the_demo(self):
        self.login(email=STANDARD)
        self.assertIn("Wellbeing (private)", self.client.get(f"/week?week={WEEK}").get_data(as_text=True))
        self.assertIn("Team wellbeing", self.client.get(f"/team?week={WEEK}").get_data(as_text=True))

    def test_off_hides_it_everywhere(self):
        self.turn_off()
        self.login(email=STANDARD)
        week = self.client.get(f"/week?week={WEEK}").get_data(as_text=True)
        self.assertNotIn("Wellbeing (private)", week)
        self.assertNotIn('name="wellbeing"', week)
        self.assertNotIn("Team wellbeing", self.client.get(f"/team?week={WEEK}").get_data(as_text=True))

    def test_off_saves_nothing_even_if_sent(self):
        self.turn_off()
        self.login(email=STANDARD)
        key = f"{STANDARD}|2026-10-05"
        r = self.post("/week?week=2026-10-05", dict(week="2026-10-05", team="ST-SDS-A", successes="Good week",
                                                    wellbeing="struggling", wellbeing_comments="private"))
        self.assertEqual(r.status_code, 302)
        self.assertIsNotNone(self.repo().get("weekly_updates", key), "the rest of the update is saved")
        self.assertIsNone(self.repo().get("wellbeing_checkins", key), "but no wellbeing answer")

    def test_new_installations_start_with_it_off(self):
        from openpms.cli import DEFAULT_SETTINGS
        self.assertIn(("wellbeing_enabled", "no"), [(k, v) for k, v, _ in DEFAULT_SETTINGS])
        r = self.app.test_cli_runner().invoke(args=["create-org", "--name", "New", "--code", "new-org",
                                                    "--admin-email", "a@new.example", "--admin-name", "A"])
        self.assertEqual(r.exit_code, 0, r.output)
        conn = self.conn()
        org = conn.execute("SELECT id FROM organisations WHERE slug = 'new-org'").fetchone()[0]
        from openpms import db
        self.assertEqual(db.Repo(conn, org).get("settings", "wellbeing_enabled")["setting_value"], "no")

    def test_missing_setting_means_off(self):
        self.repo().conn.execute("DELETE FROM settings WHERE setting_key = 'wellbeing_enabled'")
        self.login(email=STANDARD)
        self.assertNotIn("Wellbeing (private)", self.client.get(f"/week?week={WEEK}").get_data(as_text=True))

    def test_setting_must_be_yes_or_no(self):
        self.login()
        r = self.post("/admin/settings/edit?key=wellbeing_enabled", dict(setting_value="maybe", description="x"))
        self.assertIn("Enter yes or no.", r.get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()
