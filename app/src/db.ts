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

export interface RelatedEpisodeCase {
  id: string;
  name: string;
  group: string | null;
  province: string | null;
  need: string | null;
}

export interface CaseDetailPayload {
  caseId: string;
  storySha1: string | null;
  storyPoints: string[];
  priorityReason: string | null;
  holderRelation: string | null;
  coarsenedAddress: string | null;
  episodeCast: string | null;
  episodeUrl: string | null;
  youtubeId: string | null;
  imageUrl: string | null;
  detailSource: "seed" | "rule" | "ai" | null;
  updatedAt: string | null;
  sameEpisodeCases: RelatedEpisodeCase[];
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

interface CaseDetailJoinedRow {
  case_id: string;
  episode: number | null;
  case_updated_at: string;
  story_sha1: string | null;
  story_points_json: string | null;
  priority_reason: string | null;
  holder_relation: string | null;
  coarsened_address: string | null;
  episode_cast: string | null;
  episode_url: string | null;
  youtube_id: string | null;
  image_url: string | null;
  detail_source: "seed" | "rule" | "ai" | null;
  detail_updated_at: string | null;
}

interface SameEpisodeRow {
  id: string;
  name: string;
  group_name: string | null;
  province: string | null;
  need: string | null;
}

function parseStoryPoints(raw: string | null): string[] {
  if (!raw) return [];
  try {
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return parsed
      .map((item) => (typeof item === "string" ? item.trim() : ""))
      .filter((item) => item.length > 0)
      .slice(0, 6);
  } catch {
    return [];
  }
}

function sanitizeImageUrl(raw: string | null): string | null {
  if (!raw) return null;
  try {
    const u = new URL(raw);
    if (
      u.protocol !== "https:" ||
      u.hostname !== "maiamgiadinhviet.vn" ||
      u.username ||
      u.password ||
      u.port
    ) {
      return null;
    }
    if (/TRUY-CAP-HOA-SEN-HOME|thumb-magdv/i.test(u.pathname)) return null;
    return u.toString();
  } catch {
    return null;
  }
}

function sanitizeSourceUrl(raw: string | null): string | null {
  if (!raw) return null;
  try {
    const u = new URL(raw);
    if (
      u.protocol !== "https:" ||
      u.hostname !== "maiamgiadinhviet.vn" ||
      u.username ||
      u.password ||
      u.port
    ) {
      return null;
    }
    return u.toString();
  } catch {
    return null;
  }
}

export async function getCaseDetail(
  db: D1Database,
  caseId: string,
): Promise<CaseDetailPayload | null> {
  const [detailBatch] = await db.batch<CaseDetailJoinedRow>([
    db
      .prepare(
        `SELECT c.id AS case_id, c.episode, c.updated_at AS case_updated_at,
                d.story_sha1, d.story_points_json, d.priority_reason,
                d.holder_relation, d.coarsened_address, d.episode_cast,
                d.episode_url, d.youtube_id, d.image_url,
                d.detail_source, d.updated_at AS detail_updated_at
         FROM cases c
         LEFT JOIN case_details d ON d.case_id = c.id
         WHERE c.id = ?
         LIMIT 1`,
      )
      .bind(caseId),
  ]);

  const row = (detailBatch?.results?.[0] as CaseDetailJoinedRow | undefined) ?? null;
  if (!row) return null;

  let sameEpisodeCases: RelatedEpisodeCase[] = [];
  if (row.episode != null) {
    const [relatedBatch] = await db.batch<SameEpisodeRow>([
      db
        .prepare(
          `SELECT id, name, group_name, province, need
           FROM cases
           WHERE episode = ? AND id != ? AND status = 'active'
           ORDER BY name ASC
           LIMIT 12`,
        )
        .bind(row.episode, row.case_id),
    ]);
    sameEpisodeCases = ((relatedBatch?.results ?? []) as SameEpisodeRow[]).map((item) => ({
      id: item.id,
      name: item.name,
      group: item.group_name ?? null,
      province: item.province ?? null,
      need: item.need ?? null,
    }));
  }

  const youtubeId =
    row.youtube_id && /^[A-Za-z0-9_-]{11}$/.test(row.youtube_id) ? row.youtube_id : null;

  return {
    caseId: row.case_id,
    storySha1: row.story_sha1 ?? null,
    storyPoints: parseStoryPoints(row.story_points_json),
    priorityReason: row.priority_reason ?? null,
    holderRelation: row.holder_relation ?? null,
    coarsenedAddress: row.coarsened_address ?? null,
    episodeCast: row.episode_cast ?? null,
    episodeUrl: sanitizeSourceUrl(row.episode_url),
    youtubeId,
    imageUrl: sanitizeImageUrl(row.image_url),
    detailSource: row.detail_source ?? null,
    updatedAt: row.detail_updated_at ?? row.case_updated_at ?? null,
    sameEpisodeCases,
  };
}
