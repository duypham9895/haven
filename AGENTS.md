# MaiAmGiaDinhViet

Trước mỗi task trong project này, tìm trong danh mục skill ECC đã cài và đọc hướng dẫn của các skill phù hợp với mục tiêu. Áp dụng chúng vào công việc và dùng kết quả để kiểm chứng đầu ra. Quy ước này áp dụng cho nghiên cứu, thiết kế, lập trình, review và vận hành.

## Quy trình Ship & Deploy Cloudflare Worker (Standing Rule)

- Sau khi sửa code và kiểm thử cục bộ đạt (`npm run typecheck`, `npm test`, Python `unittest` và Playwright E2E khi chạm UI), tự động đẩy nhánh feature, mở PR vào `main`, gộp PR khi CI xanh và deploy lên Cloudflare Worker mà **không hỏi lại Duy để xác nhận deploy**.
- Project dùng `app/cloudflare.config.ts` (không thêm `wrangler.toml`/`wrangler.jsonc`): luôn dùng `cf` CLI (`npm run dev`, `npm run build`, `npm run deploy` / `npx cf deploy --prebuilt`), sau deploy phải kiểm chứng `curl -fsS` vào `https://haven.duypham.me/` và `/api/catalog`.
- Khi deploy từ máy cục bộ, nếu token trong env bị từ chối quyền Workers, dùng `env -u CLOUDFLARE_API_TOKEN npx cf deploy --prebuilt` để dùng hồ sơ `cf` OAuth đã xác thực sẵn. Khi có workflow `.github/workflows/deploy-worker.yml`, theo dõi run trên `main` sau khi gộp PR để xác nhận bản live đã cập nhật.
