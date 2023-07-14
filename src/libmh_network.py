# use mdns_sd::{ServiceDaemon, ServiceEvent, ServiceInfo};
# use std::net::{TcpListener, TcpStream};
# use std::io::{BufRead, BufReader, Write};
# use std::fs;
# use std::collections::HashMap;
# use std::sync::{Arc, Mutex};



#     /* Announce this device on Avahi */
#     pub fn avahi_start_announce(&mut self) {
#         println!("Announcing service on Avahi as _mirrorhall._tcp.local.");
#         // Create a daemon
#         let mdns = ServiceDaemon::new().expect("Failed to create daemon");

#         // Create a service info.
#         let service_type = "_mirrorhall._tcp.local.";
#         let device_name = MhNetworkDevice::get_hostname();
#         let host_ipv4 = "192.168.1.15";
#         let host_name = "192.168.1.15.local.";
#         let port = 5200;

#         let device_resolutions = [ [1920, 1080], [1280, 720], [640, 480] ];
#         //let device_resolutions_str = "1920x1080,1280x720,640x480";
#         let device_resolutions_str = device_resolutions
#                                                 .iter()
#                                                 .map(|res| 
#                                                         format!("{}x{}", res[0], res[1])
#                                                     )
#                                                 .collect::<Vec<String>>()
#                                                 .join(",");

#         let device_icon = if ( device_resolutions[0][0] > device_resolutions[0][1] ) {
#             "computer"
#         } else {
#             "phone"
#         };
#         let properties: [(&str, &str); 5] = [
#             ("mh_device_name", &device_name),
#             ("mh_device_hostname", self.instance_name.as_str()),
#             ("mh_device_resolutions", device_resolutions_str.as_str()),
#             ("mh_device_icon", device_icon),
#             ("mh_device_supported_codecs", "supported_codecs")
#         ];

#         let my_service = ServiceInfo::new(
#             service_type,
#             self.instance_name.as_str(),
#             host_name,
#             host_ipv4,
#             port,
#             &properties[..],
#         ).unwrap();

#         // Register with the daemon, which publishes the service.
#         let _service = mdns.register(my_service).expect("Failed to register service");
        

#     }

#     /* Start local web server on this device */
#     pub fn server_start() {
#         let handle_connection = |mut stream: TcpStream| {
#             let buf_reader = BufReader::new(&mut stream);
#             let _http_request: Vec<_> = buf_reader
#                 .lines()
#                 .map(|result| result.unwrap())
#                 .take_while(|line| !line.is_empty())
#                 .collect();
        
#             let status_line = "HTTP/1.1 200 OK";
#             let contents = "You need the MirrorHall app to use this device.\n Device name: {name}\n Device hostname: {hostname}\n Device resolutions: {resolutions}\n Device icon: {icon}\n Device supported codecs: {supported_codecs}";

#             let length = contents.len();
        
#             let response =
#                 format!("{status_line}\r\nContent-Length: {length}\r\n\r\n{contents}");
        
#             stream.write_all(response.as_bytes()).unwrap();
#         };
#         // TODO: move this to the thread
#         let listener = TcpListener::bind("127.0.0.1:7878").unwrap();

#         for stream in listener.incoming() {
#             let stream = stream.unwrap();

#             println!("Connection established!");
#             handle_connection(stream);
#         }
#     }

#     /* Stop local web server on this device */
#     pub fn server_stop() {
#         // TODO
#     }


# lib_network.py
# Generic network functions
from zeroconf import ServiceBrowser, ServiceListener, Zeroconf, ServiceInfo, ServiceStateChange
import subprocess, random, string, socket


class MhNetworkDeviceData:
    def __init__(self, name, hostname, ipaddr, resolutions, icon, supported_codecs) -> None:
        self.name = name
        self.hostname = hostname
        self.ipaddr = ipaddr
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
        self.browser.cancel()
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
                        icon = props[b"mh_device_icon"].decode("utf-8")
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
                "mh_device_icon": self.data.icon,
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
    
