#!/bin/sh
# Before PortGuard is removed, put every system setting back exactly as it was
# and delete everything PortGuard stored (/var/lib/portguard).
#   deb: $1 = remove | purge | upgrade | deconfigure | failed-upgrade
#   rpm: $1 = 0 (erase) | 1 (upgrade)
# On upgrade nothing is touched, so the lock survives package updates.
case "$1" in
  remove|purge|0)
    if [ -x /usr/libexec/portguard/portguard-helper ]; then
      /usr/libexec/portguard/portguard-helper restore --force --purge </dev/null >/dev/null 2>&1 || true
    fi
    ;;
esac
exit 0
