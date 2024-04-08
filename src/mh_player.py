'''
GStreamer video sink widget
'''
# TODO: add visual cue on hover
# TODO separate widget (GstPipelineViewer(pipeline)) from pipeline and negotiation logic!

from gi.repository import Gst, Gtk
import gi
gi.require_version('Gst', '1.0')


class GstMirrorWidget(Gtk.Box):
    def __init__(self, port_sink, use_clapper=False):
        super(GstMirrorWidget, self).__init__()
        self.connect('realize', self._on_realize)
        self.connect('destroy', self._on_destroy)
        self.port_sink = port_sink
        self.use_clapper = use_clapper

    def _on_realize(self, _):
        def _on_message(bus, message):
            print("GstMirrorWidget: message received: %s (type %s)" %
                  (message, message.type))
            if message.type == Gst.MessageType.EOS:
                self._bin.set_state(Gst.State.NULL)
                self._bin = None
            elif message.type == Gst.MessageType.ERROR:
                self._bin.set_state(Gst.State.NULL)
                err, debug = message.parse_error()
                print('Error: %s' % err, debug)
                self._bin = None
            return True

        self._bin = self.make_pipeline(self.port_sink)
        # self._bin = Gst.parse_bin_from_description('rtspsrc location="rtsp://localhost:8554/live" latency=0 buffer-mode=auto ! parsebin ! queue ! decodebin ', True)
        pipeline = Gst.Pipeline()
        pipeline.get_bus().connect('message', _on_message)
        gtksink = pipeline.get_factory().make(self._find_sink(), "sink")
        pipeline.add(self._bin)
        pipeline.add(gtksink)
        # Link the pipeline to the sink that will display the video.
        self._bin.link(gtksink)

        if self.use_clapper:
            widget = gtksink.props.widget
            gtksink.props.widget.show()
        else:
            paintable = gtksink.props.paintable
            widget = Gtk.Picture.new_for_paintable(paintable)
            widget.set_size_request(300, 250)
            widget.set_hexpand(True)
            widget.set_vexpand(True)

        widget.add_css_class("mirror-widget")
        # connect to input event handlers via event controller
        gesture_click = Gtk.GestureClick()
        gesture_click.connect("pressed", self.handle_input_event)
        widget.add_controller(gesture_click)

        self.prepend(widget)
        widget.show()
        # Start the video
        pipeline.set_state(Gst.State.PLAYING)

    def handle_input_event(self, gesture, n_press, x, y):
        print("GstMirrorWidget: input event: %s %s %s %s" % (gesture, n_press, x, y))
        return True

    # Kill pipeline when widget is destroyed.
    def _on_destroy(self, widget):
        print("GstMirrorWidget: destroying widget")
        self._bin.set_state(Gst.State.NULL)
        self._bin = None

    '''
    This should make sure the source is well negotiated
    TODO: test instead of just checking if it exists?
    '''

    def make_pipeline(self, port):
        pipeline_desc = '%s ! queue ! %s' % (
            self._find_source(port), self._find_decoder())
        print("Using pipeline: " + pipeline_desc)
        return Gst.parse_bin_from_description(pipeline_desc, True)

    def _find_source(self, port):
        sources = [
            ['udpsrc',
                'port=%d ! application/x-rtp, clock-rate=(int)90000, media=(string)video, encoding-name=(string)H264 ! queue ! rtph264depay' % (port)],
            # ['rtspsrc', 'location="rtsp://localhost:%d/live" latency=0 buffer-mode=auto ! parsebin ! queue ! decodebin '%(port)], # TODO: add latency and buffer-mode and host
            # indicates that the system is broken
            ['videotestsrc', 'pattern=ball']
        ]
        for source, options in sources:
            if Gst.ElementFactory.find(source):
                print("Using source: %s %s" % (source, options))
                return '%s %s' % (source, options)

    '''
    This should choose the best decoder available
    '''

    def _find_decoder(self):
        decoders = [
            {
                'name': 'avdec_h264',
                'args': '',
                'h264parse': False,
            },   # misc?
            {
                'name': 'omxh264dec',
                'args': '',
                'h264parse': False,
            },  # nvidia stuff
            {
                'name': 'vaapih264dec',
                'args': '',
                'h264parse': False,
            },  # intel / amd (sort of)
            {
                'name': 'vah264dec',
                'args': '',
                'h264parse': False,
            },  # intel / amd (sort of)
            {
                'name': 'v4l2h264dec',
                'args': '',
                'h264parse': True,
            },  # qcom / venus
            {
                'name': 'openh264dec',
                'args': '',
                'h264parse': True,
            }   # fallback
        ]
        parser = 'h264parse ! ' if decoders[0]['h264parse'] else ''
        for decoder in decoders:
            if Gst.ElementFactory.find(decoder['name']):
                print("Best decoder: %s %s" % (decoder['name'], decoder['args']))
                return ('%s%s %s  ! queue ! videoconvert' % (parser, decoder['name'], decoder['args']))
        raise Exception("No suitable decoder installed")

    def _find_sink(self):
        return 'clappersink' if self.use_clapper else 'gtk4paintablesink'
