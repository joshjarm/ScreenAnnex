import gi
from gi.repository import Adw, Gtk, Gio, GObject

gi.require_version("Adw", "1")

@Gtk.Template(resource_path='/io/github/joshjarm/ScreenAnnex/mh_prefs_window.ui')
class MhPreferencesWindow(Adw.PreferencesWindow):
    __gtype_name__ = 'MhPreferencesWindow'

    pref_enable = Gtk.Template.Child()
    prefs_group_transmission = Gtk.Template.Child()
    prefs_group_playback = Gtk.Template.Child()
    prefs_group_playback_empty = Gtk.Template.Child()
    
    # Text entries
    pref_force_encode_pipeline = Gtk.Template.Child()
    pref_force_decode_pipeline = Gtk.Template.Child()

    # Number entries
    pref_sink_port = Gtk.Template.Child()
    pref_framerate = Gtk.Template.Child()

    # Switches
    pref_force_software_encode = Gtk.Template.Child()
    pref_force_software_decode = Gtk.Template.Child()
    pref_x264_zerolatency = Gtk.Template.Child()
    pref_bitrate = Gtk.Template.Child()
    pref_use_clappersink = Gtk.Template.Child()

    # Combo rows
    pref_x264_preset = Gtk.Template.Child()
    pref_desktop_type = Gtk.Template.Child()


    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.gsettings = Gio.Settings.new("io.github.joshjarm.ScreenAnnex")

        self.pref_entries = [
            ('force-encode-pipeline', self.pref_force_encode_pipeline),
            ('force-decode-pipeline', self.pref_force_decode_pipeline),
        ]
        self.pref_switches = [
            ('enable-advanced-preferences', self.pref_enable),
            ('force-encode-software', self.pref_force_software_encode),
            ('force-decode-software', self.pref_force_software_decode),
            ('x264-zerolatency', self.pref_x264_zerolatency),
            ('use-clappersink', self.pref_use_clappersink),
        ]

        self.pref_spins = [
            ('sink-port', self.pref_sink_port),
            ('framerate', self.pref_framerate),
            ('bitrate', self.pref_bitrate),
        ]

        self.pref_combos = [
            ('x264-preset', self.pref_x264_preset, ['faster', 'medium', 'fast', 'veryfast', 'superfast', 'ultrafast']),
            ('de-type', self.pref_desktop_type, ['auto', 'mutter', 'portal']),
        ]

        for key, widget in self.pref_entries:
            self.gsettings.bind(key, widget, 'text', Gio.SettingsBindFlags.DEFAULT)
        for key, widget in self.pref_switches:
            self.gsettings.bind(key, widget, 'active', Gio.SettingsBindFlags.DEFAULT)
        for key, widget in self.pref_spins:
            self.gsettings.bind(key, widget, 'value', Gio.SettingsBindFlags.DEFAULT)

        for key, combo, choices in self.pref_combos:
            combo.set_selected(choices.index(self.gsettings.get_string(key)))
            combo.connect('notify::selected', self._selection_changed, key, choices)

        for group in (self.prefs_group_transmission, self.prefs_group_playback):
            self.pref_enable.bind_property('active', group, 'visible', GObject.BindingFlags.SYNC_CREATE)
        self.pref_enable.bind_property('active', self.prefs_group_playback_empty, 'visible',
                                       GObject.BindingFlags.SYNC_CREATE | GObject.BindingFlags.INVERT_BOOLEAN)

    def _selection_changed(self, combo, prop, key, choices):
        self.gsettings.set_string(key, choices[combo.get_selected()])
