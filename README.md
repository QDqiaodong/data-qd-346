# Durable alert grouping

`AlertGroups.update(group, alert, active, now)` maintains an alert group's
active members in SQLite. The first change schedules a group snapshot at
`now + delay`. Later changes before a flush join the same batch without moving
its deadline. `flush(now)` stores one pending notification for each due group
in the same transaction that clears its due time. A resolved group can emit an
empty snapshot. A no-op update schedules no batch.

All callers share a nondecreasing integer clock and one configured delay.
Reopen with the same database to recover the pending queue. `pending()` lists
unacknowledged batches and `acknowledge(batch_id)` removes a delivered batch.
A caller owns external delivery and should deduplicate retries by batch ID.

## Run locally

Python 3.9 or newer, standard library only. Demos use synthetic inputs and run offline.

```sh
python3 -m venv .venv
.venv/bin/python -m pip check
.venv/bin/python -B -m unittest -v
.venv/bin/python -B demo.py
```

The synthetic example waits until tick 15, publishes two alert names in one
batch after reopening SQLite, then acknowledges that batch.
