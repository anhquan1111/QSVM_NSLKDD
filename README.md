# QSVM-IDS — Where is a quantum kernel actually worth its cost?

*[Tiếng Việt](README.vi.md)*

A controlled benchmark of **quantum kernel SVMs** (ZZ-FeatureMap) for network intrusion
detection under **NISQ** hardware constraints, on NSL-KDD and UNSW-NB15.

The question is not *"does quantum win?"* but ***"where does it win, and is that worth the
circuit budget?"*** — and the honest answer turned out to be: **mostly nowhere we can
detect, with one measurable exception.**

```
NSL-KDD (41 features) → one-hot (122D) → SelectKBest (K=20) → PCA (n*=4)
  → min–max [0, π] → ZZ-FeatureMap (4 qubits, r=2, full entanglement) → SVC (precomputed Gram)
```

---

## Headline result

Across **109 controlled comparisons** of the four-qubit ZZ kernel against an entanglement-free
quantum control and five classical learners (linear, polynomial and RBF SVMs, random forest,
XGBoost), each paired over ten runs with Wilcoxon tests and Holm correction:

| | Count |
|---|---|
| Favour the quantum kernel | **20** |
| Favour a classical baseline | **21** |
| Inconclusive | **68** |

There is **no general advantage**. What the benchmark does show:

1. **An ordering that reverses with training size.** On NSL-KDD, on a shared four-component
   embedding, the quantum kernel is behind XGBoost below 2,000 training records and
   significantly ahead at 10,000 (at 5,000 only on the pre-set regularisation grid). The
   reversal survives removal of test records that duplicate training records, but it does not
   appear on UNSW-NB15, and against XGBoost trained on all 122 features no significant
   difference was detected from 5,000 records.
2. **A width rule that transfers, with a caveat.** A gate-cost rule for circuit width, set on
   NSL-KDD with no threshold changed afterwards, selects six qubits on UNSW-NB15 in **10/10**
   subsets at tolerance ε ≤ 0.05 (7/10 at ε = 0.1), although eight qubits score higher there
   on large subsets.
3. **A measured boundary.** On NSL-KDD an eight-qubit circuit is behind every baseline, the
   control included, in **all 48** comparisons. Across seven widths, lower off-diagonal
   dispersion of the ZZ Gram matrix goes with lower macro-F₁ (*r* = +0.77, 95 % CI
   [+0.04, +0.96]): an association, not a demonstrated cause. This happens under **exact,
   noiseless** simulation, so it is not a hardware-error effect.

Under feature perturbation the quantum kernel degrades faster than every baseline. All
kernels were computed by classical simulation; no quantum hardware was used.

---

## What is engineering-notable here

**The verification layer is the part worth reading.** Seven audit scripts recompute every
published number from the raw artifacts and fail loudly on any mismatch:

```bash
python runners/audit_c4.py              # 100/100  every published statistic
python runners/audit_figures.py         #  36      every number plotted on a figure
python runners/audit_wording_r3.py      #   0      wording violations in the manuscript text
python runners/verify_lemma1.py         #  15/15   the kernel expansion, against the exact kernel
python runners/verify_noise10.py        #  40/40   the ten-run noise check, incl. Holm thresholds

python runners/audit_p2_rebuild.py      # 299/299  every number in the companion paper
python runners/verify_rare_identity.py  # 152/152  the rare-subset degeneracy, to 2.2e-16
python runners/check_latex.py           #          .tex structure, for machines without LaTeX
```

Design decision that matters: **`audit_c4.py` does not call the statistics functions in
`src/c4_pipeline.py`.** It reimplements them from `scipy` and compares. Using the code that
produced a number to check that number lets a shared bug through both times.

These audits **found four real bugs in our own revision code before publication**, one of
which had reported *n*\* = 5 instead of 4. They also caught five claims of an earlier
submitted version that did not survive re-measurement; the current manuscript no longer makes
them.

**A closed-form kernel instead of gate-by-gate simulation.** Because the ZZ-FeatureMap is
diagonal in the computational basis after each Hadamard layer, the statevector has a closed
form and the whole Gram matrix follows from dense linear algebra. It agrees with the Qiskit
fidelity kernel to within **6 × 10⁻¹⁵**, near machine precision, and it is fast enough to
make a sweep over two orders of magnitude in *N*, seven circuit widths and
two datasets practical on a CPU.

**Finite-shot error and backend-derived noise are applied as separate conditions**, never
folded into the main results, so sampling error can never be mistaken for the effect under
study.

---

## Verify it yourself in about a minute

```bash
git clone https://github.com/anhquan1111/QSVM_NSLKDD && cd QSVM_NSLKDD
uv sync                      # or: pip install -e .
python runners/audit_c4.py
```

No experiment re-run is needed — the audits read the released artifacts in `results/`.

