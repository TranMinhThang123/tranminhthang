"""
End-to-end evaluation runner for the JD-Profile retrieval system.

Uses the synthetic dataset in evaluation/dataset/:
  - jd_catalog.json             : 54 JD metadata entries
  - jds/{id}.txt                : JD full text (Vietnamese)
  - candidates/{rank}_{id}.json : 10 candidates per JD, rank 1 = best match

Evaluation methodology (standard IR pooling):
  - The FULL pool of 540 candidates is loaded once.
  - Each JD is matched against ALL 540 candidates.
  - Ground truth: only the 10 candidates labeled for that JD have known relevance
    (rank 1-4 → relevant, rank 5-6 → partial, rank 7-10 → not relevant).
    The other 530 unlabeled candidates default to relevance 0.
  - This tests whether the pipeline can surface the right candidates
    from a realistically-sized pool, not just from a pre-filtered 10-item set.

Pipeline logic mirrors server.py:_run_credibility_match exactly:
  - Credibility filter disabled
  - mock_mode=False  (real bi-encoder + cross-encoder models)
  - enable_llm=False

Metrics: nDCG@5, nDCG@10, Precision@3, Precision@5, Recall@5, Recall@10, MRR
"""

from __future__ import annotations
import sys
import json
import argparse
import time
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from loguru import logger
from tqdm import tqdm
from scraper.extractors.data_models import LinkedInProfile
from matcher.normalizer.jd_parser import parse_jd
from matcher.pipeline import MatchingPipeline, PipelineConfig
from evaluation.metrics import ndcg_at_k, precision_at_k, recall_at_k, mean_reciprocal_rank

DATASET_DIR = Path(__file__).parent / "dataset"
JDS_DIR     = DATASET_DIR / "jds"
CANDS_DIR   = DATASET_DIR / "candidates"
CATALOG     = DATASET_DIR / "jd_catalog.json"

# Graded relevance: rank → score for nDCG
RANK_TO_REL = {1: 3, 2: 3, 3: 2, 4: 2, 5: 1, 6: 1, 7: 0, 8: 0, 9: 0, 10: 0}
# Ranks 1-4 = "relevant" for binary P@K / Recall / MRR
RELEVANT_RANK_THRESHOLD = 4


def _load_catalog() -> list[dict]:
    return json.loads(CATALOG.read_text(encoding="utf-8"))


def _load_all_candidates() -> tuple[list[LinkedInProfile], dict[str, dict[str, int]]]:
    """
    Load every candidate file in CANDS_DIR (540 files = 54 JDs × 10 ranks).

    Returns
    -------
    all_profiles : flat list of LinkedInProfile (deduplicated by profile_id)
    jd_pid_rank  : {jd_id: {profile_id: ground_truth_rank}}
    """
    profiles_by_id: dict[str, LinkedInProfile] = {}
    jd_pid_rank: dict[str, dict[str, int]] = defaultdict(dict)

    all_files = sorted(CANDS_DIR.glob("*.json"))
    for path in tqdm(all_files, desc="Loading candidates", unit="file", ncols=80):
        # filename format: {rank}_{jd_id}.json
        stem = path.stem                      # e.g. "3_ai_senior_genai"
        rank_str, _, jd_id = stem.partition("_")
        if not rank_str.isdigit() or not jd_id:
            continue
        rank = int(rank_str)

        data = json.loads(path.read_text(encoding="utf-8"))
        raw = {k: v for k, v in data[0].items() if k != "duration_s"}
        p = LinkedInProfile(**raw)

        # Deduplicate: first occurrence wins (ties resolved by filename sort order)
        if p.profile_id not in profiles_by_id:
            profiles_by_id[p.profile_id] = p

        jd_pid_rank[jd_id][p.profile_id] = rank

    all_profiles = list(profiles_by_id.values())
    logger.info(f"Loaded {len(all_profiles)} unique candidates from {len(jd_pid_rank)} JDs")
    return all_profiles, dict(jd_pid_rank)


