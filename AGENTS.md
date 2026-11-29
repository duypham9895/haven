# MaiAmGiaDinhViet

Trước mỗi task trong project này, tìm trong danh mục skill ECC đã cài và đọc hướng dẫn của các skill phù hợp với mục tiêu. Áp dụng chúng vào công việc và dùng kết quả để kiểm chứng đầu ra. Quy ước này áp dụng cho nghiên cứu, thiết kế, lập trình, review và vận hành.

## Quy trình Ship & Deploy Cloudflare Worker (Standing Rule)

- Sau khi sửa code và kiểm thử cục bộ đạt (`npm run typecheck`, `npm test`, Python `unittest` và Playwright E2E khi chạm UI), tự động đẩy nhánh feature, mở PR vào `main`, gộp PR khi CI xanh và triển khai lên Cloudflare Worker mà **không hỏi lại Duy để xác nhận deploy**.
- Auto-deploy trên `main` chạy trực tiếp bằng **Cloudflare Workers Builds** (`maiam-so-dong-hanh`, liên kết `duypham9895/haven@main`, root `/app`, build `npm run typecheck && npm test && npm run build`, deploy `npx cf deploy --prebuilt`, dùng `app/.nvmrc` Node `22.23.0`). Sau khi gộp PR vào `main`, kiểm tra build mới nhất qua `cf builds` và kiểm chứng `curl -fsS` vào `https://haven.duypham.me/` và `/api/catalog`.
- Project dùng `app/cloudflare.config.ts` (không thêm `wrangler.toml`/`wrangler.jsonc`): luôn dùng `cf` CLI (`npm run dev`, `npm run build`, `npm run deploy` / `npx cf deploy --prebuilt`). Nếu cần deploy tay từ máy cục bộ mà token trong env bị từ chối quyền Workers, dùng `env -u CLOUDFLARE_API_TOKEN npx cf deploy --prebuilt` để dùng hồ sơ `cf` OAuth đã xác thực sẵn.
- **Tự chủ tối đa bằng CLI đã xác thực:** Trước khi kết luận bị chặn hoặc nhờ Duy thao tác trên dashboard, luôn kiểm tra toàn bộ khả năng của `cf` và `gh` CLI (như `cf builds workers`, `cf workers`, `gh`) để tự cấu hình và hoàn tất đến cùng.
