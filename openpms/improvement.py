"""Improvement objectives: OKRs run as plan-do-study-act cycles.

An objective says where a team wants to be. Each key result is a small
experiment:
- Plan:  the method (what will change in the way the work is done) and a
         prediction (what we expect to see, and by when). Deming's question
         for any goal: by what method?
- Do:    tasks linked to the key result.
- Study: answered from facts, not feelings, so two people looking at the
         same evidence give the same answer:
         - with a measure, its process behaviour chart decides the status;
         - without one, the owner picks a stage, each with a plain test,
           and says what the evidence is whenever the stage changes;
         - every week: did the planned actions happen? yes, partly or no.
- Act:   at the end, adopt, adapt or abandon, and what was learned.

A key result goes to the team meeting when it is moving the wrong way or
not working, or when its planned actions didn't happen two weeks running.
"""
from datetime import date, timedelta

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from . import auth, forms, rules, scorecards, spc
from .schema import columns

bp = Blueprint("improvement", __name__, url_prefix="/improvement")

OBJECTIVE_FIELDS = ["objective_name", "purpose", "org_unit_key", "owner_email", "quarter_key", "status"]
KR_FIELDS = ["kr_name", "measure_code", "method", "prediction", "owner_email", "sort_order"]
DECISION_FIELDS = ["decision", "learning"]
LABELS = {
    "objective_name": "Objective", "purpose": "Why it matters", "org_unit_key": "Team", "owner_email": "Owner",
    "quarter_key": "Quarter", "status": "Status", "kr_name": "Key result", "measure_code": "Measure",
    "method": "Method", "prediction": "Prediction", "sort_order": "Order", "decision": "Decision",
    "learning": "What we learned",
}
# Status words and how they look. "alert" ones go to the team meeting.
STATUS = {
    "moving": ("Moving as predicted", "good"),
    "wrong_way": ("Moving the wrong way", "alert"),
    "no_change": ("No change yet", "warn"),
    "too_early": ("Too early to tell", "muted"),
    "not_started": ("Not started", "warn"),
    "running": ("Running", "muted"),
    "early_evidence": ("Early evidence", "muted"),
    "working": ("Working", "good"),
    "not_working": ("Not working", "alert"),
}
STAGE_TESTS = {
    "not_started": "The method isn't in place yet.",
    "running": "The method is in place, but there's no evidence yet.",
    "early_evidence": "There's some evidence, but not enough to judge.",
    "working": "The evidence matches the prediction.",
    "not_working": "There's enough evidence, and it doesn't match the prediction.",
}
ACTIONS = {"yes": "Yes", "partly": "Partly", "no": "No"}
MIN_VALUES = 8  # values since the quarter started before "no change" can be said


def measure_status(summary, since):
    """What a key result's measure shows since its quarter started, decided by
    the chart: a signal in the better direction, the worse direction, or
    none. Returns (code, why)."""
    chart = summary["chart"] if summary else None
    if not chart or not chart.points or not chart.current.has_limits:
        return "too_early", "The measure doesn't have enough values for a process behaviour chart yet."
    starts = {p["period_key"]: p["start_date"] for p in
              g.repo.find("periods", "period_key IN (%s)" % ",".join("?" * len(chart.points)),
                          tuple(p.key for p in chart.points))}
    recent = [p for p in chart.points if since is None or (starts.get(p.key) and starts[p.key] >= since)]
    signals = [p for p in recent if p.signal]
    polarity = summary["measure"]["polarity"]
    if signals:
        last = signals[-1]
        meaning = spc.meaning(last.direction, polarity)
        better = "better" if meaning == "improvement" else "worse"
        why = (f"Signal on the chart in {last.label}, in the {better} direction: "
               + ", ".join(spc.RULE_TEXT[r] for r in last.rules) + ".")
        if meaning == "improvement":
            return "moving", why
        if meaning == "concern":
            return "wrong_way", why
    if len(recent) < MIN_VALUES:
        return "too_early", (f"No signal yet, and only {len(recent)} value{'' if len(recent) == 1 else 's'} since the "
                             f"quarter started: at least {MIN_VALUES} are needed to say nothing has changed.")
    return "no_change", f"No signal in the {len(recent)} values since the quarter started: normal variation."


def week_start(d=None):
    return rules.week_start(d or date.today())


