# TÀI LIỆU PHÂN TÍCH YÊU CẦU NGƯỜI DÙNG
## Hệ thống AI Tuyển dụng Tự động – Techcombank Recruitment AI

| Thông tin | Giá trị |
|---|---|
| Mã hiệu dự án | TCB-RECRUIT-AI-2025 |
| Mã hiệu tài liệu | PTYC-TCB-RECRUIT-AI-001 |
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
   - 1.1 Mục đích tài liệu
   - 1.2 Phạm vi tài liệu
   - 1.3 Định nghĩa thuật ngữ và các từ viết tắt
   - 1.4 Tài liệu tham khảo
   - 1.5 Mô tả tài liệu
2. TỔNG QUAN VỀ HỆ THỐNG
   - 2.1 Phát biểu bài toán
   - 2.2 Mục tiêu hệ thống
   - 2.3 Phạm vi hệ thống
3. THỐNG NHẤT DANH SÁCH CÁC NGUỒN DỮ LIỆU
4. THỐNG NHẤT YÊU CẦU CHỨC NĂNG / NGHIỆP VỤ
5. CÁC YÊU CẦU PHI CHỨC NĂNG
6. TIÊU CHUẨN NGHIỆM THU HỆ THỐNG

---

## 1. GIỚI THIỆU

### 1.1 Mục đích tài liệu

Tài liệu Phân tích yêu cầu người dùng (PTYC) này trình bày một cách tường minh các yêu cầu về hệ thống AI Tuyển dụng Tự động cho Techcombank, bao gồm mục tiêu, phạm vi, các quy trình nghiệp vụ sau khi được tự động hóa, các yêu cầu chức năng và phi chức năng, cùng tiêu chuẩn nghiệm thu hệ thống.

Tài liệu này được sử dụng để:
- Làm cơ sở thống nhất giữa bộ phận đặt hàng (HR Techcombank) và đội phát triển
- Làm đầu vào cho quá trình thiết kế và xây dựng hệ thống
- Làm căn cứ nghiệm thu sản phẩm khi bàn giao

### 1.2 Phạm vi tài liệu

Tài liệu bao gồm các yêu cầu liên quan đến 3 thành phần chính của hệ thống:

1. **LinkedIn Data Scraper Engine** – thu thập dữ liệu ứng viên từ LinkedIn theo từ khóa tìm kiếm
2. **Job Matching Engine** – tính điểm phù hợp giữa mô tả công việc (JD) và hồ sơ ứng viên
3. **Anti-Match & Profile Credibility Filter** – lọc ứng viên không phù hợp và phát hiện hồ sơ thổi phồng

Phạm vi ngoài tài liệu này:
- Hệ thống quản lý nhân sự (HRIS) nội bộ của Techcombank
- Quy trình phỏng vấn và onboarding sau khi tuyển dụng
- Tích hợp với ATS (Applicant Tracking System) ngoài

### 1.3 Định nghĩa thuật ngữ và các từ viết tắt

| Thuật ngữ / Viết tắt | Định nghĩa |
|---|---|
| JD | Job Description – Mô tả công việc |
| ATS | Applicant Tracking System – Hệ thống quản lý ứng viên |
| NLP | Natural Language Processing – Xử lý ngôn ngữ tự nhiên |
| FAISS | Facebook AI Similarity Search – Thư viện tìm kiếm vector |
| Bi-encoder | Mô hình mã hóa độc lập JD và Profile thành vector; so sánh bằng cosine similarity |
| Cross-encoder | Mô hình mã hóa cặp (JD, Profile) cùng nhau; cho độ chính xác cao hơn |
| LLM | Large Language Model – Mô hình ngôn ngữ lớn (ví dụ: Claude Haiku) |
| RAG | Retrieval-Augmented Generation – Kỹ thuật tìm kiếm kết hợp sinh văn bản |
| Hard Filter | Bộ lọc cứng: loại ứng viên không đáp ứng điều kiện tối thiểu |
| Residential Proxy | Proxy sử dụng IP dân cư thật (không phải datacenter) |
| Playwright | Framework tự động hóa trình duyệt (Microsoft) |
| Stealth | Kỹ thuật ẩn dấu hiệu automation khỏi hệ thống phát hiện |
| nDCG | Normalized Discounted Cumulative Gain – Metric đánh giá chất lượng ranking |
| MRR | Mean Reciprocal Rank – Metric đánh giá vị trí kết quả đầu tiên đúng |
| SHAP | SHapley Additive exPlanations – Phương pháp giải thích AI |
| YoE | Years of Experience – Số năm kinh nghiệm |
| ANN | Approximate Nearest Neighbor – Tìm kiếm láng giềng gần nhất xấp xỉ |

