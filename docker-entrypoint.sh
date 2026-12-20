#!/bin/sh
# The app never runs as root. It runs as the owner of the data folder, so files stay yours on Linux.
set -e
mkdir -p /app/data
uid=$(stat -c %u /app/data)
gid=$(stat -c %g /app/data)
if [ "$uid" = 0 ]; then
  uid=1000 gid=1000
  chown -R 1000:1000 /app/data
fi
exec setpriv --reuid "$uid" --regid "$gid" --clear-groups "$@"
