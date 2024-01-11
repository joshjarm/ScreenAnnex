# lib_network.py
# Generic network functions (mdns, negotiation, etc)

from zeroconf import ServiceBrowser, Zeroconf, ServiceInfo, ServiceStateChange
import subprocess, random, string, socket

class MhNetworkDeviceData:
    def __init__(self, name, hostname, port, ipaddr, resolutions, icon, supported_codecs) -> None:
        self.name = name
        self.hostname = hostname
        self.port = port
        self.ipaddr = ipaddr
        self.resolutions = resolutions
        self.icon = icon
        self.supported_codecs = supported_codecs

class MhNetworkDevice:
    def __init__(self) -> None:
        self.resolutions = ["1280x720"]
        self.server = None
        self.device_list = {}
        random_nonce = "".join(random.choices(string.ascii_uppercase + string.ascii_lowercase + string.digits, k=4))
        self.instance_name = self.get_hostname() + "-" + random_nonce
        self.data = MhNetworkDeviceData(
            name = self.get_hostname(),
            hostname = self.instance_name,
            port = 6901,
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
        self.browser = ServiceBrowser(self.zeroconf, "_mirrorhall._tcp.local.", handlers=[self.on_service_state_change])
    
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
                    if b"mh_device_hostname" in props.keys(): # and if not equal to this device :)
                        dname = props[b"mh_device_name"].decode("utf-8")
                        hostname = info.server
                        ipaddr = socket.inet_ntoa(info.addresses[0])
                        resolutions = props[b"mh_device_resolutions"].decode("utf-8").split(",")
                        is_phone = resolutions[0].split("x")[0] < resolutions[0].split("x")[1]
                        #TODO: icon = props[b"mh_device_icon"].decode("utf-8") if b"mh_device_icon" in props else "computer"
                        icon = "phone" if is_phone else "computer"
                        port = int(props[b"mh_device_port"].decode("utf-8"))
                        supported_codecs = props[b"mh_device_supported_codecs"].decode("utf-8").split(",")
                        new_device = MhNetworkDeviceData(dname, hostname, port, ipaddr, resolutions, icon, supported_codecs)
                        print("Resolved a new service: " + dname)
                        print("  host: " + hostname + ":" + str(port) + " (" + str(ipaddr) + ")")
                        print("  addresses: " + str(info.addresses))
                        print("  object: " + str(new_device))
                        print("  properties: " + str(props))
                        self.device_list[name] = new_device
        elif state_change is ServiceStateChange.Removed:
            print("Removed a service: " + name)
            try:
                del self.device_list[name]
                # TODO: should disconnect before removing?
            except:
                pass
        else:
            print("Unknown state change: " + str(state_change))



    # Announce this device on mDNS
    def mdns_start_announce(self):
        info = ServiceInfo(
            "_mirrorhall._tcp.local.",
            self.instance_name + "._mirrorhall._tcp.local.",
            addresses=[socket.inet_aton(self.data.ipaddr)],
            port=5200,
            properties={
                "mh_device_name": self.data.name,
                "mh_device_hostname": self.data.hostname,
                "mh_device_port": str(self.data.port),
                "mh_device_resolutions": ",".join(self.data.resolutions),
                #"mh_device_icon": self.data.icon,
                "mh_device_supported_codecs": ",".join(self.data.supported_codecs),
                "mh_device_version": "0.1-alpha",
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
        return socket.gethostname()

    # Return a list of IP addresses of this device
    def get_iface_ip(self) -> list:
        # TODO: should return all interface IPs (?)
        return socket.gethostbyname(socket.gethostname())
    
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
