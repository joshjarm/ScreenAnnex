"""Exercise the real media pipeline with synthetic video on localhost only.

Run inside the built Flatpak with GSETTINGS_BACKEND=memory. Counts decoded
frames, which do not include display presentation.
"""
import argparse
import os
import time

os.environ['GSETTINGS_BACKEND'] = 'memory'
from screenannex.libpipeline import PipelineService, Gst


def check_bus(pipeline):
    message = pipeline.get_bus().pop_filtered(Gst.MessageType.ERROR)
    if message:
        raise RuntimeError(message.parse_error())


def run(width, height, fps, seconds, software, minimum_fps):
    service = PipelineService()
    for direction in ('encode', 'decode'):
        service.gsettings.set_boolean('force-' + direction + '-software', software)
    receive = Gst.parse_launch(service.create_sink_pipeline_description(0) + ' ! fakesink sync=false')
    udp = receive.get_by_name('receiver')
    udp.props.address = '127.0.0.1'
    send = None
    try:
        receive.set_state(Gst.State.PLAYING)
        check_bus(receive)
        port = udp.props.port
        assert port > 0
        # Shift the pattern every frame without using the slow CPU ball generator.
        source = (f'videotestsrc is-live=true pattern=checkers-8 horizontal-speed=1 ! '
                  f'video/x-raw,format=BGRx,width={width},height={height},framerate={fps}/1 ! '
                  'identity name=captured')
        send = service.create_sender_pipeline(source, '127.0.0.1', port, width, height, fps * 1000)
        print('Decoder:', service.find_decoder())
        send.set_state(Gst.State.PLAYING)
        counters = [send.get_by_name(n) for n in ('captured', 'encoded')] + [receive.get_by_name('decoded')]

        def sample():
            check_bus(send)
            check_bus(receive)
            return [elem.props.stats.get_value('num-buffers') for elem in counters]

        time.sleep(1)
        before = sample()
        started = time.monotonic()
        time.sleep(seconds)
        counts = [n - b for n, b in zip(sample(), before)]
        elapsed = time.monotonic() - started
        print(width, height, 'FPS generated / encoded / decoded:',
              [round(c / elapsed, 2) for c in counts])
        print('Jitter:', receive.get_by_name('jitter').props.stats.to_string())
        assert all(counts), 'No video received'
        if min(counts) / elapsed < minimum_fps:
            raise AssertionError(f'At least one stage was below {minimum_fps} FPS')
        return counts[-1] / elapsed
    finally:
        if send is not None:
            send.set_state(Gst.State.NULL)
        receive.set_state(Gst.State.NULL)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--software', action='store_true')
    parser.add_argument('--seconds', default=5, type=int)
    parser.add_argument('--width', default=1920, type=int)
    parser.add_argument('--height', default=1080, type=int)
    parser.add_argument('--fps', default=144, type=int)
    parser.add_argument('--minimum-fps', default=0, type=float)
    run(**vars(parser.parse_args()))
