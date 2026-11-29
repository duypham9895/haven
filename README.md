# Sổ đồng hành · Mái Ấm Gia Đình Việt

Website tra cứu công khai các hoàn cảnh từ [maiamgiadinhviet.vn](https://maiamgiadinhviet.vn) và ghi chép khoản quyên góp cá nhân ngay trên trình duyệt, đang chạy tại [haven.duypham.me](https://haven.duypham.me).

Hệ thống tách biệt hẳn dữ liệu công khai với sổ tiền cá nhân. Danh mục hoàn cảnh nằm trên Cloudflare D1, còn các khoản bạn đã góp chỉ nằm trong `IndexedDB` của trình duyệt đang dùng, không gửi lên máy chủ.

## Ba màn hình sử dụng

- **Tổng quan (`#overview`)**: đếm số hồ sơ đang kêu gọi, số tập phát sóng, hồ sơ mới lên sóng trong 30 ngày gần nhất và nhóm ưu tiên mức 5. Khi trình duyệt đã có khoản ghi, thẻ tổng quan tự chuyển sang đếm *Mức 5 chưa góp* và tiến độ *Bạn đã đồng hành*. Bên dưới có biểu đồ theo năm đăng, phân bố theo nhu cầu / tình trạng cha mẹ / tỉnh thành / nhóm hoàn cảnh, 5 hoàn cảnh mới lên sóng, phân bổ mức ưu tiên và hộp *Minh bạch dữ liệu*.
- **Hoàn cảnh (`#cases`, `#case/<id>`)**: tìm kiếm có hoặc không dấu theo tên, mã bài, tóm tắt, bệnh tật và địa phương. Hỗ trợ lọc theo mức ưu tiên, nhu cầu, tình trạng cha mẹ, tỉnh thành, nhóm hoàn cảnh, tập, năm hoặc 30 ngày gần nhất, trạng thái (`Đang kêu gọi`, `Đã lưu trữ`, `Tất cả hồ sơ`), hồ sơ có STK nguồn và hồ sơ cần đối chiếu thêm. Trang chi tiết tải ảnh trực tiếp từ `maiamgiadinhviet.vn` (`referrerpolicy="no-referrer"`), hiển thị tóm tắt, các ý chính, tình trạng sức khỏe, mức ưu tiên kèm lý do, địa bàn khái quát, vai trò người nhận hỗ trợ, link bài gốc, link tập phát sóng hoặc YouTube và các hồ sơ cùng tập. Khối thống kê và lịch sử quyên góp trên trang chi tiết ẩn hoàn toàn nếu trình duyệt chưa có khoản nào cho hồ sơ đó.
- **Sổ của tôi (`#ledger`)**: lưu cục bộ trong `IndexedDB` (`maiam_so_dong_hanh_private_v1`) và đồng bộ giữa các tab cùng trình duyệt qua `BroadcastChannel`. Cho phép ghi khoản mới, hủy khoản đã nhập (giữ lại dòng để đối chiếu, không cộng vào tổng hiệu lực), lọc theo khoảng ngày hoặc hoàn cảnh, Xuất JSON, Nhập JSON (gộp hoặc thay thế, tối đa 5 MB) và Xóa sổ cục bộ.

## Kiến trúc hiện hành

| Thành phần | Nơi chạy | Vai trò |
|---|---|---|
| Giao diện tĩnh (`app/public/`) | Cloudflare Workers Static Assets (`runWorkerFirst: true`) | Phục vụ SPA, tài nguyên thương hiệu (logo SVG, favicon, `site.webmanifest`, `og-card.png`) và font Lora self-hosted. |
| API chỉ đọc (`app/src/`) | Cloudflare Worker `maiam-so-dong-hanh` | Cấu hình qua `app/cloudflare.config.ts` với `cf` CLI, gắn domain `https://haven.duypham.me` (`workersDev: false`, `previewUrls: false` để `IndexedDB` bám một origin duy nhất). |
| Cơ sở dữ liệu (`app/migrations/`) | Cloudflare D1 `maiam-so-dong-hanh-db` | Chứa 3 bảng công khai `sync_meta`, `cases`, `case_details` (qua 3 tệp migration `0001`–`0003`), không có bảng `donations`. |
| Quét & chuẩn hóa hằng ngày (`scraper/`) | GitHub Actions (`sync-catalog.yml`, `09:40` giờ Việt Nam) | Quét sitemap từ `maiamgiadinhviet.vn`, phân loại dự phòng qua `classify.py` và làm giàu ngữ cảnh qua `enrich_cloud.py` (Gemini Interactions API `gemini-3.5-flash-lite` với `store=False`, tự động dự phòng sang OpenAI Responses API `gpt-4.1-mini` với `store=False` khi quá hạn mức hoặc lỗi). |

## API chỉ đọc và bảo mật HTTP

Worker chỉ mở hai endpoint đọc công khai trong [app/src/index.ts](app/src/index.ts):

- `GET` / `HEAD /api/catalog`: trả danh mục hồ sơ và mốc thời gian đồng bộ kèm weak `ETag`, hỗ trợ `304 Not Modified` và `Cache-Control: public, max-age=300, stale-while-revalidate=600`.
- `GET` / `HEAD /api/cases/:id`: trả chi tiết mở rộng (`storyPoints`, `priorityReason`, `holderRelation`, `coarsenedAddress`, thông tin tập phát sóng, `youtubeId`, `imageUrl`, danh sách `sameEpisodeCases`) kèm `ETag`, trả `400` nếu mã sai định dạng và `404` nếu không tồn tại.
- Mọi phương thức ghi khác `GET` và `HEAD` trên `/api/*` đều bị chặn với mã `405`.

Tất cả phản hồi đi qua [app/src/security.ts](app/src/security.ts) gắn `Content-Security-Policy` (chỉ mở `img-src 'self' data: https://maiamgiadinhviet.vn`), `Permissions-Policy`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Cross-Origin-Resource-Policy: same-origin` và không bật CORS mở.

## Ranh giới riêng tư và chốt chặn đồng bộ

- **Không lưu dữ liệu nhạy cảm trên máy chủ**: Git, D1 và log không lưu số tài khoản ngân hàng, tên chủ tài khoản, tên ngân hàng, địa chỉ chi tiết (số nhà, thôn, xóm, ấp), toàn văn bài viết gốc hay khoản quyên góp của người dùng. Văn bản tóm tắt và địa bàn đi qua `scrub_text` và `coarsen_address` trong `scraper/` trước khi ghi D1. Khi muốn chuyển tiền, người dùng mở bài gốc trên `maiamgiadinhviet.vn` để đối chiếu số tài khoản.
- **Chốt chặn trong `scraper/sync_catalog.py`**:
  - Dừng ngay nếu sitemap thu được nhỏ hơn 98% số hồ sơ đang hoạt động trước đó (trừ khi chạy kèm `--bootstrap` cho DB rỗng).
  - Không cập nhật D1 nếu tỷ lệ trang tải lỗi vượt quá 2%.
  - Loại trang redirect sang bài khác hoặc trang lỗi/bảo trì không đủ dấu hiệu bài hoàn cảnh.
  - Kiểm tra trùng số tài khoản tạm thời trong RAM bằng khóa HMAC sinh ngẫu nhiên theo từng lượt chạy rồi hủy ngay, chỉ xuất cờ `review` và `review_reason` ra D1.
  - Chia lô ghi tối đa 50 câu lệnh mỗi request D1 REST (dưới giới hạn 100 tham số mỗi câu lệnh). Đánh dấu `vanished` cho bài bị gỡ và cập nhật `sync_meta` chỉ chạy sau khi toàn bộ lô upsert thành công.

## Cấu trúc kho mã nguồn

```text
app/                  Ứng dụng Cloudflare Worker (src/, public/, migrations/, tests/, cloudflare.config.ts)
scraper/              Bộ quét sitemap, phân loại quy tắc và làm giàu AI ghi lên D1 hoặc SQLite
.github/workflows/    CI kiểm thử PR/push (ci.yml) và lịch đồng bộ danh mục hằng ngày (sync-catalog.yml)
docs/                 Tài liệu kiến trúc Cloudflare, hướng dẫn prototype và mockup đối chiếu
prototype/            Bản mẫu chạy offline bằng Python thuần với dữ liệu giả lập hoặc state cục bộ
handoff/              Tài liệu bàn giao giao diện tham khảo
```

## Phát triển và kiểm thử cục bộ

Yêu cầu Node `22.23.0` (theo `app/.nvmrc`) và Python `3.11` trở lên.

```bash
# 1. Kiểm thử bộ quét cloud và bản mẫu Python
python3 -m unittest discover -s prototype -v
python3 -m unittest discover -s scraper -v

# 2. Kiểm thử TypeScript, Worker API và đóng gói tài nguyên
cd app
npm ci
npm run typecheck
npm test
npm run build
npx cf deploy --prebuilt --dry-run
```

Chạy máy chủ cục bộ để dùng thử hoặc chạy Playwright E2E (cần cài Playwright và Chrome):

```bash
cd app
npm run dev -- --port 8788 --host 127.0.0.1

# Ở terminal khác (từ thư mục gốc repo)
python3 app/tests/e2e_app.py --url http://127.0.0.1:8788/
```

Thử bộ quét vào SQLite cục bộ hoặc kiểm tra AI enrichment (cần `pip install -r scraper/requirements.txt` nếu bật `--enrich-ai` hoặc `--smoke-test`):

```bash
python3 scraper/sync_catalog.py --sqlite local.sqlite --bootstrap
python3 scraper/enrich_cloud.py --smoke-test
```

Chạy riêng bản mẫu offline không cần Cloudflare hay Node:

```bash
python3 prototype/serve.py
```

## CI và triển khai tự động

- **CI (`.github/workflows/ci.yml`)**: chạy trên mọi push và pull request, gồm `python-tests` (unittest cho `prototype/` và `scraper/`) và `worker-tests` (`npm ci`, `typecheck`, `test`, `build`, `cf deploy --prebuilt --dry-run`).
- **Đồng bộ dữ liệu (`.github/workflows/sync-catalog.yml`)**: chạy lúc 09:40 giờ Việt Nam mỗi ngày (`40 2 * * *` UTC) và hỗ trợ chạy tay qua `workflow_dispatch` với các tùy chọn `bootstrap`, `enrich_limit`, `smoke_ai`.
- **Cloudflare Workers Builds**: tự động chạy `npm run typecheck && npm test && npm run build` rồi `npx cf deploy --prebuilt` từ nhánh `main` (thư mục gốc `/app`) để cập nhật trực tiếp lên `https://haven.duypham.me`.

## Tài liệu liên quan

- [docs/ARCHITECTURE-CLOUDFLARE.md](docs/ARCHITECTURE-CLOUDFLARE.md): chi tiết kiến trúc Cloudflare Workers, D1 và ranh giới bảo mật.
- [docs/PROTOTYPE.md](docs/PROTOTYPE.md): hướng dẫn bản mẫu offline, các chỉ số và ảnh mockup desktop/mobile.
- [docs/README.md](docs/README.md): bản đề xuất Google Apps Script + Google Sheets ban đầu ngày 27/11/2026 (đã được thay thế bằng bản triển khai Cloudflare hiện tại).
