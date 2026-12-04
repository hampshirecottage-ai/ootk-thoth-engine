"""Database access: connection settings, card lookups and saving sessions."""
import os
import sys

import psycopg
from dotenv import load_dotenv
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from ootk.analysis import apply_card_solid, card_is_dignified, WITHHELD_MAX, withheld_summary

load_dotenv()

def env_int(name, default, minimum=1, maximum=None):
    """An integer setting from the environment. Unset or blank gives `default`; a value that
    isn't a whole number in range is reported on stderr and replaced by `default`, so one
    mistyped setting can't stop the app from starting (or, for WEB_THREADS=0 or
    DB_CONNECT_TIMEOUT=0, make it wait forever)."""
    raw = (os.getenv(name) or "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        value = None
    if value is None or value < minimum or (maximum is not None and value > maximum):
        limits = f"{minimum} or more" if maximum is None else f"{minimum} to {maximum}"
        print(f"[WARN] {name}={raw!r} is not a whole number from {limits}; using {default}.",
              file=sys.stderr)
        return default
    return value

# Seconds one query may run, including any wait for a lock (a migration holds one while it runs).
# Every query here takes milliseconds; without a limit a stuck save holds one of the web app's
# reading slots indefinitely, and a few of them stop every reading page.
DB_QUERY_TIMEOUT = env_int("DB_QUERY_TIMEOUT", 15)

def load_db_config():
    """Database connection settings from the environment (or .env), with local defaults."""
    return {
        "dbname": os.getenv("DB_NAME", "my_tarot_db"),
        "user": os.getenv("DB_USER", "postgres"),
        "password": os.getenv("DB_PASSWORD", ""),
        "host": os.getenv("DB_HOST", "localhost"),
        "port": env_int("DB_PORT", 5432, maximum=65535),
        # Seconds to wait for the server before giving up. Without it an unreachable host
        # holds a web request for minutes (about 130 s) before the visitor sees anything.
        "connect_timeout": env_int("DB_CONNECT_TIMEOUT", 10),
        # A database that goes silent after connecting (a dropped route, a host suspended
        # mid-query) would otherwise hold the request for about 15 minutes, until the operating
        # system gives up. Unacknowledged data fails after DB_QUERY_TIMEOUT seconds; an idle
        # wait for a reply is probed every 5 s and fails after two unanswered probes.
        "tcp_user_timeout": DB_QUERY_TIMEOUT * 1000,
        "keepalives": 1, "keepalives_idle": 5, "keepalives_interval": 5, "keepalives_count": 2,
    }

DB_CONFIG = load_db_config()


class DatabaseOutdated(RuntimeError):
    """The database lacks a column this code reads: a migration has not been run yet.
    Raised instead of exiting, so one request can't stop the web server."""

class CardNotFound(LookupError):
    """A card title with no thoth_cards row."""

def connect():
    """A connection whose queries give up after DB_QUERY_TIMEOUT seconds with
    psycopg.errors.QueryCanceled (an OperationalError). Set per session rather than through the
    `options` startup parameter, which connection poolers refuse."""
    conn = psycopg.connect(**DB_CONFIG, row_factory=dict_row)
    try:
        conn.autocommit = True          # so the setting lasts for the session, outside any transaction
        conn.execute(f"SET statement_timeout = {DB_QUERY_TIMEOUT * 1000}")
        conn.autocommit = False
    except BaseException:
        conn.close()
        raise
    return conn

def get_db_connection():
    """A connection for the CLI; a failure raises psycopg.OperationalError (cli.main prints it).
    The web app uses its own, which retries once while a sleeping database wakes."""
    return connect()

def fetch_all_cards(conn):
    with conn.cursor() as cur:
        cur.execute("SELECT card_id, title, arcana_type, key_scale FROM thoth_cards ORDER BY card_id ASC;")
        return cur.fetchall()

# Crowley's Thoth deck swaps two letters: the Emperor (Aries) goes to Tzaddi (28) and the
# Star (Aquarius) to Heh (15). thoth_cards.key_scale stores the Thoth layout, with the courts
# following their Majors (Queen of Wands on 28, Prince of Swords on 15). The Golden Dawn row of
# each letter (gd below, the swap undone) still gives the colours and the comparison letter.
# Thoth is the only mapping: the strict Golden Dawn and the French/Egyptian mappings were
# retired in December 2026.

def fetch_cards_correspondences(conn, titles):
    """Looks up the correspondences of many cards in one query; returns {title: row}.

    Titles with no thoth_cards row are simply absent from the result.

    Letter data (spatial type, Hebrew letter, path or Sephira, Yetziratic title) joins on the
    card's key_scale, the stored Thoth layout. thoth_hebrew_letter and gd_hebrew_letter are both
    returned, for the report's comparison line on the four swapped cards.

    What belongs to the card rather than the letter comes from the card: the attribution is
    thoth_cards.attribution (the Major's sign, planet or element, the pip's decan, the court's
    span), and the Platonic solid follows the card's element (analysis.apply_card_solid). That
    keeps the Thoth swap whole: the Emperor sits on Tzaddi but stays Aries, Fire and a
    Tetrahedron. The Liber 777 colour scales follow the sign too (the Golden Dawn row, where each
    letter keeps its sign), so the Emperor stays Scarlet and the Star Violet, as Thoth paints
    them. The cube edge follows the sign the same way: Crowley swapped the letters, not the
    zodiac, so the Emperor and the Queen of Wands (Aries) stay on the North-East edge and the
    Star and the Prince of Swords (Aquarius) on the Upper-South edge, where the Sefer Yetzirah
    puts their signs.
    """
    query = """
    SELECT
        tc.card_id,
        tc.title,
        tc.arcana_type,
        tc.suit,
        tc.number_or_rank,
        tc.key_scale,
        c.name AS path_or_sephira,
        COALESCE(c.hebrew_letter, 'N/A') AS hebrew_letter,
        c.hebrew_letter AS thoth_hebrew_letter,
        gd.hebrew_letter AS gd_hebrew_letter,
        COALESCE(tc.attribution, c.element_or_planet_or_sign) AS attribution,
        c.element_or_planet_or_sign AS element,
        gd.king_scale_color,
        gd.attributions ->> 'king_scale_hex' AS king_scale_hex,
        c.attributions,
        -- The other three Liber 777 colour scales come from the same row as the King Scale
        -- (the sign's), and the Yetziratic title from the row of the path the card is shown on.
        gd.key_scale AS colour_key_scale,
        gd.name AS colour_row_name,
        NULLIF(gd.attributions ->> 'queen_scale_colors', '...') AS queen_scale_color,
        NULLIF(gd.attributions ->> 'emperor_scale_colors', '...') AS prince_scale_color,
        NULLIF(gd.attributions ->> 'empress_scale_colors', '...') AS princess_scale_color,
        c.key_scale AS title_key_scale,
        c.name AS title_row_name,
        NULLIF(c.attributions ->> 'paths_of_sepher_yetzirah', '...') AS yetziratic_title,
        c.spatial_type,
        gd.spatial_dimension,
        tc.attribution AS card_attribution
    FROM thoth_cards tc
    CROSS JOIN LATERAL (SELECT CASE tc.key_scale WHEN 15 THEN 28 WHEN 28 THEN 15
                               ELSE tc.key_scale END AS key_scale) gd_ks
    LEFT JOIN correspondences c  ON c.key_scale = tc.key_scale
    LEFT JOIN correspondences gd ON gd.key_scale = gd_ks.key_scale
    WHERE tc.title = ANY(%(titles)s);
    """
    try:
        with conn.cursor() as cur:
            cur.execute(query, {"titles": list(titles)})
            rows = cur.fetchall()
    except psycopg.errors.UndefinedColumn as e:
        raise DatabaseOutdated(
            f"{e.diag.message_primary}. The database predates the correspondence fixes: "
            f"load database/schema.sql into a new database (see Update an existing database in docs/reference.md)") from e
    return {row["title"]: apply_card_solid(row) for row in rows}

def fetch_card_correspondences(conn, title):
    """One card's correspondences (see fetch_cards_correspondences), or None."""
    return fetch_cards_correspondences(conn, [title]).get(title)

def load_withheld(conn, deck, drawn_titles):
    """analysis.withheld_summary for a draw from `deck` (fetch_all_cards rows), or None."""
    if len(deck) - len(set(drawn_titles)) > WITHHELD_MAX:
        return None                       # skip the whole-deck query when nothing is listed
    rows = fetch_cards_correspondences(conn, [c["title"] for c in deck])
    return withheld_summary([rows[c["title"]] for c in deck if c["title"] in rows], drawn_titles)

def load_cards_data(conn, titles):
    """fetch_cards_correspondences with guards; returns rows in the order of `titles`.

    A title with no thoth_cards row raises CardNotFound instead of crashing later on card_data['title'].
    A card whose key_scale has no correspondences row is allowed through (its fields come back
    empty) but is flagged on stderr, so it never reaches the saved report unnoticed.
    Messages go to stderr so they don't land in a piped/saved report.
    """
    rows = fetch_cards_correspondences(conn, titles)
    loaded = []
    for title in titles:
        card_data = rows.get(title)
        if card_data is None:
            raise CardNotFound(f"No thoth_cards row found for '{title}'. Check the thoth_cards table.")
        if card_data.get("path_or_sephira") is None and card_data.get("king_scale_color") is None:
            print(f"[WARN] '{title}' (key_scale {card_data.get('key_scale')}) has no correspondences row; "
                  f"its path, attribution and geometry will be empty.", file=sys.stderr)
        loaded.append(card_data)
    return loaded

def load_report_by_link(conn, link):
    """(session_id, settings) of the web reading whose report link is `link`, or None.
    settings["saved_at"] is when it was saved.

    Links are random tokens stored in report_settings, so a report can't be found by
    counting through session numbers."""
    with conn.cursor() as cur:
        cur.execute("SELECT session_id, report_settings, created_at FROM tarot_sessions "
                    "WHERE report_settings->>'link' = %s;", (link,))
        row = cur.fetchone()
    if not row:
        return None
    return row["session_id"], dict(row["report_settings"], saved_at=row["created_at"])

def save_spread_session(conn, spread_name, query_prompt, notes, significator, spread_results,
                        dignity_matrix=None, report_settings=None):
    """Saves one reading and returns its session id, or None when the database refused it.
    `report_settings` (web readings) lets /report/<link> rebuild the report."""
    insert_session_query = """
    INSERT INTO tarot_sessions (operation_type, significator, notes, report_settings)
    VALUES (%s, %s, %s, %s)
    RETURNING session_id;
    """
    insert_spread_query = """
    INSERT INTO spread_pulls (session_id, spread_name, pull_order)
    VALUES (%s, %s, %s)
    RETURNING spread_id;
    """
    insert_pull_query = """
    INSERT INTO session_card_pulls (session_id, spread_id, card_id, position_index, is_dignified, notes)
    VALUES (%s, %s, %s, %s, %s, %s);
    """
    
    full_notes = f"Prompt: {query_prompt} | Notes: {notes}" if query_prompt and notes else (query_prompt or notes)
    
    try:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute(insert_session_query, ('OOTK', significator, full_notes,
                                                   None if report_settings is None else Jsonb(report_settings)))
                session_id = cur.fetchone()["session_id"]
                
                cur.execute(insert_spread_query, (session_id, spread_name, 1))
                spread_id = cur.fetchone()["spread_id"]
                
                cur.executemany(insert_pull_query, [
                    (
                        session_id,
                        spread_id,
                        item["card_data"]["card_id"],
                        item["position_number"],
                        card_is_dignified(idx, dignity_matrix),
                        item["position_name"]
                    )
                    for idx, item in enumerate(spread_results)
                ])
                    
        print(f"\n[SUCCESS] Session #{session_id} (Spread #{spread_id}) and {len(spread_results)} card pulls recorded to {DB_CONFIG.get('dbname', 'the database')}.")
        return session_id
    except Exception as e:
        print(f"\n[ERROR] Failed to record session to database: {e}")
        return None

def save_contact_message(conn, name, reply_to, body):
    """Saves a message from the contact form, unread. Returns its message_id."""
    with conn.transaction(), conn.cursor() as cur:
        cur.execute("INSERT INTO contact_messages (name, reply_to, body) VALUES (%s, %s, %s) "
                    "RETURNING message_id;", (name or None, reply_to or None, body))
        return cur.fetchone()["message_id"]

def unread_contact_messages(conn, days=None):
    """How many messages are unread; with `days`, only those sent in the last `days` days."""
    with conn.cursor() as cur:
        if days is None:
            cur.execute("SELECT count(*) AS n FROM contact_messages WHERE NOT is_read;")
        else:
            cur.execute("SELECT count(*) AS n FROM contact_messages WHERE NOT is_read "
                        "AND created_at > now() - make_interval(days => %s);", (days,))
        return cur.fetchone()["n"]

def weekly_usage(conn, weeks=8):
    """Counts for /admin/stats, one row per week (Monday 00:00 UTC), newest first, this week
    included: readings saved, journals started, readings filed in a journal, messages sent.
    Counts only; no question, journal text or message is read."""
    with conn.cursor() as cur:
        cur.execute(
            "WITH w AS (SELECT generate_series("
            "    date_trunc('week', now() AT TIME ZONE 'UTC') - (%s - 1) * interval '1 week',"
            "    date_trunc('week', now() AT TIME ZONE 'UTC'), interval '1 week') AS week) "
            "SELECT w.week::date AS week, "
            " (SELECT count(*) FROM tarot_sessions x WHERE x.created_at AT TIME ZONE 'UTC' >= w.week"
            "    AND x.created_at AT TIME ZONE 'UTC' < w.week + interval '1 week') AS readings, "
            " (SELECT count(*) FROM reading_journals x WHERE x.created_at AT TIME ZONE 'UTC' >= w.week"
            "    AND x.created_at AT TIME ZONE 'UTC' < w.week + interval '1 week') AS journals, "
            " (SELECT count(*) FROM reading_journal_entries x WHERE x.added_at AT TIME ZONE 'UTC' >= w.week"
            "    AND x.added_at AT TIME ZONE 'UTC' < w.week + interval '1 week') AS filed, "
            " (SELECT count(*) FROM contact_messages x WHERE x.created_at AT TIME ZONE 'UTC' >= w.week"
            "    AND x.created_at AT TIME ZONE 'UTC' < w.week + interval '1 week') AS messages "
            "FROM w ORDER BY w.week DESC;", (weeks,))
        return [dict(row) for row in cur.fetchall()]


def recent_spreads(conn, days=7):
    """[{spread, readings, picked}] for readings saved in the last `days` days, most used first.
    `picked` counts the hand-picked ones among them."""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT p.spread_name AS spread, count(*) AS readings, "
            "  count(*) FILTER (WHERE s.report_settings->>'draw_mode' = 'manual') AS picked "
            "FROM tarot_sessions s JOIN spread_pulls p ON p.session_id = s.session_id AND p.pull_order = 1 "
            "WHERE s.created_at >= now() - make_interval(days => %s) "
            "GROUP BY p.spread_name ORDER BY readings DESC, spread;", (days,))
        return [dict(row) for row in cur.fetchall()]