def _evaluate_one(
    pipeline: MatchingPipeline,
    jd_entry: dict,
    all_profiles: list[LinkedInProfile],
    jd_pid_rank: dict[str, dict[str, int]],
) -> dict | None:
    jd_id = jd_entry["id"]
    txt_path = JDS_DIR / f"{jd_id}.txt"
    if not txt_path.exists():
        logger.error(f"JD text not found: {txt_path}")
        return None

    pid_to_rank = jd_pid_rank.get(jd_id)
    if not pid_to_rank:
        logger.warning(f"No ground truth labels for {jd_id}, skipping")
        return None

    text = txt_path.read_text(encoding="utf-8")

    # Ground truth — unlabeled candidates default to 0
    gt_graded = {pid: RANK_TO_REL[rank] for pid, rank in pid_to_rank.items()}
    gt_binary = {pid for pid, rank in pid_to_rank.items() if rank <= RELEVANT_RANK_THRESHOLD}

    # Parse JD — identical to server.py:_run_credibility_match
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    jd = parse_jd(
        job_id=jd_id,
        title=jd_entry.get("title", lines[0] if lines else "Job"),
        company="Techcombank",
        description=text,
    )

    # Run pipeline against the FULL candidate pool
    t0 = time.time()
    result = pipeline.run(jd, all_profiles)
    latency_ms = (time.time() - t0) * 1000

    ranked_ids = [r.profile_id for r in result.final_shortlist]

    ndcg5  = ndcg_at_k(ranked_ids, gt_graded, k=5)
    ndcg10 = ndcg_at_k(ranked_ids, gt_graded, k=10)
    p3     = precision_at_k(ranked_ids, gt_binary, k=3)
    p5     = precision_at_k(ranked_ids, gt_binary, k=5)
    r5     = recall_at_k(ranked_ids, gt_binary, k=5)
    r10    = recall_at_k(ranked_ids, gt_binary, k=10)
    mrr    = mean_reciprocal_rank([ranked_ids], [gt_binary])

    top5 = [
        {
            "pred_rank": i + 1,
            "gt_rank": pid_to_rank.get(r.profile_id, "unlabeled"),
            "name": r.candidate_name,
            "score": round(r.final_score, 1),
            "profile_id": r.profile_id,
        }
        for i, r in enumerate(result.final_shortlist[:5])
    ]

    return {
        "jd_id": jd_id,
        "jd_title": jd_entry.get("title", ""),
        "domain": jd_entry.get("domain", ""),
        "level": jd_entry.get("level", ""),
        "pool_size": len(all_profiles),
        "hard_filter_passed": result.hard_filter_passed,
        "shortlist_size": len(result.final_shortlist),
        "ndcg_at_5": round(ndcg5, 4),
        "ndcg_at_10": round(ndcg10, 4),
        "precision_at_3": round(p3, 4),
        "precision_at_5": round(p5, 4),
        "recall_at_5": round(r5, 4),
        "recall_at_10": round(r10, 4),
        "mrr": round(mrr, 4),
        "latency_ms": round(latency_ms, 1),
        "top_5": top5,
    }


def _print_report(results: list[dict], save_path: Path | None = None):
    if not results:
        print("No results.")
        return

    METRICS = ["ndcg_at_5", "ndcg_at_10", "precision_at_3", "precision_at_5",
               "recall_at_5", "recall_at_10", "mrr"]

    pool_size = results[0].get("pool_size", "?")
    print(f"\n{'='*115}")
    print("RETRIEVAL SYSTEM EVALUATION REPORT")
    print(f"JDs evaluated: {len(results)}   |   Candidate pool: {pool_size}   |   Dataset: evaluation/dataset/")
    print(f"{'='*115}")

    # ── Per-JD table ──────────────────────────────────────────────────────────
    header = (
        f"{'JD':<38} {'Domain':<18} {'Lvl':<8}"
        f" {'nDCG@5':>7} {'nDCG@10':>8} {'P@3':>6} {'P@5':>6} {'MRR':>6} {'HF':>9}"
    )
    print(f"\n{header}")
    print("-" * 115)
    for r in results:
        hf = f"{r['hard_filter_passed']}/{r['pool_size']}"
        print(
            f"{r['jd_title'][:37]:<38} "
            f"{r['domain'][:17]:<18} "
            f"{r['level'][:7]:<8}"
            f" {r['ndcg_at_5']:>7.4f}"
            f" {r['ndcg_at_10']:>8.4f}"
            f" {r['precision_at_3']:>6.4f}"
            f" {r['precision_at_5']:>6.4f}"
            f" {r['mrr']:>6.4f}"
            f" {hf:>9}"
        )

    n = len(results)
    avgs = {m: sum(r.get(m, 0) for r in results) / n for m in METRICS}
    avg_lat = sum(r.get("latency_ms", 0) for r in results) / n
    print("-" * 115)
    print(
        f"{'AVERAGE':<64}"
        f" {avgs['ndcg_at_5']:>7.4f}"
        f" {avgs['ndcg_at_10']:>8.4f}"
        f" {avgs['precision_at_3']:>6.4f}"
        f" {avgs['precision_at_5']:>6.4f}"
        f" {avgs['mrr']:>6.4f}"
        f"   avg {avg_lat:.0f}ms/JD"
    )

    # ── Per-domain table ───────────────────────────────────────────────────────
    domain_groups: dict[str, list[dict]] = defaultdict(list)
    for r in results:
        domain_groups[r["domain"]].append(r)

    print(f"\nDOMAIN BREAKDOWN")
    print(f"{'Domain':<22} {'JDs':>4}  {'nDCG@5':>7} {'nDCG@10':>8} {'P@5':>6} {'Recall@10':>10} {'MRR':>6}")
    print("-" * 70)
    for domain, grp in sorted(domain_groups.items()):
        g = len(grp)
        print(
            f"{domain[:21]:<22} {g:>4}"
            f"  {sum(r['ndcg_at_5'] for r in grp)/g:>7.4f}"
            f" {sum(r['ndcg_at_10'] for r in grp)/g:>8.4f}"
            f" {sum(r['precision_at_5'] for r in grp)/g:>6.4f}"
            f" {sum(r['recall_at_10'] for r in grp)/g:>10.4f}"
            f" {sum(r['mrr'] for r in grp)/g:>6.4f}"
        )

    # ── Summary ───────────────────────────────────────────────────────────────
    print(f"\nSUMMARY")
    print(f"  Mean nDCG@5:      {avgs['ndcg_at_5']:.4f}")
    print(f"  Mean nDCG@10:     {avgs['ndcg_at_10']:.4f}")
    print(f"  Mean Precision@3: {avgs['precision_at_3']:.4f}")
    print(f"  Mean Precision@5: {avgs['precision_at_5']:.4f}")
    print(f"  Mean Recall@5:    {avgs['recall_at_5']:.4f}")
    print(f"  Mean Recall@10:   {avgs['recall_at_10']:.4f}")
    print(f"  Mean MRR:         {avgs['mrr']:.4f}")
    print(f"  Avg Latency:      {avg_lat:.0f} ms/JD")
    print()

    if save_path:
        report_data = {
            "summary": {m: round(avgs[m], 4) for m in METRICS},
            "avg_latency_ms": round(avg_lat, 1),
            "jds_evaluated": len(results),
            "pool_size": pool_size,
            "per_jd": results,
        }
        save_path.write_text(json.dumps(report_data, ensure_ascii=False, indent=2))
        print(f"Full report saved → {save_path}")


