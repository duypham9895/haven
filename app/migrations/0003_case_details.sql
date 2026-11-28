CREATE TABLE IF NOT EXISTS case_details (
  case_id TEXT PRIMARY KEY REFERENCES cases(id) ON DELETE CASCADE,
  story_sha1 TEXT,
  story_points_json TEXT,
  priority_reason TEXT,
  holder_relation TEXT,
  coarsened_address TEXT,
  episode_cast TEXT,
  episode_url TEXT,
  youtube_id TEXT,
  image_url TEXT,
  detail_source TEXT CHECK (detail_source IN ('seed', 'rule', 'ai') OR detail_source IS NULL),
  last_seen_run TEXT,
  updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_case_details_source ON case_details(detail_source);
