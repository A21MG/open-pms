"""The weekly team meeting, and the quarterly learning review.

The meeting page prepares itself from data already entered, so nobody
rebuilds an agenda or a slide deck: submit once, use many times. It keeps
a steady rhythm (same agenda, time-boxed) and spends most of the time on
understanding and solving problems. Only real signals from the scorecard
are discussed, not every rise and fall.

The meeting is improved like any other process: it is scored each week,
and the team says what would make the next one better. The scores are
shown as a process behaviour chart too.
"""
from datetime import date, timedelta

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from . import auth, forms, improvement, rules, scorecards, spc
from .schema import columns
from .weekly import chosen_team, chosen_week, people_names, team_items, team_paths

bp = Blueprint("meetings", __name__, url_prefix="/meeting")

AGENDA = [
    ("wins", "Wins", 5, "Good news from the week, from people's weekly updates."),
    ("numbers", "Numbers", 5, "Only the signals from the scorecard. Normal variation isn't discussed."),
    ("improvement", "Improvement", 5, "Key results and what the evidence shows. Anything moving the wrong way, not working, or whose planned actions didn't happen two weeks running becomes a problem."),
    ("headlines", "Headlines", 5, "Things worth knowing, from people's weekly updates."),
    ("tasks", "Last week's tasks", 5, "Done or not done. Anything not done stays on the list."),
    ("problems", "Problems: understand, then solve", 55, "Understand the cause before deciding what to change. Most problems are in the process, not the people."),
    ("close", "Close", 5, "Recap new tasks, score the meeting, and say what would make next week's better."),
]
MEETING_SCORE = dict(measure_code="MEETING", measure_name="Meeting score", polarity="higher_is_better", unit="number",
                     decimal_places=1)


def team_scorecard(team):
    key = request.args.get("scorecard")
    if key:
        card = g.repo.get("scorecards", key)
        if card and card["active"]:
            return card
    rows = (g.repo.find("scorecards", "org_unit_key = ? AND active = 1", (team,), order="scorecard_key", limit=1)
            or g.repo.find("scorecards", "org_unit_key IS NULL AND active = 1", order="scorecard_key", limit=1))
    return rows[0] if rows else None


def scorecard_rows(card):
    if not card:
        return []
    items = g.repo.find("scorecard_measures", "scorecard_key = ? AND active = 1", (card["scorecard_key"],),
                        order="sort_order, measure_code")
    out = []
    for it in items:
        m = g.repo.get("measures", it["measure_code"])
        if m:
            out.append(scorecards.summary(g.repo, m))
    return out


def team_krs(team):
    objectives = g.repo.find("improvement_objectives", "status = 'active' AND (org_unit_key = ? OR org_unit_key IS NULL)",
                             (team,), order="objective_key")
    out = []
    for o in objectives:
        for k in g.repo.find("key_results", "objective_key = ? AND active = 1", (o["objective_key"],),
                             order="sort_order, kr_key"):
            out.append((o, improvement.kr_view(k)))
    return out


def meeting_scores(team, upto):
    rows = g.repo.find("team_meetings", "org_unit_key = ? AND meeting_score IS NOT NULL AND week_start <= ?",
                       (team, upto.isoformat()), order="week_start")
    pts = [spc.Point(r["week_start"].isoformat(), r["week_start"].strftime("%d %b"), r["meeting_score"]) for r in rows]
    if not pts:
        return None
    chart = spc.build(pts, lower_bound=1, upper_bound=10)
    signal = chart.latest_signal()
    return dict(measure=MEETING_SCORE, chart=chart, target=None, signal=signal, rows=rows,
                signal_text=spc.describe(signal, "higher_is_better") if chart.current.has_limits
                else "Not enough meetings for limits yet.")


def can_record():
    return g.role in ("admin", "standard")


