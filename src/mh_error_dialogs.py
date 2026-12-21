'''
A bunch of error dialogs for different components in the app
'''

import gi, sys
from gi.repository import Gio, Adw, Gtk

class MhErrorDialogs:
    mutter_warning = """
<span size="large" weight="800">⚠️ Disclaimer</span>

Mirror Hall uses a GNOME API which is still experimental, and has been found to crash some versions of GNOME including the latest 47.x.

This is <a href="https://gitlab.gnome.org/GNOME/mutter/-/merge_requests/4148">an upstream bug</a>, and we do not recommend using Mirror Hall in production contexts until a fix is found.

This bug appeared later than GNOME 46, when this app was initially released. Apologies for the inconvenience.
"""

    gsettings = Gio.Settings.new("eu.nokun.MirrorHall")

    def __init__(self, parent_window):
        self.parent_window = parent_window

    def stream_error(self, error):
        dialog = Adw.MessageDialog.new(self.parent_window, "Cannot start stream", str(error))
        dialog.add_response("close", "Close")
        dialog.present()

    def pipeline_error(self, error):
        self.stream_error(error)

    # Warn Mutter users about Mirror Hall crashing GNOME 47.x
    def mutter_47_warning(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        box.set_vexpand(True)
        box.add_css_class("p-20")
        label = Gtk.Label()
        label.set_markup(self.mutter_warning)
        label.set_wrap(True)
        box.append(label)
        button = Gtk.Button.new()
        button.set_label('I understand the risks')
        button.connect('clicked', lambda w: dialog.close())
        button.add_css_class('destructive-action')
        box.append(button)

        dialog = Adw.Dialog()
        dialog.set_child(box)
        dialog.present(self.parent_window)
        dialog.show()
