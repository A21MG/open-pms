"""Scorecards: a team's short list of measures, each as a process behaviour
chart, so the weekly or monthly conversation is about signals, not noise.

Signals lead: the scorecard says which measures have a real signal and
whether the process can meet its target. Red, amber and green against the
target stay visible for reports that need them.
"""
from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for
from markupsafe import Markup, escape

from . import auth, spc
from .measures import RAG_TEXT, fmt_value

bp = Blueprint("scorecards", __name__, url_prefix="/scorecards")

CHARTABLE = ("number", "percent", "gbp", "count")


def measure_chart(repo, measure):
    """(chart, latest reporting row) for a measure, from its approved values.
    chart is None for text and yes/no measures, or when there are no values."""
    rows = repo.find("rpt_values", "measure_code = ?", (measure["measure_code"],), order="period_end")
    latest = rows[-1] if rows else None
    if measure["unit"] not in CHARTABLE:
        return None, latest
    points = [spc.Point(r["period_key"], r["period_label"], r["value_number"])
              for r in rows if not r["value_missing"] and r["value_number"] is not None]
    if not points:
        return None, latest
    phases = {p["period_key"]: p["reason"] for p in repo.find("chart_phases", "measure_code = ? AND active = 1",
                                                              (measure["measure_code"],))}
    lower = 0 if measure["unit"] in ("count", "percent") else None
    upper = 100 if measure["unit"] == "percent" else None
    return spc.build(points, phases, lower_bound=lower, upper_bound=upper), latest


def summary(repo, measure):
    """Everything a scorecard row or chart page says about one measure."""
    chart, latest = measure_chart(repo, measure)
    target = latest["target_value"] if latest else None
    signal = chart.latest_signal() if chart else None
    cap_code, cap_text = spc.capability(chart, target, measure["polarity"]) if chart else (None, None)
    return dict(measure=measure, chart=chart, latest=latest, target=target, signal=signal,
                meaning=spc.meaning(signal.direction, measure["polarity"]) if signal else None,
                signal_text=spc.describe(signal, measure["polarity"]) if chart and chart.current.has_limits else
                ("Not enough values for limits yet." if chart else "No chart for this kind of measure."),
                capability=cap_code, capability_text=cap_text, capability_short=spc.CAPABILITY_SHORT.get(cap_code))


# ---------------------------------------------------------------------------
# Drawing (inline SVG: no JavaScript, works with the strict CSP)
# ---------------------------------------------------------------------------
def _fmt_num(measure, v):
    return fmt_value(measure, round(v, max(2, measure.get("decimal_places") or 0)) if v is not None else None)