@bp.route("/", methods=["GET", "POST"])
@auth.login_required
def meeting():
    week, team = chosen_week(), chosen_team()
    if not team:
        abort(404)
    key = f"{team}|{week.isoformat()}"
    record = g.repo.get("team_meetings", key)
    members = sorted(g.repo.find("people", "active = 1 AND org_unit_key = ?", (team,)),
                     key=lambda p: p["display_name"].lower())
    errors = {}
    if request.method == "POST":
        if not can_record():
            abort(403)
        f = request.form
        people = {p["email"] for p in g.repo.find("people", "active = 1")}
        score_raw = (f.get("meeting_score") or "").strip()
        score = None
        if score_raw:
            if not score_raw.isdigit() or not 1 <= int(score_raw) <= 10:
                errors["meeting_score"] = "Choose a score from 1 to 10."
            else:
                score = int(score_raw)
        facilitator = f.get("facilitator_email") or None
        if facilitator and facilitator not in people:
            errors["facilitator_email"] = "Choose someone from the list."
        meeting_date, err = forms.parse_field(columns("team_meetings")["meeting_date"], f.get("meeting_date"))
        if err:
            errors["meeting_date"] = err
        attendees = [a for a in f.getlist("attendees") if a in people]
        fields = dict(meeting_date=meeting_date, facilitator_email=facilitator, attendees="\n".join(attendees) or None,
                      notes=(f.get("notes") or "").strip() or None, decisions=(f.get("decisions") or "").strip() or None,
                      meeting_score=score, next_time=(f.get("next_time") or "").strip() or None)
        if not errors:
            me = g.person["email"]
            with g.repo.transaction():
                if record:
                    g.repo.update("team_meetings", key, fields, me)
                else:
                    g.repo.insert("team_meetings", dict(fields, meeting_key=key, org_unit_key=team, week_start=week), me)
            flash("Meeting record saved.")
            return redirect(url_for("meetings.meeting", team=team, week=week.isoformat()))
        record = dict(record or {}, **fields)

    updates = g.repo.find("weekly_updates", "org_unit_key = ? AND week_start = ?", (team, week.isoformat()))
    card = team_scorecard(team)
    rows = scorecard_rows(card)
    previous = g.repo.find("team_meetings", "org_unit_key = ? AND week_start < ?", (team, week.isoformat()),
                           order="week_start DESC", limit=1)
    problems = sorted(team_items("problems", team, week),
                      key=lambda p: (p["status"] != "open", -_level(p["impact"]) - _level(p["urgency"]), p["problem_code"]))
    return render_template(
        "meetings/meeting.html", week=week, team=team, teams=team_paths(), record=record or {}, members=members,
        names=people_names(), agenda=AGENDA, updates=updates, card=card, rows=rows,
        signals=[r for r in rows if r["signal"]], unable=[r for r in rows if r["capability"] == "unable"],
        krs=team_krs(team), tasks=team_items("tasks", team, week), problems=problems,
        previous=previous[0] if previous else None, scores=meeting_scores(team, week),
        attendees=set((record or {}).get("attendees", "").split("\n")) if record and record.get("attendees") else set(),
        cards=g.repo.find("scorecards", "active = 1", order="scorecard_name"), can_record=can_record(),
        prev_week=week - timedelta(days=7), next_week=week + timedelta(days=7), errors=errors,
        today=date.today()), (400 if errors else 200)


def _level(v):
    return {"high": 3, "medium": 2, "low": 1}.get(v, 0)


@bp.route("/review")
@auth.login_required
def review():
    """The quarterly learning review: what changed, what worked, what we learned."""
    team = chosen_team()
    quarters = g.repo.find("periods", "period_type = 'quarterly' AND start_date <= ?", (date.today().isoformat(),),
                           order="start_date DESC")
    qkey = request.args.get("quarter") or next((q["period_key"] for q in quarters if q["end_date"] < date.today()),
                                               quarters[0]["period_key"] if quarters else None)
    quarter = g.repo.get("periods", qkey) if qkey else None
    if not team or not quarter:
        abort(404)
    start, end = quarter["start_date"], quarter["end_date"]
    card = team_scorecard(team)
    period_ends = {p["period_key"]: p["end_date"] for p in g.repo.find("periods", "end_date BETWEEN ? AND ?",
                                                                       (start.isoformat(), end.isoformat()))}
    signals, phases = [], []
    for s in scorecard_rows(card):
        if s["chart"]:
            hits = [(p, spc.meaning(p.direction, s["measure"]["polarity"]))
                    for p in s["chart"].points if p.signal and p.key in period_ends]
            if hits:
                signals.append((s, hits))
        phases += [(s["measure"], ph) for ph in g.repo.find("chart_phases", "measure_code = ? AND active = 1",
                                                            (s["measure"]["measure_code"],)) if ph["period_key"] in period_ends]
    closed = g.repo.find("problems", "org_unit_key = ? AND status = 'closed' AND closed_date BETWEEN ? AND ?",
                         (team, start.isoformat(), end.isoformat()), order="closed_date")
    open_common = g.repo.find("problems", "org_unit_key = ? AND status = 'open' AND cause_type = 'common'", (team,))
    objectives = g.repo.find("improvement_objectives", "quarter_key = ? AND (org_unit_key = ? OR org_unit_key IS NULL)",
                             (qkey, team), order="objective_key")
    krs = [(o, [improvement.kr_view(k, weeks=13) for k in g.repo.find("key_results", "objective_key = ? AND active = 1",
                                                                      (o["objective_key"],), order="sort_order, kr_key")])
           for o in objectives]
    done = g.repo.count("tasks", "org_unit_key = ? AND status = 'complete' AND completed_date BETWEEN ? AND ?",
                        (team, start.isoformat(), end.isoformat()))
    meetings = g.repo.find("team_meetings", "org_unit_key = ? AND week_start BETWEEN ? AND ?",
                           (team, start.isoformat(), end.isoformat()), order="week_start")
    return render_template("meetings/review.html", team=team, teams=team_paths(), quarter=quarter, quarters=quarters,
                           card=card, signals=signals, phases=phases, closed=closed, open_common=open_common, krs=krs,
                           done=done, meetings=meetings, scores=meeting_scores(team, end), names=people_names(),
                           week=rules.week_start(end))
