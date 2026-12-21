'''
The main ScreenAnnex window
'''

import gi

gi.require_version('GstVideo', '1.0')
gi.require_version('Gst', '1.0')
gi.require_version('Gtk', '4.0')
from gi.repository import Adw, Gtk, GLib, Gdk
from .mh_device_item import MhDeviceItem
from .libcast import MirrorNetworkService
from .libmirror import MirrorService
from .mh_player import GstMirrorWidget
from .mh_error_dialogs import MhErrorDialogs

@Gtk.Template(resource_path='/io/github/joshjarm/ScreenAnnex/mh_window.ui')
class ScreenAnnexWindow(Adw.ApplicationWindow):
    __gtype_name__ = 'ScreenAnnexWindow'
    sink_port = None
    set_prefer_dark_mode = None

    header_bar = Gtk.Template.Child()
    rtsp_banner = Gtk.Template.Child()
    label = Gtk.Template.Child()
    sublabel = Gtk.Template.Child()
    spinner = Gtk.Template.Child()
    switch_role = Gtk.Template.Child()
    server_ip_list = Gtk.Template.Child()
    client_view = Gtk.Template.Child()
    server_view = Gtk.Template.Child()
    outer_box = Gtk.Template.Child()
    main_view = Gtk.Template.Child()
    video_player = Gtk.Template.Child()
    listbox_devices = Gtk.Template.Child()
    mh_device_item = Gtk.Template.Child()
    toast_overlay = Gtk.Template.Child()

    def __init__(self, net_service: MirrorNetworkService, dbus_service: MirrorService, sink_port: int, **kwargs):
        super().__init__(**kwargs)
        self.net_service = net_service
        self.dbus_service = dbus_service
        self.player = None
        self.toast = Adw.Toast(title="Press Esc to leave fullscreen")
        self.dbus_service.output_rate = self._output_rate
        self.dbus_service.on_error = MhErrorDialogs(self).stream_error
        self.dbus_service.on_status = self.sublabel.set_label
        self.dbus_service.on_stopped = self._stopped
        self.dbus_service.on_lower_rate = self._lower_rate
        keys = Gtk.EventControllerKey()
        keys.connect('key-pressed', self._key)
        self.add_controller(keys)
        self.sink_port = sink_port

        self.switch_role.connect("clicked", self.switch_role_cb)

        gesture = Gtk.GestureClick()
        gesture.connect("released", self.toggle_fullscreen)
        self.video_player.add_controller(gesture)

        self.set_device_list([])
        self.poll = GLib.timeout_add_seconds(3, self._glib_update_device_list)
        self.connect('close-request', self._close)
        self.get_application().connect('shutdown', self._close)

    def _output_rate(self, name):
        for monitor in self.get_display().get_monitors():
            if name and monitor.get_connector() == name:
                return monitor.get_refresh_rate()
        return 0

    def _close(self, *_):
        if self.poll:
            GLib.source_remove(self.poll)
            self.poll = 0
        if self.player:
            self.player.stop()
        self.dbus_service.stop_all_streams()
        return False

    def _key(self, controller, key, code, state):
        if self.player and (key == Gdk.KEY_F11 or (key == Gdk.KEY_Escape and self.is_fullscreen())):
            self.toggle_fullscreen(None)
            return True
        return False

    def _stopped(self):
        if not self.dbus_service.sessions:
            self.sublabel.set_label('Choose a nearby display. Video is unencrypted. Use a trusted LAN.')
        self._glib_update_device_list()

    def _lower_rate(self, session, limit):
        device = session.device
        if device is None:
            return
        rate = round(limit)
        reason = (f'The virtual monitor or capture for {device.name} is limited to '
                  f'{limit:g} FPS. Check Display Settings or the Plasma helper.')
        if rate >= 30:
            reason += (f' You can reconnect at {rate} Hz and {rate} FPS while keeping '
                       f'{device.resolutions[0]}. Plasma may ask you to approve sharing again.')
        dialog = Adw.MessageDialog.new(
            self, 'Capture refresh is limited', reason)
        dialog.add_response('keep', 'Keep streaming')
        if rate >= 30:
            dialog.add_response('match', f'Reconnect at {rate} Hz')
        dialog.set_close_response('keep')

        def response(widget, answer):
            current, _ = self.dbus_service.get_session(device.ips[0], device.port)
            if answer == 'match' and current is session:
                self._connect_device(device, rate)

        dialog.connect('response', response)
        dialog.present()

    # GLib task to refresh device list periodically
    def _glib_update_device_list(self):
        if not self.player:
            self.set_device_list(self.net_service.device_list.values())
        return True
    
    def set_rtsp_server_endpoint(self, endpoint):
        self.rtsp_banner.set_title("A virtual monitor is active on <a href='rtsp://{}:8554/{}'>rtsp://{}:8554/{}</a>.".format(self.net_service.get_iface_ips()[0], endpoint, self.net_service.get_iface_ips()[0], endpoint))
        self.rtsp_banner.set_revealed(endpoint is not None)

    # Binds the GStreamer player widget to the pipeline
    def setup_video_player(self):
        self.player = GstMirrorWidget(self.sink_port, self)
        while self.video_player.get_first_child():
            self.video_player.remove(self.video_player.get_first_child())
        self.video_player.append(self.player)

    # Toggles fullscreen mode
    def toggle_fullscreen(self, button, a = None, b = None, c = None):
        if not self.player:
            return
        self.video_player.set_cursor_from_name('default' if self.is_fullscreen() else 'none')
        if self.is_fullscreen():
            self.server_ip_list.set_visible(True)
            self.main_view.add_css_class("padded-view")
            self.unfullscreen()
            self.header_bar.set_visible(True)
        else:
            self.server_ip_list.set_visible(False)
            self.main_view.remove_css_class("padded-view")
            self.fullscreen()
            self.header_bar.set_visible(False)
            
            if self.toast:
                self.toast.set_timeout(3)
                self.toast_overlay.add_toast(self.toast)
                self.toast = None

    # Sets the dark mode for the window
    def set_dark_mode(self, dark_mode):
            style_manager = Adw.StyleManager.get_default()
            if dark_mode:
                style_manager.set_color_scheme(Adw.ColorScheme.FORCE_DARK)
                self.outer_box.add_css_class("psychedelic-bg")
            else:
                style_manager.set_color_scheme(Adw.ColorScheme.DEFAULT)
                self.outer_box.remove_css_class("psychedelic-bg")

    def update_receiver_status(self, fps, network=''):
        try:
            self.get_application()._update_resolutions(self.get_surface())
        except Exception as exc:
            self.server_ip_list.set_text(str(exc))
            return
        addresses = ', '.join(self.net_service.get_iface_ips())
        mode = self.net_service.data
        hz = f' · {mode.refresh_millihz / 1000:g} Hz' if mode.refresh_millihz else ''
        self.server_ip_list.set_text(f'{addresses} · UDP {self.sink_port}\n'
                                     f'{mode.resolutions[0]}{hz} · '
                                     f'decoded {fps:.1f} FPS · unencrypted'
                                     + ('\n' + network if network else ''))

    def switch_role_cb(self, button):
        if not self.player:
            try:
                self.get_application()._update_resolutions(self.get_surface())
                self.setup_video_player()
                self.net_service.mdns_start_announce()
            except Exception as exc:
                if self.player:
                    self.player.stop()
                    self.video_player.remove(self.player)
                    self.player = None
                self.switch_role.set_active(False)
                MhErrorDialogs(self).pipeline_error(exc)
                return
            self.net_service.mdns_stop_discover()
            self.dbus_service.stop_all_streams()
            self.rtsp_banner.set_revealed(False)
            self.set_dark_mode(True)
            self.main_view.set_visible_child_name('server_view')
            self.switch_role.set_label('Stop Receiving')
            self.update_receiver_status(0)
        else:
            if self.is_fullscreen():
                self.toggle_fullscreen(None)
            self.player.stop()
            self.video_player.remove(self.player)
            self.player = None
            self.net_service.mdns_stop_announce()
            self.net_service.mdns_start_discover()
            self.set_dark_mode(False)
            self.main_view.set_visible_child_name('client_view')
            self.switch_role.set_label('Use as Display')
            self._stopped()
        self.switch_role.set_active(self.player is not None)
        self.get_application().lookup_action('connect-manually').set_enabled(not self.player)

    # Updates device list in UI
    def set_device_list(self, devices):
        self.clear_device_list()
        if devices is None or len(devices) == 0:
            self.spinner.show()
            self.listbox_devices.hide()
        else:
            self.spinner.hide()
            self.listbox_devices.show()

        for device in devices:
            item = MhDeviceItem(device)
            item.set_active(self.dbus_service.is_streaming(device))
            item.connect("clicked", self.toggle_stream)
            self.listbox_devices.append(item)

    # TODO: continuous clear+set is weird and glitchy
    def clear_device_list(self):
        while self.listbox_devices.get_first_child():
            self.listbox_devices.remove(self.listbox_devices.get_first_child())

    def toggle_stream(self, item):
        device = item.device
        if item.get_active():
            self.start_device(device)
        else:
            self.dbus_service.stop_stream(device.ips[0], device.port)
            self._stopped()

    def _connect_device(self, device, target):
        try:
            self.dbus_service.start_stream(device, *device.dimensions, refresh=target)
            self.sublabel.set_label('Starting virtual display…')
        except Exception as exc:
            MhErrorDialogs(self).stream_error(exc)
        self._glib_update_device_list()

    def start_device(self, device):
        rate = self.dbus_service.gsettings.get_int('framerate')
        receiver = round(device.refresh_millihz / 1000)
        if 30 <= receiver < rate:
            dialog = Adw.MessageDialog.new(
                self, f'Use {receiver} Hz?',
                f'The receiver runs at {receiver} Hz. It cannot show {rate} separate frames '
                f'per second in this mode. Keep {device.resolutions[0]} and match its refresh rate?')
            dialog.add_response('cancel', 'Cancel')
            dialog.add_response('match', f'Use {receiver} Hz')
            dialog.set_close_response('cancel')
            dialog.connect('response', lambda _, answer: self._connect_device(device, receiver) if answer == 'match'
                           else self._glib_update_device_list())
            dialog.present()
        else:
            self._connect_device(device, rate)
