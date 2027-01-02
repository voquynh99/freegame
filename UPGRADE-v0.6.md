# GameRadar v0.6.0 — Free & Sale, từng game một thông báo

## Cập nhật
- Giải nén ZIP và ghi đè nội dung thư mục GameRadar vào gốc repo hiện có, không tạo thư mục GameRadar lồng bên trong.
- Giữ nguyên config.json, wishlist.json, data/state.json, .env và GitHub Secrets. Gói ZIP không chứa các file thật đó.
- Upload cả thư mục gameradar, tests, .github và các file tài liệu. File gameradar/compare.py cũ được thay bằng placeholder không có mã thực thi; tests/test_v5_compare.py được thay bằng bộ kiểm thử v0.6, nên không để sót test import chức năng đã xóa.
- Vào Actions → GameRadar → Run workflow → dry-run để xem trước, sau đó chọn scan để gửi thật.
- Lịch 30 phút của bot không đổi. Không cần API key mới. Bản mới không đọc ITAD_API_KEY; giữ bí mật cũ cũng không ảnh hưởng.

## Hai nhóm thông báo
- Game trả phí được tặng miễn phí trong thời gian giới hạn trên Steam hoặc Epic. Game miễn phí không cần thuộc danh sách hot/AAA. Hiện hạn nhận và đếm ngược nếu nguồn công bố thời gian chính xác; ưu đãi 100% chưa xác minh quyền giữ game được đánh dấu cần kiểm tra.
- Game hot/AAA đang giảm ít nhất 70% tại Steam hoặc Epic. Giữ ngưỡng cao hơn nếu config cũ đã đặt, bộ lọc tên/App ID chọn lọc và tín hiệu đánh giá Steam. Giá gốc, giá sale, phần trăm giảm, hình game, link đến store hiện tại, thời hạn nếu có.
- Mỗi game ở mỗi store luôn là một tin nhắn riêng, không gom nhóm. Nếu cùng một game đang sale ở cả hai store, mỗi store gửi một tin riêng. Không đối chiếu giá, không tìm giá bên kia, không kết luận store rẻ hơn.
- Tắt Daily Top, Free Weekend, điểm ưu đãi, cảnh báo theo lịch sử giá và nút SteamDB. Không cập nhật lịch sử giá mới; dữ liệu lịch sử cũ vẫn giữ trong state và có thể xuất CSV offline. Không quét ITAD.
- Chính sách v0.6 áp dụng ngay cả khi config cũ còn chứa các khóa bật so sánh, Daily Top, gom sale hoặc chế độ Epic all.
- Giữ giới hạn chống spam max_sales_per_run và max_free_per_run mỗi kênh/lượt (mặc định 20 sale + 20 free). Không đổi nhận dạng kênh hoặc chữ ký chống trùng của từng store. Trạng thái game đã gửi v0.5 vẫn có hiệu lực, nên có thể không thấy tin ngay nếu giá không đổi; dry-run không bị giới hạn dedup bởi state đã gửi.
- Vẫn quét các trang Steam luân phiên, Steam 100% off, feed Epic miễn phí hằng tuần, catalog sale Epic phân trang đầy đủ theo ngân sách, GamerPower làm nguồn dự phòng. Chỉ game đầy đủ/edition, không thông báo DLC hoặc free-to-play vĩnh viễn; nguồn không đảm bảo có đủ mọi ưu đãi. Khi rate limit hoặc hết thời gian, catalog tiếp tục lượt sau.
- Khu vực VN. Nếu Epic trả ngoại tệ, hiển thị đúng tiền tệ gốc, không tự đổi sang VND. Giá và quyền nhận có thể thay đổi.
- Không gửi game đã hết hạn theo dữ liệu có thời gian chính xác.

## Kiểm thử
python -m unittest discover -s tests -v

Script hỗ trợ nâng cấp không cần cài thêm thư viện Python bên thứ ba. Các test gửi tin dùng dữ liệu giả lập để không gửi vào kênh thật.
