# TÀI LIỆU THIẾT KẾ TỔNG THỂ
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

## MỤC LỤC

1. GIỚI THIỆU
2. TỔNG QUAN KIẾN TRÚC HỆ THỐNG
3. THIẾT KẾ CÁC THÀNH PHẦN
4. MÔ HÌNH DỮ LIỆU TỔNG QUAN
5. GIAO DIỆN GIỮA CÁC THÀNH PHẦN
6. CÔNG NGHỆ VÀ HẠ TẦNG
7. KẾ HOẠCH TRIỂN KHAI

---

## 1. GIỚI THIỆU

### 1.1 Mục đích tài liệu

Tài liệu Thiết kế Tổng thể (TKTV) mô tả kiến trúc tổng quan của hệ thống AI Tuyển dụng Tự động Techcombank, bao gồm cấu trúc phân tầng, các thành phần chính, luồng dữ liệu giữa các thành phần, và các quyết định kiến trúc quan trọng.

Tài liệu này là đầu vào cho Tài liệu Thiết kế Chi tiết (TKCT) và làm tài liệu tham khảo cho toàn đội phát triển.

### 1.2 Phạm vi tài liệu

Tài liệu bao gồm thiết kế tổng thể của 3 module:
1. **LinkedIn Scraper Engine** – thu thập và chuẩn hóa dữ liệu ứng viên
2. **Job Matching Engine** – 4-stage pipeline so khớp JD và profile
3. **Anti-Match & Profile Credibility Filter** – 3-tier credibility scoring

### 1.3 Định nghĩa thuật ngữ

| Thuật ngữ | Định nghĩa |
|---|---|
| Persistent Profile | Thư mục chứa toàn bộ trạng thái browser (cookies, localStorage, IndexedDB, Preferences). Playwright dùng để khởi động Chrome với đúng session đã lưu. |
| Bot Profile | Thư mục persistent profile dành cho một tài khoản LinkedIn, lưu tại `.bot_profile_{email}/` |
| Cookie Seeding | Nạp cookie từ file vào profile lần đầu tiên khi profile chưa có session |
| Account Pool | Danh sách tài khoản LinkedIn được quản lý bởi server, mỗi tài khoản được dùng bởi tối đa 1 task cùng lúc |
| Bi-encoder | Mô hình encode JD và Profile riêng biệt thành vector, tìm kiếm bằng cosine similarity |
| Cross-encoder | Mô hình encode cặp (JD, Profile) cùng nhau, cho điểm chính xác hơn bi-encoder |
| ANN | Approximate Nearest Neighbor – tìm kiếm vector nhanh với FAISS |
| Hard Filter | Lọc cứng binary: pass/fail theo tiêu chí tối thiểu |
| Pooling evaluation | Phương pháp đánh giá IR: test mỗi JD với toàn bộ pool 540 candidates |
| Stealth | Tập hợp kỹ thuật ẩn dấu hiệu browser automation khỏi hệ thống phát hiện |

### 1.4 Tài liệu tham khảo

| STT | Tài liệu | Ghi chú |
|---|---|---|
| 1 | PTYC-TCB-RECRUIT-AI-001 | Tài liệu Phân tích Yêu cầu |
| 2 | Sentence-BERT (arXiv:1908.10084) | Nền tảng bi-encoder |
| 3 | FAISS (Meta AI Research) | Vector similarity search |
| 4 | Resume2Vec (arXiv:2501.00235, 2025) | State-of-art resume matching |
| 5 | Playwright documentation | Browser automation framework |

---

## 2. TỔNG QUAN KIẾN TRÚC HỆ THỐNG

### 2.1 Mô hình kiến trúc tổng thể

Hệ thống được thiết kế theo kiến trúc **3-module độc lập** kết hợp qua **REST API**:

```
┌─────────────────────────────────────────────────────────────────────┐
│                    TECHCOMBANK RECRUITMENT AI SYSTEM                 │
│                                                                       │
│  ┌────────────────┐    ┌──────────────────────┐    ┌─────────────┐  │
│  │  SCRAPER       │    │  JOB MATCHING ENGINE  │    │ CREDIBILITY │  │
│  │  MODULE        │    │  (4-Stage Pipeline)   │    │ FILTER      │  │
│  │                │    │                       │    │ (3-Tier)    │  │
│  │  LinkedIn      │───►│  Stage 0: Normalize   │◄───│             │  │
│  │  → Profiles    │    │  Stage 1: Hard Filter │    │  Tier 1:    │  │
│  │  JSON          │    │  Stage 2: Bi-Encoder  │    │  Hard Rules │  │
│  │                │    │  Stage 3: Cross-Enc.  │    │  Tier 2:    │  │
│  └────────────────┘    └──────────────────────┘    │  Semantic   │  │
│           │                        │                │  Tier 3:    │  │
│           ▼                        ▼                │  LLM Judge  │  │
│  ┌────────────────┐    ┌──────────────────────┐    └─────────────┘  │
│  │  Profile Store │    │  Ranked Shortlist     │                     │
│  │  (JSON files)  │    │  + Explanations       │                     │
│  └────────────────┘    └──────────────────────┘                     │
│                                    │                                 │
│  ┌─────────────────────────────────▼───────────────────────────┐    │
│  │                    FastAPI REST Backend (server.py)           │    │
│  │   POST /api/tasks   GET /tasks/{id}   POST /tasks/{id}/match │    │
│  └─────────────────────────────────────────────────────────────┘    │
└─────────────────────────────────────────────────────────────────────┘
                                    │
                                    ▼
                           HR Recruiter (Web UI)
```

