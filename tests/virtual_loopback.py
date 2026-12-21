"""Interactive capture test. Run in a network-isolated Flatpak with a private
loopback interface. Requires explicit approval in Plasma. No video is saved.
"""
import sys
from time import monotonic

from screenannex.libmirror import MirrorService, GLib, Gst
from screenannex.libcast import MhNetworkDeviceData, CODEC

width, height = map(int, sys.argv[1:])
service = MirrorService()
loop = GLib.MainLoop()
description = service.pipeline_service.create_sink_pipeline_description(0)
print(description)
receive = Gst.parse_launch(description + ' ! fakesink sync=false')
udp = receive.get_by_name('receiver')
udp.props.address = '127.0.0.1'
decoded = receive.get_by_name('decoded')
last = None


def sample():
    global last
    message = receive.get_bus().pop_filtered(Gst.MessageType.ERROR)
    if message:
        print(message.parse_error())
        loop.quit()
        return False
    session, pipeline = service.get_session('127.0.0.1', udp.props.port)
    if not pipeline:
        return True
    counts = [item.props.stats.get_value('num-buffers') for item in
              (pipeline.get_by_name('captured'), pipeline.get_by_name('encoded'), decoded)]
    now = monotonic()
    if last:
        print('Captured / encoded / decoded FPS:',
              [round((n - b) / (now - last[0]), 2) for n, b in zip(counts, last[1])])
    else:
        caps = pipeline.get_by_name('captured').get_static_pad('sink').get_current_caps()
        print('Source:', caps.to_string() if caps else 'pending')
    last = now, counts
    return True


try:
    receive.set_state(Gst.State.PLAYING)
    assert udp.props.port > 0
    device = MhNetworkDeviceData('local', 'localhost', udp.props.port, ['127.0.0.1'],
                                 [f'{width}x{height}'], 'computer', [CODEC])
    service.on_stopped = loop.quit
    GLib.timeout_add(1000, sample)
    GLib.timeout_add_seconds(20, loop.quit)
    service.start_stream(device, width, height, refresh=144)
    loop.run()
    print('Frames decoded:', decoded.props.stats.get_value('num-buffers'))
    assert decoded.props.stats.get_value('num-buffers') > 0
finally:
    service.stop_all_streams()
    receive.set_state(Gst.State.NULL)
