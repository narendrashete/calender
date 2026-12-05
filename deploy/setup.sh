#!/usr/bin/env bash
# One-time setup on the prime-dev VPS (run as root in the hPanel terminal).
# prime-dev serves sites with Caddy, which gets the https certificate by itself.
# Needs: DNS A record calender.narendrashete.com -> this VPS's IP, already live.
# Safe to re-run: it keeps the existing stats code and visitor data, and prints the stats link.
set -euo pipefail
SITE=calender.narendrashete.com
DIR=/var/www/calender
ENVF=/etc/calender-stats.env

if [ "${1:-}" != "--pulled" ]; then
	if [ -d "$DIR/.git" ]; then git -C "$DIR" pull --ff-only
	else git clone https://github.com/narendrashete/calender.git "$DIR"; fi
	# The pull may have replaced this very script; run the fresh copy, not the one bash already loaded.
	exec bash "$DIR/deploy/setup.sh" --pulled
fi

# --- visitor stats service (analytics/stats_server.py, Python stdlib only) ---
# The secret part of the stats link lives only in $ENVF (root-only), never in the public repo.
if [ ! -f "$ENVF" ]; then
	CODE=$(python3 -c "import secrets,string;print(''.join(secrets.choice(string.ascii_lowercase+string.digits) for _ in range(12)))")
	PORT=8737
	while grep -q ":$PORT " <(ss -ltn); do PORT=$((PORT+1)); done
	umask 077
	printf 'CALSTATS_CODE=%s\nCALSTATS_PORT=%s\n' "$CODE" "$PORT" > "$ENVF"
	umask 022
fi
# shellcheck disable=SC1090
. "$ENVF"
cat > /etc/systemd/system/calender-stats.service <<EOF
[Unit]
Description=Visitor stats for $SITE
After=network.target

[Service]
EnvironmentFile=$ENVF
Environment=CALSTATS_DB=/var/lib/calender-stats/stats.db
ExecStart=/usr/bin/python3 $DIR/analytics/stats_server.py
DynamicUser=yes
StateDirectory=calender-stats
Restart=always
RestartSec=3
MemoryMax=128M
NoNewPrivileges=yes
ProtectHome=yes
PrivateTmp=yes

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable calender-stats >/dev/null 2>&1
systemctl restart calender-stats

# --- Caddy site block, kept between markers so a re-run replaces it ---
CF=/etc/caddy/Caddyfile
awk '/^# >>> calender/{skip=1} !skip{print} /^# <<< calender/{skip=0}' "$CF" > "$CF.new"
cat >> "$CF.new" <<EOF
# >>> calender (managed by calender deploy/setup.sh)
$SITE {
	encode zstd gzip
	handle /hit {
		reverse_proxy 127.0.0.1:$CALSTATS_PORT
	}
	handle /stats/* {
		reverse_proxy 127.0.0.1:$CALSTATS_PORT
	}
	handle {
		root * $DIR
		@hidden path /.git* /deploy/* /src/* /analytics/* /build.py /*.md
		respond @hidden 404
		header Cache-Control "no-cache"
		file_server
	}
}
# <<< calender
EOF
if ! out=$(caddy validate --adapter caddyfile --config "$CF.new" 2>&1); then
	echo "$out"; echo "Caddy config check failed — nothing changed."; rm -f "$CF.new"; exit 1
fi
mv "$CF.new" "$CF"
systemctl reload caddy

sleep 1
systemctl is-active --quiet calender-stats || { journalctl -u calender-stats -n 20 --no-pager; exit 1; }
echo "Live:  https://$SITE"
echo "Stats: https://$SITE/stats/$CALSTATS_CODE   (private link — bookmark it on your phone)"
