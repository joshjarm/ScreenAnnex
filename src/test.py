from libmh_dbus import DBusStreamer, GstWidget

from gi.repository import GLib

dbus_device = DBusStreamer()
dbus_device.start_stream("127.0.0.1", 400, 400)

loop = GLib.MainLoop()

try:
    loop.run()
except KeyboardInterrupt:
    print("interrupted")
    dbus_device.stop_stream()
    
