# Quick start

For a paired change check on a simulated order, run
`python -m examples.change_walkthrough --simulate-review --out runs/shop-01`.
Open `runs/shop-01/history/index.html`. The three runs demonstrate detection,
repair and recurrence. See [V3](V3.md) for local functions, recordings, loopback
test services, repeat costs and CI exit codes. The guide below still applies
to the original interface.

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


## Resumable functional campaign

From a fresh checkout, run each command separately. The first exit code is 3 (paused after 31 calls). The original then exits with 1 (HOLD after 55 calls). The last command checks local evidence consistency and should return 0. See `runs/quota/final/report.html` for the separate result on a repair copy.

```sh
python -B -m quality_engine campaign --request examples/sovia.json --out runs/quota --stop-after 31
python -B -m quality_engine campaign --out runs/quota --resume
python -B -m quality_engine verify-run runs/quota
```

Keep the Python patch version, source bytes, inputs, adapter and oracle versions identical for a resume. If the original callback outcome is unknown, check the target before running it again. Use a new folder for a changed plan. The default remains stage 7. The sample explicitly selects hull15. See [offline adapters and protocol](CAMPAIGN.md) and [validation limits](VALIDATION.md) in Korean. Never infer release authority from a receipt or a successful repair experiment.
