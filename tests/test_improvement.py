"""Improvement objectives (PDSA) and lean problem solving."""
import re
import unittest
from datetime import date

from openpms import exports, improvement, rules

from .helpers import ADMIN, AppCase, STANDARD, VIEWER

PRIYA = "priya.shah@example.org"        # owns KR-00001 and KR-00002
JORDAN = "jordan.hughes@example.org"    # owns objective IMP-0001
NADIA = "nadia.hassan@example.org"      # owns objective IMP-0002


class ClosingRules(unittest.TestCase):
    base = dict(problem_title="T", problem_statement="S", status="closed", resolution="Done")

    def test_process_problems_need_a_countermeasure_and_a_check(self):
        msgs = rules.validate_problem(dict(self.base, cause_type="common"))
        self.assertEqual(len(msgs), 2)
        self.assertEqual(rules.validate_problem(dict(self.base, cause_type="common", countermeasure="New template",
                                                     check_result="On time for 4 months")), [])

    def test_special_causes_and_open_problems_dont(self):
        self.assertEqual(rules.validate_problem(dict(self.base, cause_type="special")), [])
        self.assertEqual(rules.validate_problem(dict(self.base, cause_type="common", status="open")), [])



class Problems(AppCase, unittest.TestCase):
    def as_(self, email):
        self.client = self.app.test_client()
        self.login(email=email)

    def test_raise_from_a_signal(self):
        self.as_(STANDARD)
        html = self.client.get("/problems/new?measure=PM-0004").get_data(as_text=True)
        self.assertIn("Raised from a signal on", html)
        self.assertIn('name="source" value="signal"', html)
        r = self.post("/problems/new?measure=PM-0004", dict(
            problem_title="Charter sign-ups jumped", problem_statement="Why?", org_unit_key="ST-SDS-A",
            impact="medium", urgency="low", status="open", contributes_to="measure:PM-0004",
            source="signal", source_key="PM-0004"))
        self.assertEqual(r.status_code, 302)
        p = self.repo().find("problems", "problem_title = 'Charter sign-ups jumped'")[0]
        self.assertEqual((p["source"], p["source_key"]), ("signal", "PM-0004"))

    def test_made_up_sources_are_ignored(self):
        self.as_(STANDARD)
        self.post("/problems/new", dict(problem_title="X", problem_statement="Y", org_unit_key="ST-SDS-A",
                                        impact="low", urgency="low", status="open", source="signal",
                                        source_key="NOT-A-MEASURE"))
        p = self.repo().find("problems", "problem_title = 'X'")[0]
        self.assertEqual((p["source"], p["source_key"]), ("raised", None))

    def test_closing_a_process_problem(self):
        self.as_(STANDARD)
        form = dict(problem_title="Locality returns arriving late", problem_statement="Late", org_unit_key="ST-SDS-A",
                    impact="high", urgency="medium", status="closed", resolution="Sorted", cause_type="common",
                    contributes_to="measure:PM-0002")
        r = self.post("/problems/PRB-00001", form)
        html = r.get_data(as_text=True)
        self.assertEqual(r.status_code, 400)
        self.assertIn("Say what was changed to deal with the cause", html)
        self.assertIn("Say whether the change worked", html)
        r = self.post("/problems/PRB-00001", dict(form, countermeasure="Shared template",
                                                  check_result="All returns on time for three months"))
        self.assertEqual(r.status_code, 302)
        p = self.repo().get("problems", "PRB-00001")
        self.assertEqual((p["status"], p["countermeasure"]), ("closed", "Shared template"))

    def test_tasks_for_a_problem(self):
        self.as_(STANDARD)
        html = self.client.get("/problems/PRB-00001").get_data(as_text=True)
        self.assertIn("Chase providers for September job starts", html, "linked task listed")
        self.assertIn("Add a task for this problem", html)
        page = "/tasks/new?problem=PRB-00001"
        self.assertIn("For problem", self.client.get(page).get_data(as_text=True))
        r = self.post(page, dict(task_name="Draft the shared template", priority="must", org_unit_key="ST-SDS-A",
                                 status="open", problem_code="PRB-00001"))
        self.assertEqual(r.headers["Location"], "/problems/PRB-00001")
        t = self.repo().find("tasks", "task_name = 'Draft the shared template'")[0]
        self.assertEqual(t["problem_code"], "PRB-00001")


