"""
Mock LinkedIn profiles for testing and demo purposes.

Covers 5 banking roles typical of Techcombank recruitment:
- Data Scientist
- Risk Manager
- Compliance Officer
- Credit Analyst
- IT Auditor

Each set includes:
- 2-3 strong candidates (genuine, well-matched)
- 1-2 moderate candidates (some gaps)
- 1-2 weak/inflated candidates (for credibility filter testing)
"""

from __future__ import annotations
import random
from scraper.extractors.data_models import (
    LinkedInProfile, ExperienceItem, SkillItem, EducationItem
)


def _make_profile(
    profile_id: str,
    name: str,
    title: str,
    company: str,
    skills: list[tuple[str, int]],
    experience: list[dict],
    education: list[dict],
    certifications: list[str] = None,
    about: str = "",
) -> LinkedInProfile:
    return LinkedInProfile(
        profile_id=profile_id,
        full_name=name,
        current_title=title,
        current_company=company,
        about=about,
        skills=[SkillItem(name=s[0], endorsements=s[1]) for s in skills],
        experience=[
            ExperienceItem(
                title=e["title"],
                company=e["company"],
                start_date=e.get("start", "2020"),
                end_date=e.get("end", "Present"),
                duration_years=e.get("years", 2.0),
                description=e.get("desc", ""),
            )
            for e in experience
        ],
        education=[
            EducationItem(
                institution=ed["school"],
                degree=ed.get("degree"),
                field_of_study=ed.get("field"),
                end_year=ed.get("year"),
            )
            for ed in education
        ],
        certifications=certifications or [],
        scraped_at="2024-06-01T00:00:00",
    )


