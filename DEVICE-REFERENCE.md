# DJI Goggles 3 — device reference

Product family `e3t_zv902` / ZV902. Use the commands below to read identity
fields from a live device.

---

## 1. What it is

| | |
|---|---|
| Product | DJI Goggles 3 |
| Board | `e3t_zv902`, board `evb2`, hardware `e3t` |
| Model string | `Android NATIVE on E3T zv902` |
| CPU | 4× Cortex-A55 (`CPU part 0xd05`), `arm64-v8a` only |
| RAM | ~450 MB + 150 MB zram |
| Storage | eMMC ~7.3 GB (`mmcblk0`) + optional SD (`mmcblk2`) |
| OS base | Android 9 userspace (SDK 28), `userdebug` / `test-keys` |
| DT compatible | `dji,e3t` |
| UI | Native DJI apps (`dji_glasses`, `dji_cst`) — not Android SystemUI |
| Radio | Internal Sparrow2 modem (USB device “C5” on the AP’s internal bus) |
| USB identity | VID `2CA3`, PID `0020` (UVC modes use `0021`) |
| Boot image | DJI **IM\*H** container (`TKRN` / name `normal`), **not** `ANDROID!` bootimg |

This is not a phone-shaped Android product. There is no package manager, no
zygote, and no Java framework in the process table. Android contributes
`init`, `logd`, `netd`, `vold`, bionic, and SELinux; DJI’s native stack does
everything else.

Useful properties:

```
ro.product.model
ro.product.device          # e3t_zv902
ro.hardware               # e3t
ro.build.version.release  # 9
ro.build.version.incremental
ro.dji.build.version
ro.build.type / ro.build.tags
androidboot.hw_version
androidboot.slot_suffix
androidboot.secure_debug
androidboot.mode          # normal | charger
```

---

## 2. Hardware and wiring

### 2.1 Application processor

- **E3T** platform: `androidboot.hardware=e3t`, DT `compatible = dji,e3t`.
- Boot partitions `normal` / `normal_2` are DJI **IM\*H** images (§4.2),
  not Android `boot.img` (`ANDROID!` magic is absent).
- Early console: `uart8250` at `mmio32,0xf8020000`; production console `secS0`.
- Production cmdline: `mp_state=production`, `secure_debug=0`,
  `androidboot.selinux=enforcing`, `androidboot.veritymode=enforcing`,
  `androidboot.verity=1`. How much of that is real hashtree verity vs a
  linear `dm` rename is settled offline from pulled images (§4.3).

### 2.2 Storage topology

```
mmcblk0 (eMMC, ~7.3 GB)
  ├── gpt, env, panic, …
  ├── normal / normal_2     32 MB IM*H boot (KERN + DTB [+ ramdisk])
  ├── system / system_2     624 MB ext4
  ├── vendor / vendor_2     144 MB ext4
  ├── tos / tos_2, scp / scp_2
  ├── userdata, blackbox, cache, cali, factory, upgrade, …
  └── live: /system via dm-0; /vendor from raw mmc partition

mmcblk2                     SD card (when present)
```

| Partition | Bytes | Notes |
|---|---|---|
| `normal` / `normal_2` | 33 554 432 (32 MiB) | IM\*H boot image |
| `system` / `system_2` | 654 311 424 (624 MiB) | plain ext4 on pulled image |
| `vendor` / `vendor_2` | 150 994 944 (144 MiB) | plain ext4; mounts raw |
| `env` | 16 777 216 (16 MiB) | `unrd` / slot metadata |

Slot selection is through `unrd` (env partition API), not host fastboot.
There is **no** `vbmeta` and **no** `misc` by-name partition. Do not casually
flash the modem/AP bootloader boot area.

### 2.3 Display and camera capture

There is **no** Android UI stack: no SurfaceFlinger, no `/dev/binder`, no
fbdev (`/sys/class/graphics` empty), no EGL/GLES libs. Panels are driven by
DJI’s DRM path: `dji_drm_display_subsystem`, `dji_vop_lcdc`,
`dji_dw_dsi_host`, `dji_display`, `dji_display_consumer`.

- Scan-out planes: `/proc/display/plane` (video + UI overlay).
- Frame dump: `echo dumpframe,vop=0,plane=4,num=N,path=/path/file.bin > /proc/display/testcmd`
- Iris panel FW: `/vendor/firmware/iris/`
- `irisdbgd` on TCP `1415` (panel IC debug)
- Kernel modules present/loaded for capture/codec: `uvcvideo` (loaded;
  `/dev/video*` appears when a UVC device attaches), `vc_decoder` /
  `vc_encoder`, `gspca_main.ko` shipped. ffmpeg libs
  (`libavformat` / `libavcodec` / `libavutil`) are in `/system/lib64` and
  used by `dji_glasses`.

Liveview / PiP is a **stock** camcap/tau feature (drone feed + built-in
goggles camera). Control tables live in `libdcam_duss_protocol_util.so`
(`tau_liveview_display_mode_*`, `tau_liveview_pip_para_set_*`). DDS topics
include `camcap_liveview_subscribe` (`source_camera[0xNN]`) and
`camcap_tau_liveview_display` (`liveview_display_mode`, including pip).
`dji_cst` exposes `cst_ir_set_liveview_mode(disp_mode:pip)`.

### 2.4 USB gadget (host-facing)

Driven by `/system/bin/setup_usb.sh` and `/system/etc/init/init.e3t.usb.rc`.

`setup_usb.sh` decision (from `/proc/cmdline`):

| Condition | `sys.usb.config` |
|---|---|
| `mp_state=production` **and** (`secure_debug=0` or secure_debug present) | `rndis,mass_storage,bulk,acm` — **no adb** |
| else | `rndis,mass_storage,bulk,acm,adb` (unless dead `/data/wifi_factory` typo branch) |

Production layout (despite the `acm` name): f1 rndis, f2 mass_storage,
f3–f7 FunctionFS bulk instances (`ffs.bulk`, `bulk4`…`bulk1`), then UDC
bind — **adbd not started**. `service adbd` is `class core`, **disabled**,
seclabel `u:r:adbd:s0`, `--root_seclabel=u:r:su:s0`; started only by
config triggers whose name contains `adb`.

`on init_usb2` already sets `service.adb.tcp.port=5555` at boot.

A trigger for `rndis,mass_storage,bulk,acm,adb` exists (links `ffs.adb` as
f8 and starts adbd). The DUML engpc path (`dji_network` / `0x07/0x64`)
instead rewrites the whole gadget through `none` →
`rndis,mass_storage,bulk,acm` → **`acm,adb`** (USB serial + ADB only —
RNDIS and bulk/DUML drop for that session).

Vendor bulk: interfaces **3–7**, MPS 512. PC/Assistant DUML pipe =
**interface 4** (OUT `0x04`, IN `0x85`), held by `dji_sys`.