def drawn_readings(conn, days, leave_out_spread):
    """[{titles, significator}] for the shuffled web readings saved in the last `days` days, for
    the against-chance table: hand-picked readings, command-line readings (no settings) and
    `leave_out_spread` (Book T, whose read piles always hold the significator) are left out."""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT s.report_settings->>'significator_label' AS significator, "
            "  array_agg(c.title ORDER BY p.position_index) AS titles "
            "FROM tarot_sessions s "
            "JOIN session_card_pulls p ON p.session_id = s.session_id "
            "JOIN thoth_cards c ON c.card_id = p.card_id "
            "WHERE s.report_settings->>'draw_mode' = 'seed' "
            "  AND s.report_settings->>'spread_key' IS DISTINCT FROM %s "
            "  AND s.created_at >= now() - make_interval(days => %s) "
            "GROUP BY s.session_id;", (leave_out_spread, days))
        return [dict(row) for row in cur.fetchall()]


def list_contact_messages(conn, limit, offset=0):
    """(rows, total) for the admin Messages list, newest first, created_at in UTC."""
    with conn.cursor() as cur:
        cur.execute("SELECT count(*) AS total FROM contact_messages;")
        total = cur.fetchone()["total"]
        cur.execute("SELECT message_id, created_at AT TIME ZONE 'UTC' AS created_at, name, reply_to, "
                    "body, is_read FROM contact_messages "
                    "ORDER BY created_at DESC, message_id DESC LIMIT %s OFFSET %s;", (limit, offset))
        return [dict(row) for row in cur.fetchall()], total