def current_quarter(repo, today=None):
    today = (today or date.today()).isoformat()
    rows = repo.find("periods", "period_type = 'quarterly' AND start_date <= ? AND end_date >= ?", (today, today))
    if rows:
        return rows[0]
    rows = repo.find("periods", "period_type = 'quarterly' AND start_date <= ?", (today,), order="start_date DESC",
                     limit=1)
    return rows[0] if rows else None


def _options(name):
    if name == "org_unit_key":
        return [(u["org_unit_key"], u["unit_name"]) for u in g.repo.find("org_units", "active = 1", order="unit_name")]
    if name == "owner_email":
        return [(p["email"], p["display_name"]) for p in g.repo.find("people", "active = 1", order="display_name")]
    if name == "quarter_key":
        return [(q["period_key"], q["period_label"]) for q in
                g.repo.find("periods", "period_type = 'quarterly'", order="start_date DESC")]
    if name == "measure_code":
        return [(m["measure_code"], f"{m['measure_name']} ({m['measure_code']})")
                for m in g.repo.find("measures", "status = 'active'", order="measure_name")]
    col = columns_for(name)
    if col.choices:
        return [(c, forms.label(c)) for c in col.choices]
    return None


def columns_for(name):
    for table in ("improvement_objectives", "key_results"):
        cols = columns(table)
        if name in cols:
            return cols[name]
    raise KeyError(name)


def _fields(table, names, row):
    cols = columns(table)
    return [dict(col=cols[n], name=n, label=LABELS.get(n, forms.label(n)), hint=cols[n].description,
                 value=(row or {}).get(n), readonly=False, options=_options(n)) for n in names]


def _read(table, names):
    """Parse the posted fields. Returns (values, errors)."""
    cols = columns(table)
    values, errors = {}, {}
    for n in names:
        v, err = forms.parse_field(cols[n], request.form.get(n))
        values[n] = v
        if err:
            errors[n] = err
        elif v is not None and (_options(n) is not None) and str(v) not in {str(o) for o, _ in _options(n)}:
            errors[n] = f"Choose {LABELS.get(n, n).lower()} from the list."
    return values, errors


def can_edit_objective(obj):
    return g.role == "admin" or (g.role == "standard" and obj["owner_email"] == g.person["email"])


def can_edit_kr(kr, obj):
    return can_edit_objective(obj) or (g.role == "standard" and kr["owner_email"] == g.person["email"])


def _quarter_start(kr):
    obj = g.repo.get("improvement_objectives", kr["objective_key"])
    q = g.repo.get("periods", obj["quarter_key"]) if obj else None
    return q["start_date"] if q else None


def kr_view(kr, weeks=8):
    """A key result with its status, evidence, chart and tasks, for the pages."""
    checkins = g.repo.find("kr_evidence", "kr_key = ?", (kr["kr_key"],), order="week_start")
    latest = checkins[-1] if checkins else None
    measure = g.repo.get("measures", kr["measure_code"]) if kr["measure_code"] else None
    chart = scorecards.summary(g.repo, measure) if measure else None
    if measure:
        code, why = measure_status(chart, _quarter_start(kr))
    elif latest and latest["stage"]:
        code, why = latest["stage"], STAGE_TESTS[latest["stage"]]
    else:
        code, why = None, None
    stalled = len(checkins) >= 2 and all(c["actions_done"] == "no" for c in checkins[-2:])
    text, tone = STATUS[code] if code else ("Not checked in yet", "muted")
    reasons = ([text] if tone == "alert" else []) + (["planned actions didn't happen two weeks running"] if stalled else [])
    return dict(kr=kr, checkins=checkins, recent=checkins[-weeks:], latest=latest, chart=chart,
                status=code, status_text=text, tone=tone, why=why, stalled=stalled,
                needs_meeting=bool(reasons), meeting_reason="; ".join(reasons).capitalize(),
                tasks=g.repo.find("tasks", "kr_key = ?", (kr["kr_key"],), order="status, task_code"),
                problems=g.repo.find("problems", "source = 'key_result' AND source_key = ?", (kr["kr_key"],)))


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------
@bp.route("/")
@auth.login_required
def index():
    quarters = g.repo.find("periods", "period_type = 'quarterly'", order="start_date DESC")
    cur = current_quarter(g.repo)
    qkey = request.args.get("quarter") or (cur["period_key"] if cur else None)
    if not request.args.get("quarter") and not g.repo.count("improvement_objectives", "quarter_key = ?", (qkey,)):
        latest = g.repo.conn.execute(
            "SELECT o.quarter_key FROM improvement_objectives o JOIN periods p ON p.org_id = o.org_id"
            " AND p.period_key = o.quarter_key WHERE o.org_id = ? ORDER BY p.start_date DESC LIMIT 1",
            (g.repo.org_id,)).fetchone()
        qkey = latest[0] if latest else qkey
    quarter = g.repo.get("periods", qkey) if qkey else None
    objectives = g.repo.find("improvement_objectives", "quarter_key = ?", (qkey,), order="objective_key") if qkey else []
    views = []
    for o in objectives:
        krs = g.repo.find("key_results", "objective_key = ? AND active = 1", (o["objective_key"],),
                          order="sort_order, kr_key")
        views.append((o, [kr_view(k) for k in krs]))
    mine = g.repo.count("key_results", "owner_email = ? AND active = 1", (g.person["email"],))
    return render_template("improvement/index.html", views=views, quarter=quarter, quarters=quarters, mine=mine,
                           teams={u["org_unit_key"]: u["unit_name"] for u in g.repo.find("org_units")},
                           names={p["email"]: p["display_name"] for p in g.repo.find("people")})


