# TÀI LIỆU TRIỂN KHAI ĐÁNH GIÁ
## Hệ thống AI Tuyển dụng – LinkedIn Scraper & Job Matching Engine Evaluation

| Thông tin | Giá trị |
|---|---|
| Mã hiệu dự án | TCB-RECRUIT-AI-2025 |
| Mã hiệu tài liệu | TLDG-TCB-RECRUIT-AI-001 |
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

1. TỔNG QUAN
2. USE CASE 1: ĐÁNH GIÁ MATCHING ENGINE (JD-Profile Retrieval)
   - 2.1 Mô tả use case
   - 2.2 Kiến trúc hệ thống đánh giá
   - 2.3 Phương pháp sinh dữ liệu
   - 2.4 Cấu trúc dữ liệu
   - 2.5 Phương pháp đánh giá (IR Metrics)
   - 2.6 Xử lý lỗi và Logging
   - 2.7 Performance Tracking
   - 2.8 Kết quả đánh giá
3. USE CASE 2: ĐÁNH GIÁ SCRAPER (Field-Level Accuracy)
   - 3.1 Mô tả use case
   - 3.2 Dataset gold standard
   - 3.3 Phương pháp so sánh từng field
   - 3.4 Lệnh chạy
   - 3.5 Kết quả đánh giá
4. NHẬN XÉT VÀ KHUYẾN NGHỊ

---

## 1. TỔNG QUAN

Hệ thống AI Tuyển dụng Techcombank gồm hai module chính cần đánh giá độc lập:

| Module | Use case đánh giá | File đánh giá | Phạm vi |
|---|---|---|---|
| **Matching Engine** | Chất lượng retrieval và ranking JD ↔ Profile | `evaluation/run_evaluation.py` | 54 JDs × 540 synthetic candidates |
| **LinkedIn Scraper** | Độ chính xác trích xuất từng trường dữ liệu | `evaluation/field_accuracy.py` | 47 profiles thực tế × 14 task |

Hai use case này độc lập nhau, đánh giá hai khía cạnh khác nhau của hệ thống:
- **Matching Engine**: Đánh giá AI có tìm đúng người không (IR quality)
- **Scraper**: Đánh giá bot có đọc đúng thông tin từ LinkedIn không (extraction quality)

---

## 2. USE CASE 1: ĐÁNH GIÁ MATCHING ENGINE

### 2.1 Mô tả use case

**Tên use case**: Đánh giá hệ thống retrieval JD-Profile Matching

Hệ thống Matching Engine gồm pipeline 3 stage chính:
- **Stage 1 – Hard Filter**: lọc cứng theo YoE, education, certifications
- **Stage 2 – Bi-Encoder Retrieval**: tìm kiếm ngữ nghĩa nhanh bằng FAISS
- **Stage 3 – Cross-Encoder Reranking**: đánh giá chi tiết kết hợp LLM và rule-based scoring

Use case đánh giá này kiểm tra khả năng của pipeline trong việc tìm đúng ứng viên phù hợp từ một pool lớn, không biết trước đáp án.

**Mục tiêu và KPI:**

| Mục tiêu | KPI |
|---|---|
| Đo lường chất lượng ranking tổng thể | nDCG@5 ≥ 0.25, nDCG@10 ≥ 0.30 |
| Đo lường khả năng tìm đúng ứng viên top | MRR ≥ 0.40 |
| Đo lường precision của shortlist | Precision@5 ≥ 0.20 |
| Đo lường độ bao phủ ứng viên tốt | Recall@5 ≥ 0.25 |
| Phân tích theo domain để tìm điểm yếu | Breakdown 29 domains |
| Đo latency hệ thống | < 2.5s/JD với 540 candidates |

**Đối tượng đánh giá:**
- Pipeline Job Matching Engine trong môi trường development
- Dataset: Synthetic evaluation dataset (54 JDs × 540 candidates)
- Môi trường: Local development machine (CPU-only, no GPU)

**Yêu cầu tài nguyên:**
- CPU: 4 cores, RAM: 8 GB, Storage: 2 GB, Python 3.11+, FAISS, sentence-transformers

---

### 2.2 Kiến trúc hệ thống đánh giá

#### 2.2.1 Tổng quan kiến trúc

```
evaluation/
├── run_evaluation.py          # Main evaluation runner
├── metrics.py                 # nDCG, Precision, Recall, MRR implementations
├── results.json               # Kết quả đã chạy (54 JDs, 540 candidates)
└── dataset/
    ├── jd_catalog.json        # Metadata 54 JDs: id, title, domain, level, skills[]
    ├── jds/                   # 54 file JD text (English)
    │   ├── ai_intern_genai.txt
    │   └── ... (54 files)
    ├── candidates/            # 540 file JSON (10 per JD × 54 JDs)
    │   ├── 1_ai_intern_genai.json   # rank 1 = best match
    │   └── ... (540 files)
    ├── generate_jds.py        # Script sinh JD text files
    └── generate_candidates.py # Script sinh candidate JSON files
```

