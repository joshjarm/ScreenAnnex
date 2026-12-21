# ScreenAnnex roadmap

The first milestone is a dependable second screen between two Plasma Wayland
computers. The [implementation notes](ARCHITECTURE_AND_IMPLEMENTATION_PLAN.md)
record the earlier Mirror Hall tests and the measurements still needed.

## 1. Verify the renamed app on two computers

- Install the same ScreenAnnex build on both machines. Install the new optional
  helper on the sender and confirm that it recognizes the new virtual output.
- Start on wired Ethernet at 1080p60. Test moving windows, typing, scrolling,
  fullscreen, cancellation and reconnects. Verify both physical displays keep
  their original modes and the virtual monitor disappears on disconnect.
- Repeat at 1080p144 and then 1440p144 with continuous motion. Record capture,
  encode, decode, packet loss and visible frame delivery separately. Repeat on
  Wi-Fi to investigate the freeze seen with the first alpha. Defer higher
  refresh targets until 144 Hz is stable across machines.

## 2. Test more Linux distributions

Use the same Flatpak for each comparison. Change one end at a time so a
decoder problem on the receiver can be distinguished from a capture problem
on the sender.

| Candidate | First check | Follow-up |
| --- | --- | --- |
| Fedora KDE and Kubuntu | Receive a stream from the Bazzite machine | Reverse roles. Check the Plasma portal and mode selection with and without the helper. |
| Fedora Workstation and Ubuntu GNOME | Receive a stream, then test Mutter capture | Check cancellation, scaling and cleanup on both desktops. |
| Other Wayland desktops | Check playback, then inspect the portal with `doctor` | Try sending only when virtual sources and the embedded pointer are available. |
| ARM Linux tablet | Build for the device architecture and check H.264 decoding | Check fullscreen, orientation, sustained frame rate and power use. |

For each run, record distro and desktop versions, session type, GPU and driver,
app version, codec, resolution, refresh, connection type, duration and observed
limits. Report sender and receiver results separately. Include AMD and Intel
hardware alongside the existing NVIDIA measurements.

## 3. Prototype a tablet receiver

Keep the virtual monitor on Linux. Start with a view-only Android prototype
that accepts a manual connection and decodes the existing H.264 stream on a
trusted test network. Measure latency, power draw and frame pacing at 60 FPS.
Test rotation, sleep and reconnect before adding discovery.

Evaluate a native iPad receiver or a browser receiver using WebRTC. A browser
version would need a new sender transport and session setup. The current
Flatpak does not include either mobile client.

Design authenticated pairing and encrypted transport before broadening use
beyond trusted networks. Treat touch or stylus control of the sender as a
separate feature requiring explicit permission.