### 2.2 Các tầng kiến trúc

Hệ thống gồm 4 tầng chính:

| Tầng | Tên | Công nghệ | Chức năng |
|---|---|---|---|
| 1 | Data Collection | Playwright + Persistent Profile + Stealth | Thu thập dữ liệu từ LinkedIn với session bền vững |
| 2 | Data Processing | Python, Pydantic, Sentence-Transformers | Chuẩn hóa và phân tích dữ liệu |
| 3 | AI Matching | Bi-Encoder (FAISS) + Cross-Encoder (LLM) | Tính điểm và xếp hạng ứng viên |
| 4 | API / Presentation | FastAPI, JSON | Phục vụ kết quả cho người dùng |

### 2.3 Survey và lựa chọn phương pháp

#### 2.3.1 Module 1 – LinkedIn Scraper

| Phương pháp | Tỷ lệ thành công | Chi phí/tháng | Độ phức tạp | Rủi ro |
|---|---|---|---|---|
| Selenium + undetected-chromedriver | 10–20% | Thấp | Thấp | Rất cao |
| Puppeteer-Extra + Datacenter Proxy | 15–30% | $50–200 | Trung bình | Cao |
| Playwright + Proxy Rotation | 40–60% | $400–800 | Cao | Trung bình |
| **Playwright + Persistent Profile + Stealth** | **70–85%** | **Thấp–Trung bình** | **Trung bình** | **Thấp** |
| LinkedIn Official API | 95%+ | $4000+/năm | Thấp | Rất thấp |

**Lựa chọn**: Playwright + Persistent Profile + Human Behavior Simulation

**Lý do**:
- **Persistent Profile** là cơ chế cốt lõi: LinkedIn nhận ra browser như một thiết bị đã xác thực trước đó → không cần re-auth, không cần OTP sau lần đầu
- Không phụ thuộc vào proxy xoay đắt tiền – UA và fingerprint nhất quán giữa các lần chạy nên không bị phát hiện là "thiết bị mới"
- Không dùng API bên thứ ba (đúng yêu cầu đề bài)
- Playwright có async native, ecosystem tốt, hỗ trợ `launch_persistent_context` trực tiếp
- Human behavior simulation giải quyết lớp ML behavioral analysis của LinkedIn

**So sánh với proxy rotation**: Thay vì phải xoay proxy liên tục và quản lý geographic cluster phức tạp, persistent profile giữ nguyên "danh tính" một thiết bị đã được LinkedIn tin tưởng. Đây là hướng tiếp cận bền vững hơn và ít tốn kém hơn.

#### 2.3.2 Module 2 – Job Matching Engine

| Phương pháp | Accuracy | Latency | Scalability | Banking Fit |
|---|---|---|---|---|
| TF-IDF + Cosine | 2/5 | 1ms | Excellent | ⭐⭐ Baseline |
| Word2Vec/GloVe | 2.5/5 | 5ms | Good | ⭐⭐ Deprecated |
| Bi-Encoder (SBERT) | 3.5/5 | 10-20ms | Excellent | ⭐⭐⭐⭐ Stage 2 |
| Cross-Encoder | 4.5/5 | 500ms-1s | Good | ⭐⭐⭐⭐⭐ Stage 3 |
| LLM (Claude/GPT-4) | 4.5/5 | 2-5s | Limited | ⭐⭐⭐⭐ Stage 4 |
| **Hybrid 4-Stage Pipeline** | **4.8/5** | **1.5-2s total** | **Excellent** | **⭐⭐⭐⭐⭐ Optimal** |

**Lựa chọn**: Hybrid 4-Stage Pipeline (Hard Filter → Bi-Encoder → Cross-Encoder → LLM)

**Lý do**:
- Single-method không đủ: Bi-encoder nhanh nhưng kém chính xác 5-10%; LLM đắt khi dùng cho toàn pool
- Phân tầng theo chi phí: tầng đầu rẻ + nhanh loại bỏ 80-90%; tầng sau đắt + chính xác chỉ chạy top-K
- Đáp ứng banking: cần explainability, hard-criteria filtering, audit trail
- Research evidence: Cross-encoder outperform bi-encoder 5-10 nDCG points (MS MARCO benchmark)