RNDIS has **no DHCP**. Observed addressing:

- Templates in `dji_sys`: `192.168.%d.0/.1/.2`, `192.168.100.x`
- Production RNDIS: device `usb0` typically `192.168.2.1`; set host static
  `192.168.2.2` (Windows may APIPA `169.254.x` until set)
- Older Assistant convention also uses `192.168.60.1` / `.2`

Init imports **`/system/etc/init` only** (ramdisk `init.rc`). Files under
`/vendor/etc/init` are **not** parsed on this build.

### 2.5 Internal Sparrow 2 modem

Video-link baseband is **Sparrow 2** (`dji.json` GPT entry
`modem-sparrow-ipc` → `/vendor/modem_firmware/sparrow2/ipc.bin`). Separate
USB device on the AP’s internal bus, reset on **GPIO0** (active low).

| State | USB ID | Role |
|---|---|---|
| Boot ROM | `2CA3:0040` | downloader |
| Bootloader | `18D1:D00D` | Unisoc LK (`eagle-fpga`) |
| Running | `2CA3:1020` | product “C5”, vendor interfaces |

Each AP boot: `dji_sdrs_agent` resets modem, `brload` uploads
`/vendor/modem_firmware/sparrow2/bootarea.img`, flashes modem partitions.
Personality trees under `/vendor/modem_firmware/sparrow2/` (`wa520`,
`wa233`, `wa140`, `wa521`, `wa530`, …) plus `wifi_board_*.ini` /
`dspf/`. Active NVRAM: `/cali/sdr/nvram/` (`pigeon_current_type`, …).

Air-unit list: `multi_type_compatibility` in `/system/etc/dji.json`.

### 2.6 Inter-processor / device nodes

| Node / path | Role |
|---|---|
| `/dev/icc_dev` | ICC link to co-processors (held by system services) |
| `/dev/pps-dji-gpio` and related GPIO | timing / board GPIO |
| `/dev/usb-ffs/bulkN/` | USB FunctionFS bulk pipes for DUML |
| `/dev/block/by-name/*` | partition nodes |
| `/dev/ttyS1` | modem console (also mirrored into blackbox SDR logs) |

### 2.7 Message-bus wiring (software)

Every DJI service talks over DUSS / DUML. Hosts are abstract unix sockets
`@/duss/mb/0xNNNN`. The live route table is `/system/etc/dji.json` →
`system_service.mb_route_table` (~80 peers). `dji_sys` is the router that
bridges USB bulk (PC) ↔ local hosts.

Important peers:

| Frame addr | mb id | Target | Channel |
|---|---|---|---|
| `0x2a` | `a1` | pc | bulk (this is the host) |
| `0x1b` | `1b0` | wifi_gnd | local (`dji_network`) |
| `0x3c` | `1c1` | glass | local (whoami) |
| `0xbc` | `1c5` | glass | local |
| `0x5d` | `1d2` | blackbox | local (file service) |
| `0x59` | `192` | imu | icc |

Module-type/index addressing and `cmd_set`/`cmd_id` are **different**
number spaces. Do not confuse a peer address with a command id.

---

## 3. Operating system

| Layer | What runs |
|---|---|
| Bootloader | Unisoc LK-style; modes **normal** and **charger** only |
| Kernel | Linux with SELinux; `/system` via dm-verity mode 2 on `dm-0` (§4.3) |
| Init | Android `init` + `/system/etc/init/*.rc` (mostly DJI) |
| Core Android | `logd`, `netd`, `vold`, `lmkd`, `servicemanager`, `tombstoned` |
| DJI services | See §5 — started via `dji.*` properties / rc files |
| Security | SELinux enforcing; adb shell is `u:r:su:s0` once ADB is up |
| Package manager | Absent (`pm` not present) |

Boot modes:

- **normal** — full DJI stack (glasses, media, network, modem agent, …).
- **charger** — minimal services; DUML network path is not started.

A/B: `androidboot.slot_suffix` selects the active pair. Switch with
`/system/bin/unrd` (never write `env`/`gpt`/`boot0` by hand).

---

## 4. Partitions, boot images, and verity

### 4.1 Mounts

| Mount | Backing (live) | Purpose |
|---|---|---|
| `/` | initramfs | Tiny read-only root |
| `/system` | `/dev/block/dm-0` → active `system`/`system_2` | OS + DJI binaries + configs |
| `/vendor` | **raw** `mmcblk0p15` / `p16` (no dm) | Vendor blobs, modem FW, panel FW, engpc, sepolicy |
| `/data` | `userdata` | Mutable app/config state |
| `/blackbox` | `blackbox` | Flight logs, system logs, export staging |
| `/blackbox/upgrade` | `upgrade` | Firmware package staging |
| `/cache` | `cache` | Cache (small; full OTA zips often do not fit) |
| `/cali` | `cali` | Factory calibration (camera, SDR, wireless) |
| `/factory_data` | `factory` | Factory data view |
| `/tmp` | tmpfs | Scratch (SELinux may block writes while enforcing) |

By-name: `normal`, `normal_2`, `system`, `system_2`, `vendor`, `vendor_2`,
`tos`, `tos_2`, `scp`, `scp_2`, `userdata`, `blackbox`, `cache`, `cali`,
`cali_raw1`, `cali_raw2`, `factory`, `factory_raw`, `upgrade`, `env`,
`panic`, `media`, `meta_raw`, `gpt`. **Absent:** `vbmeta*`, `misc`.

### 4.2 Boot image format (`normal` / `normal_2`)

Pulled `normal_2.img` (32 MiB, sha256
`4ee1146930597f7a9628fe5a78fb9f7d64191ff764c6714ba42865f9ae9ff5f2`):

| Field | Value |
|---|---|
| Magic | `IM*H` at offset 0 |
| Name | `normal` |
| Type tag | `TKRN` |
| Keys | `PRAK` (auth), `TBIE` (enc) |
| Chunks seen | `KERN`, multiple `DTB` |
| Not present | `ANDROID!` bootimg header |

Payload sections are **encrypted** (high entropy); chunk tags include
`KERN` / `KN01–17` / `LRFS` / `LDTB` / `DTB2–6`. Not an `ANDROID!` bootimg.

### 4.3 Verity / dm / slots

From kmsg (`[libfs_mgr] Enabling dm-verity for system (mode 2)`):

```
loading verity table: '1 /dev/block/dm/by-name/system … 4096 4096
158486 158486 sha256 <data_root> <hash_root> 2
ignore_zero_blocks restart_on_corruption'
```

- Hash tree ≈ last 5 MB of the system partition (158486 × 4096 data
  blocks ≈ 649.2 MB of 654.3 MB); **no** `#VERITY` footer.
