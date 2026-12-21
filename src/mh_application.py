'''
Entry point of the ScreenAnnex application
'''
import sys, subprocess, socket, gi, random, os, shutil

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')

from gi.repository import Gtk, Gio, Adw
from .mh_window import ScreenAnnexWindow
from .mh_prefs_window import MhPreferencesWindow
from .mh_error_dialogs import MhErrorDialogs
from .mh_teleport_dialog import MhTeleportDialog
from .libcast import CODEC, MirrorNetworkService, MhNetworkDeviceData, monitor_mode
from .libmirror import MirrorService

# Main application singleton
class ScreenAnnexApplication(Adw.Application):
    def __init__(self, net_service: MirrorNetworkService, dbus_service: MirrorService, sink_port: int, debug, version):
        session_id = f'.session{os.getpid()}' if debug else ''
        if debug:
            print("Running in MH_MULTI debug mode.. Multiple app instances allowed.")
        
        super().__init__(application_id='io.github.joshjarm.ScreenAnnex' + str(session_id),
                         flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        
        self.rtsp_server_endpoint = None
        self.version = version
        self.net_service = net_service
        self.dbus_service = dbus_service
        self.sink_port = sink_port
        self.create_action('quit', lambda *_: self.quit(), ['<primary>q'])
        self.create_action('about', self.on_about_action)
        self.create_action('preferences', self.on_preferences_action)
        self.create_action('connect-manually', self.on_connect_manually_action, ['<primary>c'])
        self.rtsp_action = self.create_action('connect-rtsp', self.on_connect_rtsp_action, ['<primary>r'])
        self.create_action('switch-role', lambda *_: self.props.active_window.switch_role_cb(None), ['<primary>x'])
        self.create_action('open-display-settings', self.open_display_settings, ['<primary>d'])
        self.create_action('disconnect', lambda *_: self.disconnect_all(), ['<primary><shift>d'])
        self.connect('shutdown', self._shutdown)
        self.net_service.on_removed = self._removed
        self.rtsp_action.set_enabled(self.dbus_service.backend == 'mutter'
                                     and bool(gi.Repository.get_default().enumerate_versions('GstRtspServer')))

    def _removed(self, device):
        if self.dbus_service.is_streaming(device):
            self.dbus_service.stop_stream(device.ips[0], device.port)
            self.dbus_service.on_stopped()

    def disconnect_all(self):
        self.dbus_service.stop_all_streams()
        if self.props.active_window:
            self.dbus_service.on_stopped()

    def _shutdown(self, app):
        self.dbus_service.stop_all_streams()
        self.net_service.close()

    def do_activate(self):
        win = self.props.active_window
        
        if not win:
            win = ScreenAnnexWindow(net_service=self.net_service, dbus_service=self.dbus_service, sink_port=self.sink_port, application=self)
        win.present()
        self._update_resolutions(win.get_surface())

        settings = Gio.Settings.new("io.github.joshjarm.ScreenAnnex")
        if self.dbus_service.backend == 'mutter' and settings.get_boolean('first-run'):
            MhErrorDialogs(win).mutter_47_warning()
            settings.set_boolean('first-run', False)

    def on_about_action(self, widget, _):
        project = 'https://github.com/joshjarm/ScreenAnnex'
        about = Adw.AboutDialog(
            application_name='ScreenAnnex',
            application_icon='io.github.joshjarm.ScreenAnnex',
            developer_name='joshjarm',
            version=self.version,
            comments='Extend your Linux desktop onto a second computer. '
                     'Video is unencrypted. Use a trusted local network.',
            developers=['joshjarm', 'Raffaele T. (nokun) — original Mirror Hall'],
            artists=['Tobias Bernard — application icon'],
            website=project,
            issue_url=project + '/issues',
            license_type=Gtk.License.GPL_3_0,
            copyright='© 2024 nokun.eu',
        )
        about.add_link('Original Mirror Hall project', 'https://gitlab.gnome.org/r/mirrorhall')
        about.present(self.props.active_window)

    def on_preferences_action(self, widget, _):
        window = MhPreferencesWindow(transient_for=self.props.active_window)
        window.show()


    def on_connect_manually_action(self, widget, _):
        def on_manual_connect(w):
            dialog.host_entry.remove_css_class("error")
            dialog.port_entry.remove_css_class("error")
            dialog.resolution.remove_css_class("error")
            dialog.refresh.remove_css_class("error")

            try:
                port = int(dialog.port_entry.get_text())
            except ValueError:
                dialog.port_entry.add_css_class("error")
                return

            if not 1 <= port <= 65535:
                dialog.port_entry.add_css_class("error")
                return
            host = dialog.host_entry.get_text().strip()
            try:
                if not host:
                    raise OSError
                ip = socket.gethostbyname(host)
            except OSError:
                dialog.host_entry.add_css_class("error")
                return
            try:
                res = dialog.resolution.get_text().lower().replace('×', 'x').strip()
                width, height = map(int, res.split("x"))
                if not (200 <= width <= 8192 and 200 <= height <= 8192):
                    raise ValueError
            except ValueError:
                dialog.resolution.add_css_class("error")
                return
            try:
                value = dialog.refresh.get_text().strip()
                hz = float(value.replace(',', '.')) if value else 0
                if value and not 29.5 <= hz <= 1000:
                    raise ValueError
            except ValueError:
                dialog.refresh.add_css_class("error")
                return
            device = MhNetworkDeviceData(host, host, port, [ip], [f'{width}x{height}'],
                                         'computer', [CODEC], round(hz * 1000))
            self.net_service.device_list[f'{ip}:{port}'] = device
            dialog.parent_window.start_device(device)
            dialog.close()

        dialog = MhTeleportDialog(self.props.active_window, on_manual_connect)
        dialog.present()


    def on_connect_rtsp_action(self, widget, _):
        dialog = Gtk.Dialog(title="Cast to RTSP", transient_for=self.props.active_window)
        dialog.set_modal(True)
        dialog.set_default_response(Gtk.ResponseType.OK)
        dialog.set_resizable(False)
        header_bar = Gtk.HeaderBar()
        header_bar.set_show_title_buttons(False)


        content_area = dialog.get_content_area()

        if not self.rtsp_server_endpoint:
            banner_text = "☠️ RTSP latency is awful. This should be a last resort."
        else:
            banner_text = "📡 You already have one active stream at <a href=\"rtsp://localhost:8554/%s\">rtsp://localhost:8554/%s</a>"%(
                self.rtsp_server_endpoint, self.rtsp_server_endpoint
            )
        banner = Adw.Banner()
        banner.set_use_markup(True)
        banner.set_title(banner_text)
        banner.set_revealed(True)
        content_area.append(banner)
        
        container_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        container_box.set_margin_top(10)
        container_box.set_margin_bottom(10)
        container_box.set_margin_start(20)
        container_box.set_margin_end(20)
        container_box.append(Gtk.Label.new("Create a virtual screen over RTSP, e.g. for use with VLC"))

        width_entry = Gtk.Entry()
        width_entry.set_text('1280')
        width_entry.set_placeholder_text("width")
        width_entry.set_hexpand(True)
        width_entry.set_max_width_chars(4)
        height_entry = Gtk.Entry()
        height_entry.set_text('720')
        height_entry.set_placeholder_text("height")
        height_entry.set_hexpand(True)
        height_entry.set_max_width_chars(4)

        endpoint_label = Gtk.Label()
        endpoint_label.set_use_markup(True)
        def set_endpoint_label(_=None):
            endpoint_label.set_markup(
                "A server will start on <a href=\"rtsp://localhost:8554/%s\">rtsp://localhost:8554/%s</a>."%(
                    endpoint_entry.get_text(),
                    endpoint_entry.get_text(),
                )
            )

        endpoint_entry = Gtk.Entry()
        endpoint_entry.set_text('mirror')
        endpoint_entry.set_placeholder_text("endpoint")
        endpoint_entry.set_hexpand(False)
        endpoint_entry.set_max_width_chars(8)
        endpoint_entry.connect("changed", set_endpoint_label)

        entry_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        entry_box.add_css_class("linked")
        entry_box.append(width_entry)
        entry_box.append(height_entry)
        entry_box.append(endpoint_entry)
        container_box.append(entry_box)
        content_area.append(container_box)

        container_box.append(endpoint_label)
        set_endpoint_label()


        def handle_manual_connect(button):
            width_entry.remove_css_class("error")
            height_entry.remove_css_class("error")
            endpoint_entry.remove_css_class("error")

            try:
                width = int(width_entry.get_text())
            except:
                width_entry.add_css_class("error")
                return
            try:
                height = int(height_entry.get_text())
            except:
                height_entry.add_css_class("error")
                return
            
            endpoint = endpoint_entry.get_text()

            if endpoint == "" or not endpoint.isalnum():
                endpoint_entry.add_css_class("error")
                return
            
            if self.dbus_service.get_session('rtsp:%s'%endpoint, 8554)[0]:
                endpoint_entry.add_css_class("error")
                return

            try:
                self.dbus_service.start_stream(None, width, height, False, endpoint)
            except Exception as e:
                MhErrorDialogs(self.props.active_window).stream_error(e)
                return
                
            # self.net_service.device_list[target_id] = device
            # self.props.active_window._glib_update_device_list()

            print('Enabled RTSP server on rtsp://localhost:8554/%s'%endpoint)
            self.rtsp_server_endpoint = endpoint
            self.props.active_window.set_rtsp_server_endpoint(endpoint)
            self.rtsp_action.set_enabled(False)
            dialog.close()

        connect_button = Gtk.Button.new_with_label("Stream")
        connect_button.add_css_class("suggested-action")
        cancel_button = Gtk.Button.new_with_label("Cancel")
        connect_button.connect("clicked", handle_manual_connect)
        cancel_button.connect("clicked", lambda button: dialog.close())
        header_bar.pack_start(cancel_button)
        header_bar.pack_end(connect_button)

        dialog.set_titlebar(header_bar)
        dialog.show()

    def open_display_settings(self, *_):
        desktops = os.environ.get('XDG_CURRENT_DESKTOP', '').lower().split(':')
        command = None
        where = 'your desktop’s display settings'
        if 'kde' in desktops:
            command = ['systemsettings', 'kcm_kscreen']
            where = 'System Settings → Display & Monitor'
        elif 'gnome' in desktops:
            command = ['gnome-control-center', 'display']
            where = 'Settings → Displays'
        if command and shutil.which(command[0]):
            subprocess.Popen(command)
            return
        dialog = Adw.MessageDialog.new(self.props.active_window, 'Arrange displays',
                                       f'Open {where} on the sender to position your virtual monitor.')
        dialog.add_response('close', 'Close')
        dialog.present()

    def create_action(self, name, callback, shortcuts=None):
        action = Gio.SimpleAction.new(name, None)
        action.connect("activate", callback)
        self.add_action(action)
        if shortcuts:
            self.set_accels_for_action(f"app.{name}", shortcuts)
        return action

    def _update_resolutions(self, surface):
        monitor = surface.get_display().get_monitor_at_surface(surface)
        if monitor is None:
            return
        self.net_service.set_resolutions(*monitor_mode(monitor))


# Application entry point
def main(version):
    settings = Gio.Settings.new("io.github.joshjarm.ScreenAnnex")
    # sink_port for now is randomly chosen between 6901 and 6999. yes, you can be unlucky.
    sink_port = settings.get_int('sink-port')
    if not sink_port:
        sink_port = 6901 + random.randint(0, 98)

    try:
        net_service = MirrorNetworkService(sink_port)
        dbus_service = MirrorService()
        net_service.mdns_start_discover()
        print("screenannex: network backend loaded.")
    except Exception as e:
        print(f'Could not start ScreenAnnex: {e}', file=sys.stderr)
        return 1

    debug = os.getenv("MH_MULTI")
    app = ScreenAnnexApplication(net_service, dbus_service, sink_port, debug, version)
    return app.run(sys.argv)
