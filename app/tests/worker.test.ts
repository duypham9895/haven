import { readdirSync, readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { beforeEach, describe, expect, it } from "vitest";
import type { WorkerEnv } from "../cloudflare.config.js";
import { handleRequest } from "../src/index.js";

const require = createRequire(import.meta.url);
const { DatabaseSync } = require("node:sqlite") as {
  DatabaseSync: new (path: string) => {
    exec(sql: string): void;
    prepare(sql: string): {
      run(...params: unknown[]): { changes: number; lastInsertRowid: number };
      get(...params: unknown[]): Record<string, unknown> | undefined;
      all(...params: unknown[]): Array<Record<string, unknown>>;
    };
  };
};

const HERE = dirname(fileURLToPath(import.meta.url));
const MIGRATIONS_DIR = resolve(HERE, "../migrations");
const MIGRATION_SQL = readdirSync(MIGRATIONS_DIR)
  .filter((name) => name.endsWith(".sql"))
  .sort()
  .map((name) => readFileSync(resolve(MIGRATIONS_DIR, name), "utf-8"))
  .join("\n");

class LocalD1PreparedStatement {
  private bound: unknown[] = [];

  constructor(
    private readonly db: InstanceType<typeof DatabaseSync>,
    private readonly sql: string,
  ) {}

  bind(...values: unknown[]): this {
    this.bound = values;
    return this;
  }

  async first<T = Record<string, unknown>>(colName?: string): Promise<T | null> {
    const row = this.db.prepare(this.sql).get(...this.bound);
    if (!row) return null;
    if (colName) return (row[colName] as T) ?? null;
    return row as T;
  }

  async all<T = Record<string, unknown>>(): Promise<{ results: T[]; success: true; meta: Record<string, unknown> }> {
    const rows = this.db.prepare(this.sql).all(...this.bound);
    return { results: rows as T[], success: true, meta: {} };
  }

  async run(): Promise<{ results: unknown[]; success: true; meta: { changes: number } }> {
    const info = this.db.prepare(this.sql).run(...this.bound);
    return { results: [], success: true, meta: { changes: Number(info.changes) } };
  }

  async raw(): Promise<unknown[]> {
    return this.db.prepare(this.sql).all(...this.bound);
  }
}

class LocalD1Database {
  public readonly rawDb: InstanceType<typeof DatabaseSync>;

  constructor() {
    this.rawDb = new DatabaseSync(":memory:");
    this.rawDb.exec("PRAGMA foreign_keys = ON;");
    this.rawDb.exec(MIGRATION_SQL);
  }

  prepare(sql: string): LocalD1PreparedStatement {
    return new LocalD1PreparedStatement(this.rawDb, sql);
  }

  async batch<T = unknown>(
    statements: LocalD1PreparedStatement[],
  ): Promise<Array<{ results: T[]; success: true; meta: Record<string, unknown> }>> {
    this.rawDb.exec("BEGIN");
    try {
      const out: Array<{ results: T[]; success: true; meta: Record<string, unknown> }> = [];
      for (const stmt of statements) {
        const isSelect = /^\s*select\b/i.test((stmt as unknown as { sql: string }).sql);
        if (isSelect) {
          out.push(await stmt.all<T>());
        } else {
          const r = await stmt.run();
          out.push({ results: [] as T[], success: true, meta: r.meta });
        }
      }
      this.rawDb.exec("COMMIT");
      return out;
    } catch (err) {
      this.rawDb.exec("ROLLBACK");
      throw err;
    }
  }
}

function seedCases(db: LocalD1Database): void {
  db.rawDb
    .prepare(
      `INSERT INTO sync_meta (id, as_of, catalog_version, active_count, vanished_count, updated_at)
       VALUES (1, '2026-11-28T02:40:00Z', 'v1', 2, 1, '2026-11-28T02:40:00Z')`,
    )
    .run();

  const insert = db.rawDb.prepare(
    `INSERT INTO cases (
       id, slug, name, episode, date, province, province_source, group_name, group_source,
       age, birth_year, address, parent_status, illness, need, need_detail, summary, priority, context_source,
       has_bank_info, review_reason, shared_case_note, account_count,
       status, review, url, verified, lastmod, last_seen_run, updated_at
     ) VALUES (?, ?, ?, ?, ?, ?, 'seed', ?, 'seed', ?, ?, ?, ?, ?, ?, ?, ?, ?, 'seed', ?, ?, ?, ?, ?, ?, ?, ?, ?, 'run-1', '2026-11-28T02:40:00Z')`,
  );
  insert.run(
    "101", "be-an", "Bé An", 10, "2026-10-01", "Đồng Tháp", "Mồ côi",
    12, null, "xã Mỹ An", "Mồ côi cha", "Mẹ bệnh tim", "Học phí", null, "Em An 12 tuổi sống với mẹ bệnh nặng.", 5,
    1, null, null, 1,
    "active", 0, "https://maiamgiadinhviet.vn/hoancanh/be-an/", "2026-11-28T02:40:00Z", "2026-10-01",
  );
  insert.run(
    "102", "be-binh", "Bé Bình", 11, "2026-10-02", null, "Bệnh hiểm nghèo",
    9, 2017, null, "Còn cả cha mẹ", "Suy thận", "Viện phí", "Chạy thận định kỳ", "Em Bình đang điều trị suy thận.", 4,
    0, "no_account", null, 0,
    "active", 1, "https://maiamgiadinhviet.vn/hoan-canh/be-binh/", "2026-11-28T02:40:00Z", "2026-10-02",
  );
  insert.run(
    "103", "cu-hoa", "Cụ Hoa", 5, "2023-05-01", "Nghệ An", "Nghèo khó",
    null, null, null, null, null, "Sinh hoạt phí", null, null, 3,
    1, "trung_stk", "Bé An (tập 10)", 1,
    "vanished", 1, "https://maiamgiadinhviet.vn/hoancanh/cu-hoa/", "2026-11-20T02:40:00Z", "2023-05-01",
  );
}

function fakeAssets(): Fetcher {
  return {
    async fetch(input: RequestInfo | URL): Promise<Response> {
      const req = input instanceof Request ? input : new Request(input);
      const path = new URL(req.url).pathname;
      if (path === "/" || path === "/index.html") {
        return new Response("<!doctype html><html><body>OK</body></html>", {
          status: 200,
          headers: { "Content-Type": "text/html; charset=utf-8" },
        });
      }
      return new Response("Not Found", { status: 404 });
    },
  } as unknown as Fetcher;
}

describe("Public read-only catalog Worker API and privacy schema boundaries", () => {
  let db: LocalD1Database;
  let env: WorkerEnv;

  beforeEach(() => {
    db = new LocalD1Database();
    seedCases(db);
    env = {
      DB: db as unknown as D1Database,
      ASSETS: fakeAssets(),
    };
  });

  it("excludes any personal donations table from the D1 schema", () => {
    const tbl = db.rawDb
      .prepare("SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'donations'")
      .get();
    expect(tbl).toBeUndefined();
  });

  it("serves public GET/HEAD /api/catalog with stripped internal columns, ETag, and 304", async () => {
    const res = await handleRequest(new Request("https://app.example/api/catalog"), env);
    expect(res.status).toBe(200);
    expect(res.headers.get("ETag")).toBe('W/"v1"');
    expect(res.headers.get("Cache-Control")).toBe("public, max-age=300, stale-while-revalidate=600");
    expect(res.headers.get("X-Content-Type-Options")).toBe("nosniff");
    expect(res.headers.get("X-Frame-Options")).toBe("DENY");
    expect(res.headers.get("Referrer-Policy")).toBe("no-referrer");
    expect(res.headers.get("Permissions-Policy")).toContain("geolocation=()");
    expect(res.headers.get("Access-Control-Allow-Origin")).toBeNull();

    const payload = (await res.json()) as { mode: string; version: string; cases: Array<Record<string, unknown>> };
    expect(payload.mode).toBe("public");
    expect(payload.version).toBe("v1");
    expect(payload.cases).toHaveLength(3);
    expect(payload.cases[0]).not.toHaveProperty("slug");
    expect(payload.cases[0]).not.toHaveProperty("context_source");
    expect(payload.cases[0]).not.toHaveProperty("last_seen_run");
    expect(payload.cases[0]).toMatchObject({
      id: "101",
      age: 12,
      parentStatus: "Mồ côi cha",
      need: "Học phí",
      priority: 5,
      hasBankInfo: true,
      accountCount: 1,
    });
    expect(payload.cases[1]?.review).toBe(true);
    expect(payload.cases[1]?.hasBankInfo).toBe(false);
    expect(payload.cases[1]?.reviewReason).toBe("no_account");
    expect(payload.cases[2]?.sharedCaseNote).toBe("Bé An (tập 10)");

    const notModified = await handleRequest(
      new Request("https://app.example/api/catalog", {
        headers: { "If-None-Match": 'W/"v1"' },
      }),
      env,
    );
    expect(notModified.status).toBe(304);
    expect(notModified.headers.get("ETag")).toBe('W/"v1"');
    expect(await notModified.text()).toBe("");

    const headRes = await handleRequest(
      new Request("https://app.example/api/catalog", { method: "HEAD" }),
      env,
    );
    expect(headRes.status).toBe(200);
    expect(headRes.headers.get("ETag")).toBe('W/"v1"');
    expect(await headRes.text()).toBe("");
  });

  it("rejects all write methods with 405 and returns 404 on removed ledger/export endpoints", async () => {
    for (const tc of [
      { method: "POST", path: "/api/donations" },
      { method: "POST", path: "/api/catalog" },
      { method: "PUT", path: "/api/catalog" },
      { method: "DELETE", path: "/api/catalog" },
    ]) {
      const res = await handleRequest(
        new Request(`https://app.example${tc.path}`, { method: tc.method, body: "{}" }),
        env,
      );
      expect(res.status, `${tc.method} ${tc.path}`).toBe(405);
      expect(res.headers.get("Allow")).toBe("GET, HEAD");
      expect(res.headers.get("Cache-Control")).toBe("no-store");
    }

    for (const removed of ["/api/donations", "/api/export"]) {
      const res = await handleRequest(new Request(`https://app.example${removed}`), env);
      expect(res.status, removed).toBe(404);
      expect(res.headers.get("Cache-Control")).toBe("no-store");
    }
  });

  it("serves public static HTML with strict CSP, Permissions-Policy, and no-cache", async () => {
    const htmlRes = await handleRequest(new Request("https://app.example/"), env);
    expect(htmlRes.status).toBe(200);
    expect(htmlRes.headers.get("Cache-Control")).toBe("no-cache");
    expect(htmlRes.headers.get("Content-Security-Policy")).toContain("default-src 'self'");
    expect(htmlRes.headers.get("Permissions-Policy")).toContain("camera=()");
    expect(htmlRes.headers.get("Referrer-Policy")).toBe("no-referrer");
  });
});