- Root hash is **not** in plaintext under system/vendor; it is pinned from
  the encrypted boot image (first-stage fstab).
- `restart_on_corruption`: a bad system block triggers reboot.
- `/vendor`: **no verity** (raw `mmcblk0p15` / `p16`).
- No `vbmeta` / `misc` / AVB.

**`env` partition** (DJI `UNR0` KV, plaintext): slot machine keys include
`boot_partition1.slot`, `slot_N.status_active`, `status_bootable`,
`status_successful`, plus `slot_N.system_new_ranges` /
`zero_ranges` + sha1. Flip `status_active` to select which slot boots.
Device API: `unrd -s` / `-d` / `-i`.

Offline dumps of those partitions (sizes observed on a live unit):

```
normal_2.img   32 MiB   IM*H (encrypted payload)
system_2.img  624 MiB   ext4 + in-partition verity tree
vendor_2.img  144 MiB   ext4, no verity
env.img        16 MiB   UNR0 slot KV
```

### 4.4 Mounting images offline (WSL2)

```sh
sudo losetup -fP --show /path/to/system_2.img   # -> /dev/loopN
sudo mkdir -p /mnt/g3-system && sudo mount /dev/loopN /mnt/g3-system
# likewise vendor_2.img -> /mnt/g3-vendor
# sync; umount; losetup -d when done
```

Readable/editable from the mounts: `setup_usb.sh`, `/system/etc/init/*.rc`,
`/vendor/etc/selinux/precompiled_sepolicy`, §7 configs.

```sh
sudo apt install qemu-user-static binfmt-support
# run aarch64 scripts against the mounted tree, e.g. setup_usb.sh

sesearch --allow … -c /mnt/g3-vendor/etc/selinux/precompiled_sepolicy
seinfo -c /mnt/g3-vendor/etc/selinux/precompiled_sepolicy
```

`/system` content changes require regenerating the verity tree and the boot
image root hash. `/vendor` reflash does not. Slot switch: `unrd` / `env` KV,
not GPT rewrite.

### 4.5 Upgrade engine (system rewrite path)

Service `dji_upgrade` (`-j /system/etc/upgrade.json`), gated by
`dji.upgrade_service=1`. `upgrade.json` sets
`upcenter_unsigned_package_name` = `/cache/ota.zip` (unsigned package on
writable `/cache`). CLI: `upgrade_test functest external_upgrade -f <zip>
-b /blackbox/upgrade/`.

---


## 5. Services and binaries

Init rc under `/system/etc/init/` (representative):

`init.e3t.rc`, `init.e3t.usb.rc`, `init.boot.rc`, `init.log.rc`,
`dji_system.rc`, `dji_glasses.rc`, `dji_camera3.rc`, `dji_media_server.rc`,
`dji_media_player.rc`, `dji_blackbox.rc`, `dji_agent.rc`, `dji_amt.rc`,
`dji_arhome.rc`, `dji_audio.rc`, `dji_charger.rc`, `dji_ftpd.rc`,
`dji_hms.rc`, `dji_sec.rc`, `dji_upgrade.rc`, `djiconfigstore.rc`,
`irisdbgd.rc`, plus stock `logd`/`netd`/`vold`/…

| Process | Job |
|---|---|
| `dji_sys` | System state + **message-bus router** + USB bulk FFS |
| `dji_network` | wifi_gnd peer; engpc / USB reconfig (`0x07/0x64`) |
| `dji_wlm` | Wireless link manager |
| `dji_glasses` / `dji_cst` / `dji_cht` | UI / glass; `dji_cst` needs `LD_PRELOAD=libdcam_hook.so` |
| `dji_sdrs_agent` | Sparrow 2 load + air-unit personality |
| `dji_gfsk_agent` | GFSK control / pairing |
| `dji_blackbox` | Logging and export |
| `dji_camera3` / `dji_media_server` / `dji_media_player` | Camera + media / OMX player |
| `dji_upgrade` | OTA (`upgrade.json` → `/cache/ota.zip`) |
| `dji_ftpd` | FTP on port 21 |
| `dji_engpc` | Engineering PC bridge (forked with ADB enable) |
| `dji_hms` / `dji_sec` / `dji_agent` / `dji_amt` / `dji_charger` | HMS, security, agents, charging |
| `adbd` | ADB (`--root_seclabel=u:r:su:s0`); disabled until an `*adb*` USB config |

Boot chain: `start_dji_system` (oneshot, `init.e3t.rc`) →
`start_dji_system.sh` → sources `dji_e3t_platform_config.sh` +
`product_config.sh` (all under verity `/system`; they read many `/data`
flags — §7.1).

On-device bus client: **`duss_shell`** — `msg_send`, `capture --add`,
`ping`, `stat`, `log`, `route_control`; configure with
`config config_id target_machine target_host service_name role_name`
(or `/data/dji/duss_shell.conf`). Default host_id `0x1c01`.

Service props: `dji.system_service=1`, `dji.network_service=1`,
`dji.media_player=1`, …

---

## 6. Filesystem map (what each place is for)

### 6.1 `/system`

| Path | Holds |
|---|---|
| `/system/bin/` | Android toolbox + ~100 `dji_*` binaries (`dji_sys`, `dji_network`, `setup_usb.sh`, `brload`, `unrd`, `dji_fw_verify`, …) |
| `/system/lib64/` | All shared libraries (including `libduml_frwk.so` and friends). `/system/lib` is empty |
| `/system/etc/dji.json` | **Live** product config: services, modem compatibility, **mb_route_table** |
| `/system/etc/commands.json` | Partial command registration dump (not complete; not a runtime census) |
| `/system/etc/init/` | Service rc files |
| `/system/etc/glass.json`, `wlm_cfg.json`, `gfsk_agent_cfg.json`, `upgrade.json`, `dji_media_service.json`, … | Per-subsystem configs |
| `/system/etc/selinux/` | Precompiled SELinux maps |
| `/system/xbin/` | Extra binaries |

### 6.2 `/vendor`

| Path | Holds |
|---|---|
| `/vendor/modem_firmware/sparrow2/` | Modem LK + per-personality images (`wa520`, …) |
| `/vendor/firmware/iris/` | Display controller firmware |
| `/vendor/firmware/` | BT / Wi-Fi board INIs, DSP FW |
| `/vendor/connectivity/firmware/` | GNSS / WCN modem blobs |
| `/vendor/cpld.bit` | CPLD bitstream |
| `/vendor/etc/engpc/` | ENGPC channel / device tables |
| `/vendor/etc/fstab.e3t` | Vendor fstab |
| `/vendor/ta/` | Trusted app related blobs |
| `/vendor/public_key/` | Public keys used by verify paths |

### 6.3 `/data`

