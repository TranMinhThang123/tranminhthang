"""
Mock Job Descriptions representing typical Techcombank banking roles.
"""

from __future__ import annotations
from matcher.models.data_models import JobDescription
from matcher.normalizer.jd_parser import parse_jd


DATA_SCIENTIST_JD_TEXT = """
Techcombank is looking for a Senior Data Scientist to join our Risk Analytics team.

RESPONSIBILITIES:
- Develop and maintain credit scoring and fraud detection models
- Build machine learning pipelines for loan default prediction
- Collaborate with risk management team on model governance
- Present model findings to stakeholders including C-suite
- Lead a team of 2-3 junior data scientists
- Ensure models comply with SBV regulatory requirements

REQUIREMENTS (MANDATORY):
- Minimum 5 years of experience in data science or quantitative analytics
- Strong proficiency in Python, SQL, and machine learning frameworks (scikit-learn, XGBoost)
- Experience with credit risk modeling or financial data is required
- Bachelor's degree in Computer Science, Statistics, Mathematics, or related field
- Experience with statistical modeling and hypothesis testing

PREFERRED QUALIFICATIONS:
- Master's degree or higher
- Experience in banking or fintech industry
- Knowledge of IFRS 9 or Basel III requirements
- Familiarity with credit scoring (PD/LGD/EAD models)
- AWS or Azure machine learning certifications
"""

RISK_MANAGER_JD_TEXT = """
Techcombank seeks an experienced Risk Manager to strengthen our Enterprise Risk Management function.

ABOUT THE ROLE:
The Risk Manager will oversee credit risk, market risk, and operational risk activities,
ensuring compliance with SBV regulations and international standards (Basel III).

KEY RESPONSIBILITIES:
- Develop and maintain risk assessment frameworks for credit portfolio
- Conduct stress testing and scenario analysis per SBV Circular 13
- Monitor VaR limits and escalate exceptions to senior management
- Prepare quarterly risk reports for Board Risk Committee
- Manage team of 5-8 risk analysts
- Liaise with SBV inspection teams and external auditors

MANDATORY REQUIREMENTS:
- Minimum 7 years of experience in banking risk management
- Professional certification: FRM (Financial Risk Manager) or CFA Level 2+ required
- Deep knowledge of Basel III capital requirements
- Experience with credit risk modeling (PD, LGD, EAD)
- MBA or Master's degree in Finance, Risk Management, or related field required

PREFERRED:
- Experience at international bank or Big 4 consulting firm
- Knowledge of FRTB (Fundamental Review of Trading Book)
- Programming skills: Python or R for risk modeling
- IFRS 9 ECL model experience
"""

COMPLIANCE_JD_TEXT = """
Senior Compliance Officer – AML/CFT
Techcombank, Hanoi

POSITION OVERVIEW:
Lead AML/CFT compliance program for Techcombank's retail banking business, ensuring full
compliance with SBV regulations and FATF recommendations.

CORE RESPONSIBILITIES:
- Manage KYC/CDD processes for individual and corporate customers
- File Suspicious Transaction Reports (STRs) with State Bank of Vietnam
- Conduct AML risk assessments and update compliance policies
- Train bank staff on AML/CFT requirements
- Coordinate with law enforcement and regulatory bodies
- Manage AML transaction monitoring system

REQUIREMENTS:
- Minimum 5 years experience in compliance, AML, or financial crime
- CAMS (Certified Anti-Money Laundering Specialist) certification required
- In-depth knowledge of Vietnam AML regulations (Decree 116, Circular 09)
- Experience with FATF recommendations and PEP screening
- Bachelor's degree in Law, Finance, or related field required

ADVANTAGE:
- Master's degree in Law or Finance
- Experience with sanctions screening (OFAC, UN)
- Previous regulatory examination experience
"""

CREDIT_ANALYST_JD_TEXT = """
Credit Analyst – Corporate Banking
Techcombank

ROLE SUMMARY:
Evaluate creditworthiness of corporate clients and make lending recommendations
for the corporate banking portfolio.

RESPONSIBILITIES:
- Conduct comprehensive credit analysis of corporate financial statements
- Prepare credit applications and memos for credit committee
- Monitor existing credit portfolio and flag early warning signals
- Structure appropriate credit facilities (term loans, working capital, guarantees)
- Liaise with relationship managers and clients on credit requirements

MANDATORY:
- Minimum 3 years of corporate credit analysis experience
- Strong financial modeling skills (DCF, LBO, ratio analysis)
- Bachelor's degree in Finance, Accounting, or Economics required
- CFA Level 1 preferred; CPA is an advantage
- Proficiency in Excel financial modeling

PREFERRED:
- CFA Level 2 or higher
- Experience with RAROC or EVA credit pricing
- Knowledge of specific industries (real estate, manufacturing, retail)
"""


def get_all_jds() -> list[JobDescription]:
    """Return all mock job descriptions as parsed JobDescription objects."""
    return [
        parse_jd("jd_ds_001", "Senior Data Scientist", "Techcombank", DATA_SCIENTIST_JD_TEXT),
        parse_jd("jd_rm_001", "Risk Manager", "Techcombank", RISK_MANAGER_JD_TEXT),
        parse_jd("jd_co_001", "Senior Compliance Officer - AML/CFT", "Techcombank", COMPLIANCE_JD_TEXT),
        parse_jd("jd_ca_001", "Credit Analyst - Corporate Banking", "Techcombank", CREDIT_ANALYST_JD_TEXT),
    ]