#### 2.3.3 Module 3 – Profile Credibility Filter

| Phương pháp | Accuracy | Chi phí | Interpretability |
|---|---|---|---|
| Temporal Check (Date Logic) | Cao | Thấp | Rất cao |
| Buzzword Density (TF-IDF) | Trung bình | Thấp | Cao |
| Skill-Job Embedding Alignment | Cao | Trung bình | Trung bình |
| LLM Authenticity Scoring | Rất cao | Cao | Rất cao |
| **Multi-layer Composite Score** | **Rất cao** | **Trung bình** | **Rất cao** |

**Lựa chọn**: 3-Tier Multi-layer Credibility Filter

**Lý do**:
- Banking context: false negative (bỏ sót bad actor) nguy hiểm hơn false positive
- Rule-based Tier 1 loại ngay 20% red flag rõ ràng với zero cost
- Semantic Tier 2 bắt inconsistency tinh tế mà rule-based bỏ qua
- LLM Tier 3 chỉ dùng cho top candidates để minimize cost

---

## 3. THIẾT KẾ CÁC THÀNH PHẦN

### 3.1 Module 1: LinkedIn Scraper Engine

#### 3.1.1 Cơ chế chống phát hiện: Persistent Browser Profile

**Nguyên lý cốt lõi**: Thay vì đấu lại từng layer phát hiện của LinkedIn, hệ thống duy trì "danh tính thiết bị" nhất quán. LinkedIn coi đây là browser quen thuộc đã được xác thực trước đó.

```
.bot_profile_{email}/          ← Thư mục persistent profile (Chrome user data)
├── Default/
│   ├── Cookies                ← Session cookies LinkedIn
│   ├── localStorage/          ← localStorage state
│   ├── IndexedDB/             ← IndexedDB state (React app state)
│   └── Preferences            ← Browser settings
└── .browser_config.json       ← UA + viewport đã lock (bất biến giữa các lần chạy)
```

**Tại sao hiệu quả**: LinkedIn dùng Account-Level Scoring để theo dõi lịch sử thiết bị. Một thiết bị có session hợp lệ, UA nhất quán và lịch sử hoạt động bình thường sẽ không bị rate-limit dù scraping nhiều giờ.

**Quy tắc không thay đổi UA**: User-Agent và viewport được lưu vào `.browser_config.json` ngay lần đầu tiên và **không bao giờ thay đổi** trong suốt vòng đời của profile. Thay đổi UA giữa chừng = LinkedIn nhận ra "thiết bị mới" → yêu cầu re-auth.

#### 3.1.2 Kiến trúc Module Scraper

```
┌──────────────────────────────────────────────────────────────────┐
│                    LINKEDIN SCRAPER ENGINE                        │
├──────────────────────────────────────────────────────────────────┤
│                                                                    │
│  LAYER 1: ACCOUNT POOL (server.py)                               │
│  - N tài khoản LinkedIn, cấu hình qua .env                      │
│  - Mỗi tài khoản: email, password, chrome_profile_dir, proxy    │
│  - Account lock: 1 task/tài khoản cùng lúc                      │
│  - Hàng đợi: task mới chờ đến khi có tài khoản rảnh            │
│                          │                                        │
│  LAYER 2: PERSISTENT BROWSER (scraper/core/browser.py)          │
│  - Playwright launch_persistent_context(user_data_dir)           │
│  - UA + viewport lock (đọc từ .browser_config.json)             │
│  - locale="en-US", timezone_id="America/New_York"               │
│  - Cookie seeding lần đầu từ .cookies_{email}.json              │
│                          │                                        │
│  LAYER 3: STEALTH FINGERPRINT MASKING                            │
│  - navigator.webdriver = undefined                               │
│  - window.chrome object restoration                              │
│  - navigator.plugins = [Chrome PDF Plugin, ...]                 │
│  - WebGL: UNMASKED_VENDOR = 'Intel Inc.'                        │
│  - Canvas toDataURL() + imperceptible pixel noise               │
│  - Permissions API returns 'prompt' not 'denied'                │
│                          │                                        │
│  LAYER 4: HUMAN BEHAVIOR SIMULATION (scraper/behavior/)         │
│  - Inter-profile delay: 4-7s + think pause 3-5s                │
│  - Scroll: scroll_page_human() sau khi load profile             │
│  - Session planning: SessionPlanner kiểm soát break             │
│  - Simulate interactions sau extract (scroll, hover)            │
│                          │                                        │
│  DATA EXTRACTION (scraper/extractors/profile_extractor.py)      │
│  - Full Name, Current Title, Current Company                    │
│  - Work History (company, title, dates, description)            │
│  - Skills + Endorsement counts                                  │
│  - Education (degree, institution, graduation year)             │
│  - Certifications                                               │
└──────────────────────────────────────────────────────────────────┘
```

