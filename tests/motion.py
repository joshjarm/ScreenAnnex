"""Display a moving frame counter only on a new ScreenAnnex virtual output."""

import time

import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Gdk', '4.0')
from gi.repository import Gdk, Gtk, GLib

NAME = 'Virtual-virtual-xdp-kde-io.github.joshjarm.ScreenAnnex'
loop = GLib.MainLoop()
monitors = Gdk.Display.get_default().get_monitors()
existing = set(monitors)
window = Gtk.Window(title="ScreenAnnex refresh test", focusable=False)
window.set_decorated(False)
label = Gtk.Label()
window.set_child(label)
count = 0


def tick(widget, clock, monitor):
    global count
    if not monitor.is_valid():
        window.destroy()
        loop.quit()
        return False
    count += 1
    widget.set_markup(f'<span size="48000">ScreenAnnex   {count:05}</span>')
    widget.set_margin_start(2 * abs(200 - count % 400))
    if count % 240 == 0:
        print(f'Output {monitor.get_refresh_rate()/1000:g} Hz, '
              f'GTK {count/(time.monotonic()-start):.1f} ticks/s', flush=True)
    return True


def wait_for_monitor():
    global start
    for monitor in monitors:
        if monitor in existing or monitor.get_connector() != NAME:
            continue
        window.fullscreen_on_monitor(monitor)
        label.add_tick_callback(tick, monitor)
        window.present()
        start = time.monotonic()
        return False
    return True


GLib.timeout_add(250, wait_for_monitor)
GLib.timeout_add_seconds(61, loop.quit)
loop.run()
window.destroy()
