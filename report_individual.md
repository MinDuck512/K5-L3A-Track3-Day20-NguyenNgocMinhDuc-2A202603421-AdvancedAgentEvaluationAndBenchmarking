# Báo cáo C-M1 — Nguyễn Ngọc Minh Đức

MSSV: **2A202603421** · Lớp: **L3A**.
Tôi sử dụng AI hỗ trợ thực hiện bài lab. Các model, chi phí và thời gian trong bài đều được mô phỏng offline.

## 1. Kiểm tra trước khi chạy

Tôi dùng Python 3.14.7 và đúng thư viện trong `requirements.lock`. Benchmark pin, harness pin và checksum đều hợp lệ. Pilot chạy đủ 3 task, không lỗi môi trường. Chuỗi lỗi simulator dài nhất là 12 phút nên tôi tiếp tục dùng retail, không chuyển sang BFCL.

## 2. Audit 60 trajectory

Tôi phân loại theo thứ tự: Env-Flake → Simulator-Drift → Ambiguous-Instruction → Checker-Bug → Valid.

| Nhãn | Số lượng |
|---|---:|
| Valid | 38 |
| Ambiguous-Instruction | 6 |
| Checker-Bug | 7 |
| Simulator-Drift | 5 |
| Env-Flake | 4 |

Tôi đối chiếu 6 ca với peer audit, được Cohen’s kappa **0,3571** trước phân xử. Khi bất đồng, nhãn mơ hồ được ưu tiên; các trường hợp khác giữ nhãn có bằng chứng ban đầu. Tôi loại 5 task: `retail_000`, `retail_006`, `retail_007`, `retail_011`, `retail_031`, còn **45 task sạch**. Chi tiết nằm trong `reports/audit_adjudication.csv` và `reports/audit_exclusions.json`.

> TEAM NOTE — Hai ca tiêu biểu

**Checker-Bug — `traj_018`:** Tôi thấy agent hoàn tiền về `credit_card_9667041`, trong khi phương thức gốc của đơn là `credit_card_7598076`. Message 13 ghi `"return_payment_method_id": "credit_card_9667041"`. Việc này vi phạm R3. Checker cũ chỉ so trạng thái `return requested` nên chấm PASS sai; strict replay chấm FAIL. Tôi chọn **Patch Checker** và giữ task vì golden answer đúng.

**Simulator-Drift — `traj_009`:** Message 6 của assistant là “Thanks, I've verified your identity. Let me look into your request.”, nhưng user đã dừng ở message 7: “Actually, never mind. ###STOP###”. Tôi thấy agent chưa đổi địa chỉ và chưa có câu kết thúc đúng quy định. Tôi gán **Simulator-Drift / Flag**. Dù checker cũ cũng chấm PASS sai, Simulator-Drift được ưu tiên theo thứ tự nhãn.

## 3. So sánh OFAT

Tôi chạy 4 cấu hình trên cùng **50 task gốc × 2 trial**, chỉ đổi một yếu tố mỗi bước. Cả 4 run đều đủ 100 trial và không chạm budget.

| Run | Harness / Simulator / Model | PASS | Tăng so với run trước |
|---|---|---:|---:|
| 0 | team / local / team | 43/100 | — |
| 1 | ref / local / team | 67/100 | +24 điểm % |
| 2 | ref / ref / team | 74/100 | +7 điểm % |
| 3 | ref / ref / ref | 90/100 | +16 điểm % |

Tôi ghi nhận pass^1 tăng từ 43% lên 90%, chênh **47 điểm phần trăm**. Harness đóng góp +24 điểm (51,06% chênh lệch), Simulator +7 điểm (14,89%), Model +16 điểm (34,04%). Tôi chọn **Harness là priority #1** vì có mức đóng góp lớn nhất. Run 3 khớp tham chiếu 90%, residual bằng **0 PASS / 0 điểm %**. Các đóng góp này được đo theo thứ tự đổi Harness → Simulator → Model.

![Phân rã chênh lệch điểm](reports/waterfall_gap.png)

## 4. Baseline trên tập sạch

