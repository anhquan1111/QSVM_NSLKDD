# QSVM-IDS — Nhân lượng tử đáng giá ở chỗ nào?

*[English](README.md)*

Khung thực nghiệm có kiểm soát cho **Quantum Kernel SVM** (ZZ-FeatureMap) áp dụng vào phát
hiện xâm nhập mạng, dưới ràng buộc phần cứng **NISQ**, trên NSL-KDD và UNSW-NB15.

Câu hỏi không phải *"lượng tử có thắng không"* mà ***"thắng ở đâu, và có đáng cái giá mạch
không"*** — câu trả lời trung thực hoá ra là: **phần lớn là không đo được lợi thế nào, trừ
đúng một chỗ.**

```
NSL-KDD (41 đặc trưng) → one-hot (122D) → SelectKBest (K=20) → PCA (n*=4)
  → min–max [0, π] → ZZ-FeatureMap (4 qubit, r=2, full entanglement) → SVC (nhân tính sẵn)
```

---

## Kết quả chính

Trên **109 phép so sánh có kiểm soát** giữa nhân ZZ 4 qubit với một mạch lượng tử không rối
làm đối chứng và năm mô hình cổ điển (SVM tuyến tính, đa thức, RBF, random forest, XGBoost),
mỗi phép ghép cặp qua mười run, kiểm định Wilcoxon và hiệu chỉnh Holm:

| | Số ô |
|---|---|
| Nghiêng về nhân lượng tử | **20** |
| Nghiêng về baseline cổ điển | **21** |
| Không kết luận được | **68** |

**Không có lợi thế tổng quát.** Điều benchmark cho thấy:

1. **Thứ hạng đảo chiều theo lượng dữ liệu huấn luyện.** Trên NSL-KDD, cùng một biểu diễn
   bốn thành phần, nhân lượng tử thua XGBoost khi dưới 2.000 bản ghi huấn luyện và hơn có ý
   nghĩa ở 10.000 (ở 5.000 chỉ với lưới tham số điều chuẩn đặt trước). Đảo chiều này vẫn
   đứng khi bỏ các bản ghi test trùng với tập train, nhưng không xuất hiện trên UNSW-NB15;
   so với XGBoost dùng đủ 122 đặc trưng thì từ 5.000 bản ghi không phát hiện khác biệt có ý
   nghĩa.
2. **Luật chọn bề rộng mạch chuyển giao được, kèm một lưu ý.** Luật theo chi phí cổng, đặt
   trên NSL-KDD và không sửa ngưỡng nào sau đó, chọn sáu qubit trên UNSW-NB15 ở **10/10**
   tập con với dung sai ε ≤ 0,05 (7/10 với ε = 0,1), dù ở đó tám qubit cho điểm cao hơn trên
   các tập con lớn.
3. **Một ranh giới đo được.** Trên NSL-KDD, mạch tám qubit thua mọi baseline, kể cả đối
   chứng, ở **cả 48** phép so sánh. Qua bảy bề rộng mạch, độ trải ngoài đường chéo của ma
   trận Gram ZZ càng thấp thì macro-F₁ càng thấp (*r* = +0,77, khoảng tin cậy 95 %
   [+0,04; +0,96]): đây là tương quan, chưa phải nhân quả. Chuyện này xảy ra dưới mô phỏng
   **chính xác, không nhiễu**, nên không phải hiệu ứng của lỗi phần cứng.

Khi đặc trưng bị nhiễu, nhân lượng tử giảm điểm nhanh hơn mọi baseline. Mọi nhân đều tính
bằng mô phỏng cổ điển; không chạy trên phần cứng lượng tử.

---

## Phần đáng xem về mặt kỹ thuật

**Lớp kiểm chứng mới là phần đáng đọc.** Bảy bộ audit tính lại mọi con số đã công bố từ dữ
liệu thô, và báo lỗi thẳng nếu lệch:

```bash
python runners/audit_c4.py              # 100/100  mọi thống kê công bố
python runners/audit_figures.py         #  36      mọi con số vẽ trên hình
python runners/audit_wording_r3.py      #   0      lỗi cách dùng chữ trong câu văn bài báo
python runners/verify_lemma1.py         #  15/15   khai triển nhân, đối chiếu nhân chính xác
python runners/verify_noise10.py        #  40/40   phép kiểm nhiễu 10 run, kèm ngưỡng Holm

python runners/audit_p2_rebuild.py      # 299/299  mọi con số trong bài thứ hai
python runners/verify_rare_identity.py  # 152/152  đồng nhất thức suy biến, tới 2.2e-16
python runners/check_latex.py           #          cấu trúc .tex, cho máy không cài LaTeX
```

Quyết định thiết kế đáng nói: **`audit_c4.py` không gọi lại hàm thống kê trong
`src/c4_pipeline.py`.** Nó viết lại từ đầu bằng `scipy` rồi so. Dùng chính code đã sinh ra một
con số để kiểm con số đó thì một lỗi chung sẽ lọt qua cả hai lần.

Bộ kiểm này đã **bắt được bốn lỗi thật trong chính code revision** trước khi công bố, trong đó
một lỗi cho ra *n*\* = 5 thay vì 4. Nó cũng bắt được năm khẳng định của một bản nộp trước không
đứng vững khi đo lại; bản thảo hiện tại không còn nêu các khẳng định đó.

**Nhân dạng đóng thay vì mô phỏng từng cổng.** Vì ZZ-FeatureMap chéo hoá trong cơ sở tính toán
sau mỗi lớp Hadamard, trạng thái có dạng đóng và cả ma trận Gram tính được bằng đại số tuyến
tính dày đặc. Cách này khớp với fidelity kernel của Qiskit tới **6 × 10⁻¹⁵**, gần mức chính xác của số
thực máy, và đủ nhanh để việc quét hai bậc độ lớn của *N*,
bảy bề rộng mạch và hai bộ dữ liệu chạy được trên CPU.

**Sai số lấy mẫu hữu hạn và nhiễu dựng từ máy thật được áp riêng như hai điều kiện khảo sát**,
không trộn vào kết quả chính, để sai số lấy mẫu không bao giờ bị nhầm thành hiệu ứng đang đo.

---

## Tự kiểm trong khoảng một phút

```bash
git clone https://github.com/anhquan1111/QSVM_NSLKDD && cd QSVM_NSLKDD
uv sync                      # hoặc: pip install -e .
python runners/audit_c4.py
```

Không cần chạy lại thí nghiệm — bộ kiểm đọc thẳng artifact đã công bố trong `results/`.

> `audit_figures.py` báo **9 mục SKIP** trên bản vừa clone. Đó không phải lỗi: git không lưu
> thời điểm sửa file, nên phép kiểm xuất xứ "hình có mới hơn dữ liệu nguồn không" mất căn cứ
> sau khi clone, và nó báo SKIP thay vì báo sai. 27 phép đối chiếu **số liệu** vẫn chạy đủ.
> Muốn kiểm cả xuất xứ thì chạy `python runners/make_paper1_figures.py` trước.

---

## Cấu trúc repo

```
src/c4_pipeline.py         Lõi: nhân lượng tử, biểu diễn, giao thức lấy mẫu, thống kê
src/reliability.py         Lõi của bài thứ hai (calibration)

runners/                   Mỗi script một việc
  ├── audit_*.py           Tính lại độc lập mọi con số đã công bố
  ├── verify_lemma1.py     Kiểm số cho khai triển nhân
  ├── verify_noise10.py    Kiểm số cho thí nghiệm nhiễu 10 run
  ├── check_latex.py       Kiểm cấu trúc .tex
  ├── run_c4.py            Quét kích thước tập huấn luyện (kết quả chính)
  ├── run_c1_ksens.py      Luật chọn số chiều theo ngân sách đặc trưng
  ├── run_width_sweep.py   Quét bề rộng mạch
  ├── run_gram_concentration.py   Đo độ tập trung ma trận Gram
  ├── run_hardware_kernel.py      Đường chạy trên QPU thật (đã thử --dry-run)
  ├── make_paper1_figures.py      Sinh chín hình của bài
  └── make_qmi_zip.py            Đóng gói bản thảo để tải lên Overleaf

configs/c4_protocol.json   Giao thức đã đóng băng: seed, lưới N, quy tắc lồng nhau
data/    { nslkdd/, unsw/ }   dữ liệu thô + đã tiền xử lý
models/  { nslkdd/, unsw/ }   transformer đã fit (joblib) + ma trận Gram (npy)
results/ { nslkdd/, unsw/ }   artifact JSON/CSV  ← nguồn của mọi con số trong bài

paper/paper1_qmi/          Mã nguồn bản thảo (có README riêng)
paper/paper2/              Bài thứ hai, bản nộp tháng 8-2026
paper/paper2_rebuild/      Bài thứ hai, bản đang được phản biện
scripts/                   Tiện ích đóng gói và dọn dẹp
docs/                      Ghi chú kế hoạch các bài (tiếng Việt)
```

