-- Drops the French/Egyptian mapping's columns, left over from the mapping retired in December
-- 2026 (Thoth is the only mapping). Nothing in the app reads them since PR 328. Safe to run more
-- than once.
--
-- BEFORE RUNNING THIS:
--   1. Make sure the site is running PR 328 or later (Render shows it live). Older code still
--      queries these columns and would show "needs an update" on every reading.
--   2. Take a Neon snapshot of the production branch (Backup & restore > Create snapshot).
--
-- Then run the lines below in Neon's SQL Editor on the production branch, and restart the web
-- service on Render (Manual Deploy > Restart service) so it reloads the card tables.

ALTER TABLE correspondences DROP COLUMN IF EXISTS hebrew_letter_french;
ALTER TABLE correspondences DROP COLUMN IF EXISTS path_or_sephira_french;
ALTER TABLE correspondences DROP COLUMN IF EXISTS attribution_french;
ALTER TABLE correspondences DROP COLUMN IF EXISTS french_path;
ALTER TABLE thoth_cards DROP COLUMN IF EXISTS french_number;

-- Check: this should return no rows.
SELECT table_name, column_name FROM information_schema.columns
WHERE table_schema = 'public' AND table_name IN ('correspondences', 'thoth_cards')
  AND column_name LIKE '%french%';
