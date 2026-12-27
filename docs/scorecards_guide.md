# Scorecards and process behaviour charts

A scorecard is a team's short list of measures, about 10, that it looks at every week or month. Each measure is shown as a process behaviour chart, so the conversation is about what has really changed, not about normal ups and downs.

## Why charts, not just red and green

Every process varies. A count of calls, enquiries or cases will be a bit higher one week and a bit lower the next, for no particular reason. Red, amber and green compare each single value with a target, so they change colour with that normal variation. Teams then spend meetings explaining noise, and changing things in response, which makes the process more erratic, not less. W. Edwards Deming called this tampering.

A process behaviour chart (an XmR chart) works out how much a measure normally varies from its own history, and marks only the points that are unlikely to be chance.

For example, a sample scorecard that came with a common weekly meeting template had these weekly figures:
- **Return visits:** 1, 0, 2, 1, 1, 0, 1, 3. The template turned week 8 red and made it an issue. The chart shows this process normally runs between 0 and 4 a week, so 3 is noise.
- **Quote win rate:** 42%, 38%, 45%, 41%, 36%, 33%, 31%, 29%. Six falls in a row: the chart marks this as a real signal.
- **Overdue invoices:** rising for eight weeks running. A strong signal, which red and green only report as "behind".

## Reading a chart

- **The shaded band** is the normal range (the natural process limits). Values inside it are normal variation.
- **The solid line** is the average.
- **The dotted line** is the target, if there is one.
- **A larger dot** is a signal. Blue is an improvement and orange a concern (worked out from whether higher or lower is better), and it is always written in words too.

A value counts as a signal when any of these is true:
- it is outside the normal range;
- 7 or more values in a row are on the same side of the average (a shift);
- 6 or more values in a row each rise, or each fall (a trend);
- 2 of 3 values in a row are more than two-thirds of the way to the same limit.

These rules are set in one place, `openpms/spc.py`, if your organisation uses different ones.

**Provisional limits.** A chart needs at least 8 values to work out its limits. Until it has 20, the limits are marked provisional. After 20, they are fixed, so later values are judged against a stable baseline.

## Can the process meet its target?

The scorecard compares the target with the normal range:
- **Met almost every time:** the whole normal range is on the right side of the target.
- **Inside the normal range:** the process will hit and miss the target by chance. Expect it to change colour often; that says nothing about performance.
- **Can't be reached without changing the process:** the target is outside the normal range on the wrong side. More effort or pressure won't get there. Someone needs to change how the work is done, which is management's job.
- **Process changing:** there is a recent signal, so it's too soon to say.

## What to bring to the team meeting

Each scorecard starts with a short "For the team meeting" list:
- **Concerns:** ask why, and go to where the work is done to see.
- **Improvements:** find out what changed, so it can be kept.
- **Targets that can't be reached:** these need the process changing.

If there are no signals, there is nothing to react to. That is good news, and it frees the meeting for improving the process.

Red, amber and green are still shown, for reports that need them. But the signals decide what the team discusses.

## Phases: when the process really changes

When you know the process has changed (a new way of working, a changed definition, a new system), start a new phase on the measure's chart: choose the first period after the change and say what changed. The limits are then worked out again from that period, so the chart shows the new normal. Measure owners and admins can do this, and it is recorded in the audit log.

Only start a phase for a change you know about. Starting one just because the values moved hides the very signals the chart is for.

## Setting up a scorecard (admins)

1. **Admin > Scorecards > Add:** name it, choose the team (or leave blank for the whole organisation), and write its purpose from the point of view of the people the team serves.
2. **Admin > Scorecard measures > Add:** add each measure, with an optional section heading (such as Demand, Flow or Quality) and a sort order.

Choosing measures:
- **Start from purpose.** Pick measures that tell you how well the purpose is met from the customer's point of view, such as how long things take end to end, or how often work has to be redone. Avoid measures of activity for its own sake.
- **Keep it short.** About 10 measures is plenty.
- **Charts work for numbers, counts, percentages and money.** Text and yes/no measures are listed without a chart.
