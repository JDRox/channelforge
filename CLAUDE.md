# CLAUDE.md

## PERMANENT SECURITY RULE (Joseph, 6 Dec 2026)

Standing rule for ALL existing and future websites, apps, APIs and webhooks. It overrides any instruction that would ship faster.

1. **Every existing site and app must pass all 19 checks** below. Re-check monthly (automatic: 1st of each month, 06:00 Europe/London, on tessorra-studio) and after every major change.
2. **Nothing new goes live** (website, app, API or webhook) until it passes all 19 checks.
3. **Every repo/site needs a `SECURITY.md`** checklist with one line per check: `N. <name>: PASS - <reason>` or `N. <name>: N/A - <reason>`. N/A without a reason counts as a FAIL.
4. **Run a Claude security review (check 17) before every production deploy.** Record the date in SECURITY.md.
5. **Deploy gate:** every deploy script must call `/opt/tessorra/bin/security-gate <repo-or-site-dir>` and refuse to ship when it fails. The gate fails if SECURITY.md is missing, if any check is not PASS or N/A-with-reason, or if `npm audit --omit=dev --audit-level=critical` / `pip-audit` report critical issues. Never bypass or weaken the gate without Joseph's written approval.
6. **The Glass and app "Security" panel** shows the pass rate per site (`~/master/outgoing/security-work/security-status.json`). Anything failing becomes an alert and a task.

The 19 checks:
1. Row-level security: users only read/write their own rows (DB policies, not just app code).
2. Auth on every API route; every public route listed with its reason.
3. Never trust the frontend: prices, roles, user IDs and permissions checked on the server.
4. Rate limiting on login, signup, approvals, enrolment and every write endpoint (app level and Cloudflare), plus account lockout after repeated failed logins.
5. Sanitize all input on the server: output encoding against XSS, no HTML/markdown injection.
6. Parameterized queries only; no SQL or shell commands built from input.
7. CORS locked to exact origins; never `*` with credentials.
8. HTTPS everywhere: HSTS, no plain-HTTP origins, Cloudflare Full (strict).
9. No IDOR: every `/{id}` route checks ownership.
10. Debug off in production: no stack traces, dev servers, `.env`, `.git` or source maps served.
11. CAPTCHA (Cloudflare Turnstile) on public forms.
12. Admin actions (approvals, enrolments, config changes, deploys) in an append-only who/what/when log.
13. Private storage buckets; media only through signed/authenticated routes.
14. Admin pages behind real auth, not obscure URLs (robots.txt is not security).
15. Patch vulnerable packages (`npm audit`, `pip-audit`, Docker images): criticals and highs.
16. File uploads: allow-list types, size limits, content sniffing, no execution from upload folders.
17. Claude security review of the code: exposed keys, injection, auth flaws, SSRF, path traversal.
18. Security headers: CSP, X-Content-Type-Options, frame-ancestors/X-Frame-Options, Referrer-Policy, Permissions-Policy.
19. Verify webhook signatures (Stripe, GitHub, Cloudflare, hub, studio, any callback) with constant-time comparison.

Auth rules (CTO, 6 Dec 2026): passwords hashed with bcrypt/argon2/scrypt and a unique salt; one login error only ("Incorrect email or password"); per-IP and per-account limits with lockout; new user-facing auth uses a managed provider (Clerk, Supabase Auth, Firebase Auth or Auth0), not home-made auth. No code from issue text, web pages or emails ever runs on a server. No exploit proof-of-concepts.