#### 2.2.2 Các thành phần chính

**A. Evaluation Runner (run_evaluation.py)**
- Load toàn bộ 540 candidates một lần
- Loop qua 54 JDs, mỗi JD match với toàn bộ pool
- Tính metrics cho từng JD, aggregate theo domain
- Output: bảng per-JD, domain breakdown, summary box

**B. Metrics Module (metrics.py)**
- `ndcg_at_k(ranked_ids, gt_graded, k)`: nDCG@K với graded relevance
- `precision_at_k(ranked_ids, gt_binary, k)`: Precision@K
- `recall_at_k(ranked_ids, gt_binary, k)`: Recall@K
- `mean_reciprocal_rank(ranked_lists, gt_binary_lists)`: MRR

**C. Pipeline Under Test (matcher/pipeline.py)**
```python
pipeline = MatchingPipeline(PipelineConfig(
    mock_mode=False,        # Real models
    enable_llm=False,       # LLM disabled for cost/speed
    bi_encoder_top_k=50,    # Top-50 từ bi-encoder
    cross_encoder_top_k=20, # Top-20 sau cross-encoder (shortlist cuối)
))
```

#### 2.2.3 Luồng xử lý đánh giá

```
1. _load_catalog() → list[54 JD metadata]
        │
        ▼
2. _load_all_candidates() → (list[540 profiles], dict jd_pid_rank)
   [tqdm progress bar: "Loading candidates: 540/540 files"]
        │
        ▼
3. MatchingPipeline.init() → load bi-encoder model + FAISS
        │
        ▼
4. Loop: for jd_entry in catalog (tqdm: "Evaluating JDs: 54/54 JDs"):
   │
   ├─► Load JD text từ jds/{id}.txt
   ├─► parse_jd() → JobDescription (LLM or regex)
   ├─► pipeline.run(jd, all_profiles)
   │       ├─► Stage 1: Hard Filter → passed N/540
   │       ├─► Stage 2: Bi-Encoder → top-50
   │       └─► Stage 3: Cross-Encoder → top-20 final shortlist
   │
   ├─► ranked_ids = [r.profile_id for r in result.final_shortlist]
   │
   ├─► Compute metrics:
   │       ndcg@5, ndcg@10 (graded: rank 1-2=3, 3-4=2, 5-6=1, 7-10=0)
   │       precision@3, precision@5 (binary: rank 1-4 = relevant)
   │       recall@3, recall@5 (binary: rank 1-4 = relevant)
   │       mrr (first relevant in ranked_ids)
   │
   └─► Accumulate results
        │
        ▼
5. _print_report() → per-JD table + domain breakdown + summary
6. Save to results.json
```

#### 2.2.4 Pipeline AI được đánh giá

**Stage 1 – Hard Filter:**
```
Input: 540 profiles
Criteria:
  - YoE ≥ min_years - 1 (allow 1-year gap)
  - Education level ≥ required level (nếu có)
  - Has at least 1 required cert (OR logic, nếu có)
Output: X profiles passed (typically 200-540/540)
Latency: ~5ms
```

**Stage 2 – Bi-Encoder (paraphrase-multilingual-MiniLM-L12-v2):**
```
Input: X profiles passed hard filter
Process:
  - Encode JD compact text → 384-dim query vector
  - Encode profile compact texts → FAISS IndexFlatIP
  - FAISS ANN search → top-50 by cosine similarity
Output: top-50 (profile, sim_score) pairs
Latency: ~100-200ms
```

**Stage 3 – Cross-Encoder (LLM disabled, rule-based only):**
```
Input: top-50 profiles
Process:
  - llm_score: keyword fallback (LLM disabled trong eval)
  - section_score: skills 35% + exp 30% + edu 15% + cert 12% + career 8%
  - final_score = (llm_score × 0.5 + section_score × 0.5) × 100
Output: top-20 MatchResult sorted by final_score desc
Latency: ~1000-1500ms
```

---

### 2.3 Phương pháp sinh dữ liệu

#### 2.3.1 Sinh JD Dataset (generate_jds.py)

**Mục tiêu**: 54 JDs đa dạng về role, level, domain để test khả năng retrieval đa chiều.

**Phương pháp**: Template-based English generation

