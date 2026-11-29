# Deploy Guide (step by step)

How to ship a change to a client's VPS, including the storefront submodule. For first-time server setup, environment variables and Nginx, see [DEPLOYMENT.md](DEPLOYMENT.md).

---

## 1. How the code is split

There are **two Git repos**:

| Repo | What it holds | Where it lives |
|---|---|---|
| Core repo (`drpython-ecommerce`) | Backend, admin dashboard, Docker and Nginx config | The project folder |
| Storefront repo (one per client, e.g. `Gurudev_theme`) | The client's shop website | `frontend/<client>/` inside the core repo (a **submodule**) |

The core repo does not store the storefront's files. It stores **a pointer to one exact storefront commit**. When you deploy, the server checks out the core code, then checks out the storefront commit that the pointer names.

So:

- If you change only backend or admin code, you push the core repo. The storefront stays as it is.
- If you change the storefront, you must push **the storefront repo first**, then commit the **updated pointer** in the core repo and push that. Otherwise the server never sees the new storefront commit.

```
storefront repo:   A ── B ── C   (you pushed C)
                             ▲
core repo pointer: ──────────┘   (commit "update storefront" so it points at C)
```

---

## 2. On your computer: get a change ready

### 2a. Backend or admin change only

```bash
git switch -c fix/my-change          # work on a branch, not master
# ...edit, test...
git add <files>
git commit -m "fix: ..."
git push -u origin fix/my-change
```