DATA_SCIENTIST_PROFILES = [
    # STRONG: Genuine Data Scientist with banking experience
    _make_profile(
        "ds_001", "Nguyen Thi Lan", "Senior Data Scientist", "Techcombank",
        skills=[
            ("Python", 45), ("Machine Learning", 38), ("SQL", 42),
            ("Statistical Modeling", 30), ("Risk Modeling", 25),
            ("Deep Learning", 22), ("Feature Engineering", 20),
            ("Credit Scoring", 18), ("A/B Testing", 15), ("Pandas", 40),
            ("Scikit-learn", 35), ("TensorFlow", 20), ("Power BI", 25),
        ],
        experience=[
            {
                "title": "Senior Data Scientist", "company": "Techcombank",
                "start": "2022", "end": "Present", "years": 2.0,
                "desc": "Built credit scoring models using gradient boosting (XGBoost, LightGBM) achieving 15% improvement in NPL prediction. Developed real-time fraud detection pipeline processing 500K transactions/day. Led team of 3 junior data scientists.",
            },
            {
                "title": "Data Scientist", "company": "VPBank",
                "start": "2019", "end": "2022", "years": 3.0,
                "desc": "Developed customer churn prediction model (AUC 0.87) reducing customer attrition by 12%. Built automated credit limit adjustment system using ML. Collaborated with risk team on PD/LGD modeling for Basel III compliance.",
            },
            {
                "title": "Data Analyst", "company": "FPT Corporation",
                "start": "2017", "end": "2019", "years": 2.0,
                "desc": "Performed statistical analysis of customer data. Built dashboards using Tableau. Conducted A/B testing for product features.",
            },
        ],
        education=[{"school": "Hanoi University of Science and Technology", "degree": "Master of Science", "field": "Computer Science", "year": 2017}],
        certifications=["AWS Certified Machine Learning Specialty"],
        about="Data scientist specializing in credit risk modeling and fraud detection in Vietnamese banking sector. 7+ years experience applying ML to financial problems.",
    ),

    # STRONG: Risk/Data hybrid
    _make_profile(
        "ds_002", "Tran Van Minh", "Lead Data Scientist - Risk Analytics", "MB Bank",
        skills=[
            ("Python", 50), ("R", 30), ("Credit Risk Modeling", 40),
            ("Regulatory Reporting", 25), ("SAS", 20), ("Machine Learning", 35),
            ("VaR", 28), ("Stress Testing", 22), ("SQL", 45), ("Spark", 18),
        ],
        experience=[
            {
                "title": "Lead Data Scientist - Risk Analytics", "company": "MB Bank",
                "start": "2021", "end": "Present", "years": 3.0,
                "desc": "Led risk model development team of 5. Developed IFRS 9 expected credit loss (ECL) models. Automated regulatory reporting reducing manual work by 60%. Presented to SBV regulatory team quarterly.",
            },
            {
                "title": "Senior Risk Analyst", "company": "Vietcombank",
                "start": "2018", "end": "2021", "years": 3.0,
                "desc": "Conducted stress testing analysis per SBV circular 13. Maintained PD, LGD, EAD models. Developed VaR models for market risk. Published internal research on NPL prediction.",
            },
            {
                "title": "Risk Analyst", "company": "Standard Chartered Vietnam",
                "start": "2015", "end": "2018", "years": 3.0,
                "desc": "Basel III capital adequacy calculations. Credit risk assessment for corporate banking. Built automated monitoring dashboard.",
            },
        ],
        education=[
            {"school": "University of Economics HCMC", "degree": "Master of Finance", "field": "Quantitative Finance", "year": 2015},
            {"school": "National Economics University", "degree": "Bachelor", "field": "Statistics", "year": 2013},
        ],
        certifications=["FRM Part 1", "FRM Part 2"],
        about="Quantitative risk specialist bridging advanced analytics and banking risk management. Expert in credit risk modeling, regulatory compliance, and ML-driven risk systems.",
    ),

    # MODERATE: Decent background but limited banking exposure
    _make_profile(
        "ds_003", "Le Thi Hong", "Data Scientist", "Shopee Vietnam",
        skills=[
            ("Python", 35), ("Machine Learning", 30), ("TensorFlow", 25),
            ("SQL", 40), ("NLP", 20), ("Recommendation Systems", 22),
            ("Data Visualization", 18), ("Statistical Analysis", 15),
        ],
        experience=[
            {
                "title": "Data Scientist", "company": "Shopee Vietnam",
                "start": "2020", "end": "Present", "years": 4.0,
                "desc": "Built product recommendation system improving CTR by 8%. Developed buyer fraud detection using random forest. Led pricing optimization project.",
            },
            {
                "title": "Junior Data Analyst", "company": "Tiki",
                "start": "2018", "end": "2020", "years": 2.0,
                "desc": "Data analysis and reporting. SQL queries for business intelligence.",
            },
        ],
        education=[{"school": "HCMC University of Technology", "degree": "Bachelor", "field": "Information Technology", "year": 2018}],
        certifications=[],
        about="Data scientist with e-commerce background. Interested in transitioning to fintech/banking.",
    ),

    # WEAK: Inflated profile - exaggerates expertise
    _make_profile(
        "ds_004", "Pham Quoc Hung", "AI/ML Expert & Data Science Leader", "Self-Employed",
        skills=[
            ("Artificial Intelligence", 5), ("Machine Learning", 3), ("Deep Learning", 2),
            ("Blockchain", 2), ("Big Data", 4), ("Python", 5), ("Leadership", 3),
            ("Innovation", 2), ("Digital Transformation", 3), ("Strategic Thinking", 2),
            ("Data Science", 4), ("Cloud Computing", 2), ("NLP", 1), ("Computer Vision", 1),
            ("Neural Networks", 1), ("Reinforcement Learning", 1),
        ],
        experience=[
            {
                "title": "Chief AI Officer", "company": "StartupXYZ",
                "start": "2023", "end": "Present", "years": 1.0,
                "desc": "Leading AI transformation. Building disruptive solutions.",
            },
            {
                "title": "AI Consultant", "company": "Self-Employed",
                "start": "2022", "end": "2023", "years": 1.0,
                "desc": "Consulted on digital transformation and AI strategy.",
            },
            {
                "title": "IT Support", "company": "Small Company ABC",
                "start": "2020", "end": "2022", "years": 2.0,
                "desc": "Technical support and troubleshooting.",
            },
        ],
        education=[{"school": "Online Courses", "degree": "Certificates", "field": "Data Science", "year": 2022}],
        certifications=[],
        about="Passionate visionary AI thought leader disrupting paradigms through innovative synergistic digital transformation.",
    ),
]


