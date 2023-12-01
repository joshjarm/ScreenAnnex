#!/usr/bin/python3
# DBus interface for Mutter screencast
# TODO: "import dbus" -> use GLib's dbus?

import gi
gi.require_version('Gst', '1.0')
from gi.repository import Gst, GLib, Gio, Gtk
#from dbus.mainloop.glib import DBusGMainLoop


class DBusStreamer:
    port_count = 6942 # increment from here
    # Several outgoing streams can exist, we identify them as { port : pipeline }
    pipelines = {}
    sessions = {}
    pipeline_sink = None
    # 6900 = base port (HTTP); 6901+: negotiated sink ports
    port_sink = 6901

    def __init__(self) -> None:

        Gst.init(None)
        Gst.init_check(None)
        GLib.threads_init()

    def get_pipeline(self, host, port):
        return self.sessions["%s:%d"%(host, port)]['pipeline'] if "%s:%d"%(host, port) in self.sessions else None

    def is_streaming(self, device):
        return self.get_pipeline(device.ipaddr, device.port) is not None #\
           #and self.get_pipeline(device.ipaddr, device.port).get_state(0)[1] == Gst.State.PLAYING

    def start_pipeline(self, host, port, node_id, format_element, bitrate):
        def on_message(bus, message):
            type = message.type
            print("message on pipeline " + str(self.get_pipeline(host, port)) + " received of type %s"%type)
            if type == Gst.MessageType.EOS or type == Gst.MessageType.ERROR:
                self.drain_pipeline(host, port)
                print("stopping")
                self.stop_stream()

        pipeline = Gst.parse_launch('pipewiresrc path=%u ! %s videoconvert ! clockoverlay ! queue ! x264enc tune=zerolatency bitrate=%d speed-preset=ultrafast ! queue ! rtph264pay pt=96 ! queue ! udpsink host=%s port=%d'%(
            node_id, format_element, bitrate, host, port))
        pipeline.get_bus().connect('message', on_message)
        pipeline.set_state(Gst.State.PLAYING)

        self.drain_pipeline(host, port)
        self.sessions["%s:%d"%(host, port)] = {
            'pipeline': pipeline,
        }


    def drain_pipeline(self, host, port):
        pipeline = self.get_pipeline(host, port)
        if pipeline is not None:
            print("draining pipeline")
            pipeline.send_event(Gst.Event.new_eos())
            pipeline.set_state(Gst.State.NULL)
        if "%s:%d"%(host, port) in self.sessions:
            del self.sessions["%s:%d"%(host, port)]

    # Start stream
    # Return { id : pipeline }
    def start_stream(self, device, virtual_width, virtual_height):
        host = device.ipaddr # TODO: add resolver for hostname instead?
        port = self.port_sink
        
        format_element = "video/x-raw,max-framerate=60/1,width=%d,height=%d !"%(virtual_width, virtual_height)
        def on_pipewire_stream_added(connection, sender_name, object_path, interface_name, signal_name, parameters, user_data):
            print("pipewire stream added", connection, format_element, host, self.port_sink)
            # sender id -> sender_object.
            bitrate = 5000 # TODO: tune ideally
            node_id = parameters[0]
            self.start_pipeline(host, port, node_id, format_element, bitrate)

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

        stream = Gio.DBusProxy.new_for_bus_sync(
            Gio.BusType.SESSION,
            Gio.DBusProxyFlags.NONE,
            None,
            "org.gnome.Mutter.ScreenCast",
            stream_path.get_data_as_bytes().get_data().decode("utf-8"),
            "org.gnome.Mutter.ScreenCast.Stream",
            None)

        self.drain_pipeline(host, port)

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
        print('\n========== ⚠️  Now streaming to %s:%d. ⚠️  =========='%(host, port))

    # TODO: adapt to many sinks
    def stop_stream(self, device):
        try:
            self.session.Stop()
            self.drain_pipeline(device.ipaddr, self.port_sink)
            print("stream: stopped")
        except:
            print("stream: can't stop (probably dead or never started)")

    def stop_all_streams(self):
        # TODO: call stop_stream
        for host in self.sessions:
            self.drain_pipeline(host, self.port_sink)
        self.sessions = {}

    def on_message(bus, message):
        type = message.type
        print("message received of type %s"%type)
        if type == Gst.MessageType.EOS or type == Gst.MessageType.ERROR:
            print("DEBUG: terminating pipeline")
    

# TODO: originally from here (https://riptutorial.com/gtk3/example/24777/embed-a-video-in-a-gtk-window-in-python3), fix and adapt
# TODO: remove and use gtk-widgets-rs's '
class GstWidget(Gtk.Box):
    def __init__(self):
        super(GstWidget, self).__init__()
        # Only setup the widget after the window is shown.
        self.connect('realize', self._on_realize)
        self.connect('destroy', self._on_destroy)

    def _on_realize(self, widget):
        port = 6901 # TODO!
        # TODO: vah264dec?
        self._bin = Gst.parse_bin_from_description('udpsrc port=%d caps=\"application/x-rtp, media=(string)video, clock-rate=(int)90000, payload=(int)96, encoding-name=(string)H264\" ! rtph264depay ! queue ! avdec_h264 ! queue'%(port), True)
        pipeline = Gst.Pipeline()
        # TODO: sync=false?
        gtksink = pipeline.get_factory().make('clappersink')
        pipeline.add(self._bin)
        pipeline.add(gtksink)
        # Link the pipeline to the sink that will display the video.
        self._bin.link(gtksink)
        self.prepend(gtksink.props.widget)
        gtksink.props.widget.show()
        # Start the video
        pipeline.get_bus().connect('message', self._on_message)
        pipeline.set_state(Gst.State.PLAYING)

    # Kill pipeline when widget is destroyed.
    def _on_destroy(self, widget):
        print("GstWidget: destroying widget")
        self._bin.set_state(Gst.State.NULL)
        self._bin = None

    def _on_message(self, bus, message):
        t = message.type
        print("GstWidget: message received of type %s"%t)
        if t == Gst.MessageType.EOS:
            self._bin.set_state(Gst.State.NULL)
            self._bin = None
        elif t == Gst.MessageType.ERROR:
            self._bin.set_state(Gst.State.NULL)
            err, debug = message.parse_error()
            print('Error: %s' % err, debug)
            self._bin = None
        return True

