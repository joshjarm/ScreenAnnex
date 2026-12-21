"""Two local peers. Run with the host network unshared."""

import socket
from time import monotonic, sleep
from unittest.mock import patch

from screenannex import libcast
from screenannex.libcast import GLib, MirrorNetworkService, Zeroconf


def wait_until(predicate):
    start = monotonic()
    while not predicate():
        GLib.MainContext.default().iteration(False)
        if monotonic() - start >= 8:
            raise RuntimeError('Discovery timed out')
        sleep(0.01)


assert all(name == 'lo' for _, name in socket.if_nameindex()), 'Use --unshare=network'
with patch.object(libcast, 'Zeroconf', side_effect=lambda **kwargs: Zeroconf(
        interfaces=['127.0.0.1'], **kwargs)):
    receiver = MirrorNetworkService(6981)
    sender = MirrorNetworkService(6982)
try:
    receiver.get_iface_ips = lambda: ['127.0.0.1']
    receiver.set_resolutions(['1920x1080'], 143973)
    sender.mdns_start_discover()
    receiver.mdns_start_announce()
    wait_until(lambda: sender.device_list)
    device = next(iter(sender.device_list.values()))
    assert device.refresh_millihz == 143973 and device.dimensions == (1920, 1080)
    receiver.set_resolutions(['2560x1440'], 120000)
    wait_until(lambda: any(d.refresh_millihz == 120000 for d in sender.device_list.values()))
    receiver.mdns_stop_announce()
    wait_until(lambda: not sender.device_list)
    print('Discovery, update and removal passed.')
finally:
    receiver.close()
    sender.close()
