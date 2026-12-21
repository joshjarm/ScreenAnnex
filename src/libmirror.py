"""Own each virtual monitor and its media pipeline for the same lifetime."""

import os
from dataclasses import dataclass
from time import monotonic

import gi
gi.require_version('Gst', '1.0')
from gi.repository import Gst, GLib, Gio

from .libpipeline import PipelineService, capture_source
from .libportal import PortalCapture


MUTTER = 'org.gnome.Mutter.ScreenCast'


def backend_name(preference):
    if preference != 'auto':
        return preference
    desktops = os.environ.get('XDG_CURRENT_DESKTOP', '').lower().split(':')
    return 'mutter' if 'gnome' in desktops else 'portal'


class MutterCapture:
    def __init__(self, bus, ready, ended):
        self.bus, self.ready, self.ended = bus, ready, ended
        self.path = None
        self.subscriptions = []

    def start(self, width, height, millihz):
        def call(path, interface, method, options=None):
            args = GLib.Variant('(a{sv})', (options,)) if options is not None else None
            return self.bus.call_sync(MUTTER, path, interface, method, args,
                                      None, Gio.DBusCallFlags.NONE, 5000, None)

        self.path, = call('/org/gnome/Mutter/ScreenCast', MUTTER, 'CreateSession', {}).unpack()
        stream, = call(self.path, MUTTER + '.Session', 'RecordVirtual', {
            'is-platform': GLib.Variant('b', True),
            'cursor-mode': GLib.Variant('u', 1),
        }).unpack()
        self.subscriptions.append(self.bus.signal_subscribe(
            MUTTER, MUTTER + '.Stream', 'PipeWireStreamAdded', stream, None,
            Gio.DBusSignalFlags.NONE, self._added))
        self.subscriptions.append(self.bus.signal_subscribe(
            MUTTER, MUTTER + '.Session', 'Closed', self.path, None,
            Gio.DBusSignalFlags.NONE, lambda *_: self.ended(None)))
        call(self.path, MUTTER + '.Session', 'Start')

    def _added(self, bus, sender, path, interface, signal, parameters):
        self.ready(parameters.unpack()[0], None, None)

    def close(self):
        for subscription in self.subscriptions:
            self.bus.signal_unsubscribe(subscription)
        if self.path:
            self.bus.call(MUTTER, self.path, MUTTER + '.Session', 'Stop',
                          None, None, Gio.DBusCallFlags.NONE, 2000, None, None)


@dataclass
class Session:
    capture: object
    device: object = None
    pipeline: object = None
    server: object = None
    stats_timer: int = 0
    server_source: int = 0
    bus_handler: int = 0

    def close(self):
        if self.stats_timer:
            GLib.source_remove(self.stats_timer)
        if self.server_source:
            GLib.source_remove(self.server_source)
        if self.pipeline is not None:
            bus = self.pipeline.get_bus()
            bus.disconnect(self.bus_handler)
            bus.remove_signal_watch()
            self.pipeline.set_state(Gst.State.NULL)
        self.capture.close()


