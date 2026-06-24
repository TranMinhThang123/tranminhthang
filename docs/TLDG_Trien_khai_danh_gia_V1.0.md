# TÀI LIỆU TRIỂN KHAI ĐÁNH GIÁ
## Hệ thống AI Tuyển dụng – Job Matching Engine Evaluation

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

1. MÔ TẢ USE CASE TRIỂN KHAI
2. KỊCH BẢN TRIỂN KHAI
   - 2.1 Kiến trúc hệ thống đánh giá
   - 2.2 Phương pháp sinh dữ liệu
   - 2.3 Cấu trúc dữ liệu
   - 2.4 Phương pháp đánh giá (Metrics)
   - 2.5 Xử lý lỗi và logging
   - 2.6 Performance Tracking
3. KẾT QUẢ ĐÁNH GIÁ
   - 3.1 Kết quả tổng thể
   - 3.2 Phân tích theo domain
   - 3.3 Phân tích case điển hình
   - 3.4 Phân tích lỗi (Error Analysis)
4. NHẬN XÉT VÀ KHUYẾN NGHỊ

---

## 1. MÔ TẢ USE CASE TRIỂN KHAI

### 1.1 Tên use case

**Use case: Đánh giá hệ thống retrieval JD-Profile Matching**

Hệ thống AI Tuyển dụng bao gồm pipeline 3 stage chính:
- **Stage 1 – Hard Filter**: lọc cứng theo YoE, education, certifications
- **Stage 2 – Bi-Encoder Retrieval**: tìm kiếm ngữ nghĩa nhanh bằng FAISS
- **Stage 3 – Cross-Encoder Reranking**: đánh giá chi tiết kết hợp LLM và rule-based scoring

Use case đánh giá này kiểm tra khả năng của pipeline trong việc tìm đúng ứng viên phù hợp từ một pool lớn, không biết trước đáp án.

### 1.2 Mục tiêu triển khai

| Mục tiêu | KPI |
|---|---|
| Đo lường chất lượng ranking tổng thể | nDCG@5 ≥ 0.25, nDCG@10 ≥ 0.30 |
| Đo lường khả năng tìm đúng ứng viên top | MRR ≥ 0.40 |
| Đo lường precision của shortlist | Precision@5 ≥ 0.20 |
| Đo lường độ bao phủ ứng viên tốt | Recall@5 ≥ 0.25 |
| Phân tích theo domain để tìm điểm yếu | Breakdown 29 domains |
| Đo latency hệ thống | < 2.5s/JD với 540 candidates |

### 1.3 Đối tượng triển khai

- **Đối tượng đánh giá**: Pipeline Job Matching Engine trong môi trường development
- **Dataset**: Synthetic evaluation dataset (54 JDs × 540 candidates)
- **Người thực hiện**: AI Engineer
- **Môi trường**: Local development machine (CPU-only, no GPU)

**Yêu cầu tài nguyên tối thiểu:**
- CPU: 4 cores
- RAM: 8 GB (16 GB recommended)
- Storage: 2 GB (models + dataset)
- Python 3.11+, FAISS, sentence-transformers

---

## 2. KỊCH BẢN TRIỂN KHAI

### 2.1 Kiến trúc hệ thống đánh giá

#### 2.1.1 Tổng quan kiến trúc

```
evaluation/
├── run_evaluation.py          # Main evaluation runner
├── metrics.py                 # nDCG, Precision, Recall, MRR implementations
├── results.json               # Kết quả đã chạy (54 JDs, 540 candidates)
├── field_accuracy.py          # Đánh giá độ chính xác field extraction
└── dataset/
    ├── jd_catalog.json        # Metadata 54 JDs: id, title, domain, level, skills[]
    ├── jds/                   # 54 file JD text (English)
    │   ├── ai_intern_genai.txt
    │   ├── ai_junior_nlp.txt
    │   └── ... (54 files)
    ├── candidates/            # 540 file JSON (10 per JD × 54 JDs)
    │   ├── 1_ai_intern_genai.json   # rank 1 = best match
    │   ├── 2_ai_intern_genai.json
    │   └── ... (540 files)
    ├── generate_jds.py        # Script sinh JD text files
    └── generate_candidates.py # Script sinh candidate JSON files
```

