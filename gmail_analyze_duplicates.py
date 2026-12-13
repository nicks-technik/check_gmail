#!/usr/bin/env python3
"""Analyze two Gmail accounts for emails with the same Message-ID.

Connects to a source and destination Gmail account via IMAP with XOAUTH2,
fetches all Message-IDs from each account's All Mail folder, and reports
which Message-IDs exist in both accounts (cross-account duplicates).

This is read-only — no messages are moved, copied, or deleted.

Usage:
    uv run gmail_analyze_duplicates.py              # Summary only
    uv run gmail_analyze_duplicates.py --list       # List all duplicate Message-IDs
"""

import argparse
import logging
import os
import sys

from dotenv import load_dotenv

load_dotenv()

# Reuse the IMAP helpers from gmail_move.py
from gmail_move import (  # noqa: E402
    connect_imap,
    fetch_message_ids,
    list_folders,
)

# ---------------------------------------------------------------------------
# Configuration (from environment variables)
# ---------------------------------------------------------------------------
LOG_FILE = os.getenv("GMAIL_ANALYZE_LOG_FILE", "gmail_analyze.log")
LOG_LEVEL = os.getenv("GMAIL_ANALYZE_LOG_LEVEL", "INFO")
CONSOLE_LOG_LEVEL = os.getenv("GMAIL_ANALYZE_CONSOLE_LOG_LEVEL", "INFO")

# Source account
SOURCE_EMAIL = os.getenv("GMAIL_MOVE_SOURCE_EMAIL")
SOURCE_CREDENTIALS = os.getenv("GMAIL_MOVE_SOURCE_CREDENTIALS", "credentials.json")
SOURCE_TOKEN = os.getenv("GMAIL_MOVE_SOURCE_TOKEN", "token_source.json")
SOURCE_FOLDER = os.getenv("GMAIL_MOVE_SOURCE_FOLDER", "[Gmail]/All Mail")

# Destination account
DEST_EMAIL = os.getenv("GMAIL_MOVE_DEST_EMAIL")
DEST_CREDENTIALS = os.getenv("GMAIL_MOVE_DEST_CREDENTIALS", "credentials_dest.json")
DEST_TOKEN = os.getenv("GMAIL_MOVE_DEST_TOKEN", "token_dest.json")
DEST_FOLDER = os.getenv("GMAIL_MOVE_DEST_FOLDER", "[Gmail]/All Mail")

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
import coloredlogs  # noqa: E402

log_format = "%(asctime)s - %(levelname)s - %(message)s"
coloredlogs.install(level=CONSOLE_LOG_LEVEL, fmt=log_format)

root_logger = logging.getLogger()
root_logger.setLevel(logging.DEBUG)

file_handler = logging.FileHandler(LOG_FILE)
file_handler.setLevel(LOG_LEVEL)
file_handler.setFormatter(logging.Formatter(log_format))
root_logger.addHandler(file_handler)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    """Find emails with the same Message-ID in both accounts."""
    parser = argparse.ArgumentParser(
        description="Find emails with the same Message-ID in two Gmail accounts."
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="List every duplicate Message-ID to screen and log file.",
    )
    args = parser.parse_args()
    list_all = args.list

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

    logger.info("=== Gmail Duplicate Analyzer starting ===")
    logger.info("Mode: read-only — no messages will be moved or modified")
    logger.info(f"Source:      {SOURCE_EMAIL}")
    logger.info(f"Destination: {DEST_EMAIL}")
    if list_all:
        logger.info("Option: --list  (all duplicate Message-IDs will be printed)")

    # Connect to both accounts
    source_imap = connect_imap("source", SOURCE_EMAIL, SOURCE_CREDENTIALS, SOURCE_TOKEN)
    dest_imap = connect_imap("destination", DEST_EMAIL, DEST_CREDENTIALS, DEST_TOKEN)

    try:
        # List folders for debugging
        logger.info("\nListing available folders...")
        list_folders(source_imap, SOURCE_EMAIL)
        list_folders(dest_imap, DEST_EMAIL)

        # Fetch Message-IDs from destination first (for duplicate detection)
        logger.info(f"\nFetching Message-IDs from destination ({DEST_FOLDER})...")
        dest_ids = fetch_message_ids(dest_imap, DEST_FOLDER)
        logger.info(f"Destination: {len(dest_ids)} unique Message-IDs")

        # Fetch Message-IDs from source
        logger.info(f"\nFetching Message-IDs from source ({SOURCE_FOLDER})...")
        source_ids = fetch_message_ids(source_imap, SOURCE_FOLDER)
        logger.info(f"Source:      {len(source_ids)} unique Message-IDs")

        # Find intersection
        common_ids = set(source_ids.keys()) & set(dest_ids.keys())
        source_only = len(source_ids) - len(common_ids)
        dest_only = len(dest_ids) - len(common_ids)

        # Report summary
        logger.info("\n" + "=" * 60)
        logger.info("DUPLICATE ANALYSIS RESULTS")
        logger.info("=" * 60)
        logger.info(f"Source messages:      {len(source_ids)}")
        logger.info(f"Destination messages: {len(dest_ids)}")
        logger.info(f"Same in both:         {len(common_ids)}")
        logger.info(f"Source only:          {source_only}")
        logger.info(f"Destination only:     {dest_only}")
        logger.info("=" * 60)

        if common_ids:
            sorted_ids = sorted(common_ids)

            # Print ALL duplicate Message-IDs to screen and log
            print("\n" + "=" * 60)
            print("ALL DUPLICATE MESSAGE-IDS (same in both accounts)")
            print("=" * 60)
            print(f"Total duplicates: {len(sorted_ids)}\n")

            for i, mid in enumerate(sorted_ids, 1):
                line = f"  {i:4d}. {mid}"
                print(line)
                logger.info(line)

            print("=" * 60)
            print(f"End of duplicate list ({len(sorted_ids)} entries).")
            print("=" * 60 + "\n")

            logger.info(f"\nLogged all {len(sorted_ids)} duplicate Message-IDs above.")

            percentage = (len(common_ids) / len(source_ids)) * 100
            logger.info(f"\n{percentage:.1f}% of source messages already exist in destination.")

            if source_only > 0:
                logger.info(f"\n{source_only} message(s) in source are NOT yet in destination.")
                logger.info("These would be moved if you run gmail_move.py without dry-run.")
        else:
            logger.info("\nNo duplicate Message-IDs found between the two accounts.")

        logger.info("\n=== Gmail Duplicate Analyzer finished ===")

    finally:
        try:
            source_imap.logout()
            dest_imap.logout()
        except Exception:
            pass


if __name__ == "__main__":
    main()