class MirrorService:
    def __init__(self):
        self.pipeline_service = PipelineService()
        self.gsettings = self.pipeline_service.gsettings
        self.sessions = {}
        self.on_error = print
        self.on_status = print
        self.on_stopped = lambda: None
        self.on_lower_rate = lambda session, fps: print(f'Capture limit {fps:g} FPS.')
        self.output_rate = lambda name: 0

    @property
    def backend(self):
        return backend_name(self.gsettings.get_string('de-type'))

    def start_stream(self, device, virtual_width, virtual_height, dry=False,
                     rtsp_endpoint=None, refresh=None):
        if dry:
            host, port = 'dummy', 0
        elif rtsp_endpoint:
            host, port = 'rtsp:' + rtsp_endpoint, 8554
        else:
            host, port = device.ips[0], device.port
        width, height = virtual_width, virtual_height
        if not (0 < width <= 10000 and 0 < height <= 10000):
            raise ValueError('Invalid monitor dimensions.')
        key = (host, port)
        self.stop_stream(*key)
        rate = (refresh or self.gsettings.get_int('framerate')) * 1000
        receiver_rate = getattr(device, 'refresh_millihz', 0)
        if receiver_rate and round(receiver_rate / 1000) == round(rate / 1000):
            rate = receiver_rate

        def ended(error):
            if self.sessions.get(key) is session:
                self.stop_stream(*key)
                if error:
                    self.on_error(error)
                self.on_stopped()

        def on_message(bus, message):
            if message.type == Gst.MessageType.ERROR:
                error, debug = message.parse_error()
                print(debug)
                ended(error.message)
            elif message.type == Gst.MessageType.EOS:
                ended(None)

        def ready(node, fd, serial):
            if self.sessions.get(key) is not session or session.pipeline:
                return
            try:
                source = capture_source(node, fd, serial, width, height, rate)
                if rtsp_endpoint:
                    session.server, session.server_source = self.pipeline_service.start_rtsp_server(
                        source, rtsp_endpoint)
                    return
                if dry:
                    print(f'PipeWire stream added with node ID {node}')
                    pipeline = Gst.parse_launch(source + ' ! fakesink sync=false')
                else:
                    pipeline = self.pipeline_service.create_sender_pipeline(
                        source, host, port, width, height, rate)
                session.pipeline = pipeline
                bus = pipeline.get_bus()
                bus.add_signal_watch()
                session.bus_handler = bus.connect('message', on_message)
                if pipeline.set_state(Gst.State.PLAYING) == Gst.StateChangeReturn.FAILURE:
                    raise RuntimeError('Failed to start capture. Check the display mode and encoder.')
                self._watch_capture(session, width, height, rate)
            except Exception as exc:
                ended(str(exc))

        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        backend = MutterCapture if self.backend == 'mutter' else PortalCapture
        session = Session(backend(bus, ready, ended), device=device)
        self.sessions[key] = session
        try:
            session.capture.start(width, height, rate)
        except Exception:
            self.stop_stream(*key)
            raise

    def _watch_capture(self, session, width, height, rate):
        capture = session.pipeline.get_by_name('captured')
        if not capture:
            return
        encoder = session.pipeline.get_by_name('encoded')
        last_time, last_count, last_encoded, last_bytes = monotonic(), 0, 0, 0
        reported = False

        def report():
            nonlocal last_time, last_count, last_encoded, last_bytes, reported
            caps = capture.get_static_pad('sink').get_current_caps()
            if not caps:
                return True
            structure = caps.get_structure(0)
            limit = 0
            for name in ('max-framerate', 'framerate'):
                valid, num, denom = structure.get_fraction(name)
                if valid and num > 0 and denom:
                    limit = num / denom
                    break
            now = monotonic()
            count = capture.props.stats.get_value('num-buffers')
            fps = (count - last_count) / (now - last_time)
            detail = ''
            if isinstance(session.capture, PortalCapture):
                output = self.output_rate(session.capture.output)
                if not output and session.capture.actual_mode:
                    output = session.capture.actual_mode[2]
                if output:
                    detail = f' · virtual {output / 1000:g} Hz'
                    limit = min(limit or output / 1000, output / 1000)
                else:
                    detail = ' · virtual refresh unknown'
            encoded = ''
            if encoder:
                stats = encoder.props.stats
                total = stats.get_value('num-buffers')
                size = stats.get_value('num-bytes')
                mbps = (size - last_bytes) * 8 / (now - last_time) / 1_000_000
                encoded = f' · encoded {(total - last_encoded) / (now - last_time):.1f} FPS'
                encoded += f' · {mbps:.1f} Mbit/s'
                last_encoded, last_bytes = total, size
            last_time, last_count = now, count
            self.on_status(f'{width}×{height} · target {rate / 1000:g} FPS'
                           f'{detail} · captured {fps:.1f} FPS{encoded}')
            if limit and limit < rate / 1000 - 0.5 and not reported:
                reported = True
                self.on_lower_rate(session, limit)
            return True

        session.stats_timer = GLib.timeout_add_seconds(2, report)

    def stop_stream(self, host, port):
        session = self.sessions.pop((host, port), None)
        if session:
            session.close()

    def stop_all_streams(self):
        for key in list(self.sessions):
            self.stop_stream(*key)

    def get_session(self, host, port):
        session = self.sessions.get((host, port))
        return session, session.pipeline if session else None

    def is_streaming(self, device):
        return (device.ips[0], device.port) in self.sessions