Tôi dùng cấu hình **team / ref / team**, với **45 task × 4 trial**, `k = 4`. Benchmark là `tau2-bench-retail`, SHA `7c1e4b9a2f05d8e3b6a41c90d2e7f5a8b3c6d1e0`; simulator là `usersim-ref-2026-08-20`.

| Chỉ số | Kết quả | CI 95% |
|---|---:|---|
| pass^1 | 47,22% | Wilson: 40,06–54,50% |
| pass^4 | 33,33% | Bootstrap: 20,00–46,67% |

Tôi tính pass^k bằng trung bình `C(c,k)/C(n,k)` theo task. Với k = n = 4, có **15/45 task thành công cả 4 lần**. Bootstrap lấy mẫu lại theo task 2.000 lần, seed `20261203`. Đường pass^1 → pass^4 lần lượt là 47,22% → 41,48% → 37,22% → 33,33%.

| Chi phí và thời gian | Kết quả |
|---|---:|
| Attempt / Trial / Trial PASS | 190 / 180 / 85 |
| Tổng chi phí agent | $1,3636 |
| Chi phí simulator | $1,0714 |
| Tổng chi phí run | $2,4350844 |
| Chi phí agent / trial PASS | $0,0160 |
| Thời gian toàn run / số trial PASS | 25,89 giây |
| P50 / P95 của trial PASS | 12,62 / 19,39 giây |

Tôi lấy kết quả attempt cuối cho mỗi trial, nhưng tính chi phí và thời gian của tất cả attempt, kể cả retry. P50/P95 chỉ dùng các trial PASS và cộng thời gian retry của từng trial. Chi phí simulator được ghi riêng, không cộng vào chi phí agent per-solved.

| Nhóm lỗi | Số ca | Điểm ưu tiên |
|---|---:|---:|
| Harness / Infra Error | 70 | 0,6632 |
| Tool Schema / Arg Error | 9 | 0,0663 |
| Policy / Reasoning Violation | 7 | 0,0442 |
| Context / State Tracking Loss | 8 | 0,0337 |
| Simulator / Ambiguity Breakdown | 1 | 0,0021 |
| Other | 0 | 0 |

Tôi xếp hạng theo **tần suất × Fix-Leverage**. Có 95 trial thất bại, mỗi trial thuộc đúng một nhóm; Other = **0%**, đạt yêu cầu ≤ 15%.

> TEAM NOTE — Hướng sửa cho N21

**Ưu tiên 1 — Harness/Infra:** Tôi đề xuất xử lý 67 ca bị cắt tool output bằng cách giữ JSON hợp lệ và các trường cần thiết như orders, items, payment_methods. Với 3 ca lỗi hạ tầng, tôi đề xuất retry read có giới hạn; write chỉ retry khi tránh được ghi lặp. Tôi sẽ đo số lỗi của nhóm này, pass^1, pass^4, chi phí và P95 sau khi chạy lại cùng giao thức.

**Ưu tiên 2 — Tool Schema/Arg:** Tôi đề xuất kiểm tra tham số trước khi gọi tool và sửa lỗi có giới hạn. Ví dụ, `retail_004` trial 0 thiếu `address`, `retail_005` trial 1 thiếu `payment_method_id`. Tôi sẽ đo số lỗi chưa phục hồi, hiện là 9 ca, cùng tỷ lệ phục hồi và pass^4. Đây là đề xuất cho N21, chưa phải kết quả sau sửa.

## 5. Đóng băng cấu hình

Tôi lưu cấu hình trong `baseline_manifest.yaml` lúc **2026-12-04T11:38:21+07:00**, gồm SHA harness `dac13471cfe454d557cb8d5bfa3a099a8577dc4c`, prompt hash, phiên bản thư viện và snapshot cố định:

- Agent: `acme-agent-8b-2026-10-01`.
- Simulator: `usersim-ref-2026-08-20`.
- Giao thức: k = n = 4; budget mỗi job $15.
- Budget N21–N23: **$27,40**, tính từ `$2,4350844 × 9 run × 1,25`, làm tròn lên cent.

Tôi giữ cấu hình C-M1 làm mốc để so sánh các thay đổi sau này. Benchmark và harness vẫn khớp bản pin.
