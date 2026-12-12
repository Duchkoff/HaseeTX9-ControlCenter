#!/bin/sh
# Remove the kernel modules this package built, but only if they are ours.
dkms remove -m haseetx9-drivers -v 4.25.2 --all >/dev/null 2>&1 || true
rm -rf /usr/src/haseetx9-drivers-4.25.2
exit 0
