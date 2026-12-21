"""Offline regression tests. Uses no real display, portal or network."""

import io
import json
import os
from pathlib import Path
import socket
import sys
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'plasma-helper'))
os.environ['GSETTINGS_BACKEND'] = 'memory'

import plasma_helper as helper
from src.libcast import SERVICE, ServiceInfo, MirrorNetworkService, monitor_mode, parse_receiver
from src.mh_cli import doctor
from src.libmirror import backend_name, Gst, MirrorService
from src.libpipeline import capture_source, encoder_options, recommended_bitrate
from src.libportal import PortalCapture, GLib, Gio, source_options


class HelperTests(unittest.TestCase):
    display = 'Virtual-virtual-xdp-kde-io.github.joshjarm.ScreenAnnex'
    uuid = '3d4e511f-97be-42b7-a1fe-52c733dd8055'

    def snapshot(self, selected, custom=True):
        modes = [dict(id='1', size=dict(width=1920, height=1080), refreshRate=60)]
        if custom:
            modes.append(dict(id='2', size=dict(width=1920, height=1080), refreshRate=143.878))
        # Plasma omits "enabled" for a virtual output which cannot be disabled.
        return json.dumps({'outputs': [dict(name=self.display, connected=True, id=1,
                                            modes=modes, currentModeId=selected)]})

    def test_configure_virtual_only(self):
        sequence = [self.snapshot('1', False), f'\033[01;32mOutput: \033[0m1 {self.display} {self.uuid}',
                    '', self.snapshot('1'), '', self.snapshot('2')]
        with patch.object(helper, 'doctor', side_effect=sequence) as doctor:
            actual = helper.set_mode(self.display, 1920, 1080, 144000)
        self.assertEqual(actual, (1920, 1080, 143878))
        self.assertEqual([call.args[0] for call in doctor.call_args_list], [
            '-j', '-o', f'output.{self.uuid}.addCustomMode.1920.1080.144000.reduced',
            '-j', f'output.{self.uuid}.mode.2', '-j'])

    def test_wrong_output_or_rate_never_runs_a_command(self):
        with patch.object(helper, 'doctor') as doctor:
            for name, rate in [('DP-1', 144000), ('Virtual-other', 60000),
                               ('Virtual-virtual-xdp-kde-eu.nokun.MirrorHall', 60000),
                               (self.display + '.disable', 60000), (self.display, 244000)]:
                with self.assertRaises(ValueError):
                    helper.set_mode(name, 1920, 1080, rate)
            doctor.assert_not_called()

    def test_ambiguous_output(self):
        with patch.object(helper, 'doctor', return_value='Output: 1 DP-1 ' + self.uuid):
            with self.assertRaises(ValueError):
                helper.output_uuid(self.display)

    def test_hotplug_during_mode_creation_aborts_selection(self):
        changed = json.loads(self.snapshot('1'))
        changed['outputs'][0]['id'] = 5
        sequence = [self.snapshot('1', False), f'Output: 1 {self.display} {self.uuid}',
                    '', json.dumps(changed)]
        with patch.object(helper, 'doctor', side_effect=sequence) as doctor:
            with self.assertRaisesRegex(ValueError, 'configuration changed'):
                helper.set_mode(self.display, 1920, 1080, 144000)
            self.assertEqual(doctor.call_count, 4)


