# Made by resolve-studio-mcp. Runs inside DaVinci Resolve from Workspace > Scripts.
# It does ONE waiting job: checks the signature, the age and the name of the job, does it, and writes the answer.
# It never runs code from a job. Only the jobs in JOBS below exist.
import hashlib
import hmac
import json
import os
import time

FOLDER = r"__FOLDER__"
OK_ACTIONS = set(json.loads('__ACTIONS__'))


def signature(key, body):
    text = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hmac.new(key, text.encode("ascii"), hashlib.sha256).hexdigest()


def job_ping(app, args):
    project = app.GetProjectManager().GetCurrentProject()
    return {"version": app.GetVersionString(), "page": app.GetCurrentPage(), "project": project.GetName() if project else None, "inside_resolve": True}


def page_comp(app):
    fu = app.Fusion()
    return fu.GetCurrentComp() if fu else None


def names(comp):
    return sorted(t.GetAttrs()["TOOLS_Name"] for t in (comp.GetToolList(False) or {}).values())


def job_page_tools(app, args):
    comp = page_comp(app)
    return {"open": comp is not None, "tools": names(comp) if comp else []}


def job_fusion_action(app, args):
    action = str(args.get("action", ""))
    if action not in OK_ACTIONS:
        raise ValueError("this action is not allowed")
    values = args.get("values") or {}
    if not all(isinstance(v, (str, int, float, bool)) for v in values.values()):
        raise ValueError("values must be plain")
    comp = page_comp(app)
    if comp is None:
        raise ValueError("no composition is open on the Fusion page")
    before = names(comp)
    result = comp.DoAction(action, values)
    after = names(comp)
    return {"ran": result is not False, "added": sorted(set(after) - set(before)), "removed": sorted(set(before) - set(after))}


JOBS = {"ping": job_ping, "page_tools": job_page_tools, "fusion_action": job_fusion_action}


def main(app):
    jobs, done = os.path.join(FOLDER, "jobs"), os.path.join(FOLDER, "done")
    with open(os.path.join(FOLDER, "key"), "rb") as f:
        key = f.read()
    waiting = sorted(n for n in os.listdir(jobs) if n.endswith(".json"))
    if not waiting:
        return
    path = os.path.join(jobs, waiting[0])
    with open(path, encoding="utf-8") as f:
        text = f.read(20001)
    os.remove(path)  # a job runs once, also if it fails
    answer = {"ok": False}
    try:
        if len(text) > 20000:
            raise ValueError("the job is too large")
        data = json.loads(text)
        body, sig = data["body"], str(data["sig"])
        if not hmac.compare_digest(signature(key, body), sig):
            raise ValueError("the signature is wrong")
        answer["id"] = str(body["id"])
        if not time.time() - 5 <= float(body["expires"]) <= time.time() + 120:
            raise ValueError("the job is too old")
        project = app.GetProjectManager().GetCurrentProject()
        if project is None or project.GetName() != body["project"]:
            raise ValueError("another project is open")
        if body["job"] not in JOBS:
            raise ValueError("there is no such job")
        answer.update(ok=True, result=JOBS[body["job"]](app, body.get("args") or {}))
    except Exception as exc:
        answer["error"] = f"{type(exc).__name__}: {exc}"[:300]
    name = "".join(c for c in str(answer.get("id", "unknown")) if c.isalnum())[:40] or "unknown"
    target = os.path.join(done, name + ".json")
    with open(target + ".tmp", "w", encoding="utf-8") as f:
        json.dump({"body": answer, "sig": signature(key, json.loads(json.dumps(answer)))}, f)
    os.replace(target + ".tmp", target)


if __name__ == "__main__":
    main(resolve)  # noqa: F821 - Resolve gives this name to its scripts
