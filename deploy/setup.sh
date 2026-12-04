#!/usr/bin/env bash
# One-time setup on the prime-dev VPS (run as root in the hPanel terminal).
# prime-dev serves sites with Caddy, which gets the https certificate by itself.
# Needs: DNS A record calender.narendrashete.com -> this VPS's IP, already live.
# Safe to re-run.
set -euo pipefail
SITE=calender.narendrashete.com
DIR=/var/www/calender

if [ -d "$DIR/.git" ]; then git -C "$DIR" pull --ff-only
else git clone https://github.com/narendrashete/calender.git "$DIR"; fi

# Caddy site block, kept between markers so a re-run replaces it.
CF=/etc/caddy/Caddyfile
awk '/^# >>> calender/{skip=1} !skip{print} /^# <<< calender/{skip=0}' "$CF" > "$CF.new"
cat >> "$CF.new" <<EOF
# >>> calender (managed by calender deploy/setup.sh)
$SITE {
	root * $DIR
	encode zstd gzip
	@hidden path /.git* /deploy/* /src/* /build.py /*.md
	respond @hidden 404
	header Cache-Control "no-cache"
	file_server
}
# <<< calender
EOF
caddy validate --adapter caddyfile --config "$CF.new" >/dev/null
mv "$CF.new" "$CF"
systemctl reload caddy
echo "Live: https://$SITE"