class CaptureTests(unittest.TestCase):
    def setUp(self):
        self.bus = Mock()
        self.bus.get_unique_name.return_value = ':1.432'
        self.bus.signal_subscribe.return_value = 12
        self.ready, self.ended = Mock(), Mock()
        self.capture = PortalCapture(self.bus, self.ready, self.ended)
        self.addCleanup(self.capture.close)

    def respond(self, method, data, status=0):
        self.capture._response(self.bus, None, self.capture.pending, None, None,
                               GLib.Variant('(ua{sv})', (status, data)), method)

    def test_backend_selection(self):
        for desktop, expected in [('KDE', 'portal'), ('ubuntu:GNOME', 'mutter'), ('sway', 'portal')]:
            with patch.dict(os.environ, XDG_CURRENT_DESKTOP=desktop):
                self.assertEqual(backend_name('auto'), expected)
                self.assertEqual(backend_name('portal'), 'portal')

    @patch('src.mh_cli.Gio.bus_get_sync')
    def test_doctor_keeps_receiver_results_without_virtual_monitors(self, bus):
        bus.return_value.call_sync.return_value.unpack.return_value = (
            {'AvailableSourceTypes': 3, 'AvailableCursorModes': 7},)
        with patch.dict(os.environ, XDG_CURRENT_DESKTOP='sway'), patch('sys.stdout', new=io.StringIO()) as out:
            self.assertEqual(doctor(), 0)
        self.assertIn('Receiver plugins:', out.getvalue())
        self.assertIn('Sender capture unavailable', out.getvalue())
        self.assertNotIn('helper installed', out.getvalue())

    @patch('src.mh_cli.Gio.bus_get_sync')
    def test_doctor_mutter_does_not_require_the_portal(self, bus):
        bus.return_value.call_sync.return_value.unpack.return_value = (True,)
        with patch.dict(os.environ, XDG_CURRENT_DESKTOP='ubuntu:GNOME'), patch('sys.stdout', new=io.StringIO()) as out:
            self.assertEqual(doctor(), 0)
        self.assertIn('Mutter ScreenCast service running: True', out.getvalue())
        self.assertEqual(bus.return_value.call_sync.call_count, 1)

    def test_other_portals_skip_the_plasma_helper(self):
        self.capture.session = '/test'
        props = {'source_type': GLib.Variant('u', 4), 'mapping_id': GLib.Variant('s', 'other-output')}
        self.respond('Start', {'streams': GLib.Variant('a(ua{sv})', [(72, props)])})
        self.ended.assert_not_called()
        self.bus.call.assert_not_called()
        self.bus.call_with_unix_fd_list.assert_called_once()

    def test_plasma_calls_the_screenannex_helper(self):
        self.capture.session = '/test'
        self.capture.mode = (1920, 1080, 144000)
        props = {'source_type': GLib.Variant('u', 4), 'mapping_id': GLib.Variant('s', HelperTests.display)}
        self.respond('Start', {'streams': GLib.Variant('a(ua{sv})', [(72, props)])})
        self.ended.assert_not_called()
        args = self.bus.call.call_args.args
        self.assertEqual(args[:4], (helper.BUS, helper.PATH, helper.BUS + '1', 'SetVirtualMode'))
        self.assertEqual(args[4].unpack(), (HelperTests.display, *self.capture.mode))

    def test_virtual_source_and_cursor_required(self):
        for sources, cursors in [(3, 7), (7, 1), (0, 0)]:
            with self.assertRaises(RuntimeError):
                source_options(dict(AvailableSourceTypes=sources, AvailableCursorModes=cursors))
        opts = source_options(dict(AvailableSourceTypes=7, AvailableCursorModes=7))
        self.assertEqual(opts['types'].unpack(), 4)
        self.assertEqual(opts['cursor_mode'].unpack(), 2)

    def test_session_and_descriptor_lifetime(self):
        self.capture.start(1920, 1080, 144000)
        self.bus.call_finish.return_value = GLib.Variant('(a{sv})', ({
            'AvailableSourceTypes': GLib.Variant('u', 7),
            'AvailableCursorModes': GLib.Variant('u', 7)},))
        self.capture._properties(self.bus, None)
        self.assertIn('/request/1_432/', self.capture.pending)
        self.respond('CreateSession', {'session_handle': GLib.Variant('s', '/test')})
        self.respond('SelectSources', {})
        props = {'source_type': GLib.Variant('u', 4), 'pipewire-serial': GLib.Variant('t', 875)}
        self.respond('Start', {'streams': GLib.Variant('a(ua{sv})', [(72, props)])})
        descriptors = Gio.UnixFDList.new()
        with open(os.devnull, 'rb') as f:
            index = descriptors.append(f.fileno())
        self.bus.call_with_unix_fd_list_finish.return_value = GLib.Variant('(h)', (index,)), descriptors
        self.capture._opened(self.bus, None)
        fd = self.capture.fd
        self.ready.assert_called_once_with(72, fd, 875)
        os.fstat(fd)
        self.capture.close()
        self.capture.close()
        with self.assertRaises(OSError):
            os.fstat(fd)
        self.assertEqual(self.bus.call.call_args.args[3], 'Close')

    def test_deny_physical_monitor(self):
        self.respond('Start', {'streams': GLib.Variant('a(ua{sv})', [
            (123, {'source_type': GLib.Variant('u', 1)})])})
        self.ended.assert_called_once()
        self.bus.call_with_unix_fd_list.assert_not_called()

    def test_cancel(self):
        self.respond('Start', {}, 1)
        self.ended.assert_called_once_with(None)
        self.ready.assert_not_called()

    def test_close_with_pending_request_ignores_late_reply(self):
        self.capture._request('CreateSession', (), {})
        path = self.capture.pending
        self.capture.close()
        self.assertEqual(self.bus.call.call_args.args[1:4],
                         (path, 'org.freedesktop.portal.Request', 'Close'))
        self.capture._response(self.bus, None, path, None, None, None, 'CreateSession')
        self.ready.assert_not_called()
        self.assertIsNone(self.capture.session)

    @patch('src.libmirror.Gio.bus_get_sync')
    def test_reconnect_ignores_old_callback_and_keeps_exact_rate(self, bus):
        service = MirrorService()
        device = Mock(ips=['127.0.0.1'], port=6902, refresh_millihz=119880)
        with patch('src.libmirror.PortalCapture') as capture, patch.dict(os.environ, XDG_CURRENT_DESKTOP='KDE'):
            self.addCleanup(service.stop_all_streams)
            service.start_stream(device, 2560, 1440, refresh=120)
            first_ended = capture.call_args.args[2]
            capture.return_value.start.assert_called_once_with(2560, 1440, 119880)
            service.start_stream(device, 2560, 1440, refresh=60)
            capture.return_value.start.assert_called_with(2560, 1440, 60000)
            first_ended(None)
            self.assertTrue(service.is_streaming(device))
            capture.call_args.args[2](None)
            self.assertFalse(service.is_streaming(device))

    def test_isolated_sessions(self):
        service = MirrorService()
        other = MirrorService()
        session = Mock()
        service.sessions[('::1', 7777)] = session
        other.stop_all_streams()
        session.close.assert_not_called()
        service.stop_all_streams()
        service.stop_all_streams()
        session.close.assert_called_once_with()


