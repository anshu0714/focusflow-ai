# AI/ML Upgrade Roadmap

Research question: Do learned task-duration estimates and uncertainty buffers improve simulated deadline completion under the same availability and workload constraints?

Keep the local FastAPI, SQLite, and React architecture. The existing greedy scheduler and user-entered estimates are the baseline. Preserve explicit schedule confirmation. No paid service or GPU is required.

## Week 1 — Task timers

Implemented. Apply the timer migration before running the updated API against an existing local database.

- Store server-timestamped sessions with an estimate snapshot and allow one running session per account. Provide Start/Stop and a live total on each task.
- Verify that repeated sessions accumulate, a refresh restores the running timer, duplicate requests are safe, accounts stay isolated, and completion stops a running session atomically.
- Local demo: apply Alembic migrations, start a task timer, reload, stop it, repeat, then complete the task while its timer is running. Check the total and try starting another task while the first timer is running.
- Begin collecting genuine task outcomes as soon as the timer is usable. Existing task estimates and scheduled durations are not actual effort.

## Week 2 — Corrections and pilot

Feedback workflow implemented. Apply the feedback migration and use **Time history** on a task card to add missed time, adjust a finished session, or record an optional note. Pilot data collection is ready to begin.

Local demo: start and stop a timer, then open **Time history** to review the session. Open the **Add time** dialog and save 120 seconds with a note. Use the entry's edit icon to open the correction dialog and save 90 seconds. Confirm that the task total drops by 30 seconds while the original 120 seconds remains visible. Mark the task complete and check the completion summary.

- Add a session history, manual entries, corrections with original values retained, optional notes, and a completion summary. Distinguish timed, manual, and corrected observations.
- Capture completion time and define how reopened tasks and incomplete or interrupted sessions enter the dataset. Keep an immutable pre-work estimate snapshot and treat untracked work as missing data.
- Verify input bounds, ownership, retry behavior, and accurate totals after corrections. Begin or continue consented pilot logging. Keep free-text notes out of training exports.
- The initial cohort should use completed tasks with a known completion timestamp, positive recorded effort, and a first-session estimate recorded before work. Use timer-only tasks as the primary cohort. Evaluate manual and corrected entries separately. A manual entry's timestamp records when it was logged, so do not infer when work occurred. Exclude known reopened or partially tracked tasks from the first pilot unless the research protocol treats all sessions as one continuous work item. Reopening clears the current completion timestamp and retains sessions. Document if reopening history is unavailable in exported data.
- Freeze dated pilot snapshots before splitting data. Corrections made after a historical prediction cutoff must not enter that prediction's training data. Week 2 records the current correction and original duration, so do not reconstruct historical snapshots from the current database alone.

## Week 3 — Duration prediction and uncertainty

Offline predictor and evaluation implemented. See [duration pilot commands](../evaluation/README.md#duration-pilot-week-3). Real-world evaluation requires two dated snapshots. Live scheduling continues to use the original estimate while evidence is collected.

- Evaluate the original estimate against a simple historical estimate-to-actual correction. Test a lightweight regression only if enough outcomes are available.
- Use the original estimate during cold start. Compare fixed and history-based buffers using held-out observations. Report empirical coverage and buffer size before enabling calibrated claims.
- Split chronologically, use only outcomes available at prediction time, and keep participants grouped when evaluating new-user generalization.

## Week 4 — Constraint optimization

Implemented as an offline comparison with the production greedy baseline. See [Week 4 comparison commands](../evaluation/README.md#greedy-vs-cp-sat-week-4). Live preview and confirmation continue to use greedy while the comparison is evaluated.

The first local run used OR-Tools 9.15.6755. Across 11 synthetic workloads per duration profile, the greedy and CP-SAT on-time placement counts were 3 vs 5 (original), 2 vs 3 (predicted), and 1 vs 1 (buffered), out of 7 eligible deadline tasks per profile. All 66 proposals passed validation and all 33 CP-SAT runs reached OPTIMAL without fallback. Week 5–6 will evaluate realized outcomes by replaying actual durations.

- Compare greedy placement with a time-limited local OR-Tools CP-SAT solver under the same availability, capacity, breaks, deadline rules, and duration inputs.
- Compare both solvers with original, predicted point, and buffered durations to isolate effects. Keep the validator and explicit confirmation. Report timeout/fallback status.

## Weeks 5–6 — Evaluation and write-up

The dashboard now includes a **Pilot** workspace that freezes and downloads training, workload, and testing artifacts in sequence. See [the UI collection steps](../evaluation/README.md#collect-and-export-from-focusflow).

Implemented and tested the [actual-duration replay](../evaluation/README.md#actual-duration-replay-weeks-56). The simulation feeds recorded effort into already-generated plans and tracks cascading delays, deferred tasks, deadline misses, and overruns. Plans are validated before replay.

The local database check found zero eligible timer-only outcomes, so real-pilot results are pending. In the reproducible synthetic demo, both workloads had five eligible deadlines combined. Greedy finished 1/5 on time and CP-SAT finished 2/5 on time under each of the four duration profiles. Each solver deferred one task and ran ten minutes over the work budget. For the same five fictional tasks, point MAE was 23 minutes for both original and predicted estimates. Fixed buffer coverage was 2/5 and adaptive coverage was 3/5. These figures verify replay behavior on the fixture. The real comparison needs a consented training snapshot, a pre-work workload manifest, and a later measured holdout snapshot.

- Report duration MAE and bias, empirical coverage and buffer size, simulated deadline completion across all eligible dated tasks, unscheduled workload, violations, and solver runtime.
- Compare paired workloads and check sensitivity to corrected or manual entries. Use synthetic scenarios for solver stress tests and clearly label pilot evidence. Do not infer real-world productivity gains from replay.
- Defer deadline-risk classification and automatic rescheduling. Revisit only after the core comparison and data review.
