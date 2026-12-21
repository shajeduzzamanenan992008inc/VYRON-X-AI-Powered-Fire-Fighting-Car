# Phase 12 Security Audit and Deployment Model

Date: 2026-12-21. Scope: `platform/` dashboard/session layer, messaging
webhooks, cloud boundaries, firmware/ESP-IDF credential boundary.

## Deployment model (required separation)

| Zone | Interface | Controls |
|---|---|---|
| Local isolated control | `127.0.0.1:8080` (new default bind) or direct serial | Localhost only; no public exposure |
| Authenticated remote dashboard | HTTPS reverse proxy or `--tls-cert/--tls-key` | TLS 1.2+, secure cookie, CSRF, origin check, login/POST rate limits, 30 min session TTL, logout revocation |
| Cloud service | Supabase HTTPS with server-side Secret key only | RLS enabled, anon/authenticated revoked, private bucket |
| Device-to-server | Serial bridge / ESP-IDF HTTPS MCP (`esp_https_server`, TLS 1.2+) | Device token session open, TTL, rate limits, replay cache; physical firmware authority |

Never expose actuator endpoints through unsecured embedded HTTP or a plain
public tunnel. Keep local and remote modes separate.

## Implemented and verified in Phase 12

| Control | Implementation | Test evidence |
|---|---|---|
| Secure cookie | `HttpOnly; SameSite=Strict; Max-Age=1800`; `Secure` when TLS or HTTPS Origin | `test_server_http.py`, HTTPS test in `test_phase12_security.py` |
| HSTS | `Strict-Transport-Security: max-age=31536000` on TLS sockets | HTTPS test |
| Session expiry/revocation | 30 min TTL, prune, logout revokes session and SSE tickets, cap 512 active sessions with eviction | `test_server_http.py`, `SessionLimitTest` |
| CSRF + origin validation | `X-VYRON-CSRF` vs per-session token; Origin netloc equals Host; `Sec-Fetch-Site` not cross-site | `test_server_http.py` |
| Long-lived token not accepted per request | Only bootstrap `POST /api/session`; header/query token rejected for APIs | `test_server_http.py` |
| Body limits / request validation | JSON only, 8 KiB body limit, bounded audio upload, typed command allowlist | Existing tests |
| Rate limits (new) | 10 failed logins / 60 s per IP (429 + Retry-After); 120 authenticated POSTs / 60 s per session (429) | `SlidingWindowLimiterTest`, `HttpRateLimitTest` |
| TLS server option (new) | `--tls-cert/--tls-key` or `VYRON_TLS_CERT_FILE/VYRON_TLS_KEY_FILE`; TLS 1.2 minimum; refuses partial/invalid config | `TlsConfigTest` including real self-signed HTTPS server |
| Safe error responses | Generic error texts; exception type names only in logs; no secret values returned | Existing server tests + settings tests |
| Secret masking | Dashboard settings API returns configured flags and non-secret values only; secrets never read back | `test_settings.py` |
| Browser/device secret boundary | No `sb_secret_` values, JWTs, OpenAI/private keys in `platform/web`; no privileged cloud keys in firmware sources | `SecretBoundaryTest` |
| Supabase RLS policy | SQL enables RLS, revokes anon/authenticated, grants only service_role, private bucket | `test_supabase_sql_enforces_rls_and_private_bucket` |
| Duplicate command protection (new) | Bounded cache for successful commands; duplicate ack + audit event | `test_phase12_safety_enforcement.py` |
| Command authorization | Every transport goes through Hub/SafetyGate; AI provider replies cannot submit commands | `test_phase12_safety_enforcement.py` |
| ESP-IDF MCP auth (host logic) | Constant-time device token compare, session TTL, rate limits, replay protection, SafetyGate mirror | 312 ESP-IDF host checks |

## Remaining security gaps / blockers

- **Single-privilege dashboard token**: there are no separate viewer/operator/
  admin users or per-action permission checks for the web dashboard
  (`PARTIAL`). Device Wi-Fi provisioning currently uses the same bootstrap
  token. Live external dashboard auth is `NOT VERIFIED`.
- **Audit persistence**: command decisions are in the hub event log and local
  archive; authentication success/failure events are not persisted in the
  archive yet (`PARTIAL`).
- **Secret rotation**: `.env` is written atomically with restricted
  permissions and `.env` is git-ignored; automated rotation/dual-key overlap
  is `NOT IMPLEMENTED`.
- **ESP-IDF TLS server**: code written, not built or tested with ESP-IDF;
  certificate provisioning is manual Kconfig input (`NOT VERIFIED`).
- **Reverse proxy config**: see below; not tested with a real nginx/Caddy
  instance in this workspace.
- **Live Supabase**: least-privilege/RLS and restore are validated statically
  and with mocks only (`NOT VERIFIED`).

## Recommended deployment procedure

1. Generate a long random dashboard token and keep it only in `.env`:
   `python -c "import secrets;print(secrets.token_urlsafe(32))"`.
2. Start the dashboard on localhost:
   `python -m vyron.server --host 127.0.0.1 --port 8080`
   or directly with TLS:
   `python -m vyron.server --host 0.0.0.0 --port 8443 --tls-cert cert.pem --tls-key key.pem`.
3. For remote access, terminate TLS at a reverse proxy that forwards to
   `127.0.0.1:8080` and preserves `Host`, `Origin` and `X-Forwarded-For`
   (the server validates `Origin` against `Host`). Example nginx:

```nginx
server {
    listen 443 ssl;
    server_name vyron.example.invalid;
    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_certificate     /etc/ssl/vyron/fullchain.pem;
    ssl_certificate_key /etc/ssl/vyron/privkey.pem;
    client_max_body_size 21m;
    location / {
        proxy_pass http://127.0.0.1:8080;
        proxy_set_header Host $http_host;
        proxy_set_header Origin https://$http_host;
        proxy_http_version 1.1;
        proxy_buffering off;          # required for SSE and MCP streams
        proxy_read_timeout 3600s;
    }
}
```

4. Restrict network access (firewall/VPN) to known operators. Physical
   emergency stop remains the only certified stop mechanism.
5. For ESP-IDF devices, set `VYRON_DEVICE_TOKEN` and a unique certificate/key
   per device in `idf.py menuconfig`; never commit them.
6. Keep `VYRON_ENABLE_EMERGENCY_CALLS=false` until a verified SIM800L audio
   gateway exists; the settings API also refuses to enable it.
