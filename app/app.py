"""The GUI: a small local web app over the pipeline's output files.

python -m app.app            real data  ->  http://127.0.0.1:5000
python -m app.app --demo     invented sample data

It only reads the published files, except for two actions: running the pipeline and
saving a reviewer's decision in match_overrides.csv.
"""
import argparse
import subprocess
import sys
import threading
import webbrowser

import pandas as pd
from flask import Flask, abort, jsonify, render_template, request, send_from_directory

from src.common import ROOT, Context, read_csv, write_csv
from src.dates import to_utc
from src.phones import DIGITS, parse_phones
from src.pipeline import STAGES
from src.text_features import compare_names, find_district, find_specialties, normalize, vocabulary
from src.trace import trace
from src.validate import reconcile

app = Flask(__name__)
app.json.ensure_ascii = False
app.json.sort_keys = False          # keep the column order of the files
CTX = None
JOB = {"process": None, "command": "", "log_start": 0}
JOB_LOCK = threading.Lock()


@app.before_request
def local_only():
    """Refuse other hosts, and form posts sent by other websites."""
    if request.host.split(":")[0] not in ("127.0.0.1", "localhost"):
        abort(403)
    if request.method == "POST" and not request.is_json:
        abort(415)


def ready():
    return (CTX.final / "facilities.csv").exists()


def table(path):
    return read_csv(path).to_dict("records") if path.exists() else []


@app.get("/")
def home():
    return render_template("index.html", demo=CTX.demo)


@app.get("/api/data")
def data():
    if not ready():
        return jsonify(ready=False, demo=CTX.demo, has_raw=CTX.manifest.exists(),
                       email_set="CHANGE_ME" not in Context(demo=CTX.demo).cfg["contact_email"])
    facilities = read_csv(CTX.final / "facilities.csv")
    links = read_csv(CTX.final / "facility_specialty_links.csv")
    per_facility = links.groupby("facility_id")["specialty_code"].agg(list).to_dict()
    # One normalised search text per row, so Arabic spelling variants find each other.
    facilities["search"] = [normalize(" ".join(row)) for row in
                            facilities[["name", "name_ar", "name_en", "district", "address", "phone", "other_phones", "hotlines"]].itertuples(index=False)]
    rows = facilities.to_dict("records")
    for row in rows:
        row["specialties"] = per_facility.get(row["facility_id"], [])
    vocab = read_csv(CTX.final / "specialty_vocabulary.csv")[["specialty_code", "label_en", "label_ar"]].to_dict("records")
    return jsonify(ready=True, demo=CTX.demo, facilities=rows, vocabulary=vocab, stages=list(STAGES))


@app.get("/api/quality")
def quality():
    if not ready():
        return jsonify(ready=False)
    rejects = pd.concat([read_csv(p) for p in sorted(CTX.rejected.glob("rejected_*.csv"))])
    reasons = rejects.groupby(["source", "reject_reason"]).size().reset_index(name="rows")
    sample = rejects[rejects["reject_reason"] != "not_a_hospital_code"].head(500)

    return jsonify(ready=True, checks=table(CTX.interim / "validation_checks.csv"),
                   reconcile=reconcile(CTX).astype(str).to_dict("records"),
                   merges=table(CTX.interim / "merge_stats.csv"), reasons=reasons.astype(str).to_dict("records"),
                   changelog=table(CTX.reports / "cleaning_changelog.csv"), rejects=sample.to_dict("records"))


@app.get("/api/figures")
def figures():
    notes, path = [], CTX.reports / "visualization_notes.md"
    if path.exists():
        for block in path.read_text(encoding="utf-8").split("\n## ")[1:]:
            title, file, finding = [part.strip() for part in block.split("\n") if part.strip()][:3]
            notes.append({"title": title, "file": file.strip("`").split("/")[-1], "finding": finding})
    return jsonify(notes)


@app.get("/figures/<name>")
def figure(name):
    return send_from_directory(CTX.figures, name, max_age=0)


@app.get("/files/<name>")
def files(name):
    return send_from_directory(CTX.final, name, as_attachment=True)


@app.get("/api/trace/<facility_id>")
def trace_row(facility_id):
    result = trace(CTX, facility_id) if ready() else None
    return jsonify(result) if result else abort(404)


