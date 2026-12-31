# GameRadar v0.2.0 – cập nhật từ v0.1 đã chạy tốt

## Cập nhật an toàn bằng GitHub Desktop

1. Tải và giải nén gói cập nhật. Mở GitHub Desktop, chọn repository freegame.
2. Nhấn **Fetch origin** → **Pull origin** nếu có commit mới. Bot có thể vừa cập nhật lịch sử.
3. Trong GitHub Desktop chọn Repository → Show in Explorer (Ctrl+Shift+F).
4. Mở thư mục GameRadar trong ZIP. Sao chép toàn bộ các mục bên trong vào thư mục repository; đồng ý ghi đè file trùng tên. **Không tạo thêm thư mục GameRadar lồng vào repo.**
5. Gói cập nhật không có `config.json`, `wishlist.json` hoặc `data/state.json` để giữ lại cấu hình, Wishlist và chống trùng đang hoạt động. Không thay/xóa thư mục .git và không đụng đến GitHub Secrets.
6. Kiểm tra GitHub Desktop: chỉ thấy file code/workflow/tài liệu mới. Nhập Summary `Update GameRadar v0.2.0`, Commit to main → Push origin.
7. Vào https://github.com/voquynh99/freegame/actions → GameRadar → Run workflow → dry-run. Xem log mục GameRadar: phải thấy phiên bản 0.2.0 và dòng Steam Search.
8. Nếu ổn, Run workflow → scan. Không cần nhập lại token hay webhook hiện có. Lịch tự chạy 30 phút được giữ nguyên.

**Tránh chỉnh/gửi lên data/state.json trong khi Actions đang chạy**: có thể tạo xung đột Git. Nếu GitHub Desktop báo remote thay đổi, Pull origin trước rồi Push.

## Mặc định mới

20 trang/lượt × 50 kết quả/trang (tối đa khoảng 1.000 dòng/lượt; số game hợp lệ có thể ít hơn). Trang đầu được quét mỗi lượt; các trang còn lại luân phiên, lưu con trỏ vào state. 40 trang tối đa khoảng 2.000 dòng/lượt, tăng vừa phải để tránh giới hạn máy chủ. Quét rộng không đồng nghĩa toàn bộ Steam mỗi 30 phút.

Bản v0.2 nhận biết config cũ chưa có `steam_search_pages`: nếu min_discount đang bằng 70 (mặc định v0.1) và max_sales_per_run bằng 8, đổi hiệu lực tương ứng sang 50 và 20; không ghi đè config.json. Các giá trị khác đã chỉnh được giữ nguyên. Để cố định thông số theo ý mình, thêm `steam_search_pages` vào config.json cùng các giá trị mong muốn. File `config.v0.2.example.json` là mẫu đầy đủ; có thể sao chép các mục mới hoặc dùng thay config.json nếu muốn reset cài đặt.

| Mục | Mặc định | Ý nghĩa |
|---|---:|---|
| min_discount | 50 | Giảm từ 50% trở lên để gửi thông báo sale thông thường |
| max_sales_per_run | 20 | Tối đa số game sale mới / kênh / lượt |
| steam_search_pages | 20 | Quét kho giảm giá nhiều trang; 0 = tắt, tối đa 40 |
| steam_min_review_percent | 0 | Lọc % đánh giá tích cực; 0 = tắt |
| steam_min_review_count | 0 | Lọc số lượng đánh giá; 0 = tắt |
| steam_aaa_only | false | Chỉ game thuộc danh sách appids AAA đã chọn |
| steam_aaa_appids | danh sách mẫu | Steam App ID do bạn quản lý; không phải phân loại chính thức |
| steam_priority_popular | true | Ưu tiên Wishlist, thấp lịch sử, AAA đã chọn, nhiều đánh giá |
| history_max_games | 30000 | Số bản ghi giá tối đa; khi vượt giữ các bản ghi có thay đổi gần nhất |
| history_max_changes | 8 | Số lần đổi giá gần nhất giữ cho mỗi game; giá thấp nhất vẫn lưu riêng |

