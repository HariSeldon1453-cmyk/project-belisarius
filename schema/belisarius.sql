-- Project Belisarius: normalized SQLite storage DDL (loaded by `belisarius build`)
PRAGMA foreign_keys = ON;

CREATE TABLE meta (
  key   TEXT PRIMARY KEY,
  value TEXT NOT NULL
);

CREATE TABLE entries (
  id               TEXT PRIMARY KEY,
  name             TEXT NOT NULL,
  kind             TEXT NOT NULL CHECK (kind IN ('external_library','external_tool','dataset_vectors')),
  domain           TEXT NOT NULL,
  license          TEXT NOT NULL,
  visibility       TEXT NOT NULL CHECK (visibility IN ('public','private')),
  spec_op          TEXT NOT NULL CHECK (length(spec_op) <= 160),
  spec_in          TEXT NOT NULL,
  spec_out         TEXT NOT NULL,
  spec_cost        TEXT NOT NULL,
  entry_json       TEXT NOT NULL,
  build_or_install TEXT NOT NULL,
  repo_url         TEXT,
  last_verified    TEXT NOT NULL,
  source_path      TEXT NOT NULL UNIQUE,
  raw_json         TEXT NOT NULL,
  core_path        TEXT CHECK (core_path IS NULL OR length(core_path) > 0),
  core_symbol      TEXT CHECK (core_symbol IS NULL OR length(core_symbol) > 0),
  source_tier      TEXT CHECK (source_tier IS NULL OR source_tier IN ('tier1_canonical','tier2_ecosystem','tier3_specialized')),
  -- status: dictionary API-drift status (pinned upstream API/license/symbol still matches source?).
  -- Strictly separate from Archimedes workflow run health.
  status           TEXT CHECK (status IS NULL OR status IN ('candidate','verified','degraded','quarantined','rejected')),
  version_pin      TEXT CHECK (version_pin IS NULL OR length(version_pin) > 0),
  license_checked_at TEXT CHECK (license_checked_at IS NULL OR license_checked_at GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
  role             TEXT CHECK (role IS NULL OR length(role) > 0),
  io_contract      TEXT CHECK (io_contract IS NULL OR length(io_contract) > 0),
  verified_by      TEXT CHECK (verified_by IS NULL OR verified_by IN ('direct_read','agent_relay'))
);

CREATE TABLE entry_languages (
  entry_id TEXT NOT NULL REFERENCES entries(id) ON DELETE CASCADE,
  language TEXT NOT NULL,
  PRIMARY KEY (entry_id, language)
);

CREATE TABLE entry_iface (
  entry_id TEXT NOT NULL REFERENCES entries(id) ON DELETE CASCADE,
  iface    TEXT NOT NULL CHECK (iface IN ('c_abi','cpp_lib','rust_crate','python_pkg','cli_pipe','smtlib2','json_vectors')),
  PRIMARY KEY (entry_id, iface)
);

CREATE TABLE entry_props (
  entry_id TEXT NOT NULL REFERENCES entries(id) ON DELETE CASCADE,
  prop     TEXT NOT NULL,
  PRIMARY KEY (entry_id, prop)
);

CREATE TABLE entry_tags (
  entry_id TEXT NOT NULL REFERENCES entries(id) ON DELETE CASCADE,
  tag      TEXT NOT NULL,
  PRIMARY KEY (entry_id, tag)
);

CREATE TABLE entry_symbols (
  entry_id TEXT NOT NULL REFERENCES entries(id) ON DELETE CASCADE,
  symbol   TEXT NOT NULL,
  PRIMARY KEY (entry_id, symbol)
);

CREATE VIRTUAL TABLE entries_fts USING fts5(
  id,
  name,
  domain,
  kind,
  languages,
  spec_op,
  spec_in,
  spec_out,
  spec_cost,
  props,
  iface,
  tags,
  symbols,
  entry_text,
  core_path,
  core_symbol,
  source_tier,
  role,
  io_contract,
  search_text,
  tokenize = 'porter unicode61 tokenchars ''_'''
);

CREATE INDEX idx_entries_domain ON entries(domain);
CREATE INDEX idx_entries_kind ON entries(kind);
CREATE INDEX idx_entries_license ON entries(license);
CREATE INDEX idx_languages_language ON entry_languages(language);
CREATE INDEX idx_iface_iface ON entry_iface(iface);
CREATE INDEX idx_props_prop ON entry_props(prop);
CREATE INDEX idx_tags_tag ON entry_tags(tag);
CREATE INDEX idx_symbols_symbol ON entry_symbols(symbol);
CREATE INDEX idx_entries_source_tier ON entries(source_tier);
CREATE INDEX idx_entries_status ON entries(status);

CREATE TABLE verbatim_records (
  id          TEXT PRIMARY KEY,
  source_path TEXT NOT NULL UNIQUE,
  body        TEXT NOT NULL,
  sha256      TEXT NOT NULL CHECK (length(sha256) = 64)
);

CREATE TABLE failure_patterns (
  model_slot  TEXT PRIMARY KEY CHECK (model_slot IN ('grok','claude','gpt','gemini','deepseek','other')),
  status      TEXT NOT NULL CHECK (status IN ('empty_ready','populated')),
  body        TEXT NOT NULL,
  source_path TEXT NOT NULL UNIQUE,
  sha256      TEXT NOT NULL CHECK (length(sha256) = 64)
);
