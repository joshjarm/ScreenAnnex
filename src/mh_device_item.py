# impl MhDeviceItem {
#     pub fn set_device_name(&self, name: &str) {
#         let self_ = imp::MhDeviceItem::from_obj(self);
#         self_.device_name.set_text(name);
#     }
#     pub fn set_device_info(&self, info: &str) {
#         let self_ = imp::MhDeviceItem::from_obj(self);
#         self_.device_info.set_text(info);
#     }
#     pub fn set_device_icon(&self, icon: &str) {
#         let self_ = imp::MhDeviceItem::from_obj(self);
#         self_.device_icon.set_from_icon_name(Some(icon));
#     }
#     pub fn set_active(&self, active: bool) {
#         let self_ = imp::MhDeviceItem::from_obj(self);
#         //self_.checkbox.set_active(active);
#     }

#     pub fn set_spinning(&self, spinning: bool) {
#         let self_ = imp::MhDeviceItem::from_obj(self);
#         self_.spinner.set_visible(spinning);
#         //self_.checkbox.set_visible(!spinning);
#     }
# }



# mh_device_item.py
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

from gi.repository import Adw
from gi.repository import Gtk

@Gtk.Template(resource_path='/dev/cuni/MirrorHall/mh_device_item.ui')
class MhDeviceItem(Gtk.ToggleButton):
    __gtype_name__ = 'MhDeviceItem'

    device_name = Gtk.Template.Child()
    _device_name = None
    device_info = Gtk.Template.Child()
    _device_info = None
    device_icon = Gtk.Template.Child()
    _device_icon = None
    spinner = Gtk.Template.Child()

    def __init__(self, **kwargs):
        # add properties : device_name, device_role, device_info
        super().__init__(**kwargs)
        self.set_active(False)
        self.set_spinning(False)

    def set_spinning(self, spinning: bool):
        self.spinner.set_visible(spinning)
        #self.checkbox.set_visible(not spinning)

    def set_device_name(self, name: str):
        self.device_name.set_text(name)
        self._device_name = name

    def set_device_info(self, info: str):
        self.device_info.set_text(info)
        self._device_info = info

    def set_device_icon(self, icon: str):
        self.device_icon.set_from_icon_name(icon)
        self._device_icon = icon