Muốn chỉ game đánh giá cao: đặt `steam_min_review_percent: 85` và `steam_min_review_count: 1000`. Muốn chỉ danh sách AAA: đặt `steam_aaa_only: true` và sửa `steam_aaa_appids`. Wishlist đạt điều kiện được ưu tiên và không bị các bộ lọc sale thông thường loại bỏ; game miễn phí cũng không bị bộ lọc đánh giá này. Steam Search đọc giá VND chính xác theo ký hiệu VN và kiểm tra số giá gốc của Steam; không tự quy đổi USD. Nếu bật allow_other_currencies, nguồn Steam Detail/ITAD cũ có thể trả ngoại tệ với nhãn rõ ràng.

## Tách kênh miễn phí / giảm giá (không bắt buộc)

Secret cũ `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `DISCORD_WEBHOOK_URL` vẫn dùng được. Chỉ tạo thêm nếu bạn có kênh riêng:

| Secret mới | Công dụng |
|---|---|
| TELEGRAM_SALE_CHAT_ID | Kênh sale Telegram |
| TELEGRAM_FREE_CHAT_ID | Kênh miễn phí + Free Weekend Telegram |
| DISCORD_SALE_WEBHOOK_URL | Kênh sale Discord |
| DISCORD_FREE_WEBHOOK_URL | Kênh miễn phí + Free Weekend Discord |

Bot Telegram phải là quản trị viên và có quyền đăng tin tại kênh mới. Nếu không đặt secret riêng, loại đó dùng secret chung. Nếu hai loại trỏ cùng một đích, bot gộp chúng thành một đích. Nếu dùng kênh mới thì lịch sử dedup của kênh mới bắt đầu riêng; có thể nhận các ưu đãi đã từng gửi đến kênh cũ. Tạo webhook trong kênh văn bản thông thường. Không đưa token/webhook vào code hoặc ảnh chụp.

## Lịch sử giá

GameRadar giữ v1 state cũ tương thích, thêm các trường tên, App ID, mức giá thấp nhất từng quan sát, giá quan sát gần đây nhất và các mốc thay đổi. V2 chỉ cảnh báo mức thấp cục bộ khi có bằng chứng từng thấy giá cao hơn; không gọi giá vừa thấy trong lần quét đầu là kỷ lục toàn thị trường. Giá luôn có thể thay đổi giữa các lần quét; những giá chưa quét không được ghi. Bản ghi cũ v1 thiếu tên/ngày; khi game được phát hiện lại v2 bổ sung tên và giá, không dựng ngày cũ.

Bạn có thể kéo code mới từ GitHub Desktop (Fetch/Pull origin), rồi chạy lệnh tại thư mục repository trên máy tính:

```powershell
py -3 -m gameradar --export-history game-prices.csv
```

Mở CSV bằng Excel. Lệnh này không gửi thông báo và không cần token. Đừng commit file CSV vào repo public nếu không muốn chia sẻ dữ liệu này. Dữ liệu gốc nằm trong `data/state.json`, được duy trì bởi GitHub Actions. `lowest_observed` là mức thấp nhất *đã quan sát*, `latest_observed` là giá gần đây bot đã thấy, không khẳng định đó là giá hiện tại trên Store.

## Giới hạn

- Steam Search là endpoint tìm kiếm Store công khai, không phải API chính thức có SLA; có thể thay đổi, bị giới hạn. Bot không vượt CAPTCHA/xác thực, tự dừng phần quét khi lỗi và dùng nguồn dự phòng. Không scrape SteamDB.
- Không có API ITAD không thể lấy lịch sử giá trước khi theo dõi hay toàn bộ cửa hàng bên ngoài Steam. GamerPower vẫn báo quà tặng đa cửa hàng.
- Giá 0/giảm 100% vẫn yêu cầu xác minh quyền sở hữu. Free Weekend kiểm tra theo nguồn và các trang game nổi bật/wishlist, không khẳng định đủ mọi sự kiện.
- Số thông báo bị giới hạn mỗi lượt để chống spam; bot không đảm bảo gửi mọi game phù hợp trong một lượt. Các trang luân phiên, nguồn đang biến động, nên không đảm bảo bao phủ tất cả.
- Mỗi kênh giữ lịch sử chống gửi trùng cũ; nếu trùng giá trong thời gian dedup sẽ không gửi lại. Một lần lỗi giữa lúc gửi và ghi state vẫn có thể tạo trùng.
- GitHub-hosted runner tiêu chuẩn repo public miễn phí theo điều khoản hiện hành; repo private có quota. Không cần thay tên workflow/Secrets hiện có.
