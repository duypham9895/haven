# Kiến trúc Cloudflare Workers + D1 + Sổ cục bộ trên trình duyệt

Tài liệu này mô tả bản triển khai công khai của **Sổ đồng hành – Mái Ấm Gia Đình Việt** trên Cloudflare và GitHub Actions để tách hoàn toàn website lẫn lịch đồng bộ danh mục khỏi máy Mac cá nhân, đồng thời giữ kín tuyệt đối số tiền quyên góp của từng người dùng.

## Thành phần hệ thống

| Thành phần | Nơi chạy | Trách nhiệm |
|---|---|---|
| Giao diện tĩnh (`app/public/`) | Cloudflare Workers Static Assets (`runWorkerFirst: true`) | Phục vụ SPA tra cứu hoàn cảnh công khai trên `https://haven.duypham.me` (`workersDev: false` để `IndexedDB` bám một origin duy nhất), trang chi tiết hồ sơ (ảnh nguồn `maiamgiadinhviet.vn` không gửi referrer), bộ lọc và Sổ của tôi lưu hoàn toàn trong trình duyệt. |
| API đọc danh mục (`app/src/`) | Cloudflare Worker (`maiam-so-dong-hanh` tại `haven.duypham.me`) | Phục vụ `GET`/`HEAD /api/catalog` và `GET`/`HEAD /api/cases/:id` kèm ETag, `304`, `400`, `404`; chặn mọi phương thức ghi (`405`). Không có API lưu hay đọc khoản quyên góp. |
| Cơ sở dữ liệu (`app/migrations/0001_initial.sql`, `0002_case_context_fields.sql`, `0003_case_details.sql`) | 1 DB Cloudflare D1 (`maiam-so-dong-hanh-db`) | Ba bảng công khai `sync_meta`, `cases` (danh mục, ngữ cảnh tổng quan an toàn) và `case_details` (các ý chính, lý do mức độ ưu tiên, vai trò người nhận hỗ trợ, địa bàn khái quát, MC/khách mời, link tập, YouTube ID, ảnh `og:image`). Không có bảng `donations`. |
| Quét danh mục & làm giàu hằng ngày (`scraper/sync_catalog.py`, `scraper/enrich_cloud.py`) | GitHub Actions (`sync-catalog.yml`, `09:40` giờ Việt Nam) | Quét các sitemap `hoancanh`, chuẩn hóa và suy luận ngữ cảnh dự phòng qua `classify.py`, gọi Gemini Interactions API (`gemini-3.5-flash-lite`, `store=False`) cho hồ sơ mới/thiếu/đổi `story_sha1` và tự động dự phòng sang OpenAI Responses API (`gpt-4.1-mini`, `store=False`) nếu Gemini quá hạn mức hoặc lỗi, loại bỏ chuỗi STK/ngân hàng/SĐT trước khi cập nhật D1. |
| Sổ quyên góp cá nhân (`app/public/ledger.js`) | Trình duyệt từng người dùng (`IndexedDB`) | Lưu khoản ghi riêng trên từng thiết bị, đồng bộ giữa các tab bằng `BroadcastChannel`, hỗ trợ Xuất JSON, Nhập JSON (gộp hoặc thay thế) và Xóa sổ cục bộ. |

## Quy ước bảo mật, riêng tư và minh bạch

- **Ranh giới dữ liệu máy chủ**: D1 và Git không bao giờ lưu số tài khoản ngân hàng, chủ tài khoản, tên ngân hàng, địa chỉ chi tiết số nhà/thôn/xóm/ấp, toàn văn bài viết gốc hay số tiền quyên góp của người dùng. Mọi trường tóm tắt và ngữ cảnh đều qua bộ lọc `scrub_text` và `coarsen_address` trước khi ghi D1.
- **Tách biệt sổ cá nhân (ai góp bao nhiêu chỉ người đó biết)**: Người dùng ẩn danh truy cập công khai chỉ xem được Tổng quan và Hoàn cảnh; trên `#case/<id>`, khối thống kê và khung lịch sử quyên góp ẩn hoàn toàn nếu trình duyệt chưa có khoản ghi nào cho hồ sơ đó. Sổ của tôi lưu hoàn toàn trong `IndexedDB` của trình duyệt người dùng, không gửi lên máy chủ. Không tự đồng bộ giữa các thiết bị; giao diện ghi rõ điều này trên Trang chủ, Sổ của tôi, hộp thoại ghi khoản và hộp thoại Minh bạch dữ liệu ở chân trang.
- **Bảo mật HTTP**: Worker gắn `Content-Security-Policy` (mở `img-src 'self' data: https://maiamgiadinhviet.vn` kết hợp `referrerpolicy="no-referrer"` trên thẻ ảnh), `Permissions-Policy`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Cross-Origin-Resource-Policy: same-origin` và không bật CORS mở.
- **Giới hạn D1 REST**: Mỗi câu lệnh `INSERT/UPDATE` gửi 1 dòng (30 tham số chuỗi `<= 100` giới hạn của D1), chia lô 50 lệnh mỗi request. Cập nhật `vanished` và `sync_meta` chỉ chạy sau khi mọi lô upsert thành công.

## Kiểm thử cục bộ

```bash
# 1. Kiểm thử bộ quét và bản mẫu
python3 -m unittest discover -s prototype -v
python3 -m unittest discover -s scraper -v

# 2. Kiểm thử TypeScript & Worker API
cd app
npm run typecheck
npm test

# 3. Dựng DB cục bộ và chạy E2E với Playwright
npm run dev -- --port 8788 --host 127.0.0.1
```

## Hạ tầng đang chạy (`haven.duypham.me` · repo `duypham9895/haven`)

1. Mã nguồn công khai tại `duypham9895/haven` (nhánh `main`, kiểm thử tự động qua GitHub Actions `ci.yml`).
2. DB D1 `maiam-so-dong-hanh-db` áp sẵn `0001_initial.sql`, `0002_case_context_fields.sql`, `0003_case_details.sql` và được đồng bộ hằng ngày qua workflow `sync-catalog.yml`.
3. Worker `maiam-so-dong-hanh` gắn custom domain `https://haven.duypham.me` (`workersDev: false` để Sổ cục bộ `IndexedDB` không bị tách giữa hai tên miền).
