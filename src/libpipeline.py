import gi
gi.require_version('Gst', '1.0')
from gi.repository import Gst, GLib, Gio

class PipelineFactory:
    def __init__(self):
        Gst.init(None)
        Gst.init_check(None)
        GLib.threads_init()

        self.gsettings = Gio.Settings.new("eu.nokun.MirrorHall")


    def generate_pipeline_description(self, port):
        return '%s ! queue ! %s' % (self._find_source(port), self._find_decoder())
            

    def make_pipeline(self, port):
        pipeline_desc = self.generate_pipeline_description(port)


        if self.gsettings.get_string('force-decode-pipeline') != '':
            print("Forcing decode pipeline:\t%s" % self.gsettings.get_string('force-decode-pipeline'))
            print("instead of generated pipeline:\t%s" % pipeline_desc)
            pipeline_desc = self.gsettings.get_string('force-decode-pipeline')

        print("Using pipeline: " + pipeline_desc)
        return Gst.parse_bin_from_description(pipeline_desc, True)

    def _find_source(self, port):
        sources = [
            ['udpsrc',
                'port=%d ! application/x-rtp, clock-rate=(int)90000, media=(string)video, format=I420, encoding-name=(string)H264, payload=(int)96, stream-format=(string)byte-stream ! queue ! rtph264depay' % (port)],
            # ['rtspsrc', 'location="rtsp://localhost:%d/live" latency=0 buffer-mode=auto ! parsebin ! queue ! decodebin '%(port)], # TODO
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
        known_decoders = [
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
                'name': 'vah264dec',
                'args': '',
                'h264parse': False,
            },  # intel / amd - a bit broken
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
        ]


        if self.gsettings.get_string('force-decode-pipeline'):
            print("Forcing decode pipeline: %s" % self.gsettings.get_string('force-decode-pipeline'))
            return self.gsettings.get_string('force-decode-pipeline')
        if self.gsettings.get_boolean('force-encode-software'):
            print("Forcing software decoder (openh264dec)")
            return 'openh264dec ! videoconvert'

        for decoder in known_decoders:
            if Gst.ElementFactory.find(decoder['name']):
                print("Best decoder: %s %s" % (decoder['name'], decoder['args']))
                parser = 'h264parse ! ' if decoder['h264parse'] else ''
                return ('%s%s %s  ! queue ! videoconvert' % (parser, decoder['name'], decoder['args']))
        raise Exception("No suitable decoder installed")

    def _find_sink(self):
        use_clapper = self.gsettings.get_boolean('use-clappersink')
        sink = 'clappersink' if use_clapper else 'gtk4paintablesink'
        if Gst.ElementFactory.find(sink):
            print("Using sink: %s" % sink)
            return sink
        else:
            raise Exception("No suitable sink installed")


