#!/usr/bin/env bash
# One-time setup on the prime-dev VPS (run as root in the hPanel terminal).
# Needs: DNS A record calender.narendrashete.com -> this VPS's IP, already live.
set -e
git clone https://github.com/narendrashete/calender.git /var/www/calender
cp /var/www/calender/deploy/nginx-calender.conf /etc/nginx/sites-available/calender
ln -sf /etc/nginx/sites-available/calender /etc/nginx/sites-enabled/calender
nginx -t && systemctl reload nginx
certbot --nginx -d calender.narendrashete.com --redirect --non-interactive --agree-tos -m admin@narendrashete.com || \
  certbot --nginx -d calender.narendrashete.com --redirect
echo "Live: https://calender.narendrashete.com"
