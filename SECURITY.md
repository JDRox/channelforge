# Security checklist

Required by Joseph's permanent security rule (6 Dec 2026). The deploy gate
(`/opt/tessorra/bin/security-gate`) reads this file and refuses to ship unless
every check below says `PASS` or `N/A - <reason>`.
Format per line: `N. Name: STATUS - reason`  (STATUS = PASS | N/A | FAIL | TODO)

Last Claude security review (check 17): TODO (date + reviewer)

1. Row-level security: TODO - 
2. Auth on every API route: TODO - 
3. Server-side trust (prices, roles, user IDs): TODO - 
4. Rate limiting and login lockout: TODO - 
5. Input sanitising / XSS: TODO - 
6. Parameterized queries, no shell from input: TODO - 
7. CORS exact origins: TODO - 
8. HTTPS + HSTS + Full (strict): TODO - 
9. No IDOR: TODO - 
10. Debug off, no .env/.git/source maps served: TODO - 
11. CAPTCHA on public forms: TODO - 
12. Append-only admin log: TODO - 
13. Private storage buckets: TODO - 
14. Admin pages behind real auth: TODO - 
15. Vulnerable packages patched: TODO - 
16. File-upload checks: TODO - 
17. Claude security review: TODO - 
18. Security headers: TODO - 
19. Webhook signatures, constant-time: TODO - 
