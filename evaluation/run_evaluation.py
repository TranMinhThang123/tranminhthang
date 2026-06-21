"""
End-to-end evaluation runner.

Tests the full pipeline against mock data with ground truth labels,
computing nDCG, MRR, Precision/Recall for both the matching engine
and the credibility filter.
"""

from __future__ import annotations
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from loguru import logger
from evaluation.mock_data.profiles import get_all_mock_profiles, generate_mock_profiles
from evaluation.mock_data.job_descriptions import get_all_jds
from evaluation.metrics import (
    ndcg_at_k, precision_at_k, recall_at_k, compute_filter_metrics, EvaluationReport
)
from matcher.pipeline import MatchingPipeline, PipelineConfig
from credibility_filter.composite_scorer import CredibilityScorer


# Ground truth relevance labels (0=irrelevant, 1=partial, 2=relevant, 3=highly relevant)
GROUND_TRUTH = {
    "jd_ds_001": {  # Data Scientist JD
        "ds_001": 3,  # Senior DS with banking = highly relevant
        "ds_002": 3,  # Risk DS hybrid = highly relevant
        "ds_003": 1,  # E-commerce DS, limited banking = partial
        "ds_004": 0,  # Inflated profile = irrelevant
        "rm_001": 1,  # Risk Manager, some DS overlap
        "rm_002": 0,
        "rm_003": 0,
        "co_001": 0,
    },
    "jd_rm_001": {  # Risk Manager JD
        "ds_001": 1,  # Data Scientist with risk focus = partial
        "ds_002": 3,  # Risk DS hybrid = highly relevant
        "ds_003": 0,
        "ds_004": 0,
        "rm_001": 3,  # Head of Credit Risk = highly relevant
        "rm_002": 3,  # Market Risk Manager = highly relevant
        "rm_003": 0,  # Inflated = irrelevant
        "co_001": 1,  # Compliance Officer, partial overlap
    },
    "jd_co_001": {  # Compliance Officer JD
        "ds_001": 0,
        "ds_002": 0,
        "ds_003": 0,
        "ds_004": 0,
        "rm_001": 1,
        "rm_002": 0,
        "rm_003": 0,
        "co_001": 3,  # Compliance Officer = highly relevant
    },
}

# Ground truth for credibility filter
# True labels: "genuine" or "inflated"
CREDIBILITY_LABELS = {
    "ds_001": "genuine",
    "ds_002": "genuine",
    "ds_003": "genuine",
    "ds_004": "inflated",  # Clearly exaggerated
    "rm_001": "genuine",
    "rm_002": "genuine",
    "rm_003": "inflated",  # No real risk management background
    "co_001": "genuine",
}


def run_matching_evaluation(pipeline: MatchingPipeline) -> list[dict]:
    """Evaluate job matching engine across all JDs."""
    all_profiles = get_all_mock_profiles()
    jds = get_all_jds()
    results = []

    for jd in jds:
        if jd.job_id not in GROUND_TRUTH:
            continue

        gt = GROUND_TRUTH[jd.job_id]
        relevant_set = {pid for pid, score in gt.items() if score >= 2}

        # Run pipeline
        pipeline_result = pipeline.run(jd, all_profiles)
        ranked_ids = [r.profile_id for r in pipeline_result.final_shortlist]

        # Compute metrics
        metrics = {
            "jd_id": jd.job_id,
            "jd_title": jd.title,
            "total_candidates": len(all_profiles),
            "shortlist_size": len(ranked_ids),
            "ndcg_at_5": ndcg_at_k(ranked_ids, gt, k=5),
            "precision_at_5": precision_at_k(ranked_ids, relevant_set, k=5),
            "recall_at_10": recall_at_k(ranked_ids, relevant_set, k=10),
            "top_3_candidates": [
                f"{r.candidate_name} ({r.final_score:.1f})"
                for r in pipeline_result.final_shortlist[:3]
            ],
        }
        results.append(metrics)
        logger.info(
            f"{jd.title}: nDCG@5={metrics['ndcg_at_5']:.3f}, "
            f"P@5={metrics['precision_at_5']:.3f}, R@10={metrics['recall_at_10']:.3f}"
        )

    return results


def run_credibility_evaluation(scorer: CredibilityScorer) -> dict:
    """Evaluate credibility filter on mock profiles."""
    all_profiles = get_all_mock_profiles()
    predictions = []
    true_labels = []

    for profile in all_profiles:
        if profile.profile_id not in CREDIBILITY_LABELS:
            continue
        result = scorer.score(profile)
        predictions.append(result.verdict)
        true_labels.append(CREDIBILITY_LABELS[profile.profile_id])
        logger.info(
            f"Credibility: {profile.full_name} → {result.final_score:.1f} [{result.verdict}] "
            f"(true: {CREDIBILITY_LABELS[profile.profile_id]})"
        )

    return compute_filter_metrics(predictions, true_labels)


def main():
    logger.info("Starting evaluation...")

    config = PipelineConfig(
        mock_mode=True,
        bi_encoder_top_k=20,
        cross_encoder_top_k=10,
        llm_top_n=5,
        enable_llm=True,
    )
    pipeline = MatchingPipeline(config)
    scorer = CredibilityScorer(mock_mode=True, enable_llm=False)

    # Run evaluations
    matching_results = run_matching_evaluation(pipeline)
    filter_metrics = run_credibility_evaluation(scorer)

    # Print report
    report = EvaluationReport(
        pipeline_name="Techcombank Recruitment AI System",
        query_results=matching_results,
        filter_metrics=filter_metrics,
    )
    report.print_report()

    logger.info("Evaluation complete.")
    return report


if __name__ == "__main__":
    main()