#### 3.1.3 Account Pool và Session Management

```
                      server.py – Account Pool
┌────────────────────────────────────────────────────────────┐
│  .env:                                                      │
│  LINKEDIN_EMAIL_1=recruiter1@gmail.com                     │
│  LINKEDIN_PASSWORD_1=...                                   │
│  CHROME_PROFILE_DIR_1=/opt/bot_profiles/acc1              │
│  PROXY_HOST_1=... (optional)                               │
│                                                             │
│  LINKEDIN_EMAIL_2=recruiter2@gmail.com                     │
│  CHROME_PROFILE_DIR_2=/opt/bot_profiles/acc2              │
│  (proxy optional)                                          │
└──────────────────────┬─────────────────────────────────────┘
                        │ Accounts loaded at startup
                        ▼
            ┌───────────────────────┐
            │  Account Pool         │
            │  acc1: lock=FREE      │◄── Task A acquires acc1
            │  acc2: lock=FREE      │◄── Task B acquires acc2
            │  acc3: lock=BUSY      │    Task C waits...
            └───────────────────────┘
```

**Cơ chế hoạt động**:
1. Task mới polling đến khi có `account["lock"].acquire(blocking=False)` thành công
2. Task chạy `_run_scrape()` với account đó
3. Task hoàn thành → `account["lock"].release()` → tài khoản rảnh cho task tiếp theo

#### 3.1.4 Luồng xác thực (Login Flow)

```
_login(page, browser, search_url)
        │
        ├─► Kiểm tra profile đã có session chưa?
        │       (check Default/Cookies hoặc Default/Preferences)
        │
        ├── CASE A: Profile mới (chưa có session)
        │       ├─► load_cookies(.cookies_{email}.json)  ← seed cookies
        │       ├─► page.goto(search_url)
        │       └─► Nếu bị redirect về /login → nhập email/password
        │               └─► Nếu LinkedIn yêu cầu OTP → chờ otp_getter() callback
        │                       (HR nhập OTP qua POST /api/tasks/{id}/otp)
        │               └─► Sau OTP: LinkedIn lưu verified session vào profile
        │
        └── CASE B: Profile đã có session (mọi lần chạy sau)
                ├─► Không seed cookies (tránh ghi đè session mới hơn)
                ├─► page.goto(search_url)
                └─► LinkedIn nhận ra thiết bị → truy cập trực tiếp, không cần OTP
```

#### 3.1.5 Ba giải pháp kỹ thuật Anti-Scraping

**Giải pháp 1: Persistent Browser Profile (cơ chế chính)**

Mỗi tài khoản LinkedIn được gắn với một thư mục Chrome user data (`user_data_dir`). Playwright dùng `launch_persistent_context()` để khởi động browser với toàn bộ trạng thái đã lưu: session cookies, localStorage, IndexedDB, lịch sử duyệt web cục bộ.

Điều này giải quyết đồng thời 3 trong 5 tầng phòng thủ của LinkedIn:
- **Session Intelligence**: cookies và localStorage luôn nhất quán – LinkedIn không phát hiện "thiết bị mới"
- **Browser Fingerprinting**: UA + viewport cố định trong `.browser_config.json`, không bao giờ thay đổi
- **Account-Level Scoring**: tài khoản có lịch sử session dài → LinkedIn tin tưởng hơn

**Giải pháp 2: Browser Fingerprint Masking (Stealth Script)**

Một JavaScript được inject vào mỗi page (`add_init_script`) trước khi LinkedIn load để vô hiệu hóa các detection signals:

| Signal | Trạng thái gốc (headless) | Sau khi spoof |
|---|---|---|
| `navigator.webdriver` | `true` | `undefined` |
| `window.chrome` | undefined | Restored object đầy đủ |
| `navigator.plugins` | `[]` (rỗng) | [Chrome PDF Plugin, ...] |
| `navigator.languages` | varies | `['en-US', 'en']` |
| WebGL VENDOR | varies | `'Intel Inc.'` |
| WebGL RENDERER | varies | `'Intel Iris OpenGL Engine'` |
| Canvas fingerprint | unique | +imperceptible noise |

**Giải pháp 3: Human Behavior Simulation (Tầng hành vi)**

Lớp behavioral là tầng phòng thủ cuối cùng của LinkedIn – phân tích pattern thao tác theo thời gian thực. Hệ thống mô phỏng:

| Hành vi | Implementation | Giá trị |
|---|---|---|
| Inter-profile delay | `think_pause(page, 4.0, 7.0)` sau mỗi navigation | 4–7s random |
| Post-load pause | `think_pause(page, 3.0, 5.0)` sau scroll | 3–5s random |
| Scroll behavior | `scroll_page_human(page, "down", 600-1200px)` | Bezier interpolation |
| Profile interaction simulation | `_simulate_profile_interactions()` | Hover, click sections |
| Session planning | `SessionPlanner.should_end_session()` / `take_break()` | Break khi đạt ngưỡng |

