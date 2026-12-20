# ROM 📱

![](https://img.shields.io/gitlab/pipeline-status/otium-hq/rom?branch=main&logo=gitlab)
![](https://img.shields.io/badge/lineage-24.0-gray?logo=lineageos)

> OTIUM OS: LineageOS 24 + microG + KernelSU, so root survives every OTA. The Fairphone builds nightly; every other device on Lineage's latest branch that KernelSU can root builds overnight, a few each night.

| dir | what |
|---|---|
| `manifests/` | repo local manifests: `microg.xml` (vendor/partner_gms, used with `WITH_GMS`), `otium.xml` (our launcher3 and openclaw-android, pinned by tag) |
| `vendor/otium/` | the OTIUM product layer at Lineage's `vendor/extra` seam: setup as the first-boot wizard, the KernelSU manager and `ksud`, the FOSS apps, the launcher |
| `kernel/` | `build.sh`: the emulator and Fairphone kernels with KernelSU built in; the KernelSU module for every other device |
| `node/` | Node.js cross-built for Android, for the OpenClaw node |
| `hooks/` | builder userscripts (`pre-build.sh` builds the emulator image) |
| `src/` | the stages (`kernel`, `node`, `rom`, `release`) and their unit tests |
| `tests/` | boot test and push e2e on the emulator |
| `cfg.yml` | config; `beta` is the build host |

## Diagrams

### Nightly build

Every push runs `check -> mirror`. Nightly at 02:00, or Run pipeline on `main`:

```plantuml
participant gitlab
participant build_host
participant emulator
participant ota_server
participant github

gitlab -> build_host: nightly pipeline (shell runner)
build_host -> build_host: kernel: emulator + Fairphone kernels, KernelSU built in
build_host -> build_host: node: Node.js for Android (only when cfg.yml's node block or node/ changes)
build_host -> build_host: rom: Lineage 24 + microG + vendor/otium + that kernel
build_host -> build_host: sign the Fairphone build: release keys + AVB key (emulator stays on test-keys)
build_host -> emulator: boot-test: boots, has the product layer, KernelSU and microG
build_host -> emulator: e2e-push: real apps get pushes through ntfy, Synapse, GreenMail and Home Assistant, the first of each in deep Doze
build_host -> gitlab: release: factory image + OTA zip as generic packages
build_host -> ota_server: OTA zip + that device's builds JSON
gitlab -> github: mirror
```

### Overnight: every other device

```plantuml
participant gitlab
participant build_host
participant lineage
participant ota_server

gitlab -> build_host: after the Fairphone nightly, until 08:00
build_host -> lineage: lineage-build-targets: devices on the latest branch
loop each device KernelSU can root, oldest build first, until 08:00
    build_host -> build_host: rom: Lineage + microG + vendor/otium, KernelSU as a module (KernelSU-Next on older kernels)
    build_host -> build_host: sign: release keys
    build_host -> ota_server: OTA zip + that device's builds JSON, replacing its last build
end
build_host -> build_host: stop; the next night picks up where this one stopped
```

> off: pause its pipeline schedule in GitLab · only the Fairphone is tested; the rest keep their bootloaders unlocked

### Update on the phone

```plantuml
participant updater
participant ota_server

updater -> ota_server: GET https://ota.otium.run/api/v2/devices/FP5/builds
ota_server --> updater: 200 [{datetime, type, version, files: [{url, sha256, size}]}]
updater -> ota_server: GET the zip (newer datetime than the phone's build only)
updater -> updater: verify against the release key, install to the other slot, reboot
```

> ota_server: platform's update server (ADR §17); it answers 200 directly, the Updater doesn't follow redirects

## Build host

The build host: `/srv/rom` (Lineage source, ccache, outputs, `keys/`), the `otium-hq` GitLab shell
runner (`docker`, `kvm`), 40 GB RAM for the build plus swap. The owner keeps an offline, encrypted
backup of `keys/`: lose it and phones in the field can't update; leak it and anyone can push one.

## Run

```bash
ENV=beta uv run poe kernel       # KernelSU kernels -> /srv/rom/kernel/out
ENV=beta uv run poe rom          # Lineage + microG + vendor/otium + that kernel -> /srv/rom/zips
ENV=beta uv run poe integration  # boot it in the emulator
```
