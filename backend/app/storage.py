from threading import Lock
from tempfile import NamedTemporaryFile
import json, csv, os
from pathlib import Path
from datetime import datetime, timezone
BASE_DIR = Path(__file__).resolve().parents[1]
# Render's persistent disk is mounted at /var/data. Locally, keep data inside backend/.
PERSISTENT_DIR = Path(os.getenv("STUDENTFLOW_DATA_DIR", str(BASE_DIR))).expanduser().resolve()
DATA_DIR = PERSISTENT_DIR / "data"
RESULTS_DIR = PERSISTENT_DIR / "results"
DATA_DIR.mkdir(parents=True, exist_ok=True)
RESULTS_DIR.mkdir(parents=True, exist_ok=True)
_DEFAULT_DOCUMENTS = BASE_DIR / "data" / "documents.json"
if not (DATA_DIR / "documents.json").exists():
    if _DEFAULT_DOCUMENTS.exists():
        (DATA_DIR / "documents.json").write_text(_DEFAULT_DOCUMENTS.read_text(encoding="utf-8"), encoding="utf-8")
    else:
        (DATA_DIR / "documents.json").write_text("[]", encoding="utf-8")
def load_documents():
    path = DATA_DIR / "documents.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except (OSError, json.JSONDecodeError):
        return []

_document_lock = Lock()


def append_document(item):
    """Serialize writes within one server process and publish complete snapshots."""
    path = DATA_DIR / "documents.json"
    with _document_lock:
        # Never use the empty read fallback to recover a corrupt or missing file.
        docs = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(docs, list) or any(not isinstance(d, dict) for d in docs):
            raise ValueError("Invalid document collection")
        for doc in docs:
            if all(doc.get(k) == item[k] for k in ("title", "source", "text")):
                return doc, len(docs), False
        docs.append(item)
        with NamedTemporaryFile(dir=DATA_DIR, delete=False, mode="w", encoding="utf-8") as stream:
            temp = Path(stream.name)
            try:
                json.dump(docs, stream, ensure_ascii=False, indent=2)
                stream.close()
                temp.replace(path)
            finally:
                temp.unlink(missing_ok=True)
        return item, len(docs), True


_run_lock = Lock()


def save_run(result):
    """Publish a complete JSON snapshot and align CSV values with the existing header."""
    run_id = result["run_id"]
    if not isinstance(run_id, str) or not run_id or not run_id.replace("-", "").replace("_", "").isalnum():
        raise ValueError("Invalid run identifier")
    row = {**result["metrics"], "run_id": run_id, "mode": result["mode"]}
    path = RESULTS_DIR / "evaluation_results.csv"
    with _run_lock:
        with NamedTemporaryFile(dir=RESULTS_DIR, delete=False) as handle:
            temporary = Path(handle.name)
        try:
            temporary.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
            temporary.replace(RESULTS_DIR / f"{run_id}.json")
        finally:
            temporary.unlink(missing_ok=True)
        with path.open("a+", newline="", encoding="utf-8") as stream:
            stream.seek(0)
            header = next(csv.reader(stream), None)
            stream.seek(0, 2)
            writer = csv.DictWriter(stream, fieldnames=header or ["run_id", "mode", *result["metrics"]], extrasaction="ignore")
            if not header:
                writer.writeheader()
            # Extra metrics remain in the full JSON snapshot.
            writer.writerow(row)


def list_runs():
    out = []
    for path in RESULTS_DIR.glob("*.json"):
        try:
            item = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(item, dict):
                out.append(item)
        except Exception:
            continue
    # UUID filenames do not represent chronology; sort by the actual run timestamp.
    out.sort(key=lambda item: item.get("created_at", ""), reverse=True)
    return out
def utc_now(): return datetime.now(timezone.utc).isoformat()
