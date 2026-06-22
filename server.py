"""
FastAPI backend for Techcombank Recruitment AI.

Endpoints:
  POST /api/tasks              — create scrape task (runs in background thread)
  GET  /api/tasks              — list all tasks (lightweight, no profiles payload)
  GET  /api/tasks/{id}         — task detail + logs
  GET  /api/tasks/{id}/profiles — profiles scraped so far (for streaming display)
  POST /api/tasks/{id}/otp     — submit OTP code
  POST /api/tasks/{id}/match   — upload JD → run credibility+matching → ranked results
  GET  /api/tasks/{id}/download — download profiles as JSON
"""

import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from dotenv import load_dotenv
load_dotenv()

import asyncio
import glob
import json
import math
import tempfile
import threading
import uuid
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

import uvicorn
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from loguru import logger


@asynccontextmanager
async def lifespan(app: FastAPI):
    _load_tasks_from_disk()
    yield


app = FastAPI(title="Techcombank Recruitment AI API", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

OUTPUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")
os.makedirs(OUTPUT_DIR, exist_ok=True)

# ── Shared task store ─────────────────────────────────────────────────────────
_TASKS: dict[str, dict] = {}
_LOCK = threading.Lock()

# Ensures only one Chrome instance runs at a time (SingletonLock prevention).
# Tasks queue up and run sequentially — second task waits for first to finish.
_SCRAPER_LOCK = threading.Lock()

# ── Loguru → UI log bridge ────────────────────────────────────────────────────
# Each scrape thread sets _thread_local.task_id so the sink knows which task
# owns the current loguru record. This mirrors the console output into the UI.
_thread_local = threading.local()


def _loguru_task_sink(message):
    tid = getattr(_thread_local, "task_id", None)
    if tid is None:
        return
    with _LOCK:
        if tid in _TASKS:
            _TASKS[tid]["logs"].append(str(message).rstrip("\n"))


logger.add(
    _loguru_task_sink,
    format="{time:YYYY-MM-DD HH:mm:ss.SSS} | {level: <8} | {name}:{function}:{line} - {message}",
    colorize=False,
    level="DEBUG",
)


def _task_update(tid: str, **kw):
    with _LOCK:
        _TASKS[tid].update(kw)



def _streaming_write(tid: str, profiles: list):
    """Atomically write profiles list to JSON file (streaming persistence)."""
    path = os.path.join(OUTPUT_DIR, f"task_{tid}.json")
    tmp  = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(profiles, f, ensure_ascii=False, indent=2, default=str)
    os.replace(tmp, path)


def _meta_write(tid: str):
    """Persist task metadata to disk so it can be restored after server restart."""
    with _LOCK:
        task = _TASKS.get(tid)
    if not task:
        return
    path = os.path.join(OUTPUT_DIR, f"task_{tid}_meta.json")
    meta = {k: v for k, v in task.items() if k not in ("profiles", "logs", "otp_code")}
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2, default=str)
    os.replace(tmp, path)


def _load_tasks_from_disk():
    """Restore completed tasks from output dir on server startup."""
    for meta_path in sorted(glob.glob(os.path.join(OUTPUT_DIR, "task_*_meta.json"))):
        try:
            with open(meta_path, encoding="utf-8") as f:
                meta = json.load(f)
            tid = meta.get("id")
            if not tid or tid in _TASKS:
                continue

            profiles_path = os.path.join(OUTPUT_DIR, f"task_{tid}.json")
            profiles = []
            if os.path.exists(profiles_path):
                with open(profiles_path, encoding="utf-8") as f:
                    profiles = json.load(f)

            # Tasks that were mid-run when the server crashed → mark as error
            if meta.get("status") in ("running", "queued", "awaiting_otp"):
                meta["status"] = "error"
                meta["error"] = "Server restarted while task was running"
                meta.setdefault("finished_at", "—")

            meta["profiles"] = profiles
            meta["progress"] = len(profiles)
            meta["logs"] = [f"[restored] Loaded {len(profiles)} profiles from disk"]
            meta["otp_code"] = None
            _TASKS[tid] = meta
            logger.info(f"Restored task {tid} ({meta.get('keyword')}) — {len(profiles)} profiles")
        except Exception as e:
            logger.warning(f"Failed to restore task from {meta_path}: {e}")


# ── Background scraper thread ─────────────────────────────────────────────────

def _scrape_thread(tid: str, keyword: str, count: int):
    # Register this thread so the loguru sink routes records to this task's log store
    _thread_local.task_id = tid

    # If another task is already using the browser, queue up and wait
    acquired_immediately = _SCRAPER_LOCK.acquire(blocking=False)
    if not acquired_immediately:
        logger.info("Queued — waiting for current scraper to finish...")
        _SCRAPER_LOCK.acquire()

    try:
        _task_update(tid, status="running")
        logger.info(f"Browser slot acquired — starting '{keyword}'")
        _run_scrape(tid, keyword, count)
    finally:
        _SCRAPER_LOCK.release()


