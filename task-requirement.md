Complete 3 below parts.
To complete Part 2 & 3, please find the JDs attached.


PART 1: LINKEDIN DATA SCRAPER ARCHITECTURE
PHẦN 1: THIẾT KẾ GIẢI PHÁP CRAWL DỮ LIỆU LINKEDIN
Question 1.1 (English): Design an automated web scraping engine to retrieve profiles from LinkedIn based on specific keywords (e.g., "Data Scientist", "Risk Management"). The engine must successfully extract the following data fields: Full Name, Current Title, Current Company, Work History, Skills, and Education.
Câu hỏi 1.1 (Tiếng Việt): Hãy thiết kế một engine cào dữ liệu tự động (Web Scraper) từ LinkedIn dựa trên từ khóa (ví dụ: *"Data Scientist", "Risk Management"). Engine cần lấy được các trường thông tin: Họ tên, Vị trí hiện tại, Công ty hiện tại, Lịch sử làm việc, Kỹ năng, Học vấn.
Question 1.2 (English): Address technical challenges: LinkedIn implements highly robust anti-scraping mechanisms. Propose at least three sustainable solutions to ensure continuous system operations and minimize the risk of blocking (e.g., proxy mechanisms, delay time coordination, user behavior simulation). Note: Third-party APIs are not permitted.
Câu hỏi 1.2 (Tiếng Việt): Xử lý thách thức kỹ thuật: LinkedIn có hệ thống chống cào dữ liệu (Anti-scraping) rất mạnh. Ứng viên cần đề xuất ít nhất 3 giải pháp để hệ thống vận hành bền vững (ví dụ: cơ chế proxy, điều phối thời gian delay, mô phỏng hành vi người dùng, và không sử dụng API bên thứ ba).
Requirement (English): Provide a prototype for the designed engine.
Yêu cầu (Tiếng Việt): Cung cấp prototype cho engine đã thiết kế.

PART 2: JOB MATCHING ENGINE
PHẦN 2: JOB MATCHING ENGINE
Context: After the system retrieves LinkedIn data, Bank Recruiters will input a Job Posting along with certain "hard" criteria. The system must automatically calculate a Matching Score to rank candidates.
Bối cảnh (Tiếng Việt): Sau khi hệ thống cào được dữ liệu LinkedIn về, Recruiter trong Ngân hàng sẽ nhập vào một bản Mô tả công việc (Job Posting) cùng một số tiêu chí "cứng". Hệ thống cần tự động tính toán điểm phù hợp (Matching Score) để xếp hạng ứng viên.
Question 2.1 (English): Propose a technical solution to match two heterogeneous data sources: the Job Description (plain text format) and the LinkedIn Candidate Profile (scraped and structured in Part 1).
Câu hỏi 2.1 (Tiếng Việt): Hãy đề xuất giải pháp kỹ thuật để so khớp (match) giữa hai nguồn dữ liệu không đồng nhất: Bản mô tả công việc (Job description - dạng văn bản thuần túy) và Hồ sơ ứng viên LinkedIn (đã được cào và cấu trúc hóa ở Phần 1).

PART 3: ANTI-MATCH & PROFILE INCOMPATIBILITY FILTER
PHẦN 3: ANTI-MATCH & BỘ LỌC LOẠI TRỪ SỰ KHÔNG TƯƠNG THÍCH PROFILE
Context (English): Concurrently, the system must incorporate an immediate exclusion mechanism (Hard-filter) for entirely incompatible candidates to prevent cluttering the Recruiter's shortlist.
Bối cảnh (Tiếng Việt): Đồng thời, hệ thống phải có cơ chế loại bỏ ngay lập tức (Hard-filter) những ứng viên hoàn toàn không phù hợp để tránh làm loãng danh sách của Recruiter.
Question 3.1 (English): Smart Exclusion Filter based on Profile Incompatibility: Candidates on LinkedIn frequently use buzzwords or exaggerated terms. Propose a method to verify profile credibility by cross-validating the Job Title, detailed Job Description of each historical milestone, and the Endorsed Skills list to uncover the "true nature" of the profile before passing it into the exclusion filter.
Câu hỏi 3.1 (Tiếng Việt): Bộ lọc Loại trừ Thông minh dựa trên Sự không tương thích Profile: Trên LinkedIn, ứng viên thường dùng các thuật ngữ bóng bẩy hoặc phóng đại. Hãy đề xuất cách thức kiểm chứng độ tin cậy của Profile bằng cách đối chiếu chéo (Cross-validation) giữa: Tiêu đề vị trí (Title), Mô tả công việc chi tiết (Job Description của từng mốc lịch sử) và Danh sách kỹ năng được kiểm chứng (Endorsed Skills) để ra được "bản chất thật" của profile trước khi đưa vào bộ lọc loại trừ.