#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
export PUBLIC_DEMO_CACHE="${PUBLIC_DEMO_CACHE:-$PWD/public_demo/.cache/published}"
python3 -m public_demo.download
chmod a+rx "$PUBLIC_DEMO_CACHE"
for name in RBI-DEMO-1 RBI-DEMO-2 RBI-DEMO-3; do chmod a+r "$PUBLIC_DEMO_CACHE/$name.pdf"; done
