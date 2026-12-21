-- Trackarr's database starts with the trigram extension, as Trackarr's own compose setup
-- starts it: its schema indexes torrent names with gist_trgm_ops, and without the
-- extension the schema push stops at that index.
CREATE EXTENSION IF NOT EXISTS pg_trgm;
