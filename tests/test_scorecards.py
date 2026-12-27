"""Scorecards and process behaviour charts."""
import re
import unittest

from openpms import exports, spc

from .helpers import ADMIN, AppCase, STANDARD, VIEWER

OWNER_OF_PM_0004 = "jordan.hughes@example.org"


def chart(values, **kw):
    return spc.build([spc.Point(f"P{i}", f"Period {i}", v) for i, v in enumerate(values)], **kw)


class Limits(unittest.TestCase):
    def test_xmr_limits(self):
        c = chart([18, 22, 25, 19, 21, 16, 24, 23])
        ph = c.current
        self.assertAlmostEqual(ph.mean, 21.0)
        self.assertAlmostEqual(ph.mr_mean, 4.142857, places=5)
        self.assertAlmostEqual(ph.upper, 21 + 2.66 * 4.142857, places=4)
        self.assertAlmostEqual(ph.mr_upper, 3.268 * 4.142857, places=4)
        self.assertTrue(ph.provisional)
        self.assertEqual(c.moving_ranges[:3], [None, 4, 3])

    def test_too_few_points_gives_no_limits(self):
        c = chart([1, 2, 3, 4, 5, 6, 7])
        self.assertFalse(c.current.has_limits)
        self.assertFalse(any(p.signal for p in c.points), "no signals without limits")

    def test_baseline_fixed_at_20_points(self):
        c = chart([10, 11] * 10 + [50] * 5)
        self.assertEqual(c.current.baseline, 20)
        self.assertFalse(c.current.provisional)
        self.assertAlmostEqual(c.current.mean, 10.5, msg="later points don't move the limits")
        self.assertIn("outside", c.points[-1].rules)

    def test_bounds(self):
        c = chart([1, 0, 2, 1, 1, 0, 1, 3], lower_bound=0)
        self.assertEqual(c.current.lower, 0)
        c = chart([99, 100, 98, 100, 97, 100, 99, 100], upper_bound=100)
        self.assertEqual(c.current.upper, 100)

    def test_phases_start_limits_again(self):
        values = [10, 12, 11, 9, 10, 11, 12, 10, 30, 31, 29, 30, 32, 31, 30, 29]
        c = spc.build([spc.Point(f"P{i}", f"P{i}", v) for i, v in enumerate(values)], {"P8": "New process"})
        self.assertEqual(len(c.phases), 2)
        self.assertAlmostEqual(c.phases[0].mean, 10.625)
        self.assertAlmostEqual(c.phases[1].mean, 30.25)
        self.assertEqual(c.phases[1].reason, "New process")
        self.assertIsNone(c.moving_ranges[8], "a moving range never spans two phases")
        self.assertFalse(any(p.signal for p in c.points), "each phase is stable within itself")


class TemplateExample(unittest.TestCase):
    """The example scorecard that came with the weekly meeting template:
    red/green against targets both missed and invented signals."""

    def test_win_rate_trend_is_a_real_concern(self):
        c = chart([42, 38, 45, 41, 36, 33, 31, 29])
        latest = c.latest_signal()
        self.assertEqual(latest.rules, ["trend"])
        self.assertEqual(spc.meaning(latest.direction, "higher_is_better"), "concern")
        self.assertEqual(spc.capability(c, 40, "higher_is_better")[0], "changing")

    def test_return_visits_week_8_is_noise(self):
        c = chart([1, 0, 2, 1, 1, 0, 1, 3], lower_bound=0)
        self.assertIsNone(c.latest_signal(), "3 visits is within the normal range of 0 to 4")
        self.assertEqual(spc.capability(c, 1, "lower_is_better")[0], "chance")

    def test_overdue_invoices_rising(self):
        c = chart([11200, 12800, 14100, 16900, 18300, 19700, 21500, 22100])
        latest = c.latest_signal()
        self.assertIn("outside", latest.rules)
        self.assertIn("trend", latest.rules)
        self.assertEqual(spc.meaning(latest.direction, "lower_is_better"), "concern")
        self.assertEqual({p.direction for p in c.points}, {"up"},
                         "the early low points are the start of the rise, not good news")

    def test_enquiries_are_noise(self):
        self.assertIsNone(chart([18, 22, 25, 19, 21, 16, 24, 23]).latest_signal())


class Rules(unittest.TestCase):
    def test_shift(self):
        c = chart([10, 12, 8, 11, 9, 10, 12, 8, 11, 9, 11, 11, 11, 11, 11, 11, 11])
        self.assertIn("shift", c.points[-1].rules)
        self.assertNotIn("shift", c.points[9].rules)

    def test_near_limit(self):
        base = [10, 12, 8, 11, 9, 10, 12, 8, 11, 9] * 2    # limits about 3.2 to 16.8
        c = chart(base + [15.5, 10, 15.6])
        self.assertIn("near", c.points[-1].rules)
        self.assertEqual(c.points[-1].direction, "up")

    def test_meaning_and_words(self):
        self.assertEqual(spc.meaning("up", "lower_is_better"), "concern")
        self.assertEqual(spc.meaning("down", "lower_is_better"), "improvement")
        self.assertEqual(spc.meaning("up", "neither"), "signal")
        self.assertEqual(spc.describe(None, "higher_is_better"), "No signal: normal variation.")

    def test_capability(self):
        steady = chart([50, 52, 48, 51, 49, 50, 52, 48, 51, 49])
        self.assertEqual(spc.capability(steady, 40, "higher_is_better")[0], "met")
        self.assertEqual(spc.capability(steady, 70, "higher_is_better")[0], "unable")
        self.assertEqual(spc.capability(steady, 50, "higher_is_better")[0], "chance")
        self.assertEqual(spc.capability(steady, 70, "lower_is_better")[0], "met")
        self.assertEqual(spc.capability(steady, 50, "neither"), (None, None))
        self.assertEqual(spc.capability(steady, None, "higher_is_better"), (None, None))


