"""Độ nhạy C4 khi representation được fit LẠI bên trong từng fold CV (phản biện QMI).

Vấn đề phản biện chỉ ra: `run_c4.run_one` fit representation (SelectKBest dùng nhãn,
PCA, MinMax về [0, pi]) trên TOÀN BỘ tập train N mẫu rồi mới dò siêu tham số bằng
5-fold CV trên chính tập đó -> fold kiểm định rò vào tiền xử lý LÚC CHỌN MÔ HÌNH
(test chính thức KDDTest+ không bị rò).

Script này làm lại đúng phần chọn siêu tham số của quét natural / tuned_per_N /
refit_per_N, với hai giao thức chạy CÙNG MÁY, CÙNG tập con, CÙNG fold, CÙNG lưới:

- ``original_cv``: gọi NGUYÊN `run_c4.tune_all_models` (representation fit trên cả
  tập N mẫu, Gram cắt theo fold) -> mốc so sánh sinh ra trên máy này.
- ``fold_cv``: mỗi fold fit representation chỉ trên fold-train, áp lên fold-val;
  Gram lượng tử từng fold tính lại từ statevector. Quy tắc chọn giữ nguyên: 1-SE cho
  SVM/QSVM, best-mean cho RF/XGB, QSVM_Z dùng C của QSVM_ZZ.

Mô hình cuối giống bản gốc: representation fit trên cả tập N mẫu, chấm trên toàn bộ
KDDTest+. Mô hình nào có siêu tham số không đổi thì mô hình cuối y hệt -> chép metric
của `original_cv`, không fit lại.

Cổng (`--gate`): ở các ô được chọn, chạy thêm bộ dò theo fold tự viết ở chế độ
``global`` (lát cắt của representation toàn tập) và đòi nó khớp TUYỆT ĐỐI với
`tune_all_models` (siêu tham số + điểm CV của C lượng tử); đồng thời so siêu tham số
của `original_cv` với siêu tham số đã lưu trong cache C4. Như vậy bộ dò ``fold`` chỉ
khác bản gốc đúng ở chỗ fit representation.

Đường statevector: mặc định ``qiskit`` cho NSL-KDD (cache C4 gốc sinh bằng
`Statevector` của Qiskit; xem `run_dedup_sensitivity.py`), dùng cho CẢ HAI giao thức.

Chạy:
    uv run python runners/run_foldcv_sensitivity.py --gate --n-grid 100 1000 --run-ids 1
    uv run python runners/run_foldcv_sensitivity.py --workers-small 4 --workers-big 2
Phân tích: `runners/analyze_foldcv_sensitivity.py`.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from itertools import product
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.metrics import f1_score
from sklearn.model_selection import StratifiedKFold
from sklearn.svm import SVC

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "runners"))

from src import c4_pipeline as c4  # noqa: E402
import run_c4  # noqa: E402

REGIME = "natural"
REPR_MODE = "refit_per_N"
ARM = "tuned_per_N"
MODEL_ORDER = ["QSVM_ZZ", "QSVM_Z", "SVM_Linear", "SVM_Poly2", "SVM_RBF",
               "RandomForest", "XGBoost"]
OUT_DIR = ROOT / "results" / "nslkdd" / "c4_foldcv"
STORED_CACHE = ROOT / "results" / "nslkdd" / "c4_revision" / "cache"
CV_RANDOM_STATE = 42
# Tập con không dựng lại được trên máy này (c4_dedup/gate_report.csv: mọi mô hình FAIL)
UNREBUILDABLE = {(10000, 2), (10000, 6), (10000, 9), (10000, 10), (5000, 9)}


# ---------------------------------------------------------------------------
# 1. Statevector
# ---------------------------------------------------------------------------

_FMAPS: dict = {}


def statevectors(X_ang: np.ndarray, kernel: str, n_qubits: int, sv_path: str) -> np.ndarray:
    """Statevector theo đường đã chọn; KHÔNG đọc/ghi cache C4 gốc."""
    if sv_path == "fast":
        return c4.compute_statevectors_fast(X_ang, kernel, n_qubits)
    if kernel not in _FMAPS:
        _FMAPS[kernel] = c4.build_feature_map(kernel, n_qubits)
    return c4.compute_statevectors(X_ang, _FMAPS[kernel])


# ---------------------------------------------------------------------------
# 2. Bộ dò siêu tham số theo fold (dùng chung cho chế độ global và fold)
# ---------------------------------------------------------------------------


def _row_stats(scores: list[float]) -> dict:
    """Cùng công thức với `tune_quantum_C` / `tune_estimator`."""
    s = np.asarray(scores, dtype=float)
    return {"mean_score": float(s.mean()), "std_score": float(s.std(ddof=1)),
            "se_score": float(s.std(ddof=1) / np.sqrt(len(s))), "n_folds": int(len(s))}


def tune_with_folds(df_train, fc, y, spec, mode: str, sv_path: str, protocol: dict,
                    run_seed: int, X_pca_full=None, gram_zz_full=None) -> dict:
    """Dò 7 mô hình đúng như `run_c4.tune_all_models`, chỉ khác nguồn đặc trưng mỗi fold.

    mode = "global": đặc trưng fold là LÁT CẮT của representation fit trên cả tập
                     (phải tái hiện tuyệt đối `tune_all_models` -> dùng làm cổng).
    mode = "fold"  : representation fit lại trên fold-train, áp lên fold-val;
                     Gram ZZ tính lại từ statevector của từng fold.
    """
    hp_cfg = protocol["hyperparameter_protocol"]["primary_arm"]
    c_grid = hp_cfg["grids"]["C_svm_and_qsvm"]
    cv = StratifiedKFold(n_splits=hp_cfg["cv_folds"], shuffle=True,
                         random_state=CV_RANDOM_STATE)
    # Chỉ số fold chỉ phụ thuộc (n, y): giống hệt cv.split(gram, y) / cv.split(X, y)
    folds = list(cv.split(np.zeros((len(y), 1)), y))

    # --- đặc trưng classical mỗi fold (nhỏ, giữ hết trong RAM) ---
    fold_pca, fold_ang = [], []
    for tr, va in folds:
        if mode == "global":
            fold_pca.append((X_pca_full[tr], X_pca_full[va]))
            fold_ang.append(None)
        else:
            rep = c4.make_representation(REPR_MODE, select_k=spec.select_k,
                                         n_components=spec.n_qubits)
            rep.fit(df_train.iloc[tr], fc)
            a_tr, p_tr = rep.transform(df_train.iloc[tr], fc)
            a_va, p_va = rep.transform(df_train.iloc[va], fc)
            fold_pca.append((p_tr, p_va))
            fold_ang.append((a_tr, a_va))

    # --- QSVM_ZZ: vòng fold ở ngoài để mỗi lúc chỉ giữ một cặp Gram ---
    q_scores = {float(c): [] for c in c_grid}
    for i, (tr, va) in enumerate(folds):
        if mode == "global":
            K_tr = gram_zz_full[np.ix_(tr, tr)]
            K_va = gram_zz_full[np.ix_(va, tr)]
        else:
            a_tr, a_va = fold_ang[i]
            psi_tr = statevectors(a_tr, "ZZ", spec.n_qubits, sv_path)
            psi_va = statevectors(a_va, "ZZ", spec.n_qubits, sv_path)
            K_tr = c4.gram_from_statevectors(psi_tr)
            K_va = c4.gram_from_statevectors(psi_va, psi_tr)
            del psi_tr, psi_va
        for c_value in c_grid:
            # Sao đúng `_cv_scores_precomputed` (SVC không đặt max_iter/random_state)
            model = SVC(kernel="precomputed", C=float(c_value), probability=False)
            model.fit(K_tr, y[tr])
            q_scores[float(c_value)].append(
                f1_score(y[va], model.predict(K_va), average="macro"))
        del K_tr, K_va
    q_rows = []
    for c_value in c_grid:
        row = {"C": float(c_value)}
        row.update(_row_stats(q_scores[float(c_value)]))
        row["complexity"] = float(c_value)
        q_rows.append(row)
    q_chosen, _, _ = c4.select_one_se(q_rows)
    c_q = float(q_chosen["C"])
    out = {"QSVM_ZZ": {"C": c_q}, "QSVM_Z": {"C": c_q}}
    rows_all = {"QSVM_ZZ": q_rows}

    def grid_search(estimator, grid: dict, selection: str, complexity_fn=None):
        keys = list(grid)
        rows = []
        for values in product(*(grid[k] for k in keys)):
            params = dict(zip(keys, values))
            scores = []
            for (tr, va), (p_tr, p_va) in zip(folds, fold_pca):
                model = clone(estimator).set_params(**params)
                model.fit(p_tr, y[tr])
                scores.append(f1_score(y[va], model.predict(p_va), average="macro"))
            row = {"params": params}
            row.update(_row_stats(scores))
            if complexity_fn is not None:
                row["complexity"] = float(complexity_fn(params))
            rows.append(row)
        if selection == "1SE":
            chosen, _, _ = c4.select_one_se(rows)
        else:
            chosen, _, _ = c4.select_best_mean(rows)
        return dict(chosen["params"]), rows

    for name in c4.SVM_MODELS:
        out[name], rows_all[name] = grid_search(
            c4.make_svm_estimator(name), {"svc__C": c_grid}, "1SE",
            complexity_fn=lambda p: p["svc__C"])
    out["RandomForest"], rows_all["RandomForest"] = grid_search(
        c4.make_tree_estimator("RandomForest", {}, run_seed), hp_cfg["grids"]["rf"],
        "best_mean")
    out["XGBoost"], rows_all["XGBoost"] = grid_search(
        c4.make_tree_estimator("XGBoost", {}, run_seed), hp_cfg["grids"]["xgb"],
        "best_mean")
    return {"hp": out, "rows": rows_all}


# ---------------------------------------------------------------------------
# 3. Một ô (N, run)
# ---------------------------------------------------------------------------

_W: dict = {}


def _worker_init(sv_path: str):
    """Mỗi tiến trình nạp dữ liệu + protocol một lần."""
    # Giới hạn luồng BLAS mỗi tiến trình để các worker không tranh nhau
    root = c4.find_project_root()
    _W["root"] = root
    _W["protocol"] = c4.load_protocol(root)
    _W["spec"] = c4.get_spec("nslkdd")
    _W["data"] = c4.load_data(root, verbose=False, dataset="nslkdd")
    _W["sv_path"] = sv_path


def _norm_hp(hp: dict) -> dict:
    """Chuẩn hoá để so sánh (bỏ khoá phụ, ép float cho số)."""
    out = {}
    for m in MODEL_ORDER:
        out[m] = {k: (None if v is None else (float(v) if isinstance(v, (int, float)) else v))
                  for k, v in hp[m].items() if not k.startswith("_")}
    return out


def fit_and_score(names, hp, gram_tr, psi_tr, X_pca, y, run_seed, psi_te, X_te_pca,
                  y_te, is_rare) -> dict:
    """Fit mô hình cuối (cùng cách lọc khoá như run_c4.run_one) rồi chấm KDDTest+."""
    fitted = {}
    for name in names:
        if name in c4.QUANTUM_MODELS:
            fitted[name] = c4.make_quantum_svc(hp[name]["C"]).fit(gram_tr[name], y)
        elif name in c4.SVM_MODELS:
            params = {k: v for k, v in hp[name].items() if k.startswith("svc__")}
            fitted[name] = c4.make_svm_estimator(name).set_params(**params).fit(X_pca, y)
        else:
            params = {k: v for k, v in hp[name].items() if not k.startswith("_")}
            fitted[name] = c4.make_tree_estimator(name, params, run_seed).fit(X_pca, y)
    return run_c4.evaluate_split(fitted, psi_te, psi_tr, X_te_pca, y_te, is_rare)


def run_cell(n: int, run_id: int, gate: bool, force: bool) -> dict:
    cache_dir = OUT_DIR / "cache"
    path = cache_dir / f"N{n}_run{run_id}{'_gate' if gate else ''}.json"
    # Ô đã chạy ở chế độ cổng chứa đủ mọi thứ của ô thường -> dùng lại
    gate_path = cache_dir / f"N{n}_run{run_id}_gate.json"
    for p in ((path,) if gate else (path, gate_path)):
        if p.exists() and not force:
            with open(p, encoding="utf-8") as fp:
                return json.load(fp)

    data, protocol, spec, sv_path = _W["data"], _W["protocol"], _W["spec"], _W["sv_path"]
    fc = data.feature_cols
    run_seed = int(protocol["sampling"]["run_seeds"][run_id - 1])
    grid = run_c4.resolve_grid(protocol, spec, REGIME)       # lưới ĐẦY ĐỦ, như bản gốc
    hp_cfg = protocol["hyperparameter_protocol"]["primary_arm"]
    timing = {}
    t0 = time.time()

    chain = run_c4.build_chain_cached(data, run_id, grid, run_seed, REGIME)
    df_train = chain[n]
    y = df_train["label_binary"].to_numpy(np.int64)
    n_rare_train = int(c4.rare_mask(df_train, spec).sum())

    # --- representation toàn tập (như bản gốc) ---
    rep = c4.make_representation(REPR_MODE, select_k=spec.select_k,
                                 n_components=spec.n_qubits)
    rep.fit(df_train, fc)
    X_ang, X_pca = rep.transform(df_train, fc)
    psi_tr = {k: statevectors(X_ang, k, spec.n_qubits, sv_path) for k in ("ZZ", "Z")}
    gram_tr = {"QSVM_ZZ": c4.gram_from_statevectors(psi_tr["ZZ"]),
               "QSVM_Z": c4.gram_from_statevectors(psi_tr["Z"])}
    timing["train_repr_sv"] = time.time() - t0

    # --- giao thức gốc: gọi NGUYÊN tune_all_models ---
    t = time.time()
    hp_orig_raw = run_c4.tune_all_models(
        gram_tr["QSVM_ZZ"], gram_tr["QSVM_Z"], X_pca, y,
        hp_cfg["grids"]["C_svm_and_qsvm"], hp_cfg["grids"]["rf"], hp_cfg["grids"]["xgb"],
        hp_cfg["cv_folds"], CV_RANDOM_STATE, run_seed)
    q_rows_orig = hp_orig_raw["_quantum_tuning"]["rows"]
    hp_orig = {k: v for k, v in hp_orig_raw.items() if not k.startswith("_")}
    timing["tune_original"] = time.time() - t

    # --- giao thức fold ---
    t = time.time()
    fold_res = tune_with_folds(df_train, fc, y, spec, "fold", sv_path, protocol, run_seed)
    hp_fold = fold_res["hp"]
    timing["tune_fold"] = time.time() - t

    gate_info = None
    if gate:
        t = time.time()
        glob_res = tune_with_folds(df_train, fc, y, spec, "global", sv_path, protocol,
                                   run_seed, X_pca_full=X_pca, gram_zz_full=gram_tr["QSVM_ZZ"])
        q_equal = all(a[k] == b[k] for a, b in zip(q_rows_orig, glob_res["rows"]["QSVM_ZZ"])
                      for k in ("C", "mean_score", "std_score", "se_score"))
        gate_info = {"global_tuner_hp_equal": _norm_hp(glob_res["hp"]) == _norm_hp(hp_orig),
                     "global_tuner_quantum_rows_equal": bool(q_equal),
                     "hp_global_tuner": glob_res["hp"]}
        timing["tune_global_gate"] = time.time() - t

    # --- siêu tham số đã lưu trong cache C4 gốc (để đối chiếu, không dùng để chấm) ---
    stored_path = STORED_CACHE / f"{REGIME}_{REPR_MODE}_{ARM}_N{n}_run{run_id}.json"
    hp_stored, stored_f1, stored_n_rare = None, None, None
    if stored_path.exists():
        with open(stored_path, encoding="utf-8") as fp:
            old = json.load(fp)
        hp_stored = old["hyperparameters"]
        stored_n_rare = int(old["n_rare_train"])
        sp = old["splits"].get("full_test") or old["splits"].get("full_kddtest_plus")
        stored_f1 = {m: sp[m]["f1_macro"] for m in MODEL_ORDER}

    # --- mô hình cuối: representation toàn tập, chấm toàn bộ KDDTest+ ---
    t = time.time()
    df_te = data.df_test_full
    X_te_ang, X_te_pca = rep.transform(df_te, fc)
    y_te = df_te["label_binary"].to_numpy(np.int64)
    is_rare = c4.rare_mask(df_te, spec)
    psi_te = {k: statevectors(X_te_ang, k, spec.n_qubits, sv_path) for k in ("ZZ", "Z")}
    timing["test_sv"] = time.time() - t

    t = time.time()
    m_orig = fit_and_score(MODEL_ORDER, hp_orig, gram_tr, psi_tr, X_pca, y, run_seed,
                           psi_te, X_te_pca, y_te, is_rare)
    no_orig, no_fold = _norm_hp(hp_orig), _norm_hp(hp_fold)
    changed = [m for m in MODEL_ORDER if no_orig[m] != no_fold[m]]
    m_fold = {m: m_orig[m] for m in MODEL_ORDER if m not in changed}   # mô hình y hệt
    if changed:
        m_fold.update(fit_and_score(changed, hp_fold, gram_tr, psi_tr, X_pca, y, run_seed,
                                    psi_te, X_te_pca, y_te, is_rare))
    timing["final_fit_eval"] = time.time() - t
    timing["total"] = time.time() - t0

    res = {
        "regime": REGIME, "repr_mode": REPR_MODE, "arm": ARM, "dataset": spec.name,
        "n_train": int(n), "run_id": int(run_id), "run_seed": run_seed,
        "n_rare_train": n_rare_train, "stored_n_rare_train": stored_n_rare,
        "sv_path": sv_path,
        "hp_original_cv": hp_orig, "hp_fold_cv": hp_fold, "hp_stored": hp_stored,
        "hp_changed_models": changed,
        "original_matches_stored": (None if hp_stored is None else
                                    {m: no_orig[m] == _norm_hp(hp_stored)[m]
                                     for m in MODEL_ORDER}),
        "stored_full_test_f1": stored_f1,
        "cv_rows_quantum_original": q_rows_orig,
        "cv_rows_fold": fold_res["rows"],
        "metrics": {"original_cv": m_orig, "fold_cv": m_fold},
        "gate": gate_info,
        "timing_sec": {k: round(v, 2) for k, v in timing.items()},
    }
    cache_dir.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fp:
        json.dump(res, fp, indent=1, ensure_ascii=False, default=float)
    return res


def _task(args):
    n, run_id, gate, force = args
    r = run_cell(n, run_id, gate, force)
    return r


def flatten(results: list[dict]) -> pd.DataFrame:
    rows = []
    for r in results:
        for proto, models in r["metrics"].items():
            for model, met in models.items():
                row = {"protocol": proto, "regime": r["regime"], "repr_mode": r["repr_mode"],
                       "arm": r["arm"], "dataset": r["dataset"], "n_train": r["n_train"],
                       "run_id": r["run_id"], "test_split": "full_test", "model": model,
                       "hp_changed": model in r["hp_changed_models"]}
                row.update(met)
                rows.append(row)
    return pd.DataFrame(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n-grid", nargs="*", type=int,
                    default=[100, 200, 500, 1000, 2000, 5000, 10000])
    ap.add_argument("--run-ids", nargs="+", type=int, default=list(range(1, 11)))
    ap.add_argument("--gate", action="store_true",
                    help="chay them bo do global de kiem tai hien tune_all_models")
    ap.add_argument("--sv-path", default="qiskit", choices=["qiskit", "fast"])
    ap.add_argument("--workers-small", type=int, default=1, help="so tien trinh cho N < 5000")
    ap.add_argument("--workers-big", type=int, default=1, help="so tien trinh cho N >= 5000")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    chk = c4.verify_kernel_equivalence(
        np.random.default_rng(0).uniform(0, np.pi, size=(150, 4)), n_qubits=4)
    assert chk["passed"], f"Kernel không tương đương: {chk}"

    tasks = [(n, r, args.gate, args.force) for n in args.n_grid for r in args.run_ids]
    big = [t for t in tasks if t[0] >= 5000]
    small = [t for t in tasks if t[0] < 5000]
    print(f"{len(tasks)} o (big={len(big)}, small={len(small)}), sv_path={args.sv_path}, "
          f"gate={args.gate}", flush=True)

    results, t0 = [], time.time()
    for group, workers in ((big, args.workers_big), (small, args.workers_small)):
        if not group:
            continue
        with ProcessPoolExecutor(max_workers=workers, initializer=_worker_init,
                                 initargs=(args.sv_path,)) as ex:
            futs = {ex.submit(_task, t): t for t in group}
            for f in as_completed(futs):
                r = f.result()
                results.append(r)
                ms = r["original_matches_stored"]
                n_bad = None if ms is None else sum(not v for v in ms.values())
                print(f"N={r['n_train']:<6} run={r['run_id']:<3} "
                      f"doi_hp={r['hp_changed_models']}  lech_hp_luu={n_bad}  "
                      f"gate={r['gate'] and (r['gate']['global_tuner_hp_equal'], r['gate']['global_tuner_quantum_rows_equal'])}  "
                      f"t={r['timing_sec']}  ({time.time()-t0:.0f}s)", flush=True)

    df = flatten(results)
    name = "foldcv_per_run_gate.csv" if args.gate else "foldcv_per_run.csv"
    if not args.gate and (set(args.n_grid) != {100, 200, 500, 1000, 2000, 5000, 10000}
                          or len(args.run_ids) != 10):
        name = "foldcv_per_run_partial.csv"
    df.to_csv(OUT_DIR / name, index=False)
    print(f"Da ghi {len(df)} dong -> {OUT_DIR / name}")
    if args.gate:
        bad = [r for r in results if not (r["gate"]["global_tuner_hp_equal"]
                                          and r["gate"]["global_tuner_quantum_rows_equal"])]
        if bad:
            print("GATE FAIL: bo do global khong tai hien tune_all_models o",
                  [(r["n_train"], r["run_id"]) for r in bad])
            sys.exit(2)
        print("Cong (a) PASS: bo do global tai hien tuyet doi tune_all_models")
        # Cổng (b): hp của original_cv phải bằng hp đã lưu, trừ XGBoost (trôi nền tảng)
        # và trừ các tập con đã biết không dựng lại được (c4_dedup/gate_report.csv)
        bad_b = []
        for r in results:
            if (r["n_train"], r["run_id"]) in UNREBUILDABLE or r["original_matches_stored"] is None:
                continue
            for m, ok in r["original_matches_stored"].items():
                if not ok:
                    print(f"  hp lech ban luu: N={r['n_train']} run={r['run_id']} {m}: "
                          f"may nay={r['hp_original_cv'][m]} luu={r['hp_stored'][m]}")
                    if m != "XGBoost":
                        bad_b.append((r["n_train"], r["run_id"], m))
        if bad_b:
            print("GATE FAIL (b): hp goc-may-nay lech ban luu o mo hinh khong phai XGB:", bad_b)
            sys.exit(3)
        print("GATE PASS (a)+(b)")


if __name__ == "__main__":
    os.environ.setdefault("PYTHONHASHSEED", "0")
    main()
