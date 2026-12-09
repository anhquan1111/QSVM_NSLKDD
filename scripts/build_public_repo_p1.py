"""Dung repo CONG KHAI rieng cho Paper 1 ban nop Quantum Machine Intelligence.

    python scripts/build_public_repo_p1.py [thu_muc_dich]

Muc sec:repro va "Code availability" cua bai tro toi repo nay
(anhquan1111/qmi2026-qsvm-regime-benchmark). Khong dung repo lam viec
QSVM_NSLKDD (chua ca hai bai khac, lich su con hop dong co PII), cung khong
dung repo haodpsut (tai khoan nguoi khac, chot 09-12-2026).

Script chep ra cay toi thieu du chay lai moi so, hinh, bang trong bai, theo
khuon scripts/build_public_repo_p3.py:
  - ma: config, protocol, src/c4_pipeline.py, cac runner sinh ket qua, hinh,
    bang va 4 bo kiem ma bai neu ten (audit_c4, audit_figures, verify_lemma1,
    verify_noise10);
  - ket qua: chi file DANG NAM TRONG GIT (git ls-files) cua cac thu muc bai
    dung, bo cache, hinh phu, du doan tung ban ghi (sinh lai duoc tu notebook);
  - du lieu: ban Cleaned da tien xu ly; tap train NSL-KDD 74 MB nen gzip
    (read_table trong c4_pipeline tu doc ban .gz);
  - KHONG chep nguon LaTeX cua bai (main.tex, sections/): bai dang cho phan
    bien, dang len la thanh preprint. Chi chep hinh va bang do script sinh.
Roi quet ca cay tim chuoi rieng tu. Con mot chuoi la DUNG.
Thu muc .git cua dich (neu co) duoc giu nguyen.
"""
from __future__ import annotations

import gzip
import io
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO_NAME = "qmi2026-qsvm-regime-benchmark"
REPO_URL = f"https://github.com/anhquan1111/{REPO_NAME}"

# Chuoi khong duoc xuat hien trong cay (so khong phan biet hoa thuong).
FORBIDDEN = [
    "votrananhquan", "anh1303052005", "nguyenvan@dut", "pmtuan@", "do.hf@",
    "gmail.com", "/home/quan", "C:\\Users", "C:/Users", "D:/Documents",
    "D:\\\\Documents", "QSVM_NSLKDD", "4open.science", "haodpsut",
]

# Gioi han mot file: GitHub canh bao tu 50 MB.
MAX_FILE_BYTES = 50 * 1024 * 1024
# Notebook lon hon muc nay thi khong chep (quyet dinh 09-12).
MAX_NOTEBOOK_BYTES = 2 * 1024 * 1024

