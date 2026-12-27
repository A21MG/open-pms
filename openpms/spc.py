"""Process behaviour charts (XmR charts): telling signals from noise.

Every process varies. A process behaviour chart works out how much a
measure normally varies (its natural process limits) and marks only the
points that are unlikely to be chance. Reacting to every rise and fall
(the usual red/green against a target) means chasing noise, which Deming
called tampering, and it makes things worse.

How the limits are worked out (Wheeler's XmR chart):
- centre line = the average of the baseline values
- moving range = the gap between each value and the one before
- natural process limits = average +/- 2.66 x average moving range
- the moving range chart's upper limit = 3.268 x average moving range

The baseline is the first BASELINE_MAX values of the current phase. A new
phase starts when someone records that the process has changed (a
countermeasure worked, a definition changed), so the limits are worked
out again from there.

Signal rules (set here, in one place):
- OUTSIDE: one point outside the natural process limits.
- SHIFT:   RUN_LENGTH or more points in a row on the same side of the
           centre line.
- TREND:   TREND_LENGTH or more points in a row, each higher than the one
           before (or each lower).
- NEAR:    two of three points in a row more than two-thirds of the way
           from the centre line to the same limit.
"""
from dataclasses import dataclass, field

MIN_POINTS = 8        # fewer than this: no limits, show a run chart only
BASELINE_MAX = 20     # limits are fixed once the baseline has this many points
RUN_LENGTH = 7
TREND_LENGTH = 6
SCALE = 2.66          # 3 / d2, d2 = 1.128 for moving ranges of two
MR_SCALE = 3.268

RULE_TEXT = {
    "outside": "outside the normal range",
    "shift": f"{RUN_LENGTH} or more in a row on one side of the average",
    "trend": f"{TREND_LENGTH} or more in a row rising or falling",
    "near": "2 of 3 close to a limit",
}


@dataclass
class Point:
    key: str            # period key
    label: str          # period label
    value: float
    phase: int = 0
    rules: list = field(default_factory=list)   # rule names this point is part of
    direction: str = ""                          # "up" or "down" when it is a signal

    @property
    def signal(self):
        return bool(self.rules)


@dataclass
class Phase:
    start: int          # index of the first point
    end: int            # index after the last point
    mean: float = None
    upper: float = None
    lower: float = None
    mr_mean: float = None
    mr_upper: float = None
    baseline: int = 0   # how many points the limits are based on
    reason: str = ""

    @property
    def has_limits(self):
        return self.mean is not None and self.upper is not None

    @property
    def provisional(self):
        return self.baseline < BASELINE_MAX


@dataclass
class Chart:
    points: list
    phases: list
    moving_ranges: list   # None for the first point of each phase

    @property
    def current(self):
        return self.phases[-1] if self.phases else None

    def latest_signal(self, last=3):
        """Signals among the last few points: what a team meeting looks at."""
        recent = [p for p in self.points[-last:] if p.signal]
        return recent[-1] if recent else None


def _limits(values, lower_bound=None, upper_bound=None):
    if len(values) < MIN_POINTS:
        return None
    base = values[:BASELINE_MAX]
    mean = sum(base) / len(base)
    mrs = [abs(base[i] - base[i - 1]) for i in range(1, len(base))]
    mr_mean = sum(mrs) / len(mrs)
    upper, lower = mean + SCALE * mr_mean, mean - SCALE * mr_mean
    if lower_bound is not None and lower < lower_bound:
        lower = lower_bound
    if upper_bound is not None and upper > upper_bound:
        upper = upper_bound
    return dict(mean=mean, upper=upper, lower=lower, mr_mean=mr_mean, mr_upper=MR_SCALE * mr_mean,
                baseline=len(base))


def _mark(points, idxs, rule, direction):
    """A shift or trend says which way the whole run is going, so it decides
    the direction of every point in it, ahead of single-point rules."""
    for i in idxs:
        if rule not in points[i].rules:
            points[i].rules.append(rule)
        if rule in ("shift", "trend"):
            points[i].direction = direction
        else:
            points[i].direction = points[i].direction or direction