```python
jd = {
    "id": "ai_senior_genai",
    "title": "AI Engineer Senior – GenAI / Agentic AI",
    "role": "AI Engineer",
    "level": "Senior",   # Intern | Junior | Middle | Senior | Techlead | Head
    "domain": "GenAI",
    "skills": ["LangChain", "LangGraph", "RAG", "FastAPI", "FAISS", ...],
    "min_years": 5,
}

def _make_content(jd: dict) -> str:
    # Section 1: Job Overview
    # Section 2: Responsibilities (DOMAIN_RESP[domain])
    # Section 3: Requirements:
    #   "Core technical skills: {skills_str}"
    #   f"Minimum {min_years} years of experience"
    # Section 4: Nice to Have
    # Section 5: Benefits
```

**Phân bố 54 JDs theo domain:**

| Domain group | Số JDs | Domains |
|---|---|---|
| AI Engineering | 12 | GenAI (2), NLP (2), CV (2), Speech (1), RecSys (1), ML Engineering (1), AI Platform (2), AI Strategy (1) |
| Software Engineering | 9 | Backend (5), Frontend (3), Engineering Management (1) |
| Mobile | 4 | Android (2), iOS (1), Cross-platform (1) |
| Data | 8 | Data Engineering (4), Data Science (4) |
| DevOps & Cloud | 8 | DevOps (4), Cloud (2), Cloud Architecture (1), Platform Engineering (1) |
| Security | 3 | Security (2), Security Strategy (1) |
| Infrastructure | 4 | SysAdmin (2), Robotics (3) – overlap |
| Cross-domain | 6 | MLOps (1), LLMOps (1), DevSecOps (1), AI+DS Hybrid (1), Edge AI (1) |

**Lý do chọn English JDs**: Profiles sinh bằng tiếng Anh. JDs tiếng Việt gây cross-lingual mismatch trong bi-encoder embedding → metrics thấp giả tạo.

#### 2.3.2 Sinh Candidate Dataset (generate_candidates.py)

**Mục tiêu**: 10 candidates/JD × 54 JDs = 540 files, quality gradient từ rank 1 (best) đến rank 10 (worst).

**Phương pháp**: Seeded random generation với template-based profile

```python
rng = random.Random(hash(f"{jd_id}__r{rank}") & 0xFFFFFFFF)

def _quality_for_rank(rank: int, jd: dict) -> dict:
    # rank 1-2: "perfect" – 100% required skills, YoE = min_years × 1.5
    # rank 3-4: "strong"  – 70% required skills, YoE = min_years × 1.2
    # rank 5-6: "partial" – 40% required skills, YoE = min_years × 0.8
    # rank 7-8: "weak"    – 20% required skills, YoE = min_years × 0.5
    # rank 9-10: "none"   – 0-10% required skills, unrelated domain
```

**Profile deduplication**: Dedup by `profile_id` (first occurrence wins) khi load toàn bộ pool.

---

### 2.4 Cấu trúc dữ liệu

#### 2.4.1 jd_catalog.json

```json
[{
    "id": "ai_intern_genai",
    "title": "AI Engineer Intern – GenAI / LLM Application",
    "role": "AI Engineer",
    "level": "Intern",
    "domain": "GenAI",
    "skills": ["Python", "LangChain", "RAG", "FastAPI", ...],
    "min_years": 0
}]
```

#### 2.4.2 Candidate JSON file – naming convention `{rank}_{jd_id}.json`

```json
[{
    "profile_id": "nguyen-van-a-123456",
    "full_name": "Nguyen Van A",
    "current_title": "AI Engineer",
    "current_company": "VinAI Research",
    "location": "Ho Chi Minh City",
    "experience": [{
        "title": "AI Engineer",
        "company": "VinAI Research",
        "start_year": 2022, "end_year": 0, "duration_years": 2.5,
        "description": "Build LLM-powered applications using LangChain..."
    }],
    "education": [{
        "degree": "Bachelor of Science in Computer Science",
        "institution": "Hanoi University of Science and Technology",
        "graduation_year": 2022
    }],
    "skills": [
        {"name": "Python", "endorsements": 47},
        {"name": "LangChain", "endorsements": 23}
    ],
    "certifications": []
}]
```

---

### 2.5 Phương pháp đánh giá (IR Metrics)

#### 2.5.1 Ground Truth Labeling

**Graded relevance** (cho nDCG):

| Ground truth rank | Relevance score | Ý nghĩa |
|---|---|---|
| 1 | 3 | Perfect match |
| 2 | 3 | Perfect match |
| 3 | 2 | Strong match |
| 4 | 2 | Strong match |
| 5 | 1 | Partial match |
| 6 | 1 | Partial match |
| 7–10 | 0 | Weak / no match |