class Objectives(AppCase, unittest.TestCase):
    def as_(self, email):
        self.client = self.app.test_client()
        self.login(email=email)

    def test_index_shows_the_latest_quarter_with_objectives(self):
        self.as_(VIEWER)
        html = self.client.get("/improvement/").get_data(as_text=True)
        self.assertIn("Residents get help into work sooner", html)
        for words in ("Too early to tell", "Working", "No change yet", "(from the chart)", "Adapt"):
            self.assertIn(words, html)
        self.assertNotIn("/10", html, "no confidence scores")
        self.assertNotIn("Add an objective", html, "viewers can't add")

    def test_objective_page_is_a_pdsa_cycle(self):
        self.as_(VIEWER)
        html = self.client.get("/improvement/objective?key=IMP-0001").get_data(as_text=True)
        for words in ("Plan", "Method:", "Prediction:", "Do", "Study", "Act", "Planned actions didn&#39;t happen two weeks running, so it goes to the team meeting",
                      "July returns: two of the three late councils sent by the 10th",
                      "Residents supported into work:</strong> No signal", "Adopt."):
            self.assertIn(words, html)
        self.assertNotIn("Raise it as a problem", html, "viewers can't raise problems")
        self.as_(STANDARD)
        self.assertIn("Raise it as a problem", self.client.get("/improvement/objective?key=IMP-0001").get_data(as_text=True))

    def test_create_objective_and_key_result(self):
        self.as_(STANDARD)
        r = self.post("/improvement/objective/new", dict(objective_name="Fewer repeat calls", owner_email=STANDARD,
                                                         quarter_key="Q-2026-27-Q3", status="active",
                                                         purpose="Callers shouldn't have to ring twice."))
        self.assertEqual(r.status_code, 302)
        key = r.headers["Location"].split("key=")[1]
        r = self.post(f"/improvement/kr/new?objective={key}", dict(kr_name="Repeat calls under 10%", owner_email=STANDARD))
        html = r.get_data(as_text=True)
        self.assertEqual(r.status_code, 400)
        self.assertIn("Enter method", html, "no key result without a method")
        r = self.post(f"/improvement/kr/new?objective={key}", dict(
            kr_name="Repeat calls under 10%", owner_email=STANDARD, measure_code="PM-0011",
            method="Answer the most common question on the first call", prediction="Under 10% by December"))
        self.assertEqual(r.status_code, 302)
        kr = self.repo().find("key_results", "objective_key = ?", (key,))[0]
        self.assertEqual((kr["measure_code"], kr["active"]), ("PM-0011", True))

    def test_only_owners_and_admins_change_objectives(self):
        self.as_(STANDARD)
        self.assertEqual(self.client.get("/improvement/objective/edit?key=IMP-0001").status_code, 403)
        self.assertEqual(self.client.get("/improvement/kr/new?objective=IMP-0001").status_code, 403)
        self.as_(VIEWER)
        self.assertEqual(self.client.get("/improvement/objective/new").status_code, 403)
        self.as_(PRIYA)
        self.assertEqual(self.client.get("/improvement/kr/edit?key=KR-00001").status_code, 200, "the KR's owner")
        self.as_(JORDAN)
        self.assertEqual(self.client.get("/improvement/objective/edit?key=IMP-0001").status_code, 200)
        self.as_(ADMIN)
        r = self.post("/improvement/kr/edit?key=KR-00001", dict(
            kr_name="Residents supported into work reach 450 a month", owner_email=PRIYA, measure_code="PM-0002",
            method="Drop-ins", prediction="Above 450", decision="abandon", learning="Drop-ins didn't reach new people."))
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.repo().get("key_results", "KR-00001")["decision"], "abandon")

    def test_weekly_check_ins_are_facts(self):
        self.as_(PRIYA)
        week = improvement.week_start().isoformat()
        page = f"/improvement/score?week={week}"
        html = self.client.get(page).get_data(as_text=True)
        self.assertIn("Residents supported into work reach 450 a month", html)
        self.assertNotIn("Data requests completed", html, "only my key results")
        self.assertNotIn("0 to 10", html)
        self.assertIn("The evidence matches the prediction.", html, "each stage shows its test")
        r = self.post(page, {"week": week, "actions-KR-00001": "maybe"})
        self.assertIn("Say whether this week&#39;s planned actions happened", r.get_data(as_text=True))
        r = self.post(page, {"week": week, "actions-KR-00002": "yes"})
        self.assertIn("Choose the stage the evidence has reached", r.get_data(as_text=True), "no measure: a stage is needed")
        r = self.post(page, {"week": week, "actions-KR-00002": "yes", "stage-KR-00002": "not_working"})
        self.assertIn("the stage has changed from working to not working", r.get_data(as_text=True))
        self.assertIsNone(self.repo().get("kr_evidence", f"KR-00002|{week}"), "nothing saved")
        # Same stage as last week: no evidence needed. A stage for a measured key result is ignored.
        r = self.post(page, {"week": week, "actions-KR-00002": "yes", "stage-KR-00002": "working",
                             "actions-KR-00001": "partly", "stage-KR-00001": "working"})
        self.assertEqual(r.status_code, 302)
        self.assertIsNone(self.repo().get("kr_evidence", f"KR-00001|{week}")["stage"], "the chart decides")
        self.post(page, {"week": week, "actions-KR-00002": "yes", "stage-KR-00002": "not_working",
                         "evidence-KR-00002": "October: one council late again (14th)"})
        c = self.repo().get("kr_evidence", f"KR-00002|{week}")
        self.assertEqual((c["stage"], c["evidence"]), ("not_working", "October: one council late again (14th)"),
                         "the week's check-in is updated, not duplicated")
        self.assertEqual(len(self.repo().find("kr_evidence", "kr_key = 'KR-00002' AND week_start = ?", (week,))), 1)
        html = self.client.get("/improvement/objective?key=IMP-0001").get_data(as_text=True)
        self.assertIn("Not working, so it goes to the team meeting", html)
        future = date.fromordinal(improvement.week_start().toordinal() + 7).isoformat()
        self.assertEqual(self.post(f"/improvement/score?week={future}", {"week": future, "actions-KR-00001": "yes"}).status_code, 400)
        self.as_(VIEWER)
        self.assertEqual(self.post(page, {"week": week}).status_code, 403)

    def test_chart_decides_for_measured_key_results(self):
        from flask import g
        from openpms import spc
        m = dict(polarity="higher_is_better")

        def status(values):
            chart = spc.build([spc.Point(f"P{i}", f"P{i}", v) for i, v in enumerate(values)], {})
            return improvement.measure_status(dict(chart=chart, measure=m), None)[0]
        with self.app.test_request_context():
            g.repo = self.repo()
            flat = [50, 52, 49, 51, 50, 48, 52, 50, 49, 51]
            self.assertEqual(status(flat), "no_change")
            self.assertEqual(status(flat[:8] + [70]), "moving")
            self.assertEqual(status(flat[:8] + [30]), "wrong_way")
            self.assertEqual(status(flat[:5]), "too_early", "no limits yet")
            self.assertEqual(improvement.measure_status(None, None)[0], "too_early")

    def test_task_and_problem_from_a_key_result(self):
        self.as_(PRIYA)
        r = self.post("/tasks/new?kr=KR-00001", dict(task_name="Start the third drop-in", priority="must",
                                                    org_unit_key="ST-SDS-A", status="open", kr_key="KR-00001",
                                                    contributes_to="measure:PM-0002"))
        self.assertEqual(r.headers["Location"], "/improvement/objective?key=IMP-0001")
        html = self.client.get("/problems/new?kr=KR-00001").get_data(as_text=True)
        self.assertIn("Key result needs attention: Residents supported into work reach 450 a month", html)
        self.assertIn("Start the third drop-in", self.client.get("/improvement/objective?key=IMP-0001").get_data(as_text=True))


