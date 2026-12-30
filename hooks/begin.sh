#!/usr/bin/env bash
# Builder hook: runs before every sync and puts each project back as upstream ships it.
# Reason: repo refuses to sync, or drop, a project with our edits still in it, and a build that was killed ran no hook
# that takes them out. The builder patches everything again after the sync
set -euo pipefail
for tree in "$SRC_DIR"/*/ "$SRC_DIR"/*/out-kernel/*/*/; do
    # before the first sync there's nothing to put back
    [ -f "$tree/.repo/project.list" ] || continue
    (cd "$tree" && repo forall --ignore-missing -c 'git reset -q --hard && git clean -qfd' < /dev/null)
done