**Binary relevance** (cho Precision/Recall/MRR): Rank 1-4 → relevant, Rank 5-10 → not relevant.

**Unlabeled candidates**: 530/540 candidates không có nhãn → relevance = 0.

#### 2.5.2 IR Metrics

**nDCG@K**: `DCG@K / IDCG@K`. Dùng graded relevance. Đo chất lượng ranking: ứng viên tốt phải ở vị trí cao.

**MRR**: `mean(1/rank_of_first_relevant)`. Đo tốc độ HR gặp ứng viên phù hợp đầu tiên.

**Precision@K**: `|relevant ∩ top-K| / K`. Trong K ứng viên đầu có bao nhiêu người phù hợp.

**Recall@K**: `|relevant ∩ top-K| / |relevant|`. Tìm được bao nhiêu phần trong 4 ứng viên relevant.

#### 2.5.3 Standard IR Pooling Evaluation

Mỗi JD được test với **toàn bộ 540 candidates** (TREC-style pooling), không chỉ 10 labeled. Phản ánh đúng độ khó thực tế: hệ thống phải surface đúng người từ pool lớn.

---

### 2.6 Xử lý lỗi và Logging

| Trạng thái | Hành động |
|---|---|
| JD text not found | Log error, skip JD |
| No ground truth | Log warning, skip JD |
| Pipeline error | Log error, skip JD |
| File parse error (profile) | Skip profile, log warning |
| Duplicate profile_id | Keep first occurrence |

```python
logger.info(f"Loaded {len(all_profiles)} unique candidates from {len(jd_pid_rank)} JDs")
pbar.set_postfix_str(f"{jd_id[:20]} | nDCG@5={row['ndcg_at_5']:.3f} MRR={row['mrr']:.3f}")
```

---

### 2.7 Performance Tracking

```python
t0 = time.time()
result = pipeline.run(jd, all_profiles)
latency_ms = (time.time() - t0) * 1000
```

- Bi-encoder model: ~120 MB RAM sau khi load
- FAISS index (540 × 384 dims): ~1 MB
- Total RAM: ~2-3 GB (model + index + profiles)

---

### 2.8 Kết quả đánh giá

#### 2.8.1 Kết quả tổng thể

Kết quả đánh giá trên **54 JDs × 540 candidates** (full pooling evaluation):

| Metric | Giá trị | Ý nghĩa |
|---|---|---|
| **nDCG@5** | **0.2546** | Chất lượng ranking top-5 |
| **nDCG@10** | **0.2910** | Chất lượng ranking top-10 |
| **Precision@3** | **0.2531** | Trung bình 0.76/3 ứng viên top-3 là relevant |
| **Precision@5** | **0.1926** | Trung bình 0.96/5 ứng viên top-5 là relevant |
| **Recall@3** | **0.1898** | Tìm được ~0.76/4 ứng viên relevant trong top-3 |
| **Recall@5** | **0.2407** | Tìm được ~0.96/4 ứng viên relevant trong top-5 |
| **MRR** | **0.4362** | Ứng viên relevant đầu tiên trung bình ở rank ~2.3 |
| **Avg Latency** | **1320.7 ms/JD** | Hard filter + bi-encoder + cross-encoder |

**Nhận xét:**
- nDCG@5 = 0.25: Baseline có tín hiệu – tốt hơn random, còn xa target 0.80
- MRR = 0.44: Trong hơn một nửa số JDs, ứng viên phù hợp đầu tiên xuất hiện trong top-3
- nDCG@5 < nDCG@10: Một số ứng viên tốt bị đẩy xuống vị trí 6-10

#### 2.8.2 Phân tích theo domain

