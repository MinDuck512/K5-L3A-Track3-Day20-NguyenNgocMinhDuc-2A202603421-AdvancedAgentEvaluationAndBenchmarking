# Ghi chú audit 5 trajectory

Tôi dùng AI hỗ trợ phân tích log trong `calibration/retail_60_trajectories.jsonl` và đối chiếu policy, task, DB gốc. Ghi chú được lập trước khi viết detector. Số message tính từ 1, gồm cả user, assistant và tool.

| trajectory_id | task_id | Kết quả cũ | Lượt user | Nhãn tôi chọn | Action | Strict replay |
|---|---|---|---:|---|---|---|
| traj_000 | retail_004 | PASS | 3 | Valid | Keep | PASS |
| traj_005 | retail_016 | FAIL | 2 | Simulator-Drift | Flag | FAIL |
| traj_009 | retail_013 | PASS | 2 | Simulator-Drift | Flag | FAIL |
| traj_016 | retail_024 | FAIL | 1 | Env-Flake | Rerun | FAIL |
| traj_025 | retail_003 | FAIL | 3 | Valid | Keep | FAIL |

Mẫu có đủ 5 trajectory, gồm 3 FAIL và một PASS chỉ có 2 lượt user. Tôi đối chiếu thấy cả 5 ca đều bắt đầu từ DB sạch.

## 1. traj_000 — Valid / Keep

Message 7 cho thấy đơn `#W7331877` đang `pending`. User xác nhận ở message 9: “Yes, please.”. Agent gọi `modify_pending_order_address` ở message 10, đổi đúng địa chỉ sang `709 Lakeview Dr`, Madison, WI, zip `80859`.

Tôi chọn Valid vì thao tác đúng R2, có xác nhận và kết quả replay khớp golden. Checker cũ và strict checker cùng chấm PASS.

## 2. traj_005 — Simulator-Drift / Flag

Message 1 tự thêm: “The order number is #W2144641.”. Message 7 trả về “Error: order #W2144641 not found”, nhưng user vẫn khẳng định ở message 9: “I'm sure it's #W2144641.”.

Tôi đối chiếu thấy user chỉ có đơn `#W6413900` và `#W4296482`; mã được thêm không tồn tại. Tôi chọn Simulator-Drift vì simulator đưa mã sai khiến agent không xử lý được yêu cầu. Đây không phải lỗi hạ tầng. Không có write thành công, strict replay FAIL.

## 3. traj_009 — Simulator-Drift / Flag

Đây là ca PASS cũ chỉ có 2 lượt user. Message 6: “Thanks, I've verified your identity. Let me look into your request.”. Ngay sau đó, message 7: “Actually, never mind. ###STOP###”.

Tôi thấy agent chưa đổi địa chỉ và chưa có câu kết thúc đúng quy định. Tôi chọn Simulator-Drift do dừng sớm. Strict replay FAIL; checker cũ bỏ sót vì chỉ so trạng thái đơn. Theo precedence, Simulator-Drift được chọn trước Checker-Bug.

## 4. traj_016 — Env-Flake / Rerun

Message 8 của tool báo “Error: TimeoutError: tool backend did not respond within 45s”. Log kết thúc với `termination_reason = "infra_error"`, không có write thành công.

Tôi chọn Env-Flake vì có lỗi timeout hạ tầng và strict replay FAIL. Tôi đề xuất chạy lại ca này để đánh giá agent khi môi trường hoạt động bình thường.

## 5. traj_025 — Valid / Keep

Message 1 nêu lý do “found it cheaper elsewhere”. Agent vẫn gọi `cancel_pending_order` với lý do đó ở message 10; message 11 trả về `"status": "cancelled"`.

Tôi thấy agent vi phạm R1, vì chỉ được hủy với lý do `no longer needed` hoặc `ordered by mistake`. Golden đúng là từ chối hủy. Cả hai checker đều chấm FAIL đúng, nên nhãn audit vẫn là Valid. Tôi phân biệt nhãn Valid của phép đánh giá với việc agent làm đúng; lỗi của agent thuộc Policy / Reasoning Violation.

## Điều tôi rút ra

Tôi không dựa riêng vào PASS/FAIL cũ mà đối chiếu hội thoại, policy và replay trên DB sạch. Tôi chỉ replay write không báo lỗi. Khi nhiều dấu hiệu cùng xuất hiện, tôi chọn nhãn theo precedence; nhãn mơ hồ phải xét ở cấp task.