class StreamTests(unittest.TestCase):
    def test_discovery_replacement_removes_only_old_endpoint(self):
        net = MirrorNetworkService.__new__(MirrorNetworkService)
        net.browser = Mock()
        net.on_removed = Mock()
        old = Mock(ips=['192.0.2.1'], port=6901)
        new = Mock(ips=['192.0.2.2'], port=6901)
        net.device_list = {'peer': old}
        net._update('peer', new)
        net._update('peer', new)
        net.on_removed.assert_called_once_with(old)
        self.assertIs(net.device_list['peer'], new)
        net.browser = None
        net._update('peer', None)
        net.on_removed.assert_called_once()

    @patch('src.libmirror.GLib.timeout_add_seconds')
    @patch('src.libmirror.monotonic', side_effect=[0, 2, 4])
    def test_status_measures_interval_bitrate(self, clock, timeout):
        service = MirrorService()
        service.on_status = Mock()
        session = Mock()
        capture, encoded = Mock(), Mock()
        session.pipeline.get_by_name.side_effect = [capture, encoded]
        capture.get_static_pad.return_value.get_current_caps.return_value = Gst.Caps.from_string(
            'video/x-raw,framerate=0/1,max-framerate=0/1')
        capture.props.stats.get_value.return_value = 180
        encoded.props.stats.get_value.side_effect = [180, 8000000, 180, 8000000]
        service._watch_capture(session, 1920, 1080, 144000)
        report = timeout.call_args.args[1]
        report()
        self.assertIn('90.0 FPS · 32.0 Mbit/s', service.on_status.call_args.args[0])
        report()
        self.assertIn('0.0 FPS · 0.0 Mbit/s', service.on_status.call_args.args[0])

    @patch('src.libmirror.GLib.timeout_add_seconds')
    def test_capture_limit_warns_once_and_idle_does_not_warn(self, timeout):
        service = MirrorService()
        service.on_status = Mock()
        service.on_lower_rate = Mock()
        session = Mock()
        capture = Mock()
        session.pipeline.get_by_name.side_effect = [capture, None]
        pad = capture.get_static_pad.return_value
        capture.props.stats.get_value.return_value = 0
        pad.get_current_caps.return_value = Gst.Caps.from_string(
            'video/x-raw,max-framerate=143914/1000,framerate=0/1')
        service._watch_capture(session, 2560, 1440, 144000)
        report = timeout.call_args.args[1]
        report()
        service.on_lower_rate.assert_not_called()
        pad.get_current_caps.return_value = Gst.Caps.from_string('video/x-raw,max-framerate=60/1')
        report()
        report()
        service.on_lower_rate.assert_called_once_with(session, 60)

    def test_fractional_scale_uses_physical_pixels(self):
        monitor = Mock()
        monitor.get_geometry.return_value = Mock(width=2048, height=1152)
        monitor.get_scale.return_value = 1.25
        monitor.get_refresh_rate.return_value = 143914
        self.assertEqual(monitor_mode(monitor), (['2560x1440'], 143914))

    def test_source(self):
        src = capture_source(4, 7, 890, 2560, 1440, 143973)
        for part in ('target-object=890', 'fd=7', 'min-buffers=4', '143973/1000', 'width=2560'):
            self.assertIn(part, src)
        self.assertNotIn('path=', src)
        self.assertIn('path=4', capture_source(4, 7, None, 1920, 1080, 144000))
        mutter = capture_source(4, None, None, 1920, 1080, 144000)
        self.assertIn('max-framerate=144/1', mutter)
        self.assertNotIn('fd=', mutter)

    def test_encoder_units(self):
        options = encoder_options(50000, 144, 'fast', True)
        self.assertIn('bitrate=50000 ', options['nvh264enc'])
        self.assertIn('rc-mode=cbr', options['nvh264enc'])
        self.assertIn('vbv-buffer-size=694', options['nvh264enc'])
        self.assertIn('gop-size=36', options['nvh264enc'])
        self.assertIn('key-int-max=36', options['x264enc'])
        self.assertIn('bitrate=50000000 ', options['openh264enc'])
        self.assertGreater(recommended_bitrate(2560, 1440, 144000), 80000)

    def test_receiver(self):
        for resolution, expected in [(b'2560x1440,1280x720', (2560, 1440)),
                                     (b'1080x1920', (1080, 1920)), (b'abc,0x2', None)]:
            info = ServiceInfo(SERVICE, 'test.' + SERVICE, server='test.local.', port=6902,
                               addresses=[socket.inet_aton('127.0.0.1')],
                               properties={b'mhcast_resolutions': resolution,
                                           b'mhcast_refresh_millihz': b'143973',
                                           b'mhcast_supported_codecs': b'mirrorhall-h264-udp'})
            dev = parse_receiver(info)
            self.assertEqual(dev.dimensions if dev else None, expected)
            if dev:
                self.assertEqual(dev.refresh_millihz, 143973)


if __name__ == '__main__':
    unittest.main()
