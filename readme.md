# ROM 📱

![](https://img.shields.io/gitlab/pipeline-status/otium-hq/rom?branch=main&logo=gitlab)
![](https://img.shields.io/badge/lineage-24.0-gray?logo=lineageos)

> OTIUM OS: LineageOS 24 + microG, with KernelSU compiled into the kernel so root survives every OTA.

| dir | what |
|---|---|
| `manifests/` | repo local manifests: `microg.xml` (vendor/partner_gms, used with `WITH_GMS`) |
| `vendor/otium/` | the OTIUM product layer, mounted at Lineage's `vendor/extra` seam |
| `kernel/` | `build.sh`: the GKI 6.12 emulator kernel with KernelSU built in |
| `hooks/` | builder userscripts (`pre-build.sh` builds the emulator image) |
| `src/` | the stages (`kernel`, `rom`, `release`) and their unit tests |
| `tests/` | boot test: the image boots, carries the product layer, KernelSU and microG |
| `cfg.yml` | config; `beta` is the tower |

## Build host

The tower: `/srv/rom` (Lineage source, ccache, outputs), the `otium-hq` gitlab shell runner
(`docker`, `kvm`), 40 GB RAM for the build plus swap. ComfyUI is stopped while the ROM builds.
Don't run playbooks during a ROM build: the comfyui role would start ComfyUI again.

## Run

```bash
ENV=beta uv run poe kernel       # KernelSU kernel -> /srv/rom/kernel/out
ENV=beta uv run poe rom          # Lineage + microG + vendor/otium + that kernel -> /srv/rom/zips
ENV=beta uv run poe integration  # boot it in the emulator
```

## CI

Every push: `check -> mirror` (a few minutes). Nightly at 02:00, or Run pipeline on `main`:

```plantuml
participant gitlab
participant tower
participant emulator
participant github

gitlab -> tower: nightly pipeline (shell runner)
tower -> tower: kernel: GKI 6.12 + KernelSU
tower -> tower: node: Node.js for Android (only when cfg.yml's node block or node/ changes)
tower -> tower: rom: Lineage 24 + microG + vendor/otium + that kernel
tower -> emulator: boot-test: boots, has the product layer, KernelSU and microG
tower -> emulator: e2e-push: ntfy and Synapse push to real apps, half in deep Doze
tower -> gitlab: release: image + kernel as generic packages
gitlab -> github: mirror
```

## Not yet

KernelSU's userspace (the manager app and `ksud`), release signing keys and OTA, the Fairphone.
