#!/usr/bin/env python3
"""Move emails from one Gmail account to another via IMAP with XOAUTH2.

Copies messages from a source Gmail account's All Mail folder to a
destination Gmail account's All Mail folder, verifies the copy arrived,
then expunges them from the source. Optionally monitors for messages
that reappear in the source after the move.
"""

import imaplib
import logging
import os
import sys
import time

from dotenv import load_dotenv
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow

load_dotenv()

# ---------------------------------------------------------------------------
# Configuration (from environment variables)
# ---------------------------------------------------------------------------
LOG_FILE = os.getenv("GMAIL_MOVE_LOG_FILE", "gmail_move.log")
LOG_LEVEL = os.getenv("GMAIL_MOVE_LOG_LEVEL", "INFO")
CONSOLE_LOG_LEVEL = os.getenv("GMAIL_MOVE_CONSOLE_LOG_LEVEL", "INFO")

# Source account (Account A — emails are moved FROM here)
# Reuses the project's existing credentials.json (same file as main.py).
SOURCE_EMAIL = os.getenv("GMAIL_MOVE_SOURCE_EMAIL")
SOURCE_CREDENTIALS = os.getenv("GMAIL_MOVE_SOURCE_CREDENTIALS", "credentials.json")
SOURCE_TOKEN = os.getenv("GMAIL_MOVE_SOURCE_TOKEN", "token_source.json")

# Destination account (Account B — emails are moved TO here)
DEST_EMAIL = os.getenv("GMAIL_MOVE_DEST_EMAIL")
DEST_CREDENTIALS = os.getenv("GMAIL_MOVE_DEST_CREDENTIALS", "credentials_dest.json")
DEST_TOKEN = os.getenv("GMAIL_MOVE_DEST_TOKEN", "token_dest.json")

# Behaviour toggles
DRY_RUN = os.getenv("GMAIL_MOVE_DRY_RUN", "false").lower() == "true"
VERIFY_DELAY_SECONDS = int(os.getenv("GMAIL_MOVE_VERIFY_DELAY_SECONDS", "300"))
FETCH_SLEEP = float(os.getenv("GMAIL_MOVE_FETCH_SLEEP", "0"))
PROCESS_SLEEP = float(os.getenv("GMAIL_MOVE_PROCESS_SLEEP", "0.1"))

# Full mail access is required for IMAP read/write via XOAUTH2
SCOPES = ["https://mail.google.com/"]
IMAP_HOST = "imap.gmail.com"
IMAP_PORT = 993


def _strip_quotes(value):
    """Strip surrounding quotes from an environment variable value.

    Users may have copied folder names with quotes from old examples.
    imaplib does not quote folder names automatically, so we add quotes
    explicitly when sending IMAP commands.
    """
    if value is None:
        return value
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
        return value[1:-1]
    return value


def _quote_folder(folder):
    """Quote a folder name for use in IMAP commands.

    IMAP mailbox names containing spaces or special characters must be
    enclosed in double quotes. imaplib does not do this automatically.
    """
    return f'"{folder}"'


# IMAP folders (Gmail uses "[Gmail]/All Mail" for the archive of all messages).
# Do not include quotes — imaplib adds them automatically.
SOURCE_FOLDER = _strip_quotes(os.getenv("GMAIL_MOVE_SOURCE_FOLDER", "[Gmail]/All Mail"))
DEST_FOLDER = _strip_quotes(os.getenv("GMAIL_MOVE_DEST_FOLDER", "[Gmail]/All Mail"))


# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
def setup_logging(log_file, file_log_level, console_log_level):
    """Sets up logging to both console (with colors) and a file."""
    log_format = "%(asctime)s - %(levelname)s - %(message)s"

    try:
        import coloredlogs
        coloredlogs.install(level=console_log_level, fmt=log_format)
    except ImportError:
        logging.basicConfig(level=console_log_level, format=log_format)

    root_logger = logging.getLogger()
    root_logger.setLevel(logging.DEBUG)

    file_handler = logging.FileHandler(log_file)
    file_handler.setLevel(file_log_level)
    file_handler.setFormatter(logging.Formatter(log_format))
    root_logger.addHandler(file_handler)


