ALTER TABLE cases ADD COLUMN age INTEGER;
ALTER TABLE cases ADD COLUMN birth_year INTEGER;
ALTER TABLE cases ADD COLUMN address TEXT;
ALTER TABLE cases ADD COLUMN parent_status TEXT;
ALTER TABLE cases ADD COLUMN illness TEXT;
ALTER TABLE cases ADD COLUMN need TEXT;
ALTER TABLE cases ADD COLUMN need_detail TEXT;
ALTER TABLE cases ADD COLUMN summary TEXT;
ALTER TABLE cases ADD COLUMN priority INTEGER CHECK (priority BETWEEN 1 AND 5 OR priority IS NULL);
ALTER TABLE cases ADD COLUMN context_source TEXT CHECK (context_source IN ('seed', 'rule', 'ai') OR context_source IS NULL);
ALTER TABLE cases ADD COLUMN has_bank_info INTEGER NOT NULL DEFAULT 1 CHECK (has_bank_info IN (0, 1));
ALTER TABLE cases ADD COLUMN review_reason TEXT;
ALTER TABLE cases ADD COLUMN shared_case_note TEXT;
ALTER TABLE cases ADD COLUMN account_count INTEGER NOT NULL DEFAULT 0 CHECK (account_count >= 0);

CREATE INDEX IF NOT EXISTS idx_cases_priority ON cases(priority);
CREATE INDEX IF NOT EXISTS idx_cases_need ON cases(need);