@bp.route("/objective")
@auth.login_required
def objective():
    obj = g.repo.get("improvement_objectives", request.args.get("key", ""))
    if obj is None:
        abort(404)
    krs = g.repo.find("key_results", "objective_key = ? AND active = 1", (obj["objective_key"],), order="sort_order, kr_key")
    return render_template("improvement/objective.html", obj=obj, krs=[kr_view(k, weeks=13) for k in krs],
                           quarter=g.repo.get("periods", obj["quarter_key"]),
                           team=g.repo.get("org_units", obj["org_unit_key"]) if obj["org_unit_key"] else None,
                           names={p["email"]: p["display_name"] for p in g.repo.find("people")},
                           can_edit=can_edit_objective(obj), can_edit_kr=lambda k: can_edit_kr(k, obj),
                           can_task=g.role in ("admin", "standard"))


def _save(table, names, row, key_conf, extra=None, back=None):
    values, errors = _read(table, names)
    if not errors:
        values.update(extra or {})
        errors.update(forms.check_refs(g.repo, table, values))
    if errors:
        return None, values, errors
    me = g.person["email"]
    key_col = {"improvement_objectives": "objective_key", "key_results": "kr_key"}[table]
    with g.repo.transaction():
        if row:
            g.repo.update(table, row[key_col], values, me)
            key = row[key_col]
        else:
            key = forms.make_key({"key": key_conf}, {}, g.repo, table)
            g.repo.insert(table, dict(values, **{key_col: key}), me)
    return key, values, {}


@bp.route("/objective/new", methods=["GET", "POST"])
@bp.route("/objective/edit", methods=["GET", "POST"])
@auth.login_required
def edit_objective():
    row = g.repo.get("improvement_objectives", request.args.get("key", "")) if request.args.get("key") else None
    if request.args.get("key") and row is None:
        abort(404)
    if (row and not can_edit_objective(row)) or (not row and g.role not in ("admin", "standard")):
        abort(403)
    errors, values = {}, row or {"owner_email": g.person["email"], "status": "active",
                                 "quarter_key": (current_quarter(g.repo) or {}).get("period_key")}
    if request.method == "POST":
        key, values, errors = _save("improvement_objectives", OBJECTIVE_FIELDS, row, ("sequence", "IMP-", 4))
        if not errors:
            flash("Objective saved. Now add its key results: how you'll know it worked.")
            return redirect(url_for("improvement.objective", key=key))
    return render_template("improvement/form.html", title="Change objective" if row else "Add an improvement objective",
                           fields=_fields("improvement_objectives", OBJECTIVE_FIELDS, values), errors=errors,
                           back=url_for("improvement.objective", key=row["objective_key"]) if row else
                           url_for("improvement.index"), intro=None), (400 if errors else 200)