| Path | Holds |
|---|---|
| `/data/dji/cfg/` | Config store — see §7 |
| `/data/export/` | File-service / DCS export markers |
| `/data/camera/` | Current camera / proxy / storage user settings — see §7 |
| `/data/upgrade/` | Upgrade state / cached `device_info.json` (can lag the real firmware) |
| `/data/local/tmp/` | Writable scratch for tools |
| `/data/misc/`, `/data/property/` | Android-ish misc / persistent props |
| `us.db`, `nfz.db`, … | Binding / NFZ databases |

Full config-file map: **§7**.

### 6.4 `/blackbox`

| Path | Holds |
|---|---|
| `/blackbox/flightNNNN/` | Per-session logs (diag, gfsk, sdrs UART, flyctrl, …) |
| `/blackbox/flight_latest`, `flight_oldest` | Convenience links |
| `/blackbox/system/` | System logcat sink (`system.log`) and related |
| `/blackbox/camera/`, `/blackbox/codec/` | Camera / codec rings |
| `/blackbox/info/` | Export index material (`export_list.json` path family) |
| `/blackbox/upgrade/` | Staged upgrade payloads |
| `/blackbox/wl/`, `/blackbox/wlm_persistent/` | Wireless link persistence |

### 6.5 `/cali`

| Path | Holds |
|---|---|
| `/cali/camera/` | Camera calibration |
| `/cali/sdr/nvram/` | Active SDR NVRAM + `pigeon_current_type` |
| `/cali/wireless/` | Wireless calibration |

### 6.6 Other roots

| Path | Holds |
|---|---|
| `/cache` | Short-lived cache / OTA attempts |
| `/factory_data` | Factory provisioning view (e.g. USB serial descriptor source) |
| `/tmp` | tmpfs scratch |
| `/mnt` | Mount points / capture scratch |

---

## 7. Configuration files

Configs fall into three layers:

1. **ROM defaults** under `/system/etc/` and `/vendor/etc/` (verity / image).
2. **Mutable runtime** under `/data/` (userdata; survives reboot).
3. **Calibration / factory** under `/cali/` and `/factory_data/`.

Many `/data` files are copies or overlays of a matching `/system/etc/dji_default_*` or `*.json`.

### 7.1 Config store — `/data/dji/`

Service: `dji_config_store` (`/system/bin/dji_config_store`), started by
`djiconfigstore.rc` when `dji.configstore=1` (also seen as
`dji.config_store=1` in properties).

| Path | Role |
|---|---|
| `/data/dji/cfg/` | Config-store + platform flag directory (root-writable) |
| `/data/dji/cfg/top.cfg` | Config-store / sys_perf_monitor backing file (may be empty) |
| `/data/dji/cfg/debug_log` | Verbose boot logging (platform script) |
| `/data/dji/cfg/clean_log_en` | One-shot log wipe; content = log type |
| `/data/dji/cfg/enable_log_debug` | Read by `linker64` (debug level for dynlinked processes) |
| `/data/dji/cfg/media_created` | Media-side created marker |
| `/data/dji/cfg/production_test`, `ssd_en` | Read by `dji_sys` |
| `/data/dji/no_stop_flying` | Read by `dji_sys` |
| `/data/dji/screen_brightness.txt` | `dji_glasses` brightness persistence |
| `/data/dji/amt/` / `amt/state` | AMT; can create `/data/sysmode/disable_shutdown`, `disable_suspend` |
| `/data/dji/duss_shell.conf` | Optional `duss_shell` default config |
| `/data/dji/time_record`, `time_syscounter` | Timekeeping |
| `/data/dji/xtables.lock` | iptables lock |
| `/data/sysmode/*` | Behavior flags (`disable_shutdown`, `disable_suspend`, …) |
| `/data/disp_fifo` | World-writable named FIFO |
| `/data/player_cfg.data` | Runtime override of `player_cfg.json` |

`dji_config_store` uses a hash-keyed param API over the message bus;
`top.cfg` is its on-disk store.

### 7.2 Mutable user / session settings — `/data/`

| Path | Default / sibling | Holds |
|---|---|---|
| `/data/camera/dji_current_camera_dual_us.json` | `/system/etc/dji_default_camera_dual_us.json` | Live camera tree: topmode, camdev, exposure, focus, format, … |
| `/data/camera/dji_current_proxy_us.json` | `/system/etc/dji_default_proxy_us.json` | Proxy camera settings (versioned JSON) |
| `/data/camera/dji_current_storage_us.json` | `/system/etc/dji_default_storage_us.json` | Storage index mode / storage_config |
| `/data/camera/camera_current.tsf` | — | Camera timestamp / TSF state blob |
| `/data/volume.json` | `/system/etc/volume.json` | Headphone / USB-out saved volumes |
| `/data/ms_setting.json` | — | Media-server liveview settings (work mode, mute, MCTF, encode type, scale, …) |
| `/data/media_storage_usr_setting_conf.json` | `/system/etc/media_storage_conf.json` | Which storage device is current |
| `/data/media_file2_setting.json` | `/system/etc/media_file2_setting.json` / `media_file2.json` | Cinema / DCF / entertainment file numbering |
| `/data/dji_debug_camera.xml` | — | Verbose camera debug dump (large) |
| `/data/dji_debug_rcamera.xml` | — | Rear/remote camera debug dump |
| `/data/glasses_statistics.json` | — | Counters (`glasses_boot_cnt`, `motor_start_cnt`, …) |
| `/data/player_cfg.data` | `/system/etc/player_cfg.json` | Player runtime blob (ROM has JSON template) |
| `/data/upgrade/device_info.json` | — | Cached module version list for UI / upgrade (can lag real flash) |
| `/data/upgrade/{backup,debugimgs,signimgs,unsignimgs,zv902,incomptb}/` | — | Upgrade working trees |
| `/data/export/{exist,exported,imported}` | — | DCS / file-service import-export markers |
| `/data/us.db`, `us_uav.db`, `us_factory.db` | — | Binding / user databases |
| `/data/nfz.db` | — | No-fly-zone database |
| `/data/geo_sense_db.bin` | — | Geo sense database |
| `/data/dji_sdrs_agent_pm_*.txt` | — | SDR agent power-manager state / hash / recovery |
| `/data/sysmode_pm_*.txt` | — | Sysmode power-manager state |
| `/data/panel_temp` | — | Panel temperature sampling |
| `/data/boot/boot_count`, `boot_time` | — | Boot counters |

### 7.3 Product / service ROM configs — `/system/etc/`

#### Core product

