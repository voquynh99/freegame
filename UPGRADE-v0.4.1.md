# GameRadar v0.4.1 — Quét toàn bộ Epic Games Store sale

## Cập nhật nhanh
- Giải nén ZIP, chép nội dung bên trong thư mục `GameRadar` vào gốc repo đang dùng. Ghi đè các file trùng tên; không tạo thư mục GameRadar lồng trong repo.
- Gói cập nhật không chứa `config.json`, `wishlist.json`, `data/state.json`, `.env` hay token. Giữ các file này và GitHub Secrets cũ. Không cần API key mới.
- Commit và push. Vào **Actions → GameRadar → Run workflow → epic-check** để kiểm tra Epic riêng, không gửi thông báo và không ghi state. Log sẽ hiển thị số trang, tổng số mục do Epic trả về, số game hợp lệ, số game đạt bộ lọc, trạng thái hoàn tất và vị trí tiếp theo.
- Nếu thành công, chọn **scan** để gửi thật như trước. Workflow tự chạy vào phút 7 và 37 mỗi giờ. Thời gian chờ tối đa của workflow tăng lên 24 phút vì quét nhiều trang hơn.

## Cách quét
- Giữ feed game miễn phí Epic hằng tuần để nhận game đúng thời hạn. Bổ sung danh mục công khai `Catalog.searchStore` của Epic (GraphQL tại store.epicgames.com, không cần đăng nhập).
- Gửi `country=VN`, `allowCountries=VN`, `onSale=true`, `category=games`, `comingSoon=false`. Lấy **từng trang 40 mục**, cho đến tổng số do API trả về. Không giới hạn cứng ở 60 hay 100 kết quả. Sắp xếp theo tên để phân trang ổn định.
- Quét tất cả mục sale trong danh mục games ở khu vực VN; chỉ chuyển game gốc và bản đầy đủ như Deluxe/Ultimate Edition thành thông báo. DLC, add-on, tiền tệ ảo, bundle, free-to-play không phải ưu đãi game gốc nên bỏ qua.
- Lấy giá thực theo tiền tệ Epic trả về (VND nếu cửa hàng trả VND), mức giảm thực, ảnh, đường dẫn cửa hàng và thời hạn chương trình nếu xác định được. Nếu không có slug tin cậy, dùng tìm kiếm trên Epic thay vì link sản phẩm giả.
- Giữ xác nhận Free to Keep khi cửa hàng có cửa sổ miễn phí đang hiệu lực. Nếu chỉ quan sát giá giảm 100% thì ghi cần kiểm tra quyền giữ game, không khẳng định vĩnh viễn. Nguồn miễn phí hàng tuần luôn được kiểm tra riêng.
- Tối ưu danh sách hot/AAA và khớp tên có ký hiệu ™/® hoặc hậu tố Edition. **Quét toàn bộ danh mục sale** không có nghĩa gửi mọi game lên kênh: mặc định chỉ gửi game hot/AAA giảm ít nhất **70%** (hoặc ngưỡng cao hơn đã cài).
- Khi mạng lỗi/rate limit hoặc chạy hết ngân sách thời gian, quét trả kết quả đã đọc và lưu vị trí tiếp theo vào state khi lượt chạy bình thường kết thúc. Không đánh dấu hoàn tất sai. Lần sau tiếp tục từ vị trí chưa quét, không gửi giá cũ trong cache. Nếu workflow bị hủy đột ngột trước lúc ghi state, an toàn hơn là quét lại từ vị trí đã lưu của lượt trước.
- Nếu quét đủ từ trang đầu đến cuối trong một lượt, dữ liệu cửa hàng Epic hiện tại được ưu tiên; không thêm sale Epic chưa được xác nhận chỉ vì xuất hiện trên ITAD. Nếu nguồn trực tiếp lỗi hoặc mới quét một phần, ITAD (nếu có API key) và feed miễn phí vẫn là nguồn dự phòng.
- Epic không công bố API danh mục storefront ổn định như một hợp đồng hỗ trợ bên thứ ba; nếu giao diện dữ liệu thay đổi, bot thử lại truy vấn giá tối giản. Nếu API ngừng hoạt động hoặc trả thiếu trang, log rõ lỗi và tiếp tục lượt sau. Không dùng token giả, không vượt qua giới hạn của Epic.

## Cấu hình (tự áp dụng vào config cũ)
Chỉ sửa khi muốn thay đổi mặc định, tham khảo `config.v0.4.1.example.json`:

```json
{
  "min_discount": 70,
  "epic_catalog_seconds": 480,
  "epic_catalog_page_limit": 0,
  "epic_sale_scope": "hot"
}
```

- `epic_catalog_seconds`: thời gian dự kiến tối đa dành cho Epic mỗi lượt, giây (15–900). Có thể vượt nhẹ vì chờ một yêu cầu đang chạy.
- `epic_catalog_page_limit`: 0 = không giới hạn số trang; số dương = tối đa số trang/lượt và tự tiếp tục lượt sau.
- `epic_sale_scope`: `hot` (mặc định) = game hot/AAA chọn lọc; `all` = gửi mọi game Epic đạt ngưỡng giảm 70%, không bỏ bộ lọc DLC. Steam vẫn lọc hot/AAA.
- `max_sales_per_run`: giữ giới hạn chống spam cũ (mặc định 20) theo kênh/lượt; việc quét không giới hạn bởi mức này. Deal còn chưa gửi có thể được xét lại ở lượt sau nếu còn đủ điều kiện.
- Lịch 30 phút của GitHub được giữ nguyên. Quét toàn danh mục mất vài phút tùy số deal/mạng. Nếu repo private, lưu ý hạn mức phút GitHub Actions của tài khoản để không phát sinh chi phí; cân nhắc tăng khoảng cách giữa các lượt quét hoặc giảm ngân sách quét. Không có khoản phí API Epic bổ sung trong mã nguồn này.
- Các thông báo Steam, Discord, Telegram, Wishlist, giá lịch sử, nhắc hết hạn và Daily Top Steam v0.4 tiếp tục hoạt động.

## Kiểm thử cục bộ
Chạy `python -m unittest discover -s tests -v`. Để kiểm tra dữ liệu Epic thật mà không gửi tin, dùng `python -m gameradar --epic-check` hoặc workflow `epic-check`. Các test dùng dữ liệu mô phỏng; nguồn live kiểm tra riêng.
