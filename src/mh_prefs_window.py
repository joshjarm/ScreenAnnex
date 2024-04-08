import gi
from gi.repository import Adw, Gtk

gi.require_version("Adw", "1")

@Gtk.Template(resource_path='/eu/nokun/MirrorHall/mh_prefs_window.ui')
class MhPrefsWindow(Adw.PreferencesWindow):
    __gtype_name__ = 'MhPrefsWindow'

    def __init__(self, **kwargs):
        super().__init__(**kwargs)