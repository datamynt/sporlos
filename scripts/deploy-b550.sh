#!/usr/bin/env bash
# Pull-basert deploy på b550 (erstatter GitHub-Actions push-deploy, som ikke når
# b550 fordi SSH ikke er åpent utad). Kjør manuelt ved ship, ELLER legg i cron:
#   */2 * * * * /home/<bruker>/sporlos/scripts/deploy-b550.sh >> /var/log/sporlos-deploy.log 2>&1
#
# The commit that is really running is written to .git/deployed-rev, and only after the app
# answers. A failed build or an app that does not come up is therefore tried again on the
# next run, and logged each time, instead of being taken for done because git had moved on.
set -euo pipefail
cd "$(dirname "$0")/.."

exec 9>.git/deploy.lock
flock -n 9 || exit 0   # a slow build is still running

before=$(git rev-parse HEAD)
git fetch --quiet origin master
git merge --quiet --ff-only origin/master
after=$(git rev-parse HEAD)
running=$(cat .git/deployed-rev 2>/dev/null || echo "$before")

if [ "$running" = "$after" ]; then
  echo "$after" > .git/deployed-rev
  exit 0   # ingenting nytt — ikke bygg/restart i unødvendig
fi
echo "$running" > .git/deployed-rev

echo "[$(date -u +%FT%TZ)] $running -> $after, bygger…"
if ! docker compose -f docker-compose.b550.yml up -d --build; then
  echo "[$(date -u +%FT%TZ)] FAILED: build or start of $after, will retry"
  exit 1
fi

port=$(docker compose -f docker-compose.b550.yml port app 8000)
for _ in $(seq 1 30); do
  if curl -fsS -m 5 -o /dev/null "http://$port/healthz/db" 2>/dev/null; then
    echo "$after" > .git/deployed-rev
    docker image prune -f >/dev/null 2>&1 || true
    echo "[$(date -u +%FT%TZ)] ferdig"
    exit 0
  fi
  sleep 2
done
echo "[$(date -u +%FT%TZ)] FAILED: $after does not answer on /healthz/db, will retry"
exit 1
