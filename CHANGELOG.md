# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.1] - 2026-12-02

### Fixed

- Handle OAuth token refresh failures gracefully by falling through to
  the full OAuth flow instead of crashing with `RefreshError`.
- Guard against missing `payload`, `headers`, and `sizeEstimate` in
  Gmail API responses so malformed messages are skipped instead of
  raising `KeyError`.

### Changed

- Fetch message metadata only (`format="metadata"` with
  `metadataHeaders=["Subject", "Date"]`) instead of the full message
  body, reducing API payload size and improving speed for large
  mailboxes.

## [0.1.0] - 2026-12-02

### Added

- Initial release of the Gmail duplicate email checker.
- OAuth2 authentication with token refresh and installed-app flow.
- Paginated fetching of all messages via the Gmail API.
- Duplicate detection based on matching subject, date, hour, and minute
  with differing message sizes.
- Colorized console logging and file logging, configurable via `.env`.
