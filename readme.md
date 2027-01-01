# ROM 📱

![](https://img.shields.io/gitlab/pipeline-status/otium-hq/rom?branch=main&logo=gitlab)
![](https://img.shields.io/badge/lineage-24.0-gray?logo=lineageos)

> OTIUM OS: LineageOS 24 + microG + KernelSU-Next built into the kernel, so root survives every OTA. The Pixel 8 builds nightly, the Fairphones follow once it's done; every other device on Lineage's latest branch that KernelSU-Next can root builds overnight, a few each night.

| dir | what |
|---|---|
| `manifests/` | repo local manifests: `microg.xml` (vendor/partner_gms, used with `WITH_GMS`), `otium.xml` (our launcher3, openclaw-android and KernelSU-Next, pinned by tag) |
| `vendor/otium/` | the OTIUM product layer at Lineage's `vendor/extra` seam: setup as the first-boot wizard, Mercury behind the power button, F-Droid allowed to update apps silently and preset with our repo, the KernelSU-Next manager and `ksud`, the FOSS apps, the launcher |
| `kernel/` | `build.sh`: the emulator kernel with KernelSU-Next built in (device kernels build inside the ROM build, see [Root](#root)) |
| `keys/` | `make.sh`: our signing keys, made once with Lineage's key template (see [Signing](#signing)) |
| `node/` | Node.js cross-built for Android (x86_64 and arm64), for the OpenClaw node |
| `setup/` | the module that puts the APKs of setup and Mercury, pinned in `cfg.yml` and signed by our store, in the image |
| `hooks/` | builder userscripts: `begin.sh` puts every source tree back as upstream ships it before a sync, then one dir per stage: `emulator/` builds the emulator image; `devices/` puts KernelSU-Next into each device's kernel and takes it out after |
| `src/` | the stages (`kernel`, `node`, `rom`, `keys`, `devices`, `release`) and their unit tests |
| `tests/` | boot test and push e2e on the emulator |
| `cfg.yml` | config; `beta` is the build host |

## Diagrams

### Nightly build

Every push runs `check -> mirror`. Nightly at 02:00, or Run pipeline on `main`:

```mermaid
sequenceDiagram
    participant gitlab
    participant build_host
    participant emulator
    participant github

    gitlab ->> build_host: nightly pipeline (shell runner)
    build_host ->> build_host: kernel: the emulator kernel, KernelSU-Next built in
    build_host ->> build_host: node: Node.js for Android (only when cfg.yml's node block or node/ changes)
    build_host ->> build_host: rom: the emulator image, Lineage 24 + microG + vendor/otium (test-keys)
    build_host ->> emulator: boot-test: boots, has the product layer, KernelSU-Next and microG
    build_host ->> emulator: e2e-push: real apps get pushes through ntfy, Synapse, GreenMail and Home Assistant, the first of each in deep Doze
    build_host ->> build_host: devices: Pixel 8 (shiba), KernelSU-Next built into its kernel, signed with lineage-priv keys + AVB key
    build_host ->> gitlab: release: factory image + OTA zip as generic packages
    gitlab ->> github: mirror
```

### Overnight: every other device

```mermaid
sequenceDiagram
    participant gitlab
    participant build_host
    participant lineage
    participant ota_server

    gitlab ->> build_host: after the nightly, until 08:00
    build_host ->> lineage: lineage-build-targets: devices on the latest branch
    loop each device KernelSU-Next can root, oldest build first, until 08:00
        build_host ->> build_host: rom: Lineage + microG + vendor/otium, KernelSU-Next built into the kernel
        build_host ->> build_host: sign: lineage-priv keys
        build_host ->> ota_server: OTA zip + that device's builds JSON, replacing its last build
    end
    build_host ->> build_host: stop, the next night picks up where this one stopped
```

> off: pause its pipeline schedule in GitLab · only the Fairphone is tested; the rest keep their bootloaders unlocked

### Update on the phone

```mermaid
sequenceDiagram
    participant us
    participant build_host
    participant ota_server
    participant updater

    us ->> build_host: publish this zip, by hand, once it has passed its tests
    build_host ->> ota_server: the zip first, then the device's list: this build and the one before
    updater ->> ota_server: GET https://ota.otium.run/api/v2/devices/FP5/builds
    ota_server -->> updater: 200 [{datetime, type, version, files: [{filename, url, sha256, size, os_sdk_level, os_patch_level, ota_property_files}]}]
    updater ->> ota_server: GET the zip (newer datetime than the phone's build only), in ranges
    updater ->> updater: verify against the release key, install to the other slot, reboot
```

> ota_server: platform's static files on S3 + CloudFront (ADR §26); they answer the list with 200 directly, the Updater doesn't follow redirects there <br>
> a list without `filename` doesn't parse, and a build without `os_sdk_level` counts as older than the phone: either way it says there's no update <br>
> `type` is the phone's `ro.lineage.releasetype`, `datetime` its `ro.build.date.utc`; the rest is in the zip's `META-INF/com/android/metadata`

## Root

KernelSU-Next on every device, built into the kernel, so every OTA carries root and one manager,
one `ksud` and one App Profile serve them all. It needs `CONFIG_KPROBES`. Of Lineage 24's 247 devices:

- 198 build their kernel with Lineage's kernel build, so KernelSU-Next goes into that source before
  the build: 124 already have kprobes on; 72 get `CONFIG_KPROBES=y` through Lineage's
  `KERNEL_CONFIG_OVERRIDE` (the riskier class: vendor kernels that never ran kprobes); 2 can't
  (onix and quartz: 4.14 with modules off, which kprobes needs).
- 21 Pixels run Google's prebuilt GKI kernel, with kprobes on, next to vendor modules that Lineage
  builds from source in `out-kernel/`. The hook has that same build make the GKI from source too,
  KernelSU-Next in it, and stops if the kernel comes out without it. Lineage's build signs the boot
  image with our AVB key.
- 28 more run Google's GKI kernel, with kprobes on (22 Amlogic boxes and tablets, 3 OnePlus sm8850,
  gale, lyriq and lamu); they carry KernelSU-Next as a module in their boot image.

## Signing

Lineage's own key template (`lineage/scripts/lineage-priv-template`). The `keys` CI job, run once by
hand, has its `keys.sh` make the release, platform, APEX and AVB keys into `/srv/rom/keys` on the
build host, with our subject (`rom.keys_subject`) in place of the template's Android one. It refuses
when the keys exist, and installs them only when every key is there. The device build mounts that
dir at `vendor/lineage-priv/keys`. Lineage's `common.mk` includes
its `keys.mk`, so every APK and APEX is signed with our keys and the AVB key signs vbmeta. The
builder's `SIGN_BUILDS` stays off.

- The Fairphones build with `WITH_AVB=true`: a bootloader relocked with our `avb_custom_key.bin`
  boots only builds our AVB key signed.
- `check_keys.py` from the template is the test: every APK and APEX in the output carries our keys.
- The keys have no password, so the owner's offline backup of `keys/` is encrypted. Lose it and
  phones in the field can't update; leak it and anyone can push one. The keys never leave the build
  host otherwise.

## Build host

The build host: `/srv/rom` (Lineage source, ccache, outputs, `keys/`), the `otium-hq` GitLab shell
runner (`docker`, `kvm`), 40 GB RAM for the build plus swap.

## Run

```bash
ENV=beta uv run poe kernel       # the emulator kernel with KernelSU-Next -> /srv/rom/kernel/out
ENV=beta uv run poe node         # Node.js for Android, x86_64 + arm64 -> /srv/rom/node/out
ENV=beta uv run poe rom          # the emulator image: Lineage + microG + vendor/otium + that kernel -> /srv/rom/zips
ENV=beta uv run poe keys         # once, ever: the signing keys -> /srv/rom/keys (refuses if they exist)
ENV=beta uv run poe devices      # rom.devices, rooted and signed (needs /srv/rom/keys) -> /srv/rom/zips/<codename>
ENV=beta uv run poe integration  # boot it in the emulator
```
