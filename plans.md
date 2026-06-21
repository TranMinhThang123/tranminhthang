# Techcombank Take-Home Assignment: Recruitment AI System

## Context

Thiết kế hệ thống tuyển dụng AI cho ngân hàng gồm 3 thành phần:
1. **LinkedIn Scraper Engine** – Thu thập dữ liệu ứng viên tự động
2. **Job Matching Engine** – Tính điểm phù hợp giữa JD và hồ sơ ứng viên
3. **Anti-Match & Profile Credibility Filter** – Lọc ứng viên không phù hợp, phát hiện profile bị thổi phồng

Mục tiêu: Lựa chọn phương án **tối ưu nhất**, có lý do rõ ràng, và xây dựng prototype hoàn chỉnh kèm chiến lược đánh giá hệ thống.

---

## PART 1: LINKEDIN DATA SCRAPER

### Survey các phương pháp hiện có

| Phương pháp | Mô tả | Thành công | Chi phí | Độ phức tạp | Rủi ro |
|---|---|---|---|---|---|
| **Selenium + undetected-chromedriver** | Patch ChromeDriver để ẩn automation markers | 10–20% | Thấp | Thấp | Rất cao |
| **Puppeteer-Extra + Datacenter Proxy** | Stealth plugin + IP xoay vòng datacenter | 15–30% | $50–200/tháng | Trung bình | Cao |
| **Playwright Stealth + Residential Proxy** | Browser stealth + IP dân cư thật | 60–75% | $400–800/tháng | Cao | Trung bình |
| **Multi-account Warm-up + Residential** | Nhiều tài khoản đã "ấm" + proxy dân cư xoay | 70–85% | $500–1000/tháng | Rất cao | Thấp-Trung bình |
| **LinkedIn Official API** | Talent API chính thức của LinkedIn | 95%+ | $4000+/năm | Thấp | Rất thấp |
| **Data Broker (Clearbit/Apollo)** | Mua dữ liệu từ nhà cung cấp có phép | 90%+ | $0.01–0.10/profile | Thấp | Rất thấp |

### LinkedIn Anti-Scraping Mechanisms (cần vượt qua)

LinkedIn sử dụng **5 tầng phòng thủ**:
1. **IP-Level Detection**: ASN lookup, datacenter IP blacklist, geolocation anomaly
2. **Browser Fingerprinting**: WebGL, Canvas, Font rendering, navigator.webdriver
3. **Behavioral Analysis (ML)**: Scroll velocity, click patterns, request timing, view-per-hour
4. **Session Intelligence**: Cookie consistency, localStorage, browser profile continuity
5. **Account-Level Scoring**: Account age, historical activity, verification status

### ✅ Phương án tối ưu: Playwright Stealth + Residential Proxy + Human Behavior Simulation

**Lý do lựa chọn:**
- **Không dùng API bên thứ ba** (đúng yêu cầu đề bài)
- Playwright có ecosystem tốt hơn Selenium, hỗ trợ async native, nhiều browser
- Residential proxy là yêu cầu bắt buộc vì LinkedIn block 85%+ datacenter IPs
- Human behavior simulation giải quyết lớp ML behavioral analysis của LinkedIn
- Đây là tiêu chuẩn state-of-the-art năm 2024-2025 trong production

**Ưu điểm so với các phương pháp khác:**
- Tỷ lệ thành công 60-75% vs 10-20% với undetected-chromedriver đơn thuần
- Không phụ thuộc data broker (tươi hơn, linh hoạt hơn)
- Có thể tùy chỉnh data fields theo nhu cầu cụ thể
- Cost-effective so với Official API ($800/tháng vs $4000/năm)

**Nhược điểm:**
- Account burnout sau 1-2 tháng nếu không quản lý tốt
- Infrastructure phức tạp hơn các giải pháp đơn giản
- Không 100% stable — cần monitoring liên tục

### Kiến trúc kỹ thuật