setup_logging(LOG_FILE, LOG_LEVEL, CONSOLE_LOG_LEVEL)
logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# OAuth2 credential helpers
# ---------------------------------------------------------------------------
def get_oauth_credentials(email, credentials_file, token_file, scopes):
    """Get OAuth2 credentials for an account, refreshing or re-authenticating.

    Mirrors the auth pattern used by main.py: load token.json, refresh if
    expired, fall back to the web OAuth flow, and persist the result.
    """
    creds = None
    if os.path.exists(token_file):
        creds = Credentials.from_authorized_user_file(token_file, scopes)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
            except Exception as exc:
                # Refresh failed (e.g. invalid_grant / revoked token).
                # Fall through to the full OAuth flow below.
                logger.warning(f"Token refresh failed for {email}: {exc}; re-authenticating...")
                creds = None
        if not creds or not creds.valid:
            if not os.path.exists(credentials_file):
                logger.error(
                    f"Credentials file '{credentials_file}' not found for {email}. "
                    "Create an OAuth 2.0 Desktop client in Google Cloud Console "
                    "and download it as credentials.json / credentials_dest.json."
                )
                sys.exit(1)
            flow = InstalledAppFlow.from_client_secrets_file(credentials_file, scopes)
            creds = flow.run_local_server(port=0)
        with open(token_file, "w") as token:
            token.write(creds.to_json())
        logger.info(f"Saved OAuth token for {email} to {token_file}")

    return creds


def list_folders(imap, account_label=""):
    """List all available IMAP folders for an account.

    Useful for debugging folder name issues.
    """
    typ, data = imap.list()
    if typ != "OK":
        logger.error(f"Cannot list folders for {account_label}")
        return []

    folders = []
    for item in data:
        if isinstance(item, bytes):
            item = item.decode("utf-8", errors="replace")
        # IMAP LIST response: (flags) delimiter "name"
        parts = item.split(' "', 1)
        if len(parts) == 2:
            name = parts[1].rstrip('"')
            folders.append(name)
        else:
            folders.append(item)

    logger.info(f"Available folders for {account_label}:")
    for f in sorted(folders):
        logger.info(f"  {f}")
    return folders


def xoauth2_string(email, access_token):
    """Build the XOAUTH2 authentication string for IMAP."""
    return f"user={email}\x01auth=Bearer {access_token}\x01\x01"


# ---------------------------------------------------------------------------
# IMAP connection
# ---------------------------------------------------------------------------
def connect_imap(account_label, email, credentials_file, token_file):
    """Connect to Gmail IMAP over SSL using XOAUTH2 authentication."""
    creds = get_oauth_credentials(email, credentials_file, token_file, SCOPES)

    # Ensure we hold a fresh access token for the SASL exchange
    if not creds.valid:
        creds.refresh(Request())

    logger.info(f"Connecting to IMAP for {account_label} ({email})...")
    imap = imaplib.IMAP4_SSL(IMAP_HOST, IMAP_PORT)
    auth_str = xoauth2_string(email, creds.token)
    typ, data = imap.authenticate("XOAUTH2", lambda x: auth_str)
    if typ != "OK":
        logger.error(f"IMAP authentication failed for {account_label}: {data}")
        sys.exit(1)
    logger.info(f"IMAP authenticated for {account_label}")
    return imap


# ---------------------------------------------------------------------------
# Message-ID helpers
# ---------------------------------------------------------------------------
def _parse_fetch_response(fetch_item):
    """Parse UID and Message-ID from a single IMAP FETCH response item.

    Returns (uid, message_id) or (None, None) if either cannot be found.
    """
    if not isinstance(fetch_item, tuple):
        return None, None

    # Combine all text parts for parsing
    parts = []
    for part in fetch_item:
        if isinstance(part, bytes):
            parts.append(part.decode("utf-8", errors="replace"))
        elif isinstance(part, str):
            parts.append(part)
    text = "\n".join(parts)

    uid = None
    msg_id = None

    for line in text.splitlines():
        line_stripped = line.strip()
        line_lower = line_stripped.lower()
        if line_lower.startswith("uid "):
            try:
                uid = int(line_stripped.split(None, 1)[1])
            except (IndexError, ValueError):
                pass
        elif line_lower.startswith("message-id:"):
            value = line_stripped.split(":", 1)[1].strip()
            msg_id = value.strip("<>")

    return uid, msg_id


