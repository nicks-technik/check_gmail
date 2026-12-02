# Check Gmail for Duplicate Emails

This program uses the Gmail API to identify duplicate emails with the same subject and timestamp but different sizes (due to varying attachments).

## Setup

1.  **Install `uv`:**

    ```bash
    pip install uv
    ```

2.  **Create a virtual environment:**

    ```bash
    uv venv
    ```

3.  **Activate the virtual environment:**

    ```bash
    source .venv/bin/activate
    ```

4.  **Install dependencies:**

    ```bash
    uv pip install .
    ```

5.  **Set up Gmail API credentials:**

    - Follow the instructions in the [Google Cloud documentation](https://developers.google.com/gmail/api/quickstart/python) to create a new project, enable the Gmail API, and download your `credentials.json` file.
    - Place the `credentials.json` file in the root of this project.

6.  **Configuration (Optional):**

    You can configure the script's behavior by creating a `.env` file in the project root. Copy the `.env.example` file and modify the values:

    ```bash
    cp .env.example .env
    ```

    Available options:

    - `LOG_FILE`: Path to the log file (default: `gmail_check.log`)
    - `LOG_LEVEL`: Logging level for the log file (e.g., `INFO`, `DEBUG`, `WARNING`, `ERROR`) (default: `INFO`)
    - `CONSOLE_LOG_LEVEL`: Logging level for the console (e.g., `INFO`, `DEBUG`, `WARNING`, `ERROR`) (default: `INFO`)
    - `SCOPES`: Comma-separated Gmail API scopes (default: `https://www.googleapis.com/auth/gmail.readonly`)
    - `FETCH_SLEEP`: Sleep duration in seconds between fetching email pages (default: `1`)
    - `PROCESS_SLEEP`: Sleep duration in seconds between processing individual emails (default: `0.1`)

## Usage

Run the program from the command line:

```bash
uv run main.py
```

The program will then:

1.  Authenticate with the Gmail API.
2.  Fetch your emails.
3.  Check for duplicates based on subject and time.
4.  Log the subject and date/time of any duplicates found.

---

## Gmail Move (`gmail_move.py`)

A second subprogram that moves emails from one Gmail account to another
over IMAP using OAuth2 (XOAUTH2) — the same token-based authorization as
`main.py`, no app passwords required.

### What it does

1. Authenticates to both Gmail accounts via IMAP (imap.gmail.com:993).
2. Lists all Message-IDs in the destination All Mail folder.
3. Lists all Message-IDs in the source All Mail folder.
4. Skips any message already present in the destination (duplicate detection by Message-ID).
5. Copies each remaining message to the destination, verifies it arrived,
   then marks it `\\Deleted` and expunges it from the source.
6. Optionally waits a configurable delay and re-scans the source to detect
   messages that reappear after the move.

### Setup

1.  **Create two OAuth 2.0 client IDs** in Google Cloud Console
    (Desktop app type), one per Google account. Download each as JSON:

    - `credentials_source.json` — for the account you move **from**
    - `credentials_dest.json`   — for the account you move **to**

2.  **Configure `.env`**:

    ```bash
    cp .env.example .env
    ```

    Edit `.env` and set at minimum:

    - `GMAIL_MOVE_SOURCE_EMAIL` — source account address
    - `GMAIL_MOVE_DEST_EMAIL`   — destination account address

    All other Gmail Move options have sensible defaults.

3.  **Authorize each account** on first run:

    ```bash
    uv run gmail_move.py
    ```

    The script opens a browser window for each account to grant
    `https://mail.google.com/` scope (full IMAP access). Tokens are saved
    to `token_source.json` and `token_dest.json`.

### Dry run

Before moving any real emails, test with a dry run:

```bash
# In .env:
GMAIL_MOVE_DRY_RUN=true
```

The script will list what would be moved without copying or deleting anything.

### Reappearance monitoring

After moving, the script waits `GMAIL_MOVE_VERIFY_DELAY_SECONDS` (default 300s)
and re-scans the source All Mail folder. If messages reappear, it logs them
so you can investigate forwarding rules, third-party sync tools, or
Gmail conversation threading as the cause.

### Run

```bash
uv run gmail_move.py
```