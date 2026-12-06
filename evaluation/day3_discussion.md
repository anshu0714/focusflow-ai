# Day 3 experiment observations

## AI extraction

All 28 responses passed schema validation and returned the expected number of suggestions. Mean end-to-end adapter latency was 18.74 seconds. There were no provider failures in this run.

Automatic title matching aligned 23 of 39 suggestions. A manual review of every note and prediction matched 37 of 39 actions. The two action substitutions were `single-9` (setting a due date instead of submitting the assignment) and `ambiguous-6` (creating a reminder instead of checking the notes). The other 14 missed automatic matches represented the intended actions, often with extra wording in the titles. The manual review used one reviewer and matched action intent before considering field accuracy.

| Manually reviewed measure | Result |
|---|---:|
| Action precision and recall | 37/39 each |
| Correct deadline among matched actions | 34/37 |
| Correct explicit deadline, end to end | 0/4 |
| Correct priority among matched actions with a label | 24/29 |
| Duration mean absolute error among matched actions with a label | 5.83 minutes (30 labels) |

All predictions had a null deadline. This avoided inventing timestamps for ambiguous notes, but it missed every explicit deadline in the fixtures. Exact task counts and valid JSON therefore overstate practical extraction reliability. The user review step remains important before any task is saved.

## Scheduling

Each of the 30 proposals passed validation and reproduced exactly on a second run. The check covers availability, hours, continuity, breaks, capacity, deadlines and task accounting. It establishes feasibility on the benchmark fixtures.

| Ordering policy | On-time placements | Scheduled work |
|---|---:|---:|
| FocusFlow | 2 of 4 eligible dated tasks | 885 of 1,726 minutes |
| FIFO | 1 of 4 eligible dated tasks | 885 of 1,726 minutes |
| Earliest deadline first | 2 of 4 eligible dated tasks | 915 of 1,726 minutes |

On the overloaded day, FocusFlow and earliest deadline first placed the urgent task before its deadline and scheduled 240 minutes. FIFO scheduled 210 minutes and left that task out. Across all fixtures, earliest deadline first placed 30 more minutes than FocusFlow. Priority ordering can change the mix of tasks selected, so total scheduled minutes alone cannot establish which proposal better serves the user.

The four eligible deadlines include deliberately difficult examples. These rates describe a small, hand-authored benchmark. The design holds the placement and validation rules constant to test the effect of ordering. It provides no estimate of real-world deadline completion.