| File | Purpose |
|---|---|
| `dji.json` | Master product config: services, **mb_route_table**, modem `multi_type_compatibility`, USB bulk endpoints, logging, blackbox hooks |
| `device_table.json` | Host identity (`E3T_ZV902`, `GLASS`/`MASTER`), RNDIS IP `192.168.60.2` |
| `commands.json` | Partial DUML registration dump (incomplete; not authoritative) |
| `process.json` | Per-process log / blackbox defaults |
| `glass.json` | Glass feature flags per air-unit family (`wa233_features`, `wm169_features`, …) |
| `upgrade.json` | Upgrade service: unsigned package path (`/cache/ota.zip`), product lib, feature toggles |
| `blackbox.json` | Blackbox role (`G-E3T`), host type/index, DLS channel modules |
| `dji_bb_dls.json` | Blackbox DLS channel detail |
| `topics.json` | Camera (and related) topic enable masks |
| `dds.json` | DDS agent domains + peer whitelist |
| `sysmode_param_manager.json` | Sysmode parameter manager |
| `thread_desc.json` | Thread naming / description table |
| `memory_mon.json` | Memory monitor |
| `cgroups.json` | cgroup layout |
| `powerhint.json` | Power hints |
| `battery_info.json` | Battery metadata |
| `ac_config.json` | AC / power-path config |
| `image_loader.json` | Image loader |
| `one_button_clear_log_whitelist.json` | Whitelist for one-button log clear |

#### Wireless / modem / link

| File | Purpose |
|---|---|
| `wlm_cfg.json` | Wireless link manager (large) |
| `gfsk_agent_cfg.json` | GFSK agent: host ids, GPIO reset map, RF HW string |
| `wifi_share_cfg.json` | Wi-Fi share feature |
| `wifi_share_pipe.json`, `wifi_vst_share_pipe.json`, `wifi_share_last_frame_pipe.json` | Wi-Fi share media pipes |
| `s2_fastboot.json` | Sparrow2 flash map: which image → which modem GPT partition |
| `hostapd.conf` | SoftAP template (`wlan0`, ssid pattern `zv902`, WPA2) |
| `dnsmasq_wlan0.conf` | DHCP/DNS for `wlan0` AP mode |
| `udhcpd_wlan0.conf` | Alternate DHCP for `wlan0` |

#### Camera / media / display

| File | Purpose |
|---|---|
| `dji_camera.conf`, `dji_camera.tsf`, `dji_camera_codec_bps.conf`, `dji_cs_fst.conf` | Camera service / codec bitrate / FST |
| `dji_default_camera_dual_us.json`, `dji_default_proxy_us.json`, `dji_default_storage_us.json`, `dji_default_audio_us.json` | Factory defaults copied into `/data/camera` / audio paths |
| `dual_sensor_zv902.conf`, `dual_sensor_zv902.sp` | Dual HI556-class sensor setup |
| `hi556_left_param.json`, `hi556_right_param.json`, `hi556_sensor_test.json` | Per-eye sensor params / tests |
| `lsm_config_camera_hi556.json` | LSM / sensor config |
| `optical_distortion_param.json` | Distortion correction |
| `dji_media_service.json` | Media service module load flags (player, file, storage, UVC gate, …) |
| `player_cfg.json`, `recorder_cfg.json` | Player / recorder graphs |
| `omx_config.json` | OMX codec config |
| `media_file2.json`, `media_file2_setting.json`, `media_storage_conf.json` | Media file / storage templates |
| `audio.json` | Audio graph |
| `volume.json` | Default volumes |
| `display_frame_rate_map.json`, `disp_auto_test.json` | Display timing / autotest |
| `app_liveview_pipe.json`, `app_vst_liveview_pipe.json`, `latency_first_lvpipe.json`, `lcdcwb_pipe.json`, `simulator_pipe.json`, `virtual_*_pipe.json`, `vst_*_eye_pipe.json`, `rtp_player_pipe_aac.json` | Liveview / VST / virtual / RTP pipe graphs |
| `ZV902_lv_venc_period_gdr.json` | Liveview encoder GDR period |
| `frame_generate_metadata.json` | Frame metadata generator |
| `codec_debug_conf.json` | Codec debug |
| `default_frame_1080p.nv12` | Placeholder / test frame |

#### Logging / perf / diagnostics

| File | Purpose |
|---|---|
| `sys_perf_common.conf` | sys_perf logger: enable, `log_path=/blackbox/system/sys_perf`, flight/slice limits, ktop size |
| `cam_log_strategy.conf` | Camera log strategy |
| `logutil_pubkey_label_id.cfg` | Logutil decrypt key label |
| `auto_analysis_desc.json` | Auto analysis descriptors |
| `hms_errorcode_list.txt`, `hms_errorcode_remap*.txt`, `hms_diag.xlsm` | HMS error codes / remap / diag workbook |

#### Factory / test harness (mostly CHT/CST/FCT)

`cap_*_cases.conf`, `rec_*_cases.conf`, `*_perf_cases.conf`, `fct_cases.conf`,
`cdt_case.conf`, `ppt_cases.conf`, `test_group_*.conf`, `whitelist_*.conf`,
`plugins.conf`, `filter_test_*.conf`, `aaa/` / `ai_cap*` dirs, `dji_autotest/`,
`dji_autoflight/` — production test case lists and whitelists for camera /
IQ / recorder / display benches.

### 7.4 Vendor configs — `/vendor/etc/`

| Path | Purpose |
|---|---|
| `fstab.e3t` | Vendor partition mount table |
| `config.xml` | Vendor config blob |
| `supl.xml` | SUPL / assisted-GNSS |
| `engpc/chnl/{normal,normal_lite,cali,autotest}.conf` | ENGPC channel profiles |
| `engpc/dev/{ap,cp,pc,wcn,agdsp,sensorhub}.conf` | ENGPC per-device channel maps |
| `selinux/*` | Vendor SELinux policy / contexts |
| `seccomp_policy/` | seccomp for configstore HAL |
| `vintf/` | VINTF manifest / compatibility matrix |

Wi-Fi / BT board INIs and Iris / DSP firmware live under `/vendor/firmware/`
(not `etc`, but configuration payloads for those subsystems).

### 7.5 Calibration and factory

| Path | Purpose |
|---|---|
| `/cali/sdr/nvram/pigeon_current_type` | Active modem personality name (text) |
| `/cali/sdr/nvram/{rf_nvram,cp_nvram,amt,share_info}.bin` (+ `_bak`) | Active / backup NVRAM set |
| `/cali/sdr/nvram/nvram_<personality>/` | Per-personality NVRAM folders |
| `/cali/camera/` | Camera calibration |
| `/cali/wireless/` | Wireless calibration (e.g. `wifi_factory/softmac.bin`) |
| `/factory_data/usb_otg_success`, `ham_cfg_support` | Factory flags |
| `/factory_data/board_id.txt`, `device_id.txt` | Board / device id files |
| `/factory_data/device.p12` | Device credential store |
| `/factory_data/camera/*.cali` | Per-unit camera cal files |