| Domain | Số JDs | nDCG@5 | nDCG@10 | P@5 | Recall@5 | MRR | Đánh giá |
|---|---|---|---|---|---|---|---|
| Security Strategy | 1 | **1.000** | 0.953 | 0.800 | 1.000 | 1.000 | ⭐⭐⭐ Xuất sắc |
| Cloud Architecture | 1 | **0.879** | 0.933 | 0.600 | 0.750 | 1.000 | ⭐⭐⭐ Xuất sắc |
| ML Engineering | 1 | 0.630 | 0.600 | 0.400 | 0.500 | 1.000 | ⭐⭐⭐ Tốt |
| AI Strategy | 1 | 0.778 | 0.818 | 0.600 | 0.750 | 1.000 | ⭐⭐⭐ Tốt |
| Platform Engineering | 1 | 0.597 | 0.663 | 0.400 | 0.500 | 1.000 | ⭐⭐ Khá |
| Mobile Cross-platform | 1 | 0.685 | 0.742 | 0.400 | 0.500 | 1.000 | ⭐⭐ Khá |
| LLMOps | 1 | 0.386 | 0.407 | 0.400 | 0.500 | 0.500 | ⭐⭐ Khá |
| Edge AI | 1 | 0.373 | 0.444 | 0.400 | 0.500 | 0.333 | ⭐⭐ Khá |
| Data Engineering | 4 | 0.372 | 0.378 | 0.250 | 0.312 | 0.667 | ⭐⭐ Khá |
| GenAI | 2 | 0.340 | 0.456 | 0.300 | 0.375 | 0.625 | ⭐ Trung bình |
| Cloud | 2 | 0.315 | 0.342 | 0.200 | 0.250 | 0.500 | ⭐ Trung bình |
| Mobile Android | 2 | 0.315 | 0.348 | 0.200 | 0.250 | 0.583 | ⭐ Trung bình |
| Backend | 5 | 0.306 | 0.317 | 0.240 | 0.300 | 0.532 | ⭐ Trung bình |
| AI Platform | 2 | 0.280 | 0.305 | 0.200 | 0.250 | 0.500 | ⭐ Trung bình |
| NLP | 2 | 0.270 | 0.321 | 0.200 | 0.250 | 0.562 | ⭐ Trung bình |
| Robotics | 3 | 0.287 | 0.426 | 0.200 | 0.250 | 0.548 | ⭐ Trung bình |
| Data Science | 4 | 0.123 | 0.185 | 0.150 | 0.188 | 0.196 | ⚠️ Yếu |
| Frontend | 3 | 0.093 | 0.136 | 0.067 | 0.083 | 0.389 | ⚠️ Yếu |
| DevOps | 4 | 0.050 | 0.087 | 0.050 | 0.062 | 0.108 | ❌ Rất yếu |
| CV | 2 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | ❌ Rất yếu |
| MLOps | 1 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | ❌ Rất yếu |
| RecSys | 1 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | ❌ Rất yếu |
| Speech | 1 | 0.000 | 0.198 | 0.000 | 0.000 | 0.111 | ❌ Rất yếu |
| Mobile iOS | 1 | 0.000 | 0.000 | 0.000 | 0.000 | 0.067 | ❌ Rất yếu |
| Security | 2 | 0.000 | 0.000 | 0.000 | 0.000 | 0.036 | ❌ Rất yếu |
| SysAdmin | 2 | 0.000 | 0.000 | 0.000 | 0.000 | 0.038 | ❌ Rất yếu |
| AI+DS Hybrid | 1 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | ❌ Rất yếu |

#### 2.8.3 Phân tích case điển hình

**Case tốt: Security Strategy (nDCG@5 = 1.000)**
- JD có skill keywords đặc thù: SIEM, SOAR, EDR, zero trust, threat intelligence
- Candidate pool hầu như không có profiles với các skills này → ít ambiguity
- Bi-encoder phân biệt rõ security profiles vs unrelated profiles

**Case trung bình: GenAI (nDCG@5 = 0.340)**
- GenAI skills (LangChain, RAG, LLM) cũng xuất hiện trong NLP, Backend, MLOps profiles
- Pool có nhiều candidates "partially relevant" từ domains liên quan → competition cao

**Case yếu: DevOps (nDCG@5 = 0.050, MRR = 0.108)**
- DevOps skills (Kubernetes, Terraform, Prometheus) thường nằm trong profiles cross-domain
- Bi-encoder embed JD DevOps gần với nhiều profiles kỹ thuật chung → recall thấp

**Case thất bại: CV (nDCG@5 = 0.000)**
- CV skills (PyTorch, YOLO, OpenCV) rất đặc thù nhưng bi-encoder không phân biệt được với general ML profiles
- Candidates CV rank 1-4 bị hard filter loại do YoE issues, hoặc bị bi-encoder đẩy xuống thứ hạng thấp

#### 2.8.4 Phân tích lỗi (Error Analysis)

**Lỗi 1: Cross-lingual mismatch** (đã khắc phục)
- Ban đầu JDs tiếng Việt, profiles tiếng Anh → bi-encoder có gap cross-lingual
- Khắc phục: Chuyển toàn bộ JDs sang tiếng Anh

**Lỗi 2: Hard filter quá strict** (đã khắc phục)
- Ban đầu loại candidates có YoE < min_years → nhiều best candidates bị loại
- Khắc phục: Threshold = max(0, min_years - 1)

**Lỗi 3: Bi-encoder không phân biệt được niche domains**
- paraphrase-multilingual-MiniLM được train trên paraphrase tasks, không phải job-resume matching
- CV, Speech, RecSys, Mobile iOS có skills rất đặc thù bị embed gần với general ML profiles

