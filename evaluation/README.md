# FocusFlow Day 2 evaluation

Run from the repository root with the existing backend environment. The original extraction and scheduling evaluators do not start the API or open the application database.

```bash
source backend/.venv/Scripts/activate
export PYTHONPATH=backend
python -m unittest discover -s evaluation -p 'test_*.py'
python evaluation/evaluate_scheduler.py
python evaluation/evaluate_ai.py --model qwen2.5:3b --limit 1
python evaluation/evaluate_ai.py --model qwen2.5:3b
python evaluation/summarize_day3.py
```

The AI commands require Ollama at `127.0.0.1:11434` with the named model installed. The one-note smoke run is optional. The full run overwrites its output. Each evaluator writes CSV and JSON under `evaluation/results/`. After both full runs, the summary script creates report tables and two standalone SVG charts in that directory. Archive the full-run files before rerunning if you need a record. Record the Git revision, Python version, Ollama version, model digest, hardware and whether the model was already warm. See `day3_environment.md` for the Day 3 setup.

## AI cases

The 28 hand-authored English notes cover 10 single-task, 10 multi-task and 8 ambiguous cases. Labels include a short action key, an exact timestamp or expected absence of a deadline, and duration and priority when annotated. Null duration or priority means that field is unscored. Null deadline means an absent deadline is expected. Compare timestamps as instants with offsets.

The harness calls the production adapter. Schema validity and task-count accuracy use all attempts as the denominator. Invalid model output and provider failures are reported separately. Automatic action matching greedily pairs titles one-to-one by token-set Jaccard overlap of at least 0.5. Unmatched predictions count against precision and unmatched labels count against recall. Deadline and priority accuracy and duration mean absolute error apply to matched tasks only, with denominators in the summary. Check the recorded pairs manually for paraphrases and false matches before interpreting the field scores. Timing includes adapter and validation time, including model loading if cold.

## Scheduling cases

Ten fixed scenarios cover normal load, overload, oversized work, impossible deadlines, overdue work, priority ordering, excluded weekdays, local offsets, a DST gap and break boundaries. Tasks are listed in creation order with optional priority, deadline and status. Three policies share the same production placement and confirmation checks. FIFO orders by creation time. EDF orders by deadline with undated tasks last and creation-time ties. FocusFlow also uses priority to order equal deadlines and undated tasks. No method may violate a non-overdue deadline. Already overdue tasks use the same production exception in all methods.

For each scenario and method, the output gives scheduled and unscheduled counts, scheduled minutes divided by requested active minutes, scheduled minutes divided by configured usable-day capacity, and on-time placements divided by all non-overdue dated tasks. A dated task left unscheduled counts against deadline satisfaction. Undefined rates are blank in CSV and null in JSON. The validator flag records whether a proposal failed its constraint or task-coverage checks. Reason accuracy applies only to the explicitly labeled conflicts. Repeatability compares two identical runs. Runtime is the median of 21 calls and excludes validation and CSV writing.

These synthetic cases establish reproducible behavior on targeted inputs. They do not estimate student productivity or benchmark commercial products.

## Duration pilot (Week 3)

Use a migrated SQLite database and explicitly select consented accounts by UUID. The exporter opens SQLite read-only, writes to a new file, and includes only pseudonyms, task IDs, timestamps, the first timer's estimate and summed duration. Keep snapshots outside version control and use the same pseudonyms across captures. The primary cohort excludes manual entries, current corrections, open sessions and zero effort. The database cannot reliably identify reopenings or partial tracking, so those need to be tracked in the pilot protocol.

From the repository root in PowerShell, substitute the database path and account UUID:

```powershell
backend/.venv/Scripts/python.exe evaluation/duration_snapshot.py backend/focusflow.db ACCOUNT_UUID p01 training.json
# After participants start and complete new tasks, capture the holdout.
backend/.venv/Scripts/python.exe evaluation/duration_snapshot.py backend/focusflow.db ACCOUNT_UUID p01 testing.json
backend/.venv/Scripts/python.exe evaluation/evaluate_duration.py training.json testing.json
```

For multiple participants, append `--also OTHER_ACCOUNT_UUID=p02` to both exports. Run the evaluator with `--grouped` to exclude the entire test participant's history and test transfer to unseen participants. The default mode uses each participant's own past. The holdout only scores tasks whose first timer starts after the frozen training snapshot, so a later correction to a training outcome does not feed back into that run.

The point prediction multiplies the original estimate by the median historical actual-to-estimated ratio once five eligible examples exist. Smaller histories use the original estimate. For the buffer comparison, reserve at least ten recent training-snapshot examples for calibration and require at least five fit observations completed before calibration starts. Compare a fixed 20% buffer and the nonnegative empirical 80th-percentile residual added to the same point prediction, on the same test tasks. The JSON reports sample counts, MAE, signed bias (predicted minus actual), one-sided coverage, and mean added minutes. A null buffer report indicates insufficient calibration history. Coverage is empirical and the synthetic tests establish mechanics only. The evaluator does not claim calibration or update application schedules.

