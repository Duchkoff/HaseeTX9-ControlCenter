#!/bin/sh
# Remove the kernel modules this package built, but only if they are ours.
dkms remove -m haseetx9-drivers -v 4.25.2 --all >/dev/null 2>&1 || true
rm -rf /usr/src/haseetx9-drivers-4.25.2

# The GPU clock helper and its sudoers line.  An upgrade (deb "upgrade", rpm
# "1") keeps them: the new build needs them just as the old one did.
case "${1:-remove}" in
  1|upgrade|deconfigure) ;;
  *)
    rm -f /etc/sudoers.d/haseetx9-cc
    rm -f /usr/local/lib/haseetx9-cc/power
    rmdir /usr/local/lib/haseetx9-cc >/dev/null 2>&1 || true
    ;;
esac
exit 0
