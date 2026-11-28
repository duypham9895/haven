export interface CatalogCase {
  id: string;
  name: string;
  episode: number | null;
  date: string | null;
  province: string | null;
  group: string | null;
  age: number | null;
  birthYear: number | null;
  address: string | null;
  parentStatus: string | null;
  illness: string | null;
  need: string | null;
  needDetail: string | null;
  summary: string | null;
  priority: number | null;
  hasBankInfo: boolean;
  reviewReason: string | null;
  sharedCaseNote: string | null;
  accountCount: number;
  status: "active" | "vanished";
  review: boolean;
  url: string | null;
  verified: string | null;
}

export interface CatalogPayload {
  mode: "public";
  asOf: string | null;
  version: string | null;
  cases: CatalogCase[];
}

interface CaseRow {
  id: string;
  name: string;
  episode: number | null;
  date: string | null;
  province: string | null;
  group_name: string | null;
  age: number | null;
  birth_year: number | null;
  address: string | null;
  parent_status: string | null;
  illness: string | null;
  need: string | null;
  need_detail: string | null;
  summary: string | null;
  priority: number | null;
  has_bank_info: number;
  review_reason: string | null;
  shared_case_note: string | null;
  account_count: number;
  status: "active" | "vanished";
  review: number;
  url: string | null;
  verified: string | null;
}

interface SyncMetaRow {
  as_of: string;
  catalog_version: string;
  active_count: number;
  vanished_count: number;
}

export async function getCatalog(db: D1Database): Promise<CatalogPayload> {
  const [meta, rows] = await db.batch<SyncMetaRow | CaseRow>([
    db.prepare(
      "SELECT as_of, catalog_version, active_count, vanished_count FROM sync_meta WHERE id = 1",
    ),
    db.prepare(
      `SELECT id, name, episode, date, province, group_name,
              age, birth_year, address, parent_status, illness, need, need_detail, summary, priority,
              has_bank_info, review_reason, shared_case_note, account_count,
              status, review, url, verified FROM cases`,
    ),
  ]);

  const metaRow = (meta?.results?.[0] as SyncMetaRow | undefined) ?? null;
  const caseRows = (rows?.results ?? []) as CaseRow[];

  return {
    mode: "public",
    asOf: metaRow?.as_of ?? null,
    version: metaRow?.catalog_version ?? null,
    cases: caseRows.map((row) => ({
      id: row.id,
      name: row.name,
      episode: row.episode ?? null,
      date: row.date ?? null,
      province: row.province ?? null,
      group: row.group_name ?? null,
      age: row.age ?? null,
      birthYear: row.birth_year ?? null,
      address: row.address ?? null,
      parentStatus: row.parent_status ?? null,
      illness: row.illness ?? null,
      need: row.need ?? null,
      needDetail: row.need_detail ?? null,
      summary: row.summary ?? null,
      priority: row.priority ?? null,
      hasBankInfo: Boolean(row.has_bank_info),
      reviewReason: row.review_reason ?? null,
      sharedCaseNote: row.shared_case_note ?? null,
      accountCount: Number(row.account_count ?? 0),
      status: row.status,
      review: Boolean(row.review),
      url: row.url ?? null,
      verified: row.verified ?? null,
    })),
  };
}
