#!/bin/sh
# Throwaway CA and a server cert for 10.0.2.2, the emulator's address for its own container, into /certs.
# Runs in the Synapse image for its openssl; the phone trusts the CA as a user CA, Synapse as a system one.
set -eu
cd /certs
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes -days 2 -subj /CN=otium-e2e-ca \
	-addext basicConstraints=critical,CA:TRUE -addext keyUsage=critical,keyCertSign,cRLSign \
	-keyout ca.key -out ca.crt 2>/dev/null
openssl req -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes -subj /CN=10.0.2.2 -keyout tls.key -out tls.csr 2>/dev/null
# Reason: Python's strict verification wants key usage and key identifiers on both certs
printf 'subjectAltName=IP:10.0.2.2\nbasicConstraints=CA:FALSE\nkeyUsage=critical,digitalSignature\nextendedKeyUsage=serverAuth\nsubjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid\n' > ext
openssl x509 -req -in tls.csr -CA ca.crt -CAkey ca.key -CAcreateserial -days 2 -extfile ext -out tls.crt 2>/dev/null
openssl x509 -in ca.crt -outform der | base64 -w0 > ca.der.b64
rm ca.key tls.csr ext ca.srl
# Reason: pytest makes the mounted dir 0700 for its owner, and Synapse runs as uid 991; all of it is throwaway
chmod 755 .
chmod 644 ./*
