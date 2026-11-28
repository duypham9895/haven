CREATE TABLE IF NOT EXISTS sync_meta (
  id INTEGER PRIMARY KEY CHECK (id = 1),
  as_of TEXT NOT NULL,
  catalog_version TEXT NOT NULL,
  active_count INTEGER NOT NULL DEFAULT 0 CHECK (active_count >= 0),
  vanished_count INTEGER NOT NULL DEFAULT 0 CHECK (vanished_count >= 0),
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS cases (
  id TEXT PRIMARY KEY,
  slug TEXT,
  name TEXT NOT NULL,
  episode INTEGER,
  date TEXT,
  province TEXT,
  province_source TEXT CHECK (province_source IN ('seed', 'rule') OR province_source IS NULL),
  group_name TEXT,
  group_source TEXT CHECK (group_source IN ('seed', 'rule') OR group_source IS NULL),
  status TEXT NOT NULL CHECK (status IN ('active', 'vanished')),
  review INTEGER NOT NULL DEFAULT 0 CHECK (review IN (0, 1)),
  url TEXT,
  verified TEXT,
  lastmod TEXT,
  last_seen_run TEXT,
  updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_cases_status ON cases(status);