# Batch size for FETCH requests — fetching 100 UIDs at once reduces
# IMAP round trips by ~100x compared to one FETCH per message.
FETCH_BATCH_SIZE = 100


def _try_select_folder(imap, folder):
    """Try to select a folder, attempting alternative name formats.

    Gmail IMAP folder names can vary. Tries:
    1. The folder name as-is (quoted)
    2. Without the [Gmail]/ prefix (e.g. "All Mail")
    3. With the [Gmail]/ prefix (e.g. "[Gmail]/All Mail")

    Returns (typ, folder_used) or (None, None) if all attempts fail.
    """
    # Try the exact folder name first
    for attempt_folder in {folder, folder.replace('[Gmail]/', ''), f'[Gmail]/{folder}'}:
        if not attempt_folder:
            continue
        typ, _ = imap.select(_quote_folder(attempt_folder))
        if typ == "OK":
            return typ, attempt_folder

    return None, None


def fetch_message_ids(imap, folder):
    """Return a dict mapping Message-ID -> UID for all messages in a folder."""
    typ, selected_folder = _try_select_folder(imap, folder)
    if typ != "OK":
        logger.error(f"Cannot select folder {folder}")
        return {}

    typ, data = imap.search(None, "ALL")
    if typ != "OK":
        logger.error(f"SEARCH ALL failed in {folder}")
        return {}

    uids = data[0].split() if data and data[0] else []
    logger.info(f"Found {len(uids)} messages in {folder}")

    message_ids = {}
    for i in range(0, len(uids), FETCH_BATCH_SIZE):
        batch = uids[i:i + FETCH_BATCH_SIZE]
        batch_str = ",".join(
            uid.decode() if isinstance(uid, bytes) else str(uid) for uid in batch
        )

        scanned = min(i + FETCH_BATCH_SIZE, len(uids))
        if scanned % 500 == 0 or scanned >= len(uids):
            logger.info(f"  Scanned {scanned}/{len(uids)} messages in {folder}...")

        # Request UID so we can map each Message-ID back to its UID
        typ, fetch_data = imap.uid(
            "FETCH", batch_str, "(UID BODY.PEEK[HEADER.FIELDS (MESSAGE-ID)])"
        )
        if typ != "OK":
            logger.warning(f"Batch FETCH failed for UIDs {batch_str[:50]}...")
            continue

        for item in fetch_data:
            uid, msg_id = _parse_fetch_response(item)
            if uid is not None and msg_id:
                message_ids[msg_id] = uid

        time.sleep(FETCH_SLEEP)

    logger.info(f"Collected {len(message_ids)} Message-IDs from {folder}")
    return message_ids


# ---------------------------------------------------------------------------
# Move logic
# ---------------------------------------------------------------------------
def move_messages(source_imap, dest_imap, dry_run=False):
    """Copy messages from source All Mail to dest All Mail, then expunge from source.

    Skips messages whose Message-ID already exists in the destination.
    Returns a tuple (moved_count, skipped_count, moved_uids).
    """
    logger.info("Fetching Message-IDs from destination (to detect duplicates)...")
    dest_ids = fetch_message_ids(dest_imap, DEST_FOLDER)

    logger.info("Fetching Message-IDs from source...")
    source_ids = fetch_message_ids(source_imap, SOURCE_FOLDER)

    to_move = {mid: uid for mid, uid in source_ids.items() if mid not in dest_ids}
    skipped = len(source_ids) - len(to_move)

    logger.info(
        f"Source: {len(source_ids)} messages, "
        f"already in destination: {skipped}, to move: {len(to_move)}"
    )

    if dry_run:
        logger.info("DRY RUN — no messages will be copied or deleted.")
        for mid in to_move:
            logger.info(f"  Would move Message-ID: {mid}")
        return 0, skipped, []

    moved_uids = []
    moved_count = 0

    for i, (msg_id, uid) in enumerate(to_move.items(), 1):
        logger.info(f"[{i}/{len(to_move)}] Copying Message-ID: {msg_id} (UID {uid})")

        # Step 1: COPY to destination
        typ, _ = source_imap.uid("COPY", uid, _quote_folder(DEST_FOLDER))
        if typ != "OK":
            logger.error(f"COPY failed for UID {uid}: skipping")
            continue

        # Step 2: Verify the copy arrived in destination
        time.sleep(PROCESS_SLEEP)
        typ, _ = dest_imap.select(_quote_folder(DEST_FOLDER))
        if typ != "OK":
            logger.error(f"Cannot re-select destination folder after copy")
            continue

        # Re-scan destination for this Message-ID
        new_dest_ids = fetch_message_ids(dest_imap, DEST_FOLDER)
        if msg_id not in new_dest_ids:
            logger.error(f"Copy verification failed — Message-ID {msg_id} not found in destination after COPY")
            continue

        # Step 3: Mark source message as Deleted
        typ, _ = source_imap.uid("STORE", uid, "+FLAGS", "(\\Deleted)")
        if typ != "OK":
            logger.error(f"STORE \\Deleted failed for UID {uid}")
            continue

        # Step 4: Expunge source folder
        typ, expunged = source_imap.expunge()
        if typ != "OK":
            logger.warning(f"EXPUNGE returned non-OK for source after UID {uid}: {expunged}")

        # Also expunge the All Mail folder specifically (Gmail keeps messages there)
        # We already selected All Mail as SOURCE_FOLDER, so one expunge covers it.
        # But select again to be safe in case the COPY changed the selected mailbox.
        typ, _ = source_imap.select(_quote_folder(SOURCE_FOLDER))
        if typ == "OK":
            source_imap.expunge()

        moved_uids.append(uid)
        moved_count += 1
        logger.info(f"  Moved and expunged UID {uid}")
        time.sleep(PROCESS_SLEEP)

    logger.info(f"Move complete: {moved_count} moved, {skipped} skipped (already in destination)")
    return moved_count, skipped, moved_uids


