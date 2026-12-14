# Security & Privacy Policy

## Privacy-by-Design (Zero Cloud / Zero Telemetry)

- **100 % Local Processing:** All weekly plans, schedules, posts, messages, PDFs, and scanned notes are analyzed strictly inside your own Home Assistant network via [`DKAnord/aula-local-engine`](https://github.com/DKAnord/aula-local-engine). Zero text is ever sent to external AI APIs or third-party servers.
- **100 % Read-Only toward Aula:** This integration only reads existing Aula integration entities and (when explicitly enabled by the user) read-only `GET` endpoints via `aula.api_call`. It never writes to Aula and never marks messages or posts as read.
- **Zero-PII Diagnostics & Logs:** Built-in HA Diagnostics (`diagnostics.py`) and engine `INFO` logs only report version numbers, counts, and timings — never child names, school names, or raw school text.
- **Optional Mobile Push Blueprints:** If you opt in to the included notification blueprints, Home Assistant dispatches push notifications via your configured `notify.mobile_app_*` service (which routes through Apple APNs or Google FCM via the Home Assistant Companion App). The core integration itself sends zero data outside your local network.

## Reporting a Vulnerability

Please report security issues privately via GitHub Security Advisories on `DKAnord/aula-smart-ha` rather than opening a public issue. Do not include personal student names, addresses, phone numbers, or real Aula tokens in bug reports.