### 7.6 Persistent link state — `/blackbox/`

| Path | Purpose |
|---|---|
| `/blackbox/wlm_persistent/session_id.txt` | WLM session id |
| `/blackbox/wl/` | Wireless-link persistent state |
| `/blackbox/info/` | Export list / info JSON consumed by bulk log pull |
| `/blackbox/system/sys_perf/` | Destination of `sys_perf_common.conf` logs |

### 7.7 How defaults relate to `/data`

```
/system/etc/dji_default_camera_dual_us.json  →  /data/camera/dji_current_camera_dual_us.json
/system/etc/dji_default_proxy_us.json        →  /data/camera/dji_current_proxy_us.json
/system/etc/dji_default_storage_us.json      →  /data/camera/dji_current_storage_us.json
/system/etc/volume.json                      →  /data/volume.json
/system/etc/player_cfg.json                  →  /data/player_cfg.data (runtime form)
/system/etc/dji.json                         →  (read directly; not copied)
/system/etc/s2_fastboot.json                 →  paths into /vendor/modem_firmware + /cali/sdr/nvram
```

ROM configs are authoritative for routing, modem compatibility, and service
wiring. `/data` holds user-facing settings, counters, upgrade cache, and the
config-store file. `/cali` holds radio/camera calibration that must survive
firmware slot switches.

---

## 8. How to use DUML

### 8.1 Prerequisites

1. Goggles awake, USB connected.
2. Host gadget in **boot** config (`rndis,mass_storage,bulk,acm`) so
   interface 4 exists. If ADB is already up, DUML bulk is gone — power-cycle
   first (§11).
3. Close DJI Assistant (`DJIService`) so it does not own the bulk interface.
4. Talk USB bulk **interface 4** via `duml_dial.py` (pyusb or
   `usb0link` / Assistant’s libusb0 DLL — §8.3).

### 8.2 Frame layout (DUML v1)

```
offset  field
0       SOF = 0x55
1-2     length (bits 0-9) | version (bits 10-15); version = 1
3       header checksum (CRC-8)
4       sender   = (module_type & 0x1f) | (index << 5)
5       receiver = same encoding
6-7     sequence (LE)
8       flags (encryption / ack type / packet type)
9       cmd_set
10      cmd_id
11…     payload
last-2  CRC-16 LE (reflected, poly 0xA001)
```

Typical host sender: **`0x2a`** (PC index 1).

### 8.3 Host dialer (`duml_dial.py`)

Companion scripts (same directory):

| File | Role |
|---|---|
| `duml_dial.py` | Builds DUML v1 frames; exchanges over USB bulk iface 4 |
| `usb0link.py` | libusb0 fallback when Assistant’s filter owns MI_03–MI_07 |

**USB path.** Tries pyusb/libusb-1.0 first (`2CA3:0020`, claim iface 4,
EP OUT `0x04` / IN `0x85`). On failure, loads `usb0link` → Assistant’s
`libusb0.dll` (override with env `LIBUSB0_DLL`). Close `DJIService` before
opening, or claim may fail / stall the endpoints.

**Common modes**

```
# Single framed exchange (payload hex first)
python duml_dial.py once <payload_hex> <recv> <sender> <cmd_set> <cmd_id> <attr>

# Convenience: set/id first, defaults recv=0xbc sender=0x2a attr=0x21
python duml_dial.py send <cmd_set> <cmd_id> <payload_hex> [recv] [sender] [attr]

# Identity probe (GENERAL 0x01 → glass 0xbc)
python duml_dial.py hello

# Batch probes from a file (keeps one USB claim; prefer over many short processes)
python duml_dial.py batch <file> [recv] [sender]
# line format: label attr payload_hex [cmd_set] [cmd_id] [seq] [ms]

# Sweep / map handlers
python duml_dial.py dial <sets_csv> <ids_csv>
python duml_dial.py addrsweep <cmd_set> <cmd_id> [payload_hex] [lo] [hi]
python duml_dial.py idscan <recv> <cmd_set> <lo> <hi> [payload_hex]
python duml_dial.py listen [ms]
```

Examples:

```
# Version inquiry → glass 0xbc
python duml_dial.py once 00 bc 2a 00 01 40

# Get serial number → glass 0xbc
python duml_dial.py once 00 bc 2a 00 51 40

# Enable ADB (see §9)
python duml_dial.py once 01 1b 2a 07 64 40
```

On Windows, `duml_dial` opens via `usb0link` first (Assistant’s libusb0
filter). If it still reports unreachable, clear halt / reseat the cable,
or power-cycle (§11).

On-device (ADB already up), the same DUML bus is also reachable as abstract
sockets `@/duss/mb/0xNNNN`.

### 8.4 Useful commands

| cmd_set | cmd_id | Name | Notes |
|---|---|---|---|
| `0x00` | `0x00` | Ping | ACK |
| `0x00` | `0x01` | Version Inquiry | returns version string |
| `0x00` | `0x0b` | Reboot Chip | ACK (chip/module reboot semantics) |
| `0x00` | `0x0c` | Get Device State | ACK |
| `0x00` | `0x2a` | FileTrans General Trans | file service peer `0x5d` (blackbox) |
| `0x00` | `0x4f` | Get Cfg File | config record |
| `0x00` | `0x50` | Set Serial Number | write SN |
| `0x00` | `0x51` | Get Serial Number | read SN |
| `0x00` | `0xff` | Query Device Info | device info |
| `0x07` | `0x64` | *(Wi-Fi / engpc)* | payload `01` to `0x1b` enables ADB |

Command sets (registry names):

| set | Name |
|---|---|
| 0x00 | General |
| 0x01 | Special |
| 0x02 | Camera |
| 0x03 | Flight Control |
| 0x04 | Gimbal |
| 0x06 | Remote Control |
| 0x07 | Wi-Fi |
| 0x08 | DM36x |
| 0x09 | HD Link |
| 0x0a | Vision |
| 0x0b | Simulator |
| 0x0d | Battery |
| 0x11 | ADSB |
| 0x12 | BVision |
| 0x15 | Glass |

Per-id names for many sets come from the public Wireshark DUML dissectors
(`o-gs/dji-firmware-tools`). The device’s own route/config authority is
`dji.json`. `commands.json` is only a partial registration table.

### 8.5 File transfer

General file transfer is **cmd_set `0x00` / cmd_id `0x2a`**, implemented in
the DUML framework as `common_file_trans`. Address the **blackbox** peer
(`0x5d`) for `/blackbox/...` paths. Assistant’s bulk log download uses the
same USB pipe with TRANS window acknowledgements (`ack_open` /
`ack_prog` / `ack_done`).

---

## 9. How to turn on ADB

Production boots without ADB (`setup_usb.sh` →
`rndis,mass_storage,bulk,acm`). Enable over DUML:

