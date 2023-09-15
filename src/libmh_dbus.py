#!/usr/bin/python3
# DBus interface for Mutter screencast
# TODO: ! STUB ONLY, NEEDS IMPLEMENTATION !
# TODO: "import dbus" -> use GLib's dbus?

#import dbus # ! TODO REPLACE and move all to gi.repository

import gi
gi.require_version('Gst', '1.0')
from gi.repository import Gst, GLib, Gio
#from dbus.mainloop.glib import DBusGMainLoop


class DBusStreamer:
    SCREENCAST_IFACE = 'org.gnome.Mutter.ScreenCast'
    SCREENCAST_SESSION_IFACE = 'org.gnome.Mutter.ScreenCast.Session'
    SCREENCAST_STREAM_IFACE = 'org.gnome.Mutter.ScreenCast.Session'

    # Several outgoing streams can exist, we identify them as { id : pipeline }
    pipeline_stream = {}
    pipeline_sink = None

    def __init__(self, width: int, height: int, host, port: int) -> None:
        self.width = width
        self.height = height
        self.host = host
        self.port = port

        Gst.init(None)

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

    # Start stream
    # Return { id : pipeline }
    def start_stream(self):

        # stream_path = self.session.RecordVirtual(
        #     dbus.Dictionary({'is-platform': dbus.Boolean(True, variant_level=1),
        #                         'cursor-mode': dbus.UInt32(1, variant_level=1)}, signature='sv'),
        #     dbus_interface=self.SCREENCAST_SESSION_IFACE)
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

        #?pipeline = None

        def terminate():
            print("pipeline: " + str(self.pipeline))
            if self.pipeline is not None:
                print("draining pipeline")
                self.pipeline.send_event(Gst.Event.new_eos())
                self.pipeline.set_state(Gst.State.NULL)
            print("stopping")
            self.session.Stop(dbus_interface=self.SCREENCAST_SESSION_IFACE)
            self.loop.quit()

        def on_message(bus, message):
            type = message.type
            print("message pipeline: " + str(self.pipeline))
            if type == Gst.MessageType.EOS or type == Gst.MessageType.ERROR:
                terminate()

        def on_signal(sender, sender_object, iface, signal, params):
            print("signal received: " + str(signal))
            node_id = params[0]
            if signal == "PipeWireStreamAdded":
                print("PipeWire stream initialized")
                self.pipeline = Gst.parse_launch('pipewiresrc path=%u ! %s videoconvert ! x264enc tune=zerolatency bitrate=5000 speed-preset=superfast ! rtph264pay ! udpsink host=%s port=%d'%(
                    node_id, format_element, self.host, self.port))
                self.pipeline.set_state(Gst.State.PLAYING)
                self.pipeline.get_bus().connect('message', on_message)


        # TODO: why is this never triggered?
        # ^--- need to reimplement this correctly -> stream.connect_to_signal("PipeWireStreamAdded", on_pipewire_stream_added)
        stream.connect("g-signal", on_signal) # ??
        self.session.Start(dbus_interface=self.SCREENCAST_SESSION_IFACE)

        print('\n========== ⚠️  Now streaming to %s:%d. To interrupt, close this script or press Ctrl+C. ⚠️  =========='%(self.host, self.port))

    def stop_stream(self):
        self.session.Stop(dbus_interface=self.SCREENCAST_SESSION_IFACE)
        self.loop.quit()
        print("stream stopped")

    # ! TODO below - all sink mode stuff !
    # TODO: use avdec_x264 instead of openh264dec?
    # TODO: how to use gtksink?
    def start_sink_mode(self, port: int):
        self.pipeline_sink = Gst.parse_launch('udpsrc port=%d caps=\"application/x-rtp, media=(string)video, clock-rate=(int)90000, encoding-name=(string)H264\" ! rtph264depay ! openh264dec ! videoconvert ! gtksink'%(port))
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

    