## Greedy vs CP-SAT (Week 4)

From the repository root in PowerShell:

```powershell
backend/.venv/Scripts/python.exe -m pip install -r evaluation/requirements-cp-sat.txt
$env:PYTHONPATH = 'backend'
backend/.venv/Scripts/python.exe -m unittest discover -s evaluation -p 'test_*.py'
backend/.venv/Scripts/python.exe evaluation/evaluate_scheduler.py --cp-sat
```

The benchmark runs both schedulers on 11 synthetic cases with identical original, predicted, and buffered durations per pair. The predicted profile uses the Week 3 median-ratio function with synthetic history (median 1.2). The buffered profile adds 15 illustrative minutes. The production confirmation validator checks every proposal against the duration input for that run. Reports go to `evaluation/results/scheduler_cp_sat.json` and `.csv`. No application database is required.

CP-SAT maximizes the count of scheduled non-overdue deadline tasks first, then the sum of priority weights (high 4, medium 2, low 1). It uses a one-second solver limit, one worker, and a fixed seed. The report distinguishes solver status from fallback. If CP-SAT returns no usable solution or its solution scores below greedy, the experimental planner returns greedy and records why. Runtime includes model construction and greedy fallback preparation. The packing case intentionally favors the tested objective and shows a possible gain, while the buffered results measure planned placements under larger durations. Realized deadlines under actual durations remain a Week 5–6 evaluation.

## Actual-duration replay (Weeks 5–6)

### Collect and export from FocusFlow

Apply the latest Alembic migration and open **Pilot** in the dashboard. After logging a training batch with the task timers, enter a pseudonym and select **Freeze training**. The snapshot includes up to 1,000 eligible completed tasks. Configure availability in **Schedule**, then return to **Pilot** to select unstarted tasks and dates and save the workload. Time and complete every selected task before choosing **Freeze testing**. Keep the original estimates and use timer-only entries for the pilot.

Download `training.json`, `workloads.json`, and `testing.json` using the buttons in Pilot. One immutable pilot is stored per account and can be downloaded again after refresh. Keep the downloaded files private. Run the pilot command below from the folder containing the files or pass their full paths.

### Run the replay

From the repository root in PowerShell, after installing the optional CP-SAT requirements above:

```powershell
$env:PYTHONPATH = 'backend'
backend/.venv/Scripts/python.exe -m unittest discover -s evaluation -p 'test_*.py'
backend/.venv/Scripts/python.exe evaluation/replay_scheduler.py --demo
backend/.venv/Scripts/python.exe evaluation/replay_scheduler.py training.json testing.json workloads.json
```

The demo uses fictional elapsed times and writes `evaluation/results/scheduler_replay_demo.json` and `.csv`. The pilot command prints JSON and reads the two frozen duration snapshots from Week 3 plus the planning inputs recorded before work. Store pilot inputs and results privately. A workload manifest looks like this, with UUIDs and dates replaced by those in the pilot:

```json
{
  "workloads": [{
    "id": "p01-day01",
    "participant": "p01",
    "planned_at": "2026-12-14T08:00:00+05:30",
    "start_date": "2026-12-14",
    "end_date": "2026-12-14",
    "timezone": "Asia/Kolkata",
    "available_weekdays": [0, 1, 2, 3, 4],
    "daily_start_time": "09:00",
    "daily_end_time": "17:00",
    "daily_capacity_minutes": 240,
    "tasks": [{
      "task": "00000000-0000-0000-0000-000000000001",
      "estimated_minutes": 45,
      "due_at": "2026-12-14T12:00:00+05:30",
      "priority": "MEDIUM"
    }]
  }]
}
```

Freeze training before planning and freeze the manifest before the listed tasks begin. Use one workload per participant's planning episode. Use the same task IDs and pseudonyms in the test snapshot. Each listed task must have an eligible timer outcome and its estimate must match the recorded planning estimate. Record attrition separately if planned tasks have missing or unusable outcomes. The timer-only export doesn't support a separate manual/corrected sensitivity analysis yet. Compare modes on the same calibrated workloads when drawing conclusions about adaptive buffers.

Both schedulers receive whole-minute original, predicted, fixed (+20% of the predicted duration), and adaptive durations. Adaptive mode is omitted for a workload when calibration history is insufficient. Actual seconds become available only during replay. Follow the proposed chronological order, wait until each planned start, and retain 15-minute breaks. Overruns delay later work. If a task has already started, it runs to completion, and capacity or work-window overruns are counted. If the relevant limit has already been exhausted, defer the next task. Both deferred and unscheduled tasks count as misses in the non-overdue deadline denominator. The simulation assumes continuous work and no replanning. Runtime excludes solver import and the replay itself.