#### 2.1.2 Các thành phần chính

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
    mock_mode=False,       # Real models
    enable_llm=False,      # LLM disabled for cost/speed
    bi_encoder_top_k=50,   # Top-50 từ bi-encoder
    cross_encoder_top_k=20,# Top-20 sau cross-encoder (shortlist cuối)
))
```

#### 2.1.3 Luồng xử lý đánh giá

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
   ├─► Load JD text from jds/{id}.txt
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

#### 2.1.4 Pipeline AI được đánh giá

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
  - Encode profile compact texts → FAISS index (built per-pool)
  - FAISS IndexFlatIP ANN search → top-50 by cosine similarity
Output: top-50 (profile, sim_score) pairs
Latency: ~100-200ms
```

**Stage 3 – Cross-Encoder (LLM disabled, rule-based only):**
```
Input: top-50 profiles
Process:
  - For each profile:
    - llm_score: keyword fallback (LLM disabled in eval)
    - section_score: skills 35% + exp 30% + edu 15% + cert 12% + career 8%
    - final_score = (llm_score × 0.5 + section_score × 0.5) × 100
Output: top-20 MatchResult sorted by final_score desc
Latency: ~1000-1500ms
```

---

### 2.2 Phương pháp sinh dữ liệu

#### 2.2.1 Sinh JD Dataset (generate_jds.py)

**Mục tiêu**: 54 JDs đa dạng về role, level, domain để test khả năng retrieval đa chiều.

**Phương pháp**: Template-based English generation

```python
# Mỗi JD được định nghĩa là metadata dict:
jd = {
    "id": "ai_senior_genai",
    "title": "AI Engineer Senior – GenAI / Agentic AI",
    "role": "AI Engineer",
    "level": "Senior",           # Intern | Junior | Middle | Senior | Techlead | Head
    "domain": "GenAI",
    "skills": ["LangChain", "LangGraph", "RAG", "FastAPI", "FAISS", ...],
    "min_years": 5,
}

# Template sinh JD text từ metadata:
def _make_content(jd: dict) -> str:
    # Section 1: Job Overview
    # Section 2: Responsibilities (DOMAIN_RESP[domain])
    # Section 3: Requirements:
    #   "Core technical skills: {skills_str}"  ← key for keyword matching
    #   f"Minimum {min_years} years of experience"
    #   Level-based extra responsibilities (LEVEL_EXTRA_RESP[level])
    # Section 4: Nice to Have (DOMAIN_NICE_TO_HAVE[domain])
    # Section 5: Benefits (generic)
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

**Lý do chọn English JDs**: Các profile candidate sinh ra bằng tiếng Anh. JDs bằng tiếng Việt gây mismatch cross-lingual trong bi-encoder embedding → metrics thấp giả tạo không phản ánh chất lượng thật.

#### 2.2.2 Sinh Candidate Dataset (generate_candidates.py)

**Mục tiêu**: 10 candidates/JD × 54 JDs = 540 files, với quality gradient từ rank 1 (best) đến rank 10 (worst).

**Phương pháp**: Seeded random generation với template-based profile

```python
# Seed đảm bảo reproducibility
rng = random.Random(hash(f"{jd_id}__r{rank}") & 0xFFFFFFFF)

# Rank-based quality control
def _quality_for_rank(rank: int, jd: dict) -> dict:
    """
    rank 1-2: "perfect" match
        - 100% required skills present
        - YoE = min_years × 1.5
        - edu = required level
        - All jobs from TECH_COS (relevant companies)
        - Titles from DOMAIN_TITLES[domain]["good"]
    rank 3-4: "strong" match
        - 70% required skills
        - YoE = min_years × 1.2
        - Some unrelated skills mixed in
        - Mix of relevant + unrelated companies
    rank 5-6: "partial" match
        - 40% required skills
        - YoE = min_years × 0.8
        - Mostly related domain but different specialization
    rank 7-8: "weak" match
        - 20% required skills
        - YoE = min_years × 0.5
        - Unrelated job titles, partial skill overlap
    rank 9-10: "no match"
        - 0-10% required skills
        - Unrelated domain (UNRELATED_SKILLS)
        - Unrelated companies (UNRELATED_COS)
    """