def main():
    parser = argparse.ArgumentParser(
        description="Evaluate the JD-Profile retrieval pipeline on the synthetic dataset."
    )
    parser.add_argument(
        "--jd", nargs="*", metavar="JD_ID",
        help="Evaluate specific JD IDs only (default: all 54)"
    )
    parser.add_argument(
        "--domain", metavar="DOMAIN",
        help="Filter by domain substring, e.g. 'genai', 'devops', 'mobile'"
    )
    parser.add_argument(
        "--level", metavar="LEVEL",
        help="Filter by level, e.g. 'senior', 'intern', 'techlead'"
    )
    parser.add_argument(
        "--output", metavar="PATH",
        help="Save full JSON report to this file"
    )
    parser.add_argument(
        "--bi-k", type=int, default=50,
        help="Bi-encoder top-K (default 50, out of ~540 pool)"
    )
    parser.add_argument(
        "--cross-k", type=int, default=20,
        help="Cross-encoder top-K (default 20)"
    )
    args = parser.parse_args()

    catalog = _load_catalog()

    if args.jd:
        catalog = [j for j in catalog if j["id"] in args.jd]
    if args.domain:
        catalog = [j for j in catalog if args.domain.lower() in j.get("domain", "").lower()]
    if args.level:
        catalog = [j for j in catalog if args.level.lower() in j.get("level", "").lower()]

    if not catalog:
        logger.error("No JDs matched the given filters.")
        sys.exit(1)

    # Load ALL candidates once — pipeline runs against the full pool per JD
    logger.info("Loading full candidate pool...")
    all_profiles, jd_pid_rank = _load_all_candidates()

    logger.info(f"Evaluating {len(catalog)} JD(s) against pool of {len(all_profiles)} — loading models...")

    pipeline = MatchingPipeline(PipelineConfig(
        mock_mode=False,
        enable_llm=False,
        bi_encoder_top_k=min(args.bi_k, len(all_profiles)),
        cross_encoder_top_k=min(args.cross_k, len(all_profiles)),
    ))

    results: list[dict] = []
    pbar = tqdm(catalog, desc="Evaluating JDs", unit="JD", ncols=100)
    for jd_entry in pbar:
        pbar.set_postfix_str(jd_entry["id"][:30])
        row = _evaluate_one(pipeline, jd_entry, all_profiles, jd_pid_rank)
        if row:
            results.append(row)
            pbar.set_postfix_str(
                f"{jd_entry['id'][:20]} | nDCG@5={row['ndcg_at_5']:.3f} MRR={row['mrr']:.3f}"
            )

    save_path = Path(args.output) if args.output else None
    _print_report(results, save_path)


if __name__ == "__main__":
    main()