# File chep nguyen (nguon == dich).
FILES = [
    "config.py",
    "configs/c4_protocol.json",
    "src/__init__.py",
    "src/c4_pipeline.py",
    # sinh ket qua
    "runners/run_c4.py",
    "runners/run_c1_ksens.py",
    "runners/run_ksweep.py",
    "runners/run_width_sweep.py",
    "runners/run_gram_concentration.py",
    "runners/run_dedup_sensitivity.py",
    "runners/run_cgrid_extension.py",
    "runners/run_rbf_gamma.py",
    "runners/run_ref_arm_fullfeat.py",
    "runners/run_foldcv_sensitivity.py",
    # phan tich
    "runners/analyze_c4.py",
    "runners/analyze_cgrid_extension.py",
    "runners/analyze_dedup_sensitivity.py",
    "runners/analyze_foldcv_sensitivity.py",
    "runners/analyze_novel_attacks.py",
    "runners/analyze_rbf_gamma.py",
    "runners/analyze_unsw_width.py",
    "runners/pairwise_all_arms.py",
    "runners/regime_map_multiplicity.py",
    # hinh, bang
    "runners/make_paper1_figures.py",
    "runners/make_qmi_tables.py",
    "runners/make_ref_arm_table.py",
    # bon bo kiem bai neu ten (sec:repro)
    "runners/audit_c4.py",
    "runners/audit_figures.py",
    "runners/verify_lemma1.py",
    "runners/verify_noise10.py",
    # notebook sinh c1/c2/c3 (C4 chi doc lai) + tien xu ly
    "notebooks/nslkdd/C1_revision.ipynb",
    "notebooks/nslkdd/C2_revision.ipynb",
    "notebooks/nslkdd/C3_revision.ipynb",
    "notebooks/nslkdd/C4_revision.ipynb",
    "notebooks/nslkdd/preprocess.ipynb",
    "notebooks/unsw/preprocess.ipynb",
    # du lieu da tien xu ly (tap train NSL-KDD nen rieng, xem GZIP)
    "data/nslkdd/processed_data/NSL_KDD_Test_Cleaned.csv",
    "data/nslkdd/processed_data/NSL_KDD_Test21_Cleaned.csv",
    "data/nslkdd/processed_data/NSL_KDD_Test_Sample300.csv",
    "data/nslkdd/processed_data/c2_tuning/train_tuning_2000.csv",
    "data/unsw/processed_data/UNSW_Train_Cleaned.parquet",
    "data/unsw/processed_data/UNSW_Test_Cleaned.parquet",
    # bien doi C1 da fit (nhanh matched / frozen-C1)
    "models/nslkdd/feature_selector_k20.joblib",
    "models/nslkdd/pca_4components.joblib",
    "models/nslkdd/scaler_minmax_pi.joblib",
    "results/nslkdd/regime_map_rows.csv",
    "results/nslkdd/regime_map_multiplicity.csv",
]

GZIP = ["data/nslkdd/processed_data/NSL_KDD_Train_Cleaned.csv"]

# (tien to trong git, regex LOAI TRU). Chi lay file git dang theo doi.
TRACKED = [
    ("data/nslkdd/processed_data/c1_", r"\.png$"),
    # 10 tap train goc (anchor) ma c4_pipeline doc cho gate cua audit_c4
    ("data/nslkdd/processed_data/multi_run/", None),
    ("results/nslkdd/c1_revision/", None),
    ("results/nslkdd/c2_revision/", r"/figures/"),
    ("results/nslkdd/c3_revision/", r"/eval_subsets/|/figures/|_predictions\.csv$"),
    ("results/nslkdd/c4_revision/", None),
    ("results/nslkdd/c4_dedup/", r"\.gitignore$"),
    ("results/nslkdd/c4_cgrid/", None),
    ("results/nslkdd/c4_rbf_gamma/", None),
    ("results/nslkdd/c4_foldcv/", None),
    ("results/unsw/c4_revision/", None),
    ("results/unsw/c4_dedup/", r"\.gitignore$"),
    ("results/unsw/c4_rbf_gamma/", None),
    ("paper/paper1_qmi/figs_revision/", None),
    ("paper/paper1_qmi/tables/", None),
]

# Mot dong output cu cua notebook in duong dan may (D:\QSVM_NSLKDD).
NOTEBOOK_SCRUB = [(r"goc repo: D:\\\\QSVM_NSLKDD", "goc repo: <repo>")]

REQUIREMENTS = """\
# Pipeline, runners, audits (Python 3.12)
numpy==2.4.3
pandas==2.3.3
scikit-learn==1.8.0
scipy==1.17.1
matplotlib==3.10.8
pyarrow==25.0.1
joblib==1.5.3
psutil==7.2.2
xgboost==3.3.0
qiskit==2.3.0
qiskit-machine-learning==0.9.0
qiskit-aer==0.17.2
# Notebooks only
seaborn==0.13.2
qiskit-ibm-runtime==0.49.0
ipython==9.16.1
"""

# Thu tu tac gia theo paper/paper1_qmi/main.tex.
AUTHORS = ("Nang Hung Van Nguyen, Quan Tran Anh Vo, Phuc Hao Do, "
           "Quang Anh Nguyen, Minh Tuan Pham")

LICENSE = f"""\
MIT License

Copyright (c) 2026 {AUTHORS}

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""

README = rf"""# Regime-dependent performance of a four-qubit quantum kernel SVM

Code, protocol files, per-run results and audit scripts for the manuscript