#### 3.1.6 Cấu trúc thư mục

```
scraper/
├── core/
│   ├── browser.py          # StealthBrowser: Playwright + persistent profile + stealth
│   └── proxy_manager.py    # ProxyManager: optional per-account proxy support
├── extractors/
│   ├── profile_extractor.py  # Parse LinkedIn profile HTML → LinkedInProfile
│   ├── search_extractor.py   # Parse search results → list[profile_url]
│   └── data_models.py        # LinkedInProfile, WorkExperience, Skill, Education
├── behavior/
│   └── human_simulator.py    # SessionPlanner, think_pause, scroll_page_human
└── pipeline/
    └── orchestrator.py     # LinkedInScraper: coordinates all layers
```

---

### 3.2 Module 2: Job Matching Engine (4-Stage Pipeline)

#### 3.2.1 Tổng quan Pipeline

```
JD (plain text) ──────────────────────────────────────┐
                                                        │
LinkedIn Profiles (structured JSON) ──────────────────┘
                                                        │
┌───────────────────────────────────────────────────────▼──┐
│  STAGE 0: DATA NORMALIZATION                              │
│  matcher/normalizer/jd_parser.py                         │
│  matcher/normalizer/profile_normalizer.py                │
│  - JD → structured hard_criteria + skills                │
│    (LLM extraction khi có ANTHROPIC_API_KEY,            │
│     regex fallback khi không có)                        │
│  - Profile JSON → compact text narrative (~150 tokens)  │
└──────────────────────────────┬────────────────────────────┘
                               │ Pool size: N
┌──────────────────────────────▼────────────────────────────┐
│  STAGE 1: HARD CRITERIA FILTER                            │
│  matcher/stages/hard_filter.py                           │
│  - YoE: candidate_yoe ≥ min_yoe - 1 (1 year gap)       │
│  - Education level check                                  │
│  - Required certifications check (OR logic)              │
│  Eliminates: 30-60% candidates instantly, zero ML cost  │
└──────────────────────────────┬────────────────────────────┘
                               │ Pool size: 0.4-0.7N
┌──────────────────────────────▼────────────────────────────┐
│  STAGE 2: BI-ENCODER RETRIEVAL (Fast Semantic Ranking)   │
│  matcher/stages/bi_encoder.py                            │
│  Model: paraphrase-multilingual-MiniLM-L12-v2 (384D)    │
│  - Encode JD compact text → query vector (normalized)   │
│  - Encode profiles → FAISS IndexFlatIP                  │
│  - ANN search: cosine sim → top-K (default K=50)        │
│  Latency: <200ms for 500 candidates (CPU)               │
└──────────────────────────────┬────────────────────────────┘
                               │ Pool size: min(50, pool)
┌──────────────────────────────▼────────────────────────────┐
│  STAGE 3: CROSS-ENCODER RERANKING                        │
│  matcher/stages/cross_encoder.py                         │
│  Scoring formula:                                        │
│  final = (llm_score × 0.5 + section_score × 0.5) × 100 │
│                                                           │
│  section_score:                                          │
│    Skills Match     35%   (keyword overlap + aliases)   │
│    Experience       30%   (YoE + domain relevance)      │
│    Education        15%   (level hierarchy)             │
│    Certifications   12%   (presence check)              │
│    Career Trajectory 8%  (stability + progression)      │
│                                                           │
│  llm_score: Claude Haiku (khi có API key)               │
│             keyword fallback (khi không có)             │
│  Output: Top-20 MatchResult với full subscores           │
└───────────────────────────────────────────────────────────┘
```

#### 3.2.2 Normalization – Xử lý hai nguồn dữ liệu không đồng nhất

**Vấn đề**: JD là unstructured plain text; Profile là structured JSON → cần normalize về cùng representation

**Giải pháp – compact_text() cho Profile:**
```
"{name} | {title} at {company}
Skills: {top 15 skills by endorsements}
- {title} at {company} ({years}y): {description[:100]}  [top 3 jobs]
Education: {degree} at {institution} ({year})"
```

**Giải pháp – JD query construction cho Bi-encoder:**
```
"{title} | Skills: {required_skills[:10]} | {min_years}+ years | {domain}"
```

Dùng parsed required_skills (không phải raw JD text) để embedding tập trung vào các kỹ năng cốt lõi, tránh dilute bởi nội dung JD dài.

#### 3.2.3 Pipeline Singleton Pattern

Model bi-encoder (~120MB) và cross-encoder chỉ được load một lần khi server khởi động:

