# AGENTS.md

Hướng dẫn cho AI agent (Claude Code / v.v.) khi làm việc trong repo này.
**Các chỉ dẫn ở đây GHI ĐÈ hành vi mặc định và phải được tuân thủ.**

## Tổng quan dự án

**QSVM-IDS NISQ** — Khung khoa học áp dụng **Quantum Support Vector Machine (QSVM)** với
**ZZFeatureMap** cho phát hiện xâm nhập mạng, dưới ràng buộc phần cứng NISQ (4 qubit).
Mục tiêu không chỉ benchmark mà là **giải thích khi nào / vì sao** quantum kernel có lợi,
và **liệu dự đoán có đáng tin** khi triển khai.

Pipeline chung:
`NSL-KDD (41 ft) → One-Hot (122D) → SelectKBest (20D) → PCA (4D) → MinMax[0,π] → QSVM (ZZFeatureMap 4-qubit, reps=2, full)`

### Ba bài báo (xem chi tiết trong `docs/`)
| | Trọng tâm | Trạng thái | Doc |
|---|---|---|---|
| **Paper 1** | Hiệu năng theo regime (khi nào QSVM thắng SVM cổ điển) | IEEE TETC **từ chối 11-11-2026** (không nộp lại TETC). **Đã nộp Quantum Machine Intelligence (Springer) 10-12-2026**, đang Technical Check (mã bài chờ email). Thứ tự tác giả mới: Van, Quan (liên hệ), Phúc Hảo, Quang Anh, Tuấn. Bản `paper/paper1_qmi/`, kho code công khai `anhquan1111/qmi2026-qsvm-regime-benchmark` tag v1.1. Bản TETC cũ đã gỡ 09-12, sao lưu ở Google Drive `SaoLuu/QSVM_NSLKDD_paper1_TETC` | [docs/PAPER1_KE_HOACH_QMI.md](docs/PAPER1_KE_HOACH_QMI.md) |
| **Paper 2** | Độ tin cậy / calibration (vs RF, XGBoost) | IJNM desk-reject 05-09-2026; **nộp Security and Privacy (Wiley) 23-09-2026, đang chờ phản biện**. Bản nộp: `paper/paper2_rebuild/` (`paper/paper2/` là bản IJNM cũ) | [docs/PAPER2_overview.md](docs/PAPER2_overview.md) |
| **Paper 3** | Bẫy chọn siêu tham số (tuning trap) trên UNSW-NB15 | **XONG**: được nhận EAI AICON 2026, camera-ready nộp 27-11, trình bày 5-12-2026. Không sửa nữa | `paper/paper3_aicon/` (chỉ trên máy, gitignore) |

## Cấu trúc thư mục (tổ chức theo dataset)
```
data/     { nslkdd/, unsw/ }   # raw + processed_data  (raw NSL-KDD bị gitignore, auto-download)
models/   { nslkdd/, unsw/ }   # artifact: *.pkl, *.joblib, qsvm_cache/ (cache gitignore)
results/  { nslkdd/, unsw/ }   # metric JSON/CSV + thư mục con c3_multirun/c4_multirun/c4_paper2
paper/paper1_qmi/figs_revision/ # hình bản QMI (bản TETC paper/paper1/ gỡ 09-12-2026, bản sao ở Google Drive SaoLuu/QSVM_NSLKDD_paper1_TETC)
notebooks/{ nslkdd/, unsw/ }   # C1–C3_revision (Paper 1), tiền xử lý; c4–c6 cũ tháng 5
src/                           # c4_pipeline.py (pipeline + thống kê của Paper 1, nguồn mọi số trong bài) + reliability.py (Paper 2)
runners/                       # run_*/analyze_* thí nghiệm, make_* hình/bảng/zip, audit_*/verify_* kiểm số
                               # (Paper 1: *c4*, *qmi*, make_paper1_figures; Paper 2: *p2_*, *reliability*; Paper 3: *paper3*)
scripts/                       # build_public_repo_p1/p3 (dựng kho công khai), gói nộp Paper 2, tiện ích notebook
docs/                          # PAPER1_KE_HOACH_QMI, PAPER1_GD1_KET_QUA, PAPER1_CHON_TAP_CHI, PAPER2_overview
paper/    { paper1_qmi/, paper2/, paper2_rebuild/ } # LaTeX (paper2_rebuild = bản nộp Security and Privacy)
config.py                      # ĐƯỜNG DẪN TRUNG TÂM — xem bên dưới
```

