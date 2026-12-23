#!/bin/bash
# Signing-key recipe, run as root in the builder image (as its entrypoint) with the Lineage tree at
# $TREE and an empty dir mounted at its vendor/lineage-priv/keys. Lineage's own template makes the
# keys, the way its README says (copy it there, run keys.sh); only make_key.sh's subject is ours.
set -euo pipefail
cd "$TREE/vendor/lineage-priv/keys"
cp -a ../../../lineage/scripts/lineage-priv-template/. .
# Reason: the template signs as Android (O=Android, android@android.com), and a cert names its
# owner for as long as phones trust it
python3 - make_key.sh <<'PY'
import os
import sys
path = sys.argv[1]
text = open(path).read()
old = "'/C=US/ST=California/L=Mountain View/O=Android/OU=Android/CN=Android/emailAddress=android@android.com'"
assert text.count(old) == 1, "make_key.sh subject moved"
open(path, "w").write(text.replace(old, "'" + os.environ["SUBJECT"] + "'"))
PY
# Reason: AOSP's make_key exits 1 even when it succeeds (its EXIT trap ends in `exit 1`), so keys.sh's
# status means nothing; make_keys checks that every key is there instead
./keys.sh || true
# Reason: the keys have no password, so only the runner (and this root container) may read them
chmod 0700 .
find . -type f -exec chmod 0644 {} +
find . -type f -name '*.pk8' -exec chmod 0600 {} +
chown -R "$HOST_UID" .