> {AUTHORS}.
> *Regime-dependent performance of a four-qubit quantum kernel support vector
> machine for network intrusion detection: an empirical benchmark on NSL-KDD
> and UNSW-NB15.* Submitted to Quantum Machine Intelligence.

Every figure, table and number in the manuscript is computed from the files
in this repository. The quantum kernel is simulated exactly (statevector);
no quantum hardware and no GPU is needed.

## Contents

```
config.py, configs/   paths and the frozen protocol (seeds, N grid, nesting rule)
src/c4_pipeline.py    quantum kernel, representation, sampling protocol, statistics
runners/              experiments, analyses, figure and table scripts, audits
notebooks/            the notebooks that produced the C1-C3 results, and preprocessing
results/              per-run results behind every reported number
data/                 preprocessed NSL-KDD and UNSW-NB15 records
models/               fitted feature selector, PCA and angle scaler (C1)
paper/paper1_qmi/     the figures and generated tables as they appear in the manuscript
```

## Reproducing the figures and tables

```bash
pip install -r requirements.txt

python runners/make_paper1_figures.py   # Figures 4-12
python runners/make_ref_arm_table.py    # reference-arm number macros
python runners/make_qmi_tables.py       # the generated LaTeX tables
```

Tested with Python 3.12 and the versions pinned in `requirements.txt`.

## The audits

Four scripts check the reported numbers against the per-run records:

```bash
python runners/audit_c4.py        # 100 statistics, recomputed independently of the pipeline
python runners/audit_figures.py   # the 36 plotted quantities
python runners/verify_lemma1.py   # the kernel expansion of Lemma 1 against the exact kernel (15 checks)
python runners/verify_noise10.py  # the ten-run noise check (40 checks)
```

`audit_figures.py` also checks that every figure file is newer than its
script and data. Right after a `git clone` the file times are those of the
checkout, so it reports these checks as SKIP rather than PASS or FAIL.

## Re-running the experiments

The sweeps (`runners/run_*.py`) recompute quantum Gram matrices and take
hours on a CPU. Each run checks that the fast statevector kernel agrees with
the Qiskit fidelity kernel to 1e-9 on 150 random inputs before it measures
anything. Kernel caches are not included; they are rebuilt on first run.

The training split of NSL-KDD is stored compressed
(`data/nslkdd/processed_data/NSL_KDD_Train_Cleaned.csv.gz`); the pipeline
reads it directly. The notebooks open the plain CSV, so run
`gunzip -k data/nslkdd/processed_data/NSL_KDD_Train_Cleaned.csv.gz` first.
Per-record prediction files of the C3 shift experiments are not included;
`notebooks/nslkdd/C3_revision.ipynb` regenerates them.

## Data

Both datasets are public. This repository redistributes only preprocessed
records (cleaned and one-hot encoded) derived from them.

