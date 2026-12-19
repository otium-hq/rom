#!/bin/sh
# Synapse for the e2e suite: TLS on 8448 for the phone, plain 8008 on loopback for the suite's own calls.
set -eu
# Reason: Synapse pushes to ntfy over https, so it trusts the throwaway CA
cp /certs/ca.crt /usr/local/share/ca-certificates/otium-e2e.crt && update-ca-certificates >/dev/null
mkdir -p /data && cd /data
SYNAPSE_SERVER_NAME=10.0.2.2 SYNAPSE_REPORT_STATS=no /start.py generate >/dev/null
sed -i 's/^listeners:/listeners:\n  - port: 8448\n    tls: true\n    type: http\n    resources:\n    - names: [client]/' homeserver.yaml
# Reason: the generated file has no final newline
cat >> homeserver.yaml <<YAML

tls_certificate_path: /certs/tls.crt
tls_private_key_path: /certs/tls.key
public_baseurl: https://10.0.2.2:8448/
# Reason: ntfy is at 10.0.2.2, inside the private ranges Synapse refuses to push to by default
ip_range_whitelist: [10.0.2.2/32]
YAML
chown -R 991:991 /data
exec /start.py