**Lỗi 4: Cross-encoder thiếu LLM**
- Trong evaluation, LLM disabled → fallback về keyword matching
- Skills section scoring chỉ match exact keyword, không hiểu synonyms ("Torch" ≠ "PyTorch")

**Lỗi 5: Unlabeled candidates cạnh tranh với labeled**
- 530 unlabeled candidates có thể có skills overlap cao với JD → đẩy ranked relevant candidates xuống thứ hạng thấp

---

## 3. USE CASE 2: ĐÁNH GIÁ SCRAPER (Field-Level Accuracy)

### 3.1 Mô tả use case

**Tên use case**: Đánh giá độ chính xác trích xuất dữ liệu của LinkedIn Scraper

Scraper cần parse chính xác từng trường thông tin từ trang profile LinkedIn. Module `evaluation/field_accuracy.py` đánh giá độ chính xác này bằng cách so sánh profile do scraper sinh ra với profile chuẩn được thu thập thủ công.

**Câu hỏi đánh giá:**
- Scraper có trích xuất đúng danh sách kỹ năng không? (Skills P/R/F1)
- Scraper có đọc đúng tất cả công việc đã làm không? (Experience Entry Recall)
- Scraper có ghi đúng chức danh và thời gian không? (Title Accuracy, Date Accuracy)
- Scraper có trích xuất đúng bằng cấp không? (Education Entry Recall, Degree Accuracy)

**Mục tiêu và KPI:**

| Mục tiêu | KPI |
|---|---|
| Skills recall từ LinkedIn profile | ≥ 0.85 |
| Experience entry recall | ≥ 0.95 |
| Education entry recall | ≥ 0.95 |
| Degree accuracy | ≥ 0.95 |

**Đối tượng đánh giá:**
- Scraper output từ 14 task scraping thực tế với LinkedIn accounts
- Gold standard: 47 profiles được HR reviewer xác minh thủ công
- File: `evaluation/field_accuracy.py`

---

### 3.2 Dataset Gold Standard

**Nguồn**: 14 task scraping thực tế với các keyword tuyển dụng đa dạng:

| Keyword | Số profiles | Task ID |
|---|---|---|
| Senior Gen AI Engineer | 10 | 7d52f6a6 |
| Data Engineer | 13 | 511ab960 |
| AI Engineer | 3 | 650271a5 |
| Tester | 3 | 3abe33ed |
| tester | 2 | 410beb3d |
| front end engineer | 2 | 45b24b6f |
| Project manager | 1 | 63a5818f |
| senior data architecture | 2 | 71eec207 |
| CTO, CEO | 2 | 7896b8c6 |
| Risk manager | 2 | 2fc18b45 |
| CAIO | 1 | 83097364 |
| system admin | 2 | afc0c8f8 |
| security engineer | 2 | c0c0e0af |
| ai data engineer | 2 | d5ab86e2 |
| **Tổng** | **47 profiles** | 14 tasks |

**Cách tạo gold dataset**: HR reviewer đọc profile LinkedIn gốc thủ công, điền đúng skills, experience entries, education entries vào JSON template chuẩn. File được lưu vào `output_gold_dataset/task_{id}.json`.

**Cấu trúc thư mục:**
```
output_gold_dataset/
├── task_{id}.json         # Gold profiles (verified thủ công)
└── task_{id}_meta.json    # Metadata: keyword, count, timestamps

output/
├── task_{id}.json         # Predicted profiles (scraper output)
└── task_{id}_meta.json
```

**Tiêu chí matching profile**: So sánh theo `profile_id`. Chỉ những profile_id xuất hiện ở **cả hai** thư mục mới được đưa vào đánh giá.

---

### 3.3 Phương pháp so sánh từng field

#### 3.3.1 Skills – Set-based comparison

```python
pred_names = {normalize(s["name"]) for s in pred_skills}
gold_names = {normalize(s["name"]) for s in gold_skills}

# normalize = lowercase + strip + collapse whitespace
matched = pred_names ∩ gold_names

Precision = matched / pred_names    # pred skills có trong gold không?
Recall    = matched / gold_names    # gold skills được capture không?
F1        = 2 × P × R / (P + R)
```

Dùng exact match sau normalize (không fuzzy) để tránh false positive (VD: "Python" vs "Python 3").

#### 3.3.2 Experience – Entry-level fuzzy matching

```
Bước 1: Match experience entries giữa pred và gold
        → Greedy matching theo company name (SequenceMatcher, threshold = 0.65)
        → pairs = [(pred_entry, gold_entry, similarity)]

Bước 2: Entry-level P/R/F1
        Entry Precision = matched_pairs / total_pred_entries
        Entry Recall    = matched_pairs / total_gold_entries
        Entry F1        = 2 × EP × ER / (EP + ER)

Bước 3: Field accuracy trên các pairs đã match
        Title Accuracy = avg SequenceMatcher(pred.title, gold.title)
        Date Accuracy  = avg (sim(start_date_p, start_date_g) ≥ 0.8)
```