### 1.4 Tài liệu tham khảo

| STT | Tên tài liệu | Nguồn | Ghi chú |
|---|---|---|---|
| 1 | Task Requirement – Techcombank Take-Home Assignment | Techcombank HR | Yêu cầu gốc từ đề bài |
| 2 | LinkedIn Terms of Service | linkedin.com | Điều khoản sử dụng LinkedIn |
| 3 | Resume2Vec: Matching Resumes to Job Descriptions | arXiv:2501.00235 (2025) | Baseline bi-encoder |
| 4 | Sentence-BERT: Sentence Embeddings using Siamese BERT | arXiv:1908.10084 | Bi-encoder model |
| 5 | FAISS: A Library for Efficient Similarity Search | Meta AI Research | Vector search engine |
| 6 | Anthropic Claude API Documentation | docs.anthropic.com | LLM integration |

### 1.5 Mô tả tài liệu

Tài liệu được tổ chức theo 6 phần:

- **Phần 1**: Giới thiệu – Mục đích, phạm vi, thuật ngữ, tài liệu tham khảo
- **Phần 2**: Tổng quan hệ thống – Bài toán, mục tiêu, phạm vi, người dùng
- **Phần 3**: Nguồn dữ liệu – Danh sách nguồn dữ liệu đầu vào/ra
- **Phần 4**: Yêu cầu chức năng – Quy trình nghiệp vụ và chức năng chi tiết
- **Phần 5**: Yêu cầu phi chức năng – Bảo mật, hiệu năng, ổn định
- **Phần 6**: Tiêu chuẩn nghiệm thu – Điều kiện chấp nhận hệ thống

---

## 2. TỔNG QUAN VỀ HỆ THỐNG

### 2.1 Phát biểu bài toán

#### 2.1.1 Tổng quan bài toán

Quy trình tuyển dụng tại Techcombank hiện nay gặp phải ba vấn đề lớn:

1. **Tìm kiếm ứng viên thủ công**: HR phải tìm kiếm thủ công trên LinkedIn, tốn nhiều giờ để tìm và lọc ứng viên phù hợp cho mỗi JD
2. **Thiếu công cụ so khớp thông minh**: Khi nhận hồ sơ, HR phải đọc thủ công và so sánh từng hồ sơ với yêu cầu JD – không có scoring tự động
3. **Hồ sơ thổi phồng**: Ứng viên LinkedIn thường dùng buzzwords và kỹ năng phóng đại, khiến HR khó đánh giá thực chất

Bài toán đặt ra: xây dựng hệ thống AI tự động hóa toàn bộ chu trình – từ thu thập dữ liệu ứng viên, tính điểm phù hợp, đến lọc hồ sơ không đáng tin cậy – nhằm giảm tải công việc thủ công và cải thiện chất lượng shortlist.

#### 2.1.2 Hiện trạng quy trình nghiệp vụ

Quy trình tuyển dụng hiện tại tại Techcombank gồm các bước:

1. **Recruiter nhận JD** từ hiring manager (dạng Word/email)
2. **Recruiter tìm kiếm thủ công** trên LinkedIn: gõ từ khóa, xem từng profile, copy thông tin vào file Excel
3. **Recruiter lọc thủ công**: đọc từng hồ sơ, gạch chân yêu cầu, đánh dấu "phù hợp / không phù hợp"
4. **Recruiter soạn shortlist**: tập hợp 10-15 ứng viên tiềm năng gửi lên hiring manager
5. **Hiring manager phỏng vấn**: từ shortlist, lựa chọn 3-5 người để phỏng vấn

**Bottleneck**: Bước 2 và 3 chiếm 70-80% thời gian, thường mất 2-4 ngày/JD với 1 recruiter

#### 2.1.3 Hiện trạng hạ tầng dữ liệu

