"""
Evaluation Metrics Suite.

Implements standard IR metrics for ranking evaluation:
- nDCG@K (Normalized Discounted Cumulative Gain)
- MRR (Mean Reciprocal Rank)
- Precision@K
- Recall@K

Also implements credibility filter evaluation metrics:
- Precision, Recall, F1 for inflated profile detection
- False positive rate (genuine profiles wrongly rejected)
"""

from __future__ import annotations
import math
from dataclasses import dataclass
from typing import Optional

import numpy as np


# ============================================================
# RANKING METRICS (Job Matching Engine Evaluation)
# ============================================================

def dcg_at_k(relevance_scores: list[float], k: int) -> float:
    """Discounted Cumulative Gain at K."""
    scores = relevance_scores[:k]
    return sum(
        rel / math.log2(i + 2)  # +2 because position is 1-indexed
        for i, rel in enumerate(scores)
    )


def ndcg_at_k(predicted_ranking: list[str], ground_truth: dict[str, float], k: int) -> float:
    """
    Normalized DCG at K.

    Args:
        predicted_ranking: list of profile_ids in predicted rank order
        ground_truth: dict mapping profile_id → relevance score (0-3 scale)
        k: cutoff position
    """
    predicted_rel = [ground_truth.get(pid, 0.0) for pid in predicted_ranking[:k]]
    ideal_rel = sorted(ground_truth.values(), reverse=True)[:k]

    actual_dcg = dcg_at_k(predicted_rel, k)
    ideal_dcg = dcg_at_k(ideal_rel, k)

    return actual_dcg / ideal_dcg if ideal_dcg > 0 else 0.0


def mean_reciprocal_rank(predicted_rankings: list[list[str]], relevant_items: list[set]) -> float:
    """
    MRR across multiple queries.

    Args:
        predicted_rankings: list of ranked lists (one per query)
        relevant_items: list of sets of relevant profile_ids (one per query)
    """
    reciprocal_ranks = []
    for ranking, relevant in zip(predicted_rankings, relevant_items):
        for i, pid in enumerate(ranking):
            if pid in relevant:
                reciprocal_ranks.append(1.0 / (i + 1))
                break
        else:
            reciprocal_ranks.append(0.0)
    return sum(reciprocal_ranks) / len(reciprocal_ranks) if reciprocal_ranks else 0.0


def precision_at_k(predicted_ranking: list[str], relevant_set: set, k: int) -> float:
    """Precision at K."""
    top_k = set(predicted_ranking[:k])
    return len(top_k & relevant_set) / k if k > 0 else 0.0


def recall_at_k(predicted_ranking: list[str], relevant_set: set, k: int) -> float:
    """Recall at K."""
    top_k = set(predicted_ranking[:k])
    return len(top_k & relevant_set) / len(relevant_set) if relevant_set else 0.0


# ============================================================
# CREDIBILITY FILTER METRICS
# ============================================================

def compute_filter_metrics(
    predictions: list[str],  # "ACCEPT" / "REVIEW" / "SOFT_REJECT" / "HARD_REJECT"
    ground_truth: list[str],  # "genuine" / "inflated"
    reject_threshold: str = "SOFT_REJECT",  # verdicts at this level or below = "predicted reject"
) -> dict:
    """
    Compute Precision, Recall, F1, and FPR for the credibility filter.

    Args:
        predictions: filter verdicts for each profile
        ground_truth: true labels ("genuine" or "inflated")
        reject_threshold: which verdict level counts as "rejected"
    """
    reject_verdicts = {"HARD_REJECT", "SOFT_REJECT"}
    if reject_threshold == "REVIEW":
        reject_verdicts.add("REVIEW")

    tp = fp = fn = tn = 0

    for pred_verdict, true_label in zip(predictions, ground_truth):
        predicted_reject = pred_verdict in reject_verdicts
        actual_inflated = true_label == "inflated"

        if predicted_reject and actual_inflated:
            tp += 1  # Correctly identified inflated profile
        elif predicted_reject and not actual_inflated:
            fp += 1  # Genuine profile wrongly rejected (False Positive — bad!)
        elif not predicted_reject and actual_inflated:
            fn += 1  # Inflated profile passed through (False Negative — also bad!)
        else:
            tn += 1  # Correctly accepted genuine profile

    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0.0
    fpr = fp / (fp + tn) if (fp + tn) > 0 else 0.0  # False positive rate

    return {
        "precision": round(precision, 3),
        "recall": round(recall, 3),
        "f1": round(f1, 3),
        "false_positive_rate": round(fpr, 3),
        "true_positives": tp,
        "false_positives": fp,
        "false_negatives": fn,
        "true_negatives": tn,
        "total": len(predictions),
    }


# ============================================================
# EVALUATION REPORT
# ============================================================

@dataclass
class EvaluationReport:
    pipeline_name: str
    query_results: list[dict]  # One per JD
    filter_metrics: Optional[dict] = None

    def print_report(self):
        print(f"\n{'='*60}")
        print(f"EVALUATION REPORT: {self.pipeline_name}")
        print(f"{'='*60}\n")

        if self.query_results:
            print("JOB MATCHING METRICS:")
            print(f"{'JD Title':<35} {'nDCG@5':<10} {'P@5':<10} {'Recall@10':<12}")
            print("-" * 70)

            avg_ndcg = avg_p5 = avg_r10 = 0
            for r in self.query_results:
                print(
                    f"{r['jd_title'][:34]:<35} "
                    f"{r.get('ndcg_at_5', 0):.3f}     "
                    f"{r.get('precision_at_5', 0):.3f}     "
                    f"{r.get('recall_at_10', 0):.3f}"
                )
                avg_ndcg += r.get("ndcg_at_5", 0)
                avg_p5 += r.get("precision_at_5", 0)
                avg_r10 += r.get("recall_at_10", 0)

            n = len(self.query_results)
            print("-" * 70)
            print(f"{'AVERAGE':<35} {avg_ndcg/n:.3f}     {avg_p5/n:.3f}     {avg_r10/n:.3f}")

        if self.filter_metrics:
            print(f"\nCREDIBILITY FILTER METRICS:")
            print(f"  Precision (inflated detection):  {self.filter_metrics['precision']:.3f}")
            print(f"  Recall (inflated detection):     {self.filter_metrics['recall']:.3f}")
            print(f"  F1 Score:                        {self.filter_metrics['f1']:.3f}")
            print(f"  False Positive Rate:             {self.filter_metrics['false_positive_rate']:.3f}")
            print(f"  (Genuine profiles wrongly rejected: {self.filter_metrics['false_positives']}/{self.filter_metrics['true_negatives'] + self.filter_metrics['false_positives']})")

        print()