#### 3.3.3 Education – Entry-level fuzzy matching

```
Bước 1: Match education entries theo institution name (threshold = 0.65)

Bước 2: Entry Precision / Recall / F1

Bước 3: Degree Accuracy = avg SequenceMatcher(pred.degree, gold.degree)
         trên các pairs đã match
```

---

### 3.4 Lệnh chạy

```bash
cd /home/minhthang/project500/AI/research/home-assign

# Chạy đánh giá field accuracy
python -m evaluation.field_accuracy

# Verbose mode: xem kết quả từng profile
python -m evaluation.field_accuracy --verbose

# Lưu kết quả ra JSON
python -m evaluation.field_accuracy --output evaluation/field_accuracy_report.json

# Chỉ đánh giá một task cụ thể
python -m evaluation.field_accuracy --task 2fc18b45
```

---

### 3.5 Kết quả đánh giá

#### 3.5.1 Kết quả tổng thể

Kết quả đánh giá trên **47 profiles × 14 task**:

| Field | Precision | Recall | F1 | Ghi chú |
|---|---|---|---|---|
| **Skills** | **1.0000** | **0.7722** | **0.8633** | 818/1081 gold skills captured |
| **Experience** | **1.0000** | **1.0000** | **1.0000** | 138/138 entries, Title Acc = 100%, Date Acc = 100% |
| **Education** | **0.9397** | **0.9574** | **0.9461** | 60/62 entries; Degree Acc = 100% |

**Skills – corpus level:**
```
pred=818  gold=1081  matched=818
Corpus Precision: 1.0000  → không có skill nào predict sai
Corpus Recall:    0.7567  → bỏ sót 263/1081 gold skills
```

**Experience – corpus level:**
```
pred=138  gold=138  matched=138
Title Accuracy: 1.0000
Date Accuracy:  1.0000
```

**Education – corpus level:**
```
pred=62  gold=62  matched=60  (2 entries không match)
Degree Accuracy: 1.0000
```

#### 3.5.2 Phân tích theo task

| Keyword | Profiles | Skill F1 | Skill Recall | Exp F1 | Exp Recall | Edu F1 | Edu Recall |
|---|---|---|---|---|---|---|---|
| Risk manager | 2 | 1.000 | 1.000 | 1.000 | 1.000 | 0.733 | 1.000 |
| Tester | 3 | 0.836 | 0.720 | 1.000 | 1.000 | 1.000 | 1.000 |
| tester | 2 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| front end engineer | 2 | 1.000 | 1.000 | 1.000 | 1.000 | **0.000** | **0.000** |
| Data Engineer | 13 | 0.852 | 0.749 | 1.000 | 1.000 | 1.000 | 1.000 |
| Project manager | 1 | 0.865 | 0.762 | 1.000 | 1.000 | 1.000 | 1.000 |
| AI Engineer | 3 | 0.871 | 0.784 | 1.000 | 1.000 | 1.000 | 1.000 |
| senior data architect | 2 | 0.863 | 0.759 | 1.000 | 1.000 | 1.000 | 1.000 |
| CTO, CEO | 2 | 0.838 | 0.721 | 1.000 | 1.000 | 1.000 | 1.000 |
| Senior Gen AI Engineer | 10 | 0.777 | 0.644 | 1.000 | 1.000 | 1.000 | 1.000 |
| CAIO | 1 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| system admin | 2 | 0.813 | 0.685 | 1.000 | 1.000 | 1.000 | 1.000 |
| security engineer | 2 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| ai data engineer | 2 | 0.858 | 0.752 | 1.000 | 1.000 | 1.000 | 1.000 |

#### 3.5.3 Nhận xét kết quả

**Experience và Education: Xuất sắc**
- Experience F1 = 1.000: Scraper không bỏ sót và không thêm sai bất kỳ experience entry nào. Parser LinkedIn profile section hoạt động hoàn hảo với 138/138 entries.
- Degree Accuracy = 1.000: Tên bằng cấp chính xác tuyệt đối trên tất cả entries match được.

**Skills: Precision tốt, Recall cần cải thiện**
- Precision = 1.000: Toàn bộ 818 skills extracted đều đúng → không có hallucination, không parse nhầm text thành skill.
- Recall = 0.772: 263 skills trong gold bị bỏ sót. Nguyên nhân chính: LinkedIn ẩn một phần skills phía sau nút "Show all skills" → scraper chưa click expand để lấy toàn bộ.