@app.route("/api/review", methods=["GET", "POST"])
def review():
    path = CTX.interim / "fuzzy_review.csv"
    if request.method == "GET":
        rows = table(path)
        saved = {frozenset((o["record_a"], o["record_b"])): o for o in table(CTX.overrides_path)}
        for row in rows:
            human = saved.get(frozenset((row["record_a"], row["record_b"])))
            row["human"] = human["decision"] if human else ""
        return jsonify(rows)
    body = request.get_json()
    a, b, decision = body.get("record_a", ""), body.get("record_b", ""), body.get("decision", "")
    reviewer = str(body.get("reviewer", "")).strip()[:60]
    known = {frozenset((r["record_a"], r["record_b"])) for r in table(path)}
    if frozenset((a, b)) not in known or decision not in ("accept", "reject", "clear"):
        abort(400)
    if decision != "clear" and not reviewer:
        return jsonify(error="Write your name first: every decision is signed."), 400
    columns = ["record_a", "record_b", "decision", "reviewer", "note"]
    rows = [o for o in table(CTX.overrides_path) if frozenset((o["record_a"], o["record_b"])) != frozenset((a, b))]
    if decision != "clear":
        rows.append(dict(zip(columns, [a, b, decision, reviewer, str(body.get("note", ""))[:200]])))
    write_csv(pd.DataFrame(rows, columns=columns), CTX.overrides_path)
    return jsonify(ok=True)


# ---------------------------------------------------------------- running the pipeline
@app.post("/api/run")
def run_pipeline():
    body = request.get_json()
    command = [sys.executable, "-m", "src.pipeline"]
    if CTX.demo:
        command.append("--demo")
    elif body.get("download"):
        command.append("--download")
    if body.get("start") in STAGES:
        command += ["--from", body["start"]]
    with JOB_LOCK:
        if JOB["process"] and JOB["process"].poll() is None:
            return jsonify(error="The pipeline is already running."), 409
        log = CTX.logs / "pipeline.log"
        JOB["log_start"] = log.stat().st_size if log.exists() else 0
        JOB["command"] = " ".join(["python", *command[1:]])
        JOB["process"] = subprocess.Popen(command, cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return jsonify(ok=True)


@app.get("/api/run")
def run_status():
    process, lines = JOB["process"], ""
    log = CTX.logs / "pipeline.log"
    if process and log.exists():
        with open(log, "rb") as fh:
            fh.seek(JOB["log_start"])
            lines = fh.read().decode("utf-8", "replace")
    code = process.poll() if process else None
    return jsonify(started=bool(process), running=bool(process) and code is None, code=code, command=JOB["command"], log=lines)


# ---------------------------------------------------------------- try the rules live
@app.post("/api/try")
def try_rules():
    body = {k: str(v)[:300] for k, v in request.get_json().items()}
    out = {}
    if body.get("phone"):
        phones, hotlines, problems = parse_phones(body["phone"])
        out["phone"] = {"digits": body["phone"].translate(DIGITS), "phones": phones, "hotlines": hotlines, "problems": problems}
    if body.get("text"):
        codes, rest = find_specialties(body["text"], from_tag=False)
        out["text"] = {"normalized": normalize(body["text"]), "specialties": codes, "district": find_district(body["text"])}
    if body.get("name_a") and body.get("name_b"):
        score, method, conflict = compare_names(body["name_a"], body["name_b"])
        out["names"] = {"score": score, "method": method, "conflict": conflict}
    if body.get("date"):
        value, problem = to_utc(body["date"], CTX.cfg["dates"]["local_timezone"])
        out["date"] = {"utc": value, "problem": problem}
    return jsonify(out)


def main():
    global CTX
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--port", type=int, default=5000)
    parser.add_argument("--no-browser", action="store_true")
    options = parser.parse_args()
    CTX = Context(demo=options.demo)
    vocabulary()
    if not options.no_browser:
        threading.Timer(1.0, webbrowser.open, [f"http://127.0.0.1:{options.port}"]).start()
    app.run(host="127.0.0.1", port=options.port, threaded=True)


if __name__ == "__main__":
    main()