- Chưa có cơ sở dữ liệu ứng viên tập trung – thông tin lưu dưới dạng file Excel rời rạc
- Chưa có hệ thống ATS nào tích hợp LinkedIn scraping
- Hạ tầng server hiện tại: máy chủ on-premise với Python 3.11, RAM 16GB, không có GPU
- Dữ liệu LinkedIn profile: dạng unstructured HTML, cần parse và normalize

### 2.2 Mục tiêu hệ thống

Hệ thống AI Tuyển dụng Techcombank phải đạt được các mục tiêu sau:

| STT | Mục tiêu | KPI đo lường |
|---|---|---|
| 1 | Tự động thu thập hồ sơ ứng viên từ LinkedIn theo từ khóa | ≥ 25 profiles/session, ≥ 70% extraction success rate |
| 2 | Trích xuất đầy đủ 6 trường dữ liệu từ mỗi profile | ≥ 90% field completeness |
| 3 | Tính điểm phù hợp JD-Profile và xếp hạng ứng viên | nDCG@10 ≥ 0.25 trên tập evaluation |
| 4 | Lọc bỏ hồ sơ thổi phồng trước khi đưa vào matching | Precision (reject) ≥ 80% |
| 5 | Giảm thời gian shortlisting từ 2-4 ngày xuống < 4 giờ | Time-to-shortlist ≤ 4h |
| 6 | Cung cấp REST API để tích hợp với hệ thống nội bộ | API latency ≤ 2s/JD (pool 500) |

### 2.3 Phạm vi hệ thống

#### 2.3.1 Danh sách nhóm người sử dụng hệ thống

```
Người sử dụng hệ thống
├── HR Recruiter (Primary User)
│   ├── Tạo task scraping LinkedIn theo từ khóa
│   ├── Nhập JD để chạy matching
│   └── Xem shortlist ứng viên với giải thích điểm số
├── Hiring Manager
│   ├── Xem shortlist được HR chuẩn bị
│   └── Phản hồi về chất lượng shortlist
└── System Admin
    ├── Quản lý tài khoản LinkedIn và proxy
    └── Cấu hình hệ thống và theo dõi tình trạng
```

**Mô tả chi tiết:**

- **HR Recruiter**: Người dùng chính, sử dụng hệ thống hàng ngày. Nhập từ khóa tìm kiếm LinkedIn, upload JD, nhận shortlist có điểm số. Không yêu cầu kiến thức kỹ thuật.
- **Hiring Manager**: Người nhận kết quả cuối cùng từ HR. Chỉ đọc shortlist, không tương tác trực tiếp với hệ thống.
- **System Admin**: Cấu hình tài khoản LinkedIn, proxy rotation, kiểm soát hạ tầng. Yêu cầu kiến thức kỹ thuật.

#### 2.3.2 Mô hình tổng thể hệ thống

```
┌─────────────────────────────────────────────────────────────────┐
│                    TECHCOMBANK RECRUITMENT AI                    │
├─────────────────────────────────────────────────────────────────┤
│                                                                   │
│  HR Recruiter ──► [Web UI / API] ──► [Task Manager]             │
│                                           │                       │
│                              ┌────────────┴────────────┐         │
│                              │                          │         │
│                    [PART 1: Scraper]        [PART 2&3: Matcher]  │
│                    LinkedIn → Profiles      JD + Profiles → Rank │
│                              │                          │         │
│                              └────────────┬────────────┘         │
│                                           │                       │
│                              [Profile Storage / JSON]             │
└─────────────────────────────────────────────────────────────────┘
```

---

## 3. THỐNG NHẤT DANH SÁCH CÁC NGUỒN DỮ LIỆU

### 3.1 Danh sách nguồn dữ liệu

| STT | Tên nguồn | Loại | Mô tả | Định dạng |
|---|---|---|---|---|
| 1 | LinkedIn Profile Pages | External / Web | Trang hồ sơ công khai của ứng viên trên LinkedIn | HTML (scraped) |
| 2 | LinkedIn Search Results | External / Web | Kết quả tìm kiếm theo từ khóa trên LinkedIn | HTML (scraped) |
| 3 | Job Description (JD) | Internal / Manual Input | File mô tả công việc do HR upload | .docx / .txt |
| 4 | Profile JSON Store | Internal / Generated | Hồ sơ ứng viên sau khi chuẩn hóa và lưu trữ | JSON |
| 5 | Evaluation Dataset | Internal / Synthetic | Dữ liệu đánh giá: 54 JDs × 10 candidates | JSON |

