# FocusFlow Day 2 evaluation

Run from the repository root with the existing backend environment. These scripts do not start the API or open the application database.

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
