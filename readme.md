# ROM 📱

![](https://img.shields.io/gitlab/pipeline-status/otium-hq/rom?branch=main&logo=gitlab)
![](https://img.shields.io/badge/lineage-24.0-gray?logo=lineageos)

> OTIUM OS: LineageOS 24 + microG, with KernelSU compiled into the kernel so root survives every OTA.

| dir | what |
|---|---|
| `manifests/` | repo local manifests: `microg.xml` (vendor/partner_gms, used with `WITH_GMS`) |
| `vendor/otium/` | the OTIUM product layer at Lineage's `vendor/extra` seam: setup as the first-boot wizard, the KernelSU manager and `ksud`, the FOSS apps, the launcher |
| `kernel/` | `build.sh`: the emulator and Fairphone kernels, KernelSU built in |
| `node/` | Node.js cross-built for Android, for the OpenClaw node |
| `hooks/` | builder userscripts (`pre-build.sh` builds the emulator image) |
| `src/` | the stages (`kernel`, `node`, `rom`, `release`) and their unit tests |
| `tests/` | boot test and push e2e on the emulator |
| `cfg.yml` | config; `beta` is the tower |

## Diagrams

### Nightly build

Every push runs `check -> mirror`. Nightly at 02:00, or Run pipeline on `main`:

```plantuml
participant gitlab
participant tower
participant emulator
participant ota_server
participant github

gitlab -> tower: nightly pipeline (shell runner)
tower -> tower: kernel: emulator + Fairphone kernels, KernelSU built in
tower -> tower: node: Node.js for Android (only when cfg.yml's node block or node/ changes)
tower -> tower: rom: Lineage 24 + microG + vendor/otium + that kernel
tower -> tower: sign the Fairphone build: release keys + AVB key (emulator stays on test-keys)
tower -> emulator: boot-test: boots, has the product layer, KernelSU and microG
tower -> emulator: e2e-push: ntfy and Synapse push to real apps, half in deep Doze
tower -> gitlab: release: factory image + OTA zip as generic packages
tower -> ota_server: OTA zip + that device's builds JSON
gitlab -> github: mirror
```

### Update on the phone

```plantuml
participant updater
participant ota_server

updater -> ota_server: GET https://ota.otium.run/api/v2/devices/FP5/builds
ota_server --> updater: 200 [{datetime, type, version, files: [{url, sha256, size}]}]
updater -> ota_server: GET the zip (newer datetime than the phone's build only)
updater -> updater: verify against the release key, install to the other slot, reboot
```

> ota_server: static files on the tower; no redirects, the Updater doesn't follow them

## Build host

The tower: `/srv/rom` (Lineage source, ccache, outputs, `keys/`), the `otium-hq` GitLab shell
runner (`docker`, `kvm`), 40 GB RAM for the build plus swap. The owner keeps an offline, encrypted
backup of `keys/`: lose it and phones in the field can't update; leak it and anyone can push one.

## Run

```bash
ENV=beta uv run poe kernel       # KernelSU kernels -> /srv/rom/kernel/out
ENV=beta uv run poe rom          # Lineage + microG + vendor/otium + that kernel -> /srv/rom/zips
ENV=beta uv run poe integration  # boot it in the emulator
```
