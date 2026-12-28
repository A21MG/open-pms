# Improvement objectives and solving problems

Open PMS treats improvement as a series of small experiments, in the plan-do-study-act cycle Deming taught, and treats problems the lean way: understand the cause before deciding what to change.

## Improvement objectives

An improvement objective says where a team wants to be this quarter, and why that matters to the people it serves. Each one is tested with a few key results.

### Key results are experiments, not targets

A key result such as "win rate at 40%" sets a target but says nothing about how to get there. Deming's question for any goal was: by what method? So every key result in Open PMS has:
- **Method:** what will change in the way the work is done.
- **Prediction:** what we expect to see, and by when.
- **Measure (optional):** a measure whose process behaviour chart shows whether the change is working. A real improvement shows up as a signal, then as a new phase, not as one good month.

Open PMS won't save a key result without a method and a prediction.

### The cycle

The objective page shows each key result as plan, do, study, act:
1. **Plan:** the method and the prediction.
2. **Do:** the tasks that carry out the change. Add them from the key result, and they link back to it.
3. **Study:** every week the owner checks the key result in, from facts rather than how the week felt (see below). The status comes from the measure's chart if there is one, and from the evidence stage if there isn't.
4. **Act:** at the end, decide:
   - **adopt:** it worked, so make it the standard way;
   - **adapt:** change it and test again;
   - **abandon:** it didn't work.

   Write down what was learned, whatever the decision. An abandoned key result that taught you something is a good result.

### Status: facts, not feelings

A score from 0 to 10 changes with someone's mood, how busy they are, or the time of day, and on a chart that noise can look like a trend. So the status of a key result is decided by things two people would agree on.

**With a measure**, its process behaviour chart decides, looking only at values since the quarter started:

| Status | When |
|---|---|
| Moving as predicted | A signal in the better direction |
| Moving the wrong way | A signal in the worse direction |
| No change yet | At least 8 values and no signal: normal variation |
| Too early to tell | Fewer than 8 values and no signal |

A monthly measure only has three values in a quarter, so it usually says "too early to tell" unless there's a clear signal. That's honest: three months of normal variation can't show a change.

**Without a measure**, the owner picks the stage the evidence has reached. Each has a plain test:

| Stage | Test |
|---|---|
| Not started | The method isn't in place yet |
| Running | The method is in place, but there's no evidence yet |
| Early evidence | There's some evidence, but not enough to judge |
| Working | The evidence matches the prediction |
| Not working | There's enough evidence, and it doesn't match the prediction |

Moving to a different stage needs a line of evidence: something someone else could check, such as a count, a date, a document or what you saw.

**Every key result** also answers one question each week: did this week's planned actions happen? Yes, partly or no. That's a fact about the method, and a run of "no" is an early warning.

### Going to the team meeting

A key result goes to the team meeting as a problem, and can be raised with one click, when:
- it's moving the wrong way, or not working; or
- its planned actions didn't happen two weeks running.

### Checking in

Go to **Improvement > Check in my key results**. It lists the key results you own in active objectives. For each, say whether the planned actions happened and, if there's no measure, the stage, with the evidence if it changed. Checking in again in the same week replaces that week's answers. You can go back to earlier weeks but not ahead.

The 0 to 10 confidence scores recorded before this change are kept (in `kr_checkins`, in the full data model export) but no longer shown or collected.

### Who can do what

- Anyone signed in can read objectives.
- Standard users and admins can add an objective. They become its owner.
- The objective's owner (or an admin) changes it and adds key results.
- A key result's owner can change it and record the decision.

## Solving problems the lean way

Problems are still raised from **My week**, a team page, a scorecard signal or a key result that needs attention. Each problem now has a section called **Understand it before solving it**:
- **Kind of cause:**
  - **Special cause:** something unusual happened, such as a system outage or a one-off mistake. Find it and deal with it.
  - **Common cause:** the way the work is designed. Most problems are this kind, and blaming or pushing people won't fix them. The process has to change.
  - **Not known yet.**
- **What we saw where the work is done:** go and look before deciding anything.
- **Root cause:** ask why, and why again, until you reach something in the process you can change. It usually takes about five whys.
- **Countermeasure:** what will be changed to deal with the cause.
- **Did it work?** What happened after the change, and how you know, for example a new phase on the measure's chart.

**Closing a problem in the process (common cause) needs a countermeasure and evidence that it worked.** A problem isn't solved when a task is ticked off, only when the process has changed and the change has been checked.

### Problems and tasks

One problem often needs several tasks. Add them from the problem's page with **Add a task for this problem**. They're listed on the problem, and each task links back to it. Tasks stay open until they're done, and carry over week to week as before.

### From a signal

On a scorecard, each signal in the **For the team meeting** list has a link to raise a problem. The problem starts filled in with the measure and what the chart found. The first step is to look at the chart, then go and see.

## In exports

The quarterly report pack now includes the quarter's improvement objectives, key results and weekly check-ins. Its prompt asks the AI (or you) to report each key result's method, prediction, where the evidence ended up, whether the planned actions happened, the decision and learning, and, for process problems, what was tried and whether it worked. It also warns against presenting a single period's rise or fall as news.
