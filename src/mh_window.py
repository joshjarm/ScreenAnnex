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
import gi
gi.require_version('GstVideo', '1.0')
gi.require_version('Gst', '1.0')
gi.require_version('Gtk', '4.0')
from gi.repository import Adw, Gtk, Gst, GstVideo
from .mh_device_item import MhDeviceItem
from .libmh_network import MhNetworkDevice, MhNetworkDeviceData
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

        # DEBUG lol
        # devices = [
        #     MhNetworkDeviceData(
        #         name="Librem 5",
        #         hostname="gollum-aQN1._mirrorhall._tcp.local",
        #         ipaddr="1.1.2.2",
        #         resolutions=["720p"],
        #         icon="phone",
        #         supported_codecs=["h264", "vp8"],
        #     ),
        #     MhNetworkDeviceData(
        #         name="Dell XPS 13",
        #         hostname="aragorn-t3St._mirrorhall._tcp.local",
        #         ipaddr="233.233.233.1",
        #         resolutions=["1080p", "720p"],
        #         icon="computer",
        #         supported_codecs=["h264", "vp8"],
        #     ),
        #     MhNetworkDeviceData(
        #         name="PineTab2",
        #         hostname="pine-dEM0._mirrorhall._tcp.local",
        #         ipaddr="",
        #         resolutions=["720p"],
        #         icon="tablet",
        #         supported_codecs=["h264", "vp8"],
        #     ),
        # ]
        # self.set_device_list(devices)
        self.set_device_list([])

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

            item = MhDeviceItem()
            item.set_device_name(device.name)
            item.set_device_icon(device.icon)
            item.set_device_info_1("{}".format(device.resolutions[0]))
            #item.set_device_info_2("{}:{}".format(device.hostname, device.sink_port))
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

        item = MhDeviceItem()
        item.set_device_name(name)
        item.set_device_icon(icon)
        item.set_device_info_1("{} ({}), {}".format(ip, connection, resolution))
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
        print("Turned {} {}".format(item._device_name, "on" if item.get_active() else "off"))

        name = item._device_name
        if item.get_active():
            self.net_device.sink_connect(name)
            self.dbus_device.start_stream("127.0.0.1", 480, 800)
        else:
            self.net_device.sink_disconnect(name)
            self.dbus_device.stop_stream()


