# GameRadar v0.5.0 Beta — Steam / Epic Price Compare

**Bản mới:** so sánh giá cùng phiên bản game hot/AAA giảm từ 70% trở lên, gộp hai giá Steam/Epic và chỉ ra store rẻ hơn. Vẫn quét toàn bộ danh mục sale Epic và duy trì game miễn phí có thời hạn. Xem [UPGRADE-v0.5.md](UPGRADE-v0.5.md) để cập nhật mà không mất cấu hình, state hoặc GitHub Secrets. Các phần tài liệu cũ dưới đây chỉ để tham khảo; chính sách v0.5 được ưu tiên.

---

# GameRadar v0.4.1 Beta — Epic Full Catalog

**Bản cập nhật:** quét toàn bộ các trang game đang giảm giá được Epic storefront trả về cho Việt Nam (bao gồm bản game đầy đủ và edition, bỏ DLC/add-on/bundle), giữ bộ lọc 70% và hot/AAA. Xem [UPGRADE-v0.4.1.md](UPGRADE-v0.4.1.md). Các hướng dẫn v0.4 trở xuống bên dưới được giữ để tham khảo; cấu hình và giới hạn v0.4.1 được ưu tiên.

---

# GameRadar v0.4.0 Beta

**Bản mới:** Steam + Epic miễn phí có thời hạn; sale hot/AAA từ 70% trở lên. Đọc [UPGRADE-v0.4.md](UPGRADE-v0.4.md) trước khi cập nhật. Nội dung tài liệu v0.3 trở xuống bên dưới dùng để tham khảo cài đặt và cấu hình kênh; chính sách cửa hàng/giá của v0.4 được ưu tiên.

---

# GameRadar v0.3.0 Beta

**Đang nâng cấp từ v0.1/v0.2? Xem [UPGRADE-v0.3.md](UPGRADE-v0.3.md) trước.**

Bot thông báo ưu đãi game tiếng Việt, ưu tiên Steam và giá Việt Nam (VND), hỗ trợ Telegram và Discord cùng lúc. Python 3.11+ (khuyến nghị 3.12), không cần cài thư viện Python bên thứ ba.

## Tính năng

- Smart Deals: điểm ưu đãi 0–100 tính cục bộ, không dùng AI.
- Anti-Spam 2.0: gom sale thành nhóm, gửi riêng ưu đãi nổi bật.
- Hình ảnh nguồn game trên Telegram/Discord và nút SteamDB (chỉ mở trang, không scrape).
- Daily Top 10 sau 20:00 giờ VN, tối đa một bản mỗi kênh sale/ngày; kiểm tra lại giá ứng viên cũ.

- 🎁 Game PC tặng miễn phí từ GamerPower (Steam, Epic Games Store, GOG, Ubisoft khi có). Bỏ qua ưu đãi chỉ dành cho mobile.
- 🔥 Sale từ IsThereAnyDeal (ITAD) theo khu vực VN, tách từng cửa hàng; Steam Store Search quét luân phiên 20 trang (tối đa 1.000 dòng/lượt) không cần ITAD; Steam nổi bật và Wishlist làm nguồn dự phòng.
- 🏆 Giá thấp nhất lịch sử ITAD theo tiền tệ/khu vực, cả mức thấp của cửa hàng và toàn bộ cửa hàng được ITAD theo dõi.
- ⭐ Wishlist bằng Steam App ID hoặc tên game (tên cần ITAD), đặt mức giảm hoặc giá mục tiêu VND. Đạt **một trong hai** điều kiện là gửi.
- ⏳ Free Weekend: nhận từ mô tả nguồn nếu rõ ràng; kiểm tra thêm khu vực nút chơi/mua của các game Steam giảm giá nổi bật và wishlist.
- 🕓 Nhắc sắp hết hạn một lần khi nguồn có thời gian với múi giờ xác định.
- 🛡️ Lưu trạng thái theo từng kênh; không gửi lặp cùng giá/ưu đãi trong 30 ngày; giá thay đổi có thể gửi lại. Thông báo ưu đãi mới ưu tiên game miễn phí, wishlist và giá thấp.
- 🌐 Chạy tự động mỗi 30 phút qua GitHub Actions; không cần mở PC. Có thể chạy local trên Windows/Linux.