> `audit_figures.py` reports **9 SKIP** on a fresh clone. That is not a failure: git does not
> preserve file modification times, so the "is this figure newer than its inputs?" provenance
> check loses its basis after cloning and reports SKIP rather than a false result. The 27
> checks that re-derive the plotted **numbers** still run in full. Run
> `python runners/make_paper1_figures.py` first if you want provenance covered too.

---

## Repository layout

```
src/c4_pipeline.py         Core: quantum kernel, representation, sampling protocol, statistics
src/reliability.py         Core for the companion paper (calibration)

runners/                   One script, one job
  ├── audit_*.py           Independent re-derivation of every published number
  ├── verify_lemma1.py     Numerical check of the kernel expansion
  ├── verify_noise10.py    Numerical check of the ten-run noise experiment
  ├── check_latex.py       .tex structure checker
  ├── run_c4.py            Training-set-size sweep (the main result)
  ├── run_c1_ksens.py      Dimension-selection rule across feature budgets
  ├── run_width_sweep.py   Circuit-width sweep
  ├── run_gram_concentration.py   Gram-matrix concentration measurement
  ├── run_hardware_kernel.py      Real-QPU execution path (dry-run verified)
  ├── make_paper1_figures.py      Generates the nine manuscript figures
  └── make_qmi_zip.py            Packages the manuscript for Overleaf

configs/c4_protocol.json   Frozen protocol: seeds, N grid, nesting rule
data/    { nslkdd/, unsw/ }   raw + preprocessed
models/  { nslkdd/, unsw/ }   fitted transformers (joblib) + Gram matrices (npy)
results/ { nslkdd/, unsw/ }   JSON/CSV artifacts  ← the source of every number in the paper

paper/paper1_qmi/          Manuscript source (own README)
paper/paper2/              Companion paper, the version submitted in August 2026
paper/paper2_rebuild/      Companion paper, the version now under review
scripts/                   Packaging and housekeeping utilities
docs/                      Planning notes for the papers (in Vietnamese)
```

### Where each result lives

| Result | File |
|---|---|
| Regime map (110 rows; the paper counts 109, leaving out one mechanism check) | `results/nslkdd/regime_map_rows.csv` |
| Training-set-size sweep | `results/nslkdd/c4_revision/c4_pairwise_statistics_natural.csv` |
| K=80 / n=8 variant | `results/nslkdd/c4_revision/variant_K80n8/` |
| Dimension-selection rule | `results/nslkdd/c1_revision/c1_ksensitivity.json` |
| Gram-matrix concentration | `results/nslkdd/c1_revision/c1_gram_concentration.json` |
| Ten-run noise check | `results/nslkdd/c2_revision/c2_noise_validation_10run.csv` |
| UNSW-NB15 transfer | `results/unsw/c4_revision/` |

### Figures

Only the figures in **`paper/paper1_qmi/figs_revision/`** belong to the current version. Anything
under `results/*/c3_multirun/`, `results/*/c4_multirun/` or `data/*/processed_data/` was
produced by the **earlier** protocol — five seeds, asymmetric tuning, no tree ensembles — and
contradicts the manuscript. `runners/audit_figures.py` lists the source files of each figure.

> **On repository size.** Kernel-matrix caches (`results/*/{c3,c4}_revision/cache/`) are
> **not** tracked — 1.7 GB and regenerable. Notebooks recompute them on demand, and every
> audit above runs without them.

---

## Reproducing from scratch

```bash
uv sync
python runners/run_c4.py                # main result (a few hours)
python runners/make_paper1_figures.py
python runners/audit_c4.py              # confirm the numbers match
```

Environment: NumPy 2.4 · SciPy 1.17 · scikit-learn 1.8 · XGBoost 3.3 · Qiskit 2.3 with
qiskit-machine-learning 0.9 · Qiskit Aer 0.17.

---

## Papers

| | Focus | Status |
|---|---|---|
| **Paper 1** | Where is a quantum kernel worth its cost? | Submitted to **Quantum Machine Intelligence** (Springer) on 10-12-2026 |
| **Paper 2** | How far can a quantum kernel's alert probabilities be trusted? | Under review at **Security and Privacy** (Wiley) since 23-09-2026 |

Paper 2 is a calibration and reliability benchmark against Random Forest, XGBoost, an MLP
and an SVM-RBF baseline, on both corpora. Its artifacts — every stored per-run
measurement, every figure and table script, and an audit script that recomputes each
reported number and fails on any mismatch — are archived at
<https://doi.org/10.5281/zenodo.22893683>.

Authors: Minh Tuan Pham, Phuc Hao Do, Nguyen Nang Hung Van, Quang Anh Nguyen, and
Quan Tran Anh Vo (corresponding author). Supported by The University of Danang — University
of Science and Technology, project T2026-02-10TN.

Paper 1 code, results and audits: <https://github.com/anhquan1111/qmi2026-qsvm-regime-benchmark> (tag v1.1).