```python
# server.py – lifespan()
async def lifespan(app: FastAPI):
    global _PIPELINE
    _PIPELINE = MatchingPipeline(PipelineConfig(
        mock_mode=False, enable_llm=False,
        bi_encoder_top_k=50, cross_encoder_top_k=20,
    ))
    # Models loaded once. Per-request: chỉ build lại FAISS index (1-2ms)
    yield
```

#### 3.2.4 Cấu trúc thư mục

```
matcher/
├── models/
│   └── data_models.py        # JobDescription, MatchResult, HardCriteria
├── normalizer/
│   ├── jd_parser.py          # JD parsing: LLM + regex fallback
│   └── profile_normalizer.py # Profile normalization + derived features
├── stages/
│   ├── hard_filter.py        # Stage 1: binary pass/fail
│   ├── bi_encoder.py         # Stage 2: FAISS ANN retrieval
│   └── cross_encoder.py      # Stage 3: LLM + section scoring
└── pipeline.py               # Orchestrate all stages
```

---

### 3.3 Module 3: Anti-Match & Profile Credibility Filter (3-Tier)

#### 3.3.1 Tổng quan 3-Tier Filter

```
LinkedIn Profile (input)
         │
┌────────▼──────────────────────────────────────────────────┐
│  TIER 1: HARD RULES (Fast, Zero-Cost)                    │
│  credibility_filter/tier1/                               │
│                                                           │
│  1.1 Temporal Consistency                                │
│  - Date overlap: 2 jobs cùng lúc không hợp lệ           │
│  - Timeline: graduation_year > first_job_year            │
│  - Seniority regression: VP → Intern (red flag)          │
│                                                           │
│  1.2 Structural Anomaly Detection                        │
│  - >30 skills với <3 năm kinh nghiệm                    │
│  - Copy-paste descriptions across jobs                   │
│                                                           │
│  Scoring: +15 điểm/vi phạm. Threshold: >45 → HARD_REJECT│
└───────────────────────────┬───────────────────────────────┘
                             │ (score ≤ 45)
┌───────────────────────────▼───────────────────────────────┐
│  TIER 2: SEMANTIC CROSS-VALIDATION (NLP-based)           │
│  credibility_filter/tier2/                               │
│                                                           │
│  2.1 Title ↔ Description Alignment      (weight 25%)    │
│  - Embed job_title vs description; cosine sim check      │
│                                                           │
│  2.2 Skills ↔ Work History              (weight 25%)    │
│  - Tỷ lệ kỹ năng chứng minh được trong job descriptions │
│                                                           │
│  2.3 Skill Endorsement Plausibility     (weight 20%)    │
│  - Tenure-to-skill-depth ratio                           │
│                                                           │
│  2.4 Buzzword Density                   (weight 15%)    │
│  - TF-IDF vs industry baseline corpus                    │
│                                                           │
│  2.5 Career Coherence                   (weight 15%)    │
│  - Career progression logic                              │
│                                                           │
│  Output: credibility_score (0-100)                       │
│  <35 → SOFT_REJECT | 35-54 → REVIEW | ≥55 → Tier 3     │
└───────────────────────────┬───────────────────────────────┘
                             │ (score ≥ 55, top candidates only)
┌───────────────────────────▼───────────────────────────────┐
│  TIER 3: LLM DEEP ANALYSIS                               │
│  credibility_filter/tier3/llm_judge.py                   │
│  Model: Claude Sonnet (top candidates only)              │
│                                                           │
│  Chain-of-thought: Title-Description, Skill-Experience,  │
│  Career Narrative, Buzzword vs Substance, True Nature    │
│                                                           │
│  Output: {true_nature, credibility_score, red_flags[],  │
│           verdict: ACCEPT/REVIEW/REJECT}                 │
└───────────────────────────────────────────────────────────┘
```

#### 3.3.2 Công thức Composite Credibility Score

```python
def compute_credibility_score(profile) -> CredibilityResult:
    # Tier 1: penalties
    temporal_penalty = detect_temporal_anomalies(profile) * 15
    structural_penalty = detect_structural_anomalies(profile) * 15
    if check_hard_excludes(profile):
        return CredibilityResult(score=0, verdict="HARD_REJECT")

    base_score = 100 - temporal_penalty - structural_penalty

    # Tier 2: semantic scores (0-1 each)
    semantic_score = (
        compute_title_desc_sim(profile)   * 0.25 +
        compute_skill_job_sim(profile)    * 0.25 +
        check_endorsement_depth(profile)  * 0.20 +
        compute_buzzword_score(profile)   * 0.15 +
        check_career_progression(profile) * 0.15
    ) * 100

    # Combine: Tier1 40% + Tier2 60%
    final_score = base_score * 0.4 + semantic_score * 0.6

    if final_score < 35: verdict = "SOFT_REJECT"
    elif final_score < 55: verdict = "REVIEW"
    else: verdict = "ACCEPT_TO_MATCHING"
```