**NSL-KDD**, Canadian Institute for Cybersecurity, University of New
Brunswick (<https://www.unb.ca/cic/datasets/nsl.html>). The dataset page
allows redistribution in any form, provided that any use or redistribution
cites the dataset and the paper:

> M. Tavallaee, E. Bagheri, W. Lu, and A. A. Ghorbani, "A detailed analysis
> of the KDD CUP 99 data set," in *Proc. IEEE Symposium on Computational
> Intelligence for Security and Defense Applications (CISDA)*, 2009.

**UNSW-NB15**, N. Moustafa and J. Slay, UNSW Canberra
(<https://research.unsw.edu.au/projects/unsw-nb15-dataset>). Free use is
granted for academic research; commercial use must be agreed with the
authors, who hold the copyright. The dataset page asks users to cite five
papers listed there, the first of which is:

> N. Moustafa and J. Slay, "UNSW-NB15: a comprehensive data set for network
> intrusion detection systems (UNSW-NB15 network data set)," in *Military
> Communications and Information Systems Conference (MilCIS)*, IEEE, 2015.

## Notes

Comments inside the scripts and notebooks are partly in Vietnamese. The code
(names, functions, outputs) is in English.

## License

Code: MIT (see `LICENSE`). NSL-KDD and UNSW-NB15 remain under their original
terms, given above.
"""


def git_tracked(prefix: str) -> list[str]:
    """Danh sach file git dang theo doi duoi mot tien to."""
    out = subprocess.run(["git", "ls-files", "--", prefix + "*"], cwd=ROOT,
                         capture_output=True, text=True, check=True).stdout
    return [line for line in out.splitlines() if line.startswith(prefix)]


def gzip_copy(src: Path, dst: Path) -> None:
    """Nen gzip co dinh (mtime=0, khong ghi ten file) de lan dung sau giong het."""
    with io.open(src, "rb") as fin, io.open(dst, "wb") as raw, \
            gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0,
                          compresslevel=9) as fout:
        shutil.copyfileobj(fin, fout)


def main() -> int:
    dest = Path(sys.argv[1]) if len(sys.argv) > 1 else (
        ROOT / "paper/paper1_qmi/build" / REPO_NAME)
    dest.mkdir(parents=True, exist_ok=True)
    for child in dest.iterdir():
        if child.name == ".git":
            continue
        shutil.rmtree(child) if child.is_dir() else child.unlink()

    plan: list[str] = list(FILES)
    for prefix, exclude in TRACKED:
        found = git_tracked(prefix)
        if not found:
            print(f"  THIEU (git khong co file nao) {prefix}")
            return 1
        plan += [f for f in found if not (exclude and re.search(exclude, f))]

    n_files = 0
    for rel in plan:
        src, dst = ROOT / rel, dest / rel
        if not src.is_file():
            print(f"  THIEU {rel}")
            return 1
        if rel.endswith(".ipynb") and src.stat().st_size > MAX_NOTEBOOK_BYTES:
            print(f"  BO notebook > 2 MB: {rel}")
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        n_files += 1

    for rel in GZIP:
        dst = dest / (rel + ".gz")
        dst.parent.mkdir(parents=True, exist_ok=True)
        gzip_copy(ROOT / rel, dst)
        shutil.copystat(ROOT / rel, dst)
        n_files += 1

    for nb in dest.rglob("*.ipynb"):
        s = io.open(nb, encoding="utf-8").read()
        for pat, rep in NOTEBOOK_SCRUB:
            s = re.sub(pat, rep, s)
        io.open(nb, "w", encoding="utf-8").write(s)

    for name, text in (("requirements.txt", REQUIREMENTS), ("README.md", README),
                       ("LICENSE", LICENSE),
                       (".gitattributes", "* -text\n"),
                       (".gitignore", "__pycache__/\n*.pyc\n.venv/\n"
                        "models/*/qsvm_cache/\nresults/*/*/cache/*.npy\n")):
        io.open(dest / name, "w", encoding="utf-8").write(text)
        n_files += 1

    # ---- CONG RIENG TU + CO FILE -------------------------------------------
    bad, big, total = [], [], 0
    for p in sorted(dest.rglob("*")):
        if not p.is_file() or ".git" in p.relative_to(dest).parts:
            continue
        size = p.stat().st_size
        total += size
        if size > MAX_FILE_BYTES:
            big.append((p.relative_to(dest).as_posix(), size))
        try:
            text = io.open(p, encoding="utf-8", errors="strict").read()
        except (UnicodeDecodeError, OSError):
            continue          # nhi phan: .parquet, .gz, .pdf, .png, .joblib
        for needle in FORBIDDEN:
            if needle.lower() in text.lower():
                bad.append((p.relative_to(dest).as_posix(), needle))

    print(f"  chep {n_files} file, tong {total / 1e6:.1f} MB")
    if big:
        print(f"\n  DUNG -- {len(big)} file vuot 50 MB:")
        for rel, size in big:
            print(f"    {rel}: {size / 1e6:.1f} MB")
        return 1
    if bad:
        print(f"\n  DUNG -- con {len(bad)} chuoi rieng tu:")
        for rel, needle in bad[:40]:
            print(f"    {rel}: {needle!r}")
        return 1
    print(f"  cong rieng tu: sach ({len(FORBIDDEN)} chuoi, 0 lan khop)")
    print(f"  -> {dest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
