# Security Policy

## Supported Versions

| Version | Supported |
|---------|-----------|
| 2.6.x   | ✅         |
| < 2.6   | ❌         |

## Reporting a Vulnerability

If you discover a security vulnerability, please **do not** open a public issue.

Instead, report it privately by emailing the maintainers (see the repository
owner's GitHub profile for contact details). Include:

- A description of the vulnerability and its potential impact
- Steps to reproduce (proof of concept if available)
- Any suggested fixes

We will acknowledge your report within a reasonable timeframe and work on a fix
before public disclosure.

## Scope Notes

This project is a local monitoring dashboard that reads log files and serves a
web interface. It performs no network calls except:

- Reading local log files (configured paths)
- Polling a local engine status endpoint (`--engine-url`, default
  `http://127.0.0.1:8083/v1/status`)

It does not transmit data to any external service. Be aware that:

- The web server binds to `0.0.0.0` by default. Restrict `--host` to a trusted
  interface or put it behind a reverse proxy / firewall in production.
- Log paths and the SQLite database may contain sensitive usage data; protect
  them with appropriate filesystem permissions.