```
┌─────────────────────────────────────────────────────────────────┐
│                    LINKEDIN SCRAPER ENGINE                       │
├─────────────────────────────────────────────────────────────────┤
│                                                                   │
│  ┌──────────────────────────────────────────────────────────┐   │
│  │  LAYER 1: BROWSER AUTOMATION (Playwright + Stealth)      │   │
│  │  - playwright-stealth plugin (disable navigator.webdriver)│   │
│  │  - WebGL/Canvas fingerprint spoofing                      │   │
│  │  - User-Agent rotation (Chrome 120-130 realistic)        │   │
│  │  - headless=new mode (Chrome 112+)                        │   │
│  └──────────────────────┬───────────────────────────────────┘   │
│                          │                                        │
│  ┌──────────────────────▼───────────────────────────────────┐   │
│  │  LAYER 2: PROXY INFRASTRUCTURE                           │   │
│  │  - Residential proxies (60%): Bright Data / Oxylabs     │   │
│  │  - 3-5 geographic clusters (giả lập recruiter thật)     │   │
│  │  - Rotation: 30-45 phút/cluster                          │   │
│  │  - Datacenter proxies (40%): chỉ cho search phase       │   │
│  └──────────────────────┬───────────────────────────────────┘   │
│                          │                                        │
│  ┌──────────────────────▼───────────────────────────────────┐   │
│  │  LAYER 3: HUMAN BEHAVIOR SIMULATION                      │   │
│  │  - Delay: 2-5s giữa profiles + random jitter ±30-50%    │   │
│  │  - Session structure: 15-40 profiles/session, 2-4h      │   │
│  │  - Break: 30-120 phút giữa sessions                     │   │
│  │  - Scroll patterns: Bezier curves, realistic velocity    │   │
│  │  - Mouse: Bezier movement, hover before click            │   │
│  │  - Typing: 50-150ms/keystroke delay                      │   │
│  └──────────────────────┬───────────────────────────────────┘   │
│                          │                                        │
│  ┌──────────────────────▼───────────────────────────────────┐   │
│  │  LAYER 4: SESSION & ACCOUNT MANAGEMENT                   │   │
│  │  - Persistent browser profiles (cookies + localStorage)  │   │
│  │  - Account warm-up: 3-7 ngày trước khi scrape thật      │   │
│  │  - Account pool: 5-10 tài khoản rotating                 │   │
│  │  - Health monitoring: 403/429 detection → auto rotate    │   │
│  └──────────────────────┬───────────────────────────────────┘   │
│                          │                                        │
│  ┌──────────────────────▼───────────────────────────────────┐   │
│  │  DATA EXTRACTION MODULE                                   │   │
│  │  Extracted fields:                                        │   │
│  │  - Full Name (họ tên)                                    │   │
│  │  - Current Title (vị trí hiện tại)                       │   │
│  │  - Current Company (công ty hiện tại)                    │   │
│  │  - Work History (lịch sử làm việc: title, company, dates)│   │
│  │  - Skills + Endorsement counts                           │   │
│  │  - Education (degree, institution, graduation year)      │   │
│  └──────────────────────┬───────────────────────────────────┘   │
│                          │                                        │
│  ┌──────────────────────▼───────────────────────────────────┐   │
│  │  DATA PIPELINE                                           │   │
│  │  - Raw HTML → BeautifulSoup/Playwright → JSON schema    │   │
│  │  - Validation: schema check, field completeness          │   │
│  │  - Storage: PostgreSQL (structured) + MongoDB (raw)      │   │
│  │  - Rate limit: Redis-based distributed rate limiter      │   │
│  └──────────────────────────────────────────────────────────┘   │
│                                                                   │
└─────────────────────────────────────────────────────────────────┘
```

### 3 Giải pháp kỹ thuật chính cho Anti-Scraping (theo yêu cầu đề)

**Giải pháp 1: Residential Proxy Rotation với Geographic Clustering**
- Sử dụng IP dân cư thật (không phải datacenter)
- Phân cụm theo địa lý: 3-5 thành phố phù hợp với vị trí recruiter
- Rotation policy: thay IP sau 30-45 phút hoặc sau 15-25 profile views
- Tại sao hiệu quả: LinkedIn không thể phân biệt với user thật về mặt IP

**Giải pháp 2: Browser Fingerprint Masking (Multi-layer)**
- Playwright-Stealth: vô hiệu hóa `navigator.webdriver` detection
- WebGL fingerprint spoofing: trả về GPU info ngẫu nhiên nhưng nhất quán
- Canvas fingerprinting evasion: thêm pixel noise nhỏ
- User-Agent thực tế: Chrome 120-130 với OS matching với proxy location
- Tại sao hiệu quả: vượt qua Distil Networks, Imperva, Cloudflare IUAM

**Giải pháp 3: Behavioral Pattern Simulation với Adaptive Rate Limiting**
- Delay ngẫu nhiên theo Gaussian distribution (mean=3s, std=1s)
- Session structure giống human: 20-35 profiles → break 30-45 phút
- Scroll simulation: velocity 300-700px/s, dừng ngẫu nhiên để "đọc"
- Mouse movement: Bezier curves, không phải đường thẳng
- Daily pattern: hoạt động 8h-18h theo timezone của proxy cluster
- Tại sao hiệu quả: vượt qua ML behavioral analysis của LinkedIn

