# Quick start

Run from a checkout with Python 3.11 or later. No pip packages, server, accounts or network access are needed.

```sh
python -m quality_engine demo --out runs/demo
python -m unittest discover -v
```

Open `runs/demo/regression/report.html` and `runs/demo/repaired/report.html` locally. The reports are in Korean. The matching JSON reports use English field names. The demo deliberately introduces regressions and verifies a recovery. New runs need a fresh output path. Omit `--out` to use a timestamp.

## Exercise the adapter boundary

```sh
python -m quality_engine plan examples/receipts.json --out runs/sql
python -m examples.sqlite_pilot runs/sql/jobs.json runs/sql/observations.json
python -m quality_engine check examples/receipts.json runs/sql/observations.json --revision by-event --out runs/sql/result
```

The example uses a new in-memory SQLite database per job and synthetic events. Deduplicating quantities alone loses a distinct receipt of the same size. The first revision fails that case and the second fixes it.

## Bring a local test

A minimal spec can contain only ordinary input/output checks.

```json
{
  "schema": 1,
  "project": "example",
  "checks": [{
    "id": "isolation",
    "part": "access",
    "cases": [{"input": {"team": "red", "viewer": "blue"}, "expect": false}]
  }]
}
```

Generate jobs with `plan`. Have a trusted local harness consume the job inputs and return `{"id": job_id, "value": actual_result}` for each job. See [the executable adapter](../examples/sqlite_pilot.py). Copy schema, project and plan_id from the job request. Use source `local` for local observations or `synthetic` for fixtures. Supply an ordered runs array with a unique revision and observations array per run. Use `--previous earlier.json` to prepend an earlier, disjoint batch of observations for the same plan and source.

The check command returns 0 for a local pass, 1 for failed or missing observations, and 2 for invalid input or I/O errors. Fail closed on every nonzero exit. Never use the synthetic demo as a release check. Protect raw observations and verify build provenance outside this tool. The summary file for monitoring is passive. No credentials or integrations are configured.