### Đọc kết quả ở đâu

| Kết quả | File |
|---|---|
| Bản đồ chế độ (110 dòng; bài đếm 109, bỏ một ô kiểm tra cơ chế) | `results/nslkdd/regime_map_rows.csv` |
| Quét kích thước tập huấn luyện | `results/nslkdd/c4_revision/c4_pairwise_statistics_natural.csv` |
| Biến thể K=80 / n=8 | `results/nslkdd/c4_revision/variant_K80n8/` |
| Luật chọn số chiều | `results/nslkdd/c1_revision/c1_ksensitivity.json` |
| Độ tập trung Gram | `results/nslkdd/c1_revision/c1_gram_concentration.json` |
| Phép kiểm nhiễu 10 run | `results/nslkdd/c2_revision/c2_noise_validation_10run.csv` |
| Chuyển giao UNSW-NB15 | `results/unsw/c4_revision/` |

### Hình nào KHÔNG được dùng

Chỉ hình trong **`paper/paper1_qmi/figs_revision/`** là của bản hiện tại. Hình nằm trong
`results/*/c3_multirun/`, `results/*/c4_multirun/` hay `data/*/processed_data/` đều do giao
thức **cũ** sinh ra — 5 seed, tune bất đối xứng, chưa có RF/XGBoost — và **mâu thuẫn với
bài**. `runners/audit_figures.py` ghi file nguồn của từng hình.

> **Về dung lượng.** Cache ma trận nhân (`results/*/{c3,c4}_revision/cache/`) **không** nằm
> trong repo — 1,7 GB và sinh lại được. Notebook tự tính lại khi thiếu, và mọi bộ kiểm ở trên
> chạy bình thường mà không cần chúng.

---

## Chạy lại từ đầu

```bash
uv sync
python runners/run_c4.py                # kết quả chính (~vài giờ)
python runners/make_paper1_figures.py
python runners/audit_c4.py              # xác nhận số khớp
```

Môi trường: NumPy 2.4 · SciPy 1.17 · scikit-learn 1.8 · XGBoost 3.3 · Qiskit 2.3 với
qiskit-machine-learning 0.9 · Qiskit Aer 0.17.

---

## Hai bài báo

| | Trọng tâm | Trạng thái |
|---|---|---|
| **Bài 1** | Nhân lượng tử đáng giá ở chế độ nào? | Đã nộp **Quantum Machine Intelligence** (Springer) ngày 10-12-2026 |
| **Bài 2** | Xác suất cảnh báo của QSVM đáng tin tới đâu? | Đang được phản biện tại **Security and Privacy** (Wiley) từ 23-09-2026 |

Bài 2 đo độ tin cậy và calibration, đối chiếu với Random Forest, XGBoost, một MLP và
một SVM-RBF, trên cả hai bộ dữ liệu. Artifact của nó — từng số đo của mọi lần chạy,
mọi script sinh hình và bảng, và bộ audit tính lại từng con số rồi báo lỗi nếu lệch —
được lưu tại <https://doi.org/10.5281/zenodo.22893683>.

Tác giả: Minh Tuan Pham, Phuc Hao Do, Nguyen Nang Hung Van, Quang Anh Nguyen, và
Quan Tran Anh Vo (tác giả liên hệ). Đề tài T2026-02-10TN, Trường Đại học Bách khoa —
Đại học Đà Nẵng.

Code, kết quả và bộ kiểm của Bài 1: <https://github.com/anhquan1111/qmi2026-qsvm-regime-benchmark> (tag v1.1).