def _run_scrape(tid: str, keyword: str, count: int):
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    # Read credentials from .env — never from UI form
    email    = os.getenv("LINKEDIN_EMAIL", "")
    password = os.getenv("LINKEDIN_PASSWORD", "")
    proxy    = os.getenv("LINKEDIN_PROXY", "")
    chrome_profile = os.getenv("CHROME_PROFILE_DIR", "")

    profiles_so_far: list[dict] = []

    async def _on_profile(profile, elapsed_s: float = 0.0):
        d = profile.dict()
        d["duration_s"] = round(elapsed_s, 1)
        d["scraped_at"] = datetime.now().isoformat(timespec="seconds")
        profiles_so_far.append(d)
        _streaming_write(tid, profiles_so_far)
        with _LOCK:
            _TASKS[tid]["progress"] = len(profiles_so_far)
            _TASKS[tid]["profiles"] = list(profiles_so_far)
        pct = round(len(profiles_so_far) / max(_TASKS[tid]["total"], 1) * 100)
        logger.info(f"Scraped ({pct}%) in {elapsed_s:.1f}s: {profile.full_name} — {profile.current_title or '—'}")

    async def _run():
        from scraper.pipeline.orchestrator import LinkedInScraper
        logger.info(f"Starting live scrape for '{keyword}' ({count} profiles)")

        proxy_list = None
        if proxy:
            p = urlparse(proxy)
            proxy_list = [{"host": p.hostname, "port": p.port,
                           "username": p.username, "password": p.password}]

        async def _otp_getter() -> str:
            _task_update(tid, status="awaiting_otp", otp_code=None)
            logger.warning("LinkedIn verification required — enter OTP code in the UI")
            for _ in range(300):
                await asyncio.sleep(2)
                with _LOCK:
                    code = _TASKS[tid].get("otp_code")
                if code:
                    _task_update(tid, status="running", otp_code=None)
                    return code
            return ""

        scraper = LinkedInScraper(
            keywords=[keyword],
            max_profiles=count,
            mock_mode=False,
            email=email,
            password=password,
            proxy_list=proxy_list,
            on_profile_scraped=_on_profile,
            chrome_profile_dir=chrome_profile or None,
            otp_getter=_otp_getter,
        )
        try:
            await scraper.run()
            with _LOCK:
                final_count = len(_TASKS[tid]["profiles"])
            _task_update(tid,
                         status="completed",
                         progress=final_count,
                         finished_at=datetime.now().strftime("%H:%M:%S"))
            logger.info(f"Done — {final_count} profiles collected")
            _meta_write(tid)
        except Exception as e:
            _task_update(tid, status="error", error=str(e),
                         finished_at=datetime.now().strftime("%H:%M:%S"))
            logger.error(f"Scrape failed: {e}")
            _meta_write(tid)

    loop.run_until_complete(_run())
    loop.close()


# ── API routes ────────────────────────────────────────────────────────────────

@app.post("/api/tasks")
async def create_task(
    keyword: str = Form(...),
    count: int = Form(10),
):
    if not keyword.strip():
        raise HTTPException(400, "keyword is required")
    if count < 1:
        raise HTTPException(400, "count must be at least 1")

    tid = uuid.uuid4().hex[:8]
    # Start as "queued" — thread will update to "running" once it acquires _SCRAPER_LOCK
    queued = _SCRAPER_LOCK.locked()
    with _LOCK:
        _TASKS[tid] = {
            "id": tid,
            "keyword": keyword.strip(),
            "count": count,
            "status": "queued" if queued else "running",
            "progress": 0,
            "total": count,
            "logs": [],
            "profiles": [],
            "otp_code": None,
            "started_at": datetime.now().strftime("%H:%M:%S"),
            "finished_at": None,
            "error": None,
        }

    _meta_write(tid)

    t = threading.Thread(
        target=_scrape_thread,
        args=(tid, keyword.strip(), count),
        daemon=True,
    )
    t.start()
    return {"task_id": tid}


@app.post("/api/tasks/{tid}/otp")
async def submit_otp(tid: str, code: str = Form(...)):
    with _LOCK:
        task = _TASKS.get(tid)
    if not task:
        raise HTTPException(404, "Task not found")
    if task.get("status") != "awaiting_otp":
        raise HTTPException(400, "Task is not waiting for OTP")
    _task_update(tid, otp_code=code.strip())
    return {"ok": True}


@app.get("/api/tasks")
async def list_tasks():
    """Lightweight list — excludes profiles payload to keep polling fast."""
    with _LOCK:
        return [
            {k: v for k, v in t.items() if k != "profiles"}
            for t in _TASKS.values()
        ]


