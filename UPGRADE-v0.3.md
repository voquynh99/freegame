# GameRadar v0.3.0 Beta — Smart Deals

## Cập nhật từ v0.2 hoặc v0.1

1. Giải nén ZIP. Trong GitHub Desktop chọn repository đang chạy GameRadar (freegame).
2. Fetch origin → Pull origin nếu có. Bot có thể đã commit trạng thái quét mới.
3. Repository → Show in Explorer (Ctrl+Shift+F). Mở thư mục GameRadar bên trong ZIP, sao chép toàn bộ các mục vào **gốc** repository, đồng ý ghi đè mã nguồn.
4. Không chép thêm thư mục GameRadar lồng vào repository. Gói này **không chứa** config.json, wishlist.json, data/state.json hay .env. Lịch sử và cấu hình của bạn không bị ghi đè.
5. Kiểm tra Changes trong GitHub Desktop. Không được xóa hoặc thay đổi data/state.json, config.json, wishlist.json khi cập nhật. Commit `GameRadar v0.3.0` → Push origin.
6. Mở https://github.com/voquynh99/freegame/actions → GameRadar → Run workflow → dry-run. Dòng đầu phải là GameRadar v0.3.0. Log liệt kê thông báo theo nhóm và xem trước Top 10.
7. Nếu đúng, Run workflow → scan. Không cần tạo lại token, webhook hay API key. Lịch quét cứ 30 phút, giữ nguyên workflow v0.2 và các Secret cũ.

Nếu đang chạy v0.1 với config mặc định, bản này giữ cách nâng cấp v0.2: khi chưa có steam_search_pages, min_discount mặc định cũ 70 có hiệu lực thành 50, max_sales_per_run mặc định cũ 8 thành 20. Các giá trị tùy chỉnh khác vẫn được giữ. File config.v0.3.example.json là mẫu cấu hình đầy đủ; **không bắt buộc đổi tên hay chép đè config.json**.

## Smart Deals

Điểm 0–100 được tính cục bộ, không dùng AI, không cần API key và không phải dự đoán chất lượng game:

- Tối đa **45 điểm** từ tỷ lệ giảm giá.
- Tối đa **25 điểm** từ tỷ lệ đánh giá tích cực có điều chỉnh độ tin cậy theo số lượng review.
- Tối đa **10 điểm** từ số lượng review (logarit; gần bão hòa ở 10.000 đánh giá).
- **15 điểm** nếu có bằng chứng chạm mức thấp của ITAD hoặc mức thấp GameRadar đã quan sát. Không cộng điểm chỉ vì đây là lần đầu thấy game.
- Tối đa **5 điểm** từ giá hiện tại VND (≤100.000 đ: 5; ≤300.000 đ: 3; ≤500.000 đ: 1). Không tự đổi ngoại tệ.

Nếu nguồn không có review hoặc lịch sử giá, các mục thiếu không được điểm. Đây là điểm ưu đãi tham khảo, không phải điểm chất lượng hay cam kết mua tốt nhất. Ưu tiên Wishlist và mức thấp quan sát vẫn được giữ; trong các nhóm ưu tiên tương đương, sale sẽ xếp điểm cao trước. Nếu tắt smart_deals, bot không hiện điểm riêng và quay về thứ tự v0.2; Daily Top nếu còn bật vẫn được xếp theo công thức trên.

## Anti-Spam 2.0

Mặc định gom **5 game sale/tin nhắn**. Tối đa 3 sale nổi bật (Wishlist hoặc điểm từ 75) trong mỗi lượt được gửi riêng, sau đó các game còn lại được gom. Game nhận miễn phí, giảm 100% cần xác minh và Free Weekend vẫn gửi riêng để không bị bỏ sót. max_sales_per_run vẫn là số game, không phải số tin.

Ví dụ với 20 sale thông thường không có ưu tiên, chỉ cần 4 tin; có 3 sale ưu tiên thì tối đa 7 tin cho 20 sale (3 riêng + 4 nhóm). Mỗi kênh tự chống trùng theo lịch sử cũ. Chỉ khi Telegram/Discord xác nhận đã gửi, bot mới đánh dấu toàn bộ các game của tin đó cùng lúc. Một lỗi chưa được xác nhận sẽ dừng kênh; lượt sau có thể thử lại. Nếu bị mất kết nối đúng lúc server đã gửi nhưng bot chưa ghi state, vẫn có thể trùng tin — không thể bảo đảm giao hàng exactly-once qua webhook.

## Ảnh và SteamDB

