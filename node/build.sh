#!/bin/bash
# Node.js recipe, run as root in a plain Ubuntu container with /src (downloads and source),
# /out (install prefix) and /recipe (this dir). Cross-builds Node for Android (bionic) with the
# NDK, using Node's own android-configure; Android is upstream "not supported", so expect patches.
set -euxo pipefail
apt-get update -qq && apt-get install -y -qq curl unzip python3 make g++ xz-utils patch >/dev/null
cd /src
if [ ! -d "$NDK" ]; then
  curl -fsSLo ndk.zip "https://dl.google.com/android/repository/$NDK-linux.zip"
  echo "$NDK_SHA1  ndk.zip" | sha1sum -c -
  # Reason: /src outlives a killed build, so nothing gets its final name before it's whole
  rm -rf unzipped && unzip -q ndk.zip -d unzipped && rm ndk.zip
  mv "unzipped/$NDK" "$NDK"
fi
tarball="node-$NODE_VERSION.tar.xz"
if [ ! -f "$tarball" ]; then
  curl -fsSLo "SHASUMS256-$NODE_VERSION.txt" "https://nodejs.org/dist/$NODE_VERSION/SHASUMS256.txt"
  curl -fsSLo node.part "https://nodejs.org/dist/$NODE_VERSION/$tarball"
  mv node.part "$tarball"
fi
grep " $tarball\$" "SHASUMS256-$NODE_VERSION.txt" | sha256sum -c -
# Reason: a fresh tree each run, so last run's Android patch and objects never leak in
rm -rf "node-$NODE_VERSION" && tar -xJf "$tarball"
cd "node-$NODE_VERSION"
# Reason: android-configure sets only CC/CXX, so gyp builds host tools (icupkg, torque) for
# Android too and they can't run here; the host toolchain must be named explicitly
export CC_host=gcc CXX_host=g++ LINK_host=g++ AR_host=ar
# Reason: android-configure's trap-handler patch doesn't apply to v24's header, so port it:
# turn V8's WebAssembly trap handler off outright. Otherwise the host-side mksnapshot is compiled
# with the handler on, while gyp leaves its POSIX sources out for OS=android, and the link fails.
python3 - deps/v8/src/trap-handler/trap-handler.h <<'PY'
import sys
path = sys.argv[1]
text = open(path).read()
start = text.index("// X64 on Linux, Windows, MacOS, FreeBSD.\n")
end_marker = "#define V8_TRAP_HANDLER_SUPPORTED false\n#endif\n"
end = text.index(end_marker, start) + len(end_marker)
open(path, "w").write(text[:start] + "#define V8_TRAP_HANDLER_SUPPORTED false\n" + text[end:])
PY
# Reason: upstream compiles POSIX credentials out on Android, so process.getuid is undefined and
# openclaw's fs-safe refuses its private temp dir; bionic has every call they need
python3 - src/node_internals.h <<'PY'
import sys
path = sys.argv[1]
text = open(path).read()
old = "#if defined(__POSIX__) && !defined(__ANDROID__) && !defined(__CloudABI__)\n#define NODE_IMPLEMENTS_POSIX_CREDENTIALS 1\n"
assert text.count(old) == 1, "node_internals.h credentials guard moved"
open(path, "w").write(text.replace(old, "#if defined(__POSIX__) && !defined(__CloudABI__)\n#define NODE_IMPLEMENTS_POSIX_CREDENTIALS 1\n"))
PY
# Reason: on arm64 zlib's cpu_features.c calls the NDK's android_getCpuFeatures, but gyp only adds
# its header dir, so every link with zlib fails; compile the NDK's cpu-features.c into zlib the
# way nodejs/node#65773 does, until that lands
printf '#include <cpu-features.c>\n' > deps/zlib/android-cpu-features.c
python3 - deps/zlib/zlib.gyp <<'PY'
import sys
path = sys.argv[1]
text = open(path).read()
anchor = "            # Incorporate optimizations where possible.\n"
assert text.count(anchor) == 1, "zlib.gyp optimizations block moved"
android = "            ['OS==\"android\"', {\n              'sources': [ '<(ZLIB_ROOT)/android-cpu-features.c' ],\n            }],\n"
open(path, "w").write(text.replace(anchor, android + anchor))
PY
# Reason: Android doesn't ship libc++_shared.so, so link libc++ statically (Node's --partly-static);
# android-configure calls ./configure with fixed flags, so add it there
python3 - android_configure.py <<'PY'
import sys
path = sys.argv[1]
text = open(path).read()
old = '--openssl-no-asm --cross-compiling")'
assert text.count(old) == 1, "android_configure.py configure call moved"
open(path, "w").write(text.replace(old, '--openssl-no-asm --cross-compiling --partly-static")'))
PY
./android-configure "/src/$NDK" "$ANDROID_API" "$ARCH"
make -j16
make install PREFIX=/out
bin="/src/$NDK/toolchains/llvm/prebuilt/linux-x86_64/bin"
"$bin/llvm-strip" /out/bin/node
# fail fast if the binary would still need a library Android doesn't have
# Reason: `!` skips errexit, and grep -q in a pipe can make readelf die of SIGPIPE, failing
# pipefail; process substitution keeps readelf out of the status
if grep -q "libc++_shared" < <("$bin/llvm-readelf" -d /out/bin/node); then
  echo "node needs libc++_shared, which Android doesn't ship" >&2
  exit 1
fi
chown -R "$HOST_UID" /out
