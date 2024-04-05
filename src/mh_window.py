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
from .libbrokecast import MirrorNetworkService
from .libmirrormaker import MirrorDBusService
from .mh_player import GstMirrorWidget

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
    port_sink = None

    def __init__(self, net_service: MirrorNetworkService, dbus_service: MirrorDBusService, port_sink: int, **kwargs):
        super().__init__(**kwargs)

        self.net_service = net_service
        self.dbus_service = dbus_service
        self.res_limit = 1080
        self.port_sink = port_sink

        self.setup_callbacks()
        self._glib_update_device_list()
        GLib.timeout_add_seconds(1, self._glib_update_device_list)

    def setup_callbacks(self):
        self.switch_role.connect("clicked", self.switch_role_cb)
        self.btn_fullscreen.connect("clicked", self.btn_fullscreen_cb)
        gesture = Gtk.GestureClick()
        gesture.connect("pressed", self.video_fullscreen_cb)
        self.video_player.add_controller(gesture)
        self.set_device_list([])

    def _glib_update_device_list(self):
        self.set_device_list(self.net_service.device_list.values())
        return True # required to start again

    # Bind GtkVideoPlayer to the pipeline - https://discourse.gnome.org/t/creating-gstreamer-sink-for-widget-in-gtk4-application/13220/5 ??
    def setup_video_player(self):
        player = GstMirrorWidget(self.port_sink)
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
            self.net_service.mdns_start_announce()
            self.net_service.mdns_stop_discover()
            self.dbus_service.stop_all_streams()
            self.server_ip_list.set_markup("Reachable as <b>{}</b> on port <b>{}</b>".format(self.net_service.get_iface_ip(), self.port_sink))

            self.main_view.set_visible_child_name("server_view")
            self.switch_role.set_label("Exit the Mirror")
            # add fancy animation to outer box
            self.outer_box.add_css_class("psychedelic-bg")

            # # TODO: remove devices from connected list
            # self.set_device_list(self.net_service.get_devices())

        else:
            print("Switching role to client - stop announcing mDNS")
            self.net_service.mdns_stop_announce()
            self.net_service.mdns_start_discover()

            self.main_view.set_visible_child_name("client_view")
            self.switch_role.set_label("Turn Into a Mirror")

            self.outer_box.remove_css_class("psychedelic-bg")

        self.main_view.show()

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
            # TODO: item.set_spinning(True) if connecting
            item.set_active(self.dbus_service.is_streaming(device))
            item.connect("clicked", self.handle_toggle)
            self.listbox_devices.append(item)

    def clear_device_list(self):
        # remove all existing items
        while self.listbox_devices.get_first_child():
            self.listbox_devices.remove(self.listbox_devices.get_first_child())

    def handle_toggle(self, item):
        device = item.device
        print("Turned {} {}".format(device.name, "on" if item.get_active() else "off"))

        if item.get_active():
            try: 
                for res_current in device.resolutions:
                    res = [int(x) for x in res_current.split("x")]
                    if res[0] <= self.res_limit or res[1] <= self.res_limit:
                        break
                    # will pick the lowest above otherwise
            except:
                print("Error parsing resolution")
                res = [1280, 720]
            print("Connecting to host {} ({}:{})".format(device.hostname, device.ipaddr, device.port))
            self.dbus_service.start_stream(device, res[0], res[1])
        else:
            self.dbus_service.stop_stream(device.ipaddr, device.port)
