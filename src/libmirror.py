'''
Interfaces with Mutter via D-Bus to create and capture virtual displays
'''

import gi
gi.require_version('Gst', '1.0')
from gi.repository import Gst, GLib, Gio


class MirrorService:
    # Several outgoing streams can exist at the same time. 
    # We identify each as { 'host:port' : { pipeline, session } }
    sessions = {}
    gsettings = Gio.Settings.new("eu.nokun.MirrorHall")

    def __init__(self) -> None:
        Gst.init(None)
        GLib.threads_init()

    # Starts streaming on a pipeline
    def start_pipeline(self, host, port, node_id, format_element, bitrate):
        def on_message(bus, message):
            type = message.type
            if type == Gst.MessageType.EOS or type == Gst.MessageType.ERROR:
                #self.stop_stream(host, port)
                print("libmirror: stream on %s:%s has been terminated."%(host, port))
                self.stop_stream(host, port)

        pipeline = self.create_sink_pipeline(node_id, format_element, host, port)
        pipeline.get_bus().connect('message', on_message)
        pipeline.set_state(Gst.State.PLAYING)

        #if self.get_session(host, port)[0]:
        #    self.stop_stream(host, port)
        self.push_session(host, port)
        self.sessions["%s:%d"%(host, port)]['pipeline'] = pipeline

    # Starts a stream on the given device
    def start_stream(self, device, virtual_width, virtual_height, dry = False):
        def _on_pipewire_stream_added(connection, sender_name, object_path, interface_name, signal_name, parameters, user_data):
            # sender id -> sender_object.
            bitrate = 6500 # TODO: stop hardcoding
            node_id = parameters[0]
            if not dry:
                format_element = "video/x-raw,max-framerate=%d/1,width=%d,height=%d !"%(framerate, virtual_width, virtual_height)
                self.start_pipeline(host, port, node_id, format_element, bitrate)
            else:
                print("PipeWire stream added with node ID %s" % node_id)

        if not device and dry:
            host = "dummy"
            port = 0
        elif not device and not dry:
            raise Exception('No valid device has been provided')
        else:
            host = device.ipaddr # TODO: add resolver for hostname instead?
            port = device.port
        
        if self.get_session(host, port)[0]:
            self.stop_stream(host, port)

        framerate = self.gsettings.get_int("framerate")
        if not framerate:
            framerate = 30


        screen_cast = Gio.DBusProxy.new_for_bus_sync(
            Gio.BusType.SESSION,
            Gio.DBusProxyFlags.NONE,
            None,
            "org.gnome.Mutter.ScreenCast",
            "/org/gnome/Mutter/ScreenCast",
            "org.gnome.Mutter.ScreenCast",
            None)

        session_path = screen_cast.call_sync(
            "CreateSession",
            GLib.Variant("(a{sv})",
            ({},)),
            Gio.DBusCallFlags.NONE,
            -1,
            None)
        print("Screencast session path: %s"%(session_path.get_data_as_bytes().get_data().decode("utf-8")))
        (session, stream_path) = self.start_session(host, port, session_path)

        stream = Gio.DBusProxy.new_for_bus_sync(
            Gio.BusType.SESSION,
            Gio.DBusProxyFlags.NONE,
            None,
            "org.gnome.Mutter.ScreenCast",
            stream_path.get_data_as_bytes().get_data().decode("utf-8"),
            "org.gnome.Mutter.ScreenCast.Stream",
            None)


        dbus_connection = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        dbus_connection.signal_subscribe(
            None,
            "org.gnome.Mutter.ScreenCast.Stream",
            "PipeWireStreamAdded",
            None,
            None,
            Gio.DBusSignalFlags.NONE,
            _on_pipewire_stream_added,
            None)

        session.call_sync("Start", None, Gio.DBusCallFlags.NONE, -1, None)

    # Terminates the stream
    def stop_stream(self, host, port):
        (session, pipeline) = self.get_session(host, port)
        if pipeline is not None:
            print("libmirror: draining pipeline on %s:%s"%(host, port))
            pipeline.send_event(Gst.Event.new_eos())
            pipeline.set_state(Gst.State.NULL)

        if session:
            session.call_sync("Stop", None, Gio.DBusCallFlags.NONE, -1, None)
            print("stream: stopped session %s"%session)
        #self.sessions["%s:%d"%(host, port)]['session'] = session
        self.delete_session(host, port)

    # Starts a screen casting session on Mutter
    def start_session(self, host, port, session_path):
        # TODO: terminate existing before starting new!
        if self.get_session(host, port):
            self.stop_stream(host, port)

        self.push_session(host, port)

        session = Gio.DBusProxy.new_for_bus_sync(
            Gio.BusType.SESSION,
            Gio.DBusProxyFlags.NONE,
            None,
            "org.gnome.Mutter.ScreenCast",
            session_path.get_data_as_bytes().get_data().decode("utf-8"),
            "org.gnome.Mutter.ScreenCast.Session",
            None)

        stream_path = session.call_sync("RecordVirtual",
            GLib.Variant("(a{sv})", ({"is-platform": GLib.Variant("b", True), "cursor-mode": GLib.Variant("u", 1)},)),
            Gio.DBusCallFlags.NONE, -1, None)
        print("Screencast stream path: %s"%stream_path.get_data_as_bytes().get_data().decode("utf-8"))

        self.sessions["%s:%d"%(host, port)]['session'] = session

        return (session, stream_path)

    # Terminates all open streams
    def stop_all_streams(self):
        for addr in list(self.sessions.keys()):
            try:
                self.stop_stream(addr.split(':')[0], int(addr.split(':')[1]))
            except:
                pass

    # TODO move
    def create_sink_pipeline(self, node_id, format_element, host, port):
        # TODO: make this make sense
        bitrate = self.gsettings.get_int('bitrate')
        x264_preset = self.gsettings.get_string('x264-preset')
        x264_tune = 'tune=zerolatency' if self.gsettings.get_boolean('x264-zerolatency') else ''
        # should be sorted by preference
        encoders = [
            ["x264enc", "%s bitrate=%d speed-preset=%s"%(x264_tune, bitrate,x264_preset)],
            ["vaapih264enc", "bitrate=%d"%bitrate],
            ["vah264enc", "bitrate=%d"%bitrate],
            ["avenc_h264_omx","bitrate=%d"%bitrate],
            ["avenc_h264_v4l2m2m",""],
            ["v4l2h264enc",""],
            ["avenc_h264_vaapi",""],            
            ["avdec_h264","bitrate=%d"%bitrate],
            ["openh264enc",""]
        ]

        if self.gsettings.get_string("force-encode-pipeline") != "":
            print("Forcing pipeline: %s"%self.gsettings.get_string("force-encode-pipeline"))
            return Gst.parse_launch(self.gsettings.get_string("force-encode-pipeline"))

        if self.gsettings.get_boolean("force-encode-software"):
            print("Forcing software encoder")
            encoders = [
                # libav?
                ["openh264enc",""]
            ]

        for (encoder, options) in encoders:
            try:
                if Gst.ElementFactory.find(encoder) is None:
                    raise Exception("Encoder not found")

                pipeline_desc = 'pipewiresrc path=%u ! %s videoconvert ! queue ! %s %s ! video/x-h264, stream-format=byte-stream ! queue ! rtph264pay ! udpsink host=%s port=%d'%(
                node_id, format_element, encoder, options, host, port)
                l = Gst.parse_launch(pipeline_desc)
                if l:
                    print("Best encoder: %s %s"%(encoder, options))
                    #print("Using pipeline: %s"%pipeline_desc)
                    return l
            except Exception:
                continue

        raise Exception("No suitable encoder found")

    # Adds a new session to the list
    # TODO: replacement logic?
    def push_session(self, host, port):
        if "%s:%d"%(host, port) not in self.sessions:
            self.sessions["%s:%d"%(host, port)] = {}

    # Fetches an existing session identifier, or None if it is not found 
    def get_session(self, host, port):
        d = self.sessions["%s:%d"%(host, port)] if "%s:%d"%(host, port) in self.sessions else {}
        return ( d['session'] if 'session' in d else None, d['pipeline'] if 'pipeline' in d else None)
    
    # Removes a session from the list
    def delete_session(self, host, port):
        if "%s:%d"%(host, port) in self.sessions:
            del self.sessions["%s:%d"%(host, port)]

    # Checks the state of an open stream
    def is_streaming(self, device):
        return self.get_session(device.ipaddr, device.port)[1] is not None #\
           #and self.get_session(device.ipaddr, device.port)[1].get_state(0)[1] == Gst.State.PLAYING