### 3.2 Danh sách bảng nguồn (Data Schema)

**Bảng 1: LinkedInProfile** – Cấu trúc hồ sơ ứng viên sau scraping

| Field | Type | Mô tả |
|---|---|---|
| profile_id | string | ID duy nhất của profile (hash từ URL) |
| full_name | string | Họ và tên đầy đủ |
| current_title | string | Chức danh hiện tại |
| current_company | string | Công ty hiện tại |
| location | string | Địa điểm làm việc |
| summary | string | Phần giới thiệu bản thân |
| experience | list[WorkExperience] | Danh sách kinh nghiệm làm việc |
| education | list[Education] | Danh sách học vấn |
| skills | list[Skill] | Danh sách kỹ năng + số lần được endorse |
| certifications | list[string] | Danh sách chứng chỉ |
| scraped_at | datetime | Thời điểm scraping |

**Bảng 2: JobDescription** – Cấu trúc JD sau khi parse

| Field | Type | Mô tả |
|---|---|---|
| job_id | string | ID định danh JD |
| title | string | Tên vị trí |
| company | string | Tên công ty |
| description | string | Nội dung JD gốc |
| hard_criteria.min_years_experience | float | Số năm kinh nghiệm tối thiểu |
| hard_criteria.required_education_level | string | Trình độ học vấn tối thiểu |
| hard_criteria.required_certifications | list[string] | Chứng chỉ bắt buộc |
| hard_criteria.required_skills | list[string] | Kỹ năng bắt buộc |
| preferred_skills | list[string] | Kỹ năng ưu tiên |
| domain | string | Lĩnh vực công việc |

---

## 4. THỐNG NHẤT YÊU CẦU CHỨC NĂNG / NGHIỆP VỤ

### 4.1 Phần 1: LinkedIn Data Scraper Engine

#### 4.1.1 Quy trình nghiệp vụ

**Thông tin chung:**
Quy trình này mô tả các bước HR Recruiter sử dụng hệ thống để thu thập hồ sơ ứng viên từ LinkedIn theo từ khóa tìm kiếm. Tác nhân tham gia: HR Recruiter, System Admin.

**Luồng quy trình:**

```
[Bắt đầu]
    │
    ▼
1. HR nhập từ khóa tìm kiếm (VD: "Data Scientist", "Risk Manager")
    │
    ▼
2. Hệ thống tạo task scraping (async)
    │
    ▼
3. [Tự động] Bot LinkedIn đăng nhập với tài khoản + proxy được chỉ định
    │
    ▼
4. [Tự động] Tìm kiếm và thu thập danh sách profile theo từ khóa
    │
    ▼
5. [Tự động] Truy cập từng profile, extract 6 trường dữ liệu
    │
    ▼
6. HR theo dõi tiến độ qua API (polling)
    │
    ▼
7. [Tự động] Kết thúc session (sau max profiles hoặc gặp block)
    │
    ▼
8. HR download danh sách profiles (JSON)
    │
    ▼
[Kết thúc]
```

**Mô tả các bước:**

| Bước | Tác nhân | Hành động | Input | Output |
|---|---|---|---|---|
| 1 | HR Recruiter | Nhập từ khóa tìm kiếm, số lượng profiles cần lấy | search_keyword, max_profiles | Task ID |
| 2 | Hệ thống | Tạo task scraping, enqueue vào background thread | Task ID | Task status: PENDING |
| 3 | Bot | Khởi động Playwright, cấu hình proxy + stealth, đăng nhập LinkedIn | Account credentials, proxy | LinkedIn session |
| 4 | Bot | Chạy search, thu thập danh sách profile URLs từ trang kết quả | search_keyword | List[profile_url] |
| 5 | Bot | Truy cập từng profile URL, parse HTML, extract 6 trường: Full Name, Title, Company, Work History, Skills, Education | profile_url | LinkedInProfile JSON |
| 6 | HR Recruiter | Gọi API GET /tasks/{id} để xem log và số profiles đã thu thập | Task ID | Task detail + progress |
| 7 | Bot | Đạt đủ số lượng hoặc phát hiện block → dừng session, lưu kết quả | - | Profile list JSON file |
| 8 | HR Recruiter | Gọi API GET /tasks/{id}/download để tải về danh sách profiles | Task ID | profiles.json |