---

## 4. MÔ HÌNH DỮ LIỆU TỔNG QUAN

### 4.1 Sơ đồ quan hệ dữ liệu

```
LinkedInProfile ──────────────────────────────────┐
│ profile_id (PK)                                  │
│ full_name / current_title / current_company      │
│ location / summary                               │
│ experience: list[WorkExperience]                 │
│ education: list[Education]                       │
│ skills: list[Skill]                              │
│ certifications: list[str]                        │
│ scraped_at: datetime                             │
└──────────────────────────────────────────────────┘
                    │ (1:N)
                    ▼
MatchResult ──────────────────────────────────────┐
│ profile_id (FK → LinkedInProfile)               │
│ job_id (FK → JobDescription)                    │
│ final_score: float (0-100)                      │
│ skills_score / experience_score                 │
│ education_score / certification_score           │
│ career_trajectory_score                         │
│ top_matching_skills / skill_gaps                │
│ llm_narrative / confidence                      │
│ rank / stage_reached                            │
└──────────────────────────────────────────────────┘
                    │ (N:1)
JobDescription ───────────────────────────────────┐
│ job_id (PK)                                      │
│ title / company / description                    │
│ hard_criteria: HardCriteria                      │
│   └── min_years_experience / required_education  │
│   └── required_certifications / required_skills  │
│ preferred_skills / domain                        │
└──────────────────────────────────────────────────┘
```

### 4.2 Derived Features (tính toán từ Profile)

```python
derived_features = {
    "total_years_experience": float,     # Tổng YoE (merged intervals, no gap)
    "banking_years_experience": float,   # YoE trong banking/finance companies
    "avg_tenure_years": float,           # Thời gian trung bình/job
    "education_level_num": int,          # 0=none, 2=bachelor, 3=master, 4=phd
    "has_management_experience": bool,   # Có "manager"/"lead" trong title
    "current_seniority": str,            # junior/mid/senior/manager/executive
}
```

---

## 5. GIAO DIỆN GIỮA CÁC THÀNH PHẦN

### 5.1 REST API Endpoints

| Method | Endpoint | Mô tả | Request | Response |
|---|---|---|---|---|
| POST | /api/tasks | Tạo task scraping | {keyword, max_profiles} | {task_id, status} |
| GET | /api/tasks | Danh sách tasks | - | list[TaskSummary] |
| GET | /api/tasks/{id} | Chi tiết task + logs | - | TaskDetail |
| GET | /api/tasks/{id}/profiles | Profiles đã scrape | - | list[LinkedInProfile] |
| POST | /api/tasks/{id}/otp | Submit OTP (2FA) | {otp_code} | {ok} |
| POST | /api/tasks/{id}/match | Run matching với JD | UploadFile (.txt/.docx) | MatchingResult |
| GET | /api/tasks/{id}/download | Download profiles JSON | - | FileResponse |

### 5.2 Internal Module Interfaces

```python
# Scraper → Profile Store (per-task JSON file)
LinkedInProfile  # Pydantic model, written via _streaming_write() on each profile

# Profile Store → Matching Engine
list[LinkedInProfile]  # Loaded from JSON, passed to pipeline.run()

# Matching Engine API response
{
    "matched": int,        # Profiles passed hard filter
    "rejected": int,       # Profiles rejected by hard filter
    "shortlist": [
        {
            "rank": 1,
            "name": "Nguyen Van A",
            "score": 87.5,
            "skills_match": 85.0,
            "experience_match": 90.0,
            "education_match": 80.0,
            "top_skills": ["Python", "TensorFlow", "LangChain"],
            "gaps": ["Kubernetes"],
            "reason": "Strong ML background with 5 years relevant experience"
        }
    ]
}
```

---

## 6. CÔNG NGHỆ VÀ HẠ TẦNG

### 6.1 Tech Stack

| Layer | Technology | Lý do lựa chọn |
|---|---|---|
| **Backend Framework** | Python 3.11 + FastAPI | Async support, auto Swagger docs, type hints |
| **Browser Automation** | Playwright (async) | Native async, `launch_persistent_context` support, active maintenance |
| **Session Persistence** | Playwright persistent context | Lưu toàn bộ browser state (cookies, localStorage) giữa các lần chạy |
| **Anti-Detection** | Custom STEALTH_SCRIPT | Mask webdriver, WebGL, Canvas fingerprint |
| **Bi-Encoder Model** | paraphrase-multilingual-MiniLM-L12-v2 | Multilingual (EN + VI), 384 dims, CPU-friendly, ~120MB |
| **Vector Search** | FAISS (IndexFlatIP) | Fast ANN search, no external service needed for prototype |
| **LLM** | Anthropic Claude Haiku | Low cost, fast, good JSON output, fallback gracefully |
| **Data Validation** | Pydantic v2 | Strong typing, auto validation |
| **Logging** | loguru | Structured logging, color output |
| **Progress Tracking** | tqdm | Progress bars cho evaluation |

