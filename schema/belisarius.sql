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
  raw_json         TEXT NOT NULL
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
  tokenize = 'unicode61'
);

CREATE INDEX idx_entries_domain ON entries(domain);
CREATE INDEX idx_entries_kind ON entries(kind);
CREATE INDEX idx_entries_license ON entries(license);
CREATE INDEX idx_languages_language ON entry_languages(language);
CREATE INDEX idx_iface_iface ON entry_iface(iface);
CREATE INDEX idx_props_prop ON entry_props(prop);
CREATE INDEX idx_tags_tag ON entry_tags(tag);
CREATE INDEX idx_symbols_symbol ON entry_symbols(symbol);
