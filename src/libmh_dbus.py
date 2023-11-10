#!/usr/bin/python3
# DBus interface for Mutter screencast
# TODO: "import dbus" -> use GLib's dbus?

import gi
gi.require_version('Gst', '1.0')
from gi.repository import Gst, GLib, Gio, Gtk
#from dbus.mainloop.glib import DBusGMainLoop


class DBusStreamer:
    # Several outgoing streams can exist, we identify them as { id : pipeline }
    pipeline_stream = {}
    pipeline_sink = None
    session = None

    def __init__(self) -> None:

        Gst.init(None)
        Gst.init_check(None)
        GLib.threads_init()


    # Start stream
    # Return { id : pipeline }
    def start_stream(self, host, port, virtual_width, virtual_height):
        def drain_pipeline():
            print("pipeline: " + str(self.pipeline))
            if self.pipeline is not None:
                print("draining pipeline")
                self.pipeline.send_event(Gst.Event.new_eos())
                self.pipeline.set_state(Gst.State.NULL)


        def on_message(bus, message):
            type = message.type
            print("message pipeline: " + str(self.pipeline))
            if type == Gst.MessageType.EOS or type == Gst.MessageType.ERROR:
                drain_pipeline()
                print("stopping")
                self.stop_stream()

        def on_pipewire_stream_added(connection, sender_name, object_path, interface_name, signal_name, parameters, user_data):
            print("pipewire stream added", connection, format_element, host, port)
            # sender id -> sender_object.
            node_id = parameters[0]
            self.pipeline = Gst.parse_launch('pipewiresrc path=%u ! %s videoconvert ! x264enc tune=zerolatency bitrate=5000 speed-preset=superfast ! rtph264pay ! udpsink host=%s port=%d'%(
                node_id, format_element, host, port))
            self.pipeline.get_bus().connect('message', on_message)
            self.pipeline.set_state(Gst.State.PLAYING)

        self.screen_cast = Gio.DBusProxy.new_for_bus_sync(
            Gio.BusType.SESSION,
            Gio.DBusProxyFlags.NONE,
            None,
            "org.gnome.Mutter.ScreenCast",
            "/org/gnome/Mutter/ScreenCast",
            "org.gnome.Mutter.ScreenCast",
            None)
        # self.session_path = self.screen_cast.CreateSession([], dbus_interface=self.SCREENCAST_IFACE)
        self.session_path = self.screen_cast.call_sync(
            "CreateSession",
            GLib.Variant("(a{sv})",
            ({},)),
            Gio.DBusCallFlags.NONE,
            -1,
            None)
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
        format_element = "video/x-raw,max-framerate=60/1,width=%d,height=%d !"%(virtual_width, virtual_height)

        # stream = self.bus.get_object("org.gnome.Mutter.ScreenCast", stream_path)
        stream = Gio.DBusProxy.new_for_bus_sync(
            Gio.BusType.SESSION,
            Gio.DBusProxyFlags.NONE,
            None,
            "org.gnome.Mutter.ScreenCast",
            stream_path.get_data_as_bytes().get_data().decode("utf-8"),
            "org.gnome.Mutter.ScreenCast.Stream",
            None)

        self.pipeline_stream = None


        # TODO: why is this never triggered?
        # dbus-monitor detects it: 
        # signal time=.. sender=:1.25 -> destination=:1.19737 serial=30653 path=/org/gnome/Mutter/ScreenCast/Stream/u55; interface=org.gnome.Mutter.ScreenCast.Stream; member=PipeWireStreamAdded
        #stream.connect('g-signal', on_pipewire_stream_added) # probably g-signal here is inappropriate?
        # CONNECT TO SIGNAL ON GLOBAL SESSION BUS
        dbus_connection = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        dbus_connection.signal_subscribe(
            None,
            "org.gnome.Mutter.ScreenCast.Stream",
            "PipeWireStreamAdded",
            None,
            None,
            Gio.DBusSignalFlags.NONE,
            on_pipewire_stream_added,
            None)

        self.session.call_sync("Start", None, Gio.DBusCallFlags.NONE, -1, None)
        print('\n========== ⚠️  Now streaming to %s:%d. To interrupt, close this script or press Ctrl+C. ⚠️  =========='%(host, port))

    def stop_stream(self):
        try:
            self.session.Stop()
            print("stream: stopped")
        except:
            print("stream: can't stop (probably dead or never started)")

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
        gtksink = factory.make('clappersink')
        pipeline.add(self._bin)
        pipeline.add(gtksink)
        # Link the pipeline to the sink that will display the video.
        self._bin.link(gtksink)
        self.prepend(gtksink.props.widget)
        gtksink.props.widget.show()
        # Start the video
        pipeline.set_state(Gst.State.PLAYING)
