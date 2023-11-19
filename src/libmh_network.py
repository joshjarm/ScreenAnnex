# lib_network.py
# Generic network functions (mdns, negotiation, etc)

from zeroconf import ServiceBrowser, Zeroconf, ServiceInfo, ServiceStateChange
import subprocess, random, string, socket


class MhNetworkDeviceData:
    def __init__(self, name, hostname, ipaddr, resolutions, icon, supported_codecs) -> None:
        self.name = name
        self.hostname = hostname
        self.ipaddr = ipaddr
        self.sink_port = 6901
        self.resolutions = resolutions
        self.icon = icon
        self.supported_codecs = supported_codecs

class MhNetworkDevice:
    def __init__(self) -> None:
        self.server = None
        self.device_list = {}
        random_nonce = "".join(random.choices(string.ascii_uppercase + string.ascii_lowercase + string.digits, k=4))
        self.instance_name = self.get_hostname() + "-" + random_nonce
        self.data = MhNetworkDeviceData(
            name = self.get_hostname(),
            hostname = self.instance_name,
            ipaddr = "0.0.0.0",
            resolutions = ["1920x1080", "1280x720", "640x480"],
            icon = "computer",
            supported_codecs = ["h264", "vp8", "vp9"],
        )

        self.zeroconf = Zeroconf()

    # TODO: make async/non
    def mdns_start_discover(self):
        self.browser = ServiceBrowser(self.zeroconf, "_mirrorhall._tcp.local.", handlers=[self.on_service_state_change])
    
    def mdns_stop_discover(self):
        pass#self.browser.cancel()
        #DEBUG, uncomment self.device_list = {}

    def on_service_state_change(self, zeroconf, service_type, name, state_change):
        print("on_service_state_change ")
        if state_change is ServiceStateChange.Added:
            info = zeroconf.get_service_info(service_type, name)
            if info:
                props = info.properties
                if props:
                    if b"mh_device_hostname" in props.keys():
                        name = props[b"mh_device_name"].decode("utf-8")
                        hostname = info.server
                        ipaddr = info.addresses[0]
                        resolutions = props[b"mh_device_resolutions"].decode("utf-8").split(",")
                        icon = props[b"mh_device_icon"].decode("utf-8") if b"mh_device_icon" in props else "computer"
                        supported_codecs = props[b"mh_device_supported_codecs"].decode("utf-8").split(",")
                        new_device = MhNetworkDeviceData(name, hostname, ipaddr, resolutions, icon, supported_codecs)
                        print("Resolved a new service: " + name)
                        print("  host: " + hostname)
                        print("  addresses: " + str(info.addresses))
                        print("  object: " + str(new_device))
                        print("  properties: " + str(props))
                        self.device_list[name] = new_device
        elif state_change is ServiceStateChange.Removed:
            print("Removed a service: " + name)
            try:
                del self.device_list[name]
            except:
                pass
        else:
            print("Unknown state change: " + str(state_change))



    # Announce this device on mDNS
    def mdns_start_announce(self):
        info = ServiceInfo(
            "_mirrorhall._tcp.local.",
            self.instance_name + "._mirrorhall._tcp.local.",
            addresses=[socket.inet_aton("0.0.0.0")],
            port=5200,
            properties={
                "mh_device_name": self.data.name,
                "mh_device_hostname": self.data.hostname,
                "mh_device_resolutions": ",".join(self.data.resolutions),
                "mh_devicstreame_icon": self.data.icon,
                "mh_device_supported_codecs": ",".join(self.data.supported_codecs),
            },
        )
        self.zeroconf.register_service(info)

    def mdns_stop_announce(self):
        self.zeroconf.unregister_all_services()

    # Start local web server on this device
    def  server_start(self):
        # TODO
        pass
    def server_stop(self):
        # TODO
        pass

    # Return the device name, or empty string if not set
    def get_hostname(self):
        try:
            with open("/etc/hostname", "r") as f:
                hostname = f.read()
                return hostname.strip()
        except:
            try:
                with open("/proc/sys/kernel/hostname", "r") as f:
                    hostname = f.read()
                    return hostname.strip()
            except:
                return "generic"

    # Return a list of IP addresses of this device
    # ! TODO: does not even work in flatpak, find better implemented alternative
    def get_iface_ips(self) -> list:
        ips = []
        try:
            output = subprocess.check_output(["ip", "addr"])
            output = output.decode("utf-8")
            output = output.split("\n")
            for line in output:
                if "inet " in line:
                    line = line.strip()
                    line = line.split(" ")
                    for word in line:
                        if "." in word:
                            word = word.strip()
                            ips.append(word)
        except:
            print("Failed to get IP addresses")
        return ips
    
    # TODO: basic negotiation!
    #   on random port e.g. 6900, plain HTTP thingy to negotiate port number and trigger bus things
    def http_start_server(self):
        self.server = None#...
        self.event_queue = []

        def handle_connection(e):
            pass
            # GET  /stream -> active session (ports # array) w this ip
            # GET  /stream/port -> return 200 or 404 based on listening state
            # POST /stream {port name} -> starts stream on port X and returns code
            # DEL  /stream {port name} -> removes stream on port X

        # TODO: http.server?
    def http_stop_server(self):
        # ... stop etc?
        self.server = None
        self.event_queue = None
    #   ...



    def sink_connect(self, sink_name):
        print("TODO: negotiate connection with ",sink_name)
        pass

    def sink_disconnect(self, sink_name):
        print("TODO: report disconnection with ",sink_name)
        pass
