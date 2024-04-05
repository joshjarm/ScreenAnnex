# lib_network.py
# Generic functions (mdns, negotiation, etc) for the network video protocol
# We don't use RTSP because its sink is slow :/

from zeroconf import ServiceBrowser, Zeroconf, ServiceInfo, ServiceStateChange
import random, string, socket

class MhNetworkDeviceData:
    def __init__(self, name, hostname, port, ipaddr, resolutions, icon, supported_codecs) -> None:
        self.name = name
        self.hostname = hostname
        self.port = port
        self.ipaddr = ipaddr
        self.resolutions = resolutions
        self.icon = icon
        self.supported_codecs = supported_codecs


class MirrorNetworkService:
    def __init__(self, sink_port) -> None:
        self.resolutions = ["1280x720"]
        self.server = None
        self.device_list = {}
        random_nonce = "".join(random.choices(string.ascii_uppercase + string.ascii_lowercase + string.digits, k=4))
        self.instance_name = self.get_hostname() + "-" + random_nonce
        self.data = MhNetworkDeviceData(
            name = self.get_hostname(),
            hostname = self.instance_name,
            port = sink_port,
            ipaddr = self.get_iface_ip(), # TODO: is this needed?
            resolutions = self.resolutions,
            icon = "computer",
            supported_codecs = ["h264", "vp8", "vp9"],
        )

        self.zeroconf = Zeroconf()

    def set_resolutions(self, resolutions):
        self.data.resolutions = resolutions
        print("Resolution updated to ", resolutions)
        # TODO: update service props if it's announcing right now?

    # TODO: make async/non
    def mdns_start_discover(self):
        self.browser = ServiceBrowser(self.zeroconf, "_brokecast._tcp.local.", handlers=[self.on_service_state_change])
    
    def mdns_stop_discover(self):
        self.browser.cancel()
        self.device_list = {}

    def on_service_state_change(self, zeroconf, service_type, name, state_change):
        print("on_service_state_change ")
        if state_change is ServiceStateChange.Added:
            info = zeroconf.get_service_info(service_type, name)
            print("New service: " + name)
            if info:
                props = info.properties
                if props:
                    if b"brokecast_hostname" in props.keys(): # and if not equal to this device :)
                        dname = props[b"brokecast_name"].decode("utf-8")
                        hostname = info.server
                        ipaddr = socket.inet_ntoa(info.addresses[0])
                        resolutions = props[b"brokecast_resolutions"].decode("utf-8").split(",")
                        is_phone = resolutions[0].split("x")[0] < resolutions[0].split("x")[1]
                        #TODO: icon = props[b"brokecast_icon"].decode("utf-8") if b"brokecast_icon" in props else "computer"
                        icon = "phone" if is_phone else "computer"
                        port = int(props[b"brokecast_port"].decode("utf-8"))
                        supported_codecs = props[b"brokecast_supported_codecs"].decode("utf-8").split(",")
                        self.device_list[name] = MhNetworkDeviceData(dname, hostname, port, ipaddr, resolutions, icon, supported_codecs)
                        
                        
                        print("Resolved a new service: " + dname)
                        print("  host: " + hostname + ":" + str(port) + " (" + str(ipaddr) + ")")
                        print("  addresses: " + str(info.addresses))
                        print("  properties: " + str(props))
        elif state_change is ServiceStateChange.Removed:
            print("Removed a service: " + name)
            try:
                del self.device_list[name]
                # TODO: should always attempt disconnect before removing?
            except:
                pass
        else:
            print("Unknown state change: " + str(state_change))



    # Announce this device on mDNS
    def mdns_start_announce(self):
        info = ServiceInfo(
            "_brokecast._tcp.local.",
            self.instance_name + "._brokecast._tcp.local.",
            addresses=[socket.inet_aton(self.data.ipaddr)],
            port=5200,
            properties={
                "brokecast_name": self.data.name,
                "brokecast_hostname": self.data.hostname,
                "brokecast_port": str(self.data.port),
                "brokecast_resolutions": ",".join(self.data.resolutions),
                #"brokecast_icon": self.data.icon,
                "brokecast_supported_codecs": ",".join(self.data.supported_codecs),
                "brokecast_version": "0.1-alpha",
            },
        )
        self.zeroconf.register_service(info)

    def mdns_stop_announce(self):
        self.zeroconf.unregister_all_services()

    # Return the device name, or empty string if not set
    def get_hostname(self):
        return socket.gethostname()

    # Return the IP address this device (TODO: what if multiple interfaces?)
    def get_iface_ip(self) -> list:
        return socket.gethostbyname(socket.gethostname())
