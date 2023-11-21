# mh_window.py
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
import gi, socket
gi.require_version('GstVideo', '1.0')
gi.require_version('Gst', '1.0')
gi.require_version('Gtk', '4.0')
from gi.repository import Adw, Gtk, GLib
from .mh_device_item import MhDeviceItem
from .libmh_network import MhNetworkDevice
from .libmh_dbus import DBusStreamer, GstWidget

@Gtk.Template(resource_path='/eu/nokun/MirrorHall/mh_window.ui')
class MirrorhallWindow(Adw.ApplicationWindow):
    __gtype_name__ = 'MirrorhallWindow'

    header_bar = Gtk.Template.Child()
    label = Gtk.Template.Child()
    spinner = Gtk.Template.Child()
    switch_role = Gtk.Template.Child()
    btn_fullscreen = Gtk.Template.Child()
    server_label = Gtk.Template.Child()
    server_ip_list = Gtk.Template.Child()
    client_view = Gtk.Template.Child()
    server_view = Gtk.Template.Child()
    outer_box = Gtk.Template.Child()
    main_view = Gtk.Template.Child()
    video_player = Gtk.Template.Child()
    listbox_devices = Gtk.Template.Child()
    mh_device_item = Gtk.Template.Child()
    toast_overlay = Gtk.Template.Child()
    
    toast = Adw.Toast(title="Click anywhere to exit fullscreen")

    def __init__(self, net_device: MhNetworkDevice, dbus_device: DBusStreamer, **kwargs):
        super().__init__(**kwargs)

        self.net_device = net_device
        self.dbus_device = dbus_device

        self.setup_callbacks()

    def setup_callbacks(self):
        self.switch_role.connect("clicked", self.switch_role_cb)
        self.btn_fullscreen.connect("clicked", self.btn_fullscreen_cb)
        gesture = Gtk.GestureClick()
        gesture.connect("pressed", self.video_fullscreen_cb)
        self.video_player.add_controller(gesture)
        self.set_device_list([])

        # TODO: this conflicts with the GLib loop in some way
        self._glib_update_device_list()
        GLib.timeout_add_seconds(3, self._glib_update_device_list)

    def _glib_update_device_list(self):
        print("updating device list: ", self.net_device.device_list.values())
        self.set_device_list( self.net_device.device_list.values() )

    # Bind GtkVideoPlayer to the pipeline - https://discourse.gnome.org/t/creating-gstreamer-sink-for-widget-in-gtk4-application/13220/5 ??
    def setup_video_player(self):
        player = GstWidget()
        #player.connect('clicked', self.btn_fullscreen_cb)
        while self.video_player.get_first_child():
            self.video_player.remove(self.video_player.get_first_child())
        self.video_player.append(player)

    def video_fullscreen_cb(self, widget, a, b, c):
        self.btn_fullscreen_cb(widget)

    def btn_fullscreen_cb(self, button):
        if self.is_fullscreen():
            self.server_label.set_visible(True)
            self.server_ip_list.set_visible(True)
            self.btn_fullscreen.set_visible(True)
            self.main_view.add_css_class("padded-view")
            self.unfullscreen()
            self.header_bar.set_visible(True)
        else:
            self.server_label.set_visible(False)
            self.server_ip_list.set_visible(False)
            self.btn_fullscreen.set_visible(False)
            self.main_view.remove_css_class("padded-view")
            self.fullscreen()
            self.header_bar.set_visible(False)
            
            if self.toast:
                self.toast.set_timeout(3)
                self.toast_overlay.add_toast(self.toast)
                self.toast = None





    def switch_role_cb(self, button):
        if self.main_view.get_visible_child_name() == "client_view":
            print("Switching role to server - start announcing mDNS")
            # TODO - calling asynchronously would be better for the UI
            self.setup_video_player()
            self.net_device.mdns_start_announce()
            self.net_device.mdns_stop_discover()
            self.net_device.http_start_server()
            self.dbus_device.stop_stream()
            self.server_ip_list.set_markup("Reachable as <b>{}</b> in your local network".format(self.net_device.get_iface_ip()))

            self.main_view.set_visible_child_name("server_view")
            self.switch_role.set_label("Exit the Mirror")
            # add fancy animation to outer box
            self.outer_box.add_css_class("psychedelic-bg")

            # self.net_device.sink_disconnect_all()
            # # TODO: remove devices from connected list
            # self.set_device_list(self.net_device.get_devices())

        else:
            print("Switching role to client - stop announcing mDNS")
            self.net_device.mdns_stop_announce()
            self.net_device.mdns_start_discover()
            self.net_device.http_stop_server()
            #self.dbus_device.stop_sink_mode()

            self.main_view.set_visible_child_name("client_view")
            self.switch_role.set_label("Turn Into a Mirror")

            self.outer_box.remove_css_class("psychedelic-bg")

        self.main_view.show()

    def set_device_list(self, devices):
        self.clear_device_list()
        # add new items
        if devices is None or len(devices) == 0:
            self.spinner.show()
            self.listbox_devices.hide()
        else:
            self.spinner.hide()
            self.listbox_devices.show()

        for device in devices:
            item = MhDeviceItem(device)
            item.set_spinning(False)
            item.set_active(False)
            item.connect("clicked", self.handle_toggle)
            self.listbox_devices.append(item)

    def add_device(self, device):
        name = device[0]
        ip = device[1]
        resolution = device[2]
        connection = device[3]
        icon = device[4]
        is_connected = device[5] == "true"
        is_loading = device[6] == "true"

        item = MhDeviceItem(device)
        #item.set_device_info_1("{} ({}), {}".format(ip, connection, resolution))
        item.set_spinning(is_loading)
        item.set_active(is_connected)
        self.listbox_devices.append(item)

    def remove_device(self, device):
        # TODO
        pass

    def clear_device_list(self):
        # remove all existing items
        while self.listbox_devices.get_first_child():
            self.listbox_devices.remove(self.listbox_devices.get_first_child())

    def handle_toggle(self, item):
        device = item.device
        print("Turned {} {}".format(device.name, "on" if item.get_active() else "off"))

        if item.get_active():
            self.net_device.sink_connect(device.name)
            try: 
                res = [int(x) for x in device.resolutions[0].split("x")]
            except:
                print("Error parsing resolution")
                res = [1280, 720]
            print("Connecting to host {} ({}:{})".format(device.hostname, device.ipaddr, device.port))
            self.dbus_device.start_stream(device.ipaddr, device.port, res[0], res[1])
        else:
            self.net_device.sink_disconnect(device.name)
            self.dbus_device.stop_stream()


