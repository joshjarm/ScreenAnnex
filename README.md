# ScreenAnnex

**Turn a spare Linux laptop into a second monitor.** Drag a window off the edge
of your main screen and it appears on the other computer. Keep typing, clicking
and scrolling with the keyboard and mouse on your main computer.

ScreenAnnex creates a virtual monitor on the **sender**. The **receiver** plays
the video and shows the pointer. Its own keyboard, mouse and touchscreen stay
local.

> [!WARNING]
> **Use only on a trusted local network.** This alpha sends H.264 video over
> RTP/UDP without encryption or authentication. Anyone with access to the
> traffic could see your windows. Prefer wired Ethernet for the first test.

![The ScreenAnnex display picker with two example receivers, showing their resolutions and refresh rates](data/screenshots/displays.png)

## What works today

**0.2.0-alpha.3** targets KDE Plasma on Wayland. The desktop and graphics
drivers matter as much as the Linux distribution.

| Device | Status |
| --- | --- |
| KDE Plasma Wayland sender | Virtual monitor capture tested on Bazzite before the rename. The optional Plasma helper sets resolution and refresh rate. |
| GNOME sender | The original Mutter backend remains available. This alpha still needs live GNOME testing. |
| Other Linux senders | Experimental. The desktop portal must offer a virtual monitor and include the pointer in the video. |
| Linux receiver | Needs a working GTK video sink and H.264 decoder. Desktop capture and the Plasma helper are unnecessary. |
| Android tablets and iPads | No receiver yet. See the [roadmap](docs/ROADMAP.md). |

The sender targets 30–144 FPS. Local 1080p tests reached about 144 decoded
FPS. At 1440p, five-second runs varied from 142.19 to 143.99 FPS. Sustained
performance across two computers still needs verification. [Test results and limitations](docs/ARCHITECTURE_AND_IMPLEMENTATION_PLAN.md)

## Get the app

[Build the Flatpak](#build-and-test) once and copy the bundle to both computers
of the same architecture. From the folder containing the x86-64 bundle, run
these commands on **both** computers.

```sh
flatpak install --user ./ScreenAnnex-0.2.0-alpha.3-x86_64.flatpak
flatpak run io.github.joshjarm.ScreenAnnex doctor
```

The diagnostic lists the receiver's playback plugins and the sender's capture
capabilities separately. A missing virtual-monitor feature can still leave the
computer usable as a receiver.

**Coming from Mirror Hall?** ScreenAnnex installs alongside it with separate
settings. Use the same build on both computers for testing. The old Plasma
helper only recognizes Mirror Hall outputs.

### Optional helper for Plasma senders

From the source checkout on the sender, run `./plasma-helper/install.sh`.
It installs a per-user D-Bus service that uses `/usr/bin/kscreen-doctor` and
system Python 3 with PyGObject to set the mode of a ScreenAnnex virtual
monitor. It needs no root access. Without it, select a matching mode in
Plasma if available. Remove it with `./plasma-helper/install.sh --uninstall`.

## Extend your desktop

1. Open **ScreenAnnex** on both computers. On the receiver, move the window
   to the screen you want to use and select **Use as Display**.
2. On the sender, choose that computer. In Plasma's sharing dialog, approve a
   **virtual monitor** matching the receiver's resolution. ScreenAnnex rejects
   physical monitor capture. If offered a lower refresh rate, confirm or cancel.
3. On the sender, open **System Settings → Display & Monitor**. Place the new
   display to the left or right of your main screen, check its scale and
   refresh rate, then drag a window across that edge.
4. On the receiver, click the video or press **F11** to go fullscreen.
   Press **Esc** to leave fullscreen.
5. On the sender, click the connected display again or press **Ctrl+Shift+D**
   to disconnect all displays. Then select **Stop Receiving** on the receiver.

## Troubleshooting

| Symptom | What to try |
| --- | --- |
| Receiver missing | Choose **Connect Manually** on the sender. Enter the receiver's IPv4 address, UDP port, resolution and refresh rate shown below the video. Discovery uses mDNS on UDP 5353. |
| Firewall blocks video | The receiver chooses a UDP port from 6901–6999 at startup. To choose a fixed port, enable **Show advanced controls**, set **Sink Port** and restart. Limit access to your trusted LAN. |
| Video freezes during motion | Check packet loss below the video. Try Ethernet, then set **Bitrate in kbit/s** to **15000** on the sender and reconnect. Use **0** to restore automatic bitrate. |
| Low frame rate | Move a window continuously while comparing captured, encoded and decoded FPS. A still desktop may produce few frames. Try **Settings → Target refresh and FPS** at 60 and match the panel's refresh rate. |
| Encoder or decoder fails | Run `doctor` on both computers. Try disabling hardware encoding on the sender or hardware decoding on the receiver in advanced settings. Software may be slower. |
| Text looks soft | Match the panel's native resolution and check scaling. H.264 uses 4:2:0 chroma, which can soften thin colored text. |

[Report an issue](https://github.com/joshjarm/ScreenAnnex/issues) with both
computers' distribution, desktop, graphics hardware and diagnostic output.
Remove private network details before posting.

## Build and test

Install Flatpak, flatpak-builder and Git, and configure the Flathub remote.
These commands build an x86-64 bundle on an x86-64 machine. The GNOME runtime
provides the app's GTK libraries on Plasma too.

```sh
git clone https://github.com/joshjarm/ScreenAnnex.git
cd ScreenAnnex
flatpak install --user flathub org.gnome.Sdk//51 org.gnome.Platform//51
mkdir -p build dist
flatpak-builder --force-clean --repo=build/repo build/flatpak io.github.joshjarm.ScreenAnnex.json
flatpak build-bundle --runtime-repo=https://flathub.org/repo/flathub.flatpakrepo \
  build/repo dist/ScreenAnnex-0.2.0-alpha.3-x86_64.flatpak io.github.joshjarm.ScreenAnnex master
```

The builder replaces its dedicated `build/flatpak` directory. Rebuild after
source changes. With `xvfb-run` installed, run `./tests/run.sh` for unit tests,
isolated discovery, GTK playback and a software codec loopback. On suitable
hardware, `./tests/run.sh --144` also measures synthetic 1080p and 1440p
throughput, variable-rate bitrate and recovery after simulated packet loss.
These tests use a private network and do not capture your desktop.

## License and credits

ScreenAnnex is an independent fork of
[Mirror Hall](https://gitlab.gnome.org/r/mirrorhall) by Raffaele T. (nokun).
Tobias Bernard designed the original application icon. ScreenAnnex is
distributed under the [GNU GPL v3 or later](COPYING).
