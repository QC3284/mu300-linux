# Linux on the ZTE F50 / MU300

[![Latest Release](https://img.shields.io/github/v/release/dikeckaan/mu300-linux?logo=github)](https://github.com/dikeckaan/mu300-linux/releases/latest)
[![Total Downloads](https://img.shields.io/github/downloads/dikeckaan/mu300-linux/total?color=blue&logo=github)](https://github.com/dikeckaan/mu300-linux/releases)
[![Stars](https://img.shields.io/github/stars/dikeckaan/mu300-linux?logo=github)](https://github.com/dikeckaan/mu300-linux/stargazers)
[![Forks](https://img.shields.io/github/forks/dikeckaan/mu300-linux?logo=github)](https://github.com/dikeckaan/mu300-linux/network/members)
[![Issues](https://img.shields.io/github/issues/dikeckaan/mu300-linux?logo=github)](https://github.com/dikeckaan/mu300-linux/issues)
[![License](https://img.shields.io/badge/license-MIT%20%2F%20GPL--2.0-blue)](LICENSE)

The ZTE F50 is a pocket 5G router. This project turns it into a small Linux computer: **Ubuntu 24.04 LTS** or
**OpenWrt**, with SSH, Wi-Fi, Bluetooth and its 5G modem working. Android stays on the device, and you can go back
to it at any time.

Think of it as a Raspberry Pi that already has a 5G modem, a Wi-Fi access point and 32 GB of storage inside.

> **Türkçe:** ZTE F50 / MU300'ü küçük bir Linux bilgisayarına çevirir: Ubuntu 24.04 veya OpenWrt; SSH, Wi-Fi,
> Bluetooth ve 5G modem çalışır. Android cihazda kalır, istediğiniz an geri dönersiniz. Kurulum: önce
> `./install.sh --check` ile cihazınıza bakın, sonra `./install.sh` ile kurun; `./uninstall.sh` ile kaldırın.

---

## What you get

* **A real Linux system**, not an app or a container: Ubuntu 24.04 LTS with systemd and `apt`, or OpenWrt with its
  LuCI web interface.
* **Internet over 5G/LTE**, shared with everything connected to the device.
* **A Wi-Fi hotspot** (5 GHz or 2.4 GHz) and **USB networking**: plug it into a computer and it shows up as a network adapter.
* **SSH access** at `192.168.77.1`, plus a USB serial console.
* **Bluetooth** and the **Mali GPU** (OpenCL; no screen output).
* **`mu300-toolkit`**, a menu like `raspi-config`: temperatures, CPU and RAM use, network speeds, performance
  profiles, stress tests, VPN and services.
* **Android stays installed.** One command switches back.

## What it costs you

* **Android and Linux share the device.** Only one runs at a time; a reboot switches between them.
* **No screen output.** HDMI over USB-C does not work (the power-delivery chip never answers), so this is a headless
  machine you use over SSH or the web interface.
* **No sound.** The speaker and microphone path does not work yet.
* **1.4 GB of RAM.** The modem firmware permanently reserves the rest.

## Before you start

Your device must already be **rooted and unlocked** (it must already boot a modified Android boot image), and you
need `adb` on your computer. Getting to that point is not part of this project.

> **Warning.** Installing writes to the `boot_b` and `misc` partitions. If something goes badly wrong you may need a
> recovery tool (SPD/BROM) to revive the device. On the usual 64 GB device Android, its data and the partition table
> are never modified. The **32 GB variant** is the exception: it has no free space at all, and the installer offers to
> make some by shrinking `userdata` — that rewrites the partition table and erases everything in Android, it is
> experimental, and it asks first. Take a full backup with `tools/backup-device.sh` before going that way.
> There is always some risk. Nothing here is endorsed by ZTE or Unisoc.

**What protects you:**
* Linux is installed into empty, unused space on the internal storage; Android's partitions are not touched (except on the 32 GB variant, where you can choose to shrink `userdata` to create that space).
* Linux starts as a "trial boot". If it fails to start, the bootloader returns to Android by itself.
* `./uninstall.sh` puts everything back.

**You need:**
* A ZTE F50 / MU300, rooted, connected by USB, with USB debugging enabled.
* A computer with `adb` and Python 3:
  * **macOS or Linux:** also `lz4` and `curl` (both usually already installed).
  * **Windows 10/11:** PowerShell, plus `pip install lz4`. Use `install.ps1` / `uninstall.ps1` below.
* About 15 minutes.

## Install

**Step 0 — back up what cannot be replaced (recommended).**

```sh
tools/backup-device.sh          # macOS / Linux, device in rooted Android
```

This copies your unit's own data — `prodnv`, the modem calibration and IMEI partitions, the bootloader chain — to
your computer and verifies every dump against the device. Installing never touches these, but if they are ever lost
no firmware download can bring them back, and the modem stays broken. Keep the folder somewhere safe and out of any
repository: it contains your IMEI.

**Step 1 — check your device.** This only reads; it writes nothing.

```sh
./install.sh --check          # macOS / Linux
.\install.ps1 -Check          # Windows (PowerShell)
```

It reports the storage size, where Android's partitions end and how much free space follows them. On the 64 GB
device that is about 32 GiB.

If it reports none at all, you have the **32 GB variant**, where `userdata` fills the disk. The installer can make
room by shrinking it — that erases everything in Android and rewrites the partition table, so it is experimental
and it asks first. Back the device up with `tools/backup-device.sh` before saying yes. If the numbers look like
neither case, stop and open an issue with what `--check` printed; they identify the variant.

**Step 2 — install.**

```sh
./install.sh                  # macOS / Linux
.\install.ps1                 # Windows
```

It asks a few questions (Ubuntu, OpenWrt or both; which one boots; a password), downloads the ready-made images,
copies the Wi-Fi and modem files from your own device, shows exactly what it is about to write, and waits for you to
type `INSTALL`. Then it reboots into Linux.

If Linux is already installed it asks whether to **update** or **wipe**:

* **update** — reinstalls the systems but keeps your settings and data: `/etc/mu300` (hotspot, VPN, toolkit), user
  accounts and home directories, `/usr/local`, SSH host keys, OpenWrt's UCI config, and the services you enabled
  yourself.
* **wipe** — erases the Linux filesystem and installs from scratch.

If the device is running Linux rather than Android when you start, the installer notices and offers to reboot it
into Android for you over SSH.

**Step 3 — log in.** Wait about a minute, then on the computer it is plugged into:

```sh
ssh ubuntu@192.168.77.1        # the password you chose during the install
```

For OpenWrt use `ssh root@192.168.77.1`, or open `http://192.168.77.1` in a browser for LuCI.

The Wi-Fi network the device broadcasts is its hotspot; unless you chose otherwise it uses the name and password
copied from Android.

## Everyday use

`sudo mu300-toolkit` opens a menu for everything below. The direct commands:

| I want to… | Command |
|---|---|
| Watch temperatures, CPU, RAM, network speed | `mu300-toolkit top` |
| Make it faster, or cooler and quieter | `sudo mu300-toolkit profile performance` (also `eco`, `balanced`) |
| Test stability under load | `sudo mu300-toolkit stress all 10` |
| Check the mobile connection | `sudo mobile-data status` |
| Set the APN | Ubuntu: `/etc/mu300/mobile-data.conf` (`MU300_APN`, `MU300_PDP_TYPE`). OpenWrt: LuCI → Network → Interfaces → wan, or `uci set network.wan.apn='…'; uci commit network; ifup wan`. Leave it empty to keep the context the SIM defines, which is what most carriers expect |
| Change the Wi-Fi name or password | edit `/etc/mu300/hotspot.conf`, then `sudo systemctl restart mu300-hotspot` |
| Connect the device to someone else's Wi-Fi | `sudo mu300-toolkit` → Network → Wi-Fi → "Join a network", or `sudo wifi-client scan` then `sudo wifi-client connect "NAME" "PASSWORD"` |
| Update to the newest release | `sudo mu300-update check` then `sudo mu300-update apply` |
| Switch between OpenWrt and Ubuntu | `sudo mu300-os openwrt` / `sudo mu300-os ubuntu` |
| Failed boots in a row before it falls back to Android (1-6, default 5) | `sudo mu300-next-boot attempts N` |
| Go back to Android | `sudo mu300-next-boot android`, then `sudo reboot` |
| Return to Linux from Android | `su -c mu300-linux` on the device (see below), or `boot/android-boot-linux.sh boot-linux-slotb.img` from a computer |
| Send all traffic through a VPN | see below |

### Starting Linux from Android without a computer

`android/magisk/build.sh` builds a small Magisk module. Once it is installed, the Magisk app gets an **Action**
button that reboots the device into Linux, and `su -c mu300-linux` does the same from a terminal
(`su -c 'mu300-linux status'` just shows which system is on which slot). It writes only the same 32 bytes of
`misc` that the installer does. See [android/magisk/README.md](android/magisk/README.md).

### VPN

The device can send its own traffic **and** everything from connected clients through a VLESS server. The default
engine is [Xray](https://github.com/XTLS/Xray-core) behind [hev-socks5-tunnel](https://github.com/heiher/hev-socks5-tunnel)
on a kernel TUN; `ENGINE=sing-box` in the config switches back to sing-box. Links that ask for `allowInsecure`
work: Xray 26 dropped that option, so the server's certificate is fetched once, pinned, and re-fetched by itself
when the server renews it. The kill switch (`KILL_SWITCH=1`) only works with `ENGINE=sing-box` for now; an
existing configuration that has it on stays on sing-box after an update.

```sh
sudo cp /etc/mu300/vpn.conf.example /etc/mu300/vpn.conf
sudo nano /etc/mu300/vpn.conf         # paste your vless:// link into VLESS_URI, set ENABLE=1
sudo systemctl enable --now mu300-vpn
mu300-vpn status
```

### Updating

The device can update itself from a published release, without a computer:

```sh
sudo mu300-update check      # installed version vs newest release
sudo mu300-update apply      # download, unpack, switch; then reboot
sudo mu300-update rollback   # back to the previous version
```

`mu300-toolkit` offers the same under System -> Software update. Your settings, users, `/usr/local` and the vendor
files (Wi-Fi firmware, Android modem userspace) are carried over, and the previous version is kept as `<os>.old` for
a rollback until you run `mu300-update clean`. The new filesystem is unpacked beside the old one and only swapped in
at the end, so an interrupted download cannot leave a half-updated system.

The kernel and the boot image are **not** updated this way: they have to be built with your device's own Android
files, which only `./install.sh` on a computer can do.

## Uninstall

With the device back in Android:

```sh
./uninstall.sh                # macOS / Linux
.\uninstall.ps1               # Windows
```

It makes Android the boot system again, restores the second boot partition and erases the Linux filesystem. Your
Android data is left alone, unless you ask it to give the space back (see below). You choose how thorough the erase is:

* **secure** (default) — overwrites the whole Linux region and then verifies it is empty, so your files are really
  gone. Takes a few minutes.
* **quick** — only erases the filesystem headers; the files stay readable on the flash until the space is reused.
* **keep** — leaves the Linux filesystem alone; it simply never boots again.

If you shrank `userdata` to make room on the 32 GB variant, it then offers to grow it back over the freed space.
That is off by default and asks twice, because on the 64 GB device the same answer would hand Android the free
area it has always had — and like the shrink, it erases Android's data again.

Like the installer, it offers to reboot the device from Linux into Android first.

## What works and what does not

| | |
|---|---|
| Ubuntu 24.04 LTS / OpenWrt 25.12 | ✅ boots, no failed services |
| Mobile data (5G NSA / LTE) | ✅ shared with Wi-Fi and USB clients; reconnects by itself after modem resets |
| Wi-Fi access point | ✅ 5 GHz (802.11ac) or 2.4 GHz, one at a time |
| USB network + serial console | ✅ `192.168.77.1`, `screen /dev/cu.usbmodem* 115200` |
| SSH, telnet | ✅ |
| Bluetooth | ✅ BlueZ, scanning works |
| GPU (Mali-G57) | ✅ OpenCL 3.0, headless |
| Storage | ✅ about 32 GB in the unused area of the internal eMMC on the 64 GB device; on the 32 GB one you choose the split with Android |
| RAM | ✅ 1.4 GB usable (the modem firmware keeps the rest) |
| Temperature control, status LEDs, SIM tray | ✅ |
| Back to Android, automatic rollback | ✅ |
| Screen output (HDMI over USB-C) | ✗ the USB-C power chip never answers, so no display |
| Sound | 🚧 the card comes up (`sprdphone-sc2730`, 19 PCM devices), the audio DSP loads and answers, and calls connect — but no audio moves: every scene takes one buffer and stops. Android does not get further on this board either ([FINDINGS 24](docs/FINDINGS.md)) |
| Mainline kernel (6.18) | 🚧 experimental, see [`upstream/`](upstream/) |

## How it works, in short

The device has two Android boot slots, A and B. Android lives on slot A and is left alone. The installer puts a
custom Linux kernel into slot B and marks it as a one-time trial. At boot, a small startup program loads the
device's drivers, finds the Linux filesystem in the unused part of the internal storage and starts Ubuntu or OpenWrt
from it. If Linux ever fails to start, the bootloader falls back to Android by itself. Three small Android programs
keep running inside Linux in a sandbox, because the modem needs them.

The kernel is built from ZTE's published (GPL) source. The reasoning behind each step is in
[`docs/FINDINGS.md`](docs/FINDINGS.md), and the full build is in [`docs/BUILD.md`](docs/BUILD.md).

## Common problems

**The device does not come back after installing.** Wait two minutes. If there is still nothing, unplug and replug
it: the bootloader will have returned to Android on its own. Collect logs with `tools/collect-logs.sh`.

**No internet.** Check that the SIM has a data plan, then run `sudo mobile-data status`. A missing plan looks like a
connection that keeps dropping.

**Websites think you are in another country.** The device has no GPS, so sites guess from the IP address; mobile
operators and VPN servers often look like a different city.

**I forgot the password, and Linux boots by default.** You do not need to log in to get out:

1. **Back to Android:** unplug the device about ten seconds after it powers on, then plug it in again. The
   bootloader sees an unfinished boot and falls back to Android by itself (`mu300-boot-ok` only confirms a boot
   ~30 s after the system is up, so an interrupted boot never counts as successful).
2. **Set a new password** from your computer, without booting Linux:
   ```sh
   tools/reset-password.sh            # ubuntu, openwrt or both
   ```
   It mounts the Linux filesystem from Android and rewrites the password hash, keeping all your data.
3. Start Linux again with `boot/android-boot-linux.sh work/boot-linux-slotb.img`, or reboot if Linux is the default.

Re-running `./install.sh` and choosing **update** also sets a new password and keeps your data.

**Downloads are slow.** GitHub's release CDN throttles single connections in some regions (0.2 MB/s on a
180 Mbit/s line here). The installer already downloads in 8 parallel chunks, which measured 8x faster; set
`MU300_FETCH_JOBS` to change that, or point `MU300_RELEASE_URL` at your own mirror.

**Never use OpenWrt's `sysupgrade` or flash OpenWrt firmware images here.** They are written for ordinary computers
and would overwrite the device's storage. A normal `apk upgrade` is fine, except `kernel` and `kmod-*` packages.

## For developers

* [`docs/BUILD.md`](docs/BUILD.md) — build the kernel and images yourself (`kernel/build-all.sh` does it in one step).
* [`docs/FINDINGS.md`](docs/FINDINGS.md) — everything learned about this hardware and why each workaround exists.
* [`docs/DISTROS.md`](docs/DISTROS.md) — running other distributions (ImmortalWrt, Arch Linux ARM, Debian, Kali)
  and what the 5.4 kernel rules out.
* [`upstream/`](upstream/) — the mainline 6.18 kernel port.
* [Releases](https://github.com/dikeckaan/mu300-linux/releases) — prebuilt images. They contain **no proprietary
  files**; the installer takes those from your own device.
* [Release Download Stats](https://tooomm.github.io/github-release-stats/?username=dikeckaan&repository=mu300-linux) — detailed per-asset download metrics across all versions.
* [Traffic & Clones](https://github.com/dikeckaan/mu300-linux/graphs/traffic) — GitHub visitor insights and clone graphs.

| Path | Contents |
|---|---|
| `install.sh`, `uninstall.sh` | installer and remover for macOS/Linux |
| `install.ps1`, `uninstall.ps1` | the same for Windows (PowerShell) |
| `kernel/` | kernel build environment, config, patches |
| `boot/` | initramfs `init`, boot image builder, slot handling |
| `rootfs/` | Ubuntu image: `Dockerfile`, `assemble.sh`, services and scripts in `overlay/` |
| `openwrt/` | OpenWrt and ImmortalWrt image build |
| `arch/` | Arch Linux ARM image build |
| `android-vendor/` | scripts that copy the needed Android files from *your* device |
| `tools/` | helper programs, release tooling, backup, SSH/serial/log helpers |

The kernel source used here is mirrored at
[`dikeckaan/zte-ums9620-kernel-5.4.254`](https://github.com/dikeckaan/zte-ums9620-kernel-5.4.254).

## Project statistics

Track community adoption, download numbers, and repository traffic:

* **Live Dashboards:**
  * [GitHub Traffic & Clone Graphs](https://github.com/dikeckaan/mu300-linux/graphs/traffic)
  * [Release Download Statistics Dashboard](https://tooomm.github.io/github-release-stats/?username=dikeckaan&repository=mu300-linux)

<!-- STATS:START -->
> *Last updated: **2026-12-01 15:52:27 UTC** (tracked automatically via GitHub Actions)*

### Overview

| Metric | Count | Details |
|---|---|---|
| ⭐ **Stars** | **1** | Stargazers |
| 🍴 **Forks** | **0** | Forks (0% fork-to-star ratio) |
| 📥 **Release Asset Downloads** | **754** | 330 OS/Kernel images, 424 checksums |
| 👥 **Page Views (Archived)** | **1,154** | ~487 unique visitors |
| 💻 **Git Clones (Archived)** | **668** | ~291 unique cloners |

### Daily Traffic & Git Clones

| Date | Page Views | Unique Visitors | Git Clones | Unique Cloners |
|---|---|---|---|---|
| **2026-09-19** | 131 | 47 | 110 | 51 |
| **2026-09-18** | 347 | 105 | 196 | 87 |
| **2026-09-17** | 657 | 328 | 300 | 125 |
| **2026-09-16** | 19 | 7 | 62 | 28 |

### Top Referring Sites

| Referrer | Total Views | Unique Visitors |
|---|---|---|
| github.com | 57 | 32 |
| Google | 6 | 4 |
| github-com.translate.goog | 6 | 3 |
| coolapk.com | 3 | 2 |
| Bing | 2 | 2 |
| chatgpt.com | 1 | 1 |
| web.telegram.org | 1 | 1 |

### Release Downloads Breakdown

| Release | Asset | Size | Downloads |
|---|---|---|---|
| **v2026.11.07.3** | `latest-argon` | 29 B | **2** |
|  | `latest-aurora` | 29 B | **113** |
|  | `mu300-immortalwrt-rootfs.tar.gz` | 28.2 MB | **107** |
|  | `mu300-kernel-7.2.tar.gz` | 20.4 MB | **1** |
|  | `mu300-openwrt-rootfs.tar.gz` | 28.2 MB | **2** |
|  | `mu300-update` | 294.4 KB | **1** |
|  | `SHA256SUMS` | 441 B | **2** |
|  | `SHA256SUMS.sig` | 134 B | **2** |
| **v2026.11.07.1** | `latest-argon` | 29 B | **1** |
|  | `latest-aurora` | 29 B | **10** |
|  | `mu300-immortalwrt-rootfs.tar.gz` | 28.0 MB | **9** |
|  | `mu300-kernel-7.2.tar.gz` | 20.4 MB | **2** |
|  | `mu300-openwrt-rootfs.tar.gz` | 28.0 MB | **0** |
|  | `mu300-update` | 294.4 KB | **1** |
|  | `SHA256SUMS` | 441 B | **3** |
|  | `SHA256SUMS.sig` | 134 B | **3** |
| **v2026.10.31.3** | `latest-argon` | 29 B | **5** |
|  | `latest-aurora` | 29 B | **34** |
|  | `mu300-immortalwrt-rootfs.tar.gz` | 27.9 MB | **31** |
|  | `mu300-kernel-7.2.tar.gz` | 20.4 MB | **22** |
|  | `mu300-openwrt-rootfs.tar.gz` | 27.9 MB | **2** |
|  | `mu300-update` | 294.4 KB | **2** |
|  | `SHA256SUMS` | 441 B | **3** |
|  | `SHA256SUMS.sig` | 134 B | **2** |
| **v2026.10.31.2** | `latest-argon` | 29 B | **4** |
|  | `latest-aurora` | 29 B | **22** |
|  | `mu300-immortalwrt-rootfs.tar.gz` | 27.9 MB | **15** |
|  | `mu300-kernel-7.2.tar.gz` | 20.4 MB | **4** |
|  | `mu300-openwrt-rootfs.tar.gz` | 27.9 MB | **4** |
|  | `mu300-update` | 291.2 KB | **3** |
|  | `SHA256SUMS` | 441 B | **5** |
|  | `SHA256SUMS.sig` | 134 B | **3** |
| **v2026.10.25.4** | `boot-linux.img` | 64.0 MB | **1** |
|  | `latest-argon` | 29 B | **1** |
|  | `latest-aurora` | 29 B | **29** |
|  | `mu300-openwrt-rootfs-argon.tar.gz` | 29.7 MB | **1** |
|  | `mu300-openwrt-rootfs.tar.gz` | 27.8 MB | **61** |
|  | `mu300-update` | 281.7 KB | **2** |
|  | `SHA256SUMS` | 434 B | **5** |
|  | `SHA256SUMS.sig` | 151 B | **5** |
| **v2026.10.25.3** | `boot-linux.img` | 64.0 MB | **0** |
|  | `latest-argon` | 29 B | **1** |
|  | `latest-aurora` | 29 B | **2** |
|  | `mu300-openwrt-rootfs-argon.tar.gz` | 27.8 MB | **4** |
|  | `mu300-openwrt-rootfs.tar.gz` | 27.8 MB | **4** |
|  | `mu300-update` | 281.2 KB | **1** |
|  | `SHA256SUMS` | 434 B | **1** |
|  | `SHA256SUMS.sig` | 151 B | **1** |
| **v2026.10.25.2** | `boot-linux.img` | 64.0 MB | **0** |
|  | `mu300-openwrt-rootfs-argon.tar.gz` | 27.8 MB | **1** |
|  | `mu300-openwrt-rootfs.tar.gz` | 27.8 MB | **2** |
|  | `mu300-update` | 276.6 KB | **2** |
|  | `SHA256SUMS` | 434 B | **2** |
|  | `SHA256SUMS.sig` | 151 B | **2** |
| **v2026.10.25.1** | `boot-linux.img` | 64.0 MB | **0** |
|  | `mu300-openwrt-rootfs-argon.tar.gz` | 27.8 MB | **1** |
|  | `mu300-openwrt-rootfs.tar.gz` | 27.8 MB | **2** |
|  | `mu300-update` | 276.6 KB | **2** |
|  | `SHA256SUMS` | 434 B | **3** |
|  | `SHA256SUMS.sig` | 151 B | **4** |
| **v2026.10.24.7** | `boot-linux.img` | 64.0 MB | **1** |
|  | `boot-linux.sha256` | 65 B | **1** |
|  | `mu300-kernel-7.2.tar.gz` | 20.5 MB | **2** |
|  | `mu300-linux-immortalwrt-tf-7.2.zip` | 47.9 MB | **15** |
|  | `mu300-openwrt-rootfs.tar.gz` | 27.7 MB | **15** |
|  | `mu300-update` | 274.5 KB | **1** |
|  | `SHA256SUMS` | 529 B | **1** |
| **v2026.10.24.6** | `boot-linux.img` | 64.0 MB | **1** |
|  | `boot-linux.sha256` | 65 B | **1** |
|  | `mu300-kernel-7.2.tar.gz` | 20.5 MB | **1** |
|  | `mu300-linux-immortalwrt-tf-7.2.zip` | 47.9 MB | **1** |
|  | `mu300-openwrt-rootfs.tar.gz` | 27.6 MB | **1** |
|  | `mu300-update` | 274.5 KB | **0** |
|  | `SHA256SUMS` | 529 B | **1** |
| **v2026.10.24.5** | `boot-linux.img` | 64.0 MB | **1** |
|  | `boot-linux.sha256` | 65 B | **1** |
|  | `mu300-kernel-7.2.tar.gz` | 20.5 MB | **1** |
|  | `mu300-linux-immortalwrt-tf-7.2.zip` | 47.9 MB | **1** |
|  | `mu300-openwrt-rootfs.tar.gz` | 27.6 MB | **1** |
|  | `mu300-update` | 274.5 KB | **0** |
|  | `SHA256SUMS` | 529 B | **1** |
| **v2026.10.24.4** | `boot-linux.img` | 64.0 MB | **2** |
|  | `boot-linux.sha256` | 65 B | **2** |
|  | `mu300-kernel-7.2.tar.gz` | 20.5 MB | **2** |
|  | `mu300-linux-immortalwrt-tf-7.2.zip` | 47.9 MB | **2** |
|  | `mu300-openwrt-rootfs.tar.gz` | 27.6 MB | **2** |
|  | `mu300-update` | 274.5 KB | **1** |
|  | `SHA256SUMS` | 529 B | **3** |
| **v2026.10.24.3** | `boot-linux.img` | 64.0 MB | **3** |
|  | `boot-linux.sha256` | 65 B | **3** |
|  | `mu300-kernel-7.2.tar.gz` | 20.5 MB | **4** |
|  | `mu300-linux-immortalwrt-tf-7.2.zip` | 47.9 MB | **4** |
|  | `mu300-openwrt-rootfs.tar.gz` | 27.7 MB | **4** |
|  | `mu300-update` | 274.5 KB | **2** |
|  | `SHA256SUMS` | 529 B | **4** |
| **v2026.10.24.2** | `boot-linux.img` | 64.0 MB | **1** |
|  | `boot-linux.sha256` | 65 B | **1** |
|  | `mu300-kernel-7.2.tar.gz` | 20.5 MB | **2** |
|  | `mu300-linux-immortalwrt-tf-7.2.zip` | 47.9 MB | **2** |
|  | `mu300-openwrt-rootfs.tar.gz` | 27.7 MB | **3** |
|  | `mu300-update` | 274.5 KB | **2** |
|  | `SHA256SUMS` | 529 B | **3** |
| **v2026.10.24.1** | `boot-linux.img` | 64.0 MB | **0** |
|  | `boot-linux.sha256` | 65 B | **0** |
|  | `mu300-kernel-7.2.tar.gz` | 20.5 MB | **1** |
|  | `mu300-linux-immortalwrt-tf-7.2.zip` | 47.9 MB | **1** |
|  | `mu300-openwrt-rootfs.tar.gz` | 27.7 MB | **2** |
|  | `mu300-update` | 274.5 KB | **1** |
|  | `SHA256SUMS` | 606 B | **4** |
| **v2026.10.17.5** | `boot-linux.img` | 64.0 MB | **1** |
|  | `boot-linux.sha256` | 65 B | **1** |
|  | `mu300-immortalwrt-25.12.2-rootfs.tar.gz` | 27.7 MB | **14** |
|  | `mu300-linux-immortalwrt-tf-7.2.zip` | 47.9 MB | **16** |
|  | `SHA256SUMS` | 372 B | **4** |
| **v2026.10.24.16** | `mu300-linux-immortalwrt-tf-7.2.zip` | 48.0 MB | **4** |
|  | `SHA256SUMS` | 101 B | **3** |
|  | `SHA256SUMS.sig` | 151 B | **2** |
| **v2026.10.24.15** | `mu300-linux-immortalwrt-tf-7.2-argon.zip` | 46.9 MB | **1** |
|  | `SHA256SUMS` | 107 B | **1** |
| **v2026.10.24.14** | `mu300-linux-immortalwrt-tf-7.2.zip` | 48.0 MB | **1** |
|  | `SHA256SUMS` | 101 B | **1** |
| **v2026.10.24.13** | `mu300-linux-immortalwrt-tf-7.2-argon.zip` | 46.9 MB | **1** |
|  | `SHA256SUMS` | 107 B | **1** |
| **v2026.10.24.12** | `mu300-linux-immortalwrt-tf-7.2.zip` | 48.0 MB | **1** |
|  | `SHA256SUMS` | 101 B | **1** |
| **v2026.10.24.11** | `mu300-linux-immortalwrt-tf-7.2-argon.zip` | 46.8 MB | **1** |
|  | `SHA256SUMS` | 107 B | **2** |
| **v2026.10.24.10** | `mu300-linux-immortalwrt-tf-7.2.zip` | 47.9 MB | **2** |
|  | `SHA256SUMS` | 101 B | **3** |
| **v2026.10.24.17** | `mu300-linux-immortalwrt-tf-7.2-argon.zip` | 46.9 MB | **2** |
|  | `SHA256SUMS` | 107 B | **1** |
|  | `SHA256SUMS.sig` | 151 B | **1** |
| **tc-6.18.52** | `mu300-staging-armv8-gcc14.4.0-musl.part-aa` | 231.8 MB | **13** |
| **ci-inputs** | `immortalwrt-7.2.8-modules.tar.gz` | 6.8 MB | **7** |
<!-- STATS:END -->

### Star History

[![Star History Chart](https://api.star-history.com/svg?repos=dikeckaan/mu300-linux&type=Date)](https://star-history.com/#dikeckaan/mu300-linux&Date)

## Credits and licenses

* Kernel source: ZTE's GPL release for the U30 Air (mirrored by Enceka) and the Unisoc drivers in it — GPL-2.0.
* Wi-Fi, Bluetooth and GPU drivers: realme C51/C53 AndroidT kernel release — GPL-2.0; the patches in
  `kernel/patches` are GPL-2.0.
* Scripts, tools and documentation in this repository: MIT (see `LICENSE`).
* Stock firmware, Android vendor components and bootloaders belong to their owners and are not distributed here,
  with one exception: [`stock/`](stock/) holds the stock `trustos` (TEE) image for firmware `ZYV1.0.0B09`, as a
  last-resort repair for devices whose own TEE is damaged; all rights to it remain with ZTE/Unisoc. Read
  [`stock/README.md`](stock/README.md) before touching it — it can make a non-booting device worse.
