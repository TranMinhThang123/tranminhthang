"""
FastAPI backend for Techcombank Recruitment AI.

Endpoints:
  POST /api/tasks              — create scrape task (runs in background thread)
  GET  /api/tasks              — list all tasks
  GET  /api/tasks/{id}         — task detail + logs
  POST /api/tasks/{id}/match   — upload JD → run credibility+matching → ranked results
  GET  /api/tasks/{id}/download — download profiles as JSON
"""

import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import asyncio
import json
import tempfile
import threading
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional

import uvicorn
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

app = FastAPI(title="Techcombank Recruitment AI API")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

# ── Shared task store ─────────────────────────────────────────────────────────
_TASKS: dict[str, dict] = {}
_LOCK = threading.Lock()


def _task_update(tid: str, **kw):
    with _LOCK:
        _TASKS[tid].update(kw)


def _task_log(tid: str, msg: str):
    ts = datetime.now().strftime("%H:%M:%S")
    with _LOCK:
        _TASKS[tid]["logs"].append(f"[{ts}] {msg}")


# ── Background scraper thread ─────────────────────────────────────────────────

def _scrape_thread(tid: str, keyword: str, count: int, mock_mode: bool,
                   email: str, password: str, proxy: str, chrome_profile: str):
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    async def _on_profile(profile):
        with _LOCK:
            _TASKS[tid]["progress"] += 1
        _task_log(tid, f"Scraped: {profile.full_name} — {profile.current_title}")

    async def _run():
        from scraper.pipeline.orchestrator import LinkedInScraper
        _task_log(tid, f"Starting {'mock' if mock_mode else 'live'} scrape for '{keyword}'")

        proxy_list = None
        if proxy:
            from urllib.parse import urlparse
            p = urlparse(proxy)
            proxy_list = [{"host": p.hostname, "port": p.port,
                           "username": p.username, "password": p.password}]

        # OTP getter: set task to awaiting_otp, then poll until user submits code via API
        async def _otp_getter() -> str:
            _task_update(tid, status="awaiting_otp", otp_code=None)
            _task_log(tid, "LinkedIn verification required — enter OTP code in the UI")
            for _ in range(300):  # wait up to 10 minutes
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
            mock_mode=mock_mode,
            email=email or "",
            password=password or "",
            proxy_list=proxy_list,
            on_profile_scraped=_on_profile,
            chrome_profile_dir=chrome_profile or None,
            otp_getter=_otp_getter if not mock_mode else None,
        )
        try:
            results = await scraper.run()
            profiles = results[0].profiles if results else []
            _task_update(tid,
                         status="completed",
                         profiles=[p.dict() for p in profiles],
                         progress=len(profiles),
                         finished_at=datetime.now().strftime("%H:%M:%S"))
            _task_log(tid, f"Done — {len(profiles)} profiles collected")
        except Exception as e:
            _task_update(tid, status="error", error=str(e),
                         finished_at=datetime.now().strftime("%H:%M:%S"))
            _task_log(tid, f"ERROR: {e}")

    loop.run_until_complete(_run())
    loop.close()


# ── API routes ────────────────────────────────────────────────────────────────

@app.post("/api/tasks")
async def create_task(
    keyword: str = Form(...),
    count: int = Form(10),
    mock_mode: bool = Form(True),
    email: str = Form(""),
    password: str = Form(""),
    proxy: str = Form(""),
    chrome_profile: str = Form(""),
):
    if not keyword.strip():
        raise HTTPException(400, "keyword is required")

    tid = uuid.uuid4().hex[:8]
    with _LOCK:
        _TASKS[tid] = {
            "id": tid,
            "keyword": keyword.strip(),
            "count": count,
            "mode": "mock" if mock_mode else "live",
            "status": "running",
            "progress": 0,
            "total": count,
            "logs": [],
            "profiles": [],
            "otp_code": None,
            "started_at": datetime.now().strftime("%H:%M:%S"),
            "finished_at": None,
            "error": None,
        }

    t = threading.Thread(
        target=_scrape_thread,
        args=(tid, keyword.strip(), count, mock_mode, email, password, proxy, chrome_profile),
        daemon=True,
    )
    t.start()
    return {"task_id": tid}


@app.post("/api/tasks/{tid}/otp")
async def submit_otp(tid: str, code: str = Form(...)):
    """Submit OTP code when LinkedIn requires verification."""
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
    with _LOCK:
        return list(_TASKS.values())


@app.get("/api/tasks/{tid}")
async def get_task(tid: str):
    with _LOCK:
        task = _TASKS.get(tid)
    if not task:
        raise HTTPException(404, "Task not found")
    return task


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

    # Parse JD text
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

    # Run pipeline
    from scraper.extractors.data_models import LinkedInProfile
    from matcher.normalizer.jd_parser import parse_jd
    from matcher.pipeline import MatchingPipeline, PipelineConfig
    from credibility_filter.composite_scorer import CredibilityScorer

    profiles_data = task["profiles"]
    if not profiles_data:
        return {"results": [], "stats": {"total": 0, "passed_credibility": 0, "shortlist": 0}}

    profiles = [LinkedInProfile(**p) for p in profiles_data]

    # Credibility filter
    scorer = CredibilityScorer(mock_mode=True, enable_llm=False)
    cred_results = scorer.score_batch(profiles)
    cred_map = {r.profile_id: r for r in cred_results}
    passed = [p for p in profiles
              if cred_map[p.profile_id].verdict not in ("HARD_REJECT", "SOFT_REJECT")]

    # Matching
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
    with _LOCK:
        task = _TASKS.get(tid)
    if not task or task["status"] != "completed":
        raise HTTPException(404, "Task not completed")
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False, mode="w") as f:
        json.dump(task["profiles"], f, ensure_ascii=False, indent=2, default=str)
        tmp_path = f.name
    return FileResponse(tmp_path, filename=f"profiles_{tid}.json", media_type="application/json")


# ── Serve frontend ────────────────────────────────────────────────────────────
app.mount("/", StaticFiles(directory="static", html=True), name="static")

if __name__ == "__main__":
    uvicorn.run("server:app", host="0.0.0.0", port=8000, reload=False)
