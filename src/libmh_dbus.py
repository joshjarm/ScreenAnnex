#!/usr/bin/python3
# DBus interface for Mutter screencast
# TODO: ! STUB ONLY, NEEDS IMPLEMENTATION !
# TODO: "import dbus" -> use GLib's dbus?

#import dbus # ! TODO REPLACE and move all to gi.repository

import gi
gi.require_version('Gst', '1.0')
from gi.repository import Gst, GLib, Gio, Gtk
#from dbus.mainloop.glib import DBusGMainLoop


class DBusStreamer:
    # Several outgoing streams can exist, we identify them as { id : pipeline }
    pipeline_stream = {}
    pipeline_sink = None
    session = None

    def __init__(self, width: int, height: int) -> None:
        self.width = width
        self.height = height

        Gst.init(None)
        Gst.init_check(None)


    # Start stream
    # Return { id : pipeline }
    def start_stream(self, host, port):
        #DBusGMainLoop(set_as_default=True) -> TODO: what to replace with?

        # self.screen_cast = self.bus.get_object(self.SCREENCAST_IFACE,
        #                             '/org/gnome/Mutter/ScreenCast')
        self.screen_cast = Gio.DBusProxy.new_for_bus_sync(
            Gio.BusType.SESSION,
            Gio.DBusProxyFlags.NONE,
            None,
            "org.gnome.Mutter.ScreenCast",
            "/org/gnome/Mutter/ScreenCast",
            "org.gnome.Mutter.ScreenCast",
            None)
        # self.session_path = self.screen_cast.CreateSession([], dbus_interface=self.SCREENCAST_IFACE)
        args = GLib.Variant("(a{sv})", ({},))
        self.session_path = self.screen_cast.call_sync("CreateSession", args, Gio.DBusCallFlags.NONE, -1, None)
        print("session path: %s"%self.session_path.get_data_as_bytes().get_data().decode("utf-8"))
        # self.session = self.bus.get_object(self.SCREENCAST_IFACE, self.session_path)
        self.session = Gio.DBusProxy.new_for_bus_sync(
            Gio.BusType.SESSION,
            Gio.DBusProxyFlags.NONE,
            None,
            "org.gnome.Mutter.ScreenCast",
            self.session_path.get_data_as_bytes().get_data().decode("utf-8"),
            "org.gnome.Mutter.ScreenCast.Session",
            None)

        stream_path = self.session.call_sync("RecordVirtual",
            GLib.Variant("(a{sv})", ({"is-platform": GLib.Variant("b", True), "cursor-mode": GLib.Variant("u", 1)},)),
            Gio.DBusCallFlags.NONE, -1, None)
        print("stream path: %s"%stream_path.get_data_as_bytes().get_data().decode("utf-8"))
        format_element = "video/x-raw,max-framerate=60/1,width=%d,height=%d !"%(self.width, self.height)

        # stream = self.bus.get_object("org.gnome.Mutter.ScreenCast", stream_path)
        stream = Gio.DBusProxy.new_for_bus_sync(
            Gio.BusType.SESSION,
            Gio.DBusProxyFlags.NONE,
            None,
            "org.gnome.Mutter.ScreenCast",
            stream_path.get_data_as_bytes().get_data().decode("utf-8"),
            "org.gnome.Mutter.ScreenCast.Session",
            None)

        def terminate():
            print("pipeline: " + str(self.pipeline))
            if self.pipeline is not None:
                print("draining pipeline")
                self.pipeline.send_event(Gst.Event.new_eos())
                self.pipeline.set_state(Gst.State.NULL)
            print("stopping")
            self.stop_stream()

        def on_message(bus, message):
            type = message.type
            print("message pipeline: " + str(self.pipeline))
            if type == Gst.MessageType.EOS or type == Gst.MessageType.ERROR:
                terminate()

        def on_pipewire_stream_added(sender, sender_object, iface, signal, params):
            print("pipewire stream added")
            self.pipeline = Gst.parse_launch('pipewiresrc path=%u ! %s videoconvert ! x264enc tune=zerolatency bitrate=5000 speed-preset=superfast ! rtph264pay ! udpsink host=%s port=%d'%(
                node_id, format_element, host, port))
            self.pipeline.set_state(Gst.State.PLAYING)
            self.pipeline.get_bus().connect('message', on_message)


        # TODO: why is this never triggered?
        # ^---  need to reimplement this correctly -> stream.connect_to_signal("PipeWireStreamAdded", on_pipewire_stream_added)
        stream.connect("g-signal", on_pipewire_stream_added) # ??
        self.session.call_sync("Start", None, Gio.DBusCallFlags.NONE, -1, None)

        print('\n========== ⚠️  Now streaming to %s:%d. To interrupt, close this script or press Ctrl+C. ⚠️  =========='%(host, port))

    def stop_stream(self):
        try:
            self.session.Stop()
            print("stream stopped")
        except:
            print("can't stop session (probably dead or never started)")

    # ! TODO below - all sink mode stuff !
    # TODO: use avdec_x264 instead of openh264dec?
    # TODO: how to use gtksink?
    def start_sink_mode(self, port: int):
        self.pipeline_sink = Gst.parse_launch('udpsrc port=%d caps=\"application/x-rtp, media=(string)video, clock-rate=(int)90000, encoding-name=(string)H264\" ! rtph264depay ! openh264dec ! videoconvert ! udpsink sync=false'%(port))
        self.pipeline_sink.set_state(Gst.State.PLAYING)
        self.pipeline_sink.get_bus().connect('message', self.on_message)
        print("sink mode started")

    def stop_sink_mode(self):
        self.pipeline_sink.send_event(Gst.Event.new_eos())
        self.pipeline_sink.set_state(Gst.State.NULL)
        print("sink mode stopped")

    def on_message(bus, message):
        type = message.type
        print("message received of type %s"%type)
        if type == Gst.MessageType.EOS or type == Gst.MessageType.ERROR:
            print("DEBUG: terminating pipeline")

    

# TODO: originally from here (https://riptutorial.com/gtk3/example/24777/embed-a-video-in-a-gtk-window-in-python3), fix and adapt
# TODO: remove and use gtk-widgets-rs's '
class GstWidget(Gtk.Box):
    def __init__(self, pipeline):
        super(GstWidget, self).__init__()
        # Only setup the widget after the window is shown.
        self.connect('realize', self._on_realize)

        # Parse a gstreamer pipeline and create it.
        self._bin = Gst.parse_bin_from_description(pipeline, True)

    def _on_realize(self, widget):
        pipeline = Gst.Pipeline()
        factory = pipeline.get_factory()
        gtksink = factory.make('gtksink')
        pipeline.add(self._bin)
        pipeline.add(gtksink)
        # Link the pipeline to the sink that will display the video.
        self._bin.link(gtksink)
        self.prepend(gtksink.props.widget)
        gtksink.props.widget.show()
        # Start the video
        pipeline.set_state(Gst.State.PLAYING)
