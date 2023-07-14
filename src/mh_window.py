'''
mod imp {

    impl ObjectImpl for MirrorhallWindow {
        fn constructed(&self) {
            self.parent_constructed();
            let obj = self.obj();
            obj.setup_callbacks();
            obj.clear_device_list();
        }
    }
    impl WidgetImpl for MirrorhallWindow {}
    impl WindowImpl for MirrorhallWindow {}
    impl ApplicationWindowImpl for MirrorhallWindow {}
    impl AdwApplicationWindowImpl for MirrorhallWindow {}
}

glib::wrapper! {
    pub struct MirrorhallWindow(ObjectSubclass<imp::MirrorhallWindow>)
        @extends gtk::Widget, gtk::Window, gtk::ApplicationWindow, adw::ApplicationWindow,        @implements gio::ActionGroup, gio::ActionMap;
}

impl MirrorhallWindow {
    // TODO - is this the right place for this? or should it be in the impl?
    pub fn setup_callbacks(&self) {
        let self_ = imp::MirrorhallWindow::from_obj(self);

        self_.switch_role.connect("clicked", glib::clone!(@weak self as window => move |_| {
            window.switch_role();

            // DEBUG lol
            //window.set_device_list(vec!["Mirror 1".into(), "Mirror 2".into(), "Mirror 3".into()]);

            let devices = vec![
                MhNetworkDeviceData {
                    name: "Librem 5".into(),
                    hostname: "gollum".into(),
                    ipaddr: "12.34.56.78".into(),
                    resolutions: vec!["720p".into()],
                    icon: "phone".into(),
                    supported_codecs: vec!["h264".into(), "vp8".into()],
                },
                MhNetworkDeviceData {
                    name: "Dell XPS 13".into(),
                    hostname: "aragorn".into(),
                    ipaddr: "23.232.23.23".into(),
                    resolutions: vec!["1080p".into(), "720p".into()],
                    icon: "computer".into(),
                    supported_codecs: vec!["h264".into(), "vp8".into()],
                },
                MhNetworkDeviceData {
                    name: "PineTab2".into(),
                    hostname: "pine".into(),
                    ipaddr: "".into(),
                    resolutions: vec!["720p".into()],
                    icon: "tablet".into(),
                    supported_codecs: vec!["h264".into(), "vp8".into()],
                },
            ];


            window.set_device_list(devices);

        }));
        self_.btn_fullscreen.connect("clicked", glib::clone!(@weak self as window => move |_| {
            let self_ = imp::MirrorhallWindow::from_obj(&window);
            let header_bar = self_.header_bar.clone();
            if window.is_fullscreen() {
                window.unfullscreen();
                header_bar.set_visible(true);
            } else {
                window.fullscreen();
                header_bar.set_visible(false);
            }
        }));

    }

    pub fn switch_role(&self) {
        let self_ = imp::MirrorhallWindow::from_obj(self);
        let switch_role = self_.switch_role.clone();
        let outer_box = self_.outer_box.clone();
        if self_.main_view.visible_child_name() == Some("client_view".into()) {
            println!("Switching role");
            self_.main_view.set_visible_child_name("server_view");
            switch_role.set_label("Exit the Mirror");
            // add fancy animation to outer box
            outer_box.add_css_class("psychedelic-bg");
        } else {
            self_.main_view.set_visible_child_name("client_view");
            switch_role.set_label("Turn Into a Mirror");

            outer_box.remove_css_class("psychedelic-bg");

        }
        self_.main_view.show(); // needed?
    }

    pub fn set_device_list(&self, devices: Vec<MhNetworkDeviceData>) {
        self.clear_device_list();
        let listbox = imp::MirrorhallWindow::from_obj(self).listbox_devices.clone();
        // add new items
        for device in devices {

            let item = MhDeviceItem::new();
            item.set_device_name(&device.name);
            item.set_device_icon(&device.icon);
            item.set_device_info(&format!("{}", device.resolutions[0])); // TODO: show ipaddr (as tooltip) + if wired or wireless?
            item.set_spinning(false);
            item.set_active(false);
            listbox.append(&item);
        }
    }
    pub fn add_device(&self, device: Vec<String>) {
        let listbox = imp::MirrorhallWindow::from_obj(self).listbox_devices.clone();
        let name = &device[0];
        let ip = &device[1];
        let resolution = &device[2];
        let connection = &device[3];
        let icon = &device[4];
        let is_connected: bool = device[5] == "true";
        let is_loading: bool = device[6] == "true";

        let item = MhDeviceItem::new();
        item.set_device_name(name);
        item.set_device_icon(icon);
        item.set_device_info(&format!("{} ({}), {}", ip, connection, resolution));
        item.set_spinning(is_loading);
        item.set_active(is_connected);
        listbox.append(&item);
    }
    pub fn remove_device(&self, device: MhNetworkDeviceData) {
        // TODO
    }
    pub fn clear_device_list(&self) {
        let listbox = imp::MirrorhallWindow::from_obj(self).listbox_devices.clone();
        // remove all existing items
        while let Some(child) = listbox.first_child() {
            // // don't remove the spinner
            // if !child.is::<MhDeviceItem>() {
            //     break;
            // }
            listbox.remove(&child);
        }
    }


    pub fn connect_manually(&self) {
        println!("Connecting manually");
        // pop up a dialog to enter the IP address of the server as modal on top of the window
        let self_ = imp::MirrorhallWindow::from_obj(self);

        let dialog = Dialog::new();
        dialog.set_default_response(gtk::ResponseType::Ok);
        dialog.set_title(Some("Teleport"));
        // use header bar instead of title bar
        let header_bar = gtk::HeaderBar::new();
        // hide the close button
        header_bar.set_show_title_buttons(false);
        //header_bar.set_title(Some("Connect to a Mirror"));

        let connect_button = gtk::Button::with_label("Connect");
        connect_button.add_css_class("suggested-action");
        connect_button.connect("clicked", glib::clone!(@weak dialog => move |_| {
            // TODO - connect to the server
            dialog.close();
        }));
        let cancel_button = gtk::Button::with_label("Cancel");
        cancel_button.connect("clicked", glib::clone!(@weak dialog => move |_| {
            dialog.close();
        }));

        header_bar.pack_start(&cancel_button);
        header_bar.pack_end(&connect_button);
        dialog.set_titlebar(Some(&header_bar));



        let content_area = dialog.content_area();
        let entry = gtk::Entry::new();
        entry.set_placeholder_text(Some("IP address of the mirror"));
        let container_box = gtk::Box::new(gtk::Orientation::Vertical, 0);
        container_box.append(&entry);
        content_area.append(&container_box);

        dialog.show();

    }

    // TODO
    // pub fn create_ui(&self, app: &gtk::Application) {

    //     let window = gtk::ApplicationWindow::new(app);
    //     window.set_default_size(640, 480);

    //     let vbox = gtk::Box::new(gtk::Orientation::Vertical, 0);
    //     let picture = gtk::Picture::new();
    //     let label = gtk::Label::new(Some("Position: 00:00:00"));

    //     let pipeline = gstreamer::Pipeline::new(None);

    //     let overlay = gstreamer::ElementFactory::make("clockoverlay")
    //         .property("font-desc", "Monospace 42")
    //         .build()
    //         .unwrap();

    //     let gtksink = gstreamer::ElementFactory::make("gtk4paintablesink")
    //         .build()
    //         .unwrap();

    //     let paintable = gtksink.property::<gdk::Paintable>("paintable");

    //     // TODO: future plans to provide a bin-like element that works with less setup
    //     let (src, sink) = if paintable
    //         .property::<Option<gdk::GLContext>>("gl-context")
    //         .is_some()
    //     {
    //         let src = gstreamer::ElementFactory::make("gltestsrc").build().unwrap();

    //         let sink = gstreamer::ElementFactory::make("glsinkbin")
    //             .property("sink", &gtksink)
    //             .build()
    //             .unwrap();
    //         (src, sink)
    //     } else {
    //         let src = gstreamer::ElementFactory::make("videotestsrc").build().unwrap();

    //         let sink = gstreamer::Bin::default();
    //         let convert = gstreamer::ElementFactory::make("videoconvert").build().unwrap();

    //         sink.add(&convert).unwrap();
    //         sink.add(&gtksink).unwrap();
    //         convert.link(&gtksink).unwrap();

    //         sink.add_pad(
    //             &gstreamer::GhostPad::with_target(Some("sink"), &convert.static_pad("sink").unwrap())
    //                 .unwrap(),
    //         )
    //         .unwrap();

    //         (src, sink.upcast())
    //     };

    //     pipeline.add_many(&[&src, &overlay, &sink]).unwrap();
    //     let caps = gstreamer_video::VideoCapsBuilder::new()
    //         .width(640)
    //         .height(480)
    //         .any_features()
    //         .build();

    //     src.link_filtered(&overlay, &caps).unwrap();
    //     overlay.link(&sink).unwrap();

    //     picture.set_paintable(Some(&paintable));
    //     vbox.append(&picture);
    //     vbox.append(&label);

    //     window.set_child(Some(&vbox));
    //     window.show();

    //     app.add_window(&window);

    //     let pipeline_weak = pipeline.downgrade();
    //     let timeout_id = glib::timeout_add_local(std::time::Duration::from_millis(500), move || {
    //         let pipeline = match pipeline_weak.upgrade() {
    //             Some(pipeline) => pipeline,
    //             None => return glib::Continue(true),
    //         };

    //         let position = pipeline.query_position::<gstreamer::ClockTime>();
    //         label.set_text(&format!("Position: {:.0}", position.display()));
    //         glib::Continue(true)
    //     });

    //     let bus = pipeline.bus().unwrap();

    //     pipeline
    //         .set_state(gstreamer::State::Playing)
    //         .expect("Unable to set the pipeline to the `Playing` state");

    //     let app_weak = app.downgrade();
    //     bus.add_watch_local(move |_, msg| {
    //         use gstreamer::MessageView;

    //         let app = match app_weak.upgrade() {
    //             Some(app) => app,
    //             None => return glib::Continue(false),
    //         };

    //         match msg.view() {
    //             MessageView::Eos(..) => app.quit(),
    //             MessageView::Error(err) => {
    //                 println!(
    //                     "Error from {:?}: {} ({:?})",
    //                     err.src().map(|s| s.path_string()),
    //                     err.error(),
    //                     err.debug()
    //                 );
    //                 app.quit();
    //             }
    //             _ => (),
    //         };

    //         glib::Continue(true)
    //     })
    //     .expect("Failed to add bus watch");

    //     let timeout_id = RefCell::new(Some(timeout_id));
    //     let pipeline = RefCell::new(Some(pipeline));
    //     app.connect_shutdown(move |_| {
    //         window.close();

    //         if let Some(pipeline) = pipeline.borrow_mut().take() {
    //             pipeline
    //                 .set_state(gstreamer::State::Null)
    //                 .expect("Unable to set the pipeline to the `Null` state");
    //             pipeline.bus().unwrap().remove_watch().unwrap();
    //         }

    //         if let Some(timeout_id) = timeout_id.borrow_mut().take() {
    //             timeout_id.remove();
    //         }
    //     });
    // }
}
'''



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

