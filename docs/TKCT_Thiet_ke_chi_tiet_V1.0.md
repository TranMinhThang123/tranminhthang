# TÀI LIỆU THIẾT KẾ CHI TIẾT
## Hệ thống AI Tuyển dụng Tự động – Techcombank Recruitment AI

| Thông tin | Giá trị |
|---|---|
| Mã hiệu dự án | TCB-RECRUIT-AI-2025 |
| Mã hiệu tài liệu | TKTV-TCB-RECRUIT-AI-001 |
| Phiên bản | 1.0 |
| Ngày lập | 25/06/2026 |
| Người lập | Trần Minh Thắng – AI Engineer |
| Trạng thái | Draft |

---

## BẢNG GHI NHẬN THAY ĐỔI

| STT | Phiên bản | Ngày | Loại (*) | Nội dung thay đổi | Người thực hiện |
|---|---|---|---|---|---|
| 1 | 1.0 | 25/06/2026 | A | Tạo mới tài liệu | Trần Minh Thắng |

*A – Tạo mới, M – Sửa đổi, D – Xóa bỏ

---

## Mục lục

1. [Tổng quan hệ thống](#1-tổng-quan-hệ-thống)
2. [Kiến trúc tổng thể](#2-kiến-trúc-tổng-thể)
3. [Module Scraper — Thu thập dữ liệu LinkedIn](#3-module-scraper--thu-thập-dữ-liệu-linkedin)
4. [Module Matcher — Matching Engine 4 tầng](#4-module-matcher--matching-engine-4-tầng)
5. [Module Credibility Filter — Bộ lọc độ tin cậy 3 tầng](#5-module-credibility-filter--bộ-lọc-độ-tin-cậy-3-tầng)
6. [API Server & Web UI](#6-api-server--web-ui)
7. [Evaluation Framework](#7-evaluation-framework)
8. [Tài liệu tham khảo](#8-tài-liệu-tham-khảo)

---

## 1. Tổng quan hệ thống

### 1.1 Bối cảnh và mục tiêu

Hệ thống giải quyết bài toán tuyển dụng tự động cho ngành ngân hàng (Techcombank): recruiter nhập một Job Description (JD) → hệ thống tự động tìm kiếm ứng viên trên LinkedIn, xác minh độ tin cậy của hồ sơ, và trả về danh sách ứng viên được xếp hạng theo mức độ phù hợp.

### 1.2 Ba bài toán cốt lõi

| Bài toán | Module | Đầu vào | Đầu ra |
|----------|--------|---------|--------|
| **P1** — Thu thập dữ liệu LinkedIn tự động | `scraper/` | Keywords (e.g. "Risk Manager") | `LinkedInProfile[]` (JSON) |
| **P2** — So khớp JD ↔ Profile | `matcher/` | JD text + danh sách profiles | Ranked shortlist (score 0–100) |
| **P3** — Lọc profile không đáng tin | `credibility_filter/` | `LinkedInProfile` | Verdict: ACCEPT / REVIEW / SOFT_REJECT / HARD_REJECT |

### 1.3 Data models trung tâm

```
LinkedInProfile               JobDescription
─────────────────             ──────────────────────────
profile_id: str               job_id: str
full_name: str                title: str
current_title: str            company: str
current_company: str          description: str
skills: SkillItem[]           hard_criteria: HardCriteria
  └─ name, endorsements         └─ min_years_experience
experience: ExperienceItem[]      required_certifications[]
  └─ title, company,             required_education_level
     start_date, end_date,       required_skills[]
     duration_years,           preferred_skills[]
     description               domain: str
education: EducationItem[]
  └─ institution, degree,    MatchResult
     field_of_study,          ──────────────────────────
     start/end_year           profile_id, job_id
certifications: str[]         skills_score: float (0-100)
languages: str[]              experience_score: float
about: str                    education_score: float
                              certification_score: float
                              career_trajectory_score: float
                              final_score: float (0-100)
                              verdict, stage_reached
                              top_matching_skills[]
                              skill_gaps[]
                              llm_narrative: str
```

---

## 2. Kiến trúc tổng thể

### 2.1 Sơ đồ luồng dữ liệu

```
[Recruiter]
    │
    │ 1. Nhập keyword + số lượng
    ▼
┌────────────────────────────────────────────────────────────────┐
│                     FastAPI Server (server.py)                  │
│                                                                  │
│  POST /api/tasks ──────────────────────────────────────────►   │
│                                          Background Thread       │
│                                               │                  │
│                              ┌────────────────┘                 │
│                              ▼                                   │
│                    ┌──────────────────┐                         │
│                    │  LinkedIn Scraper │  (scraper/)             │
│                    └────────┬─────────┘                         │
│                             │ LinkedInProfile[]                  │
│                             ▼                                    │
│               GET /api/tasks/{id}/profiles  ◄── Streaming JSON  │
│                                                                  │
│  POST /api/tasks/{id}/match ──────────────────────────────►     │
│                    ┌──────────────────┐                         │
│    JD text ──────► │  JD Parser       │ → JobDescription        │
│                    └────────┬─────────┘                         │
│                             │                                    │
│                    ┌────────▼─────────┐                         │
│                    │ Credibility Filter│  (credibility_filter/) │
│                    └────────┬─────────┘                         │
│                             │ Verified profiles                  │
│                    ┌────────▼─────────┐                         │
│                    │ Matching Pipeline │  (matcher/)             │
│                    └────────┬─────────┘                         │
│                             │ MatchResult[] (ranked)             │
│                    ◄────────┘                                    │
└────────────────────────────────────────────────────────────────┘
    │
    │ Ranked shortlist + credibility verdicts
    ▼
[Recruiter Web UI]
```

### 2.2 Dependency graph giữa các module

```
server.py
 ├── scraper/pipeline/orchestrator.py  (LinkedInScraper)
 │    ├── scraper/core/browser.py      (StealthBrowser)
 │    ├── scraper/core/proxy_manager.py
 │    ├── scraper/behavior/human_simulator.py
 │    └── scraper/extractors/profile_extractor.py
 │
 ├── credibility_filter/composite_scorer.py  (CredibilityScorer)
 │    ├── tier1/hard_excludes.py       (HardExcludeChecker)
 │    ├── tier1/temporal_checker.py    (TemporalChecker)
 │    ├── tier2/semantic_validator.py  (SemanticValidator)
 │    └── tier3/llm_judge.py           (LLMCredibilityJudge)
 │
 └── matcher/pipeline.py              (MatchingPipeline)
      ├── matcher/normalizer/jd_parser.py
      ├── matcher/normalizer/profile_normalizer.py
      ├── matcher/stages/hard_filter.py      (Stage 1)
      ├── matcher/stages/bi_encoder.py       (Stage 2)
      ├── matcher/stages/cross_encoder.py    (Stage 3)
      └── matcher/stages/llm_verifier.py     (Stage 4, optional)
```

---

## 3. Module Scraper — Thu thập dữ liệu LinkedIn

### 3.1 Vấn đề kỹ thuật

LinkedIn triển khai hệ thống anti-bot nhiều lớp: phân tích fingerprint trình duyệt (User-Agent, WebGL, Canvas, plugin list), phát hiện hành vi tự động qua ML (tốc độ click, pattern di chuyển chuột, thời gian đọc trang), và rate-limiting theo IP + tài khoản.

### 3.2 Kiến trúc chống phát hiện (Anti-detection Stack)

```
┌─────────────────────────────────────────────────────────┐
│                   StealthBrowser                         │
│  (scraper/core/browser.py)                               │
│                                                          │
│  Layer 1 — JavaScript Stealth                            │
│  ┌─────────────────────────────────────────────────┐    │
│  │ • navigator.webdriver = undefined               │    │
│  │ • window.chrome object restored                 │    │
│  │ • navigator.plugins = realistic list            │    │
│  │ • WebGL vendor spoofed: "Intel Iris OpenGL"     │    │
│  │ • Canvas toDataURL noise injection              │    │
│  │ • Permissions API normalized                    │    │
│  └─────────────────────────────────────────────────┘    │
│                                                          │
│  Layer 2 — Browser Identity                              │
│  ┌─────────────────────────────────────────────────┐    │
│  │ • User-Agent: Chrome 120–130, Windows/macOS/    │    │
│  │   Linux (randomized per session, locked         │    │
│  │   per persistent profile)                       │    │
│  │ • Viewport: 5 realistic presets                 │    │
│  │   (1920×1080, 1440×900, 1366×768, ...)         │    │
│  │ • Locale: en-US, Timezone: America/New_York     │    │
│  └─────────────────────────────────────────────────┘    │
│                                                          │
│  Layer 3 — Persistent Profile                            │
│  ┌─────────────────────────────────────────────────┐    │
│  │ • Mỗi tài khoản → thư mục .bot_profile_<email> │    │
│  │ • Lưu toàn bộ: cookies, localStorage, IndexedDB│    │
│  │ • UA + viewport được lock trong .browser_config │    │
│  │   .json → LinkedIn không nhận ra "thiết bị mới" │    │
│  │ • OTP chỉ cần nhập 1 lần ở lần đầu tiên        │    │
│  └─────────────────────────────────────────────────┘    │
└─────────────────────────────────────────────────────────┘
```

### 3.3 Human Behavior Simulation

File: `scraper/behavior/human_simulator.py`

| Hành vi | Kỹ thuật | Chi tiết |
|---------|----------|---------|
| **Delay giữa các action** | Gaussian distribution | `gaussian_delay(mean, std)` — không đều, tự nhiên hơn uniform |
| **Di chuyển chuột** | Bezier curve (bậc 2) | Control point ngẫu nhiên + "run tay" Gaussian nhỏ trên từng điểm |
| **Scroll trang** | Easing in-out + scroll ngược | Velocity = `sin(π·t)`, 20% xác suất cuộn ngược lên đọc lại |
| **Typing** | Per-character delay theo WPM | 55 WPM baseline + pause dài hơn ở khoảng trắng giữa từ |
| **Click** | Lệch khỏi tâm phần tử | Target = center ± 20–40% width/height |

**SessionPlanner** quản lý cấu trúc phiên làm việc:

```
Mỗi session:
  ├── Xem 15–30 profile (MAX_PROFILES_PER_SESSION)
  ├── Nghỉ giải lao 25–75 phút (sau 30–45 phút hoạt động)
  └── Tối đa 4 giờ/session

Inter-profile delay:
  ├── Base: 30–65 giây
  ├── + Gaussian noise (std=8s)
  └── 15% xác suất "mất tập trung": +70–200 giây thêm
```

**Simulate profile interactions** (giảm rủi ro phát hiện):

- **60% xác suất**: Click "Show all posts/comments" → scroll → quay lại
- **50% xác suất**: Click link công ty trong Experience → đọc → quay lại  
- **40% xác suất**: Click "More profiles for you" → scroll → quay lại
- **70% xác suất**: Ghé thăm LinkedIn Feed, scroll 5–20 lần

### 3.4 Proxy Management

File: `scraper/core/proxy_manager.py`

```
Chiến lược proxy:
  ├── Residential proxy (60%): Scraping profile — vượt qua ASN check của LinkedIn
  └── Datacenter proxy (40%): Search page — tốc độ cao hơn

Rotation trigger:
  ├── Sau 15–25 profile views (ngẫu nhiên)
  └── Sau 30–45 phút (ngẫu nhiên)

Khi proxy fail (HTTP 429 / "blocked"):
  └── Rotate ngay lập tức + đánh dấu fail vào ProxyConfig.fail_count

Health tracking: success_rate = success_count / (success + fail)
```

### 3.5 Authentication Flow

```
Lần đầu tiên:
  bot_profile không có Default/Cookies
  → Seed cookies từ file .cookies_<email>.json (nếu có)
  → Navigate đến LinkedIn search URL
  → Nếu chặn: credential login
  → Nếu OTP: gọi otp_getter() → nhập OTP → session được lưu trong profile

Các lần sau:
  bot_profile đã có Default/Cookies
  → Skip seed cookies (tránh ghi đè session mới hơn)
  → Navigate trực tiếp → session vẫn còn → KHÔNG cần OTP
```

### 3.6 Profile URL Collection — Hai chiến lược

LinkedIn thay đổi DOM thường xuyên; hệ thống có 2 fallback:

```python
# Chiến lược 1 (DOM truyền thống): link /in/ trực tiếp
direct_links = page.evaluate(
    "Array.from(document.querySelectorAll('a[href]'))"
    ".filter(h => /linkedin.com\/in\/[^?#/]+/.test(h))"
)

# Chiến lược 2 (DOM mới): member URN từ componentkey attribute
member_ids = page.evaluate("""
    document.querySelectorAll('[componentkey]')
    → ck.match(/SearchResultssnippet_(ACo[A-Za-z0-9]+)/)
""")
# → build URL: https://www.linkedin.com/in/{member_id}/
```

---

## 4. Module Matcher — Matching Engine 4 tầng

### 4.1 Tổng quan pipeline

Thiết kế theo nguyên tắc **progressive filtering**: mỗi tầng thu hẹp pool ứng viên và chỉ truyền những ứng viên tiềm năng nhất xuống tầng tiếp theo (đắt hơn về tính toán).

```
N candidates (toàn bộ pool)
        │
        ▼  Stage 1: Hard Filter  ────── O(1)/criterion ──── ~60% bị loại
~40% passed
        │
        ▼  Stage 2: Bi-Encoder  ─────── O(N·d) embedding ─── top-K giữ lại
top-K (mặc định 50)
        │
        ▼  Stage 3: Cross-Encoder ────── LLM + rule scoring ─ top-20 reranked
top-20
        │
        ▼  Stage 4: LLM Verifier ─────── Claude full analysis ─ top-10 (optional)
Shortlist cuối cùng (ranked)
```

### 4.2 Stage 0: Data Normalization

**JD Parser** (`matcher/normalizer/jd_parser.py`):  
Nhận JD text thô → gọi `claude-haiku` → trích xuất `JobDescription` có cấu trúc:

```json
{
  "min_years_experience": 5,
  "education_level": "master",
  "required_certifications": ["CFA", "FRM"],
  "required_skills": ["Python", "Risk Management", "Basel III", "VaR"],
  "preferred_skills": ["Bloomberg", "SQL"],
  "domain": "finance"
}
```

Fallback: regex-based extraction khi không có API key.

**Profile Normalizer** (`matcher/normalizer/profile_normalizer.py`):  
Chuyển `LinkedInProfile` → text narrative cho NLP + computed features:

```
compact_text (≈60 tokens, dùng cho bi-encoder/cross-encoder):
  "Senior Risk Manager at Techcombank | 8y exp | Skills: VaR, Basel III, Python | Edu: MSc Finance"

full_text (đầy đủ, dùng cho LLM):
  Candidate: ...
  Current Position: ...
  Skills: ... (normalized theo FINANCE_TERM_ALIASES)
  Work History: • [role] at [company] (X.Xy) [start – end]
    [description 300 chars]
  Education: ...

derived_features:
  total_years_experience, banking_years_experience,
  num_skills, num_endorsed_skills,
  education_level_num (0-4: associate→phd),
  avg_tenure_years, num_companies
```

### 4.3 Stage 1: Hard Filter

File: `matcher/stages/hard_filter.py`

Kiểm tra binary (pass/fail) — không dùng ML, chạy trong O(1) mỗi tiêu chí:

| Tiêu chí | Logic | Ghi chú |
|----------|-------|---------|
| **Min years experience** | `candidate_yoe >= required - 1` | Cho phép gap 1 năm |
| **Required certifications** | OR logic — có ít nhất 1 trong danh sách | Tìm trong certifications, skills, experience descriptions |
| **Education level** | `candidate_level ≥ required_level` | Hierarchy: associate(1) < bachelor(2) < master/mba(3) < phd(4) |

Kết quả: `(passed_profiles[], rejected_MatchResults[])`  
Kỳ vọng loại khoảng 40–60% ứng viên ở bước này.

### 4.4 Stage 2: Bi-Encoder Semantic Retrieval

File: `matcher/stages/bi_encoder.py`  
Model: `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` (384 chiều)

```
JD → compact JD text (~40 tokens) → encode → query_vec (384D)

Candidates → compact_text (~60 tokens) → encode (batch) → candidate_vecs (N×384)
            └── Index bằng FAISS IndexFlatIP (Inner Product = cosine vì đã normalize)

Retrieve:
  FAISS.search(query_vec, top_k) → [(profile, similarity_score)]
  (Fallback numpy nếu FAISS không khả dụng)
```

**Lý do dùng bi-encoder:**
- Hiểu semantic: "risk management" ≈ "risk assessment", "quản lý rủi ro"
- Candidate vectors có thể pre-compute → latency sub-100ms cho pool 100K+
- Hỗ trợ đa ngôn ngữ (multilingual model) — quan trọng cho JD tiếng Việt

**Hạn chế** → cần Cross-Encoder ở Stage 3:  
Không capture được fine-grained interaction giữa JD và profile (kém hơn ~5–10 nDCG points so với cross-encoder).

### 4.5 Stage 3: Cross-Encoder Reranking

File: `matcher/stages/cross_encoder.py`

Kết hợp hai phương pháp:

```
Final Score = (LLM_score × 0.5 + SectionScore × 0.5) × 100

SectionScore (rule-based, weighted):
  ├── Skills Match:         35%
  ├── Experience Fit:       30%
  ├── Education:            15%
  ├── Certifications:       12%
  └── Career Trajectory:     8%
```

**Skills Match** (`_skill_overlap_score`):
- Dùng `FINANCE_TERM_ALIASES` để map các tên gọi khác nhau của cùng một skill
- Score = `|matched_skills| / |required_skills|`
- Trả về: `matched_skills[]`, `missing_skills[]` (cho explainability)

**Experience Fit** (`_experience_score`):
```
experience_score = yoe_score × 0.5
                 + banking_bonus × 0.2  (% thời gian trong banking/finance)
                 + content_score × 0.3  (keyword overlap JD ↔ exp descriptions)
```

**Education** (`_education_score`):
- Exceeded requirements → 1.0
- Met exactly → 0.85
- One level below → 0.4
- Two+ levels below → 0.1

**Career Trajectory** (`_career_trajectory_score`):
- `stability_score = min(1, avg_tenure / 3yr)` — 3 năm/job = điểm tối đa
- `progression_score` — % các bước chuyển tiếp có seniority ≥ vị trí trước

**LLM score** — dùng `claude-haiku-4-5-20251001`:  
Nhận compact JD (~40 tokens) + compact profile (~60 tokens) → JSON `{"score": 0-100, "reason": "..."}`  
Fallback: keyword overlap × 2.5 + 0.3 khi không có API key.

### 4.6 Stage 4: LLM Verifier (Optional)

File: `matcher/stages/llm_verifier.py`  
Chỉ chạy cho top-10 (hoặc top-N theo config) để tiết kiệm chi phí.

---

## 5. Module Credibility Filter — Bộ lọc độ tin cậy 3 tầng

### 5.1 Kiến trúc tổng thể

```
profile
  │
  ▼
┌──────────────────────────────────────────────────────────┐
│  TIER 1 — Hard Rules (O(n_keywords), cực nhanh)           │
│                                                            │
│  HardExcludeChecker:                                       │
│  ├── Regulatory violations (từ khóa "terminated for cause" │
│  │   "FINRA expelled", "money laundering"...)              │
│  ├── OFAC/sanctions screening (name matching)              │
│  ├── Competitor conflict (đang làm VPBank, ACB...)         │
│  ├── Fake profile signals (regex: "crypto millionaire",    │
│  │   "forex guru", "MLM expert"...)                        │
│  └── Structural anomalies (copy-paste descriptions,        │
│      senior title without description)                     │
│                                                            │
│  TemporalChecker:                                          │
│  ├── Overlapping employment (>3 months overlap)            │
│  ├── Graduated AFTER first job (impossible timeline)       │
│  ├── Seniority regression (VP → Junior, drop ≥3 levels)   │
│  └── Skill inflation (>30 skills với <3 năm kinh nghiệm)  │
└──────────┬───────────────────────────────────────────────┘
           │  base_score = 100 - penalties
           ▼
┌──────────────────────────────────────────────────────────┐
│  TIER 2 — Semantic Validation (sentence-transformers)     │
│                                                            │
│  5 checks (weighted sum):                                  │
│  ├── title_description_alignment    (25%) — cosine sim    │
│  │   job title ↔ job description                          │
│  ├── skills_experience_alignment    (25%) — keyword check │
│  │   claimed skills có xuất hiện trong work history?      │
│  ├── endorsement_plausibility       (20%) — tenure check  │
│  │   endorsements >30 với <2 năm → suspicious             │
│  ├── buzzword_density               (15%) — TF-IDF ratio  │
│  │   "guru", "ninja", "thought leader" vs. substantive    │
│  └── banking_domain_substance       (15%) — term coverage │
│      "VaR", "Basel", "KYC", "IFRS", "basis points"...    │
└──────────┬───────────────────────────────────────────────┘
           │  semantic_score (0–100)
           ▼
┌──────────────────────────────────────────────────────────┐
│  TIER 3 — LLM Deep Analysis (Claude Sonnet, top-N only)  │
│                                                            │
│  Chain-of-thought: phân tích 6 chiều:                     │
│  1. Title vs. Responsibilities (scope có khớp?)           │
│  2. Skill vs. Work Evidence (skill được chứng minh?)      │
│  3. Career Progression Logic (coherent?)                  │
│  4. Quantitative Claims (số liệu có thực tế?)             │
│  5. Buzzword vs. Substance ratio                          │
│  6. True Profile Nature                                    │
│                                                            │
│  Output JSON: credibility_score, verdict, true_nature,    │
│               actual_seniority_level, red_flags[]         │
└──────────┬───────────────────────────────────────────────┘
           │
           ▼
  Final Score = base_score × 0.4 + semantic_score × 0.6
              [+ LLM blend × 0.3 nếu Tier 3 chạy]
```

### 5.2 Score formula và Verdict thresholds

```
Score formula:
  Tier 1+2 only:    final = base × 0.40 + semantic × 0.60
  Tier 1+2+3:       final = (base × 0.40 + semantic × 0.60) × 0.70
                           + llm_score × 0.30

Verdict thresholds:
  score < 35  → HARD_REJECT  (tự động loại, không qua matching)
  35 ≤ score < 55 → SOFT_REJECT (loại, ghi log cho HR review)
  55 ≤ score < 75 → REVIEW    (qua matching nhưng có flag)
  score ≥ 75  → ACCEPT        (credible, proceed normally)
```

### 5.3 Banking-specific rules

**Regulatory violations (auto-reject):** Phát hiện "terminated for cause", "compliance breach", "insider trading", "FINRA expelled"...

**Competitor conflict (informational, không auto-reject):** Đang làm tại VPBank, MB Bank, BIDV, Vietcombank, HSBC Vietnam... → HR quyết định về non-solicitation clause.

**Banking substantive terms:** Hệ thống đánh giá mức độ chuyên sâu qua 38 thuật ngữ ngành: "basis points", "risk-weighted assets", "IFRS", "PCAOB", "securitization", "credit covenant"...

---

## 6. API Server & Web UI

### 6.1 Endpoints

| Method | Path | Chức năng |
|--------|------|-----------|
| `POST` | `/api/tasks` | Tạo scraping task mới |
| `GET` | `/api/tasks` | Liệt kê tất cả tasks (không có profiles payload) |
| `GET` | `/api/tasks/{id}` | Task detail + logs |
| `GET` | `/api/tasks/{id}/profiles` | Profiles scraped (streaming, real-time) |
| `POST` | `/api/tasks/{id}/otp` | Submit OTP khi LinkedIn yêu cầu |
| `POST` | `/api/tasks/{id}/match` | Upload JD → chạy credibility + matching → ranked list |
| `GET` | `/api/tasks/{id}/download` | Download profiles JSON |

### 6.2 Task lifecycle

```
POST /api/tasks
  → Tạo task_id (uuid), ghi vào _TASKS dict + output/task_{id}.json
  → Spawn background thread: LinkedInScraper.run()
    → on_profile_scraped callback: append profile vào task JSON (streaming write)
  → Return {task_id, status: "running"}

GET /api/tasks/{id}/profiles
  → Đọc output/task_{id}.json → return profiles scraped so far

POST /api/tasks/{id}/match  (upload JD file)
  → parse_jd_from_file(jd_file) → JobDescription
  → CredibilityScorer.score_batch(profiles)
  → MatchingPipeline.run(jd, verified_profiles)
  → Return ranked shortlist với credibility info
```

### 6.3 Account & Model initialization

Khi server khởi động (`lifespan`):
```python
_ACCOUNTS = _load_accounts()   # từ LINKEDIN_EMAIL_1/2/3... trong .env
_PIPELINE = MatchingPipeline(PipelineConfig(
    mock_mode=False, enable_llm=False,
    bi_encoder_top_k=50, cross_encoder_top_k=20,
))
# Tải bi-encoder + cross-encoder models một lần → giữ trong memory
```

---

## 7. Evaluation Framework

### 7.1 Retrieval Metrics (`evaluation/run_evaluation.py`)

Đánh giá pipeline matching theo chuẩn Information Retrieval (IR pooling):

- **Dataset:** 54 JDs × 10 candidates/JD → pool 540 candidates (duy nhất)
- **Ground truth:** rank 1–4 = relevant (score 2–3), rank 5–6 = partial (score 1), rank 7–10 = not relevant (score 0)
- **Mỗi JD được evaluate trên toàn bộ pool 540** (không chỉ 10 labeled candidates)

| Metric | Mô tả |
|--------|-------|
| nDCG@5, @10 | Normalized Discounted Cumulative Gain |
| Precision@3, @5 | Tỷ lệ relevant trong top-K predicted |
| Recall@3, @5 | Tỷ lệ relevant được tìm thấy trong top-K |
| MRR | Mean Reciprocal Rank |

### 7.2 Field-Level Accuracy (`evaluation/field_accuracy.py`)

So sánh profiles trong `output/` (predicted) vs `output_gold_dataset/` (gold):

| Field | Phương pháp | Metric |
|-------|-------------|--------|
| **Skills** | Set-based exact match sau normalize lowercase | Precision, Recall, F1 |
| **Experience** | Fuzzy match theo company name (SequenceMatcher ≥ 0.65) | Entry P/R/F1 + Title accuracy + Date accuracy |
| **Education** | Fuzzy match theo institution name | Entry P/R/F1 + Degree accuracy |

---

## 8. Tài liệu tham khảo

Bốn tài liệu trong thư mục [`docs/`](docs/) cung cấp context thiết kế đầy đủ:

### [QT9.5.1.BM.01 — Phân tích Yêu cầu](docs/QT9.5.1.BM.01_Phan%20tich%20yeu%20cau.docx)

Tài liệu phân tích yêu cầu nghiệp vụ và kỹ thuật:
- Yêu cầu chức năng cho 3 bài toán: scraper, matching engine, anti-match filter
- Yêu cầu phi chức năng: throughput, latency, accuracy thresholds
- Ràng buộc hệ thống: không dùng LinkedIn API bên thứ ba, tuân thủ GDPR/PDP Law
- Use cases: Recruiter nhập keyword, xem live scraping, upload JD, nhận ranked list

### [QT9.5.1.BM.02 — Thiết kế Tổng thể](docs/QT9.5.1.BM.02_Thiet%20ke%20tong%20the.doc)

Thiết kế kiến trúc cấp cao:
- Component diagram toàn hệ thống (Scraper / Credibility Filter / Matching Engine / API)
- Luồng dữ liệu end-to-end từ LinkedIn → Recruiter shortlist
- Lựa chọn technology stack: Playwright, sentence-transformers, FAISS, Claude API, FastAPI
- Chiến lược triển khai: single-server vs. distributed, model serving

### [QT9.5.1.BM.04 — Thiết kế Chi tiết](docs/QT9.5.1.BM.04_Thiet%20ke%20chi%20tiet.doc)

Đặc tả kỹ thuật cấp module:
- Interface contracts cho từng class và method
- Schema JSON cho `LinkedInProfile`, `JobDescription`, `MatchResult`, `CredibilityResult`
- Scoring weights và threshold justification (banking sector calibration)
- Anti-detection implementation details (browser stealth, session planner, proxy rotation)
- Error handling, retry logic, và fallback strategies

### [TLTKDG_AIFORGE_AITaiNguyenCoDien_V4.0 — Tài liệu Tham khảo Kỹ thuật](docs/TLTKDG_AIFORGE_AITaiNguyenCoDien_V4.0.docx)

Technical reference guide (AIForge — AI for Traditional Resources):
- Domain context: banking & finance AI deployment constraints
- Model selection rationale: tại sao `paraphrase-multilingual-MiniLM-L12-v2` cho bi-encoder (đa ngôn ngữ, tốc độ), `claude-haiku` cho cross-encoder (cost/quality trade-off)
- Embedding strategy: compact text (~60 tokens) vs. full narrative — trade-off latency vs. accuracy
- Evaluation methodology: pooling-based IR evaluation, graded relevance scale
- Finance domain vocabulary: FINANCE_TERM_ALIASES, BANKING_SUBSTANTIVE_TERMS — nguồn gốc và cách mở rộng