#!/bin/bash
# =============================================================================
# OpenWatershedTwin — front page of openhydrotwin.com (list of the watershed twins)
#
# Usage:  deploy/deploy_front.sh [--no-build]
#   builds web/front/index.html (tools/front_page.py) unless --no-build, copies it to /var/www/owt/index.html and,
#   the first time, points the root location of the shared openhydrotwin server block at it (the block is backed
#   up, nginx -t is run, and the backup is restored on failure). The twins' own locations are not touched.
# =============================================================================
set -e

EC2_USER="ubuntu"
EC2_HOST="52.42.223.42"
PEM_FILE="${PEM_FILE:-/home/arash/Dropbox/AWS_/ArashLinux.pem}"
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SITE="/etc/nginx/sites-enabled/openhydrotwin"
SSH=(ssh -o BatchMode=yes -i "${PEM_FILE}" "${EC2_USER}@${EC2_HOST}")
log() { echo -e "\033[0;32m[front]\033[0m $1"; }

[[ "$1" == "--no-build" ]] || "${HOME}/.venvs/rockcreek/bin/python" "${REPO}/tools/front_page.py"
scp -q -o BatchMode=yes -i "${PEM_FILE}" "${REPO}/web/front/index.html" "${EC2_USER}@${EC2_HOST}:/var/www/owt/index.html"
log "copied index.html to /var/www/owt/"

"${SSH[@]}" "SITE=${SITE} bash -s" <<'EOF'
set -e
if grep -q 'root /var/www/owt; try_files /index.html' "$SITE"; then
    echo "[front] root location already serves the front page"; exit 0
fi
bak="${SITE}.bak.$(date +%Y%m%d%H%M%S)"
sudo cp -p "$SITE" "/etc/nginx/${bak##*/}"
# replace the body of `location = / { ... }` (a redirect) with the front page
sudo python3 - "$SITE" <<'PY'
import re, sys
p = sys.argv[1]
s = open(p).read()
new, n = re.subn(r"location = / \{[^}]*\}",
                 "location = / {\n        root /var/www/owt; try_files /index.html =404;\n"
                 "        add_header Cache-Control \"no-cache\";\n    }", s, count=1)
if n != 1:
    sys.exit("location = / not found")
open(p, "w").write(new)
PY
if sudo nginx -t 2>/dev/null; then
    sudo systemctl reload nginx; echo "[front] nginx reloaded (backup /etc/nginx/${bak##*/})"
else
    sudo cp -p "/etc/nginx/${bak##*/}" "$SITE"; echo "[front] nginx -t failed, restored" >&2; exit 1
fi
EOF
code=$(curl -s -o /dev/null -w '%{http_code}' https://openhydrotwin.com/)
log "https://openhydrotwin.com/ -> HTTP ${code}"
