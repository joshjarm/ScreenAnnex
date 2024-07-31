# MirrorHall 
A low-latency virtual display app for GNOME

![Logo](data/icons/hicolor/scalable/apps/eu.nokun.MirrorHall.svg)

## How does it work?

MirrorHall tries to simplify wireless video streaming between Linux desktop and
mobile devices. It is optimized for low latency, and is based on `gstreamer` and
GNOME's `mutter` screen sharing APIs.


## Disclaimer

This is an *early proof of concept* to show that Linux wireless displays are cool.
It is *not* usable at production level, and encryption on video streams is *not*
guaranteed. Proceed at your own risk.

## To Do

Some things block us from release:

- proper handling of ports (incl. negotiation) and screen resolution,
- configurability and negotiation of codecs, etc.

## Screenshots

![Stream Mode](data/screenshots/stream.png)
![Mirror Mode](data/screenshots/mirror.png)

## License

Mirror Hall is released under GNU GPL v3. See `COPYING` for more information.