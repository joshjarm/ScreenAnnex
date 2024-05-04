import sys, subprocess, socket, gi, random, os

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')

from gi.repository import Gtk, Gdk, Gio, Adw, GLib
from .mh_window import MirrorhallWindow
from .mh_prefs_window import MhPrefsWindow
from .libbrokecast import MirrorNetworkService, MhNetworkDeviceData
from .libmirror import MirrorService


class MirrorhallApplication(Adw.Application):
    """The main application singleton class."""

    def __init__(self, net_service: MirrorNetworkService, dbus_service: MirrorService, port_sink: int, debug):
        session_id = '-sess'+str(random.random() * 1000) if debug else ''# to launch many instances at the same time
        super().__init__(application_id='eu.nokun.MirrorHall' + str(session_id),
                         flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        
        self.net_service = net_service
        self.dbus_service = dbus_service
        self.port_sink = port_sink
        self.create_action('quit', lambda *_: self.quit(), ['<primary>q'])
        self.create_action('about', self.on_about_action)
        self.create_action('preferences', self.on_preferences_action)
        self.create_action('connect-manually', self.on_connect_manually_action)
        self.create_action('set-max-res', self.on_set_max_res_action)
        if self.gnome_settings_available():
            self.create_action('open-gnome-settings', self.on_open_gnome_display_settings_action)

    def do_activate(self):
        """Called when the application is activated.

        We raise the application's main window, creating it if
        necessary.
        """
        win = self.props.active_window
        if not win:
            win = MirrorhallWindow(net_service=self.net_service, dbus_service=self.dbus_service, port_sink=self.port_sink, application=self)
        win.present()
        self._update_resolutions(win.get_surface())

    def on_about_action(self, widget, _):
        """Callback for the app.about action."""
        about = Adw.AboutWindow(transient_for=self.props.active_window,
                                application_name='Mirror Hall',
                                application_icon='eu.nokun.MirrorHall',
                                developer_name='Raffaele T. (nokun)',
                                version='0.1.0',
                                developers=['Raffaele T. (nokun)'],
                                copyright='© 2023 nokun')
        about.present()

    def on_preferences_action(self, widget, _):
        """Callback for the app.preferences action."""
        window = MhPrefsWindow(transient_for=self.props.active_window)
        window.show()


    def on_set_max_res_action(self, widget, _):
        print('app.set_max_res action activated')

    def on_connect_manually_action(self, widget, _):
        print("Connecting manually")
        # pop up a dialog to enter the IP address of the server as modal on top of the window
        dialog = Gtk.Dialog(title="Teleport", transient_for=self.props.active_window)
        dialog.set_modal(True)
        dialog.set_default_response(Gtk.ResponseType.OK)
        dialog.set_resizable(False)
        # use header bar instead of title bar
        header_bar = Gtk.HeaderBar()
        # hide the close button
        header_bar.set_show_title_buttons(False)
        #header_bar.set_title("Connect to a Mirror")


        content_area = dialog.get_content_area()
        container_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=20)
        container_box.set_margin_top(20)
        container_box.set_margin_bottom(20)
        container_box.set_margin_start(20)
        container_box.set_margin_end(20)
        label = Gtk.Label.new("Make sure the mirror is reachable (e.g. on UDP)")
        container_box.append(label)
        host_entry = Gtk.Entry()
        host_entry.set_placeholder_text("IP address")
        host_entry.set_hexpand(True)
        port_entry = Gtk.Entry()
        port_entry.set_placeholder_text("port")
        port_entry.set_input_purpose(Gtk.InputPurpose.NUMBER)
        port_entry.set_hexpand(False)
        port_entry.set_max_width_chars(5)
        entry_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        entry_box.add_css_class("linked")
        entry_box.append(host_entry)
        entry_box.append(port_entry)
        container_box.append(entry_box)
        content_area.append(container_box)



        def handle_click(button):
            host_entry.remove_css_class("error")
            port_entry.remove_css_class("error")

            try:
                port = int(port_entry.get_text())
            except:
                port_entry.add_css_class("error")
                return

            # TODO: ping & validate host+port; just THEN negotiate and set res!
            c = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            c.settimeout(1)
            try:
                host = host_entry.get_text()
                # TODO: why does this NOT fail e.g. if host = ""?
                ip = socket.gethostbyname(host)
                print("Trying to connect to %s (%s)"%(host, ip))
                c.connect((ip, port))
                c.close()
                # TODO: check if it's a mirrorhall device, negotiate, etc.
            except:
                print("Can't connect to host")
                host_entry.add_css_class("error")
                return

            target_id = '%s:%d'%(host,port)
            device = MhNetworkDeviceData(target_id, host, port, host, ['added manually'], 'network-wireless-hotspot-symbolic', '??')
            self.net_service.device_list[id] = device

            virtual_width = 1280
            virtual_height = 720
            # TODO: add "sticky" device to shown list!
            self.dbus_service.start_stream(device, virtual_width, virtual_height)
            print('Streaming on port %d'%port)

            self.net_service.device_list[id] = MhNetworkDeviceData(target_id, host, port, ip, ['added manually'], 'network-wireless-hotspot-symbolic', '??')
            self.props.active_window._glib_update_device_list()
            dialog.close()

        connect_button = Gtk.Button.new_with_label("Connect")
        connect_button.add_css_class("suggested-action")
        cancel_button = Gtk.Button.new_with_label("Cancel")
        connect_button.connect("clicked", handle_click)
        cancel_button.connect("clicked", lambda button: dialog.close())

        header_bar.pack_start(cancel_button)
        header_bar.pack_end(connect_button)
        dialog.set_titlebar(header_bar)


        dialog.show()

    def gnome_settings_available(self):
        try:
            gio_app = Gio.AppInfo.create_from_commandline("gnome-control-center", None, Gio.AppInfoCreateFlags.NONE)
            return True
        except:
            try:
                # see if binary for g-c-c is available in host
                subprocess.check_output(["flatpak-spawn", "--host", "gnome-control-center", "--version"])
                return True
            except:
                return False
    def on_open_gnome_display_settings_action(self, widget, _):
        print("Opening GNOME Control Center, Display Settings")
        try:
            gio_app = Gio.AppInfo.create_from_commandline("gnome-control-center", None, Gio.AppInfoCreateFlags.NONE)
            gio_app.launch([], None)
        except:
            # flatpak-spawn --host gnome-control-center display
            try:
                subprocess.Popen(["flatpak-spawn", "--host", "gnome-control-center", "display"])
            except:
                # show a toast that it's not installed
                print("gnome-control-center not found")


    def create_action(self, name, callback, shortcuts=None):
        """Add an application action.

        Args:
            name: the name of the action
            callback: the function to be called when the action is
              activated
            shortcuts: an optional list of accelerators
        """
        action = Gio.SimpleAction.new(name, None)
        action.connect("activate", callback)
        self.add_action(action)
        if shortcuts:
            self.set_accels_for_action(f"app.{name}", shortcuts)

    # e.g. #["1920x1080", "1280x720", "640x480"],
    # TODO: is this correct?
    def _update_resolutions(self, surface):
        display = Gdk.Display.get_default()
        monitor = display.get_monitor_at_surface(surface)
        scale_factor = monitor.get_scale_factor()
        geometry = monitor.get_geometry()
        x = geometry.width * scale_factor
        y = geometry.height * scale_factor

        self.net_service.set_resolutions([
            "{}x{}".format(x,y),
            "{}x{}".format(int(x*2/3),int(y*2/3)), # hardcoded lower-res stream
            "{}x{}".format(int(x/2),int(y/2)) # hardcoded half-res stream
        ])


"""The application's entry point."""
def main(version):
    settings = Gio.Settings.new("eu.nokun.MirrorHall")
    # port_sink for now is randomly chosen between 6901 and 6999. yes, you can be unlucky.
    if settings.get_int('sink-port') == 0:
        port_sink = 6901 + random.randint(0, 98)

    print("mirrorhall: Loading network backend...")
    net_service = MirrorNetworkService(port_sink)
    dbus_service = MirrorService(port_sink)
    # DEBUG: call all (which to call should depend on role)
    net_service.mdns_start_discover()

    print("mirrorhall: Backend loaded.")
    # net_service.mdns_start_announce()

    debug = os.getenv("MH_MULTI")
    if debug:
        print("Running in debug mode (multiple instances possible)")

    app = MirrorhallApplication(net_service, dbus_service, port_sink, debug)
    return app.run(sys.argv)






