# ScreenAnnex implementation and verification

Extend a Plasma Wayland desktop onto a second Linux computer. KWin owns focus,
window placement and all input on the sender. The receiver displays the stream.
Keep GTK, mDNS, H.264 and RTP/UDP. Use trusted LANs only while transport is
unencrypted. Keep Mutter available for GNOME.

## Build and implementation

1. Build the existing Meson project with GNOME SDK 51. Use the runtime's
   GTK4 sink and codec plugins. Run the unit suite and a synthetic stream
   before touching desktop settings.
2. Isolate compositor capture. Request only a virtual monitor with an embedded
   pointer through the ScreenCast portal. Keep the session, stream identity,
   authorized PipeWire descriptor and pipeline together until disconnect.
3. Advertise the receiver's pixel dimensions and millihertz through mDNS.
   Preserve native dimensions. Allow an optional user-session helper to select
   an existing or custom mode only on the identified portal output.
4. Use NVENC/NVDEC or VA where supported, with software fallback. Bound raw
   queues, preserve encoded references, account for packet loss and report
   negotiated rates separately from measured frames.
5. Exercise two Plasma machines on wired Ethernet. Check drag, resize, focus,
   typing, scrolling, thin colored text, fullscreen, 125% scaling, portal
   cancellation, network loss and repeated disconnects. Check that both
   physical displays retain their original settings and no virtual output remains.
6. Establish 1080p60, then qualify 1920×1080 at 144 Hz and 144 FPS,
   then 2560×1440 at 144 Hz and 144 FPS. Under ten minutes of continuous
   numbered motion require at least 99% distinct presented frames, no growing
   delay and p95 input-to-screen latency below 40 ms. Check physical presentation
   with a high-speed camera. A static desktop can be idle. Offer a lower matched
   mode with a reason, keeping the same resolution. Require user confirmation.
7. Qualify 244 Hz and 244 FPS separately after stable 144. Keep encryption,
   a new control protocol, remote input and a UI redesign outside this pass.

See the README for build commands and the current verification limits.

## Local verification for 0.2.0-alpha.1

Plasma Wayland, one computer, NVIDIA hardware encoding and decoding.

| Check | Observation | Scope |
| --- | --- | --- |
| 1920 × 1080 virtual output | 143.878 Hz, 143.5–144.1 captured FPS | Live capture with moving content, frames discarded |
| 2560 × 1440 virtual output | 143.914 Hz, 143.66 captured, 143.32 encoded and 143.66 decoded FPS | Three-second sample on isolated loopback with four PipeWire buffers |
| Synthetic motion at both sizes | 143.99 decoded FPS at each size | Five-second samples on isolated loopback |
| GTK playback | 1280 × 720 paintable, pipeline stopped on role switch | Virtual test window |

The first live 1440p run captured about 48 FPS. The staged comparison
isolated a buffer shortage when encoding. Requesting at least four PipeWire
buffers restored near-target throughput. The counters can differ by one frame
across a sample boundary. The staged switch back to 1080p did not complete
because the temporary helper had exited. The full live 1080p path and
sustained presentation between two physical computers still need verification.

## Variable-rate regression in 0.2.0-alpha.2

A Plasma session at 1920 × 1080 advertised zero for both PipeWire frame
rates. With the same metadata on a generated 90 FPS test and a configured
49.766 Mbit/s budget, the first alpha encoded 150.61 Mbit/s. Supplying the
target maximum rate to NVENC and limiting encoder bursts brought that test
to 31.84 Mbit/s, retaining 90 distinct input frames per second. Capture
timestamps stay intact. The UI shows encoded bitrate and recent receiver
packet loss. Shorter keyframe intervals let a receiver recover sooner after
a damaged frame. The loopback test interrupts packets for 120 ms and requires
decoding to resume within 900 ms. Sustained loss can still prevent recovery.

## ScreenAnnex 0.2.0-alpha.3

The earlier alpha results above used the Mirror Hall application ID. The new
Flatpak uses `io.github.joshjarm.ScreenAnnex`, its own settings and a matching
Plasma helper. The mDNS service, TXT keys and H.264 codec identifier stay
compatible with the previous protocol.

On Bazzite with KDE Plasma, the portal advertised virtual monitors and an
embedded pointer. The local test suite exercised the new helper ID with
simulated outputs. A live mode change under the new ID still needs verification.

| Isolated test | Observation |
| --- | --- |
| Software H.264, 1280 × 720 | 60 decoded FPS |
| NVIDIA H.264, 1920 × 1080 | 143.99–144.19 decoded FPS over five seconds |
| NVIDIA H.264, 2560 × 1440 | 142.19–143.99 decoded FPS over five seconds, 143.97 over 30 seconds |
| Unknown capture timing, 90 FPS generated video | 31.84 Mbit/s, about 90 encoded and decoded FPS |
| Simulated 120 ms interruption | Decoding resumed within 0.37 seconds |

One five-second 1440p run fell below the 142.56 FPS test threshold. The
unchanged suite passed on repeat. The variation remains unexplained.

The synthetic sender and receiver ran on one computer. These results exclude
network conditions between devices and physical panel presentation. See the
[roadmap](ROADMAP.md) for the next hardware tests.
