#!/usr/bin/env bash
# Ship a new version: pull the latest index.html. No build, no restart.
cd /var/www/calender && git pull --ff-only