def svg(s, width=720, height=240, mini=False):
    """An X chart: values, centre line, limits per phase, target, signals."""
    chart, m = s["chart"], s["measure"]
    if not chart or not chart.points:
        return Markup("")
    pts = chart.points
    vals = [p.value for p in pts]
    extras = [v for ph in chart.phases for v in (ph.upper, ph.lower) if v is not None]
    if s["target"] is not None and not mini:
        extras.append(s["target"])
    lo, hi = min(vals + extras), max(vals + extras)
    if hi == lo:
        hi, lo = hi + 1, lo - 1
    pad = (hi - lo) * 0.08
    lo, hi = lo - pad, hi + pad
    left, right, top_, bottom = (4, 4, 4, 4) if mini else (64, 16, 16, 36)
    pw, ph_ = width - left - right, height - top_ - bottom
    n = len(pts)

    def x(i):
        return left + (pw * (i + 0.5) / n)

    def y(v):
        return top_ + ph_ * (1 - (v - lo) / (hi - lo))

    out = []
    label = f"Process behaviour chart for {m['measure_name']}. {s['signal_text']}"
    out.append(f'<svg class="spc{" spc-mini" if mini else ""}" viewBox="0 0 {width} {height}" role="img" '
               f'aria-label="{escape(label)}" focusable="false">')
    for ph in chart.phases:
        if not ph.has_limits:
            continue
        x0, x1 = x(ph.start) - pw / n / 2, x(ph.end - 1) + pw / n / 2
        out.append(f'<rect class="spc-band" x="{x0:.1f}" y="{y(ph.upper):.1f}" width="{x1 - x0:.1f}" '
                   f'height="{max(0.5, y(ph.lower) - y(ph.upper)):.1f}"/>')
        for v, cls in ((ph.upper, "spc-limit"), (ph.lower, "spc-limit"), (ph.mean, "spc-centre")):
            out.append(f'<line class="{cls}" x1="{x0:.1f}" x2="{x1:.1f}" y1="{y(v):.1f}" y2="{y(v):.1f}"/>')
    if s["target"] is not None and not mini:
        out.append(f'<line class="spc-target" x1="{left}" x2="{width - right}" y1="{y(s["target"]):.1f}" '
                   f'y2="{y(s["target"]):.1f}"/>')
    path = " ".join(f'{"M" if i == 0 else "L"}{x(i):.1f} {y(p.value):.1f}' for i, p in enumerate(pts))
    out.append(f'<path class="spc-line" d="{path}"/>')
    r = 3 if mini else 4.5
    for i, p in enumerate(pts):
        cls = "spc-point"
        if p.signal:
            cls += " spc-" + spc.meaning(p.direction, m["polarity"])
        out.append(f'<circle class="{cls}" cx="{x(i):.1f}" cy="{y(p.value):.1f}" r="{r + (1.5 if p.signal else 0)}"/>')
    if not mini:
        ph = chart.current
        if ph.has_limits:
            for v in (ph.upper, ph.mean, ph.lower):
                out.append(f'<text class="spc-axis" x="{left - 6}" y="{y(v) + 4:.1f}" text-anchor="end">'
                           f'{escape(_fmt_num(m, v))}</text>')
        step = max(1, -(-n // 6))
        for i in range(0, n, step):
            out.append(f'<text class="spc-axis" x="{x(i):.1f}" y="{height - 12}" text-anchor="middle">'
                       f'{escape(pts[i].label)}</text>')
    out.append("</svg>")
    return Markup("".join(out))


@bp.app_context_processor
def helpers():
    return {"spc_svg": svg, "spc_rule_text": spc.RULE_TEXT}


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------
def _items(repo, key):
    items = repo.find("scorecard_measures", "scorecard_key = ? AND active = 1", (key,), order="sort_order, measure_code")
    measures = {m["measure_code"]: m for m in repo.find("measures")}
    return [(it, measures[it["measure_code"]]) for it in items if it["measure_code"] in measures]


@bp.route("/")
@auth.login_required
def index():
    cards = g.repo.find("scorecards", "active = 1", order="scorecard_name")
    teams = {u["org_unit_key"]: u["unit_name"] for u in g.repo.find("org_units")}
    counts = {}
    for c in cards:
        rows = [summary(g.repo, m) for _, m in _items(g.repo, c["scorecard_key"])]
        counts[c["scorecard_key"]] = (len(rows), sum(1 for r in rows if r["meaning"] == "concern"),
                                      sum(1 for r in rows if r["signal"]))
    return render_template("scorecards/index.html", cards=cards, teams=teams, counts=counts)


@bp.route("/view")
@auth.login_required
def view():
    card = g.repo.get("scorecards", request.args.get("key", ""))
    if card is None or not card["active"]:
        abort(404)
    rows, sections = [], []
    for it, m in _items(g.repo, card["scorecard_key"]):
        rows.append((it, summary(g.repo, m)))
        if it["section"] and it["section"] not in sections:
            sections.append(it["section"])
    names = {p["email"]: p["display_name"] for p in g.repo.find("people")}
    owners = {r["measure_code"]: r["email"] for r in g.repo.find("measure_roles", "role = 'owner' AND active = 1")}
    team = g.repo.get("org_units", card["org_unit_key"]) if card["org_unit_key"] else None
    return render_template("scorecards/view.html", card=card, rows=rows, names=names, owners=owners, team=team,
                           rag_text=RAG_TEXT)


def can_record_phase(measure):
    if g.role == "admin":
        return True
    return g.repo.count("measure_roles", "measure_code = ? AND email = ? AND role = 'owner' AND active = 1",
                        (measure["measure_code"], g.person["email"])) > 0


@bp.route("/chart", methods=["GET", "POST"])
@auth.login_required
def chart():
    m = g.repo.get("measures", request.values.get("measure", ""))
    if m is None:
        abort(404)
    errors = {}
    if request.method == "POST":
        if g.role == "viewer" or not can_record_phase(m):
            abort(403)
        period = request.form.get("period_key", "")
        reason = (request.form.get("reason") or "").strip()
        chart_, _ = measure_chart(g.repo, m)
        keys = [p.key for p in chart_.points[1:]] if chart_ else []
        if period not in keys:
            errors["period_key"] = "Choose the first period after the change, from the list."
        if not reason:
            errors["reason"] = "Say what changed, so others can see why the limits moved."
        key = f"{m['measure_code']}|{period}"
        if not errors and g.repo.get("chart_phases", key):
            errors["period_key"] = "A phase already starts in that period."
        if not errors:
            g.repo.insert("chart_phases", dict(phase_key=key, measure_code=m["measure_code"], period_key=period,
                                               reason=reason, active=True), g.person["email"])
            flash("New phase recorded. The limits are worked out again from that period.")
            return redirect(url_for("scorecards.chart", measure=m["measure_code"], scorecard=request.args.get("scorecard")))
    s = summary(g.repo, m)
    card = g.repo.get("scorecards", request.args.get("scorecard", "")) if request.args.get("scorecard") else None
    phases = g.repo.find("chart_phases", "measure_code = ? AND active = 1", (m["measure_code"],), order="period_key")
    labels = {p.key: p.label for p in s["chart"].points} if s["chart"] else {}
    owner = g.repo.find("measure_roles", "measure_code = ? AND role = 'owner' AND active = 1", (m["measure_code"],))
    return render_template("scorecards/chart.html", s=s, m=m, card=card, phases=phases, labels=labels, errors=errors,
                           form=request.form,
                           owner=owner[0]["email"] if owner else None, can_phase=g.role != "viewer" and can_record_phase(m),
                           fmt_num=lambda v: _fmt_num(m, v), rag_text=RAG_TEXT), (400 if errors else 200)