RISK_MANAGER_PROFILES = [
    # STRONG: Senior Risk Manager with banking credentials
    _make_profile(
        "rm_001", "Hoang Duc Tuan", "Head of Credit Risk", "BIDV",
        skills=[
            ("Credit Risk Management", 55), ("Basel III", 40), ("IFRS 9", 35),
            ("Stress Testing", 38), ("VaR", 30), ("Risk Modeling", 45),
            ("Regulatory Reporting", 42), ("Portfolio Analysis", 35),
            ("NPL Management", 28), ("Financial Analysis", 48),
            ("SAS", 25), ("Python", 20), ("SQL", 30),
        ],
        experience=[
            {
                "title": "Head of Credit Risk", "company": "BIDV",
                "start": "2020", "end": "Present", "years": 4.0,
                "desc": "Lead credit risk department of 15 staff. Developed bank-wide credit risk framework. Managed NPL ratio from 1.8% to 1.2% over 3 years. Presented risk reports to Board of Directors quarterly. Oversaw Basel III ICAAP implementation.",
            },
            {
                "title": "Senior Credit Risk Manager", "company": "Vietinbank",
                "start": "2016", "end": "2020", "years": 4.0,
                "desc": "Managed corporate credit risk for portfolio of 150+ clients. Developed credit scoring models reducing approval time by 40%. Supervised team of 8 analysts. Implemented stress testing framework per SBV requirements.",
            },
            {
                "title": "Credit Risk Analyst", "company": "ANZ Vietnam",
                "start": "2012", "end": "2016", "years": 4.0,
                "desc": "Credit assessment for SME and corporate clients. Financial statement analysis. Risk rating model development.",
            },
        ],
        education=[
            {"school": "University of Economics HCMC", "degree": "MBA", "field": "Finance", "year": 2012},
            {"school": "National Economics University", "degree": "Bachelor", "field": "Banking & Finance", "year": 2008},
        ],
        certifications=["FRM Part 1", "FRM Part 2", "CFA Level 1"],
        about="Senior banking professional with 12+ years in credit risk management. Expertise in Basel III, IFRS 9, and building risk frameworks from ground up.",
    ),

    # STRONG: Risk Manager from international bank
    _make_profile(
        "rm_002", "Nguyen Phuong Mai", "Market Risk Manager", "HSBC Vietnam",
        skills=[
            ("Market Risk", 48), ("VaR", 45), ("Risk Management", 50),
            ("Derivatives", 38), ("Fixed Income", 35), ("Bloomberg", 42),
            ("Python", 30), ("Regulatory Capital", 35), ("FRTB", 25),
            ("Stress Testing", 30), ("Financial Modeling", 40), ("Excel/VBA", 45),
        ],
        experience=[
            {
                "title": "Market Risk Manager", "company": "HSBC Vietnam",
                "start": "2019", "end": "Present", "years": 5.0,
                "desc": "Manage market risk for trading book (~$500M VaR). Monitor daily P&L and Greeks. Implement FRTB requirements. Develop internal risk models. Liaise with global risk teams in Hong Kong and London.",
            },
            {
                "title": "Market Risk Analyst", "company": "Citibank Vietnam",
                "start": "2015", "end": "2019", "years": 4.0,
                "desc": "Interest rate risk and FX risk measurement. VaR model validation. Stress testing for ICAAP. Back-testing risk models.",
            },
            {
                "title": "Risk Trainee", "company": "Standard Chartered Vietnam",
                "start": "2014", "end": "2015", "years": 1.0,
                "desc": "Graduate trainee in risk management rotation program.",
            },
        ],
        education=[{"school": "Foreign Trade University", "degree": "Master", "field": "International Finance", "year": 2014}],
        certifications=["FRM Part 1", "FRM Part 2", "CFA Level 2"],
        about="Market risk specialist with 10 years at leading international banks in Vietnam. Deep expertise in VaR modeling, derivatives risk, and regulatory capital.",
    ),

    # INFLATED: Claims risk management but lacks substance
    _make_profile(
        "rm_003", "Vo Minh Long", "Risk Management Expert", "Various",
        skills=[
            ("Risk Management", 5), ("Leadership", 8), ("Strategy", 3),
            ("Innovation", 4), ("Problem Solving", 6), ("Communication", 7),
            ("Teamwork", 5), ("Critical Thinking", 4),
        ],
        experience=[
            {
                "title": "Risk Management Consultant", "company": "Self-Employed",
                "start": "2022", "end": "Present", "years": 2.0,
                "desc": "Providing risk consulting services.",
            },
            {
                "title": "Operations Manager", "company": "Restaurant Chain",
                "start": "2018", "end": "2022", "years": 4.0,
                "desc": "Managing operations, staff, and customer service.",
            },
            {
                "title": "Sales Representative", "company": "Insurance Company",
                "start": "2015", "end": "2018", "years": 3.0,
                "desc": "Selling insurance products to individual clients.",
            },
        ],
        education=[{"school": "Can Tho University", "degree": "Bachelor", "field": "Business Administration", "year": 2015}],
        certifications=[],
        about="Dynamic result-driven risk management professional with passion for creating synergistic solutions.",
    ),
]


