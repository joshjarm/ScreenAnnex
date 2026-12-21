"""Reproduce Plasma's unknown frame rate, then interrupt RTP on loopback."""
import os
import time

os.environ['GSETTINGS_BACKEND'] = 'memory'
from screenannex.libpipeline import Gst, PipelineService, recommended_bitrate


def run():
    service = PipelineService()
    receive = Gst.parse_launch(service.create_sink_pipeline_description(0) + ' ! fakesink sync=false')
    udp = receive.get_by_name('receiver')
    udp.props.address = '127.0.0.1'
    send = None

    def sample():
        for pipe in (send, receive):
            error = pipe.get_bus().pop_filtered(Gst.MessageType.ERROR)
            if error:
                raise RuntimeError(error.parse_error())
        encoded = send.get_by_name('encoded').props.stats
        decoded = receive.get_by_name('decoded').props.stats
        return (time.monotonic(), encoded.get_value('num-bytes'),
                encoded.get_value('num-buffers'), decoded.get_value('num-buffers'))

    try:
        receive.set_state(Gst.State.PLAYING)
        assert udp.props.port > 0
        # Emit 90 real frames/s with variable-rate caps on a 144 Hz target.
        source = ('videotestsrc is-live=true pattern=smpte horizontal-speed=3 ! '
                  'video/x-raw,format=NV12,width=1920,height=1080,framerate=90/1 ! '
                  'capssetter caps="video/x-raw,framerate=(fraction)0/1,max-framerate=(fraction)0/1" ! '
                  'identity name=captured')
        send = service.create_sender_pipeline(source, '127.0.0.1', udp.props.port, 1920, 1080, 144000)
        send.set_state(Gst.State.PLAYING)
        time.sleep(1)
        before = sample()
        time.sleep(3)
        elapsed, size, sent, decoded = [a - b for a, b in zip(sample(), before)]
        kbps = size * 8 / elapsed / 1000
        print(f'Variable capture: {sent/elapsed:.1f} encoded, {decoded/elapsed:.1f} decoded FPS, '
              f'{kbps/1000:.2f} Mbit/s')
        assert 85 <= sent / elapsed <= 95 and abs(sent - decoded) <= 4
        assert 0 < kbps <= recommended_bitrate(1920, 1080, 144000) * 1.1, 'Bitrate overshoot'

        pad = udp.get_static_pad('src')
        probe = pad.add_probe(Gst.PadProbeType.BUFFER, lambda *_: Gst.PadProbeReturn.DROP)
        time.sleep(0.12)
        pad.remove_probe(probe)
        start, _, _, last = sample()
        while time.monotonic() - start < 0.9:
            time.sleep(0.02)
            if sample()[-1] >= last + 5:
                break
        else:
            raise AssertionError('Decoder did not recover within 900 ms')
        assert receive.get_by_name('jitter').props.stats.get_value('num-lost') > 0
        print(f'Decoding resumed after simulated loss within {time.monotonic()-start:.3f}s')
    finally:
        if send is not None:
            send.set_state(Gst.State.NULL)
        receive.set_state(Gst.State.NULL)


if __name__ == '__main__':
    run()
