from gi.repository import Gtk


class MhTeleportDialog(Gtk.Dialog):

    def __init__(self, parent_window, on_connect):
        self.host_entry = Gtk.Entry()
        self.port_entry = Gtk.Entry()
        self.parent_window = parent_window
        super().__init__(title="Connect Manually", transient_for=parent_window)
        self.set_modal(True)
        self.set_resizable(False)
        header_bar = Gtk.HeaderBar()
        header_bar.set_show_title_buttons(False)


        content_area = self.get_content_area()
        container_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=20)
        container_box.set_margin_top(20)
        container_box.set_margin_bottom(20)
        container_box.set_margin_start(20)
        container_box.set_margin_end(20)
        label = Gtk.Label.new("Unencrypted video over UDP. Use a trusted LAN.")
        container_box.append(label)
        self.host_entry.set_placeholder_text("IP address")
        self.host_entry.set_hexpand(True)
        self.port_entry.set_placeholder_text("port")
        self.port_entry.set_input_purpose(Gtk.InputPurpose.NUMBER)
        self.port_entry.set_hexpand(False)
        self.port_entry.set_max_width_chars(5)
        entry_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        entry_box.add_css_class("linked")
        entry_box.append(self.host_entry)
        entry_box.append(self.port_entry)
        container_box.append(entry_box)
        container_box.append(Gtk.Label(label="Enter the resolution and refresh shown on the receiver."))
        self.resolution = Gtk.Entry(placeholder_text="1920x1080", hexpand=True)
        self.refresh = Gtk.Entry(placeholder_text="Hz (optional)", width_chars=12)
        self.refresh.set_input_purpose(Gtk.InputPurpose.NUMBER)
        mode = Gtk.Box(spacing=8)
        mode.append(self.resolution)
        mode.append(self.refresh)
        container_box.append(mode)
        content_area.append(container_box)


        self.connect_button = Gtk.Button.new_with_label("Connect")
        self.connect_button.add_css_class("suggested-action")
        cancel_button = Gtk.Button.new_with_label("Cancel")
        self.connect_button.connect("clicked", on_connect)
        cancel_button.connect("clicked", lambda button: self.close())
        header_bar.pack_start(cancel_button)
        header_bar.pack_end(self.connect_button)

        self.set_titlebar(header_bar)
