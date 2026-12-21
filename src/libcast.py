"""Discover ScreenAnnex receivers using the existing mDNS service."""

from dataclasses import dataclass
from ipaddress import IPv4Address
import socket
import uuid

import ifaddr
from gi.repository import GLib
from zeroconf import IPVersion, ServiceBrowser, ServiceInfo, ServiceStateChange, Zeroconf

# Keep the discovery service, TXT keys and codec identifier compatible with Mirror Hall.
SERVICE = '_mhcast._tcp.local.'
CODEC = 'mirrorhall-h264-udp'


def monitor_mode(monitor):
    """Return pixel dimensions and the nominal refresh in millihertz."""
    geometry = monitor.get_geometry()
    scale = monitor.get_scale() if hasattr(monitor, 'get_scale') else monitor.get_scale_factor()
    width, height = round(geometry.width * scale), round(geometry.height * scale)
    return [f'{width}x{height}'], monitor.get_refresh_rate()


@dataclass
class MhNetworkDeviceData:
    name: str
    hostname: str
    port: int
    ips: list
    resolutions: list
    icon: str
    supported_codecs: list
    refresh_millihz: int = 0

    @property
    def dimensions(self):
        width, height = self.resolutions[0].split('x')
        return int(width), int(height)


def parse_receiver(info):
    def as_text(value):
        return value.decode('utf-8', 'replace') if isinstance(value, bytes) else value

    props = {as_text(k): as_text(v) for k, v in info.properties.items() if v}
    ips = info.parsed_addresses(IPVersion.V4Only)
    codecs = props.get('mhcast_supported_codecs', '').split(',')
    if not ips or not info.port or CODEC not in codecs:
        return None
    resolutions = []
    for value in props.get('mhcast_resolutions', '').split(','):
        w, _, h = value.partition('x')
        if (w.isdecimal() and h.isdecimal() and 200 <= int(w) <= 8192
                and 200 <= int(h) <= 8192):
            resolutions.append(value)
    if not resolutions:
        return None
    rate = props.get('mhcast_refresh_millihz', '')
    rate = int(rate) if rate.isdecimal() and 1000 <= int(rate) <= 1000000 else 0
    device = MhNetworkDeviceData(props.get('mhcast_name') or info.server or ips[0], info.server,
                                 info.port, ips, resolutions, 'computer', codecs, rate)
    w, h = device.dimensions
    if h > w:
        device.icon = 'phone'
    return device


class MirrorNetworkService:
    def __init__(self, sink_port):
        self.device_list = {}
        self.instance_name = 'screenannex-' + uuid.uuid4().hex[:12]
        self.data = MhNetworkDeviceData(socket.gethostname(), self.instance_name, sink_port,
                                        [], ['1280x720'], 'computer', [CODEC])
        self.zeroconf = Zeroconf(ip_version=IPVersion.V4Only)
        self.browser = None
        self.announcement = None
        self.on_removed = lambda device: None

    def _info(self):
        ips = [socket.inet_aton(ip) for ip in self.get_iface_ips()]
        if not ips:
            raise RuntimeError('Connect to a local network before receiving video.')
        return ServiceInfo(
            SERVICE, self.instance_name + '.' + SERVICE, addresses=ips, port=self.data.port,
            server=self.instance_name + '.local.',
            properties={
                'mhcast_name': self.data.name,
                'mhcast_hostname': self.data.hostname,
                'mhcast_resolutions': ','.join(self.data.resolutions),
                'mhcast_refresh_millihz': str(self.data.refresh_millihz),
                'mhcast_supported_codecs': CODEC,
                'mhcast_version': '0.2.0-alpha.3',
            })

    def mdns_start_announce(self):
        info = self._info()
        self.zeroconf.register_service(info)
        self.announcement = info

    def mdns_stop_announce(self):
        if self.announcement:
            self.zeroconf.unregister_service(self.announcement)
            self.announcement = None

    def mdns_start_discover(self):
        if not self.browser:
            self.browser = ServiceBrowser(self.zeroconf, SERVICE,
                                          handlers=[self._on_service_state_change])

    def mdns_stop_discover(self):
        if self.browser:
            self.browser.cancel()
            self.browser = None
        self.device_list.clear()

    def close(self):
        self.mdns_stop_discover()
        self.mdns_stop_announce()
        self.zeroconf.close()

    def set_resolutions(self, resolutions, refresh_millihz=0):
        if (resolutions, refresh_millihz) == (self.data.resolutions, self.data.refresh_millihz):
            return
        self.data.resolutions = resolutions
        self.data.refresh_millihz = refresh_millihz
        if self.announcement:
            self.announcement = self._info()
            self.zeroconf.update_service(self.announcement)

    def _on_service_state_change(self, zeroconf, service_type, name, state_change):
        if name == self.instance_name + '.' + SERVICE:
            return
        device = None
        if state_change != ServiceStateChange.Removed:
            info = zeroconf.get_service_info(service_type, name)
            if not info:
                return
            device = parse_receiver(info)
        GLib.idle_add(self._update, name, device)

    def _update(self, name, device):
        if self.browser:
            previous = self.device_list.get(name)
            if previous and (not device or previous.ips[0] != device.ips[0]
                             or previous.port != device.port):
                del self.device_list[name]
                self.on_removed(previous)
            if device:
                self.device_list[name] = device
        return False

    @staticmethod
    def get_iface_ips():
        return [addr.ip for adapter in ifaddr.get_adapters() for addr in adapter.ips
                if addr.is_IPv4 and not IPv4Address(addr.ip).is_loopback]
