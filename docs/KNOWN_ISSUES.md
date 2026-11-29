# Known Issues and Tech Debt

These were found while reading the code on 2026-11-03. Agents should **not** silently "fix" them as a side effect of an unrelated task. Raise them, or fix them in a dedicated change.

Severity: 🔴 high · 🟠 medium · 🟡 low

## Security

| # | Sev | Issue | Where | Suggested fix |
|---|---|---|---|---|
| S1 | 🟠 | **Partly fixed (2026-11-30):** `.env.gurudeb` is no longer tracked and `.env.*` is ignored. Its old values (`SECRET_KEY`, `POSTGRES_PASSWORD`, `GOOGLE_SECRET`) are **still in git history** and must be rotated. `backend/youtube_cookies.txt` is also still in history. | repo root | Rotate the secrets. Consider rewriting history (e.g. `git filter-repo`) once everyone has re-cloned. |
| ~~S2~~ | ✅ | Fixed 2026-11-30: `DEBUG` defaults to `False`; the backend refuses to start without `SECRET_KEY` when `DEBUG` is off. | `backend/ecommerce_api/settings.py` | — |
| ~~S3~~ | ✅ | Fixed 2026-11-30: CORS no longer allows all origins. Allowed: `CORS_ALLOWED_ORIGINS`, `CSRF_TRUSTED_ORIGINS`, `FRONTEND_URL`, `ADMIN_URL`, and https subdomains of `FRONTEND_URL`'s domain. Localhost only when `DEBUG`. | settings | — |
| ~~S4~~ | ✅ | Fixed 2026-11-30: `ALLOWED_HOSTS` is required when `DEBUG` is off (no default `*`). | settings | — |
| S5 | 🟠 | Admin JWTs live in `localStorage` (XSS-exposed). Refresh tokens don't rotate and aren't blacklisted. | `admin-dashboard/src/api/axiosConfig.js`, `SIMPLE_JWT` | Consider rotation and blacklist. Keep a strict dependency policy. |
| ~~S6~~ | ✅ | Fixed 2026-11-30: `initiate-payment` requires the order's owner (logged in) or staff; guest orders need the `tran_id` of their last attempt. | `orders/views.py` | — |
| S7 | 🟡 | Chat WebSocket code still `print`s to logs (`chat/middleware.py` now uses `logging`). | `chat/consumers.py`, `asgi.py` | Use `logging` at DEBUG level. |

## Multi-client and branding

| # | Sev | Issue | Where |
|---|---|---|---|
| B1 | 🟠 | "Sarker Shop" is hardcoded in the account email templates (`password_reset_email`, `verification_email`, `welcome_email`; order emails use `StoreConfiguration`) and in: `DEFAULT_FROM_EMAIL`, `SERVER_EMAIL`, `SPECTACULAR_SETTINGS.TITLE`, `REST_AUTH` cookie names, WebP EXIF artist, CORS and CSRF defaults. | `settings.py`, `utils/images.py` |
| B2 | 🟠 | Delivery charge rules are hardcoded for Kishoreganj. | `orders/models.py` `Order.get_delivery_charge` |
| B3 | 🟡 | The SSLCommerz fallback customer email uses `@gurudebenterprise.com`, and `BACKEND_URL` falls back to `gurudebenterprise.com`. | `orders/sslcommerz.py`, settings |
| B4 | 🟡 | The admin's axios fallback base URL is `https://sarker.shop`. | `admin-dashboard/src/api/axiosConfig.js` |

## Infra and CI

| # | Sev | Issue |
|---|---|---|
| I1 | 🟠 | `.github/workflows/deploy.yml` uses `docker-compose.dev.yml` and `docker-compose.prod.yml` and builds `./frontend`. None of these exist, so the workflow will fail. It is also Sarker-specific. |
| I2 | 🟡 | `BREVO_API_KEY` is used but not documented in `.env.example`. |
| I3 | 🟡 | The backend image installs Playwright and Chromium just to render invoice PDFs (`utils/pdf.py`), which makes the image much larger. A lighter PDF renderer would shrink it. |
| I4 | 🟡 | `backend/README.md` and `backend/docs/API_DOCUMENTATION.md` say the base URL is `/api`. Django has no such prefix (Nginx adds it). |

## Code quality

| # | Sev | Issue | Where |
|---|---|---|---|
| C1 | 🟡 | `payments` router is registered twice with different basenames. | `orders/urls.py` |
| C2 | 🟡 | `ProductViewSet` defines the queryset twice (class attribute and `get_queryset`). | `products/views.py` |
| C3 | 🟠 | Tests are stale and fail: `products`, `orders` and `accounts` tests call `/api/...` URLs (no such prefix), look up products by ID instead of slug, and pass divisions as strings. They also need Redis, or an in-memory channel layer, because signals broadcast. `api`, `chat`, `reviews` and `web` have placeholder tests only. There are no frontend tests. | `*/tests.py` |
| C4 | 🟡 | Order emails run as Celery tasks (`orders/tasks.py`), but account emails (verification, password reset, welcome) are still sent synchronously. | `accounts/adapters.py`, `accounts/views.py` |
| C5 | 🟡 | Several admin pages are built but their routes are commented out (Analytics, Overview, Insights, DataManagement, DevFeedback). | `admin-dashboard/src/App.jsx`, `Sidebar.jsx` |
| C6 | 🟡 | Duplicate location JSON files exist at both `backend/*.json` and `backend/data/*.json`. | |
| C7 | 🟡 | Stray files: `admin-dashboard/original_orders*.txt`, `backend/profile_fix_tasks.md`, `backend/products.json`. | |
