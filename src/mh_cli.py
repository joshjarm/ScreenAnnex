"""CLI for desktop capture, streaming and local diagnostics."""

import argparse
import os
import signal
import socket
import sys

import gi
gi.require_version('Gst', '1.0')
from gi.repository import Gio, GLib, Gst

from .libcast import CODEC, MhNetworkDeviceData, MirrorNetworkService, monitor_mode
from .libmirror import MUTTER, MirrorService
from .libpipeline import PipelineService, encoder_options
from .libportal import CAST, DESKTOP, ROOT, HELPER, source_options


def run(version):
    parser = argparse.ArgumentParser(prog='screenannex', description=f'ScreenAnnex {version}')
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('doctor', help='Show capture and playback capabilities')
    commands.add_parser('help')
    for command in ('cast', 'make-mirror', 'sink'):
        sub = commands.add_parser(command)
        if command == 'cast':
            sub.add_argument('host')
        if command != 'make-mirror':
            sub.add_argument('port', type=int)
        if command == 'sink':
            sub.add_argument('mode', nargs='?', choices=['print'])
        else:
            sub.add_argument('width', type=int, nargs='?', default=1920)
            sub.add_argument('height', type=int, nargs='?', default=1080)
            sub.add_argument('--refresh', type=int, metavar='HZ')
        sub.add_argument('--seconds', type=int, help='Stop automatically after this many seconds')
    args = parser.parse_args()
    if args.command == 'help':
        parser.print_help()
        return 0
    if not 1 <= getattr(args, 'port', 1) <= 65535:
        parser.error('Port must be between 1 and 65535.')
    if getattr(args, 'refresh', None) is not None and not 30 <= args.refresh <= 144:
        parser.error('Refresh must be between 30 and 144 Hz.')
    if getattr(args, 'seconds', None) is not None and args.seconds < 1:
        parser.error('Duration must be positive.')
    try:
        if args.command == 'doctor':
            return doctor()
        return stream(args)
    except (GLib.Error, RuntimeError, ValueError, OSError) as exc:
        print(exc, file=sys.stderr)
        return 1


def doctor():
    service = MirrorService()
    print('Desktop:', os.getenv('XDG_CURRENT_DESKTOP') or 'unknown')
    print(Gst.version_string())
    media = service.pipeline_service
    try:
        print('Receiver plugins:', media.find_decoder(), 'and', media.find_sink())
    except RuntimeError as exc:
        print('Receiver:', exc)

    print('Sender capture backend:', service.backend)
    print('PipeWire source:', 'registered' if Gst.ElementFactory.find('pipewiresrc') else 'unavailable')
    encoders = [name for name in encoder_options(10000, 60, 'fast', True)
                if Gst.ElementFactory.find(name)]
    print('Registered H.264 encoders:', ', '.join(encoders) or 'none')
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        if service.backend == 'mutter':
            owned, = bus.call_sync('org.freedesktop.DBus', '/org/freedesktop/DBus',
                                   'org.freedesktop.DBus', 'NameHasOwner',
                                   GLib.Variant('(s)', (MUTTER,)), None,
                                   Gio.DBusCallFlags.NONE, 5000, None).unpack()
            print('Mutter ScreenCast service running:', owned)
        else:
            props, = bus.call_sync(DESKTOP, ROOT, 'org.freedesktop.DBus.Properties',
                                   'GetAll', GLib.Variant('(s)', (CAST,)), None,
                                   Gio.DBusCallFlags.NONE, 5000, None).unpack()
            source_options(props)
            print('Portal advertises a virtual monitor with an embedded pointer.')
    except (GLib.Error, RuntimeError) as exc:
        print('Sender capture unavailable:', exc)
        print('Receiving video does not require desktop capture.')
        return 0

    if service.backend == 'portal' and 'kde' in os.getenv('XDG_CURRENT_DESKTOP', '').lower().split(':'):
        try:
            names, = bus.call_sync('org.freedesktop.DBus', '/org/freedesktop/DBus',
                                   'org.freedesktop.DBus', 'ListActivatableNames', None, None,
                                   Gio.DBusCallFlags.NONE, 5000, None).unpack()
            print('Optional Plasma helper installed:', HELPER in names)
        except GLib.Error as exc:
            print('Could not check the optional Plasma helper:', exc)
    return 0


def stream(args):
    loop = GLib.MainLoop()
    service = MirrorService()
    status = 0
    net = pipeline = None

    def fail(error):
        nonlocal status
        status = 1
        print(error, file=sys.stderr)
        loop.quit()

    def message(bus, msg):
        if msg.type == Gst.MessageType.ERROR:
            fail(msg.parse_error()[0])
        elif msg.type == Gst.MessageType.EOS:
            loop.quit()

    service.on_error = fail
    service.on_stopped = loop.quit
    service.on_lower_rate = lambda session, fps: print(
        f'Capture limit {fps:g} FPS. Check display settings.')
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGINT, loop.quit)
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, loop.quit)
    if args.seconds:
        GLib.timeout_add_seconds(args.seconds, loop.quit)
    try:
        if args.command == 'sink':
            desc = PipelineService().create_sink_pipeline_description(args.port) + ' ! autovideosink'
            print('gst-launch-1.0', desc)
            if args.mode == 'print':
                return 0
            net = MirrorNetworkService(args.port)
            gi.require_version('Gtk', '4.0')
            gi.require_version('Gdk', '4.0')
            from gi.repository import Gtk, Gdk
            if Gtk.init_check():
                monitors = Gdk.Display.get_default().get_monitors()
                if monitors.get_n_items():
                    net.set_resolutions(*monitor_mode(monitors.get_item(0)))
            net.mdns_start_announce()
            pipeline = Gst.parse_launch(desc)
            pipeline.get_bus().add_signal_watch()
            pipeline.get_bus().connect('message', message)
            if pipeline.set_state(Gst.State.PLAYING) == Gst.StateChangeReturn.FAILURE:
                raise RuntimeError('Receiver failed to start.')
        else:
            device = None
            if args.command == 'cast':
                print('Sending unencrypted video. Use a trusted LAN only.')
                ip = socket.gethostbyname(args.host)
                device = MhNetworkDeviceData(args.host, args.host, args.port, [ip],
                                             [f'{args.width}x{args.height}'], 'computer', [CODEC])
            service.start_stream(device, args.width, args.height, dry=device is None,
                                 refresh=args.refresh)
        loop.run()
    finally:
        service.stop_all_streams()
        if pipeline is not None:
            pipeline.set_state(Gst.State.NULL)
            pipeline.get_bus().remove_signal_watch()
        if net:
            net.close()
    return status
