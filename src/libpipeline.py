"""GStreamer pipelines shared by the GUI and CLI."""

from fractions import Fraction

import gi
gi.require_version('Gst', '1.0')
from gi.repository import Gio, GLib, Gst


RAW_QUEUE = 'queue max-size-buffers=2 max-size-time=0 max-size-bytes=0 leaky=downstream'
DECODERS = ('nvh264dec', 'vah264dec', 'vaapih264dec', 'v4l2h264dec',
            'omxh264dec', 'nvv4l2decoder')
SOFTWARE_DECODERS = ('avdec_h264', 'openh264dec')


def capture_source(node, fd, serial, width, height, millihz):
    rate = Fraction(millihz, 1000)
    fps = f'{rate.numerator}/{rate.denominator}'
    target = f'target-object={int(serial)}' if serial else f'path={int(node)}'
    # KWin advertises the output's current maximum. Let a lower mode
    # negotiate so the UI can explain it, without inventing extra frames.
    if fd is not None:
        # KWin normally allocates three buffers. The encoder can pin enough
        # of those to stall the compositor between successive frames.
        target += f' fd={int(fd)} min-buffers=4'
        fps = f'(fraction)[0/1,{fps}]'
    return (f'pipewiresrc name=capture {target} ! video/x-raw,width={width},'
            f'height={height},max-framerate={fps} ! identity name=captured')


def recommended_bitrate(width, height, millihz):
    return min(300000, max(6500, round(width * height * millihz / 6_000_000)))


def encoder_options(kbps, fps, preset, zerolatency):
    # Bound bursts to roughly two frames and give a receiver waiting after
    # packet loss another independent picture every quarter-second of motion.
    vbv = max(1, round(2 * kbps / fps))
    gop = max(1, round(fps / 4))
    return {
        'nvh264enc': (f'preset=p2 tune=ultra-low-latency zerolatency=true '
                      f'bframes=0 bitrate={kbps} rc-mode=cbr vbv-buffer-size={vbv} gop-size={gop}'),
        'vah264enc': f'bitrate={kbps} key-int-max={gop} b-frames=0',
        'vaapih264enc': f'bitrate={kbps} keyframe-period={gop}',
        'v4l2h264enc': '',
        'x264enc': (f'bitrate={kbps} speed-preset={preset} key-int-max={gop} '
                    'bframes=0 byte-stream=true' + (' tune=zerolatency' if zerolatency else '')),
        'openh264enc': f'complexity=low bitrate={kbps * 1000} gop-size={gop}',
    }


class PipelineService:
    def __init__(self):
        Gst.init(None)
        self.gsettings = Gio.Settings.new('io.github.joshjarm.ScreenAnnex')

    def find_decoder(self):
        candidates = SOFTWARE_DECODERS
        if not self.gsettings.get_boolean('force-decode-software'):
            candidates = DECODERS + candidates
        for decoder in candidates:
            if Gst.ElementFactory.find(decoder):
                return decoder
        raise RuntimeError('No H.264 decoder available. Check the GStreamer codecs.')

    def find_sink(self):
        sinks = ['gtk4paintablesink', 'clappersink']
        if self.gsettings.get_boolean('use-clappersink'):
            sinks.reverse()
        for sink in sinks:
            if Gst.ElementFactory.find(sink):
                return sink
        raise RuntimeError('Install the GStreamer GTK4 video sink.')

    def create_sink_pipeline_description(self, port):
        override = self.gsettings.get_string('force-decode-pipeline')
        if override:
            return override
        # Dropping fragments can lose a whole group of pictures. Limit the
        # raw frame queues instead and keep the reorder window short.
        return (f'udpsrc name=receiver port={int(port)} buffer-size=2097152 ! '
                'application/x-rtp,clock-rate=90000,media=video,encoding-name=H264,payload=96 ! '
                'rtpjitterbuffer name=jitter latency=8 drop-on-latency=false do-lost=true ! '
                'rtph264depay wait-for-keyframe=true ! video/x-h264,alignment=au ! '
                f'h264parse ! {self.find_decoder()} ! identity name=decoded ! '
                f'{RAW_QUEUE} ! videoconvert')

    def create_sink_pipeline(self, port):
        description = self.create_sink_pipeline_description(port)
        print('Receiver:', description)
        return Gst.parse_bin_from_description(description, True)

    def create_sender_pipeline(self, source, host, port, width, height, millihz):
        settings = self.gsettings
        override = settings.get_string('force-encode-pipeline')
        if override:
            return Gst.parse_launch(override)
        bitrate = settings.get_int('bitrate') or recommended_bitrate(width, height, millihz)
        options = encoder_options(bitrate, round(millihz / 1000),
                                  settings.get_string('x264-preset'),
                                  settings.get_boolean('x264-zerolatency'))
        for encoder, args in options.items():
            if (settings.get_boolean('force-encode-software')
                    and encoder not in ('x264enc', 'openh264enc')):
                continue
            if not Gst.ElementFactory.find(encoder):
                continue
            # Constrain chroma for compatibility with hardware decoders.
            raw = 'I420' if encoder in ('x264enc', 'openh264enc') else 'NV12'
            # KWin can supply 0/1 for both rates. NVENC then budgets bits
            # for 30 FPS even on 144 Hz outputs. Set the encoder's ceiling
            # after the capture counter, preserving timestamps and idle gaps.
            rate_hint = ''
            if encoder == 'nvh264enc':
                rate_hint = f'capssetter caps="video/x-raw,max-framerate=(fraction){millihz}/1000" ! '
            description = (f'{source} ! {RAW_QUEUE} ! videoconvert n-threads=4 ! '
                           f'video/x-raw,format={raw} ! {rate_hint}{encoder} name=encoder {args} ! '
                           'h264parse ! video/x-h264,stream-format=byte-stream,alignment=au ! '
                           'identity name=encoded ! rtph264pay pt=96 config-interval=-1 mtu=1200 ! '
                           'udpsink name=destination buffer-size=524288 sync=false async=false')
            try:
                pipeline = Gst.parse_launch(description)
            except GLib.Error as exc:
                print(f'Cannot construct {encoder}: {exc}')
                continue
            sink = pipeline.get_by_name('destination')
            sink.set_property('host', host)
            sink.set_property('port', port)
            print(f'Sender: {encoder}, {bitrate} kbit/s, {width}×{height}, '
                  f'target {millihz / 1000:g} FPS')
            return pipeline
        raise RuntimeError('No compatible H.264 encoder. Check GStreamer and the graphics driver.')

    def start_rtsp_server(self, source, endpoint):
        try:
            gi.require_version('GstRtspServer', '1.0')
            from gi.repository import GstRtspServer
        except (ValueError, ImportError) as exc:
            raise RuntimeError('RTSP requires gst-rtsp-server.') from exc
        server = GstRtspServer.RTSPServer()
        factory = GstRtspServer.RTSPMediaFactory()
        factory.set_launch(f'( {source} ! videoconvert ! openh264enc bitrate=6500000 ! '
                           'rtph264pay name=pay0 pt=96 )')
        factory.set_shared(True)
        server.get_mount_points().add_factory('/' + endpoint, factory)
        handle = server.attach(None)
        if not handle:
            raise RuntimeError('Cannot start RTSP on port 8554.')
        return server, handle