### Prototype Plan

**Tech Stack:**
- `playwright` + `playwright-stealth` (Python)
- `rotating-proxy-middleware` hoặc custom proxy rotation
- `fake-useragent` cho UA rotation
- `redis` cho distributed rate limiting
- `postgresql` + `sqlalchemy` cho data storage
- `pydantic` cho data validation

**Files cần tạo:**
```
scraper/
├── core/
│   ├── browser.py          # Playwright setup + stealth config
│   ├── proxy_manager.py    # Residential proxy rotation logic
│   ├── session_manager.py  # Cookie/profile persistence
│   └── rate_limiter.py     # Redis-based adaptive rate limiter
├── extractors/
│   ├── profile_extractor.py  # Parse LinkedIn profile HTML
│   ├── search_extractor.py   # Parse search results
│   └── data_models.py        # Pydantic schemas
├── behavior/
│   ├── human_simulator.py    # Mouse/scroll/typing simulation
│   └── session_planner.py    # Plan realistic session structure
├── pipeline/
│   ├── orchestrator.py     # Main scraping orchestration
│   └── data_pipeline.py    # ETL to database
└── main.py
```

---

## PART 2: JOB MATCHING ENGINE

### Survey các phương pháp hiện có

| Phương pháp | Accuracy | Latency | Scalability | Explainability | Banking Fit |
|---|---|---|---|---|---|
| **TF-IDF + Cosine Similarity** | 2/5 | 1ms | Excellent | Excellent | ⭐⭐ Baseline only |
| **Word2Vec/GloVe** | 2.5/5 | 5ms | Good | Fair | ⭐⭐ Deprecated |
| **Bi-Encoder (Sentence-BERT)** | 3.5/5 | 10-20ms | Excellent | Fair | ⭐⭐⭐⭐ Stage 1 |
| **Cross-Encoder (RoBERTa)** | 4.5/5 | 500ms-1s | Good | Good | ⭐⭐⭐⭐⭐ Stage 2 |
| **NER + Ontology (ESCO)** | 4/5 | 100-200ms | Good | Excellent | ⭐⭐⭐⭐ Feature extraction |
| **LLM (GPT-4/Claude)** | 4.5/5 | 2-5s | Limited | Excellent | ⭐⭐⭐⭐ Final verification |
| **Hybrid Multi-Stage Pipeline** | 4.8/5 | 1.5-2s total | Excellent | Excellent | ⭐⭐⭐⭐⭐ **TỐI ƯU** |

### ✅ Phương án tối ưu: Hybrid 4-Stage Pipeline

**Lý do lựa chọn:**
- **Single-method không đủ**: Bi-encoder nhanh nhưng kém chính xác 5-10%; Cross-encoder chính xác nhưng không scale; LLM đắt khi dùng cho toàn bộ pool
- **Phân tầng theo chi phí**: Tầng đầu (rẻ + nhanh) loại bỏ 80-90% ứng viên không phù hợp; tầng sau (đắt + chính xác) áp dụng cho top-K còn lại
- **Đáp ứng yêu cầu banking**: Cần explainability (SHAP), cần hard-criteria filtering, cần compliance audit trail
- **Evidence từ nghiên cứu**: Resume2Vec (2025) cho thấy BERT-based matching cải thiện 15.85% vs ATS truyền thống; Cross-encoder outperform bi-encoder 5-10 nDCG points

**Ưu điểm so với phương pháp đơn:**
- TF-IDF đơn: không hiểu ngữ nghĩa ("Risk Manager" ≠ "Risk Assessment Lead" với TF-IDF)
- Bi-encoder đơn: bỏ lỡ tương tác chi tiết giữa JD và profile
- LLM đơn: $10-21/1000 ứng viên, không scale cho pool lớn
- Hybrid: cost per candidate giảm 90% vs LLM-only, accuracy gần bằng

**Nhược điểm:**
- Engineering complexity cao hơn
- Cần fine-tuning cho domain banking/finance
- Yêu cầu vector database infrastructure

### Kiến trúc: 4-Stage Matching Pipeline

