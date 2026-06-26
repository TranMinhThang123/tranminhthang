# Techcombank Recruitment AI

> **Mã dự án:** TCB-RECRUIT-AI-2025

Hệ thống AI tuyển dụng tự động cho ngành ngân hàng: scrape hồ sơ LinkedIn theo từ khóa, lọc độ tin cậy của profile, và xếp hạng ứng viên theo Job Description bằng pipeline 4 tầng.

**🌐 Demo:** [https://illustration-processed-flag-described.trycloudflare.com](https://illustration-processed-flag-described.trycloudflare.com)

---

## Mục lục

- [Kiến trúc hệ thống](#kiến-trúc-hệ-thống)
- [Cài đặt](#cài-đặt)
- [Cấu hình](#cấu-hình)
- [Sử dụng](#sử-dụng)
  - [Web Server (khuyến nghị)](#1-web-server--web-ui)
  - [LinkedIn Scraper CLI](#2-linkedin-scraper-cli)
  - [Matching Pipeline CLI](#3-matching-pipeline-cli)
  - [Evaluation](#4-evaluation)
- [Cấu trúc dự án](#cấu-trúc-dự-án)
- [Tài liệu](#tài-liệu)

---

## Kiến trúc hệ thống

```
Keyword input
      │
      ▼
┌─────────────────────┐   Playwright stealth, human-behavior simulation,
│   LinkedIn Scraper  │   proxy rotation, persistent browser profile
│     scraper/        │
└──────────┬──────────┘
           │  LinkedInProfile[]
           ▼
┌─────────────────────┐   3-tier scoring:
│ Credibility Filter  │   Tier 1 – Hard rules + timeline check
│ credibility_filter/ │   Tier 2 – Semantic cross-validation (NLP)
└──────────┬──────────┘   Tier 3 – LLM deep analysis (Claude, top-N only)
           │  Verified profiles
           ▼
┌─────────────────────┐   Stage 1 – Hard filter (binary, rule-based)
│  Matching Pipeline  │   Stage 2 – Bi-encoder retrieval (FAISS, top-50)
│     matcher/        │   Stage 3 – Cross-encoder reranking (top-20)
└──────────┬──────────┘   Stage 4 – LLM verification (optional, top-10)
           │  Ranked shortlist (score 0–100)
           ▼
┌─────────────────────┐
│  FastAPI + Web UI   │   REST API + real-time scraping stream
│    server.py        │
└─────────────────────┘
```

---

## Cài đặt

**Yêu cầu:** Python 3.11+

```bash
pip install -r requirements.txt
playwright install chromium
```

---

## Cấu hình

Sao chép `.env.example` thành `.env` và điền thông tin:

```bash
cp .env.example .env
```

| Biến | Bắt buộc | Mô tả |
|------|----------|-------|
| `LINKEDIN_EMAIL_1` / `LINKEDIN_PASSWORD_1` | Live mode | Tài khoản LinkedIn đầu tiên |
| `PROXY_HOST_1`, `PROXY_PORT_1`, `PROXY_USERNAME_1`, `PROXY_PASSWORD_1` | Live mode | Residential proxy cho tài khoản 1 |
| `ANTHROPIC_API_KEY` | Stage 3/4 + JD parser | Dùng cho cross-encoder LLM, credibility LLM judge, và JD parsing |
| `SCRAPER_MODE` | | `mock` (dữ liệu giả, mặc định) hoặc `live` |
| `MAX_PROFILES_PER_SESSION` | | Số profile tối đa trước khi nghỉ giải lao (mặc định: 30) |
| `SESSION_BREAK_MINUTES` | | Thời gian nghỉ giữa các session (mặc định: 45) |
| `REDIS_URL` | Server mode | Kết nối Redis cho task queue |

Hệ thống hỗ trợ nhiều tài khoản LinkedIn (`LINKEDIN_EMAIL_2`, `LINKEDIN_EMAIL_3`...) — mỗi tài khoản chạy độc lập với proxy và browser profile riêng.

---

## Sử dụng

### 1. Web Server & Web UI

Entry point chính. Xử lý toàn bộ luồng: scrape → credibility → matching qua REST API; web UI tại `http://localhost:8000`.

```bash
python server.py
```

**Các endpoint chính:**

| Method | Endpoint | Mô tả |
|--------|----------|-------|
| `POST` | `/api/tasks` | Tạo task scrape mới (`{"keywords": ["AI Engineer"], "count": 10}`) |
| `GET` | `/api/tasks/{id}/profiles` | Xem profiles đã scrape (real-time streaming) |
| `POST` | `/api/tasks/{id}/otp` | Gửi OTP khi LinkedIn yêu cầu xác thực |
| `POST` | `/api/tasks/{id}/match` | Upload file JD → nhận ranked shortlist |
| `GET` | `/api/tasks/{id}/download` | Tải toàn bộ profiles JSON |

### 2. LinkedIn Scraper CLI

Chạy scraper độc lập không qua server:

```bash
# Scrape 10 profiles cho keyword "AI Engineer"
python run_scraper.py --keywords "AI Engineer" --count 10

# Nhiều keywords + proxy
python run_scraper.py \
  --keywords "Data Scientist" "Risk Manager" \
  --count 5 \
  --proxy "http://user:pass@host:port"
```

Kết quả được ghi vào `output/task_<id>.json`.

**Cơ chế chống phát hiện (anti-detection):**
- JavaScript stealth: xóa `navigator.webdriver`, giả lập WebGL/Canvas fingerprint, khôi phục `window.chrome`
- Persistent browser profile (`.bot_profile_<email>/`): lưu toàn bộ session — OTP chỉ nhập 1 lần duy nhất
- Human behavior: mouse di chuyển theo đường cong Bezier, scroll easing in-out, delays theo phân phối Gaussian
- Proxy rotation: sau mỗi 15–25 profile views hoặc 30–45 phút; rotate ngay lập tức khi bị block
- Session structure: tối đa 30 profile/session, nghỉ 25–75 phút, 60–70% xác suất dừng lại đọc feed/company page

### 3. Matching Pipeline CLI

Chạy credibility filter + matching từ file JD và danh sách profiles:

```bash
# JD từ file .docx, dùng mock profiles
python run_pipeline.py --jd "JD_samples/Techcombank - AI Data Engineer.docx"

# JD + profiles thật
python run_pipeline.py \
  --jd "JD_samples/Techcombank - AI Data Engineer.docx" \
  --profiles output/task_abc123.json

# Bỏ qua credibility filter
python run_pipeline.py --jd "JD_samples/..." --no-credibility
```

**Matching pipeline — 4 tầng:**

| Tầng | Module | Mô tả | Output |
|------|--------|-------|--------|
| Stage 1 | `HardFilter` | Lọc cứng: số năm kinh nghiệm, bằng cấp, certifications | Pass / Reject |
| Stage 2 | `BiEncoder` | `paraphrase-multilingual-MiniLM-L12-v2` + FAISS ANN search | Top-50 |
| Stage 3 | `CrossEncoderReranker` | LLM score + 5 rule-based subscores (Skills 35%, Exp 30%, Edu 15%, Certs 12%, Trajectory 8%) | Top-20 |
| Stage 4 | `LLMVerifier` | Claude analysis đầy đủ, explainability | Top-10 (optional) |

**Credibility filter — 3 tầng:**

| Tầng | Kiểm tra | Verdict |
|------|----------|---------|
| Tier 1 Hard Rules | Regulatory violations, sanctions screening, fake profile signals, timeline inconsistency, seniority regression | Auto-reject hoặc penalty |
| Tier 2 Semantic | Title↔Description alignment, Skills↔Experience alignment, endorsement plausibility, buzzword density, banking domain substance | Score 0–100 |
| Tier 3 LLM | Claude chain-of-thought: true nature, claimed vs. actual level, red flags | `ACCEPT / REVIEW / SOFT_REJECT / HARD_REJECT` |

### 4. Evaluation

**Retrieval metrics** — đánh giá matching pipeline trên tập 54 JD × ~540 candidate:

```bash
python -m evaluation.run_evaluation                        # Tất cả 54 JDs
python -m evaluation.run_evaluation --domain genai         # Lọc theo domain
python -m evaluation.run_evaluation --output report.json   # Lưu JSON
```

Metrics: nDCG@5, nDCG@10, Precision@3/5, Recall@3/5, MRR

**Field-level accuracy** — so sánh profiles scraped (`output/`) với gold dataset (`output_gold_dataset/`):

```bash
python -m evaluation.field_accuracy            # Báo cáo tổng hợp
python -m evaluation.field_accuracy --verbose  # Chi tiết từng profile
python -m evaluation.field_accuracy --task 511ab960  # Một task cụ thể
```

Metrics theo từng field: Skills (Precision/Recall/F1 dựa trên set matching), Experience (entry-level F1 theo fuzzy company match + title accuracy), Education (entry-level F1 theo fuzzy institution match + degree accuracy)

---

## Cấu trúc dự án

```
.
├── server.py                    # FastAPI server + Web UI
├── run_scraper.py               # CLI: chạy scraper độc lập
├── run_pipeline.py              # CLI: credibility + matching từ file
│
├── scraper/
│   ├── pipeline/orchestrator.py # LinkedInScraper: điều phối toàn bộ quá trình scrape
│   ├── core/browser.py          # StealthBrowser: Playwright với anti-detection stack
│   ├── core/proxy_manager.py    # ProxyManager: rotation, health tracking
│   ├── behavior/human_simulator.py  # SessionPlanner, Bezier mouse, Gaussian delays
│   └── extractors/
│       ├── profile_extractor.py # Parser HTML → LinkedInProfile
│       └── data_models.py       # LinkedInProfile, SkillItem, ExperienceItem, EducationItem
│
├── matcher/
│   ├── pipeline.py              # MatchingPipeline: orchestrate 4 stages
│   ├── normalizer/
│   │   ├── jd_parser.py         # JD text / .docx → JobDescription (LLM + regex fallback)
│   │   └── profile_normalizer.py # LinkedInProfile → text narrative + derived features
│   ├── stages/
│   │   ├── hard_filter.py       # Stage 1: binary pass/fail
│   │   ├── bi_encoder.py        # Stage 2: sentence-transformers + FAISS
│   │   ├── cross_encoder.py     # Stage 3: LLM + weighted subscores
│   │   └── llm_verifier.py      # Stage 4: Claude full analysis
│   └── models/data_models.py    # JobDescription, HardCriteria, MatchResult
│
├── credibility_filter/
│   ├── composite_scorer.py      # CredibilityScorer: orchestrate 3 tiers
│   ├── tier1/
│   │   ├── hard_excludes.py     # Regulatory violations, sanctions, competitor, fake signals
│   │   └── temporal_checker.py  # Date overlaps, impossible timeline, seniority regression
│   ├── tier2/
│   │   └── semantic_validator.py # NLP: 5 semantic consistency checks
│   └── tier3/
│       └── llm_judge.py         # Claude chain-of-thought credibility assessment
│
├── evaluation/
│   ├── run_evaluation.py        # IR metrics: nDCG, MRR, P@K, R@K
│   ├── field_accuracy.py        # Field-level accuracy vs gold dataset
│   ├── metrics.py               # Implementations: dcg_at_k, ndcg_at_k, mrr, ...
│   └── dataset/                 # 54 JDs + ~540 labeled candidate profiles
│
├── JD_samples/                  # Ví dụ JDs (.txt, .docx)
├── static/index.html            # Web UI
├── docs/                        # Tài liệu thiết kế (xem bên dưới)
├── .env.example                 # Template biến môi trường
└── requirements.txt
```

---

## Tài liệu

Bốn tài liệu thiết kế đầy đủ trong thư mục [`docs/`](docs/):

### [PTYC — Phân tích Yêu cầu Người dùng](docs/PTYC_Phan_tich_yeu_cau_V1.0.md)
`PTYC-TCB-RECRUIT-AI-001 · v1.0`

Phát biểu bài toán, yêu cầu chức năng và phi chức năng của cả 3 thành phần (Scraper, Matching Engine, Credibility Filter). Bao gồm tiêu chuẩn nghiệm thu và ràng buộc hệ thống (không dùng LinkedIn API bên thứ ba, tuân thủ PDP Law).

### [TKTT — Thiết kế Tổng thể](docs/TKTT_Thiet_ke_tong_the_V1.0.md)
`TKTV-TCB-RECRUIT-AI-001 · v1.0`

Kiến trúc phân tầng toàn hệ thống, component diagram, luồng dữ liệu end-to-end, lựa chọn technology stack (Playwright, sentence-transformers, FAISS, Claude API, FastAPI), và chiến lược triển khai.

### [TKCT — Thiết kế Chi tiết](docs/TKCT_Thiet_ke_chi_tiet_V1.0.md)
`TKTV-TCB-RECRUIT-AI-001 · v1.0`

Đặc tả kỹ thuật cấp module: interface contracts, JSON schemas, scoring weights, anti-detection implementation (browser stealth layers, session planner, proxy rotation), credibility scoring formula, và fallback strategies.

### [TLDG — Triển khai Đánh giá](docs/TLDG_Trien_khai_danh_gia_V1.0.md)
`TLDG-TCB-RECRUIT-AI-001 · v1.0`

Phương pháp sinh dữ liệu đánh giá (54 JDs × ~540 candidates), IR pooling methodology, kết quả nDCG/MRR/Precision/Recall, phân tích theo domain, error analysis, và khuyến nghị cải thiện.

---

## Changelog

| Ngày | Thay đổi |
|------|----------|
| 2026-06-26 | Cập nhật URL demo: `https://thickness-eastern-effectively-intervention.trycloudflare.com` → `https://illustration-processed-flag-described.trycloudflare.com` (lỗi kỹ thuật tunnel) |
