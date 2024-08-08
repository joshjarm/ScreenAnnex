'''
Generates hardware-specific GStreamer video pipelines for optimized streaming
'''

import gi
gi.require_version('Gst', '1.0')
from gi.repository import Gst, GLib, Gio

class PipelineService:
    # Hardware compatible with the available sources, sorted by preference
    known_decoders = [
        {   # Generic libav - software-based but pretty fast and reliable
            'name': 'avdec_h264',
            'args': '',
            'h264parse': False,
        },
        {   # NVidia devices
            'name': 'omxh264dec',
            'args': '',
            'h264parse': False,
        },
        {   # Intel / AMD using VAAPI - new plugin
            'name': 'vaapih264dec',
            'args': '',
            'h264parse': False,
        },
        {   # Intel / AMD using VAAPI - bad plugin
            'name': 'vah264dec',
            'args': '',
            'h264parse': False,
        },
        {   # Qualcomm / Venus
            'name': 'v4l2h264dec',
            'args': '',
            'h264parse': True,
        },
    ]
    gsettings = Gio.Settings.new("eu.nokun.MirrorHall")
    
    def __init__(self) -> None:
        Gst.init(None)
        GLib.threads_init()

    # Returns a GStreamer sink pipeline description for the given port
    def create_sink_pipeline_description(self, port) -> str:
        # TODO: fallback pipeline using switchbin?
        source, options, caps = self.find_source(port)
        return '%s %s ! %s ! queue ! %s' % (source, options, caps, self.find_decoder())
            

    # Builds a GStreamer sink pipeline object on a given port
    def create_sink_pipeline(self, port):
        if self.gsettings.get_string('force-decode-pipeline') != '':
            print("Forcing decode pipeline:\t%s" % self.gsettings.get_string('force-decode-pipeline'))
            print("instead of generated pipeline:\t%s" % pipeline_desc)
            pipeline_desc = self.gsettings.get_string('force-decode-pipeline')
        else:
            pipeline_desc = self.create_sink_pipeline_description(port)


        print("Using pipeline: " + pipeline_desc)
        return Gst.parse_bin_from_description(pipeline_desc, True)

    # Picks the best available source for the incoming stream
    def find_source(self, port):
        # GStreamer sources supporting this stream, sorted by preference
        # [ source, options, caps ]
        known_sources = [
            (
                'udpsrc',
                'port=%d' % port, 
                'application/x-rtp, clock-rate=90000, media=video, format=I420, encoding-name=H264, payload=96, stream-format=byte-stream ! queue ! rtph264depay'
            ),
            # TOOD: ['rtspsrc', 'location="rtsp://localhost:%d/live" latency=0 buffer-mode=auto ! parsebin ! queue ! decodebin '%(port)],
            # TODO: use fallback pipeline to indicate if the receiver is broken?
        ]
        for source, options, caps in known_sources:
            if Gst.ElementFactory.find(source):
                print("Using source: %s %s with caps %s" % (source, options, caps))
                return (source, options, caps)
        
        raise Exception('No compatible source has been found. Is GStreamer fully installed?')

    # Picks the best available decoder
    def find_decoder(self):
        if self.gsettings.get_string('force-decode-pipeline'):
            print("Forcing decode pipeline: %s" % self.gsettings.get_string('force-decode-pipeline'))
            return self.gsettings.get_string('force-decode-pipeline')

        if self.gsettings.get_boolean('force-encode-software'):
            print("Forcing software decoder (openh264dec)")
            return 'openh264dec ! videoconvert' # TODO: this or libav? move into below?

        for decoder in self.known_decoders:
            if Gst.ElementFactory.find(decoder['name']):
                print("Best decoder: %s %s" % (decoder['name'], decoder['args']))
                parser = 'h264parse ! ' if decoder['h264parse'] else ''
                return ('%s%s %s  ! queue ! videoconvert' % (parser, decoder['name'], decoder['args']))
        
        raise Exception("No suitable decoder installed. Some additional GStreamer plug-in might be needed")

    # Picks an available video sink for the GTK 4 window
    def find_sink(self):
        use_clapper = self.gsettings.get_boolean('use-clappersink')
        sinks = ['gtk4paintablesink', 'clappersink']
        if use_clapper:
            sinks.reverse()
        
        for sink in sinks:
            if Gst.ElementFactory.find(sink):
                print("Using sink: %s" % sink)
                return sink
        
        raise Exception("No suitable video sink found. Please install one of the following:\n%s" % sinks)



