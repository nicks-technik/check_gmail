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

    Before creating credentials, you must configure the **OAuth consent screen**
    in Google Cloud Console — without it, the "Desktop app" option will not
    appear when you try to create an OAuth client ID:

    1.  Go to the [Google Cloud Console](https://console.cloud.google.com/).
    2.  Create a new project (or select an existing one).
    3.  In the left-hand menu, go to **APIs & Services → OAuth consent screen**.
    4.  Under **User type**, select **External** and click **Create**.
    5.  Fill in **App name**, **User support email**, and **Developer contact
        information** (your email). Click **Save and continue**.
    6.  On the **Scopes** step, click **Add or remove scopes**, select
        `.../auth/userinfo.email` and `.../auth/userinfo.profile`, click
        **Add**, then **Save and continue**.
    7.  On the **Test users** step, add your own email address and click
        **Save and continue**.
    8.  Go to **APIs & Services → Library**, search for **Gmail API**, click it,
        and click **Enable**.
    9.  Go to **APIs & Services → Credentials → Create credentials → OAuth client ID**.
    10. Under **Application type**, select **Desktop app**.
    11. Download the JSON and save it as `credentials.json` in the project root.
        *   Google downloads the file with a default name like
          `client_secret_XXXX.apps.googleusercontent.com.json` — rename it to
          `credentials.json`.

    If you don't see "Desktop app" in step 10, make sure you completed the OAuth
    consent screen steps above first. See the Gmail Move setup section for a
    detailed walkthrough with troubleshooting.

    Place the `credentials.json` file in the root of this project.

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

Before creating credentials, you must configure the **OAuth consent screen** in Google Cloud Console — without it, the "Desktop app" option will not appear when you try to create an OAuth client ID.

#### Prerequisite: Configure the OAuth consent screen

1.  Go to the [Google Cloud Console](https://console.cloud.google.com/).
2.  At the top of the page, click the **project selector** and choose a project (or click **NEW PROJECT**, give it a name, and click **Create**).
3.  In the left-hand menu, go to **APIs & Services → OAuth consent screen**.
4.  Under **User type**, select **External** and click **Create**.
5.  Fill in the required fields:
    *   **App name**: e.g. "Gmail Move"
    *   **User support email**: your email address
    *   **Developer contact information**: your email address
    *   Click **Save and continue**.
6.  On the **Scopes** step, click **Add or remove scopes**, search for and select:
    *   `.../auth/userinfo.email`
    *   `.../auth/userinfo.profile`
    *   Click **Add** and then **Save and continue**.
7.  On the **Test users** step, click **Add users** and add the email address(es) of the Google account(s) you will use (source and/or destination). Click **Save and continue**.
8.  Click **Back to dashboard**. The consent screen is now configured (it will show as "Testing" — that's fine for personal use).

Once the consent screen is set up, you can create OAuth client IDs.

#### 1. Source account credentials (reuse existing `credentials.json`)

The source account reuses the `credentials.json` file already used by `main.py`. If you haven't created it yet:

1.  In Google Cloud Console, go to **APIs & Services → Credentials**.
2.  Click **Create credentials → OAuth client ID**.
3.  Under **Application type**, select **Desktop app**.
    *   If you don't see "Desktop app" in the dropdown, make sure you completed the OAuth consent screen prerequisite above.
4.  Give it a name (e.g. "Gmail Move Source") and click **Create**.
5.  A dialog shows your client ID and client secret. Click **Download JSON**.
6.  Save the file as `credentials.json` in the project root.
    *   Google downloads the file with a default name like
      `client_secret_XXXX.apps.googleusercontent.com.json` — rename it to
      `credentials.json`.

#### 2. Destination account credentials (create `credentials_dest.json`)

You need a second OAuth 2.0 client ID for the destination Google account. It does **not** have to be the same Google Cloud project — you can use a different project or even a different Google account to create it:

1.  Go to the [Google Cloud Console](https://console.cloud.google.com/).
2.  At the top of the page, click the **project selector** and choose
    the project you want to use (or click **NEW PROJECT** to create
    one, then give it a name and click **Create**).
3.  If this is a new project, complete the **OAuth consent screen** prerequisite above for this project too.
4.  In the left-hand menu, go to **APIs & Services → Library**.
5.  Search for **Gmail API**, click it, and click **Enable**.
6.  In the left-hand menu, go to **APIs & Services → Credentials**.
7.  Click **Create credentials → OAuth client ID**.
8.  Under **Application type**, select **Desktop app**.
9.  Give it a name (e.g. "Gmail Move Destination") and click **Create**.
10. A dialog shows your client ID and client secret. Click **Download
    JSON** to save the file.
11. Rename the downloaded file to `credentials_dest.json` and place it
    in the project root.
    *   Google downloads the file with a default name like
      `client_secret_XXXX.apps.googleusercontent.com.json` — rename it to
      `credentials_dest.json`.

Repeat these steps if you ever need to regenerate the credentials
(e.g. after deleting `token_dest.json`).

#### Troubleshooting: I don't see "Desktop app"

*   **Missing OAuth consent screen**: You must complete the consent screen setup (steps above) before the "Desktop app" option appears.
*   **Wrong menu**: Make sure you're in **APIs & Services → Credentials**, not **IAM & Admin → Service Accounts**.
*   **Project selector**: Make sure you have a project selected at the top of the page — without a project, the Create credentials button may not show all options.
*   **Browser**: If the dropdown still doesn't show "Desktop app", try refreshing the page or using a different browser.
*   **Folder name in `.env`**: Do not put quotes around folder names like `[Gmail]/All Mail`. `imaplib` adds quotes automatically. Use `GMAIL_MOVE_SOURCE_FOLDER=[Gmail]/All Mail` (without quotes).

#### 3. Configure `.env`:

    ```bash
    cp .env.example .env
    ```

    Edit `.env` and set at minimum:

    - `GMAIL_MOVE_SOURCE_EMAIL` — source account address
    - `GMAIL_MOVE_DEST_EMAIL`   — destination account address

    All other Gmail Move options have sensible defaults.

#### 4. Authorize each account on first run:

    ```bash
    uv run gmail_move.py
    ```

    The script opens a browser window for each account to grant
    `https://mail.google.com/` scope (full IMAP access). Tokens are saved
    to `token_source.json` (source) and `token_dest.json` (destination).
    You will need to sign in to each Google account in the browser.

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

---

## Gmail Analyze (`gmail_analyze_duplicates.py`)

A third subprogram that analyzes two Gmail accounts for emails with the
same Message-ID, without moving or modifying anything. Use this before
running `gmail_move.py` to see how many messages already exist in both
accounts.

### What it does

1. Authenticates to both Gmail accounts via IMAP (imap.gmail.com:993).
2. Fetches all Message-IDs from the source All Mail folder.
3. Fetches all Message-IDs from the destination All Mail folder.
4. Compares the two sets and reports which Message-IDs exist in both
   accounts (cross-account duplicates).
5. Prints a summary: source count, destination count, duplicates, and
   messages that exist only in one account.

### When to use it

Run this before `gmail_move.py` to understand the overlap between your
two accounts. It tells you:

- How many messages are already in both accounts (skipped by the move)
- How many messages exist only in the source (would be moved)
- How many messages exist only in the destination

### Run

```bash
uv run gmail_analyze_duplicates.py
```

### Configuration

The analyze script reuses the `GMAIL_MOVE_SOURCE_*` and
`GMAIL_MOVE_DEST_*` environment variables from `.env`. Additional
logging options are available via `GMAIL_ANALYZE_LOG_*` (see
`.env.example`).