@app.get("/api/tasks/{tid}")
async def get_task(tid: str):
    with _LOCK:
        task = _TASKS.get(tid)
    if not task:
        raise HTTPException(404, "Task not found")
    return task


@app.get("/api/tasks/{tid}/profiles")
async def get_profiles(tid: str):
    """Return profiles scraped so far — polled by UI for streaming display."""
    with _LOCK:
        task = _TASKS.get(tid)
    if not task:
        raise HTTPException(404, "Task not found")
    return {
        "profiles": task.get("profiles", []),
        "progress": task.get("progress", 0),
        "total": task.get("total", 0),
        "status": task.get("status"),
    }


@app.post("/api/tasks/{tid}/match")
async def run_match(
    tid: str,
    jd_text: str = Form(""),
    jd_file: Optional[UploadFile] = File(None),
):
    with _LOCK:
        task = _TASKS.get(tid)
    if not task:
        raise HTTPException(404, "Task not found")
    if task["status"] != "completed":
        raise HTTPException(400, "Task not completed yet")

    text = jd_text.strip()
    if not text and jd_file:
        suffix = Path(jd_file.filename).suffix.lower()
        raw = await jd_file.read()
        if suffix == ".docx":
            import docx
            with tempfile.NamedTemporaryFile(suffix=".docx", delete=False) as tmp:
                tmp.write(raw)
                tmp_path = tmp.name
            doc = docx.Document(tmp_path)
            os.unlink(tmp_path)
            text = "\n".join(p.text for p in doc.paragraphs if p.text.strip())
        else:
            text = raw.decode("utf-8", errors="replace")

    if not text:
        raise HTTPException(400, "JD text or file required")

    from scraper.extractors.data_models import LinkedInProfile
    from matcher.normalizer.jd_parser import parse_jd
    from matcher.pipeline import MatchingPipeline, PipelineConfig
    from credibility_filter.composite_scorer import CredibilityScorer

    with _LOCK:
        profiles_data = list(task["profiles"])

    if not profiles_data:
        return {"results": [], "stats": {"total": 0, "passed_credibility": 0, "shortlist": 0}}

    profiles = [LinkedInProfile(**p) for p in profiles_data]

    scorer = CredibilityScorer(mock_mode=True, enable_llm=False)
    cred_results = scorer.score_batch(profiles)
    cred_map = {r.profile_id: r for r in cred_results}
    passed = [p for p in profiles
              if cred_map[p.profile_id].verdict not in ("HARD_REJECT", "SOFT_REJECT")]

    results = []
    if passed:
        lines = [l.strip() for l in text.splitlines() if l.strip()]
        title = lines[0] if lines else "Job Description"
        jd = parse_jd(job_id=f"jd_{uuid.uuid4().hex[:6]}", title=title,
                      company="Techcombank", description=text)

        pipeline = MatchingPipeline(PipelineConfig(
            mock_mode=True, enable_llm=False,
            bi_encoder_top_k=min(50, len(passed)),
            cross_encoder_top_k=min(20, len(passed)),
        ))
        match_result = pipeline.run(jd, passed)

        for r in match_result.final_shortlist:
            cred = cred_map.get(r.profile_id)
            results.append({
                "rank": r.rank,
                "profile_id": r.profile_id,
                "name": r.candidate_name,
                "score": round(r.final_score, 1),
                "credibility_verdict": cred.verdict if cred else "—",
                "credibility_score": round(cred.final_score, 1) if cred else 0,
                "skills_matched": r.top_matching_skills[:5] if r.top_matching_skills else [],
                "skill_gaps": r.skill_gaps[:4] if r.skill_gaps else [],
                "narrative": r.llm_narrative or "",
                "stage": r.stage_reached,
            })

    return {
        "results": results,
        "stats": {
            "total": len(profiles),
            "passed_credibility": len(passed),
            "shortlist": len(results),
        },
        "jd_title": text.splitlines()[0][:80] if text else "",
    }


@app.get("/api/tasks/{tid}/download")
async def download_profiles(tid: str):
    path = os.path.join(OUTPUT_DIR, f"task_{tid}.json")
    if os.path.exists(path):
        return FileResponse(path, filename=f"profiles_{tid}.json", media_type="application/json")
    with _LOCK:
        task = _TASKS.get(tid)
    if not task:
        raise HTTPException(404, "Task not found")
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False, mode="w") as f:
        json.dump(task.get("profiles", []), f, ensure_ascii=False, indent=2, default=str)
        tmp_path = f.name
    return FileResponse(tmp_path, filename=f"profiles_{tid}.json", media_type="application/json")


# ── Serve frontend ────────────────────────────────────────────────────────────
app.mount("/", StaticFiles(directory="static", html=True), name="static")

if __name__ == "__main__":
    uvicorn.run("server:app", host="0.0.0.0", port=8000, reload=False)