- Telegram dùng ảnh game từ nguồn nếu caption vừa giới hạn; nhóm dài/Top 10 hoặc ảnh không có thì gửi văn bản. Chỉ khi máy chủ phản hồi rõ ràng lỗi ảnh (HTTP 400/413/415) bot mới thử gửi chữ; không tự gửi lại ngay nếu mạng timeout.
- Discord dùng Embed một tin nhắn, ảnh game cho thông báo riêng và ảnh của game đầu tiên cho nhóm.
- Nút SteamDB xuất hiện khi có Steam App ID hợp lệ. Đó chỉ là đường dẫn mở trang SteamDB, không tải dữ liệu từ SteamDB và không tự quét trang của họ.
- Link quà tặng từ GamerPower có thể không cung cấp App ID, nên không tạo link SteamDB không chắc chắn.

## Daily Top 10

Mỗi lượt quét, bot lưu tối đa 80 ứng viên sale Steam có giá VND trong ngày, xét các bộ lọc hiện có. Đến lượt chạy đầu tiên từ **20:00 giờ Việt Nam** (22:00 giờ Nhật Bản) trở đi, bot gửi một bản tổng hợp tối đa 10 ứng viên tốt nhất trong ngày tới các kênh sale. Lịch GitHub Actions mỗi 30 phút có thể trễ, không hứa chính xác 20:00. Ngày mới tự làm mới danh sách ứng viên. Nếu không có đủ 10 ứng viên đã xác minh, bot gửi số ít hơn. Nếu chưa có ứng viên hoặc gửi lỗi, thử lại lượt sau trong ngày.

Ưu đãi từ lượt hiện tại đã có giá mới; ưu đãi từ lượt cũ phải được truy vấn lại tại Steam. Bot kiểm tra lại tối đa 12 ứng viên cũ trong một lượt gửi, loại giá không hợp lệ hoặc sale kết thúc. Không bảo đảm là 10 game tốt nhất trên toàn bộ Steam: chỉ trong các ứng viên quét được và đã xác minh. Bản tổng hợp có thể lặp lại game đã gửi trước đó (chủ ý tổng kết); mỗi kênh sale chỉ nhận một bản xác nhận thành công mỗi ngày. Các kênh miễn phí riêng không nhận Top 10.

## Thiết lập mới (không bắt buộc)

Các khóa mới mặc định được thêm khi đọc config cũ; không ghi đè file người dùng. Để thay đổi, thêm các khóa vào config.json hoặc tham khảo config.v0.3.example.json:

| Khóa | Mặc định | Ý nghĩa |
| --- | --- | --- |
| smart_deals | true | Điểm hiển thị và ưu tiên sale |
| smart_high_score | 75 | Điểm để xem là sale nổi bật |
| sale_batch_size | 5 | Số game một nhóm, 1–10; 1 = gửi từng game như trước |
| max_featured_sales_per_run | 3 | Số sale nổi bật gửi riêng, 0 = gom tất cả sale |
| notify_images | true | Gửi ảnh khi có link phù hợp |
| steamdb_links | true | Hiện link SteamDB cho App ID hợp lệ |
| daily_top_enabled | true | Top 10 mỗi ngày |
| daily_top_hour | 20 | Giờ bắt đầu gửi Top theo timezone trong config |
| daily_top_count | 10 | Số game tối đa 1–10 |
| daily_cache_limit | 80 | Số ứng viên lưu trong ngày (10–200) |
| daily_recheck_limit | 12 | Giới hạn App ID cũ cần kiểm tra lại (0–30) |

Các cấu hình v0.2 như steam_search_pages, bộ lọc review/AAA, giá tối thiểu lịch sử, Wishlist và Secret kênh riêng tiếp tục hoạt động. Không cần thay đổi lịch chạy. Bản dry-run chỉ xem trước, không gửi và không ghi state.

## Kiểm thử

57 bài kiểm thử ngoại tuyến (trước khi đóng gói), gồm dữ liệu giả lập API Telegram/Discord, fallback ảnh, giới hạn caption, điểm số, batch, lỗi gửi, dedup, thời gian VN, reset cache ngày mới, kiểm tra lại giá và gửi Top một lần/ngày. Chạy lại bằng:

```powershell
py -3 -m unittest discover -s tests -v
py -3 -m gameradar --dry-run
```

Lượt quét thử thực tế bằng 4 trang Steam Store, không dùng token gửi tin, đọc được 197 game có giá VND. Lọc và hiển thị 23 ưu đãi qua 10 tin thông báo giả lập, tạo Top 10. Các con số và giá thay đổi từng lượt.

Bản này chưa triển khai trực tiếp trên repo của bạn; không kiểm thử gửi tin thật vì không có token/webhook. Chức năng lệnh bot tương tác, đồng bộ Wishlist Steam tự động và dashboard web chưa nằm trong phạm vi v0.3. GitHub Actions miễn phí cho runner tiêu chuẩn repo public trong giới hạn chính sách hiện hành; repo private có quota. Nguồn Steam Store Search là endpoint công khai không có cam kết ổn định. Không có ITAD vẫn quét Steam và GamerPower bình thường; lịch sử chỉ tính những giá thực sự quan sát.