```
JD (plain text) ──────────────────────────────────────┐
                                                        │
LinkedIn Profiles (structured JSON) ──────────────────┐│
                                                        ││
┌───────────────────────────────────────────────────────▼▼─────┐
│               STAGE 0: DATA NORMALIZATION                     │
│  JD Processing:                                               │
│  - NER: extract skills, years_exp, certs, edu requirements   │
│  - Hard criteria: parse "must have", "required", "minimum"   │
│  - Domain terms: map to ESCO financial ontology              │
│                                                               │
│  Profile Processing:                                          │
│  - Serialize structured fields → text narrative               │
│  - Skills: normalize via ESCO ontology                        │
│  - Timeline: compute YoE per domain                          │
│  - Generate: [Skills text] + [Experience text] + [Edu text]  │
└──────────────────────────┬────────────────────────────────────┘
                            │
┌──────────────────────────▼────────────────────────────────────┐
│  STAGE 1: HARD CRITERIA FILTER (Binary Pass/Fail)            │
│  - Years of experience: min threshold                         │
│  - Required certifications: CFA/FRM/CPA check                │
│  - Education: degree level requirement                        │
│  - Regulatory: OFAC, bad actor screening                     │
│  Output: Eliminated ~40-60% candidates instantly             │
└──────────────────────────┬────────────────────────────────────┘
                            │
┌──────────────────────────▼────────────────────────────────────┐
│  STAGE 2: BI-ENCODER RETRIEVAL (Fast Semantic Ranking)       │
│  Model: sentence-transformers/all-MiniLM-L6-v2 (384D)        │
│  - Encode JD → query vector                                   │
│  - Candidates pre-encoded → stored in Milvus/FAISS           │
│  - ANN search: cosine similarity top-K retrieval             │
│  - Latency: <100ms for 100K candidates                        │
│  Output: Top-100 to 200 candidates ranked by semantic sim.   │
└──────────────────────────┬────────────────────────────────────┘
                            │
┌──────────────────────────▼────────────────────────────────────┐
│  STAGE 3: CROSS-ENCODER RERANKING (High Accuracy Scoring)    │
│  Model: cross-encoder/ms-marco-MiniLM-L-6-v2                 │
│  (hoặc fine-tuned RoBERTa trên finance corpus)                │
│  - Encode (JD, Candidate) pair together                       │
│  - Compute fine-grained compatibility score                   │
│  - Section-by-section weighted scoring:                       │
│    • Technical Skills Match: 35%                              │
│    • Relevant Experience: 30%                                 │
│    • Education Fit: 15%                                       │
│    • Certifications: 12%                                      │
│    • Career Trajectory: 8%                                    │
│  - Latency: ~500ms for top 100                               │
│  Output: Top-20 candidates with detailed sub-scores          │
└──────────────────────────┬────────────────────────────────────┘
                            │
┌──────────────────────────▼────────────────────────────────────┐
│  STAGE 4: LLM VERIFICATION + EXPLAINABILITY (Top-10 only)    │
│  Model: claude-sonnet-4-6 (Claude API)                        │
│  - Narrative assessment: culture fit, growth potential        │
│  - SHAP feature importance: top 3 matching drivers           │
│  - Gap analysis: what JD requires that candidate lacks       │
│  - Confidence score per subsection                            │
│  - Cost: ~$0.005-0.01 per candidate (top-10 only)           │
│  Output: Ranked shortlist with full explainability           │
└────────────────────────────────────────────────────────────────┘
```

### Xử lý hai nguồn dữ liệu không đồng nhất

**Vấn đề cốt lõi**: JD là unstructured plain text; Profile là structured JSON

**Giải pháp normalization:**
```python
# Profile → Text Narrative
def profile_to_text(profile: LinkedInProfile) -> str:
    sections = []
    # Skills section (weight: 35%)
    skills_text = "Skills: " + ", ".join(
        f"{s.name} ({s.endorsements} endorsements)" 
        for s in profile.skills
    )
    # Experience section (weight: 30%)
    exp_text = "Experience: " + "; ".join(
        f"{e.title} at {e.company} ({e.duration_years:.1f}y): {e.description}"
        for e in profile.experience
    )
    # Education + Certs (weight: 27%)
    edu_text = f"Education: {profile.education}"
    cert_text = f"Certifications: {', '.join(profile.certifications)}"
    
    return f"{skills_text}\n{exp_text}\n{edu_text}\n{cert_text}"
```

**Finance Domain Adaptation:**
- FinBERT hoặc fine-tune Sentence-BERT trên finance corpus
- Financial term synonymy: "risk management" ↔ "risk assessment" ↔ "risk control"
- Certification ontology: CFA Level 1/2/3, FRM Part 1/2, CAMS, CPA, Series 7

### Files cần tạo

