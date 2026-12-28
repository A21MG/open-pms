"""The weekly team meeting and the quarterly learning review."""
import unittest

from openpms import exports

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
                      "Meeting scores over time", "Scores so far: 6, 7, 7"):
            self.assertIn(words, html)
        self.assertNotIn("Residents supported into work</a>:</strong>", html, "no signal, so not discussed")
        self.assertNotIn("Save the meeting record", html, "viewers can't record")

    def test_reminds_the_team_what_it_said_last_time(self):
        self.login()
        html = self.client.get(f"/meeting/?team={TEAM}&week=2026-07-13").get_data(as_text=True)
        self.assertIn("Last time we said:</strong> Start on time", html)

    def test_recording_the_meeting(self):
        self.login(email=STANDARD)
        week = "2026-10-05"
        page = f"/meeting/?team={TEAM}&week={week}"
        r = self.post(page, dict(team=TEAM, week=week, meeting_score="11"))
        self.assertEqual(r.status_code, 400)
        self.assertIn("Choose a score from 1 to 10", r.get_data(as_text=True))
        r = self.post(page, dict(team=TEAM, week=week, meeting_score="8", facilitator_email="priya.shah@example.org",
                                 attendees=["priya.shah@example.org", "not.a.person@example.org"],
                                 decisions="Trial a shorter problems section", next_time="Finish on time"))
        self.assertEqual(r.status_code, 302)
        rec = self.repo().get("team_meetings", f"{TEAM}|{week}")
        self.assertEqual((rec["meeting_score"], rec["attendees"]), (8, "priya.shah@example.org"),
                         "unknown attendees dropped")
        self.post(page, dict(team=TEAM, week=week, meeting_score="9"))
        self.assertEqual(self.repo().get("team_meetings", f"{TEAM}|{week}")["meeting_score"], 9, "updated, not duplicated")
        self.assertEqual(self.repo().count("team_meetings", "org_unit_key = ? AND week_start = ?", (TEAM, week)), 1)

    def test_viewers_cant_record(self):
        self.login(email=VIEWER)
        self.assertEqual(self.post(PAGE, dict(team=TEAM, week="2026-09-28", meeting_score="5")).status_code, 403)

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