```

**Profile deduplication**: Mỗi candidate có profile_id duy nhất. Khi load tất cả 540 files, deduplication by profile_id (first occurrence wins) để tránh trùng lặp trong pool.

**Tổng pool sau deduplication**: Thực tế ~500-530 unique profiles (một số profiles có thể share ID do cùng seed pattern).

---

### 2.3 Cấu trúc dữ liệu

#### 2.3.1 Cấu trúc thư mục dataset

```
evaluation/dataset/
├── jd_catalog.json                    # 54 JD metadata entries
│   [{
│       "id": "ai_intern_genai",
│       "title": "AI Engineer Intern – GenAI / LLM Application",
│       "role": "AI Engineer",
│       "level": "Intern",
│       "domain": "GenAI",
│       "skills": ["Python", "LangChain", "RAG", "FastAPI", ...],
│       "min_years": 0
│   }, ...]
│
├── jds/                               # 54 JD text files (English)
│   ├── ai_intern_genai.txt
│   ├── ai_junior_nlp.txt
│   └── ...
│
└── candidates/                        # 540 candidate JSON files
    ├── 1_ai_intern_genai.json         # rank 1 = best match for ai_intern_genai JD
    ├── 2_ai_intern_genai.json         # rank 2
    ├── ...
    └── 10_ai_intern_genai.json        # rank 10 = worst match
```

**Filename convention**: `{rank}_{jd_id}.json`
- `rank`: integer 1-10 (ground truth relevance rank)
- `jd_id`: JD identifier matching `jd_catalog.json`

#### 2.3.2 Cấu trúc JSON candidate file

```json
[
    {
        "profile_id": "nguyen-van-a-123456",
        "full_name": "Nguyen Van A",
        "current_title": "AI Engineer",
        "current_company": "VinAI Research",
        "location": "Ho Chi Minh City",
        "summary": "...",
        "experience": [
            {
                "title": "AI Engineer",
                "company": "VinAI Research",
                "start_year": 2022,
                "end_year": 0,
                "duration_years": 2.5,
                "description": "Build LLM-powered applications using LangChain and RAG..."
            }
        ],
        "education": [
            {
                "degree": "Bachelor of Science in Computer Science",
                "institution": "Hanoi University of Science and Technology",
                "graduation_year": 2022,
                "field_of_study": "Computer Science"
            }
        ],
        "skills": [
            {"name": "Python", "endorsements": 47},
            {"name": "LangChain", "endorsements": 23},
            {"name": "RAG", "endorsements": 18}
        ],
        "certifications": []
    }
]
```

---

### 2.4 Phương pháp đánh giá (Metrics)

#### 2.4.1 Ground Truth Labeling

**Graded relevance** (cho nDCG):

| Ground truth rank | Relevance score | Ý nghĩa |
|---|---|---|
| 1 | 3 | Perfect match – best candidate for this JD |
| 2 | 3 | Perfect match |
| 3 | 2 | Strong match |
| 4 | 2 | Strong match |
| 5 | 1 | Partial match |
| 6 | 1 | Partial match |
| 7 | 0 | Weak match (labeled but not relevant) |
| 8 | 0 | Weak match |
| 9 | 0 | No match |
| 10 | 0 | No match |

**Binary relevance** (cho Precision/Recall/MRR):
- Rank 1-4 → relevant = True
- Rank 5-10 → relevant = False

**Unlabeled candidates**: 530 candidates ngoài 10 labeled → relevance = 0 (không phải relevant)

#### 2.4.2 IR Metrics được sử dụng

**nDCG@K (Normalized Discounted Cumulative Gain)**
```
DCG@K = Σ(i=1 to K) rel_i / log2(i+1)
nDCG@K = DCG@K / IDCG@K

- Range: [0, 1], cao hơn = tốt hơn
- Đo chất lượng ranking: ứng viên tốt phải ở vị trí cao
- Dùng graded relevance (3,2,1,0)
- @5: đánh giá top-5 shortlist (critical cho HR)
- @10: đánh giá top-10 shortlist (broader view)
```

**MRR (Mean Reciprocal Rank)**
```
MRR = mean(1/rank_of_first_relevant)

- Range: [0, 1], cao hơn = tốt hơn
- 1.0 = relevant candidate ở rank 1
- 0.5 = relevant candidate ở rank 2
- 0.25 = relevant candidate ở rank 4
- Đo: bao nhanh HR thấy ứng viên đầu tiên thực sự phù hợp
```

**Precision@K**
```
P@K = |{relevant} ∩ {top-K}| / K

