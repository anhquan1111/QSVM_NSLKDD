"""Phân tích độ nhạy fold-CV: thống kê paired + Holm bằng ĐÚNG hàm của analyze_c4.

Đọc `results/nslkdd/c4_foldcv/foldcv_per_run.csv` và `cache/N*_run*.json`
(sinh bởi `run_foldcv_sensitivity.py`), xuất ra cùng thư mục:

    foldcv_pairwise_statistics_original_cv.csv   — giao thức gốc, chạy lại trên máy này
    foldcv_pairwise_statistics_fold_cv.csv       — representation fit trong từng fold
    foldcv_verdict_comparison.csv                — 42 ô: verdict đã lưu / gốc-máy-này / fold
    foldcv_hp_changes.csv                        — số ô đổi siêu tham số theo (mô hình, N)
    foldcv_summary.json

Chạy:
    uv run python runners/analyze_foldcv_sensitivity.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src import c4_pipeline as c4  # noqa: E402

OUT = ROOT / "results" / "nslkdd" / "c4_foldcv"
REV = ROOT / "results" / "nslkdd" / "c4_revision"
MODEL_ORDER = ["QSVM_ZZ", "QSVM_Z", "SVM_Linear", "SVM_Poly2", "SVM_RBF",
               "RandomForest", "XGBoost"]
N_GRID = [100, 200, 500, 1000, 2000, 5000, 10000]


def pairwise(block: pd.DataFrame) -> pd.DataFrame:
    """Giống hệt bước thống kê của analyze_c4.main (family Holm theo n_train)."""
    stats = c4.build_pairwise_table(block, metric="f1_macro", group_cols=["n_train"])
    stats.insert(0, "dataset", "NSL-KDD")
    stats.insert(1, "arm", "tuned_per_N")
    stats.insert(2, "test_split", "full_test")
    return stats


def counts(stats: pd.DataFrame) -> dict:
    vc = stats.verdict.value_counts()
    return {k: int(vc.get(k, 0)) for k in ("QSVM-favorable", "classical-favorable",
                                           "inconclusive")}


def _norm(hp: dict) -> dict:
    return {k: (float(v) if isinstance(v, (int, float)) and v is not None else v)
            for k, v in hp.items() if not k.startswith("_")}


def main():
    # --- 0. Kiểm đường thống kê: tính lại từ per-run đã lưu phải ra đúng file đã lưu ---
    stored_stats = pd.read_csv(REV / "c4_pairwise_statistics_natural.csv")
    per = pd.read_csv(REV / "c4_per_run_natural_refit_per_N.csv")
    per["test_split"] = per.test_split.replace({"full_kddtest_plus": "full_test"})
    per = per.drop_duplicates(subset=["arm", "n_train", "run_id", "test_split", "model"])
    blk = per[(per.arm == "tuned_per_N") & (per.test_split == "full_test")]
    recomputed = pairwise(blk)
    key = ["n_train", "baseline"]
    chk = stored_stats.merge(recomputed, on=key, suffixes=("_s", "_r"))
    stats_path_ok = bool((chk.verdict_s == chk.verdict_r).all()
                         and (chk.holm_p_s - chk.holm_p_r).abs().max() < 1e-12)
    print(f"Duong thong ke tai hien file da luu: {stats_path_ok}  {counts(stored_stats)}")

    # --- 1. Thống kê hai giao thức chạy trên máy này ---
    df = pd.read_csv(OUT / "foldcv_per_run.csv")
    res = {}
    for proto in ("original_cv", "fold_cv"):
        b = df[df.protocol == proto]
        n_cells = b.groupby(["n_train", "run_id"]).ngroups
        assert n_cells == 70, f"{proto}: {n_cells} o, can 70"
        st = pairwise(b)
        st.to_csv(OUT / f"foldcv_pairwise_statistics_{proto}.csv", index=False)
        res[proto] = st
        print(f"{proto}: {counts(st)}")

    cols = ["n_train", "baseline", "mean_delta", "holm_p", "verdict"]
    cmp = (stored_stats[cols].rename(columns=lambda c: c if c in key else f"{c}_stored")
           .merge(res["original_cv"][cols].rename(
               columns=lambda c: c if c in key else f"{c}_original_here"), on=key)
           .merge(res["fold_cv"][cols].rename(
               columns=lambda c: c if c in key else f"{c}_fold"), on=key))
    cmp["changed_fold_vs_original_here"] = cmp.verdict_fold != cmp.verdict_original_here
    cmp["changed_fold_vs_stored"] = cmp.verdict_fold != cmp.verdict_stored
    cmp["changed_original_here_vs_stored"] = cmp.verdict_original_here != cmp.verdict_stored
    cmp.to_csv(OUT / "foldcv_verdict_comparison.csv", index=False)

    # --- 2. Siêu tham số đổi ---
    rows = []
    for n in N_GRID:
        for r in range(1, 11):
            p = OUT / "cache" / f"N{n}_run{r}.json"
            if not p.exists():
                p = OUT / "cache" / f"N{n}_run{r}_gate.json"
            with open(p, encoding="utf-8") as fp:
                c = json.load(fp)
            for m in MODEL_ORDER:
                o, f = _norm(c["hp_original_cv"][m]), _norm(c["hp_fold_cv"][m])
                s = _norm(c["hp_stored"][m]) if c["hp_stored"] else None
                rows.append({"n_train": n, "run_id": r, "model": m,
                             "hp_original_here": json.dumps(o), "hp_fold": json.dumps(f),
                             "hp_stored": json.dumps(s),
                             "changed_fold_vs_original_here": o != f,
                             "original_here_matches_stored": (s == o) if s else None,
                             "n_rare_train": c["n_rare_train"]})
    hp = pd.DataFrame(rows)
    hp.to_csv(OUT / "foldcv_hp_cells.csv", index=False)
    tab = hp.pivot_table(index="model", columns="n_train",
                         values="changed_fold_vs_original_here", aggfunc="sum")
    tab["total"] = tab.sum(axis=1)
    tab = tab.loc[MODEL_ORDER]
    tab.to_csv(OUT / "foldcv_hp_changes.csv")
    # QSVM_Z luôn đổi cùng QSVM_ZZ (dùng chung C) -> đếm "mô hình độc lập" bỏ QSVM_Z
    n_changed = int(hp[hp.model != "QSVM_Z"].changed_fold_vs_original_here.sum())
    n_total = int((hp.model != "QSVM_Z").sum())
    n_stored_mismatch = int((hp.original_here_matches_stored == False).sum())  # noqa: E712

    summary = {
        "stats_path_reproduces_stored_file": stats_path_ok,
        "verdicts_stored": counts(stored_stats),
        "verdicts_original_cv_here": counts(res["original_cv"]),
        "verdicts_fold_cv": counts(res["fold_cv"]),
        "cells_changed_fold_vs_original_here": int(cmp.changed_fold_vs_original_here.sum()),
        "cells_changed_fold_vs_stored": int(cmp.changed_fold_vs_stored.sum()),
        "cells_changed_original_here_vs_stored": int(cmp.changed_original_here_vs_stored.sum()),
        "hp_choices_changed_fold_vs_original_here": n_changed,
        "hp_choices_total_excl_QSVM_Z": n_total,
        "hp_original_here_mismatch_stored_all_models": n_stored_mismatch,
        "hp_changes_by_model": tab["total"].astype(int).to_dict(),
    }
    with open(OUT / "foldcv_summary.json", "w", encoding="utf-8") as fp:
        json.dump(summary, fp, indent=1, ensure_ascii=False)
    print(json.dumps(summary, indent=1, ensure_ascii=False))
    print("\n=== O doi verdict (fold vs goc-may-nay) ===")
    ch = cmp[cmp.changed_fold_vs_original_here | cmp.changed_fold_vs_stored]
    print(ch[["n_train", "baseline", "verdict_stored", "verdict_original_here",
              "verdict_fold", "mean_delta_original_here", "mean_delta_fold",
              "holm_p_original_here", "holm_p_fold"]].to_string(index=False))
    print("\n=== So o doi sieu tham so (fold vs goc), theo mo hinh x N ===")
    print(tab.to_string())


if __name__ == "__main__":
    main()
