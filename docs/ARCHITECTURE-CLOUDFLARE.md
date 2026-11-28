# Kiến trúc Cloudflare Workers + D1 + Sổ cục bộ trên trình duyệt

Tài liệu này mô tả bản triển khai công khai của **Sổ đồng hành – Mái Ấm Gia Đình Việt** trên Cloudflare và GitHub Actions để tách hoàn toàn website lẫn lịch đồng bộ danh mục khỏi máy Mac cá nhân, đồng thời giữ kín tuyệt đối số tiền quyên góp của từng người dùng.

## Thành phần hệ thống

| Thành phần | Nơi chạy | Trách nhiệm |
|---|---|---|
| Giao diện tĩnh (`app/public/`) | Cloudflare Workers Static Assets (`runWorkerFirst: true`) | Phục vụ SPA tra cứu hoàn cảnh công khai, bộ lọc phân loại bằng AI và Sổ của tôi lưu hoàn toàn trong trình duyệt. |
| API đọc danh mục (`app/src/`) | Cloudflare Worker (`maiam-so-dong-hanh`) | Chỉ phục vụ `GET`/`HEAD /api/catalog` kèm ETag và `304`; chặn mọi phương thức ghi (`405`). Không có API lưu hay đọc khoản quyên góp. |
| Cơ sở dữ liệu (`app/migrations/0001_initial.sql`, `0002_case_context_fields.sql`) | 1 DB Cloudflare D1 (`maiam-so-dong-hanh-db`) | Hai bảng công khai `sync_meta` và `cases` (mã hồ sơ, tập, ngày, tỉnh, nhóm, ngữ cảnh an toàn đã lọc, trạng thái có STK, lý do đối chiếu). Không có bảng `donations`. |
| Quét danh mục hằng ngày (`scraper/sync_catalog.py`) | GitHub Actions (`sync-catalog.yml`, `09:40` giờ Việt Nam) | Quét các sitemap `hoancanh`, chuẩn hóa và suy luận ngữ cảnh an toàn, loại bỏ chuỗi STK/tên ngân hàng qua `scrub_text`, cập nhật bảng `cases` qua D1 REST API. |
| Sổ quyên góp cá nhân (`app/public/ledger.js`) | Trình duyệt từng người dùng (`IndexedDB`) | Lưu khoản ghi riêng trên từng thiết bị, đồng bộ giữa các tab bằng `BroadcastChannel`, hỗ trợ Xuất JSON, Nhập JSON (gộp hoặc thay thế) và Xóa sổ cục bộ. |

## Quy ước bảo mật, riêng tư và minh bạch

- **Ranh giới dữ liệu máy chủ**: D1 và Git không bao giờ lưu số tài khoản ngân hàng, chủ tài khoản, tên ngân hàng, toàn văn bài viết gốc hay số tiền quyên góp của người dùng. Mọi trường tóm tắt và ngữ cảnh đều qua bộ lọc `scrub_text` trước khi ghi D1.
- **Tách biệt sổ cá nhân (ai góp bao nhiêu chỉ người đó biết)**: Người dùng ẩn danh truy cập công khai chỉ xem được Tổng quan và Hoàn cảnh. Sổ của tôi lưu hoàn toàn trong `IndexedDB` của trình duyệt người dùng, không gửi lên máy chủ. Không tự đồng bộ giữa các thiết bị; giao diện ghi rõ điều này trên Trang chủ, Sổ của tôi, hộp thoại ghi khoản và hộp thoại Minh bạch dữ liệu ở chân trang.
- **Bảo mật HTTP**: Worker gắn `Content-Security-Policy`, `Permissions-Policy`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Cross-Origin-Resource-Policy: same-origin` và không bật CORS mở.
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

## Trình tự chuyển sang hạ tầng thật (chờ Duy duyệt)

1. Đẩy nhánh `feat/cloudflare-d1-app` và mở PR vào `main`.
2. Tạo DB D1 `maiam-so-dong-hanh-db`, áp lần lượt `0001_initial.sql` và `0002_case_context_fields.sql` lên bản remote, rồi nạp danh mục ban đầu một lần từ `state.json`.
3. Triển khai Worker `maiam-so-dong-hanh` công khai (`workers.dev`) và kiểm thử trên điện thoại thật.
4. Cấu hình tham số D1 cho workflow `sync-catalog.yml` trên GitHub và chạy thử `workflow_dispatch`.
