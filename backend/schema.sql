-- Runs automatically on startup (safe to run many times).
-- This is our storage + inverted index.
create table if not exists pages (
  id         bigserial primary key,
  url        text unique not null,
  domain     text not null,
  title      text,
  content    text,
  fetched_at timestamptz not null default now(),
  -- tsvector = Postgres' built-in inverted-index representation.
  -- Title words get weight A (more important), body words weight B.
  tsv tsvector generated always as (
    setweight(to_tsvector('english', coalesce(title, '')), 'A') ||
    setweight(to_tsvector('english', coalesce(content, '')), 'B')
  ) stored
);

-- GIN index: word -> list of rows containing it (the inverted index).
create index if not exists pages_tsv_idx on pages using gin (tsv);
create index if not exists pages_domain_idx on pages (domain);