COMPLIANCE_PROFILES = [
    _make_profile(
        "co_001", "Bui Thi Thanh", "Senior Compliance Officer", "Techcombank",
        skills=[
            ("AML", 45), ("KYC", 48), ("Regulatory Compliance", 50),
            ("Financial Crime", 38), ("FATF", 30), ("SBV Regulations", 42),
            ("Customer Due Diligence", 40), ("Suspicious Activity Reports", 35),
            ("Risk Assessment", 38), ("Policy Development", 30),
            ("Training Delivery", 25), ("Compliance Monitoring", 35),
        ],
        experience=[
            {
                "title": "Senior Compliance Officer - AML/CFT", "company": "Techcombank",
                "start": "2020", "end": "Present", "years": 4.0,
                "desc": "Lead AML/CFT compliance program for retail banking segment. Conduct STR filing (200+ reports annually). Manage KYC remediation program for 50,000+ customers. Train 500+ bank staff on AML procedures. Interface with SBV inspection teams.",
            },
            {
                "title": "Compliance Analyst", "company": "Vietcombank",
                "start": "2016", "end": "2020", "years": 4.0,
                "desc": "AML transaction monitoring. KYC customer onboarding review. Regulatory reporting preparation. Internal compliance audits.",
            },
        ],
        education=[{"school": "Hanoi Law University", "degree": "Bachelor", "field": "Commercial Law", "year": 2016}],
        certifications=["CAMS (Certified Anti-Money Laundering Specialist)"],
        about="AML/KYC compliance specialist with 8 years in Vietnamese banking. Expert in SBV regulations, FATF standards, and financial crime prevention.",
    ),
]


def generate_mock_profiles(keyword: str, count: int = 10) -> list[LinkedInProfile]:
    """Generate mock profiles appropriate for the given search keyword."""
    keyword_lower = keyword.lower()

    if "data scientist" in keyword_lower or "data science" in keyword_lower:
        pool = DATA_SCIENTIST_PROFILES
    elif "risk" in keyword_lower:
        pool = RISK_MANAGER_PROFILES
    elif "compliance" in keyword_lower or "aml" in keyword_lower:
        pool = COMPLIANCE_PROFILES
    else:
        # Mix from all pools for generic keywords
        pool = DATA_SCIENTIST_PROFILES + RISK_MANAGER_PROFILES + COMPLIANCE_PROFILES

    # Return as many as we have, up to count
    return pool[:count]


def get_all_mock_profiles() -> list[LinkedInProfile]:
    """Return all mock profiles for full evaluation."""
    return DATA_SCIENTIST_PROFILES + RISK_MANAGER_PROFILES + COMPLIANCE_PROFILES
