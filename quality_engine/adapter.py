"""Local Python adapter for trusted test harnesses."""
from copy import deepcopy


def capture(request, revision, adapter):
    """Pass inputs only. A callable may connect to an existing trusted local harness."""
    observations = []
    for job in request["jobs"]:
        try:
            result = deepcopy(adapter(deepcopy(job["input"])))
        except TimeoutError:
            observations.append({"id": job["id"], "error": "timeout"})
        except Exception:
            observations.append({"id": job["id"], "error": "crash"})
        else:
            observations.append({"id": job["id"], "value": result})
    return {"revision": revision, "observations": observations}