```
matcher/
├── normalizer/
│   ├── jd_parser.py          # JD NER + hard criteria extraction
│   ├── profile_normalizer.py # Profile JSON → text narrative
│   └── esco_mapper.py        # Map skills to ESCO ontology
├── stages/
│   ├── hard_filter.py        # Stage 1: binary pass/fail
│   ├── bi_encoder.py         # Stage 2: fast retrieval
│   ├── cross_encoder.py      # Stage 3: accurate reranking
│   └── llm_verifier.py       # Stage 4: LLM + explainability
├── scoring/
│   ├── weighted_scorer.py    # Multi-criteria weighted scoring
│   ├── shap_explainer.py     # SHAP feature importance
│   └── confidence.py         # Per-subsection confidence scores
├── models/
│   ├── data_models.py        # JD, Profile, MatchResult schemas
│   └── vector_store.py       # Milvus/FAISS interface
└── pipeline.py               # Orchestrate all 4 stages
```

---

## PART 3: ANTI-MATCH & PROFILE CREDIBILITY FILTER

### Survey các phương pháp hiện có

| Phương pháp | Mô tả | Accuracy | Chi phí | Interpretability |
|---|---|---|---|---|
| **Temporal Check (Date Logic)** | Phát hiện overlap dates, gaps, seniority regression | Cao | Thấp | Rất cao |
| **Buzzword Density Analysis** | TF-IDF so với baseline corpus | Trung bình | Thấp | Cao |
| **Skill-Job Embedding Alignment** | BERT similarity giữa skills và job descriptions | Cao | Trung bình | Trung bình |
| **NLI Contradiction Detection** | RoBERTa-NLI phát hiện mâu thuẫn logic | Cao | Trung bình | Cao |
| **Title-Description Semantic Check** | Embedding similarity: title vs description | Cao | Trung bình | Cao |
| **LLM Authenticity Scoring** | Claude/GPT judge profile credibility | Rất cao | Cao | Rất cao |
| **Multi-layer Composite Score** | Kết hợp tất cả | Rất cao | Trung bình | Rất cao |

### ✅ Phương án tối ưu: 3-Tier Multi-layer Credibility Filter

**Lý do lựa chọn:**
- Không có single method nào đủ mạnh để xử lý toàn bộ "profile washing" patterns
- Rule-based (Tier 1) loại ngay ~20% red flag rõ ràng với zero cost
- Semantic methods (Tier 2) bắt được inconsistency tinh tế hơn mà rule-based bỏ qua
- LLM (Tier 3) chỉ dùng cho top candidates để minimize cost, maximizes interpretation
- Banking context đặc biệt: false negative (bỏ sót bad actor) nguy hiểm hơn false positive

**Ưu điểm so với các phương pháp đơn:**
- Buzzword detection đơn: high false positive rate, không đủ cho banking compliance
- NLI đơn: cần training data, expensive, có thể miss rule-based patterns
- LLM đơn: $10-21/1000 candidates, không scale
- Multi-layer: accuracy tốt nhất, cost efficient, audit trail đầy đủ

### Kiến trúc: 3-Tier Credibility Filter

