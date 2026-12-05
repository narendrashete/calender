#!/usr/bin/env bash
# Ship a new version: pull the latest index.html (no build) and restart the small stats service.
# The first time after the stats feature arrived, run deploy/setup.sh instead (it adds the service).
cd /var/www/calender && git pull --ff-only
if [ -f /etc/systemd/system/calender-stats.service ]; then
	systemctl restart calender-stats
fi
