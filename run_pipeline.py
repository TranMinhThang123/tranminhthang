"""
End-to-end pipeline: JD file + profiles → credibility filter → matching → ranked output.

Usage:
    # JD from docx, profiles from mock data
    python run_pipeline.py --jd "JD/Techcombank - AI Data Engineer.docx"

    # JD from docx, profiles from scraped JSON
    python run_pipeline.py --jd "JD/Techcombank - AI Data Engineer.docx" \
                           --profiles scraped_profiles.json

    # Multiple JDs at once
    python run_pipeline.py --jd JD/*.docx --profiles scraped_profiles.json

    # Skip credibility filter
    python run_pipeline.py --jd "JD/..." --no-credibility
"""

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from loguru import logger
from matcher.normalizer.jd_parser import parse_jd_from_file
from matcher.pipeline import MatchingPipeline, PipelineConfig
from credibility_filter.composite_scorer import CredibilityScorer
from scraper.extractors.data_models import LinkedInProfile


def load_profiles(profiles_path: str | None) -> list[LinkedInProfile]:
    if profiles_path and Path(profiles_path).exists():
        with open(profiles_path, encoding="utf-8") as f:
            raw = json.load(f)
        profiles = [LinkedInProfile(**p) for p in raw]
        logger.info(f"Loaded {len(profiles)} profiles from {profiles_path}")
    else:
        from evaluation.mock_data.profiles import get_all_mock_profiles
        profiles = get_all_mock_profiles()
        logger.info(f"Using {len(profiles)} mock profiles (no --profiles file given)")
    return profiles


def run(args):
    # Load profiles once (shared across all JDs)
    profiles = load_profiles(args.profiles)

    # Credibility filter
    if not args.no_credibility:
        scorer = CredibilityScorer(mock_mode=True, enable_llm=False)
        logger.info("Running credibility filter...")
        cred_results = scorer.score_batch(profiles)

        accepted = []
        for cr in cred_results:
            profile = next(p for p in profiles if p.profile_id == cr.profile_id)
            status = f"[{cr.verdict}] {cr.final_score:.0f}/100"
            if cr.verdict in ("HARD_REJECT", "SOFT_REJECT"):
                logger.warning(f"  FILTERED OUT: {cr.candidate_name} {status}")
            else:
                accepted.append(profile)
                flag = " ⚠ REVIEW" if cr.verdict == "REVIEW" else ""
                logger.info(f"  PASSED: {cr.candidate_name} {status}{flag}")

        print(f"\nCredibility filter: {len(accepted)}/{len(profiles)} passed\n")
        profiles = accepted
    else:
        print(f"\nCredibility filter: skipped ({len(profiles)} profiles)\n")

    if not profiles:
        print("No profiles passed credibility filter. Exiting.")
        return

    # Matching pipeline
    config = PipelineConfig(
        mock_mode=True,
        bi_encoder_top_k=min(50, len(profiles)),
        cross_encoder_top_k=min(20, len(profiles)),
        llm_top_n=0,       # set to 5 and add ANTHROPIC_API_KEY to use LLM
        enable_llm=False,
    )
    pipeline = MatchingPipeline(config)

    all_results = {}

    for jd_path in args.jd:
        jd = parse_jd_from_file(
            path=jd_path,
            company=args.company,
        )

        print(f"{'='*60}")
        print(f"JD: {jd.title}")
        print(f"File: {jd_path}")
        print(f"Domain: {jd.domain} | Min exp: {jd.hard_criteria.min_years_experience}y"
              f" | Edu: {jd.hard_criteria.required_education_level}"
              f" | Certs: {jd.hard_criteria.required_certifications or 'none'}")
        print(f"{'='*60}")

        result = pipeline.run(jd, profiles)

        print(f"Candidates: {result.total_candidates} → "
              f"hard filter: {result.hard_filter_passed} → "
              f"shortlist: {len(result.final_shortlist)} "
              f"({result.latency_ms:.0f}ms)\n")

        if not result.final_shortlist:
            print("  No candidates matched.\n")
            continue

        print(f"{'Rank':<5} {'Name':<35} {'Score':>6}  {'Stage'}")
        print("-" * 65)
        for r in result.final_shortlist:
            print(f"  #{r.rank:<3} {r.candidate_name:<35} {r.final_score:>5.1f}  {r.stage_reached}")
            if r.top_matching_skills:
                print(f"       Skills: {', '.join(r.top_matching_skills[:4])}")
            if r.skill_gaps:
                print(f"       Gaps:   {', '.join(r.skill_gaps[:3])}")

        print()
        all_results[jd.title] = [
            {"rank": r.rank, "name": r.candidate_name, "score": r.final_score}
            for r in result.final_shortlist
        ]

    # Save output
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            json.dump(all_results, f, ensure_ascii=False, indent=2)
        print(f"\nResults saved to {args.output}")


def main():
    parser = argparse.ArgumentParser(description="Run full recruitment pipeline on JD files")
    parser.add_argument("--jd", nargs="+", required=True,
                        help="Path(s) to JD file(s) (.docx or .txt)")
    parser.add_argument("--profiles", default=None,
                        help="Path to scraped profiles JSON (default: use mock data)")
    parser.add_argument("--company", default="Techcombank",
                        help="Company name (default: Techcombank)")
    parser.add_argument("--no-credibility", action="store_true",
                        help="Skip credibility filter")
    parser.add_argument("--output", default=None,
                        help="Save ranked results to JSON file")
    args = parser.parse_args()

    run(args)


if __name__ == "__main__":
    main()