#### 4.1.2 Yêu cầu chi tiết chức năng

**Chức năng 1.1: Tạo và quản lý task scraping**

| Thông tin | Chi tiết |
|---|---|
| Mã chức năng | F1.1 |
| Tên chức năng | Tạo task scraping LinkedIn |
| Tác nhân | HR Recruiter |
| Mô tả | HR nhập từ khóa tìm kiếm và số lượng tối đa profiles cần scrape, hệ thống tạo task nền và trả về task ID |
| Input | search_keyword (string), max_profiles (int, default 50) |
| Output | {task_id, status: "PENDING", created_at} |
| Điều kiện tiên quyết | Có ít nhất 1 tài khoản LinkedIn còn khả dụng |
| Luồng chính | HR POST /api/tasks → Hệ thống kiểm tra account pool → Tạo task → Khởi động thread |
| Luồng phụ | Không có account khả dụng → trả về lỗi 503 với message "Tất cả tài khoản đang bận" |

**Chức năng 1.2: Thu thập dữ liệu ứng viên**

| Thông tin | Chi tiết |
|---|---|
| Mã chức năng | F1.2 |
| Tên chức năng | Scrape LinkedIn profiles |
| Tác nhân | Hệ thống (bot tự động) |
| Mô tả | Bot sử dụng Playwright + Stealth + Residential Proxy để thu thập dữ liệu từ LinkedIn |
| 6 trường bắt buộc | Full Name, Current Title, Current Company, Work History (company, title, dates, description), Skills (name + endorsements), Education (degree, institution, year) |
| Cơ chế anti-detection | (1) Playwright stealth: ẩn navigator.webdriver, spoof WebGL/Canvas; (2) Residential proxy rotation; (3) Human behavior simulation: random delay 2-5s, Bezier mouse movement, realistic scroll |
| Xử lý lỗi | 403/429 detection → rotate proxy; CAPTCHA detected → pause session, alert admin; account suspended → mark account as dead, switch to next |

**Chức năng 1.3: Theo dõi tiến độ và download kết quả**

| Thông tin | Chi tiết |
|---|---|
| Mã chức năng | F1.3 |
| Tên chức năng | Theo dõi task và tải kết quả |
| Tác nhân | HR Recruiter |
| API | GET /api/tasks/{id} → trả về status, logs, số profiles đã thu thập; GET /api/tasks/{id}/download → tải về file JSON |

---

### 4.2 Phần 2: Job Matching Engine

#### 4.2.1 Quy trình nghiệp vụ

**Thông tin chung:**
Quy trình so khớp JD với hồ sơ ứng viên. Tác nhân: HR Recruiter. Hệ thống sử dụng 4-stage pipeline để xếp hạng ứng viên.

**Luồng quy trình:**

```
[Bắt đầu]
    │
    ▼
1. HR upload JD file (.docx / .txt) hoặc nhập text trực tiếp
    │
    ▼
2. [Tự động] JD Parser trích xuất hard criteria + skills
    │
    ▼
3. [Tự động] Stage 1 – Hard Filter: loại ứng viên không đáp ứng
    │       điều kiện bắt buộc (YoE, education, certs)
    ▼
4. [Tự động] Stage 2 – Bi-Encoder: tìm kiếm ngữ nghĩa nhanh, lấy top-50
    │
    ▼
5. [Tự động] Stage 3 – Cross-Encoder: đánh giá chi tiết, lấy top-20
    │
    ▼
6. HR xem shortlist: top 20 ứng viên với điểm số và giải thích
    │
    ▼
[Kết thúc]
```

#### 4.2.2 Yêu cầu chi tiết chức năng

**Chức năng 2.1: Parse Job Description**

| Thông tin | Chi tiết |
|---|---|
| Mã chức năng | F2.1 |
| Tên chức năng | Phân tích và chuẩn hóa JD |
| Mô tả | Trích xuất thông tin có cấu trúc từ JD dạng văn bản tự do |
| Phương pháp | LLM (Claude Haiku) khi có API key; fallback về regex |
| Output | {min_years_experience, education_level, required_certifications, required_skills, preferred_skills, domain} |

**Chức năng 2.2: Hard Criteria Filter (Stage 1)**