@bp.route("/kr/new", methods=["GET", "POST"])
@bp.route("/kr/edit", methods=["GET", "POST"])
@auth.login_required
def edit_kr():
    row = g.repo.get("key_results", request.args.get("key", "")) if request.args.get("key") else None
    if request.args.get("key") and row is None:
        abort(404)
    obj = g.repo.get("improvement_objectives", row["objective_key"] if row else request.args.get("objective", ""))
    if obj is None:
        abort(404)
    if not (can_edit_kr(row, obj) if row else can_edit_objective(obj)):
        abort(403)
    names = KR_FIELDS + (DECISION_FIELDS if row else [])
    errors, values = {}, row or {"owner_email": g.person["email"]}
    if request.method == "POST":
        extra = None if row else dict(objective_key=obj["objective_key"], active=True)
        key, values, errors = _save("key_results", names, row, ("sequence", "KR-", 5), extra)
        if not errors:
            flash("Key result saved.")
            return redirect(url_for("improvement.objective", key=obj["objective_key"]))
    intro = ("A key result is a small experiment. Say what you'll change (the method) and what you expect to see "
             "(the prediction). Without a method, a key result is just a target.")
    return render_template("improvement/form.html", title=("Change key result" if row else f"Add a key result to: {obj['objective_name']}"),
                           fields=_fields("key_results", names, values), errors=errors, intro=intro,
                           back=url_for("improvement.objective", key=obj["objective_key"])), (400 if errors else 200)


@bp.route("/score", methods=["GET", "POST"])
@auth.login_required
def score():
    """Check in my key results for a week, from facts: did the planned actions
    happen, and, where there's no measure, which stage has the evidence reached?"""
    try:
        week = week_start(date.fromisoformat(request.values.get("week", "")))
    except ValueError:
        week = week_start()
    active = {o["objective_key"]: o for o in g.repo.find("improvement_objectives", "status = 'active'")}
    mine = [k for k in g.repo.find("key_results", "owner_email = ? AND active = 1", (g.person["email"],),
                                   order="objective_key, sort_order, kr_key") if k["objective_key"] in active]
    existing = {c["kr_key"]: c for c in g.repo.find("kr_evidence", "week_start = ?", (week.isoformat(),))}

    def before(k):
        rows = g.repo.find("kr_evidence", "kr_key = ? AND week_start < ?", (k["kr_key"], week.isoformat()),
                           order="week_start DESC", limit=1)
        return rows[0] if rows else None
    previous = {k["kr_key"]: before(k) for k in mine}
    errors = {}
    if request.method == "POST":
        if g.role == "viewer":
            abort(403)
        if week > week_start():
            abort(400)
        rows = []
        for k in mine:
            kk = k["kr_key"]
            actions = (request.form.get(f"actions-{kk}") or "").strip()
            stage = (request.form.get(f"stage-{kk}") or "").strip() or None
            evidence = (request.form.get(f"evidence-{kk}") or "").strip() or None
            if k["measure_code"]:
                stage = None  # the chart decides
            if not actions and not stage and not evidence:
                continue
            if actions not in ACTIONS:
                errors[f"actions-{kk}"] = "Say whether this week's planned actions happened."
            if not k["measure_code"]:
                if stage not in STAGE_TESTS:
                    errors[f"stage-{kk}"] = "Choose the stage the evidence has reached."
                else:
                    was = (previous[kk] or {}).get("stage") or "not_started"
                    if stage != was and not evidence:
                        errors[f"evidence-{kk}"] = ("Say what the evidence is: the stage has changed from "
                                                    f"{STATUS[was][0].lower()} to {STATUS[stage][0].lower()}.")
            rows.append((k, actions, stage, evidence))
        if not errors:
            me = g.person["email"]
            with g.repo.transaction():
                for k, actions, stage, evidence in rows:
                    key = f"{k['kr_key']}|{week.isoformat()}"
                    fields = dict(actions_done=actions, stage=stage, evidence=evidence)
                    if k["kr_key"] in existing:
                        g.repo.update("kr_evidence", key, fields, me)
                    else:
                        g.repo.insert("kr_evidence", dict(fields, evidence_key=key, kr_key=k["kr_key"],
                                                          week_start=week), me)
            flash(f"Check-ins saved for the week of {week.strftime('%d %b %Y')}.")
            return redirect(url_for("improvement.score", week=week.isoformat()))
    views = {k["kr_key"]: kr_view(k) for k in mine}
    return render_template("improvement/score.html", week=week, mine=mine, active=active, existing=existing,
                           previous=previous, views=views, errors=errors, form=request.form, actions=ACTIONS,
                           stages=STAGE_TESTS, status=STATUS, prev_week=week - timedelta(days=7),
                           next_week=week + timedelta(days=7), this_week=week_start()), (400 if errors else 200)