def _signals(points, ph):
    seg = range(ph.start, ph.end)
    vals = [points[i].value for i in seg]
    idx = list(seg)
    if not ph.has_limits:
        return
    for i, v in zip(idx, vals):
        if v > ph.upper:
            _mark(points, [i], "outside", "up")
        elif v < ph.lower:
            _mark(points, [i], "outside", "down")
    # shift: a run on one side of the centre line (points on the line break it)
    run, side = [], 0
    for i, v in zip(idx, vals):
        s = (v > ph.mean) - (v < ph.mean)
        if s != 0 and s == side:
            run.append(i)
        else:
            run, side = ([i], s) if s != 0 else ([], 0)
        if len(run) >= RUN_LENGTH:
            _mark(points, run, "shift", "up" if side > 0 else "down")
    # trend: each point higher (or lower) than the one before
    run, step = [idx[0]] if idx else [], 0
    for k in range(1, len(idx)):
        d = (vals[k] > vals[k - 1]) - (vals[k] < vals[k - 1])
        if d != 0 and d == step:
            run.append(idx[k])
        else:
            run, step = ([idx[k - 1], idx[k]], d) if d != 0 else ([idx[k]], 0)
        if len(run) >= TREND_LENGTH:
            _mark(points, run, "trend", "up" if step > 0 else "down")
    # near a limit: 2 of 3 beyond two-thirds of the way to the same limit
    hi = ph.mean + (ph.upper - ph.mean) * 2 / 3
    lo = ph.mean - (ph.mean - ph.lower) * 2 / 3
    for k in range(len(idx) - 2):
        window = list(zip(idx[k:k + 3], vals[k:k + 3]))
        for test, direction in ((lambda v: v > hi, "up"), (lambda v: v < lo, "down")):
            hits = [i for i, v in window if test(v)]
            if len(hits) >= 2:
                _mark(points, hits, "near", direction)


def build(points, phase_starts=(), lower_bound=None, upper_bound=None):
    """points: [Point] in time order. phase_starts: {period key: reason}
    where the process changed and limits start again. lower_bound: the
    lowest possible value (0 for counts and percentages), upper_bound the
    highest (100 for percentages)."""
    starts = dict(phase_starts) if isinstance(phase_starts, dict) else {k: "" for k in phase_starts}
    cuts = [0] + [i for i, p in enumerate(points) if p.key in starts and i > 0]
    phases = []
    for n, start in enumerate(cuts):
        end = cuts[n + 1] if n + 1 < len(cuts) else len(points)
        ph = Phase(start, end, reason=starts.get(points[start].key, "") if points else "")
        lim = _limits([p.value for p in points[start:end]], lower_bound, upper_bound)
        if lim:
            for k, v in lim.items():
                setattr(ph, k, v)
        for p in points[start:end]:
            p.phase = n
        phases.append(ph)
    mrs = []
    for i, p in enumerate(points):
        first = any(ph.start == i for ph in phases)
        mrs.append(None if first else abs(p.value - points[i - 1].value))
    for ph in phases:
        _signals(points, ph)
    return Chart(points, phases, mrs)


def meaning(direction, polarity):
    """Whether a signal is good or bad news for this measure."""
    if not direction or polarity not in ("higher_is_better", "lower_is_better"):
        return "signal"
    good = (direction == "up") == (polarity == "higher_is_better")
    return "improvement" if good else "concern"


def capability(chart, target, polarity):
    """Can the process, as it stands, meet the target?

    Returns (code, words): "changing" (a recent signal means the limits
    don't describe it any more), "met" (it will meet it almost every time),
    "chance" (the target sits inside the normal range, so it will hit and
    miss by chance), "unable" (it can't reach the target without changing
    the process), or None when there's no target or no limits yet."""
    ph = chart.current
    if target is None or ph is None or not ph.has_limits or polarity not in ("higher_is_better", "lower_is_better"):
        return None, None
    if chart.latest_signal():
        return "changing", "The process is changing, so it's too soon to say whether it can meet the target."
    if ph.lower <= target <= ph.upper:
        return "chance", "The target is inside the normal range: the process will hit and miss it by chance."
    better = target < ph.lower if polarity == "higher_is_better" else target > ph.upper
    if better:
        return "met", "The process meets the target almost every time."
    return "unable", "The process can't reach the target as it stands. It needs changing, not more effort."


CAPABILITY_SHORT = {
    "changing": "Process changing: too soon to say.",
    "met": "Met almost every time.",
    "chance": "Inside the normal range: hit and miss by chance.",
    "unable": "Can't be reached without changing the process.",
}


def describe(point, polarity):
    """A sentence for a signal, e.g. "Concern: 6 or more in a row rising or falling"."""
    if not point or not point.signal:
        return "No signal: normal variation."
    kind = meaning(point.direction, polarity).capitalize()
    return f"{kind}: " + ", ".join(RULE_TEXT[r] for r in point.rules) + "."