# ---------------------------------------------------------------------------
# Reappearance monitoring
# ---------------------------------------------------------------------------
def check_reappearance(source_imap, original_moved_uids):
    """Re-scan the source All Mail folder and report any messages that came back."""
    logger.info(
        f"Waiting {VERIFY_DELAY_SECONDS}s before reappearance check..."
    )
    time.sleep(VERIFY_DELAY_SECONDS)

    current_ids = fetch_message_ids(source_imap, SOURCE_FOLDER)
    reappeared = []

    for msg_id, uid in current_ids.items():
        # We can't easily map back to original UIDs after expunge, so report by Message-ID
        reappeared.append(msg_id)

    if reappeared:
        logger.warning(f"REAPPEARANCE DETECTED: {len(reappeared)} message(s) back in source All Mail:")
        for mid in reappeared:
            logger.warning(f"  {mid}")
    else:
        logger.info("No reappearance detected — source All Mail is clean.")

    return reappeared


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    """Orchestrate the Gmail-to-Gmail move via IMAP."""
    # Validate required config
    missing = []
    if not SOURCE_EMAIL:
        missing.append("GMAIL_MOVE_SOURCE_EMAIL")
    if not DEST_EMAIL:
        missing.append("GMAIL_MOVE_DEST_EMAIL")
    if missing:
        logger.error(f"Missing required environment variables: {', '.join(missing)}")
        logger.error("Copy .env.example to .env and fill in the GMAIL_MOVE_* values.")
        sys.exit(1)

    logger.info("=== Gmail Move starting ===")
    if DRY_RUN:
        logger.info("DRY RUN mode is enabled — no changes will be made.")

    # Connect to both accounts
    source_imap = connect_imap("source", SOURCE_EMAIL, SOURCE_CREDENTIALS, SOURCE_TOKEN)
    dest_imap = connect_imap("destination", DEST_EMAIL, DEST_CREDENTIALS, DEST_TOKEN)

    try:
        moved_count, skipped_count, moved_uids = move_messages(
            source_imap, dest_imap, dry_run=DRY_RUN
        )

        if not DRY_RUN and moved_count > 0 and VERIFY_DELAY_SECONDS > 0:
            reappeared = check_reappearance(source_imap, moved_uids)
            if reappeared:
                logger.warning(
                    f"Some messages reappeared. Investigate forwarding rules, "
                    f"third-party sync tools, or Gmail conversation threading."
                )

        logger.info("=== Gmail Move finished ===")
        logger.info(f"Moved: {moved_count}, Skipped (duplicates): {skipped_count}")

    finally:
        try:
            source_imap.logout()
            dest_imap.logout()
        except Exception:
            pass


if __name__ == "__main__":
    main()