### 6.2 Các quyết định kiến trúc quan trọng

| Quyết định | Lựa chọn | Lý do |
|---|---|---|
| Session management | Persistent Profile (not proxy rotation) | Stable "device identity" bền vững hơn; không cần proxy đắt tiền làm primary mechanism |
| UA strategy | Lock per profile (not rotate) | Thay đổi UA = LinkedIn phát hiện "thiết bị mới" → re-auth |
| Account concurrency | 1 task / account (lock-based) | Tránh concurrent sessions cùng tài khoản → trigger security alert |
| OTP handling | API callback (POST /otp) | HR submit OTP qua UI, bot chờ async → không block thread |
| Bi-encoder | SBERT multilingual | Hoạt động cho cả EN và VI profiles/JDs |
| Cross-encoder approach | LLM (not RoBERTa) | Holistic understanding, giải thích tốt hơn, dễ tùy chỉnh prompt |
| LLM model | Claude Haiku | 3-4x rẻ hơn GPT-4, JSON following tốt, fallback an toàn khi không có key |
| Vector store | FAISS (not Milvus) | Prototype: không cần external service; Production: migrate to Milvus |
| Pipeline singleton | Load models at startup | Tránh reload 120MB model mỗi API request |
| Proxy | Optional per-account | Supplement (không phải primary); không có geographic clustering |

### 6.3 Yêu cầu phần cứng

| Môi trường | CPU | RAM | Storage | GPU |
|---|---|---|---|---|
| Development | 4 cores | 8 GB | 10 GB | Không cần |
| Production (Prototype) | 8 cores | 16 GB | 50 GB | Không cần (CPU-only) |
| Production (Scale) | 16 cores | 32 GB | 200 GB | Tùy chọn (tăng tốc embed) |

### 6.4 Cấu hình .env

```bash
# LinkedIn accounts (N accounts = N parallel tasks)
LINKEDIN_EMAIL_1=recruiter1@gmail.com
LINKEDIN_PASSWORD_1=your_password
CHROME_PROFILE_DIR_1=/opt/bot_profiles/acc1   # Persistent profile dir
PROXY_HOST_1=proxy.provider.com               # Optional
PROXY_PORT_1=8000
PROXY_USERNAME_1=user
PROXY_PASSWORD_1=pass

LINKEDIN_EMAIL_2=recruiter2@gmail.com
LINKEDIN_PASSWORD_2=...
CHROME_PROFILE_DIR_2=/opt/bot_profiles/acc2

# LLM (optional – system works without this)
ANTHROPIC_API_KEY=sk-ant-...

# Scraper config
MAX_PROFILES_PER_SESSION=30
```

---

## 7. KẾ HOẠCH TRIỂN KHAI

### 7.1 Phân chia phase

| Phase | Module | Thời gian | Deliverable |
|---|---|---|---|
| Phase 1 | Scraper Prototype | 1-2 tuần | Playwright bot với persistent profile, stealth, human simulation |
| Phase 2 | Matching Engine | 1-2 tuần | 4-stage pipeline, FastAPI, evaluation script |
| Phase 3 | Credibility Filter | 1 tuần | 3-tier credibility scoring |
| Phase 4 | Integration & Eval | 1 tuần | End-to-end demo, evaluation report |

### 7.2 Chiến lược kiểm thử

| Loại test | Mô tả | Tool |
|---|---|---|
| Unit test | Mỗi stage (hard_filter, bi_encoder, cross_encoder) | pytest |
| Integration test | Full pipeline với mock profiles | pytest-asyncio |
| Scraper mock test | `mock_mode=True` – không cần LinkedIn account | Builtin mock |
| Evaluation | Offline metrics trên 54 JDs × 540 candidates | run_evaluation.py |
| End-to-end live | Scrape → Match → Shortlist với JD thật | Manual |

### 7.3 Setup và Deployment

```bash
# Cài đặt dependencies
pip install -r requirements.txt
playwright install chromium

# Cấu hình
cp .env.example .env
# Điền accounts, chrome_profile_dirs, optional proxy, optional ANTHROPIC_API_KEY

# Lần đầu tiên: export cookie từ browser thật
# (Dùng Cookie Editor extension → export → .cookies_{email}.json)
# Hệ thống sẽ seed vào persistent profile, sau đó tự maintain

# Khởi động server
uvicorn server:app --host 0.0.0.0 --port 8000

# Chạy evaluation
python evaluation/run_evaluation.py --output evaluation/results.json
```

---

*Tài liệu này là bản Draft v1.0. Kiến trúc có thể thay đổi trong quá trình phát triển.*