**Lưu ý:** bot này là dịch vụ gửi thông báo, không phải bot hội thoại. Discord sử dụng webhook (không cần tạo Discord application). Không tự mua/nhận game hoặc đăng nhập Steam. Bản beta không đảm bảo phát hiện tất cả game, không nhắc hạn nếu chưa có múi giờ, không gọi ưu đãi 100% là sở hữu vĩnh viễn nếu chưa xác minh. Giá, số lượng key, vùng nhận game có thể thay đổi.

## Bắt đầu nhanh

Bạn cần một tài khoản GitHub, một tài khoản Telegram, một máy chủ Discord do bạn quản lý (hoặc có quyền Manage Webhooks) và một tài khoản ITAD nếu muốn giá lịch sử/đa cửa hàng.

### 1. Tạo Telegram Bot

1. Mở Telegram, tìm tài khoản chính thức **@BotFather** (https://t.me/BotFather).
2. Gửi lệnh `/newbot`.
3. Đặt tên hiển thị: `GameRadar`; username tùy ý, phải kết thúc bằng `bot`.
4. BotFather trả về token. Lưu riêng, **không đưa vào GitHub, không gửi cho người khác**.
5. Mở cuộc trò chuyện với bot mới tạo và nhấn Start hoặc gửi `/start`.
6. Tìm Chat ID bằng script local (an toàn hơn dán token vào URL trình duyệt):
   - Cài Python: https://www.python.org/downloads/ nếu chưa có (Windows: chọn Add Python to PATH khi cài).
   - Trong thư mục GameRadar, mở PowerShell.
   - Sao chép file mẫu thành `.env`:

     ```powershell
     Copy-Item .env.example .env
     notepad .env
     ```

   - Điền token vào dòng `TELEGRAM_BOT_TOKEN=` rồi lưu.
   - Chạy:

     ```powershell
     py -3 -m gameradar --telegram-chat-id
     ```

     Trên Linux: `cp .env.example .env`, sửa .env rồi chạy `python3 -m gameradar --telegram-chat-id`.
   - Copy số ID hiện ra (ID nhóm thường âm). Điền vào `TELEGRAM_CHAT_ID`.
7. Nếu gửi vào nhóm, hãy thêm bot vào nhóm và gửi lệnh /start trong nhóm (hoặc /start@username_bot). Đối với kênh Telegram, cấp quyền quản trị đăng bài và dùng ID kênh.

**Quan trọng:** API getUpdates không hoạt động nếu bot đang dùng webhook hoặc bị một dịch vụ khác lấy updates. Hãy sử dụng bot riêng dành cho GameRadar.

### 2. Tạo Discord Webhook

1. Mở Discord, chọn server của bạn.
2. Tạo một kênh văn bản, ví dụ `#game-deals`.
3. Chọn Edit Channel → Integrations → Webhooks → New Webhook.
4. Đặt tên GameRadar; chọn đúng kênh nhận.
5. Copy Webhook URL.
6. Điền vào `DISCORD_WEBHOOK_URL=` trong .env.

URL chứa token có quyền gửi vào kênh, nên giữ kín. Dùng kênh văn bản thông thường; webhook forum/media cần thread riêng, bản này không hỗ trợ.

### 3. API giá và lịch sử ITAD

1. Mở https://isthereanydeal.com/apps/
2. Đăng ký/đăng nhập tài khoản.
3. Đăng ký ứng dụng mới, đặt tên GameRadar và mô tả notifier cá nhân.
4. Copy API key vào `ITAD_API_KEY=` trong .env.
5. Tuân thủ điều khoản và giới hạn API hiện hành.

Không cần ITAD key để nhận quà tặng GamerPower, giá Steam Search mở rộng, Steam nổi bật và Wishlist bằng Steam ID. ITAD key giúp lấy lịch sử và giá đa cửa hàng. ITAD có thể không có đầy đủ dữ liệu giá tại VN cho tất cả cửa hàng/game. Bot gửi yêu cầu country=VN và mặc định bỏ qua giá ngoại tệ, không giả vờ đổi sang VND. Nếu nguồn chỉ trả USD, bạn có thể bật `allow_other_currencies` để nhận giá gốc có gắn nhãn tiền tệ. Không có phí dịch vụ từ mã nguồn này; API có thể thay đổi điều khoản, phạm vi và quota.

### 4. Chạy kiểm tra trên máy

Trong PowerShell:
```powershell
py -3 -m unittest discover -s tests -v
py -3 -m gameradar --test-message
py -3 -m gameradar --dry-run
py -3 -m gameradar
```
Hoặc nhấp `run-windows.bat` để quét và gửi ngay. Linux: thay `py -3` bằng `python3`, hoặc `./run-linux.sh --dry-run`.

- `--test-message`: gửi một thông báo kết nối thử, không chứa giá thật.
- `--dry-run`: quét nguồn thật và in bản xem trước, không gửi hoặc ghi state.
- Không có đối số: quét và gửi ưu đãi, tự lưu state.
- `--telegram-chat-id`: xem ID chat của bot.
- Nếu chỉ muốn dùng 1 kênh, để trống cả hai biến Telegram hoặc URL Discord tương ứng.

### 5. Đưa lên GitHub Actions (không cần thuê VPS)

**Nếu cài mới**, tạo repository mới, public, ví dụ `GameRadar`. GitHub-hosted runner tiêu chuẩn của repository public miễn phí theo chính sách hiện hành. Repository private có giới hạn phút miễn phí, có khả năng phát sinh chi phí nếu vượt quota; nếu dùng private hãy đặt ngân sách/giới hạn chi ở mức 0 và theo dõi usage. Với lịch 30 phút (khoảng 1.440–1.488 lượt/tháng), phút tính phí có thể vượt quota private.

**Cách dùng GitHub từ trình duyệt:**
- Đăng nhập https://github.com/new, tạo repo với README (hoặc không).
- Trong repo, chọn Add file → Upload files. Tải lên **nội dung bên trong** thư mục GameRadar, không upload file ZIP hay .env.
- Kiểm tra các file nằm đúng thư mục: `gameradar/`, `tests/`, `data/state.json`, `config.json`, `wishlist.json`, `.github/workflows/gameradar.yml`.
- Nếu giao diện upload bỏ qua thư mục có dấu chấm, dùng Add file → Create new file, nhập đường dẫn `.github/workflows/gameradar.yml` và dán nội dung file workflow từ ZIP. Làm tương tự với `.gitignore` nếu cần.
- Không công khai bất kỳ token nào. Wishlist và lịch sử giá/hash chống trùng trong repo public sẽ được công khai.

**Hoặc Git CLI:**
```bash
# Trong thư mục GameRadar sau khi giải nén
git init -b main
git add .
git status
git commit -m "Initial GameRadar"
git remote add origin https://github.com/TEN_GITHUB/GameRadar.git
git push -u origin main
```
Cách CLI giả định repo GitHub rỗng, đã đăng nhập Git và cài Git. Kiểm tra `git status` trước commit để chắc chắn .env không được track.

**Cấu hình Secrets:**
- Repo → Settings → Secrets and variables → Actions → Secrets → New repository secret.
- Tạo các secret sau (giá trị chính là thông tin đã lấy ở các bước trên):

| Name | Value |
| --- | --- |
| TELEGRAM_BOT_TOKEN | Token từ BotFather |
| TELEGRAM_CHAT_ID | Số Chat ID |
| DISCORD_WEBHOOK_URL | URL webhook Discord |
| ITAD_API_KEY | API key ITAD (tùy chọn) |

- Repo → Settings → Actions → General → Workflow permissions → **Read and write permissions** nếu repo/chính sách tổ chức cho phép. Workflow cần ghi data/state.json để chống trùng. Nếu nhánh mặc định được bảo vệ và chặn bot commit, cần cho phép workflow ghi state hoặc dùng repo cá nhân dành riêng cho bot.
- Repo → Actions → GameRadar → Run workflow → chọn `test-message` → Run workflow.
- Nếu cả Telegram và Discord nhận được tin ✅, chạy `dry-run` để xem dữ liệu, hoặc `scan` để gửi ưu đãi thật.
- Sau đó GitHub chạy tự động theo lịch phút 07, 37 mỗi giờ (UTC; vẫn là 30 phút). Không cần mở máy tính. Các lịch có thể chạy trễ/bỏ lượt. Repo public không hoạt động 60 ngày có thể bị tắt lịch tự động; vào Actions kích hoạt lại nếu cần.

**Không dán secrets trực tiếp vào config.json, workflow hoặc wishlist.json.** Nếu đã lỡ công khai token/URL, thu hồi và tạo lại token/webhook ngay. Tắt Actions nếu muốn dừng bot; xóa/rotate secret nếu không còn sử dụng.

## 6. Tùy chỉnh giá giảm và Wishlist

Chỉnh file `config.json` trên GitHub (hoặc local):
- `min_discount`: 50 mặc định sau nâng cấp nếu dùng cài đặt mặc định cũ; đổi 50, 80, 90, 95 theo sở thích.
- `notify_free`, `notify_sales`, `notify_history_low`, `notify_weekend`: bật/tắt từng loại; Wishlist vẫn có thể gửi khi đạt điều kiện.
- `stores`: tên cửa hàng hỗ trợ, mặc định Steam, Epic Games Store, GOG, Ubisoft Store. Phạm vi thực tế tùy nguồn và khu vực.
- `max_sales_per_run`: số sale tối đa gửi mỗi kênh mỗi lượt; miễn phí có giới hạn riêng `max_free_per_run`. Các mục chưa gửi có thể xuất hiện trong những lượt sau.
- `itad_deals_per_store`: giới hạn kết quả mỗi cửa hàng mỗi lượt (60, tối đa 200).
- `steam_featured_limit`: số item Steam nổi bật được kiểm tra (mặc định 12).
- `steam_weekend_checks`: số trang Steam tối đa mỗi lượt để kiểm tra Free Weekend (8 mặc định).
- `reminder_hours`: nhắc trước 24 giờ nếu nguồn có thời gian chính xác; 0 để tắt.
- `dedup_days`: thời gian chống gửi lại ưu đãi không đổi (30 ngày).
- `allow_other_currencies`: false mặc định, lọc VND; true hiển thị đúng tiền tệ gốc nếu nguồn trả loại khác.

Chỉnh `wishlist.json`:
```json
[
  {"steam_appid": 1593500, "name": "God of War", "min_discount": 60, "target_vnd": 250000},
  {"steam_appid": 1282100, "name": "REMNANT II", "min_discount": 50, "target_vnd": 300000}
]
```
GameRadar dùng App ID trong URL Steam (sau /app/). Nếu không có Steam App ID, có thể dùng tên chính xác (cần ITAD API key). Wishlist tối đa 30 mục. Xóa game không cần theo dõi khỏi file. Các ví dụ trên chỉ là mục theo dõi, không phải giá hiện tại. Giá mục tiêu chỉ được xét với VND. Không cần kết nối tài khoản Steam; bản này không tự đồng bộ Steam Wishlist.

## 6b. Các tuỳ chọn mới v0.2

Xem [UPGRADE-v0.2.md](UPGRADE-v0.2.md) để biết cách chỉnh số trang, lọc đánh giá/AAA, tách kênh và xuất lịch sử CSV. Bản cập nhật không bao gồm config.json, wishlist.json hoặc data/state.json; giữ nguyên những file có sẵn.

## 6c. Các tùy chọn mới v0.3

Xem [UPGRADE-v0.3.md](UPGRADE-v0.3.md) và config.v0.3.example.json. Bản update giữ nguyên config.json, wishlist.json và data/state.json hiện có.

## 7. Cấu trúc dự án

```text
GameRadar/
  .github/workflows/gameradar.yml    # Tự động chạy GitHub Actions
  gameradar/
    core.py                         # Mô hình ưu đãi, config, VND
    http.py                         # HTTP timeout/retry
    providers.py                    # GamerPower, ITAD, Steam
    steam_search.py                 # Steam Store Search phân trang
    smart.py                        # Điểm ưu đãi và liên kết SteamDB
    daily.py                        # Top 10 theo ngày và xác minh giá
    notify.py                       # Telegram/Discord
    state.py                        # Chống gửi trùng, lưu giá quan sát
    runner.py                       # Điều phối, lọc, CLI
    __main__.py
  tests/test_gameradar.py           # Test với fixture giả lập
  data/state.json                   # State, không xóa nếu không muốn báo lại
  config.json
  wishlist.json
  .env.example
  .gitignore
  run-windows.bat
  run-linux.sh
  README.md
```

## 8. Xử lý lỗi

| Lỗi | Cách xử lý |
| --- | --- |
| Telegram 401 | Token sai/hết hiệu lực; tạo lại nếu cần |
| Telegram 400/403 | Kiểm tra chat ID, gửi /start, quyền của bot |
| Discord 401/404 | Webhook sai hoặc bị xóa; tạo lại |
| ITAD 401/403 | Kiểm tra key, quyền/API terms |
| HTTP 429 | Dịch vụ giới hạn tốc độ; giảm số mục và đợi lượt sau |
| Không có ưu đãi VND | Nguồn không trả giá VN hoặc không đạt lọc; thử --dry-run; bật ngoại tệ nếu bạn chấp nhận |
| Git push state lỗi | Kiểm tra Workflow permissions/branch protection; sửa xong chạy lại; có thể báo trùng nếu state chưa lưu |
| Bot không gửi lần 2 | Bình thường nếu giá/ưu đãi không thay đổi; dùng --test-message để thử kết nối |

State được ghi ngay sau mỗi thông báo được xác nhận thành công và commit cuối workflow, kể cả khi một kênh lỗi. Không có bảo đảm exactly-once nếu runner mất kết nối giữa lúc gửi và ghi/push state, hoặc khi bạn chạy local đồng thời với GitHub. Hãy dùng một bộ chạy chính. Các secret không được lưu vào state; dấu vết giá và mã băm dedup ở repo public vẫn là dữ liệu công khai.

## 9. Giới hạn beta và nguồn

- Steam Search quét nhiều trang luân phiên; nguồn dự phòng vẫn gồm specials nổi bật và wishlist. Không bảo đảm toàn bộ Steam mỗi lượt.
- IsThereAnyDeal lấy tối đa số mục cấu hình trên mỗi cửa hàng; có thể thiếu deal sâu hơn trong danh sách.
- Lịch sử có nhãn ITAD chỉ khi dữ liệu source cùng tiền tệ và có giá thấp đã ghi nhận. Giá thấp cục bộ được lưu và thông báo khi có mức giá thấp thực sự so với lần quan sát trước, không coi là lịch sử toàn thị trường.
- Free Weekend phát hiện theo dấu hiệu rõ từ GamerPower và trang mua/chơi Steam. Không giả định badge giảm 100% là sở hữu vĩnh viễn. Nguồn Steam Store (JSON và HTML) không có cam kết ổn định; có thể thiếu sự kiện hoặc thay đổi cấu trúc. Game luôn miễn phí, DLC, loot, demo không phải mục tiêu quét.
- GamerPower có thể cung cấp giờ hết hạn không có múi giờ; chỉ hiển thị nguyên giờ nguồn, không tự giả định và không nhắc theo giờ không rõ. Quà tặng có thể giới hạn region/key.
- Các kiểm thử ngoại tuyến dùng fixture, không phải ưu đãi thật. Cần thử secrets trên repo của bạn để xác nhận gửi trực tiếp.

Nguồn: [GamerPower API](https://www.gamerpower.com/api-read) (gắn attribution vào mỗi thông báo), [ITAD API](https://docs.isthereanydeal.com/), [Steam](https://store.steampowered.com/), [Steamworks Free Weekends](https://partner.steamgames.com/doc/marketing/discounts/freeweekends), [Telegram Bot API](https://core.telegram.org/bots/api), [Discord Webhooks](https://docs.discord.com/developers/resources/webhook), [GitHub Actions billing](https://docs.github.com/en/actions/concepts/billing-and-usage) và [schedule](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule).

GameRadar là dự án độc lập, không liên kết với Valve, Steam, Discord, Telegram hay cửa hàng game.
