"""
Field-level accuracy evaluation: predicted profiles (output/) vs gold profiles (output_gold_dataset/).

Compares three fields for each matched profile:
  - skills     : set-based Precision / Recall / F1
  - experience : entry-level recall by company name match + field accuracy
  - education  : entry-level recall by institution name match + field accuracy

Usage:
    python -m evaluation.field_accuracy
    python -m evaluation.field_accuracy --verbose
    python -m evaluation.field_accuracy --output report.json
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).parent.parent
OUTPUT_DIR = ROOT / "output"
GOLD_DIR   = ROOT / "output_gold_dataset"

FUZZY_THRESHOLD = 0.65   # SequenceMatcher ratio to count a match


# ─────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────

def _norm_str(s: str) -> str:
    """Lowercase, collapse whitespace, strip punctuation for fuzzy compare."""
    if not s:
        return ""
    s = s.lower().strip()
    s = re.sub(r"\s+", " ", s)
    return s


def _sim(a: str, b: str) -> float:
    return SequenceMatcher(None, _norm_str(a), _norm_str(b)).ratio()


def _norm_skill(name: str) -> str:
    """Normalize skill name: lowercase, strip, collapse spaces."""
    return re.sub(r"\s+", " ", name.lower().strip())


def _best_match(target: str, candidates: list[str]) -> tuple[Optional[str], float]:
    """Return (best_candidate, ratio) for target against a list."""
    best, best_ratio = None, 0.0
    for c in candidates:
        r = _sim(target, c)
        if r > best_ratio:
            best, best_ratio = c, r
    return best, best_ratio


# ─────────────────────────────────────────────
# Per-field comparison
# ─────────────────────────────────────────────

def compare_skills(pred: list[dict], gold: list[dict]) -> dict:
    """Set-based skill comparison after name normalization."""
    pred_names = {_norm_skill(s["name"]) for s in pred if s.get("name")}
    gold_names = {_norm_skill(s["name"]) for s in gold if s.get("name")}

    if not pred_names and not gold_names:
        return {"precision": 1.0, "recall": 1.0, "f1": 1.0,
                "pred_count": 0, "gold_count": 0, "matched": 0}

    matched = len(pred_names & gold_names)
    precision = matched / len(pred_names) if pred_names else 0.0
    recall    = matched / len(gold_names) if gold_names else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0

    return {
        "precision":   round(precision, 4),
        "recall":      round(recall, 4),
        "f1":          round(f1, 4),
        "pred_count":  len(pred_names),
        "gold_count":  len(gold_names),
        "matched":     matched,
    }


def _match_entries(pred_entries: list[dict], gold_entries: list[dict],
                   key: str) -> list[tuple[dict, dict, float]]:
    """
    Greedily match pred entries to gold entries by field `key` (company / institution).
    Returns list of (pred_entry, gold_entry, similarity).
    """
    matched_pairs: list[tuple[dict, dict, float]] = []
    used_gold = set()

    for pe in pred_entries:
        pred_val = pe.get(key, "") or ""
        best_gold, best_ratio, best_idx = None, 0.0, -1
        for gi, ge in enumerate(gold_entries):
            if gi in used_gold:
                continue
            gold_val = ge.get(key, "") or ""
            r = _sim(pred_val, gold_val)
            if r > best_ratio:
                best_gold, best_ratio, best_idx = ge, r, gi
        if best_ratio >= FUZZY_THRESHOLD and best_gold is not None:
            matched_pairs.append((pe, best_gold, best_ratio))
            used_gold.add(best_idx)

    return matched_pairs


def compare_experience(pred: list[dict], gold: list[dict]) -> dict:
    """
    Match experience entries by company name (fuzzy).
    Metrics:
      - entry_precision: matched_pred / total_pred
      - entry_recall:    matched_pred / total_gold
      - title_acc:       title similarity on matched pairs (avg)
      - date_acc:        start_date match on matched pairs
    """
    if not pred and not gold:
        return {"entry_precision": 1.0, "entry_recall": 1.0, "entry_f1": 1.0,
                "title_acc": 1.0, "date_acc": 1.0,
                "pred_count": 0, "gold_count": 0, "matched_count": 0}

    pairs = _match_entries(pred, gold, "company")
    n_matched = len(pairs)
    pred_count = len(pred)
    gold_count = len(gold)

    ep = n_matched / pred_count if pred_count else 0.0
    er = n_matched / gold_count if gold_count else 0.0
    ef1 = (2 * ep * er / (ep + er)) if (ep + er) > 0 else 0.0

    title_sims = [_sim(pe.get("title", ""), ge.get("title", "")) for pe, ge, _ in pairs]
    title_acc = sum(title_sims) / len(title_sims) if title_sims else 1.0

    def _date_match(pe: dict, ge: dict) -> bool:
        sd_p = _norm_str(str(pe.get("start_date") or ""))
        sd_g = _norm_str(str(ge.get("start_date") or ""))
        if not sd_p and not sd_g:
            return True
        return _sim(sd_p, sd_g) >= 0.8

    date_matches = [_date_match(pe, ge) for pe, ge, _ in pairs]
    date_acc = sum(date_matches) / len(date_matches) if date_matches else 1.0

    return {
        "entry_precision":  round(ep, 4),
        "entry_recall":     round(er, 4),
        "entry_f1":         round(ef1, 4),
        "title_acc":        round(title_acc, 4),
        "date_acc":         round(date_acc, 4),
        "pred_count":       pred_count,
        "gold_count":       gold_count,
        "matched_count":    n_matched,
    }


def compare_education(pred: list[dict], gold: list[dict]) -> dict:
    """
    Match education entries by institution name (fuzzy).
    Metrics:
      - entry_precision / recall / f1
      - degree_acc: degree field similarity on matched pairs
    """
    if not pred and not gold:
        return {"entry_precision": 1.0, "entry_recall": 1.0, "entry_f1": 1.0,
                "degree_acc": 1.0,
                "pred_count": 0, "gold_count": 0, "matched_count": 0}

    pairs = _match_entries(pred, gold, "institution")
    n_matched = len(pairs)
    pred_count = len(pred)
    gold_count = len(gold)

    ep = n_matched / pred_count if pred_count else 0.0
    er = n_matched / gold_count if gold_count else 0.0
    ef1 = (2 * ep * er / (ep + er)) if (ep + er) > 0 else 0.0

    degree_sims = [_sim(pe.get("degree", ""), ge.get("degree", "")) for pe, ge, _ in pairs]
    degree_acc = sum(degree_sims) / len(degree_sims) if degree_sims else 1.0

    return {
        "entry_precision":  round(ep, 4),
        "entry_recall":     round(er, 4),
        "entry_f1":         round(ef1, 4),
        "degree_acc":       round(degree_acc, 4),
        "pred_count":       pred_count,
        "gold_count":       gold_count,
        "matched_count":    n_matched,
    }


# ─────────────────────────────────────────────
# Data loading
# ─────────────────────────────────────────────

@dataclass
class ProfileResult:
    profile_id: str
    full_name: str
    task_id: str
    keyword: str
    skills: dict
    experience: dict
    education: dict


def _load_task(folder: Path, task_id: str) -> dict[str, dict]:
    """Load a task JSON file → {profile_id: profile_dict}."""
    path = folder / f"task_{task_id}.json"
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return {p["profile_id"]: p for p in data}


def _load_meta(task_id: str) -> dict:
    path = GOLD_DIR / f"task_{task_id}_meta.json"
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _get_task_ids() -> list[str]:
    gold_ids = {
        f.stem.replace("task_", "")
        for f in GOLD_DIR.glob("task_*.json")
        if not f.stem.endswith("_meta")
    }
    out_ids = {
        f.stem.replace("task_", "")
        for f in OUTPUT_DIR.glob("task_*.json")
        if not f.stem.endswith("_meta")
    }
    return sorted(gold_ids & out_ids)


# ─────────────────────────────────────────────
# Main evaluation
# ─────────────────────────────────────────────

def run_evaluation(verbose: bool = False) -> list[ProfileResult]:
    task_ids = _get_task_ids()
    results: list[ProfileResult] = []

    for task_id in task_ids:
        meta = _load_meta(task_id)
        keyword = meta.get("keyword", task_id)

        pred_profiles = _load_task(OUTPUT_DIR, task_id)
        gold_profiles = _load_task(GOLD_DIR, task_id)

        common_ids = set(pred_profiles) & set(gold_profiles)

        for pid in sorted(common_ids):
            pred = pred_profiles[pid]
            gold = gold_profiles[pid]

            skill_res = compare_skills(
                pred.get("skills", []),
                gold.get("skills", [])
            )
            exp_res = compare_experience(
                pred.get("experience", []),
                gold.get("experience", [])
            )
            edu_res = compare_education(
                pred.get("education", []),
                gold.get("education", [])
            )

            r = ProfileResult(
                profile_id=pid,
                full_name=pred.get("full_name", ""),
                task_id=task_id,
                keyword=keyword,
                skills=skill_res,
                experience=exp_res,
                education=edu_res,
            )
            results.append(r)

            if verbose:
                _print_profile_row(r)

    return results


# ─────────────────────────────────────────────
# Reporting
# ─────────────────────────────────────────────

def _print_profile_row(r: ProfileResult):
    sk = r.skills
    ex = r.experience
    ed = r.education
    print(
        f"  {r.full_name[:28]:<28} "
        f"skill P/R/F1={sk['precision']:.2f}/{sk['recall']:.2f}/{sk['f1']:.2f} "
        f"({sk['matched']}/{sk['pred_count']} pred, {sk['gold_count']} gold) | "
        f"exp recall={ex['entry_recall']:.2f} ({ex['matched_count']}/{ex['gold_count']}) | "
        f"edu recall={ed['entry_recall']:.2f} ({ed['matched_count']}/{ed['gold_count']})"
    )


def _avg(vals: list[float]) -> float:
    return sum(vals) / len(vals) if vals else 0.0


def print_report(results: list[ProfileResult], save_path: Optional[Path] = None):
    if not results:
        print("No matched profiles found.")
        return

    total = len(results)

    # ── Overall averages ──────────────────────────────────────────────────────
    sk_p  = _avg([r.skills["precision"] for r in results])
    sk_r  = _avg([r.skills["recall"]    for r in results])
    sk_f1 = _avg([r.skills["f1"]        for r in results])

    ex_p   = _avg([r.experience["entry_precision"] for r in results])
    ex_r   = _avg([r.experience["entry_recall"]    for r in results])
    ex_f1  = _avg([r.experience["entry_f1"]        for r in results])
    ex_ttl = _avg([r.experience["title_acc"]       for r in results])
    ex_dt  = _avg([r.experience["date_acc"]        for r in results])

    ed_p    = _avg([r.education["entry_precision"] for r in results])
    ed_r    = _avg([r.education["entry_recall"]    for r in results])
    ed_f1   = _avg([r.education["entry_f1"]        for r in results])
    ed_deg  = _avg([r.education["degree_acc"]      for r in results])

    # ── Header ────────────────────────────────────────────────────────────────
    w = 90
    print(f"\n{'='*w}")
    print("FIELD-LEVEL ACCURACY REPORT")
    print(f"Predicted: output/   |   Gold: output_gold_dataset/   |   Profiles matched: {total}")
    print(f"{'='*w}")

    # ── Skills ────────────────────────────────────────────────────────────────
    print(f"\n{'─'*w}")
    print("SKILLS")
    print(f"  Avg Precision  (pred skills found in gold):  {sk_p:.4f}  ({sk_p*100:.1f}%)")
    print(f"  Avg Recall     (gold skills captured):       {sk_r:.4f}  ({sk_r*100:.1f}%)")
    print(f"  Avg F1:                                      {sk_f1:.4f}  ({sk_f1*100:.1f}%)")

    total_gold_skills = sum(r.skills["gold_count"] for r in results)
    total_pred_skills = sum(r.skills["pred_count"] for r in results)
    total_matched_skills = sum(r.skills["matched"] for r in results)
    print(f"\n  Corpus totals:  pred={total_pred_skills}  gold={total_gold_skills}  matched={total_matched_skills}")
    print(f"  Corpus Precision: {total_matched_skills/total_pred_skills:.4f}" if total_pred_skills else "  (no pred skills)")
    print(f"  Corpus Recall:    {total_matched_skills/total_gold_skills:.4f}" if total_gold_skills else "  (no gold skills)")

    # ── Experience ────────────────────────────────────────────────────────────
    print(f"\n{'─'*w}")
    print("EXPERIENCE")
    print(f"  Avg Entry Precision  (pred exp found in gold):  {ex_p:.4f}  ({ex_p*100:.1f}%)")
    print(f"  Avg Entry Recall     (gold exp captured):       {ex_r:.4f}  ({ex_r*100:.1f}%)")
    print(f"  Avg Entry F1:                                   {ex_f1:.4f}  ({ex_f1*100:.1f}%)")
    print(f"  Avg Title Accuracy   (on matched entries):      {ex_ttl:.4f}  ({ex_ttl*100:.1f}%)")
    print(f"  Avg Date Accuracy    (on matched entries):      {ex_dt:.4f}  ({ex_dt*100:.1f}%)")

    total_gold_exp = sum(r.experience["gold_count"] for r in results)
    total_pred_exp = sum(r.experience["pred_count"] for r in results)
    total_matched_exp = sum(r.experience["matched_count"] for r in results)
    print(f"\n  Corpus totals:  pred={total_pred_exp}  gold={total_gold_exp}  matched={total_matched_exp}")

    # ── Education ─────────────────────────────────────────────────────────────
    print(f"\n{'─'*w}")
    print("EDUCATION")
    print(f"  Avg Entry Precision  (pred edu found in gold):  {ed_p:.4f}  ({ed_p*100:.1f}%)")
    print(f"  Avg Entry Recall     (gold edu captured):       {ed_r:.4f}  ({ed_r*100:.1f}%)")
    print(f"  Avg Entry F1:                                   {ed_f1:.4f}  ({ed_f1*100:.1f}%)")
    print(f"  Avg Degree Accuracy  (on matched entries):      {ed_deg:.4f}  ({ed_deg*100:.1f}%)")

    total_gold_edu = sum(r.education["gold_count"] for r in results)
    total_pred_edu = sum(r.education["pred_count"] for r in results)
    total_matched_edu = sum(r.education["matched_count"] for r in results)
    print(f"\n  Corpus totals:  pred={total_pred_edu}  gold={total_gold_edu}  matched={total_matched_edu}")

    # ── Per-task breakdown ────────────────────────────────────────────────────
    print(f"\n{'─'*w}")
    print("PER-TASK BREAKDOWN")
    print(f"\n  {'Keyword':<22} {'Profiles':>8}  {'Skill-F1':>9} {'Skill-R':>8}  {'Exp-F1':>7} {'Exp-R':>7}  {'Edu-F1':>7} {'Edu-R':>7}")
    print(f"  {'-'*85}")

    by_task: dict[str, list[ProfileResult]] = defaultdict(list)
    for r in results:
        by_task[r.task_id].append(r)

    for task_id in sorted(by_task):
        grp = by_task[task_id]
        kw = grp[0].keyword[:21]
        n = len(grp)
        s_f1 = _avg([r.skills["f1"]            for r in grp])
        s_r  = _avg([r.skills["recall"]         for r in grp])
        e_f1 = _avg([r.experience["entry_f1"]   for r in grp])
        e_r  = _avg([r.experience["entry_recall"] for r in grp])
        d_f1 = _avg([r.education["entry_f1"]    for r in grp])
        d_r  = _avg([r.education["entry_recall"] for r in grp])
        print(
            f"  {kw:<22} {n:>8}"
            f"  {s_f1:>9.3f} {s_r:>8.3f}"
            f"  {e_f1:>7.3f} {e_r:>7.3f}"
            f"  {d_f1:>7.3f} {d_r:>7.3f}"
        )

    # ── Summary ───────────────────────────────────────────────────────────────
    print(f"\n{'─'*w}")
    print("SUMMARY")
    print(f"  {'Field':<12} {'Precision':>10} {'Recall':>10} {'F1':>10}")
    print(f"  {'-'*45}")
    print(f"  {'Skills':<12} {sk_p:>10.4f} {sk_r:>10.4f} {sk_f1:>10.4f}")
    print(f"  {'Experience':<12} {ex_p:>10.4f} {ex_r:>10.4f} {ex_f1:>10.4f}")
    print(f"  {'Education':<12} {ed_p:>10.4f} {ed_r:>10.4f} {ed_f1:>10.4f}")
    print()

    # ── Save JSON ─────────────────────────────────────────────────────────────
    if save_path:
        report = {
            "summary": {
                "profiles_matched": total,
                "skills":     {"precision": round(sk_p, 4),  "recall": round(sk_r, 4),  "f1": round(sk_f1, 4)},
                "experience": {"precision": round(ex_p, 4),  "recall": round(ex_r, 4),  "f1": round(ex_f1, 4),
                               "title_acc": round(ex_ttl, 4), "date_acc": round(ex_dt, 4)},
                "education":  {"precision": round(ed_p, 4),  "recall": round(ed_r, 4),  "f1": round(ed_f1, 4),
                               "degree_acc": round(ed_deg, 4)},
            },
            "per_task": {
                tid: {
                    "keyword": grp[0].keyword,
                    "profiles": len(grp),
                    "skills":     {"f1": round(_avg([r.skills["f1"] for r in grp]), 4),
                                   "precision": round(_avg([r.skills["precision"] for r in grp]), 4),
                                   "recall": round(_avg([r.skills["recall"] for r in grp]), 4)},
                    "experience": {"f1": round(_avg([r.experience["entry_f1"] for r in grp]), 4),
                                   "recall": round(_avg([r.experience["entry_recall"] for r in grp]), 4)},
                    "education":  {"f1": round(_avg([r.education["entry_f1"] for r in grp]), 4),
                                   "recall": round(_avg([r.education["entry_recall"] for r in grp]), 4)},
                }
                for tid, grp in by_task.items()
            },
            "per_profile": [
                {
                    "profile_id": r.profile_id,
                    "full_name":  r.full_name,
                    "task_id":    r.task_id,
                    "keyword":    r.keyword,
                    "skills":     r.skills,
                    "experience": r.experience,
                    "education":  r.education,
                }
                for r in results
            ],
        }
        save_path.write_text(json.dumps(report, ensure_ascii=False, indent=2))
        print(f"Full JSON report saved → {save_path}")


# ─────────────────────────────────────────────
# Entry point
# ─────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Field-level accuracy: output/ vs output_gold_dataset/"
    )
    parser.add_argument("--verbose", "-v", action="store_true",
                        help="Print per-profile results")
    parser.add_argument("--output", metavar="PATH",
                        help="Save full JSON report to this file")
    parser.add_argument("--task", metavar="TASK_ID",
                        help="Evaluate a specific task ID only")
    args = parser.parse_args()

    results = run_evaluation(verbose=args.verbose)

    if args.task:
        results = [r for r in results if r.task_id == args.task]
        if not results:
            print(f"No results for task '{args.task}'")
            sys.exit(1)

    save_path = Path(args.output) if args.output else None
    print_report(results, save_path)


if __name__ == "__main__":
    main()
