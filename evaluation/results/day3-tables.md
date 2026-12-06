# Day 3 results

## Scheduling

| Method | On-time / eligible | Scheduled / requested min | Validator failures | Repeatable | Median of case runtimes |
|---|---:|---:|---:|---:|---:|
| focusflow | 2/4 | 885/1726 | 0 | 10/10 | 0.137 ms |
| fifo | 1/4 | 885/1726 | 0 | 10/10 | 0.105 ms |
| edf | 2/4 | 915/1726 | 0 | 10/10 | 0.109 ms |

## AI extraction

| Metric | Value |
|---|---:|
| attempts | 28 |
| valid | 28 |
| validity rate | 1.000 |
| provider failure rate | 0.000 |
| task count accuracy | 1.000 |
| task precision | 0.590 |
| task recall | 0.590 |
| matched tasks | 23 |
| labeled tasks | 39 |
| matched deadline accuracy | 0.957 |
| matched priority accuracy | 0.938 |
| matched priority labels | 16 |
| matched duration labels | 17 |
| duration mae minutes | 6.765 |
| mean latency ms | 18743.348 |

## Cases for review

Title matches are automatic. Inspect the paired labels and predictions before reporting field metrics.

| Note | Outcome | Gold tasks | Predicted tasks | Matched tasks |
|---|---|---:|---:|---:|
| single-1 | valid | 1 | 1 | 0 |
| single-5 | valid | 1 | 1 | 0 |
| single-9 | valid | 1 | 1 | 0 |
| multi-1 | valid | 2 | 2 | 1 |
| multi-4 | valid | 2 | 2 | 0 |
| multi-5 | valid | 2 | 2 | 1 |
| multi-7 | valid | 2 | 2 | 0 |
| multi-8 | valid | 2 | 2 | 0 |
| multi-9 | valid | 2 | 2 | 0 |
| multi-10 | valid | 2 | 2 | 1 |
| ambiguous-6 | valid | 1 | 1 | 0 |
| ambiguous-7 | valid | 1 | 1 | 0 |