| Thông tin | Chi tiết |
|---|---|
| Mã chức năng | F2.2 |
| Tên chức năng | Lọc cứng theo tiêu chí bắt buộc |
| Tiêu chí lọc | (1) YoE: candidate_yoe ≥ min_yoe - 1 năm (cho phép chênh lệch 1 năm); (2) Education: candidate_level ≥ required_level; (3) Certifications: có ít nhất 1 chứng chỉ trong danh sách yêu cầu |
| Output | (passed: bool, rejection_reasons: list[string]) |

**Chức năng 2.3: Bi-Encoder Retrieval (Stage 2)**

| Thông tin | Chi tiết |
|---|---|
| Mã chức năng | F2.3 |
| Tên chức năng | Tìm kiếm ngữ nghĩa nhanh |
| Mô hình | paraphrase-multilingual-MiniLM-L12-v2 (Sentence Transformers) |
| Cơ chế | Encode JD text → query vector; Encode profile text → candidate vectors; FAISS ANN search → top-K |
| Latency | < 200ms cho 500 ứng viên |
| Output | Top-50 profiles được sắp xếp theo cosine similarity |

**Chức năng 2.4: Cross-Encoder Reranking (Stage 3)**

| Thông tin | Chi tiết |
|---|---|
| Mã chức năng | F2.4 |
| Tên chức năng | Đánh giá chi tiết và xếp hạng lại |
| Cơ chế | Kết hợp: (1) LLM holistic score (Claude Haiku) – 50%; (2) Section-by-section scoring – 50% |
| Trọng số section | Skills Match 35%, Experience 30%, Education 15%, Certifications 12%, Career Trajectory 8% |
| Output | Top-20 MatchResult với final_score (0-100), subscores, matched_skills, skill_gaps, llm_narrative |

**Chức năng 2.5: Xem shortlist và giải thích**

| Thông tin | Chi tiết |
|---|---|
| Mã chức năng | F2.5 |
| Tên chức năng | Hiển thị kết quả xếp hạng |
| Output bắt buộc | Rank, tên ứng viên, công ty hiện tại, điểm tổng, breakdown điểm theo từng tiêu chí, top matching skills, skill gaps, LLM narrative (lý do 1 câu) |

---

### 4.3 Phần 3: Anti-Match & Profile Credibility Filter

#### 4.3.1 Quy trình nghiệp vụ

**Thông tin chung:**
Quy trình kiểm tra độ tin cậy của hồ sơ trước khi đưa vào matching. Gồm 3 tầng kiểm tra từ đơn giản đến phức tạp.

**Luồng quy trình:**

```
[Profile đầu vào]
    │
    ▼
Tier 1: Hard Rules (Zero-cost)
    ├── Pass → Tier 2
    └── Fail (score > 45) → HARD_REJECT
         │
         ▼
Tier 2: Semantic Cross-Validation (NLP)
    ├── Pass (score ≥ 55) → Tier 3 (top candidates only)
    ├── Trung bình (35-54) → REVIEW
    └── Fail (score < 35) → SOFT_REJECT
         │
         ▼
Tier 3: LLM Deep Analysis (top candidates only)
    ├── ACCEPT → vào Matching Pipeline
    ├── REVIEW → flag cho HR xem xét
    └── REJECT → loại khỏi pool
```

#### 4.3.2 Yêu cầu chi tiết chức năng

**Chức năng 3.1: Tier 1 – Hard Rules**

| Kiểm tra | Mô tả | Red Flag (+15 điểm/vi phạm) |
|---|---|---|
| Temporal Consistency | Phát hiện 2 jobs cùng thời gian (overlap), ngày tốt nghiệp > ngày làm việc đầu tiên | +15 điểm/vi phạm |
| Structural Anomaly | > 30 skills với < 3 năm kinh nghiệm; mô tả công việc giống nhau ở nhiều vị trí | +15 điểm/vi phạm |
| Seniority Regression | VP → Intern (giảm cấp bậc không hợp lý trong career path) | +15 điểm/vi phạm |

**Chức năng 3.2: Tier 2 – Semantic Cross-Validation**