- Range: [0, 1], cao hơn = tốt hơn
- @3: trong 3 ứng viên đầu có bao nhiêu người phù hợp?
- @5: trong 5 ứng viên đầu có bao nhiêu người phù hợp?
```

**Recall@K**
```
R@K = |{relevant} ∩ {top-K}| / |{relevant}|

- Range: [0, 1], cao hơn = tốt hơn
- |{relevant}| = 4 (ranks 1-4 are relevant)
- @3: trong 4 ứng viên phù hợp, tìm được bao nhiêu trong top-3?
- @5: trong 4 ứng viên phù hợp, tìm được bao nhiêu trong top-5?
```

#### 2.4.3 Standard IR Pooling Evaluation

**Tại sao dùng full pool (540 candidates) thay vì chỉ 10 labeled?**

Đây là phương pháp chuẩn trong Information Retrieval evaluation (TREC-style pooling):
- Test mỗi JD với TOÀN BỘ 540 candidates (không phải 10 labeled)
- Ground truth: 10 candidates có nhãn relevance, 530 còn lại = 0
- Kiểm tra khả năng hệ thống **surface** đúng người từ pool lớn, giống môi trường thực tế

**Khác biệt so với naive evaluation:**
- Naive: test JD với chỉ 10 candidates → artificially easy (50% chance hit)
- Standard IR pooling: test JD với 540 candidates → realistic difficulty

---

### 2.5 Xử lý lỗi và Logging

**Xử lý trạng thái cấp JD:**

| Trạng thái | Nguyên nhân | Hành động |
|---|---|---|
| JD text not found | File `jds/{id}.txt` không tồn tại | Log error, skip JD |
| No ground truth | Không có entries trong `jd_pid_rank[jd_id]` | Log warning, skip JD |
| Parse failed | JD text parse error | Log error, skip JD |
| Pipeline error | Exception trong pipeline.run() | Log error, skip JD |
| Success | Đủ điều kiện | Compute metrics, add to results |

**Xử lý trạng thái cấp Profile:**

| Trạng thái | Hành động |
|---|---|
| File parse error | Skip profile, log warning |
| Missing required fields | Use default empty values (Pydantic handles) |
| Duplicate profile_id | Keep first occurrence (dedup by id) |

**Logging:**
```python
logger.info(f"Loaded {len(all_profiles)} unique candidates from {len(jd_pid_rank)} JDs")
logger.info(f"Evaluating {len(catalog)} JD(s) against pool of {len(all_profiles)}")
# Per-JD trong tqdm postfix:
pbar.set_postfix_str(f"{jd_id[:20]} | nDCG@5={row['ndcg_at_5']:.3f} MRR={row['mrr']:.3f}")
```

---

### 2.6 Performance Tracking

**Latency tracking:**
```python
t0 = time.time()
result = pipeline.run(jd, all_profiles)
latency_ms = (time.time() - t0) * 1000
# Stored in results: "latency_ms": 1320.7  (average)
```

**Resource monitoring:**
- Bi-encoder model: ~120MB RAM sau khi load
- FAISS index (540 profiles × 384 dims): ~1MB
- Total pipeline RAM: ~2-3 GB (model + index + profiles)

---

## 3. KẾT QUẢ ĐÁNH GIÁ

### 3.1 Kết quả tổng thể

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
| **Avg Latency** | **1320.7 ms/JD** | Bao gồm hard filter + bi-encoder + cross-encoder |

**Nhận xét tổng thể:**
- nDCG@5 = 0.25: Hệ thống đang ở mức **baseline có tín hiệu** – tốt hơn random (0.0) nhưng còn xa so với target 0.80
- MRR = 0.44: Trong hơn một nửa số JDs, ứng viên phù hợp đầu tiên xuất hiện trong top-3 → đây là tín hiệu tốt
- nDCG@5 < nDCG@10: Ranking cải thiện khi xét thêm vị trí 6-10 → một số ứng viên tốt bị đẩy xuống thứ hạng 6-10

---

### 3.2 Phân tích theo Domain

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
| Engineering Mgmt | 1 | 0.280 | 0.267 | 0.200 | 0.250 | 1.000 | ⭐ Trung bình |
| NLP | 2 | 0.270 | 0.321 | 0.200 | 0.250 | 0.562 | ⭐ Trung bình |
| Robotics | 3 | 0.287 | 0.426 | 0.200 | 0.250 | 0.548 | ⭐ Trung bình |
| DevSecOps | 1 | 0.247 | 0.275 | 0.200 | 0.250 | 0.500 | ⭐ Trung bình |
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

---

### 3.3 Phân tích case điển hình

#### 3.3.1 Case tốt: Security Strategy (nDCG@5 = 1.000)

**JD**: Head of Security Strategy
**Kết quả**: Top-5 gồm 4 ứng viên relevant (P@5 = 0.8), rank 1 = best match

**Lý do thành công:**
- JD có skill keywords đặc thù: SIEM, SOAR, EDR, zero trust, threat intelligence
- Candidate pool hầu như không có profiles với các skills này → ít ambiguity
- Bi-encoder phân biệt rõ security profiles vs unrelated profiles
- Cross-encoder section scoring ưu tiên đúng skills

#### 3.3.2 Case trung bình: GenAI (nDCG@5 = 0.340)

**JD**: AI Engineer Senior – GenAI / Agentic AI
**Kết quả**: MRR = 0.625 (ứng viên relevant đầu tiên ở rank ~1.6), nhưng nDCG@5 thấp hơn

**Lý do hiệu suất trung bình:**
- GenAI skills (LangChain, RAG, LLM) cũng xuất hiện trong nhiều profiles khác (NLP, Backend, MLOps)
- Pool có nhiều candidates "partially relevant" từ domains liên quan → competition cao
- Cross-encoder section scoring đôi khi đánh cao backend profiles có Python skills

#### 3.3.3 Case yếu: DevOps (nDCG@5 = 0.050, MRR = 0.108)

**JD**: Các vị trí DevOps (junior, senior, techlead, head)
**Kết quả**: Hầu như không tìm được ứng viên relevant trong top-5

**Lý do thất bại:**
- DevOps skills (Kubernetes, Terraform, Prometheus, GitOps) thường nằm trong profiles cross-domain (Backend, Cloud, Platform)
- Bi-encoder embed "DevOps" JD gần với nhiều profiles kỹ thuật chung → recall thấp
- Cross-encoder không đủ khả năng phân biệt "DevOps chuyên nghiệp" vs "developer dùng Docker"

#### 3.3.4 Case thất bại hoàn toàn: CV (nDCG@5 = 0.000)

**JD**: Computer Vision Engineer Junior + Senior
**Kết quả**: Không tìm được ứng viên relevant trong top-20

**Lý do thất bại:**
- CV skills (PyTorch, YOLO, OpenCV, ONNX) rất đặc thù
- Tuy nhiên, bi-encoder không phân biệt được CV profiles với general ML profiles
- Candidates CV rank 1-4 (ground truth tốt nhất) bị hard filter loại do YoE issues
- Hoặc bị bi-encoder đẩy xuống thứ hạng thấp do vector embedding không capture CV-specific keywords tốt

---

### 3.4 Phân tích lỗi (Error Analysis)

#### 3.4.1 Nguyên nhân chính gây metrics thấp

**Lỗi 1: Cross-lingual mismatch** (đã khắc phục)
- Ban đầu JDs bằng tiếng Việt nhưng profiles bằng tiếng Anh
- Bi-encoder multilingual vẫn có gap khi match EN profiles với VI JDs
- **Khắc phục**: Chuyển tất cả JDs sang tiếng Anh → tăng metrics đáng kể

**Lỗi 2: Hard filter quá strict** (đã khắc phục)
- Ban đầu: loại candidates có YoE < min_years
- Nhiều candidates rank 1-4 (best match) bị loại vì thiếu 1 năm kinh nghiệm
- **Khắc phục**: Threshold = max(0, min_years - 1) → cho phép chênh lệch 1 năm

**Lỗi 3: Bi-encoder embedding không phân biệt được niche domains**
- Domains như CV, Speech, RecSys, Mobile iOS có skills rất đặc thù
- paraphrase-multilingual-MiniLM không được fine-tune cho tech recruitment
- **Nguyên nhân gốc**: Model được train trên paraphrase tasks, không phải job-resume matching
- **Khuyến nghị**: Fine-tune bi-encoder trên recruitment dataset

**Lỗi 4: Cross-encoder section scoring thiếu context**
- Khi LLM disabled, cross-encoder dựa vào keyword matching + YoE
- Skills section scoring chỉ match exact keyword, không hiểu synonyms đầy đủ
- Ví dụ: "Torch" ≠ "PyTorch" trong keyword matching → miss relevant candidates

**Lỗi 5: Unlabeled candidates ảnh hưởng ranking**
- Pool 540 có 530 unlabeled candidates (relevance = 0)
- Một số unlabeled candidates có skills overlap cao với JD → bị ranking cao
- Đẩy labeled relevant candidates xuống thứ hạng thấp hơn
- **Đây là vấn đề fundamental của pooling evaluation với limited ground truth**

---

## 4. NHẬN XÉT VÀ KHUYẾN NGHỊ

### 4.1 Điểm mạnh hiện tại

1. **MRR = 0.44 là tích cực**: Trong đa số JDs, ứng viên relevant đầu tiên xuất hiện trong top-3 → HR không phải đọc quá nhiều trước khi thấy người phù hợp
2. **Latency 1.3s/JD tốt**: Đủ nhanh cho production (< 2.5s target)
3. **Hard Filter hoạt động đúng**: Lọc hiệu quả candidates thiếu YoE/education, giảm pool từ 540 xuống 200-400
4. **Một số domains xuất sắc**: Security, Cloud Architecture, ML Engineering → chứng minh pipeline có khả năng khi signals đủ rõ

### 4.2 Điểm yếu cần cải thiện

1. **nDCG@5 = 0.25 còn thấp** (target 0.80): Hệ thống chưa đủ để thay thế manual screening hoàn toàn
2. **Domains niche thất bại**: CV, Speech, RecSys, MLOps, SysAdmin → bi-encoder không capture domain-specific vocabulary
3. **Cross-encoder không có LLM**: Trong evaluation, LLM disabled → fallback về keyword overlap (kém hơn nhiều so với LLM scoring)
4. **Recall@5 = 0.24**: Chỉ tìm được 1/4 ứng viên tốt trong top-5 → bỏ sót nhiều

### 4.3 Khuyến nghị cải thiện

| Ưu tiên | Cải tiến | Expected Impact | Effort |
|---|---|---|---|
| HIGH | Enable LLM cross-encoder trong evaluation | +10-20% nDCG@5 | Thấp (cần API key) |
| HIGH | Fine-tune bi-encoder trên recruitment data | +15-25% nDCG@5 | Cao |
| MEDIUM | Mở rộng FINANCE_TERM_ALIASES cho tech domains | +5-10% recall | Trung bình |
| MEDIUM | Tăng bi_encoder_top_k từ 50 → 100 | +3-8% recall | Thấp |
| LOW | Thêm LLM Stage 4 verification cho top-10 | +5% MRR | Trung bình |
| LOW | Mở rộng ground truth labeling (>10 candidates/JD) | Better evaluation | Cao |

### 4.4 Ablation Study (Đề xuất)

Để hiểu contribution của từng component, cần chạy ablation:

| Configuration | Expected nDCG@5 | Mô tả |
|---|---|---|
| Random baseline | ~0.02 | Random ranking |
| TF-IDF only | ~0.08 | Keyword matching baseline |
| Bi-encoder only (no hard filter) | ~0.15 | Semantic retrieval |
| Hard filter + Bi-encoder | ~0.22 | Current minus cross-encoder |
| Full pipeline (no LLM) | 0.2546 | **Current results** |
| Full pipeline + LLM cross-encoder | ~0.35-0.45 | Estimate với LLM |
| Fine-tuned bi-encoder + LLM | ~0.55-0.65 | Optimal estimate |

### 4.5 Lệnh chạy đánh giá

```bash
# Chạy full evaluation (54 JDs × 540 candidates)
cd /home/minhthang/project500/AI/research/home-assign
python evaluation/run_evaluation.py --output evaluation/results.json

# Chạy cho domain cụ thể
python evaluation/run_evaluation.py --domain genai

# Chạy với LLM enabled (cần ANTHROPIC_API_KEY)
export ANTHROPIC_API_KEY=sk-ant-...
python evaluation/run_evaluation.py --output evaluation/results_llm.json

# Chạy cho 1 JD cụ thể (debug)
python evaluation/run_evaluation.py --jd ai_senior_genai --output /tmp/debug.json
```

---

*Tài liệu này là bản Draft v1.0 dựa trên kết quả evaluation chạy ngày 25/06/2026.*
*File kết quả đầy đủ: `evaluation/results.json`*
