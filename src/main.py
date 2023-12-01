# main.py
#
# Copyright 2023 Raffaele T.
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <http://www.gnu.org/licenses/>.
#
# SPDX-License-Identifier: GPL-3.0-or-later

import sys, subprocess, socket, gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')

from gi.repository import Gtk, Gio, Adw, GLib
from .mh_window import MirrorhallWindow
from .libmh_network import MhNetworkDevice, MhNetworkDeviceData
from .libmh_dbus import DBusStreamer


class MirrorhallApplication(Adw.Application):
    """The main application singleton class."""

    def __init__(self, net_device: MhNetworkDevice, dbus_device: DBusStreamer):
        #from random import random
        #cache_buster = int(random() * 100) # debug! to launch many instances
        super().__init__(application_id='eu.nokun.MirrorHall',#+str(cache_buster),
                         flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        
        self.net_device = net_device
        self.dbus_device = dbus_device
        self.create_action('quit', lambda *_: self.quit(), ['<primary>q'])
        self.create_action('about', self.on_about_action)
        self.create_action('preferences', self.on_preferences_action)
        self.create_action('connect-manually', self.on_connect_manually_action)
        if self.gnome_settings_available():
            self.create_action('open-gnome-settings', self.on_open_gnome_display_settings_action)

    def do_activate(self):
        """Called when the application is activated.

        We raise the application's main window, creating it if
        necessary.
        """
        win = self.props.active_window
        if not win:
            win = MirrorhallWindow(net_device=self.net_device, dbus_device=self.dbus_device, application=self)
        win.present()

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
        print('app.preferences action activated')

    def on_connect_manually_action(self, widget, _):
        print("Connecting manually")
        # pop up a dialog to enter the IP address of the server as modal on top of the window
        dialog = Gtk.Dialog(title="Teleport", transient_for=self.props.active_window)
        dialog.set_modal(True)
        dialog.set_default_response(Gtk.ResponseType.OK)
        # use header bar instead of title bar
        header_bar = Gtk.HeaderBar()
        # hide the close button
        header_bar.set_show_title_buttons(False)
        #header_bar.set_title("Connect to a Mirror")


        content_area = dialog.get_content_area()
        label = Gtk.Label.new("Make sure the mirror is reachable (e.g. on UDP)")
        entry = Gtk.Entry()
        entry.set_placeholder_text("IP address of the mirror")
        container_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        container_box.set_margin_top(20)
        container_box.set_margin_bottom(20)
        container_box.set_margin_start(20)
        container_box.set_margin_end(20)
        container_box.append(label)
        container_box.append(entry)
        content_area.append(container_box)



        def handle_click(button):
            host = entry.get_text()
            # TODO: port must be received by pinging remote device
            def_port = 6901
            # TODO: ping & validate host; just THEN negotiate and set res!
            c = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            c.settimeout(1)
            try:
                # TODO: why does this NOT fail e.g. if host = ""?
                ip = socket.gethostbyname(host)
                print("Trying to connect to %s (%s)"%(host, ip))
                c.connect((ip, 6901))
                c.close()
                # TODO: check if it's a mirrorhall device, negotiate, etc.
            except:
                print("Can't connect to host")
                entry.add_css_class("error")
                return

            entry.remove_css_class("error")

            target_id = '%s:%d'%(host,def_port)
            device = MhNetworkDeviceData(target_id, host, def_port, host, ['added manually'], 'network-wireless-hotspot-symbolic', '??')
            self.net_device.device_list[id] = device

            virtual_width = 1280
            virtual_height = 720
            # TODO: add "sticky" device to shown list!
            self.dbus_device.start_stream(device, virtual_width, virtual_height)
            print('Streaming on port %d'%def_port)

            self.net_device.device_list[id] = MhNetworkDeviceData(target_id, host, def_port, ip, ['added manually'], 'network-wireless-hotspot-symbolic', '??')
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


"""The application's entry point."""
def main(version):
    print("mirrorhall: Loading network backend...")
    net_device = MhNetworkDevice()
    dbus_device = DBusStreamer()
    # DEBUG: call all (which to call should depend on role)
    net_device.mdns_start_discover()

    print("mirrorhall: Backend loaded.")
    # net_device.mdns_start_announce()
    app = MirrorhallApplication(net_device, dbus_device)
    return app.run(sys.argv)




