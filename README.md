# GameRadar v0.6.0 — Free & Sale

Bot thông báo tiếng Việt cho Telegram và Discord, theo dõi Steam và Epic Games Store khu vực VN.
- Game trả phí tặng miễn phí, kèm hạn nhận và đếm ngược khi có dữ liệu.
- Game hot/AAA giảm từ 70% trở lên (giữ ngưỡng cao hơn nếu đã cấu hình).
- Mỗi game ở mỗi store là một tin nhắn riêng, có ảnh và link store.
- Không so sánh giá giữa store, không gom sale, không Daily Top, không chơi thử cuối tuần.
- Không cần ITAD API key; chỉ dùng storefront trực tiếp và fallback miễn phí GamerPower.
- Lưu chống gửi trùng theo kênh, nhắc hạn free một lần nếu biết thời gian.

## Nâng cấp
Đọc [UPGRADE-v0.6.md](UPGRADE-v0.6.md). Gói nâng cấp giữ nguyên config.json, wishlist.json, data/state.json, .env và GitHub Secrets hiện tại. Không cần tạo lại bot.

## Cài mới
Python 3.11+. Sao chép config.v0.6.example.json thành config.json; từ thư mục dự án tạo wishlist.json với nội dung `[]` và sao chép .env.example thành .env nếu chạy local. Thêm các biến bí mật Telegram/Discord vào .env hoặc GitHub Secrets. Không đăng token hay webhook vào repository. Nếu dùng Telegram channel, thêm bot làm quản trị viên có quyền đăng tin, sử dụng ID kênh. Discord dùng webhook của kênh nhận. Có thể dùng TELEGRAM_CHAT_ID và DISCORD_WEBHOOK_URL chung, hoặc các biến *_FREE_* và *_SALE_* để tách kênh.

## Lệnh
```bash
python -m unittest discover -s tests -v
python -m gameradar --test-message
python -m gameradar --dry-run
python -m gameradar
```

GitHub Actions: chọn GameRadar, Run workflow, dry-run, scan hoặc test-message. Chạy tự động mỗi 30 phút (phút 7 và 37). Job có giới hạn 24 phút; lịch thực tế có thể trễ. Repo private cần theo dõi hạn mức phút Actions. Đảm bảo Actions được phép ghi nội dung repository để lưu state.

Kiểm tra Epic riêng: `python -m gameradar --epic-check`. Không gửi thông báo. Đọc chi tiết giới hạn nguồn, chính sách lọc và di chuyển cấu hình trong tài liệu nâng cấp. Không đảm bảo mọi ưu đãi đều có trong nguồn hoặc cửa hàng cho phép nhận ở mọi khu vực.

## Cấu hình
Tham khảo config.v0.6.example.json. Không bật lại chức năng bị loại bỏ bằng khóa cũ. Mặc định chỉ gửi tối đa 20 sale và 20 game free mỗi kênh/lượt để giảm spam; các game hợp lệ còn lại được xét lại khi lượt sau vẫn tìm thấy ưu đãi.