1. Boot gadget with DUML on iface 4 (power-cycle if needed).
2. Send `cmd_set 0x07`, `cmd_id 0x64`, payload `01`, sender `0x2a`,
   receiver `0x1b`, attr `0x40`:

   ```
   python duml_dial.py once 01 1b 2a 07 64 40
   ```

   (Fallback: `usb0link.Link(iface=4)` or reseat — §8.3.)
3. Wait ~5–10 s. Gadget becomes **`acm,adb`** (DUML bulk and RNDIS are
   gone for this session).
4. `adb devices` — no RSA prompt (`ro.adb.secure` empty, `ro.debuggable=1`).
5. Shell: `uid=0`, `u:r:su:s0`.

Handler path: `none` → `rndis,mass_storage,bulk,acm` → `acm,adb`, fork
`dji_engpc`.

`service.adb.tcp.port` is already `5555` from `init_usb2`. TCP ADB still
needs `adbd` running (the enabler starts it; production config alone does
not). RNDIS + TCP without the enabler: host static IP to device `usb0`
(typically `192.168.2.1`), but adbd is not up until an `*adb*` config.

Do **not** `setprop ctl.restart adbd` — that can drop the whole gadget
(USB watchdog). Restore DUML with a hardware power cycle (§11). ADB does
not survive production reboot (`setup_usb.sh` again).

SELinux permissive (for `/tmp`, `/dev`, `/proc/sysrq-trigger` under su) is
a `/dev/mem` byte — address is per kernel build (§10). Root shell does not
require it. Some boots allow `setenforce 0` from adb; others need
devmem. Prefer:

```
adb shell runcon u:r:dji_services:s0 setprop <key> <value>
```

for property writes that the su domain cannot perform.
---

## 10. SELinux permissive — deriving the `/dev/mem` address

`setenforce` is neverallowed for the adb shell. `/dev/mem` is still open to
uid 0 while enforcing, so the practical switch is a one-byte write inside
`struct selinux_state` in kernel RAM. That physical address moves whenever
the kernel image changes — **re-derive it on every new incremental /
firmware version**.

### 10.1 Why you cannot just look it up

On these kernels:

- `/proc/kallsyms` is empty even as root with `kptr_restrict=0`.
- `/proc/config.gz` is absent.
- OTA `normal.img` is an encrypted IM\*H container, so you usually cannot
  pull a plaintext `Image` / `vmlinux` from the update package.

The kallsyms tables **are** still in live kernel memory. Dumping RAM from
the kernel load address and rebuilding the table is how the address is found.

### 10.2 Addresses are per kernel build

Do not reuse a `selinux_state` physical address from another firmware.
Wrong-kernel constants typically read as zero / nonsense — that is the
tell that you must re-derive (§10.3–10.5).

### 10.3 Dump kernel memory

With ADB already up (§9):

```sh
# ~30 MiB starting at physical 0x80000 (kernel load; bs=4096 → skip=128)
adb exec-out "dd if=/dev/mem bs=4096 skip=128 count=7728 2>/dev/null" > kdump.bin
```

`dd` stops when it hits reserved `/proc/iomem` ranges past the kernel; that
is expected. Delete `kdump.bin` when finished — it is a live kernel snapshot.

### 10.4 Rebuild kallsyms and locate `selinux_state`

Tool: `kallsyms_from_dump.py` (arm64, little-endian,
`CONFIG_KALLSYMS_BASE_RELATIVE`, usual 8-aligned table layout):

`offsets[] | relative_base | num_syms | names | markers[] | token_table[] | token_index[]`

```sh
python kallsyms_from_dump.py kdump.bin --load-phys 0x80000 \
  --write syms.txt --grep selinux_state
```

Successful output looks like:

```
relative_base=0xffffffc010080000 num_syms=…
0xffffffc0…… phys 0x01…… Bselinux_state
```

Also resolve `selinux_avc` and `selinux_ss` from the same symbol list — they
are used in the structural check below.

**Sanity check the rebuilt table before trusting any address.** Every kallsyms
array is 8-aligned. A 4-aligned false start still produces a plausible-looking
table but pairs each name with its neighbour’s address. Verify a known symbol
first, e.g. `kimage_voffset` must hold `0xffffffc010000000` on these builds.

Optional: disassemble the sysfs reader to confirm the flag offset:

```sh
python disasm_fn.py kdump.bin sel_read_enforce --kallsyms syms.txt
# expect something like: ldrb wN, [xM, #1]  on fsi->state
```

### 10.5 Verify `struct selinux_state` before writing

Read 32 bytes at the candidate physical address (busybox `devmem` or a short
`dd`). Layout used on these kernels:

| Offset | Field | Expected while enforcing |
|---|---|---|
| +0 | packed status word | `0x01000100` (LE bytes often seen as `00 01 00 01 …`) |
| +1 | **`enforcing` flag** | `0x01` |
| +16 | pointer | virtual address of `selinux_avc` (matches kallsyms) |
| +24 | pointer | virtual address of `selinux_ss` (matches kallsyms) |

After a successful permissive write, the status word becomes `0x01000000`
(flag byte cleared). If +16 / +24 do not match the symbols you just rebuilt,
**stop** — you have the wrong object.

### 10.6 Flip, check, restore

```sh
# read first
adb shell '/sbin/busybox devmem <STATE_PHYS> 32'
# e.g. 0x01000100

# permissive (write the byte at STATE_PHYS+1)
adb shell '/sbin/busybox devmem <STATE_PHYS+1> 8 0x00'
adb shell getenforce          # Permissive (when the shell can read it)
# or: cat /sys/fs/selinux/enforce

# back to enforcing
adb shell '/sbin/busybox devmem <STATE_PHYS+1> 8 0x01'
```

Notes:

- A reboot restores enforcing (and clears ADB on production cmdline units).
- The store-side write does **not** flush AVC the way a real `setenforce`
  path does; expect a few seconds of stale-cache behaviour either way.
- **init** may still apply its own boot-time enforcing view for some
  property ops; use `runcon u:r:dji_services:s0 setprop …` when needed.
- Permissive unlocks under su: `/tmp`, `/dev`, `/proc/sysrq-trigger`.
  `/data` and `/blackbox` are already writable while enforcing.

### 10.7 Checklist for a new firmware

1. Enable ADB (§9).
2. Record `ro.build.version.incremental` and `uname -a` / kernel release.
3. Dump `kdump.bin` (§10.3).
4. Run `kallsyms_from_dump.py` → note `selinux_state` phys (§10.4).
5. Confirm `kimage_voffset` and `selinux_avc` / `selinux_ss` pointers (§10.4–10.5).
6. Read the status word; only then write the +1 byte (§10.6).
7. Keep a private note of `(incremental → phys)` for that firmware only.
8. Delete `kdump.bin`.