| Kiểm tra | Mô tả | Trọng số |
|---|---|---|
| Title ↔ Description Alignment | Cosine similarity giữa job title embedding và job description embedding | 25% |
| Skills ↔ Work History | Tỷ lệ kỹ năng được chứng minh bởi job descriptions | 25% |
| Endorsement Plausibility | Tenure-to-skill-depth ratio (6 tháng ≠ "Expert") | 20% |
| Buzzword Density | TF-IDF buzzword ratio so với industry baseline | 15% |
| Career Coherence | Tính nhất quán trong career progression | 15% |

**Chức năng 3.3: Tier 3 – LLM Deep Analysis**

| Thông tin | Chi tiết |
|---|---|
| Mô hình | Claude Sonnet (chỉ dùng cho top 20-50 candidates) |
| Prompt | Chain-of-thought: đánh giá Title-Description alignment, Skill-Experience coherence, Career narrative, Buzzword vs substance ratio → "bản chất thật của profile" |
| Output | {true_nature, credibility_score, red_flags[], verdict: ACCEPT/REVIEW/REJECT} |

---

## 5. CÁC YÊU CẦU PHI CHỨC NĂNG

### 5.1 Yêu cầu bảo mật hệ thống – ATTT

- **Credential bảo mật**: Tài khoản LinkedIn và API keys được lưu trong file `.env`, không commit lên VCS
- **API authentication**: Không yêu cầu auth trong giai đoạn prototype (CORS mở cho localhost), production cần JWT
- **Proxy credential**: Username/password proxy được encrypt trong cấu hình, không log ra console
- **Data privacy**: Hồ sơ ứng viên lưu local, không gửi lên bên thứ ba (trừ LLM API cho top-K candidates)
- **ANTHROPIC_API_KEY**: Lưu trong env variable, không hardcode trong code

### 5.2 Yêu cầu sao lưu

- Profiles đã scrape lưu tại `output/` dưới dạng JSON files, có thể restore
- Task state lưu tại `tasks/` dưới dạng JSON files, persist qua restart server
- Không yêu cầu database backup trong giai đoạn prototype

### 5.3 Yêu cầu về tính ổn định

- Server phải restart được sau khi crash mà không mất task đang chạy (tasks được lưu disk)
- Scraper phải xử lý được: CAPTCHA (pause và alert), rate limit 429 (exponential backoff), network timeout (retry 3 lần)
- Khi hết tất cả accounts, hàng đợi task chờ đến khi có account khả dụng (không drop task)

### 5.4 Yêu cầu về hiệu năng

| Chức năng | Target |
|---|---|
| API response time (create task) | < 200ms |
| Scraping throughput | 15-40 profiles/session/account |
| Bi-encoder retrieval (500 candidates) | < 200ms |
| Cross-encoder reranking (50 candidates) | < 2s (without LLM); < 30s (with LLM) |
| Full pipeline latency (500 candidates, no LLM) | < 2.5s |

### 5.5 Yêu cầu về giao tiếp

#### 5.5.1 Giao diện người dùng

- Giao diện Web (React hoặc Streamlit) hiển thị: danh sách task, trạng thái scraping, kết quả matching với bảng xếp hạng
- Mobile-friendly không yêu cầu (desktop only)

#### 5.5.2 Giao tiếp phần cứng

- Chạy trên máy server có CPU ≥ 4 cores, RAM ≥ 8GB (16GB recommended)
- GPU không bắt buộc (mô hình bi-encoder chạy CPU)
- Cần kết nối internet ổn định (tối thiểu 10 Mbps)

#### 5.5.3 Giao tiếp phần mềm bên ngoài

| Hệ thống bên ngoài | Mục đích | Giao thức |
|---|---|---|
| LinkedIn.com | Nguồn dữ liệu scraping | HTTPS (Playwright) |
| Residential Proxy Provider | Ẩn IP scraping | HTTP proxy |
| Anthropic Claude API | LLM JD parsing + cross-encoder scoring | HTTPS REST |
| HuggingFace (model download) | Tải pre-trained bi-encoder model | HTTPS |

### 5.6 Yêu cầu về tính hỗ trợ

- Code được viết bằng Python 3.11+, có docstring và comment cho các logic phức tạp
- Logging với `loguru` ở mức INFO/DEBUG để hỗ trợ debugging
- README.md hướng dẫn cài đặt và chạy hệ thống

### 5.7 Yêu cầu về công nghệ và các ràng buộc