```
LinkedIn Profile (structured)
            │
┌───────────▼────────────────────────────────────────────────────┐
│  TIER 1: HARD RULES (Fast, Zero-Cost)                         │
│                                                                 │
│  1.1 Temporal Consistency                                       │
│  - Date overlap detection (2 jobs cùng lúc, không hợp lệ)    │
│  - Impossible timeline: graduation_year > first_job_year       │
│  - Seniority regression: VP → Intern (red flag)               │
│                                                                 │
│  1.2 Structural Anomaly Detection                              │
│  - Skill count anomaly: >30 skills với <3 năm kinh nghiệm    │
│  - Identical description across multiple job entries           │
│  - Missing critical info for seniority level (no team size)   │
│                                                                 │
│  1.3 Banking Hard-Excludes                                     │
│  - Keyword blacklist: regulatory violations, compliance breach │
│  - OFAC/sanctions screening (simulated without real API)      │
│  - Competitor conflict detection                               │
│                                                                 │
│  Output: RED FLAG score increment per violation (+15 pts each)│
│  Threshold: score >45 → HARD_REJECT immediately               │
└───────────────────────────┬────────────────────────────────────┘
                             │ (passed Tier 1)
┌───────────────────────────▼────────────────────────────────────┐
│  TIER 2: SEMANTIC CROSS-VALIDATION (NLP Methods)              │
│                                                                 │
│  2.1 Title ↔ Job Description Consistency                       │
│  - Embed job_title và description của từng role               │
│  - Cosine similarity threshold: <0.35 → inconsistency flag    │
│  - Example: "VP Sales" với description chỉ mention "reported  │
│    to manager" = inconsistent seniority                        │
│                                                                 │
│  2.2 Skills ↔ Work History Cross-validation                   │
│  - For each endorsed skill: check if appears in job desc      │
│  - Skill-job alignment score (BERT cosine sim)                │
│  - Anomaly: 30 skills claimed but <5 verifiable in job desc  │
│                                                                 │
│  2.3 Skill Endorsement Plausibility                           │
│  - Infer required skill level from job description complexity │
│  - Tenure-to-skill-depth ratio: 6 months ≠ "Expert" in ML   │
│  - Finance-specific: "FRM Expert" requires GARP membership    │
│                                                                 │
│  2.4 Buzzword Density vs Industry Baseline                     │
│  - TF-IDF vs finance industry corpus                          │
│  - Flag profiles với buzzword ratio > 2 standard deviations  │
│  - Terms: "blockchain expert", "AI specialist", "visionary"   │
│  - Detect template reuse: copy-paste patterns across entries  │
│                                                                 │
│  Output: Credibility score (0-100) với breakdown per check    │
│  Threshold: score <55 → REVIEW, score <35 → SOFT_REJECT      │
└───────────────────────────┬────────────────────────────────────┘
                             │ (passed Tier 2, score 55-100)
┌───────────────────────────▼────────────────────────────────────┐
│  TIER 3: LLM DEEP ANALYSIS (Top candidates only)              │
│  Model: Claude API (claude-sonnet-4-6)                         │
│                                                                 │
│  System prompt: "Bạn là chuyên gia tuyển dụng ngân hàng cao   │
│  cấp. Phân tích profile sau để tìm 'bản chất thật' của ứng    │
│  viên..."                                                       │
│                                                                 │
│  Chain-of-thought evaluation:                                   │
│  1. Title-Description Alignment: có hợp lý không?             │
│  2. Skill-Experience Coherence: skills có được chứng minh?    │
│  3. Career Narrative Consistency: career path có logic?        │
│  4. Buzzword vs Substance ratio: claims có được backup?        │
│  5. True Profile Nature: đây thật sự là ai?                   │
│                                                                 │
│  Output JSON:                                                   │
│  {                                                              │
│    "true_nature": "Mid-level analyst claiming VP level",       │
│    "credibility_score": 42,                                     │
│    "red_flags": ["Title-Description mismatch", "..."],        │
│    "verdict": "REJECT" | "REVIEW" | "ACCEPT"                  │
│  }                                                              │
│                                                                 │
│  Cost: ~$0.01-0.03 per profile (chỉ top 20-50 candidates)    │
└────────────────────────────────────────────────────────────────┘
```

### Composite Credibility Score Formula

```python
def compute_credibility_score(profile: LinkedInProfile) -> CredibilityResult:
    scores = {}
    
    # Tier 1 checks (binary violations)
    temporal_penalty = detect_temporal_anomalies(profile) * 15  # per violation
    structural_penalty = detect_structural_anomalies(profile) * 15
    hard_exclude = check_hard_excludes(profile)  # True/False
    
    if hard_exclude:
        return CredibilityResult(score=0, verdict="HARD_REJECT")
    
    base_score = 100 - temporal_penalty - structural_penalty
    
    # Tier 2 checks (continuous scores 0-1)
    scores['title_desc_alignment'] = compute_title_desc_sim(profile)     # weight 25%
    scores['skill_job_alignment'] = compute_skill_job_sim(profile)        # weight 25%
    scores['endorsement_plausibility'] = check_endorsement_depth(profile) # weight 20%
    scores['buzzword_ratio'] = compute_buzzword_score(profile)            # weight 15%
    scores['career_coherence'] = check_career_progression(profile)        # weight 15%
    
    semantic_score = (
        scores['title_desc_alignment'] * 0.25 +
        scores['skill_job_alignment'] * 0.25 +
        scores['endorsement_plausibility'] * 0.20 +
        scores['buzzword_ratio'] * 0.15 +
        scores['career_coherence'] * 0.15
    ) * 100
    
    final_score = base_score * 0.4 + semantic_score * 0.6
    
    if final_score < 35:
        verdict = "SOFT_REJECT"
    elif final_score < 55:
        verdict = "REVIEW"
    else:
        verdict = "ACCEPT_TO_MATCHING"
    
    return CredibilityResult(score=final_score, scores=scores, verdict=verdict)
```

### Files cần tạo

