# Security audit (R4)

Scope: Core API (`backend/aquascope`), the new `aquascope.ops` package, and the dashboard login flow. Evidence: `backend/tests/test_ops_security.py`
(38 tests), `test_ops_workflow.py::test_http_workflow_*`, `docs/final_evaluation/e2e_workflow.cjs` (Chrome, live Core). Nothing below is claimed without a test or a command.

## 1. Design
| Control | Implementation | Evidence |
|---|---|---|
| Authentication | `POST /api/auth/login` → signed JWT (HS256, `iss`, `exp`, `iat`, `jti`), default lifetime 30 min (`AQUASCOPE_TOKEN_TTL_MIN`). Every request re-checks the token's `jti` against the `sessions` table and the user's `active` flag | `test_logout_revokes_token_and_disable_user_ends_session`, `test_expired_token_rejected`, `test_token_signed_with_other_secret_or_alg_none_rejected` |
| Password storage | Argon2id (`argon2-cffi`, library-recommended parameters), minimum 12 characters, automatic rehash on login when parameters change. Verification always runs a hash comparison (a dummy hash for unknown users) | `test_passwords_are_argon2id_hashed_and_never_returned`, `test_short_password_and_bad_role_rejected`, `test_wrong_password_and_unknown_user_look_identical` |
| Authorisation | One middleware (`security.AuthMiddleware`) maps `(method, path)` to a permission; **no matching rule = 403 for everyone** (deny by default). Role is read from the database on each request, not from the token | permission matrix test (20 rows × roles), `test_role_comes_from_database_not_token` |
| Rate limiting | Login: 5 attempts/min per IP+username and 20/min per IP → **429 + `Retry-After`**. API: 600 requests/min per user (configurable) → 429 | `test_login_rate_limit_returns_429_with_retry_after`, `test_api_rate_limit_429` |
| Secrets | `AQUASCOPE_JWT_SECRET` (≥ 32 chars) from the environment; if unset a random per-install key is generated into `data/ops/jwt_secret.key` (git-ignored). **No default accounts**: the first admin is created only from `AQUASCOPE_ADMIN_USERNAME/PASSWORD`; others via `python -m aquascope.ops.cli create-user` or the admin API | `test_bootstrap_admin_only_from_environment`, `test_jwt_secret_too_short_refused` |
| Audit | `audit_log` table: user, role, UTC time, action, target, result, request id (`X-Request-ID`, echoed in responses). SQLite triggers make it append-only. Viewing: `GET /api/admin/audit`, **admin only**. Sensitive keys are redacted before storage | `test_audit_log_is_append_only`, `test_audit_never_contains_secrets`, `test_forbidden_is_audited_with_request_id` |
| Input validation | Pydantic models with `extra="forbid"` on every new route (no mass assignment), length limits, enum/regex checks; parameterised SQL everywhere | `test_mass_assignment_and_validation_rejected`, `test_sql_injection_in_login_and_history_is_inert` |
| CORS | Loopback origins only (3000, 5173, 4173), now registered outermost so 401/403/429 also carry CORS headers | `api.py` |
| Truth separation | Operator responses contain no ground truth; the reveal route needs the **role** (engineer/admin) **and** the facilitator key | matrix rows, `audit_api` (earlier audit) |

## 2. Permission matrix (source of truth: `security.PERMS` and `security.RULES`)
| Permission | Operator | Engineer | Admin |
|---|:-:|:-:|:-:|
| data:read (network, sensors, telemetry, benchmark, health-like reads) | ✔ | ✔ | ✔ |
| diagnosis:run | ✔ | ✔ | ✔ |
| scenario:create (inject faults / live sessions / Net1 runs) | ✘ | ✔ | ✔ |
| evaluation:run | ✘ | ✔ | ✔ |
| truth:reveal (hidden simulator state; also needs reveal key) | ✘ | ✔ | ✔ |
| alert:read, alert:acknowledge | ✔ | ✔ | ✔ |
| alert:resolve | ✘ | ✔ | ✔ |
| workorder:read, workorder:create, workorder:work (start/complete) | ✔ | ✔ | ✔ |
| workorder:assign, verify, close, cancel | ✘ | ✔ | ✔ |
| crew:manage, ingest:write | ✘ | ✔ | ✔ |
| history:read, report:read | ✔ | ✔ | ✔ |
| user:manage, audit:read | ✘ | ✘ | ✔ |
Additional business rule (not a role): the person who verifies a repair must differ from the person who recorded it complete (`service.verify`).

## 3. Threat checklist from the brief
| Threat | Result | Evidence |
|---|---|---|
| Authentication bypass (no token, malformed, forged signature, `alg=none`, expired, revoked) | Not possible in tests: all 401 | `test_no_token_is_401…`, `…alg_none_rejected`, `…expired…`, `…logout_revokes…` |
| Privilege escalation (operator → admin routes; role change via body) | 403; body cannot set role/id/active | matrix, `test_mass_assignment…` |
| Unauthorised access through alternate routes (`/api/live/*`, `/api/privileged/*`, Net1 routes, unknown method) | covered by deny-by-default; `DELETE`/`PUT` on unknown routes 403 even for admin | matrix rows `DELETE /api/ops/alerts/AL-X`, `PUT /api/city/network` |
| IDOR | **Not applicable by design** (single-tenant): any authenticated user can read any alert/work order/scenario their role may read. No per-user ownership exists | – |
| SQL injection | None found; all queries parameterised; injection strings tested | `test_sql_injection…` |
| Sensitive data in responses/logs | No `password_hash`, token or secret in any response or audit row; server log of the live run contains no credential strings (`grep -ci "password\|secret"` → 0) | tests above; manual log grep |
| Error handling | Typed JSON errors `{"error":{code,message,request_id}}`; unhandled exceptions return a generic 500 | `api.py` handlers |
| Rate-limit bypass / wrong status | Correct 429 with `Retry-After`; **per-process memory** (see limitations) | tests |
| Session invalidation | Logout revokes `jti`; disabling a user revokes all their sessions at once | test |

## 4. Not done / residual risk (honest list)
1. **No TLS.** The service binds loopback (compose publishes `127.0.0.1` only). Any remote use needs a TLS reverse proxy.
2. Rate limiter and token revocation checks use **one process**'s memory/DB: with several workers the limiter is per worker. SQLite WAL handles the DB; a multi-instance deployment needs Redis/Postgres.
3. Token kept in `sessionStorage` (readable by script on the page: an XSS would expose it). No refresh tokens, **no MFA, no self-service password change or reset**, no account lockout beyond the rate limit.
4. `/docs`, `/redoc` and `/openapi.json` are public (they reveal route names only).
5. The audit table is append-only at the SQL layer; someone with filesystem access to the DB file can still delete the file. No off-host copy or hash chaining.
6. **Auth is ON by default but is OFF for the existing test-suite and can be disabled with `AQUASCOPE_AUTH=off`** (needed by the unmodified AquaScope 3D app, which has no login). `/api/auth/me` reports `auth_enabled`, and a warning is logged at startup. With auth ON the 3D app cannot call the API: **unverified/unsupported**.
7. The pre-existing Net1 evidence log (`backend/data/audit/evidence.jsonl`) is not user-attributed; the new audit table covers the R4 events only.
8. No dependency vulnerability scan (`pip-audit`/`npm audit`) and no external penetration test were run.
9. Any authenticated user can read all simulated scenarios (no tenancy). Demo accounts used in verification were generated randomly and kept outside the repository.