class Exports(AppCase, unittest.TestCase):
    def test_quarter_pack_carries_improvement_work(self):
        repo = self.repo()
        exp = exports.build(repo, "quarter_pack", quarter=repo.get("periods", "Q-2026-27-Q2"))
        self.assertEqual(len(exp.table("improvement_objectives")), 2)
        self.assertEqual(len(exp.table("key_results")), 3)
        self.assertEqual(len(exp.table("kr_evidence")), 39)
        self.assertNotIn("kr_checkins", [t["name"] for t, _ in exp.tables], "old scores aren't in the report pack")
        prompt = exp.files["prompt_quarterly_report.md"]
        self.assertIn("**Improvement**", prompt)
        self.assertIn("Don't present a single period's rise or fall as news", prompt)
        q1 = exports.build(repo, "quarter_pack", quarter=repo.get("periods", "Q-2026-27-Q1"))
        self.assertEqual(len(q1.table("key_results")), 0, "only the quarter's own objectives")

    def test_problem_and_task_links_exported(self):
        exp = exports.build(self.repo(), "weekly_work")
        names = {t["name"]: [c["name"] for c in t["columns"]] for t, _ in exp.tables}
        self.assertTrue({"cause_type", "root_cause", "countermeasure", "check_result"} <= set(names["problems"]))
        self.assertTrue({"problem_code", "kr_key"} <= set(names["tasks"]))
        self.assertTrue(re.search(r"objective_name", str(exports.dictionary_rows("full_model"))))


if __name__ == "__main__":
    unittest.main()