```
credibility_filter/
├── tier1/
│   ├── temporal_checker.py    # Date overlap, seniority regression
│   ├── structural_checker.py  # Anomaly detection, template copy
│   └── hard_excludes.py       # Blacklist, OFAC sim, competitor check
├── tier2/
│   ├── title_desc_aligner.py  # Title ↔ JD semantic similarity
│   ├── skill_validator.py     # Skills ↔ Work history cross-check
│   ├── endorsement_checker.py # Skill depth vs tenure validation
│   └── buzzword_detector.py   # TF-IDF buzzword ratio analysis
├── tier3/
│   └── llm_judge.py           # Claude API deep analysis (top candidates)
├── composite_scorer.py        # Weighted combination of all tiers
└── models.py                  # CredibilityResult, verdicts schemas
```

---

## EVALUATION STRATEGY

### 1. Đánh giá công bằng nhất

#### 1.1 LinkedIn Scraper Evaluation

| Metric | Cách đo | Target |
|---|---|---|
| **Extraction Success Rate** | % profiles successfully scraped / total attempted | >70% |
| **Field Completeness** | % required fields (6 fields) successfully extracted per profile | >90% |
| **Data Accuracy** | Manual spot-check: 50 profiles, compare scraped vs actual | >95% |
| **Session Duration before Block** | Trung bình số profiles trước khi bị block/suspend | >25 profiles/session |
| **Account Lifespan** | Số ngày tài khoản hoạt động trước khi bị suspend | >30 ngày |
| **Anti-Detection Bypass Rate** | % requests không bị 403/429/CAPTCHA | >80% |

**Protocol đánh giá công bằng:**
- Test với 3 loại keyword: technical ("Data Scientist"), management ("Risk Manager"), niche ("AML Specialist")
- Test trên 3 thời điểm trong ngày (sáng/chiều/tối) với timezone giả lập
- Đo không có/có từng layer stealth để isolate contribution của mỗi giải pháp
- A/B test: residential vs datacenter proxy để so sánh trực tiếp

#### 1.2 Job Matching Engine Evaluation

**Offline Metrics (trên dataset có ground truth):**

| Metric | Công thức | Target | Ý nghĩa |
|---|---|---|---|
| **nDCG@10** | Normalized Discounted Cumulative Gain | >0.80 | Ranking quality tổng thể |
| **MRR (Mean Reciprocal Rank)** | 1/rank của relevant candidate đầu tiên | >0.75 | Candidate tốt nhất có top-ranked không? |
| **Precision@5** | % relevant trong top-5 results | >0.80 | Top-5 có tốt không? |
| **Recall@20** | % qualified candidates được tìm thấy trong top-20 | >0.85 | Không bỏ sót ứng viên tốt |

**Dataset tạo ground truth:**
- Thu thập 100 JDs banking thật (từ Techcombank, MB Bank, BIDV careers pages)
- Thu thập 500 profiles ứng viên thật (LinkedIn public profiles)
- Nhờ 3 HR chuyên nghiệp banking đánh giá: relevant/irrelevant cho từng JD-Profile pair
- Cohen's Kappa coefficient >0.7 để đảm bảo agreement giữa annotators

**Ablation Study** (đo contribution của từng stage):

| Configuration | nDCG@10 | Latency | Cost |
|---|---|---|---|
| TF-IDF baseline | x | fastest | $0 |
| + Bi-encoder only | x+Δ1 | +20ms | $0 |
| + Cross-encoder | x+Δ2 | +500ms | $0 |
| + LLM (full pipeline) | x+Δ3 | +2s | $0.01/cand |

**Online Metrics (nếu deploy thật):**
- Recruiter acceptance rate: % candidates shortlisted thật sự được interview
- Time-to-hire: so sánh vs baseline (manual screening)
- Diversity metrics: adverse impact ratio >0.8

#### 1.3 Profile Credibility Filter Evaluation

| Metric | Cách đo | Target |
|---|---|---|
| **Precision (reject)** | % profiles rejected đúng là truly overinflated | >80% |
| **Recall (reject)** | % overinflated profiles bị phát hiện | >75% |
| **False Positive Rate** | % profiles genuine bị reject nhầm | <10% |
| **F1-Score** | Harmonic mean of Precision & Recall | >0.77 |

**Ground truth construction:**
- Thu thập 200 LinkedIn profiles từ các domain khác nhau
- 3 HR experts rate: "profile genuine" / "profile inflated" / "uncertain"
- Cross-validate với actual interview performance nếu có data lịch sử

### 2. Đánh giá tính hiệu quả thực tế (User-centric)

**Scenario A: End-to-End Simulation**
```
1. Dùng 5 JDs thật từ Techcombank (Data Scientist, Risk Manager, 
   Compliance Officer, Credit Analyst, IT Auditor)
2. Pool: 200 profiles ứng viên thật (scraped + mocked)
3. Chạy toàn bộ pipeline (Scraper → Filter → Matching)
4. So sánh output ranking với đánh giá của HR chuyên nghiệp
5. Đo: top-5 overlap, false rejection rate, time saved
```

