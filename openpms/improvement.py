"""Improvement objectives: OKRs run as plan-do-study-act cycles.

An objective says where a team wants to be. Each key result is a small
experiment:
- Plan:  the method (what will change in the way the work is done) and a
         prediction (what we expect to see, and by when). Deming's question
         for any goal: by what method?
- Do:    tasks linked to the key result.
- Study: a weekly confidence score (0 to 10) that the prediction will come
         true, beside the measure's process behaviour chart when there is one.
- Act:   at the end, adopt, adapt or abandon, and what was learned.

A key result scored 6 or less can be raised as a problem for the team
meeting.
"""
from datetime import date, timedelta

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from . import auth, forms, rules, scorecards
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
BANDS = [(3, "Off track"), (6, "At risk"), (10, "On track")]


def band(score):
    if score is None:
        return None
    return next(text for top, text in BANDS if score <= top)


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


def kr_view(kr, weeks=8):
    """A key result with its scores, chart and tasks, for the pages."""
    checkins = g.repo.find("kr_checkins", "kr_key = ?", (kr["kr_key"],), order="week_start")
    latest = checkins[-1] if checkins else None
    measure = g.repo.get("measures", kr["measure_code"]) if kr["measure_code"] else None
    return dict(kr=kr, checkins=checkins, recent=checkins[-weeks:], latest=latest,
                band=band(latest["confidence"]) if latest else None,
                chart=scorecards.summary(g.repo, measure) if measure else None,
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
    """Score my key results for a week: how confident am I in each prediction?"""
    try:
        week = week_start(date.fromisoformat(request.values.get("week", "")))
    except ValueError:
        week = week_start()
    active = {o["objective_key"]: o for o in g.repo.find("improvement_objectives", "status = 'active'")}
    mine = [k for k in g.repo.find("key_results", "owner_email = ? AND active = 1", (g.person["email"],),
                                   order="objective_key, sort_order, kr_key") if k["objective_key"] in active]
    existing = {c["kr_key"]: c for c in g.repo.find("kr_checkins", "week_start = ?", (week.isoformat(),))}
    errors = {}
    if request.method == "POST":
        if g.role == "viewer":
            abort(403)
        if week > week_start():
            abort(400)
        rows = []
        for k in mine:
            raw = (request.form.get(f"score-{k['kr_key']}") or "").strip()
            note = (request.form.get(f"note-{k['kr_key']}") or "").strip() or None
            if raw == "":
                continue
            if not raw.isdigit() or not 0 <= int(raw) <= 10:
                errors[f"score-{k['kr_key']}"] = "Choose a score from 0 to 10."
                continue
            rows.append((k, int(raw), note))
        if not errors:
            me = g.person["email"]
            with g.repo.transaction():
                for k, conf, note in rows:
                    key = f"{k['kr_key']}|{week.isoformat()}"
                    if k["kr_key"] in existing:
                        g.repo.update("kr_checkins", key, dict(confidence=conf, note=note), me)
                    else:
                        g.repo.insert("kr_checkins", dict(checkin_key=key, kr_key=k["kr_key"], week_start=week,
                                                          confidence=conf, note=note), me)
            flash(f"Scores saved for the week of {week.strftime('%d %b %Y')}.")
            return redirect(url_for("improvement.score", week=week.isoformat()))
    return render_template("improvement/score.html", week=week, mine=mine, active=active, existing=existing,
                           errors=errors, form=request.form, prev_week=week - timedelta(days=7),
                           next_week=week + timedelta(days=7), this_week=week_start()), (400 if errors else 200)