from gi.repository import Adw
from gi.repository import Gtk
from .mh_device_item import MhDeviceItem
from .libmh_network import MhNetworkDeviceData

@Gtk.Template(resource_path='/dev/cuni/MirrorHall/mh_window.ui')
class MirrorhallWindow(Adw.ApplicationWindow):
    __gtype_name__ = 'MirrorhallWindow'

    header_bar = Gtk.Template.Child()
    label = Gtk.Template.Child()
    spinner = Gtk.Template.Child()
    switch_role = Gtk.Template.Child()
    btn_fullscreen = Gtk.Template.Child()
    client_view = Gtk.Template.Child()
    server_view = Gtk.Template.Child()
    outer_box = Gtk.Template.Child()
    main_view = Gtk.Template.Child()
    video_player = Gtk.Template.Child()
    listbox_devices = Gtk.Template.Child()
    mh_device_item = Gtk.Template.Child()

    def __init__(self, net_device, **kwargs):
        super().__init__(**kwargs)

        self.net_device = net_device

        self.setup_callbacks()
        self.clear_device_list()

    def setup_callbacks(self):
        self.switch_role.connect("clicked", self.switch_role_cb)
        self.btn_fullscreen.connect("clicked", self.btn_fullscreen_cb)

        # DEBUG lol
        #self.set_device_list(["Mirror 1", "Mirror 2", "Mirror 3"])

        devices = [
            MhNetworkDeviceData(
                name="Librem 5",
                hostname="gollum",
                ipaddr="1.1.2.2",
                resolutions=["720p"],
                icon="phone",
                supported_codecs=["h264", "vp8"],
            ),
            MhNetworkDeviceData(
                name="Dell XPS 13",
                hostname="aragorn",
                ipaddr="233.233.233.1",
                resolutions=["1080p", "720p"],
                icon="computer",
                supported_codecs=["h264", "vp8"],
            ),
            MhNetworkDeviceData(
                name="PineTab2",
                hostname="pine",
                ipaddr="",
                resolutions=["720p"],
                icon="tablet",
                supported_codecs=["h264", "vp8"],
            ),
        ]


        self.set_device_list(devices)

    def btn_fullscreen_cb(self, button):
        if self.is_fullscreen():
            self.unfullscreen()
            self.header_bar.set_visible(True)
        else:
            self.fullscreen()
            self.header_bar.set_visible(False)

    def switch_role_cb(self, button):
        if self.main_view.get_visible_child_name() == "client_view":
            print("Switching role to server - start announcing mDNS")
            # TODO - call asynchroneously!! 
            self.net_device.mdns_start_announce()
            self.net_device.mdns_stop_discover()
            self.main_view.set_visible_child_name("server_view")
            self.switch_role.set_label("Exit the Mirror")
            # add fancy animation to outer box
            self.outer_box.add_css_class("psychedelic-bg")
        else:
            print("Switching role to client - stop announcing mDNS")
            self.net_device.mdns_stop_announce()
            self.net_device.mdns_start_discover()
            self.main_view.set_visible_child_name("client_view")
            self.switch_role.set_label("Turn Into a Mirror")

            self.outer_box.remove_css_class("psychedelic-bg")

        self.main_view.show()

    def set_device_list(self, devices):
        self.clear_device_list()
        # add new items
        if devices is None or len(devices) == 0:
            self.spinner.show()
        else:
            self.spinner.hide()

        for device in devices: 

            item = MhDeviceItem()
            item.set_device_name(device.name)
            item.set_device_icon(device.icon)
            item.set_device_info("{}".format(device.resolutions[0]))
            item.set_spinning(False)
            item.set_active(False)
            item.connect("clicked", lambda item: print("Turned {} {}".format(item._device_name, "on" if item.get_active() else "off")))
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
        item.set_device_info("{} ({}), {}".format(ip, connection, resolution))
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

    def connect_manually(self):
        print("Connecting manually")
        # pop up a dialog to enter the IP address of the server as modal on top of the window
        dialog = Gtk.Dialog()
        dialog.set_default_response(Gtk.ResponseType.OK)
        dialog.set_title("Teleport")
        # use header bar instead of title bar
        header_bar = Gtk.HeaderBar()
        # hide the close button
        header_bar.set_show_close_button(False)
        #header_bar.set_title("Connect to a Mirror")

        connect_button = Gtk.Button.new_with_label("Connect")
        connect_button.add_css_class("suggested-action")
        connect_button.connect("clicked", lambda button: dialog.close())
        cancel_button = Gtk.Button.new_with_label("Cancel")
        cancel_button.connect("clicked", lambda button: dialog.close())

        header_bar.pack_start(cancel_button)
        header_bar.pack_end(connect_button)
        dialog.set_titlebar(header_bar)



        content_area = dialog.get_content_area()
        entry = Gtk.Entry()
        entry.set_placeholder_text("IP address of the mirror")
        container_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        container_box.append(entry)
        content_area.append(container_box)

        dialog.show()
