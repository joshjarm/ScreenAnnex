#!/usr/bin/python3
# Warning: This is an experimental, demo script! Don't rely on it for anything
# Credit for base script: https://gitlab.gnome.org/GNOME/mutter/-/merge_requests/1698#note_1023511

import sys
import dbus
from gi.repository import GLib
from dbus.mainloop.glib import DBusGMainLoop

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

        DBusGMainLoop(set_as_default=True)
        self.loop = GLib.MainLoop()

        self.bus = dbus.SessionBus()

        self.screen_cast = self.bus.get_object(self.SCREENCAST_IFACE,
                                    '/org/gnome/Mutter/ScreenCast')
        self.session_path = self.screen_cast.CreateSession([], dbus_interface=self.SCREENCAST_IFACE)
        #print("session path: %s"%session_path)
        self.session = self.bus.get_object(self.SCREENCAST_IFACE, self.session_path)


        # to receive:
        print("========== To receive on host %s: ========== \n"%(host))
        print("$ DISPLAY=:%d gst-launch-1.0 udpsrc port=%d caps=\"application/x-rtp, media=(string)video, clock-rate=(int)90000, encoding-name=(string)H264\" ! rtph264depay ! avdec_h264 ! videoconvert ! autovideosink sync=false\n"%(0, port))
        input("========== First, start the above command on the receiver's side. Then press Enter to launch the stream from this host... ========== ")

        print("\nTip: To launch more virtual screens, you can run other instances of this script")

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
    
