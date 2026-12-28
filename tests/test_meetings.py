"""The weekly team meeting and the quarterly learning review."""
import unittest
from datetime import date

from openpms import exports, meetings, rules

from .helpers import AppCase, STANDARD, VIEWER

TEAM = "ST-SDS-A"
PAGE = f"/meeting/?team={TEAM}&week=2026-09-28"


class Meeting(AppCase, unittest.TestCase):
    def test_prepares_itself_from_the_data(self):
        self.login(email=VIEWER)
        html = self.client.get(PAGE).get_data(as_text=True)
        for words in ("1. Wins", "Charter webinar had 60 employers attend",        # weekly update successes
                      "Corporate performance scorecard",                          # the organisation's scorecard
                      "Good Employment Charter members</a>:</strong> Improvement",  # only signals
                      "Residents supported into work reach 450 a month", "Planned actions didn't happen two weeks running.</strong>",
                      "Board deadline moved to the second Thursday",              # headlines
                      "Chase providers for September job starts",                 # tasks
                      "Locality returns arriving late", "check whether it worked",  # problems, next step
                      "Started on time in 10 of 13 meetings", "Got through the whole agenda in 10 of 13",
                      "Problems moved forward each week:", "So far: 0, 1, 1, 0, 2"):
            self.assertIn(words, html)
        self.assertNotIn("Residents supported into work</a>:</strong>", html, "no signal, so not discussed")
        self.assertNotIn("Save the meeting record", html, "viewers can't record")

    def test_reminds_the_team_what_it_said_last_time(self):
        self.login()
        html = self.client.get(f"/meeting/?team={TEAM}&week=2026-07-13").get_data(as_text=True)
        self.assertIn("Last time we said:</strong> Start on time", html)

    def test_recording_the_meeting(self):
        self.login(email=STANDARD)
        week = rules.week_start(date.today()).isoformat()
        page = f"/meeting/?team={TEAM}&week={week}"
        html = self.client.get(page).get_data(as_text=True)
        self.assertNotIn("Meeting score", html, "no 1 to 10 score")
        r = self.post(page, dict(team=TEAM, week=week, started_on_time="maybe"))
        self.assertEqual(r.status_code, 400)
        self.assertIn("Say whether the meeting started on time", r.get_data(as_text=True))
        # This week, PRB-00002 (Team A) gets what was seen for the first time: one problem moved forward.
        repo = self.repo()
        repo.update("problems", "PRB-00002", dict(go_and_see="Sat with both teams counting job starts"), STANDARD)
        repo.update("problems", "PRB-00002", dict(go_and_see="Sat with both teams, twice"), STANDARD)  # not a new step
        r = self.post(page, dict(team=TEAM, week=week, started_on_time="yes", agenda_finished="no",
                                 facilitator_email="priya.shah@example.org",
                                 attendees=["priya.shah@example.org", "not.a.person@example.org"],
                                 decisions="Trial a shorter problems section", next_time="Finish on time"))
        self.assertEqual(r.status_code, 302)
        rec = self.repo().get("team_meetings", f"{TEAM}|{week}")
        self.assertEqual((rec["started_on_time"], rec["agenda_finished"], rec["problems_moved"], rec["attendees"]),
                         ("yes", "no", 1, "priya.shah@example.org"), "counted from the records; unknown attendees dropped")
        self.assertIsNone(rec["meeting_score"])
        repo = self.repo()
        repo.update("problems", "PRB-00002", dict(root_cause="Two definitions of a job start"), STANDARD)
        repo.update("problems", "PRB-00002", dict(status="closed", resolution="One definition agreed"), STANDARD)
        self.post(page, dict(team=TEAM, week=week, started_on_time="yes", agenda_finished="yes"))
        rec = self.repo().get("team_meetings", f"{TEAM}|{week}")
        self.assertEqual((rec["agenda_finished"], rec["problems_moved"]), ("yes", 1),
                         "updated, not duplicated; one problem moving several steps counts once")
        self.assertEqual(self.repo().count("team_meetings", "org_unit_key = ? AND week_start = ?", (TEAM, week)), 1)

    def test_only_new_steps_on_the_teams_problems_count(self):
        from flask import g
        repo = self.repo()
        week = rules.week_start(date.today())
        other = repo.find("problems", "org_unit_key <> ?", (TEAM,), limit=1)
        if other:
            repo.update("problems", other[0]["problem_code"], dict(root_cause="Something new"), STANDARD)
        # Rewording a root cause Team A already had isn't a step forward.
        self.assertTrue(repo.get("problems", "PRB-00001")["root_cause"])
        repo.update("problems", "PRB-00001", dict(root_cause="Reworded root cause"), STANDARD)
        with self.app.test_request_context():
            g.repo = self.repo()
            self.assertEqual(meetings.problems_moved(TEAM, week), 0)

    def test_viewers_cant_record(self):
        self.login(email=VIEWER)
        self.assertEqual(self.post(PAGE, dict(team=TEAM, week="2026-09-28", started_on_time="yes")).status_code, 403)

    def test_team_without_a_scorecard_uses_the_organisation_one(self):
        self.login()
        html = self.client.get("/meeting/?team=TM-DATA&week=2026-09-28").get_data(as_text=True)
        self.assertIn("Data and insight team scorecard", html, "its own scorecard first")
        html = self.client.get("/meeting/?team=TM-HSG&week=2026-09-28").get_data(as_text=True)
        self.assertIn("Corporate performance scorecard", html)

    def test_linked_from_my_team(self):
        self.login()
        html = self.client.get(f"/team?team={TEAM}&week=2026-09-28").get_data(as_text=True)
        self.assertIn(f'href="/meeting/?team={TEAM}&amp;week=2026-09-28"', html)


class Review(AppCase, unittest.TestCase):
    def test_quarterly_learning_review(self):
        self.login(email=VIEWER)
        html = self.client.get(f"/meeting/review?team={TEAM}&quarter=Q-2026-27-Q2").get_data(as_text=True)
        for words in ("What changed in the numbers", "Good Employment Charter members</a>:</strong> signals: Jul 2026 (improvement)",
                      "Councils send their returns by the 10th:</strong> Adopt.", "Manual rework on every refresh",
                      "Still open, in the process:", "Locality returns arriving late", "13 meetings recorded",
                      "Questions for next quarter"):
            self.assertIn(words, html)

    def test_meetings_in_exports(self):
        exp = exports.build(self.repo(), "weekly_work")
        self.assertEqual(len(exp.table("team_meetings")), 13)


if __name__ == "__main__":
    unittest.main()
