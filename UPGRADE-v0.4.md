# GameRadar v0.4.0 Beta – Steam + Epic, game hot/AAA từ 70%

## Cập nhật bản đang chạy trên GitHub
1. Tải ZIP và giải nén. Mở thư mục `GameRadar` bên trong.
2. Chép các file/thư mục bên trong vào gốc repository GameRadar đang dùng (ví dụ `voquynh99/freegame`). **Không tạo thêm một thư mục GameRadar lồng bên trong repo.** Chấp nhận ghi đè mã nguồn và tài liệu trùng tên.
3. Gói cập nhật **không chứa `config.json`, `wishlist.json`, `data/state.json` hoặc `.env`**. Giữ nguyên các file này trên repo/máy của bạn. Giữ nguyên Secrets của Telegram, Discord và ITAD nếu đã có. Không đưa token hoặc webhook lên repository.
4. Nếu dùng GitHub Desktop: kiểm tra Changes → Commit to main → Push origin. Nếu dùng website: Code → Add file → Upload files, kéo các thư mục/file bên trong GameRadar vào. Đảm bảo có `gameradar/epic.py`, `gameradar/focus.py`, `gameradar/freebies.py`, `gameradar/steam_promotions.py`, `tests/fixtures/config.json` và `.github/workflows/gameradar.yml` đúng đường dẫn.
5. Actions → GameRadar → Run workflow → chọn `dry-run` để kiểm tra trước (không gửi tin, không lưu state). Mở log GameRadar, xem game miễn phí, hạn nhận và sale.
6. Chạy `scan` để gửi thật. Workflow cũ chạy phút 7 và 37 mỗi giờ, tùy GitHub có thể trễ. Không cần bật máy cá nhân.
7. Nếu cài mới, sao chép `config.v0.4.example.json` thành `config.json` và tạo `wishlist.json` với nội dung `[]`. Bản đang vận hành không phải đổi tên hoặc ghi đè config cũ.

## Thay đổi chính
- Nguồn miễn phí giới hạn Steam và Epic Games Store; bỏ GOG/Ubisoft khỏi thông báo.
- Epic: dùng danh mục khuyến mãi storefront vùng VN, chỉ base game, kiểm tra giá gốc > 0, giá hiện tại 0, cửa sổ tặng đang hiệu lực. Không gửi trước giờ nhận, không gửi khi hết hạn, không nhận F2P/ DLC/ bundle.
- Steam: truy vấn game giảm về 0 đồng riêng, Steam Search + StoreBrowse + trang Steam, GamerPower dự phòng. Nếu StoreBrowse xác nhận `is_free_to_keep` và `free_to_keep_ends`, thông báo nhận để giữ game kèm thời hạn. Nếu chỉ thấy 100% thì ghi cần kiểm tra quyền giữ. Free Weekend là chơi thử, không sở hữu. Khi có `free_weekend.start_time/end_time`, lấy đúng hạn chơi thử, không dùng giờ hết sale của bản trả phí.
- Hiển thị giờ Việt Nam theo timezone cấu hình (mặc định Asia/Ho_Chi_Minh), thời gian còn lại và nhắc trước hạn theo reminder_hours (mặc định 24h) nếu có thời điểm chính xác. Nếu nguồn chỉ có ngày/múi giờ không rõ, hiển thị nguyên văn; không đoán giờ hoặc gửi nhắc hạn không chắc chắn.
- Chỉ sale thực với giá cuối > 0, giảm ít nhất 70% (ngưỡng cao hơn trong config vẫn được tôn trọng), thuộc danh sách hot/AAA chọn lọc hoặc Steam có tối thiểu 5.000 đánh giá và 80% tích cực. Danh sách chọn lọc gồm cả các game indie nổi tiếng, không phải phân loại AAA chính thức.
- Wishlist và lịch sử giá vẫn hoạt động, nhưng không bỏ qua bộ lọc sale. Daily Top Steam cũng tuân thủ bộ lọc; giá cũ được kiểm tra lại.
- Steam quét thêm danh sách hot/AAA luân phiên; Epic sale chỉ lấy deal có trong feed khuyến mãi và ITAD nếu đã có API key. Không tuyên bố quét hết mọi sale Epic. Epic có thể hiển thị tiền tệ gốc USD nếu cửa hàng VN trả USD; không đổi sang VND giả.
- Giữ ảnh, nút mở Steam/Epic, SteamDB (link, không scrape), anti-spam, phân kênh và lịch tự động. Có thể có một thông báo chuyển tiếp cho khuyến mãi cũ do khóa chống trùng mới; trạng thái lịch sử giữ nguyên. Với một game cùng cửa hàng, nhận miễn phí chống gửi lặp theo dedup_days; Free Weekend tối đa 5 ngày để có thể báo đợt mới. Nhắc hạn một lần theo cửa hàng/kênh.

## Chỉnh tùy chọn
Các thiết lập mới tự áp dụng khi chạy trên config cũ; không cần đổi Secrets. Chỉnh trực tiếp các khóa trong config.json nếu muốn:
- `min_discount`: ngưỡng dưới tối thiểu 70, có thể tăng lên 80 hoặc 90.
- `hot_min_reviews`: số đánh giá Steam tối thiểu để coi là hot (mặc định 5000).
- `hot_min_positive`: phần trăm tích cực tối thiểu (mặc định 80).
- `hot_titles`: danh sách tên game muốn thêm vào nhóm chọn lọc, khớp tên chính xác sau chuẩn hóa, dùng được cho Steam/Epic.
- `steam_aaa_appids`: danh sách ID muốn bổ sung; tự hợp nhất với danh sách tích hợp.
- `steam_aaa_checks`: số ID chọn lọc kiểm tra thêm mỗi lượt (mặc định 6).
- `steam_free_pages`: số trang tìm free Steam riêng (mặc định 2).
- `steam_free_checks`: giới hạn kiểm tra trang mua Steam để tìm hạn (mặc định 10).
- `notify_weekend`: false nếu chỉ muốn game nhận giữ vĩnh viễn (mặc định theo config hiện có).
- `reminder_hours`: nhắc trước giờ kết thúc theo số giờ, 0 để tắt.
- Các tùy chọn ảnh, phân kênh, batch, số thông báo, Daily Top vẫn dùng như v0.3.

## Kiểm thử và giới hạn
Chạy `python -m unittest discover -s tests -v`. Test không dùng token thật, không cần mạng, có mẫu phản hồi API. Endpoint storefront Steam/Epic không phải API hợp đồng ổn định dành cho bên thứ ba, có thể thay đổi cấu trúc, rate limit hoặc ngừng hoạt động. Chạy dry-run trên GitHub để xác nhận dữ liệu thực. Steam free có thể không có giờ chính xác; các chương trình GamerPower có thể phụ thuộc vùng/điều kiện/key còn lại. Không xác nhận khả năng nhận bằng tài khoản người dùng.
