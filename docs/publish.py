"""Publish Westmarra documents to the UC volume and Google Drive (re-runnable, find-or-update by name).

  python3 docs/publish.py volume     # IOP PDFs -> /Volumes/.../iop_documents/iop/<YYYY-MM>/, minutes + incident PDFs -> .../meetings/
  python3 docs/publish.py drive      # Drive folder tree, IOP PDF + xlsx uploads, native Google Docs/Sheets, writes docs/drive_manifest.json
  python3 docs/publish.py all

Drive auth: gcloud application-default credentials + x-goog-user-project header.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import config as C  # noqa: E402

import requests

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "output" / "docs"
PROFILE = C.PROFILE
VOLUME = f"dbfs:{C.IOP_VOLUME}"
QUOTA = C.GDRIVE.get("quota_project", "")
ROOT_FOLDER = C.GDRIVE.get("root_folder", "Westmarra Iron (demo)")
MANIFEST = ROOT / "docs" / "drive_manifest.json"
FOLDER_MIME = "application/vnd.google-apps.folder"
DOC_MIME = "application/vnd.google-apps.document"
SHEET_MIME = "application/vnd.google-apps.spreadsheet"
XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


# ----------------------------------------------------------------------------- volume
def publish_volume():
    stage = DOCS / "volume"
    if stage.exists():
        shutil.rmtree(stage)
    n = 0
    for pdf in sorted((DOCS / "iop" / "pdf").glob("IOP-*.pdf")):
        ym = f"{pdf.stem[4:8]}-{pdf.stem[8:10]}"
        dst = stage / "iop" / ym
        dst.mkdir(parents=True, exist_ok=True)
        shutil.copy2(pdf, dst / pdf.name)
        n += 1
    meet = stage / "meetings"
    meet.mkdir(parents=True, exist_ok=True)
    m = 0
    for pdf in sorted((DOCS / "drive").glob("*.pdf")):
        shutil.copy2(pdf, meet / pdf.name)
        m += 1
    for sub in ("iop", "meetings"):
        # clear first so plans that no longer exist (e.g. after an AS_OF rebuild) are not extracted
        subprocess.run(["databricks", "--profile", PROFILE, "fs", "rm", "-r", f"{VOLUME}/{sub}"], capture_output=True, text=True)
        r = subprocess.run(["databricks", "--profile", PROFILE, "fs", "cp", "-r", "--overwrite", str(stage / sub), f"{VOLUME}/{sub}"],
                           capture_output=True, text=True)
        if r.returncode:
            raise RuntimeError(r.stderr[-800:])
    print(f"volume: {n} IOP PDFs and {m} meeting/incident PDFs copied to {VOLUME}")


# ----------------------------------------------------------------------------- drive client
class Drive:
    API = "https://www.googleapis.com/drive/v3/files"
    UP = "https://www.googleapis.com/upload/drive/v3/files"

    def __init__(self):
        self._lock = threading.Lock()
        self._token = None
        self.refresh()

    def refresh(self):
        tok = subprocess.run(["gcloud", "auth", "application-default", "print-access-token"], capture_output=True, text=True).stdout.strip()
        if not tok:
            raise RuntimeError("No gcloud ADC token. Run: gcloud auth application-default login --scopes=https://www.googleapis.com/auth/drive,https://www.googleapis.com/auth/cloud-platform")
        self._token = tok

    def h(self, extra=None):
        d = {"Authorization": f"Bearer {self._token}", "x-goog-user-project": QUOTA}
        d.update(extra or {})
        return d

    def _req(self, method, url, **kw):
        for attempt in range(4):
            r = requests.request(method, url, headers=self.h(kw.pop("headers", None)), timeout=120, **kw)
            if r.status_code == 401 and attempt == 0:
                with self._lock:
                    self.refresh()
                continue
            if r.status_code in (429, 500, 502, 503) and attempt < 3:
                import time
                time.sleep(2 ** attempt)
                continue
            if r.status_code >= 400:
                raise RuntimeError(f"{method} {url} -> {r.status_code} {r.text[:400]}")
            return r.json() if r.text else {}
        raise RuntimeError(f"{method} {url} failed after retries")

    def children(self, parent):
        out, tok = {}, None
        while True:
            params = {"q": f"'{parent}' in parents and trashed=false", "fields": "nextPageToken,files(id,name,mimeType,webViewLink)",
                      "pageSize": 1000, "supportsAllDrives": "true", "includeItemsFromAllDrives": "true"}
            if tok:
                params["pageToken"] = tok
            r = self._req("GET", self.API, params=params)
            for f in r.get("files", []):
                out.setdefault(f["name"], f)
            tok = r.get("nextPageToken")
            if not tok:
                return out

    def find_root(self, name):
        q = f"name='{name}' and mimeType='{FOLDER_MIME}' and 'root' in parents and trashed=false"
        r = self._req("GET", self.API, params={"q": q, "fields": "files(id,name,webViewLink)"})
        return r["files"][0] if r.get("files") else None

    def folder(self, name, parent=None, cache=None):
        if cache is not None and name in cache and cache[name]["mimeType"] == FOLDER_MIME:
            return cache[name]
        meta = {"name": name, "mimeType": FOLDER_MIME}
        if parent:
            meta["parents"] = [parent]
        return self._req("POST", self.API, params={"fields": "id,name,mimeType,webViewLink"}, json=meta)

    def upsert(self, local: Path, name, parent, upload_mime, target_mime=None, existing=None):
        data = local.read_bytes()
        if existing:
            r = self._req("PATCH", f"{self.UP}/{existing['id']}", params={"uploadType": "media", "fields": "id,name,mimeType,webViewLink"},
                          data=data, headers={"Content-Type": upload_mime})
            return r
        meta = {"name": name, "parents": [parent]}
        if target_mime:
            meta["mimeType"] = target_mime
        boundary = "wmi_boundary_7f3a"
        body = (f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{json.dumps(meta)}\r\n"
                f"--{boundary}\r\nContent-Type: {upload_mime}\r\n\r\n").encode() + data + f"\r\n--{boundary}--".encode()
        return self._req("POST", self.UP, params={"uploadType": "multipart", "fields": "id,name,mimeType,webViewLink"},
                         data=body, headers={"Content-Type": f"multipart/related; boundary={boundary}"})


def publish_drive():
    d = Drive()
    root = d.find_root(ROOT_FOLDER) or d.folder(ROOT_FOLDER)
    manifest = {"root": {"name": ROOT_FOLDER, "id": root["id"], "url": root.get("webViewLink") or f"https://drive.google.com/drive/folders/{root['id']}"}, "items": []}
    fcache = {}

    def ensure(path):
        parent = root["id"]
        cur = ""
        for part in path.split("/"):
            cur = f"{cur}/{part}" if cur else part
            if cur not in fcache:
                kids = d.children(parent)
                f = d.folder(part, parent, kids)
                fcache[cur] = f
            parent = fcache[cur]["id"]
        return parent

    def record(f, folder, local):
        manifest["items"].append(dict(name=f["name"], id=f["id"], url=f.get("webViewLink"), mime_type=f["mimeType"], folder=folder, local=str(local)))

    # native docs + sheets
    index = json.loads((DOCS / "drive" / "index.json").read_text())
    for it in index:
        pid = ensure(it["folder"])
        kids = d.children(pid)
        if it["kind"] == "doc":
            f = d.upsert(Path(it["files"]["html"]), it["name"], pid, "text/html", DOC_MIME, kids.get(it["name"]))
        else:
            f = d.upsert(Path(it["files"]["xlsx"]), it["name"], pid, XLSX_MIME, SHEET_MIME, kids.get(it["name"]))
        record(f, it["folder"], it["files"].get("html") or it["files"].get("xlsx"))
        print(f"  {it['kind']:5s} {it['folder']}/{it['name']}")
    # IOP PDFs + xlsx (uploaded as files, not converted)
    jobs = []
    for pdf in sorted((DOCS / "iop" / "pdf").glob("IOP-*.pdf")):
        ym = f"{pdf.stem[4:8]}-{pdf.stem[8:10]}"
        folder = f"Operations Planning/24h IOP/{ym}"
        pid = ensure(folder)
        jobs.append((pdf, pdf.name, pid, "application/pdf", folder))
        x = DOCS / "iop" / "xlsx" / f"{pdf.stem}.xlsx"
        jobs.append((x, x.name, pid, XLSX_MIME, folder))
    kids_by = {}
    for _, _, pid, _, _ in jobs:
        if pid not in kids_by:
            kids_by[pid] = d.children(pid)

    def run(j):
        local, name, pid, mime, folder = j
        return d.upsert(local, name, pid, mime, None, kids_by[pid].get(name)), folder, local

    with ThreadPoolExecutor(max_workers=6) as ex:
        for f, folder, local in ex.map(run, jobs):
            record(f, folder, local)
    # prune stale IOP files (plans that no longer exist after a rebuild) -> Drive trash
    wanted = {name for _, name, _, _, _ in jobs}
    iop_root = ensure("Operations Planning/24h IOP")
    pruned = 0
    for name, f in d.children(iop_root).items():
        if f["mimeType"] == FOLDER_MIME:
            for n2, f2 in d.children(f["id"]).items():
                if n2.startswith("IOP-") and n2 not in wanted:
                    d._req("PATCH", f"{d.API}/{f2['id']}", params={"fields": "id"}, json={"trashed": True})
                    pruned += 1
    if pruned:
        print(f"drive: moved {pruned} stale IOP files to trash")
    MANIFEST.write_text(json.dumps(manifest, indent=1))
    print(f"drive: {len(manifest['items'])} items under {manifest['root']['url']}; manifest {MANIFEST}")


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    if what in ("volume", "all"):
        publish_volume()
    if what in ("drive", "all"):
        publish_drive()