Open a pull request into `master` on GitHub and merge it. Then deploy ([section 3](#3-on-the-server-deploy-a-release)).

### 2b. Storefront change (submodule)

Do the work **inside** the submodule folder. It's its own repo with its own branch.

```bash
cd frontend/gurudeb
git status                           # check which branch you are on
# ...edit, test...
git add <files>
git commit -m "feat: ..."
git push origin <storefront-branch>  # 1. push the storefront commit FIRST

cd ../..                             # back to the core repo root
git status                           # shows: modified: frontend/gurudeb (new commits)
git add frontend/gurudeb             # 2. record the new pointer
git commit -m "chore: update gurudeb storefront"
git push                             # 3. push the core repo
```

Merge the core pull request into `master` as usual. The pointer travels with it.

> **Check before you push the core repo:** `git -C frontend/gurudeb status` should say "up to date with origin/…". If the storefront commit isn't on GitHub, the server fails with `not our ref` or `did not contain <commit>` (see [section 6](#6-troubleshooting)).

---

## 3. On the server: deploy a release

SSH in and go to the project folder (`/var/www/<client>`).

```bash
cd /var/www/<client>

# 1. Back up the database (always)
set -a; . ./.env; set +a
docker exec -t ${CLIENT_NAME}_db pg_dumpall -c -U ${POSTGRES_USER} > ~/backup_$(date +%Y%m%d_%H%M).sql

# 2. Get the new code
git fetch origin
git checkout master
git pull origin master

# 3. Check out the storefront commit the core repo points to
git submodule sync --recursive
git submodule update --init --recursive

# 4. Check for new settings
git diff HEAD@{1} --stat -- .env.example   # if .env.example changed, add the new keys to .env

# 5. Rebuild and restart (migrations run automatically on start)
docker compose up -d --build

# 6. Confirm
docker compose ps
docker compose logs --tail=100 backend_api
```

Make sure the server's `.env` has `COMPOSE_PROFILES=server`. That runs the production storefront and admin builds instead of the dev servers.

**Use `git submodule update --init`, not `--remote`.** `--remote` ignores the pointer and pulls the storefront's default branch, which may not match the backend you just deployed.

### Deploy only part of the stack

| Changed | Command |
|---|---|
| Backend only | `docker compose up -d --build backend_api backend_ws celery_worker` |
| Admin only | `docker compose up -d --build admin_server` |
| Storefront only | `docker compose up -d --build frontend_server` |
| Not sure | `docker compose up -d --build` (rebuilds everything that changed) |

The storefront and admin bake their `VITE_*` settings in at build time. After changing one of those in `.env`, rebuild with `--no-cache`: `docker compose build --no-cache frontend_server admin_server && docker compose up -d`.

---

## 4. After deploying: smoke test

1. The storefront home page loads, and a product page opens.
2. Admin login works, and the notification bell connects (no repeated errors in the browser console).
3. Place a cash-on-delivery test order. The admin gets a live "New order" notification, and the order email arrives.
4. `docker compose logs --tail=100 backend_api celery_worker` shows no tracebacks.
5. Release-specific checks go in the pull request description. For example, for the export lock-down:
   `curl -s -o /dev/null -w "%{http_code}\n" https://<api-domain>/export/customers?format=json` must print `401`.

---

## 5. Roll back

```bash
cd /var/www/<client>
git log --oneline -5                      # find the last good commit
git checkout <good-commit>                # puts the core repo on that commit
git submodule update --init --recursive   # storefront follows the pointer of that commit
docker compose up -d --build
```

When the fix is merged, return with `git checkout master && git pull && git submodule update --init --recursive`.

**Migrations don't roll back by themselves.** If the bad release added a migration that breaks the old code, restore the backup from step 1 of [section 3](#3-on-the-server-deploy-a-release):

```bash
cat ~/backup_YYYYMMDD_HHMM.sql | docker exec -i ${CLIENT_NAME}_db psql -U ${POSTGRES_USER} -d postgres
```

---

## 6. Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `fatal: remote error: upload-pack: not our ref <sha>`, or `did not contain <sha>` | The core repo points at a storefront commit that was never pushed | On your computer: `cd frontend/<client> && git push`. Then on the server: `git submodule update --init --recursive` |
| The storefront looks old after deploy | Pointer not updated, or the image was built from cache | Check `git submodule status` (the sha should match the latest storefront commit you meant to ship). Then `docker compose build --no-cache frontend_server && docker compose up -d frontend_server` |
| `frontend/<client>` is empty on the server | Submodule never initialised | `git submodule update --init --recursive` |
| `git pull` says the submodule has local changes | Someone edited files on the server | Never edit on the server. Discard with `git -C frontend/<client> checkout -- . && git submodule update --init --recursive` |
| `git status` shows `HEAD detached` inside the submodule | Normal: a submodule is checked out at an exact commit, not a branch | Nothing to fix on the server. On your computer, run `git switch <branch>` inside the submodule before you start new work |
| Asked for a password when updating the submodule | The storefront repo is private and the server has no access to it | Add the server's SSH key as a read-only **deploy key** on the storefront repo, then switch the URL to SSH: `git config -f .gitmodules submodule.frontend/<client>.url git@github.com:<owner>/<repo>.git && git submodule sync` |
| `.env.<client>` disappeared after `git pull` | The file used to be tracked in git and a commit stopped tracking it (secrets don't belong in git) | Restore it from your backup: `cp ~/env-backup/.env.<client> .`. It's ignored by git now, so this only happens once. Always back up env files before a pull that touches `.gitignore` |
| Backend exits with `ImproperlyConfigured: SECRET_KEY must be set` or `ALLOWED_HOSTS must be set` | The server `.env` is missing a required value (enforced when `DEBUG` is off) | Add it to `.env`, then `docker compose up -d backend_api backend_ws celery_worker` |
| Admin or storefront calls fail with a CORS error in the browser console | The page's origin is not allowed | Allowed automatically: `FRONTEND_URL` and https subdomains of its domain. For another domain, add it to `ADMIN_URL` or `CORS_ALLOWED_ORIGINS` in `.env` and restart the backend |
| `No space left on device` during build | Old images and build cache | `docker builder prune -a -f && docker image prune -a -f`. **Never** prune volumes: they hold the database and uploaded media |
| Backend restarts in a loop | Bad `.env` value or failed migration | `docker compose logs --tail=200 backend_api` |