### `config.py` là nguồn path chuẩn
Đọc path qua config, đừng hardcode. Biến chính:
`NSLKDD_RAW_DIR`, `NSLKDD_PROCESSED_DIR`, `UNSW_RAW_DIR`, `UNSW_PROCESSED_DIR`,
`NSLKDD_MODELS_DIR`, `UNSW_MODELS_DIR`, `NSLKDD_RESULTS_DIR`, `UNSW_RESULTS_DIR`,
`NSLKDD_REPORTS_DIR`, `UNSW_REPORTS_DIR`, `QSVM_CACHE_DIR`, `TRAIN/TEST_DATA_PATHS`.
`DATA_RAW_DIR`/`DATA_PROCESSED_DIR` là alias tương thích ngược (trỏ NSL-KDD).

## Môi trường & chạy (uv)
Dự án dùng **uv** (Astral). Nguồn phụ thuộc: `pyproject.toml` + `uv.lock`.
```bash
uv sync                    # tạo .venv + cài đúng theo uv.lock
uv run python ...          # chạy trong env (không cần activate)
uv run jupyter notebook    # mở notebook
# hoặc activate: source .venv/Scripts/activate  (Windows)
```
Thêm gói: `uv add <pkg>` (tự cập nhật pyproject + lock). Cần `requirements.txt` cho pip? Sinh lại bằng `uv export --format requirements-txt > requirements.txt`.
- **Notebook** là executable chính (`notebooks/nslkdd/`, `notebooks/unsw/`) — tự chứa, sinh hình + JSON.
- **Runners** (Paper 2): `python runners/run_reliability_verify.py` (rồi recompute/temporal/figures).
- **Kernel matrix rất chậm** (hàng giờ CPU) — LUÔN kiểm `models/*/qsvm_cache/` trước khi tính lại.
- Dữ liệu thô NSL-KDD auto-download qua `gdown` khi chạy notebook (nếu đã cài gdown).

## Ràng buộc thiết kế (bất di bất dịch)
- **Zero-leakage:** mọi transformer (OHE, SelectKBest, PCA, MinMax) `fit()` CHỈ trên train, rồi `transform()` test.
- **Phần cứng:** cố định 4 feature = 4 qubit.
- **ZZFeatureMap:** `reps=2`, `entanglement='full'`.
- **Thống kê:** 5-fold stratified CV; báo cáo mean ± std; McNemar cho so sánh classifier; Cohen's d cho effect size. Tránh overclaim.

## Quy tắc ngôn ngữ & code
- **Logic code** (biến, hàm, class): **tiếng Anh**, chuẩn PEP 8.
- **Comment & docstring** trong `.py`: **tiếng Việt**.
- **Markdown cell / giải thích trong `.ipynb`**: **tiếng Việt**.
- **Mã hóa file I/O:** MỌI thao tác `open()` PHẢI có `encoding='utf-8'` (Windows mặc định cp1252 gây lỗi Unicode với tiếng Việt). Không bao giờ `open(file)` thiếu utf-8.

## Quy tắc git
- **Không thêm dòng `Co-Authored-By: Claude ...` vào commit message**, và không thêm dòng
  `Generated with Claude Code` vào mô tả pull request. Repo này **PUBLIC** và gắn với các
  bài báo; GitHub đọc trailer đó rồi hiện avatar đồng tác giả trên trang commit.
  Chốt 16-09-2026 sau khi phát hiện 52/161 commit đã mang dòng này.
- 52 commit cũ vẫn còn dòng đó. Gỡ được bằng `scripts/viet_lai_lich_su.sh`, nhưng lệnh
  đó viết lại toàn bộ commit hash nên phải cân nhắc — hiện **chưa chạy**.

## Lưu ý còn tồn (residual)
- Notebook `c5`/`c6` khi chạy lại ghi JSON kết quả vào `data/nslkdd/processed_data` thay vì `results/nslkdd` (dùng chung `DATA_DIR`) — cần tách `RESULTS_DIR` khi review.
- File cá nhân (ảnh tác giả, hợp đồng có PII) đã chuyển ra `D:/Documents/Project/NCKH_Document/`, ngoài repo. Repo là **PUBLIC**. Hợp đồng `DeTai10.pdf` **vẫn còn trong lịch sử git** — chưa gỡ.