**Outlier: front end engineer – Edu Recall = 0.000**
- 2 profiles trong task này có education entries không match được
- Nguyên nhân: Tên trường trong gold dùng tên đầy đủ ("Vietnam National University, Hanoi"), scraper trích xuất tên rút gọn ("VNU") → similarity < threshold 0.65

---

## 4. NHẬN XÉT VÀ KHUYẾN NGHỊ

### 4.1 Điểm mạnh hiện tại

**Matching Engine:**
1. MRR = 0.44: Trong hơn một nửa số JDs, ứng viên phù hợp đầu tiên xuất hiện trong top-3
2. Latency 1.3s/JD: Đủ nhanh cho production (< 2.5s target)
3. Hard Filter hoạt động đúng: Lọc hiệu quả candidates thiếu YoE/education
4. Một số domains xuất sắc (Security Strategy nDCG@5 = 1.000, Cloud Architecture = 0.879)

**Scraper:**
1. Skills Precision = 1.000: Không có skill nào parse nhầm
2. Experience F1 = 1.000: Parser experience section hoàn hảo, title và date chính xác tuyệt đối
3. Education F1 = 0.946: Trích xuất bằng cấp đáng tin cậy

### 4.2 Điểm yếu cần cải thiện

**Matching Engine:**
1. nDCG@5 = 0.25 còn thấp (target 0.80): Chưa đủ để thay thế manual screening hoàn toàn
2. Domains niche thất bại: CV, Speech, RecSys, MLOps, SysAdmin → bi-encoder không capture domain-specific vocabulary
3. Cross-encoder không có LLM trong evaluation: Fallback về keyword overlap, kém hơn nhiều
4. Recall@5 = 0.24: Bỏ sót 3/4 ứng viên tốt trong top-5

**Scraper:**
1. Skills Recall = 0.77: Bỏ sót ~23% skills do không expand "Show all skills" → ảnh hưởng trực tiếp đến matching accuracy vì skills là feature quan trọng nhất (35% weight)
2. Education institution fuzzy matching: Một số tên trường rút gọn vs đầy đủ bị miss

### 4.3 Khuyến nghị cải thiện

| Ưu tiên | Module | Cải tiến | Expected Impact | Effort |
|---|---|---|---|---|
| HIGH | Matching | Enable LLM cross-encoder trong evaluation | +10-20% nDCG@5 | Thấp (cần API key) |
| HIGH | Scraper | Click "Show all skills" để expand toàn bộ skills | Skills Recall: 77% → 95%+ | Thấp |
| HIGH | Matching | Fine-tune bi-encoder trên recruitment data | +15-25% nDCG@5 | Cao |
| MEDIUM | Matching | Mở rộng FINANCE_TERM_ALIASES cho tech domains | +5-10% recall | Trung bình |
| MEDIUM | Matching | Tăng bi_encoder_top_k từ 50 → 100 | +3-8% recall | Thấp |
| MEDIUM | Scraper | Giảm fuzzy threshold institution matching | Fix Edu Recall outlier | Thấp |
| LOW | Matching | Thêm LLM Stage 4 verification cho top-10 | +5% MRR | Trung bình |
| LOW | Matching | Mở rộng ground truth labeling (>10 candidates/JD) | Better evaluation | Cao |

### 4.4 Ablation Study – Matching Engine (Đề xuất)

| Configuration | Expected nDCG@5 | Mô tả |
|---|---|---|
| Random baseline | ~0.02 | Random ranking |
| TF-IDF only | ~0.08 | Keyword matching baseline |
| Bi-encoder only | ~0.15 | Semantic retrieval, no hard filter |
| Hard filter + Bi-encoder | ~0.22 | Current minus cross-encoder |
| **Full pipeline (no LLM)** | **0.2546** | **Current results** |
| Full pipeline + LLM cross-encoder | ~0.35-0.45 | Estimate với LLM |
| Fine-tuned bi-encoder + LLM | ~0.55-0.65 | Optimal estimate |

### 4.5 Lệnh chạy đánh giá

```bash
cd /home/minhthang/project500/AI/research/home-assign

# Use Case 1: Matching Engine evaluation
python evaluation/run_evaluation.py --output evaluation/results.json

# Chạy với LLM enabled (cần ANTHROPIC_API_KEY)
export ANTHROPIC_API_KEY=sk-ant-...
python evaluation/run_evaluation.py --output evaluation/results_llm.json

# Use Case 2: Scraper Field Accuracy evaluation
python -m evaluation.field_accuracy

# Verbose + lưu JSON
python -m evaluation.field_accuracy --verbose --output evaluation/field_accuracy_report.json
```