---

## 11. How to reboot properly (and get DUML back)

ADB mode tears down the DUML bulk interfaces. A reboot (or full power
cycle) runs `setup_usb.sh` again and restores the boot gadget
(`rndis,mass_storage,bulk,acm`) so iface 4 / `duml_dial` work again.

| Method | Works? | Notes |
|---|---|---|
| `adb reboot` | **No** | Init ignores it; boot_id unchanged |
| `setprop sys.powerctl reboot` | **No** | Refused |
| Hardware power off ~5 s, on with USB | **Yes** | Always works; no SELinux step |
| `echo b > /proc/sysrq-trigger` | **Yes** | Needs SELinux **permissive** first (§10); su cannot write sysrq while enforcing |

### 11.1 Software path: permissive → sysrq → DUML

With ADB already up (`acm,adb`):

1. **Derive** `selinux_state` for *this* incremental (§10.3–10.5). Do not
   reuse an address from another firmware.
2. Confirm the status word at `STATE_PHYS` reads `0x01000100` while enforcing.
3. **Permissive** — clear the flag byte at `STATE_PHYS+1`:

   ```sh
   adb shell '/sbin/busybox devmem <STATE_PHYS+1> 8 0x00'
   adb shell 'cat /sys/fs/selinux/enforce'   # expect 0
   ```

4. **Reboot** (always `sync` first if you wrote persistent files):

   ```sh
   adb shell 'sync; echo b > /proc/sysrq-trigger'
   ```

   ADB drops immediately. Wait ~5–15 s.
5. **Confirm boot gadget:** Windows shows RNDIS + mass storage + `MI03`–`MI07`
   (libusb0), **no** “ADB Interface”. Then:

   ```sh
   python duml_dial.py hello
   # expect GENERAL 0x01 ACK from glass 0xbc
   ```

6. ADB is off again on production units. Re-enable with `07/64` (§9) when needed.

### 11.2 Hardware path (no permissive needed)

1. Power the goggles fully off (~5 s).
2. Power on with USB attached.
3. Wait for boot gadget (RNDIS + `MI04`, no ADB).
4. `python duml_dial.py hello`

Unclean sysrq without `sync` can leave zero-length files under `/vendor`
or other writable mounts — prefer `sync` when you have been writing.

---

## 12. Network services (RNDIS up)

No DHCP. Set a static host address on the RNDIS adapter (typical pair:
host `192.168.2.2` ↔ device `192.168.2.1`).

| Port | Process | Purpose |
|---|---|---|
| TCP 21 | `dji_ftpd` | FTP |
| TCP 1415 | `irisdbgd` | Display controller debug |
| TCP 8902 | `dji_sdrs_agent` | Modem DA log stream |
| UDP 9003 | `dji_sw_uav` | Media / telemetry transport |
| UDP 7400, 7412–7417 | DDS | Discovery (often loopback-bound) |
| TCP 5555 | `adbd` | TCP ADB when adbd is running (`service.adb.tcp.port`) |
| TCP 5037 | `adbd` | local ADB server side |

---

## 13. Air-unit support table (retail-class firmware)

From `dji.json` `multi_type_compatibility`:

| drone_name | drone_type | sdr_id | Known product |
|---|---|---|---|
| wa520 | 94 | 0x8801 | Avata 2 |
| wa233 | 90 | 0x8001 | Air 3 |
| wa140 | 93 | 0x8601 | Mini 4 Pro |
| wm1695 | 80 | 0x2828 | WM line |
| wa521 | 104 | 0xa601 | O4 family |
| za530_lite | 113 | 0xbe01 | — |
| za530_pro | 114 | 0xbc01 | — |
| wa020 | 124 | 0x009e | O3-class |
| wa530 | 127 | 0x009f | Avata 360 |

Engineering builds may ship a shorter list (often wa520/wa233/wa140 only).
Switching personality is handled by `dji_sdrs_agent`, not by hand-editing
NVRAM alone.

---

## 14. Live video and PiP

| Path | Fact |
|---|---|
| `/proc/display/testcmd` dumpframe | Captures decoded NV12 / UI ARGB planes |
| Stock UI PiP | Built-in: drone feed + goggles camera via camcap/tau liveview bus |
| `disp_mode:pip` | Settable liveview mode (`dji_cst` / tau maps) |
| `source_camera[0xNN]` | Liveview subscribe source ids on DDS |
| `dji_media_player` | OMX player; modes `START_BY_CAMERA` / `START_BY_MEDIA_SERVER` / `START_BY_PLAYER`; config `/system/etc/player_cfg.json`, override `/data/player_cfg.data`; dump path `/blackbox/mediaDump/` |
| Host UVC gadget (`sys.usb.config=uvc`) | PID `0021`; frames need media work-mode, not config alone |
| UDP `:9003` | Media/telemetry transport; video needs work-mode selected |
| UVC capture devices | `uvcvideo` loaded; nodes appear when a device attaches |

---

## 15. Firmware packages

Signed packages are IM\*H containers. On-device helper:
`/system/bin/dji_fw_verify`.

- Goggle modules (`type ZV90`, name/chunk `2805`) decrypt to zip payloads.
- Many modem/boot-chain verifies succeed but write **all-zero** output
  (signature check only on the AP).
- Flash reconstructed images to the **inactive** A/B slot; keep the other
  slot as fallback. Slot switch via `unrd` / `env`. Avoid rewriting the
  bootloader boot area unless that is the intended change.

---

## 16. Quick cheat sheet

```
# Identity over ADB
adb shell getprop ro.product.model
adb shell getprop ro.build.version.incremental
adb shell getprop ro.dji.build.version

# Enable ADB over DUML (boot gadget required)
python duml_dial.py once 01 1b 2a 07 64 40

# Version / SN over DUML
python duml_dial.py once 00 bc 2a 00 01 40
python duml_dial.py once 00 bc 2a 00 51 40

# Derive selinux_state (§10) then permissive + sysrq → DUML (§11.1)
adb exec-out "dd if=/dev/mem bs=4096 skip=128 count=7728 2>/dev/null" > kdump.bin
python kallsyms_from_dump.py kdump.bin --load-phys 0x80000 --write syms.txt --grep selinux_state
# verify struct (§10.5), then:
adb shell '/sbin/busybox devmem <STATE_PHYS+1> 8 0x00'
adb shell 'sync; echo b > /proc/sysrq-trigger'
# wait for RNDIS+MI04 (no ADB), then:
python duml_dial.py hello

# Or hardware: power off ~5s, on with USB (§11.2)

# RNDIS (production): host static 192.168.2.2, device usb0 192.168.2.1
# unrd slot / env KV: unrd -i | unrd -s <key> <value>
```