| Ràng buộc | Mô tả |
|---|---|
| Không dùng LinkedIn Official API | Theo yêu cầu đề bài – chỉ dùng scraping |
| Không dùng data broker API | Theo yêu cầu đề bài |
| Python 3.11+ | Ngôn ngữ lập trình bắt buộc |
| Open-source ML models | Bi-encoder phải là open-source (sentence-transformers) |
| LLM API optional | Hệ thống phải hoạt động khi không có ANTHROPIC_API_KEY (fallback) |

### 5.8 Các yêu cầu tài liệu người dùng và hỗ trợ trực tuyến

- README.md: hướng dẫn cài đặt, cấu hình `.env`, khởi động server
- Tài liệu API: FastAPI auto-generated Swagger UI tại `/docs`
- Tài liệu này (PTYC): giải thích nghiệp vụ và yêu cầu cho team phát triển

### 5.9 Các thành phần mua ngoài

| Thành phần | Nhà cung cấp | Chi phí ước tính |
|---|---|---|
| Residential Proxy | Bright Data / Oxylabs | ~$400-800/tháng |
| Anthropic Claude API | Anthropic | ~$0.80/M input tokens (Haiku) |
| HuggingFace Models | HuggingFace | Free (open-source) |
| LinkedIn Premium | LinkedIn | Optional, tăng giới hạn views |

### 5.10 Yêu cầu về vận hành khai thác

- Deploy trên máy server on-premise hoặc VM cloud (AWS EC2, GCP Compute)
- Khởi động bằng: `uvicorn server:app --host 0.0.0.0 --port 8000`
- Monitoring: log file `server.log`, alert khi account bị block
- Bảo trì: cập nhật proxy, luân chuyển tài khoản LinkedIn định kỳ

---

## 6. TIÊU CHUẨN NGHIỆM THU HỆ THỐNG

### 6.1 Nghiệm thu Phần 1 – LinkedIn Scraper

| STT | Tiêu chí | Phương pháp kiểm tra | Ngưỡng nghiệm thu |
|---|---|---|---|
| TC1.1 | Extraction success rate | Chạy scrape 100 profiles, đếm profiles hợp lệ | ≥ 70% |
| TC1.2 | Field completeness | Kiểm tra 6 trường bắt buộc trên 50 profiles | ≥ 90% |
| TC1.3 | Data accuracy | Spot-check thủ công 20 profiles so với LinkedIn thật | ≥ 95% |
| TC1.4 | Session duration | Đo số profiles trước khi bị block/timeout | ≥ 25 profiles |
| TC1.5 | Anti-detection bypass | Đo % request không bị 403/429/CAPTCHA trong 1 giờ | ≥ 80% |

### 6.2 Nghiệm thu Phần 2 – Job Matching Engine

| STT | Tiêu chí | Phương pháp kiểm tra | Ngưỡng nghiệm thu |
|---|---|---|---|
| TC2.1 | nDCG@5 trên evaluation set | Chạy run_evaluation.py trên 54 JDs × 540 candidates | ≥ 0.25 |
| TC2.2 | MRR trên evaluation set | Như trên | ≥ 0.40 |
| TC2.3 | Pipeline latency | Đo thời gian chạy 1 JD với 500 candidates (no LLM) | ≤ 2.5s |
| TC2.4 | Hard filter correctness | Kiểm tra 20 cases: candidates bị reject đúng lý do | 100% |
| TC2.5 | API response | POST /api/tasks/{id}/match với JD và 50 candidates | ≤ 5s |

### 6.3 Nghiệm thu Phần 3 – Credibility Filter

| STT | Tiêu chí | Phương pháp kiểm tra | Ngưỡng nghiệm thu |
|---|---|---|---|
| TC3.1 | Precision (reject) | Tạo 20 profiles thổi phồng rõ ràng, kiểm tra tỷ lệ phát hiện | ≥ 80% |
| TC3.2 | False positive rate | Tạo 20 profiles genuine, kiểm tra tỷ lệ bị reject nhầm | ≤ 15% |
| TC3.3 | Tier 1 rule accuracy | Kiểm tra 10 cases temporal overlap, 10 cases skill anomaly | 100% |

---

*Tài liệu này là bản Draft v1.0, chưa qua phê duyệt chính thức. Mọi thay đổi yêu cầu cập nhật vào Bảng Ghi nhận Thay đổi.*
