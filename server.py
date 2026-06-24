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
import tempfile
import threading
import time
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
    global _ACCOUNTS
    _ACCOUNTS = _load_accounts()
    logger.info(f"Account pool ready: {len(_ACCOUNTS)} account(s)")
    _load_tasks_from_disk()
    yield


app = FastAPI(title="Techcombank Recruitment AI API", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

OUTPUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")
os.makedirs(OUTPUT_DIR, exist_ok=True)

# ── Shared task store ─────────────────────────────────────────────────────────
_TASKS: dict[str, dict] = {}
_LOCK = threading.Lock()

# ── Account pool ──────────────────────────────────────────────────────────────
# Each entry: {index, email, password, proxy, chrome_profile, lock}
# Tasks acquire a free account lock before opening Chrome; up to N tasks
# can run in parallel (one per account). Extra tasks queue and wait.
_ACCOUNTS: list[dict] = []


def _load_accounts() -> list[dict]:
    """Load LinkedIn accounts from .env. Supports LINKEDIN_EMAIL_1/_2/... format."""
    accounts = []
    i = 1
    while True:
        email = os.getenv(f"LINKEDIN_EMAIL_{i}")
        if not email:
            break
        host = os.getenv(f"PROXY_HOST_{i}", "")
        port = os.getenv(f"PROXY_PORT_{i}", "")
        user = os.getenv(f"PROXY_USERNAME_{i}", "")
        pwd  = os.getenv(f"PROXY_PASSWORD_{i}", "")
        proxy_url = f"http://{user}:{pwd}@{host}:{port}" if host and port else ""
        accounts.append({
            "index": i,
            "email": email,
            "password": os.getenv(f"LINKEDIN_PASSWORD_{i}", ""),
            "proxy": proxy_url,
            "chrome_profile": os.getenv(f"CHROME_PROFILE_DIR_{i}", ""),
            "lock": threading.Lock(),
        })
        i += 1

    # Fallback: single-account format (LINKEDIN_EMAIL without suffix)
    if not accounts:
        email = os.getenv("LINKEDIN_EMAIL", "")
        host  = os.getenv("PROXY_HOST", "")
        port  = os.getenv("PROXY_PORT", "")
        user  = os.getenv("PROXY_USERNAME", "")
        pwd   = os.getenv("PROXY_PASSWORD", "")
        proxy_url = (
            f"http://{user}:{pwd}@{host}:{port}" if host and port
            else os.getenv("LINKEDIN_PROXY", "")
        )
        accounts.append({
            "index": 1,
            "email": email,
            "password": os.getenv("LINKEDIN_PASSWORD", ""),
            "proxy": proxy_url,
            "chrome_profile": os.getenv("CHROME_PROFILE_DIR", ""),
            "lock": threading.Lock(),
        })
    return accounts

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
    _thread_local.task_id = tid

    if not _ACCOUNTS:
        _task_update(tid, status="error", error="No LinkedIn accounts configured in .env",
                     finished_at=datetime.now().strftime("%H:%M:%S"))
        logger.error("No accounts in pool — check .env for LINKEDIN_EMAIL_1 / LINKEDIN_EMAIL")
        _meta_write(tid)
        return

    # Poll until a free account slot is available
    account = None
    logged_wait = False
    while account is None:
        for acc in _ACCOUNTS:
            if acc["lock"].acquire(blocking=False):
                account = acc
                break
        if account is None:
            if not logged_wait:
                logger.info("All accounts busy — queued, waiting for a free slot...")
                logged_wait = True
            time.sleep(5)

    try:
        acc_label = f"Acc #{account['index']} · {account['email']}"
        _task_update(tid, status="running", account=acc_label)
        logger.info(f"[{acc_label}] Starting '{keyword}'")
        _run_scrape(tid, keyword, count, account)
    finally:
        account["lock"].release()


def _run_scrape(tid: str, keyword: str, count: int, account: dict):
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    email          = account["email"]
    password       = account["password"]
    proxy          = account["proxy"]
    chrome_profile = account["chrome_profile"]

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
    with _LOCK:
        _TASKS[tid] = {
            "id": tid,
            "keyword": keyword.strip(),
            "count": count,
            "status": "queued",   # thread updates to "running" once it acquires an account
            "account": None,      # filled in by thread: "Acc #1 · email@..."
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
    """Lightweight list — excludes profiles payload, truncates logs to keep polling fast."""
    with _LOCK:
        rows = []
        for t in _TASKS.values():
            row = {k: v for k, v in t.items() if k not in ("profiles", "otp_code")}
            row["logs"] = t.get("logs", [])[-80:]  # last 80 lines only
            rows.append(row)
    return rows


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


async def _extract_jd_text(jd_text: str, jd_file) -> str:
    text = jd_text.strip()
    if not text and jd_file:
        suffix = Path(jd_file.filename).suffix.lower()
        raw = await jd_file.read()
        if suffix == ".docx":
            import docx
            with tempfile.NamedTemporaryFile(suffix=".docx", delete=False) as tmp:
                tmp.write(raw); tmp_path = tmp.name
            doc = docx.Document(tmp_path); os.unlink(tmp_path)
            text = "\n".join(p.text for p in doc.paragraphs if p.text.strip())
        else:
            text = raw.decode("utf-8", errors="replace")
    return text


def _run_credibility_match(profiles_data: list, text: str) -> tuple[list, int]:
    """Run credibility filter + matching pipeline. Returns (results, passed_count)."""
    from scraper.extractors.data_models import LinkedInProfile
    from matcher.normalizer.jd_parser import parse_jd
    from matcher.pipeline import MatchingPipeline, PipelineConfig
    from credibility_filter.composite_scorer import CredibilityScorer

    profiles = [LinkedInProfile(**p) for p in profiles_data]
    scorer = CredibilityScorer(mock_mode=True, enable_llm=False)
    cred_map = {r.profile_id: r for r in scorer.score_batch(profiles)}
    passed = [p for p in profiles
              if cred_map[p.profile_id].verdict not in ("HARD_REJECT", "SOFT_REJECT")]

    results = []
    if passed:
        lines = [l.strip() for l in text.splitlines() if l.strip()]
        jd = parse_jd(job_id=f"jd_{uuid.uuid4().hex[:6]}",
                      title=lines[0] if lines else "Job Description",
                      company="Techcombank", description=text)
        pipeline = MatchingPipeline(PipelineConfig(
            mock_mode=True, enable_llm=False,
            bi_encoder_top_k=min(50, len(passed)),
            cross_encoder_top_k=min(20, len(passed)),
        ))
        for r in pipeline.run(jd, passed).final_shortlist:
            cred = cred_map.get(r.profile_id)
            results.append({
                "rank": r.rank, "profile_id": r.profile_id,
                "name": r.candidate_name, "score": round(r.final_score, 1),
                "credibility_verdict": cred.verdict if cred else "—",
                "credibility_score": round(cred.final_score, 1) if cred else 0,
                "skills_matched": r.top_matching_skills[:5] if r.top_matching_skills else [],
                "skill_gaps": r.skill_gaps[:4] if r.skill_gaps else [],
                "narrative": r.llm_narrative or "", "stage": r.stage_reached,
            })
    return results, len(passed)


def _collect_all_profiles_deduped() -> tuple[list, int]:
    """Return (deduped_profiles_data, total_scraped) across all completed tasks."""
    with _LOCK:
        all_tasks = list(_TASKS.values())
    seen: set = set()
    deduped: list = []
    total = 0
    for task in all_tasks:
        if not task.get("profiles"):
            continue
        for p in task.get("profiles", []):
            total += 1
            key = p.get("profile_id") or p.get("profile_url") or p.get("full_name")
            if key and key in seen:
                continue
            if key:
                seen.add(key)
            deduped.append(p)
    return deduped, total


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

    text = await _extract_jd_text(jd_text, jd_file)
    if not text:
        raise HTTPException(400, "JD text or file required")

    with _LOCK:
        profiles_data = list(task["profiles"])
    if not profiles_data:
        return {"results": [], "stats": {"total": 0, "passed_credibility": 0, "shortlist": 0}}

    results, passed_count = _run_credibility_match(profiles_data, text)
    return {
        "results": results,
        "stats": {"total": len(profiles_data), "passed_credibility": passed_count, "shortlist": len(results)},
        "jd_title": text.splitlines()[0][:80] if text else "",
    }


@app.post("/api/match/all")
async def run_match_all(
    jd_text: str = Form(""),
    jd_file: Optional[UploadFile] = File(None),
):
    text = await _extract_jd_text(jd_text, jd_file)
    if not text:
        raise HTTPException(400, "JD text or file required")

    profiles_data, total_scraped = _collect_all_profiles_deduped()
    if not profiles_data:
        return {"results": [], "stats": {"total": 0, "passed_credibility": 0, "shortlist": 0,
                                         "duplicates_hidden": 0}}

    results, passed_count = _run_credibility_match(profiles_data, text)
    return {
        "results": results,
        "stats": {
            "total": len(profiles_data),
            "passed_credibility": passed_count,
            "shortlist": len(results),
            "duplicates_hidden": total_scraped - len(profiles_data),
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
    from starlette.background import BackgroundTask
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False, mode="w") as f:
        json.dump(task.get("profiles", []), f, ensure_ascii=False, indent=2, default=str)
        tmp_path = f.name
    return FileResponse(tmp_path, filename=f"profiles_{tid}.json", media_type="application/json",
                        background=BackgroundTask(os.unlink, tmp_path))


# ── Serve frontend ────────────────────────────────────────────────────────────
app.mount("/", StaticFiles(directory="static", html=True), name="static")

if __name__ == "__main__":
    uvicorn.run("server:app", host="0.0.0.0", port=8000, reload=False)