**Scenario B: Recruiter Experience (User Study)**
- Cho 2 HR recruiter dùng hệ thống vs manual screening
- Đo: time per screening decision, confidence in decisions, shortlist quality
- Survey: usefulness, explainability, trust

**Scenario C: Edge Cases Testing**
- Profile "hoàn hảo" nhưng không phù hợp JD → phải reject
- Profile với buzzword nặng nhưng genuine → không reject nhầm
- Profile với career gap hợp lý (maternity leave, MBA) → không flag sai
- Profile với chứng chỉ chưa verify → flag để review thay vì auto-reject

**Scenario D: Comparative Analysis**
- So sánh hệ thống với: (a) manual HR screening, (b) simple keyword matching ATS
- Metrics: time, accuracy, false rejection rate, candidate experience

---

## IMPLEMENTATION PLAN

### Phase 1: Scraper Prototype (Tuần 1-2)
- [ ] Setup Playwright + stealth config
- [ ] Implement proxy rotation module (simulated nếu không có real proxies)
- [ ] Human behavior simulation (delays, scroll, mouse)
- [ ] Profile data extractor (6 required fields)
- [ ] Session + cookie persistence
- [ ] Basic error handling + health monitoring
- [ ] Unit tests + integration tests

### Phase 2: Matching Engine (Tuần 2-3)
- [ ] JD parser: NER + hard criteria extraction (spaCy)
- [ ] Profile normalizer: JSON → text narrative
- [ ] Stage 1 hard filter implementation
- [ ] Stage 2 bi-encoder (sentence-transformers, FAISS/Milvus)
- [ ] Stage 3 cross-encoder reranking
- [ ] Stage 4 LLM integration (Claude API)
- [ ] Weighted scoring + SHAP explainability
- [ ] REST API wrapper (FastAPI)

### Phase 3: Credibility Filter (Tuần 3)
- [ ] Tier 1: Temporal checker + structural anomaly + hard excludes
- [ ] Tier 2: Title-desc aligner, skill validator, buzzword detector
- [ ] Tier 3: LLM judge module (Claude API)
- [ ] Composite credibility scorer
- [ ] Integration với matching pipeline

### Phase 4: Evaluation + Demo (Tuần 4)
- [ ] Prepare evaluation dataset (mock data nếu cần)
- [ ] Run offline metrics: nDCG, MRR, Precision/Recall
- [ ] Ablation study cho matching engine
- [ ] End-to-end simulation với Techcombank JDs
- [ ] Demo notebook / Streamlit UI
- [ ] Documentation: README, architecture diagram, methodology write-up

### Tech Stack tổng hợp

```
Backend:        Python 3.11+, FastAPI
NLP/ML:         sentence-transformers, spaCy, transformers (HuggingFace)
Vector Store:   FAISS (local prototype) → Milvus (production)
LLM:            Claude API (claude-sonnet-4-6)
Browser:        playwright + playwright-stealth
Database:       PostgreSQL (profiles) + Redis (rate limiting)
Explainability: SHAP
Testing:        pytest, pytest-asyncio
UI Demo:        Streamlit
```

### Deliverables

1. **Code**: GitHub repo với 3 modules hoàn chỉnh
2. **Demo**: Streamlit app chạy được với mock LinkedIn data
3. **Write-up**: Document giải thích methodology, lý do lựa chọn, trade-offs
4. **Evaluation Report**: Offline metrics + scenario-based evaluation results
5. **Architecture Diagram**: Visual flow của toàn bộ system

---

## KEY DESIGN DECISIONS SUMMARY

| Decision | Choice | Rationale |
|---|---|---|
| Scraper automation | Playwright (not Selenium) | Better async support, faster, active maintenance |
| Anti-detection | Residential proxy (not datacenter) | LinkedIn blocks 85%+ datacenter IPs |
| Matching Stage 1 | Bi-encoder (not TF-IDF) | Semantic understanding critical for finance domain |
| Matching Stage 2 | Cross-encoder (not bi-encoder only) | 5-10 nDCG points better accuracy for reranking |
| LLM model | Claude Sonnet 4.6 | Better for long professional text analysis |
| Credibility approach | Multi-layer (not single NLI) | Banking context: no single method sufficient |
| Explainability | SHAP (not attention only) | Regulatory compliance requires audit trail |
| Vector store | FAISS → Milvus | FAISS for prototype speed, Milvus for production scale |