def set_contact_message_read(conn, message_id, is_read):
    with conn.transaction(), conn.cursor() as cur:
        cur.execute("UPDATE contact_messages SET is_read = %s WHERE message_id = %s;",
                    (is_read, message_id))

def delete_contact_message(conn, message_id):
    with conn.transaction(), conn.cursor() as cur:
        cur.execute("DELETE FROM contact_messages WHERE message_id = %s;", (message_id,))

def list_sessions(conn, limit, offset=0):
    """(rows, total) for the admin Sessions list, newest first: created_at (UTC), question,
    spread and report link. Web readings keep the question in report_settings; command-line
    readings have no settings, so theirs is read back from notes ("Prompt: q | Notes: ...")
    and they have no link."""
    with conn.cursor() as cur:
        cur.execute("SELECT count(*) AS total FROM tarot_sessions;")
        total = cur.fetchone()["total"]
        cur.execute(
            "SELECT s.session_id, s.created_at AT TIME ZONE 'UTC' AS created_at, "
            "  CASE WHEN s.report_settings IS NULL "
            "       THEN NULLIF(regexp_replace(split_part(s.notes, ' | Notes: ', 1), '^Prompt: ', ''), '') "
            "       ELSE NULLIF(s.report_settings->>'topic', '') END AS question, "
            "  p.spread_name AS spread, s.report_settings->>'link' AS link "
            "FROM tarot_sessions s "
            "LEFT JOIN LATERAL (SELECT spread_name FROM spread_pulls "
            "                   WHERE session_id = s.session_id ORDER BY pull_order LIMIT 1) p ON true "
            "ORDER BY s.created_at DESC, s.session_id DESC LIMIT %s OFFSET %s;",
            (limit, offset))
        return [dict(row) for row in cur.fetchall()], total
