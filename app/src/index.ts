import type { WorkerEnv } from "../cloudflare.config.js";
import { getCatalog } from "./db.js";
import { applySecurityHeaders } from "./security.js";

function json(
  body: unknown,
  status: number,
  options: { cacheControl?: string; extraHeaders?: Record<string, string>; bodyless?: boolean } = {},
): Response {
  const headers = new Headers({
    "Content-Type": "application/json; charset=utf-8",
    ...options.extraHeaders,
  });
  const res = new Response(options.bodyless ? null : JSON.stringify(body), { status, headers });
  return applySecurityHeaders(res, { cacheControl: options.cacheControl ?? "no-store" });
}

function etagMatches(headerValue: string | null, etag: string): boolean {
  if (!headerValue) return false;
  return headerValue
    .split(",")
    .map((part) => part.trim())
    .some((part) => part === "*" || part === etag || part === etag.replace(/^W\//, ""));
}

function logRequest(method: string, path: string, status: number, startedAt: number): void {
  console.log(
    JSON.stringify({
      event: "http_request",
      method,
      path,
      status,
      ms: Date.now() - startedAt,
    }),
  );
}

export async function handleRequest(request: Request, env: WorkerEnv): Promise<Response> {
  const startedAt = Date.now();
  const url = new URL(request.url);
  const path = url.pathname;
  const method = request.method.toUpperCase();

  let status = 500;
  try {
    if (path.startsWith("/api/")) {
      if (method !== "GET" && method !== "HEAD") {
        status = 405;
        return json(
          {
            code: "METHOD_NOT_ALLOWED",
            error:
              "Hệ thống chỉ phục vụ đọc danh mục công khai; sổ quyên góp cá nhân chỉ lưu trên trình duyệt của bạn.",
          },
          405,
          {
            extraHeaders: { Allow: "GET, HEAD" },
            bodyless: false,
          },
        );
      }

      if (path === "/api/catalog") {
        const payload = await getCatalog(env.DB);
        const etag = payload.version ? `W/"${payload.version}"` : null;
        const cacheControl = etag ? "public, max-age=300, stale-while-revalidate=600" : "no-store";

        if (etag && etagMatches(request.headers.get("If-None-Match"), etag)) {
          status = 304;
          return applySecurityHeaders(
            new Response(null, {
              status: 304,
              headers: { ETag: etag },
            }),
            { cacheControl },
          );
        }

        status = 200;
        return json(payload, 200, {
          cacheControl,
          extraHeaders: etag ? { ETag: etag } : undefined,
          bodyless: method === "HEAD",
        });
      }

      status = 404;
      return json({ code: "NOT_FOUND", error: "Không tìm thấy đường dẫn API." }, 404, {
        bodyless: method === "HEAD",
      });
    }

    const assetResponse = await env.ASSETS.fetch(request);
    status = assetResponse.status;
    const contentType = assetResponse.headers.get("Content-Type") || "";
    const isHtml =
      contentType.toLowerCase().includes("text/html") || path === "/" || path.endsWith(".html");
    return applySecurityHeaders(assetResponse, isHtml ? { cacheControl: "no-cache" } : {});
  } catch (error) {
    status = 500;
    console.error(
      JSON.stringify({
        event: "http_error",
        method,
        path,
        error: error instanceof Error ? error.message : String(error),
      }),
    );
    return json({ code: "INTERNAL_ERROR", error: "Có lỗi máy chủ khi xử lý yêu cầu." }, 500);
  } finally {
    logRequest(method, path, status, startedAt);
  }
}

export default {
  async fetch(request: Request, env: WorkerEnv): Promise<Response> {
    return handleRequest(request, env);
  },
} satisfies ExportedHandler<WorkerEnv>;
