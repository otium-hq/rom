#!/usr/bin/env bash
# Puts $1/boot.img, system.img and vendor.img into the microSD image $2, laid out as Raspberry Vanilla's
# mkimg.sh does, which fstab.rpi5 relies on. No loop devices, so it runs in the builder container.
set -euo pipefail
parts=$1
image=$2
rm -f "$image"
truncate -s 15360000000 "$image" # fits a 16 GB card
sfdisk -q "$image" <<'EOF'
label: dos
unit: sectors
1 : size=128MiB, type=c, bootable
2 : size=3480MiB, type=5
3 : type=83
5 : size=3072MiB, type=83
6 : size=384MiB, type=83
7 : size=16MiB, type=83
EOF
# "<first byte> <bytes>" of partition $1
partition() {
  sfdisk -d "$image" | sed -nE "s|^$image$1 : start= *([0-9]+), size= *([0-9]+),.*|\1 \2|p" |
    awk '{ print $1 * 512, $2 * 512 }'
}
put() {
  read -r start size < <(partition "$2")
  [ "$(stat -c %s "$1")" -le "$size" ] || { echo "$1 is bigger than partition $2" >&2; exit 1; }
  dd if="$1" of="$image" bs=4M oflag=seek_bytes seek="$start" conv=notrunc,sparse status=none
}
format() {
  read -r start size < <(partition "$1")
  mkfs.ext4 -q -F -I 512 -L "$2" -E "offset=$start" "$image" "$((size / 1024))k"
}
put "$parts/boot.img" 1
put "$parts/system.img" 5
put "$parts/vendor.img" 6
format 7 metadata
format 3 userdata
