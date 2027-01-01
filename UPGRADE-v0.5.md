# GameRadar v0.5.0 — So sánh giá Steam & Epic

## Cập nhật từ các bản trước (không cấu hình lại bot)

1. Giải nén ZIP. Chép **nội dung bên trong thư mục GameRadar** vào thư mục repo hiện tại và ghi đè các file trùng.
2. Giữ nguyên `config.json`, `wishlist.json`, `data/state.json`, `.env` và GitHub Secrets. Gói cập nhật không chứa các file cấu hình thật hoặc token.
3. Commit/push lên GitHub, giữ cả thư mục `.github`. Vào **Actions → GameRadar → Run workflow → dry-run** để xem giá và số cặp được xác minh trong log. Không gửi tin và không ghi state.
4. Chạy `scan` để gửi thật. Lịch tự động mỗi 30 phút được giữ nguyên. Telegram và Discord sử dụng cấu hình trước đó.

## Thay đổi

- Chỉ game hot/AAA đang giảm giá ít nhất 70% tại Steam hoặc Epic mới đủ điều kiện thông báo sale (ngưỡng cao hơn trong cấu hình cũ vẫn được giữ nguyên).
- Vẫn quét toàn bộ danh mục sale của Epic. Không gửi game ít phổ biến chỉ vì giảm sâu. Danh sách hot/AAA gồm game chọn lọc, tên tùy chỉnh trong `hot_titles`, Steam App ID trong `steam_aaa_appids` và đánh giá Steam (mặc định tối thiểu 5.000 đánh giá, 80% tích cực).
- Ghép đúng tên game và edition sau chuẩn hóa ký hiệu ™/®/chữ hoa/thường. Không ghép Standard với Deluxe/Ultimate, phần 1 với phần 2. Không dùng khớp mờ. Nếu có nhiều sản phẩm cùng tên không phân biệt được, gửi sale riêng thay vì đoán.
- Hai giá lấy từ storefront Steam/Epic theo khu vực VN trong cùng lượt quét. Nếu một store không đang giảm, truy vấn bổ sung lấy giá thường. Giá khác tiền tệ không tự quy đổi, không kết luận store rẻ hơn. Nguồn không trả giá tin cậy hoặc không tìm được edition thì ghi rõ chưa xác minh; không khẳng định game không tồn tại.
- Một cặp đủ điều kiện = một game trong hàng đợi; mỗi thông báo chứa 2 giá, phần trăm giảm, store rẻ hơn, chênh lệch, nút/link mở hai store. Hạn ưu đãi hiển thị riêng nếu nguồn cung cấp.
- Chống lặp theo cả hai giá và phần trăm giảm. Khi một trong hai giá thay đổi, cặp có thể được gửi lại. Lần đầu nâng cấp có thể báo cặp mới dù trước đó đã gửi giá từng store.
- Không trộn ưu đãi miễn phí hoặc chơi thử với giá game trả phí. Giữ thông báo free/weekend và thời hạn riêng như trước.
- Daily Top Steam cũ giữ nguyên; chỉ gắn cặp giá đã xác minh trong cùng lượt chạy và vẫn khớp giá Steam. Không dùng giá Epic từ các lượt cũ.
- Không cần API key mới; dữ liệu storefront có thể thay đổi, bị giới hạn mạng hoặc không trả game theo khu vực. Khi có lỗi không tạo ra số tiền giả.

## Cấu hình tùy chọn

Không cần sửa file config đang chạy. Các tùy chọn mới tự có mặc định (tham khảo `config.v0.5.example.json`):

```json
{
  "price_compare": true,
  "compare_lookup_limit": 36,
  "compare_seconds": 180,
  "min_discount": 70,
  "epic_sale_scope": "hot"
}
```

- price_compare: bật/tắt so sánh giữa hai store. Bộ lọc hot/AAA từ 70% vẫn áp dụng khi tắt.
- compare_lookup_limit (0–100): số lượt tra cứu store còn thiếu tối đa mỗi vòng. Một tra cứu Steam có thể gồm tìm kiếm rồi kiểm tra App ID; cặp đã có từ hai danh mục không tốn lượt tìm bổ sung.
- compare_seconds (10–360): ngân sách thời gian tra cứu bổ sung; một yêu cầu mạng đang chạy có thể vượt nhẹ. Các ứng viên thiếu giá được luân phiên qua các lượt bằng state. Vì thế không phải mọi game đều có cặp trong lần đầu.
- epic_sale_scope: v0.5 bắt buộc dùng hot cho cả 2 store, ghi đè chế độ all trước đó.
- Vẫn giữ giới hạn chống spam cũ, miễn phí, Wishlist, giá lịch sử quan sát và giới hạn scan Epic. Lưu ý số phút GitHub Actions của repo private nếu quét thường xuyên.

## Kiểm thử

`python -m unittest discover -s tests -v`

Preview: `python -m gameradar --dry-run`. Không gửi thật hoặc lưu state. Kiểm tra nguồn Epic riêng: `python -m gameradar --epic-check`.
