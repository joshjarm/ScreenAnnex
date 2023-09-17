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

import sys
import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')

from gi.repository import Gtk, Gio, Adw, GLib
from .mh_window import MirrorhallWindow
from .libmh_network import MhNetworkDevice
from .libmh_dbus import DBusStreamer


class MirrorhallApplication(Adw.Application):
    """The main application singleton class."""

    def __init__(self, net_device: MhNetworkDevice, dbus_device: DBusStreamer):
        super().__init__(application_id='dev.cuni.MirrorHall',
                         flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        
        self.net_device = net_device
        self.dbus_device = dbus_device
        self.create_action('quit', lambda *_: self.quit(), ['<primary>q'])
        self.create_action('about', self.on_about_action)
        self.create_action('preferences', self.on_preferences_action)
        self.create_action('switch-role', self.on_switch_role_action)
        self.create_action('connect-manually', self.on_connect_manually_action)

        # setup glib timeout for device list update - TODO: move to actual parent widget?
        self._glib_update_device_list()
        GLib.timeout_add_seconds(10, self._glib_update_device_list)

    def _glib_update_device_list(self):
        new_dlist = self.net_device.device_list.values()
        if self.props.active_window is not None:
            self.props.active_window.set_device_list( new_dlist )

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
                                application_name='mirrorhall',
                                application_icon='dev.cuni.MirrorHall',
                                developer_name='Raffaele T.',
                                version='0.1.0',
                                developers=['Raffaele T.'],
                                copyright='© 2023 Raffaele T.')
        about.present()

    def on_preferences_action(self, widget, _):
        """Callback for the app.preferences action."""
        print('app.preferences action activated')

    def on_switch_role_action(self, widget, _):
        """Callback for the app.switch-role action."""
        print('app.switch-role action activated')

    def on_connect_manually_action(self, widget, _):
        pass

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
    dbus_device = DBusStreamer(1920, 1080)
    # DEBUG: call all (which to call should depend on role)
    net_device.mdns_start_discover()
    print(net_device.get_iface_ips())

    print("mirrorhall: Backend loaded.")
    # net_device.mdns_start_announce()
    app = MirrorhallApplication(net_device, dbus_device)
    return app.run(sys.argv)
