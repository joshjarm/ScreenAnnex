#!/usr/bin/python3
# DBus interface for Mutter screencast
# TODO: ! STUB ONLY, NEEDS IMPLEMENTATION !
# TODO: "import dbus" -> use GLib's dbus?

import sys
#TODO: do via glib? import dbus
from gi.repository import GLib
#from dbus.mainloop.glib import DBusGMainLoop

import gi
gi.require_version('Gst', '1.0')
from gi.repository import Gst


class DBusStreamer:
    SCREENCAST_IFACE = 'org.gnome.Mutter.ScreenCast'
    SCREENCAST_SESSION_IFACE = 'org.gnome.Mutter.ScreenCast.Session'
    SCREENCAST_STREAM_IFACE = 'org.gnome.Mutter.ScreenCast.Session'

    def __init__(self, width: int, height: int, host, port: int) -> None:
        self.width = width
        self.height = height
        self.host = host
        self.port = port

        Gst.init(None)

        #TODO DBusGMainLoop(set_as_default=True)
        self.loop = GLib.MainLoop()

        #TODO self.bus = dbus.SessionBus()

        #TODO self.screen_cast = self.bus.get_object(self.SCREENCAST_IFACE,
        #                            '/org/gnome/Mutter/ScreenCast')
        #TODO self.session_path = self.screen_cast.CreateSession([], dbus_interface=self.SCREENCAST_IFACE)
        #print("session path: %s"%session_path)
        #TODO self.session = self.bus.get_object(self.SCREENCAST_IFACE, self.session_path)

    def start_stream(self):

        stream_path = self.session.RecordVirtual(
            dbus.Dictionary({'is-platform': dbus.Boolean(True, variant_level=1),
                                'cursor-mode': dbus.UInt32(1, variant_level=1)}, signature='sv'),
            dbus_interface=self.SCREENCAST_SESSION_IFACE)
        format_element = "video/x-raw,max-framerate=60/1,width=%d,height=%d !"%(self.width, self.height)

        print("stream path: %s"%stream_path)
        stream = self.bus.get_object(self.SCREENCAST_IFACE, stream_path)

        pipeline = None

        def terminate():
            print("pipeline: " + str(self.pipeline))
            if pipeline is not None:
                print("draining pipeline")
                pipeline.send_event(Gst.Event.new_eos())
                pipeline.set_state(Gst.State.NULL)
            print("stopping")
            self.session.Stop(dbus_interface=self.SCREENCAST_SESSION_IFACE)
            self.loop.quit()

        def on_message(bus, message):
            type = message.type
            print("message pipeline: " + str(self.pipeline))
            if type == Gst.MessageType.EOS or type == Gst.MessageType.ERROR:
                terminate()

        def on_pipewire_stream_added(node_id):
            print("PipeWire stream initialized")
            self.pipeline = Gst.parse_launch('pipewiresrc path=%u ! %s videoconvert ! x264enc tune=zerolatency bitrate=5000 speed-preset=superfast ! rtph264pay ! udpsink host=%s port=%d'%(
                node_id, format_element, self.host, self.port))
            self.pipeline.set_state(Gst.State.PLAYING)
            self.pipeline.get_bus().connect('message', on_message)


        stream.connect_to_signal("PipeWireStreamAdded", on_pipewire_stream_added)

        self.session.Start(dbus_interface=self.SCREENCAST_SESSION_IFACE)

        print('\n========== ⚠️  Now streaming to %s:%d. To interrupt, close this script or press Ctrl+C. ⚠️  =========='%(self.host, self.port))

        try:
            self.loop.run()
        except KeyboardInterrupt:
            print("interrupted")
            terminate()

    def stop_stream(self):
        self.session.Stop(dbus_interface=self.SCREENCAST_SESSION_IFACE)
        self.loop.quit()
        print("stream stopped")

    # ! TODO below - all sink mode stuff !

    def start_sink_mode(self, port: int):
        self.pipeline = Gst.parse_launch('udpsrc port=%d caps=\"application/x-rtp, media=(string)video, clock-rate=(int)90000, encoding-name=(string)H264\" ! rtph264depay ! avdec_h264 ! videoconvert ! gtksink'%(port))
        self.pipeline.set_state(Gst.State.PLAYING)
        self.pipeline.get_bus().connect('message', self.on_message)
        print("sink mode started")

    def stop_sink_mode(self):
        self.pipeline.send_event(Gst.Event.new_eos())
        self.pipeline.set_state(Gst.State.NULL)
        print("sink mode stopped")

    def on_message(bus, message):
        type = message.type
        print("message received of type %s"%type)
        if type == Gst.MessageType.EOS or type == Gst.MessageType.ERROR:
            print("DEBUG: terminating pipeline")

    