class Pages(AppCase, unittest.TestCase):
    def test_list_and_view(self):
        self.login(email=VIEWER)
        html = self.client.get("/scorecards/").get_data(as_text=True)
        self.assertIn("Corporate performance scorecard", html)
        self.assertIn("Data and insight team scorecard", html)
        html = self.client.get("/scorecards/view?key=SC-0001").get_data(as_text=True)
        for words in ("Jobs and skills", "Running the organisation", "For the team meeting",
                      "Good Employment Charter members", 'role="img"', "Amber: short of target"):
            self.assertIn(words, html)
        self.assertRegex(html, r"Good Employment Charter members:</strong> Improvement")

    def test_chart_page(self):
        self.login(email=VIEWER)
        html = self.client.get("/scorecards/chart?measure=PM-0007").get_data(as_text=True)
        self.assertIn("Normal range", html)
        self.assertIn("provisional", html)
        self.assertRegex(html, r'<svg class="spc" [^>]*aria-label="Process behaviour chart for Households')
        self.assertIn("The values, with signals (11)", html)
        self.assertNotIn("Start a new phase", html, "viewers can't record phases")
        text = self.client.get("/scorecards/chart?measure=PM-0001").get_data(as_text=True)
        self.assertIn("No chart for this kind of measure", text)
        self.assertEqual(self.client.get("/scorecards/chart?measure=NOPE").status_code, 404)
        self.assertEqual(self.client.get("/scorecards/view?key=NOPE").status_code, 404)

    def test_measure_owner_records_a_phase(self):
        self.login(email=OWNER_OF_PM_0004)
        page = "/scorecards/chart?measure=PM-0004"
        self.assertIn("Start a new phase", self.client.get(page).get_data(as_text=True))
        r = self.post(page, dict(period_key="M-2026-02", reason=""))
        self.assertEqual(r.status_code, 400)
        self.assertIn("Say what changed", r.get_data(as_text=True))
        r = self.post(page, dict(period_key="M-1999-01", reason="x"))
        self.assertIn("Choose the first period after the change", r.get_data(as_text=True))
        r = self.post(page, dict(period_key="M-2026-01", reason="Charter relaunched with a simpler sign-up"))
        self.assertEqual(r.status_code, 302)
        repo = self.repo()
        self.assertEqual(repo.get("chart_phases", "PM-0004|M-2026-01")["reason"], "Charter relaunched with a simpler sign-up")
        self.assertEqual([a["action"] for a in repo.by("audit_log", list_name="chart_phases")], ["create"])
        html = self.client.get(page).get_data(as_text=True)
        self.assertIn("From Jan 2026: Charter relaunched", html)
        self.assertEqual(html.count('class="spc-band"'), 1,
                         "only the new phase (8 values) has limits; the 4 before it are too few")

    def test_only_owners_and_admins_record_phases(self):
        for who in (VIEWER, STANDARD):
            self.client = self.app.test_client()
            self.login(email=who)
            r = self.post("/scorecards/chart?measure=PM-0004", dict(period_key="M-2026-02", reason="x"))
            self.assertEqual(r.status_code, 403, who)
        self.client = self.app.test_client()
        self.login(email=ADMIN)
        r = self.post("/scorecards/chart?measure=PM-0004", dict(period_key="M-2026-02", reason="Admin"))
        self.assertEqual(r.status_code, 302)

    def test_admin_checks_phase_period_matches_frequency(self):
        self.login()
        r = self.post("/admin/chart_phases/new", dict(measure_code="PM-0004", period_key="W-2026-03-02",
                                                      reason="x", active="1"))
        self.assertIn("Choose a monthly period", r.get_data(as_text=True))

    def test_full_model_export_includes_scorecards(self):
        exp = exports.build(self.repo(), "full_model")
        names = [t["name"] for t, _ in exp.tables]
        self.assertTrue({"scorecards", "scorecard_measures", "chart_phases"} <= set(names))
        self.assertEqual(len(exp.table("scorecard_measures")), 13)
        self.assertIn("scorecard_measures", exp.files["README_for_AI.md"])

    def test_value_page_links_to_chart(self):
        self.login()
        html = self.client.get("/measures/value?key=PM-0002|M-2026-08").get_data(as_text=True)
        self.assertTrue(re.search(r'href="/scorecards/chart\?measure=PM-0002"', html))


if __name__ == "__main__":
    unittest.main()
