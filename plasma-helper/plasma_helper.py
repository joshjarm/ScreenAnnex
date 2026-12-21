#!/usr/bin/python3
"""Optional Plasma user-session service. Only ScreenAnnex virtual outputs."""

import json
import re
import subprocess
from uuid import UUID

from gi.repository import Gio, GLib

BUS = 'io.github.joshjarm.ScreenAnnex.Plasma'
PATH = '/io/github/joshjarm/ScreenAnnex/Plasma'
INTERFACE = f'''<node><interface name="{BUS}1">
  <method name="SetVirtualMode">
    <arg type="s" direction="in" name="output"/>
    <arg type="u" direction="in" name="width"/>
    <arg type="u" direction="in" name="height"/>
    <arg type="u" direction="in" name="millihz"/>
    <arg type="u" direction="out" name="actual_width"/>
    <arg type="u" direction="out" name="actual_height"/>
    <arg type="u" direction="out" name="actual_millihz"/>
  </method>
</interface></node>'''


def doctor(argument):
    return subprocess.run(['/usr/bin/kscreen-doctor', argument], capture_output=True,
                          text=True, check=True, timeout=1.5).stdout


def read_output(name, expected_id=None):
    outputs = json.loads(doctor('-j'))['outputs']
    matches = [o for o in outputs if o['name'] == name and o.get('enabled', True) and o['connected']]
    if len(matches) != 1:
        raise ValueError('Cannot identify one active ScreenAnnex output.')
    output = matches[0]
    if not isinstance(output['id'], int) or expected_id not in (None, output['id']):
        raise ValueError('Display configuration changed.')
    return output


def output_uuid(name):
    # Numeric IDs are reassigned on hotplug. A dotted application ID
    # cannot be passed as a name because kscreen-doctor splits on dots.
    snapshot = re.sub(r'\x1b\[[0-9;]*m', '', doctor('-o'))
    keys = [fields[3] for line in snapshot.splitlines()
            if len(fields := line.split()) == 4 and fields[0] == 'Output:' and fields[2] == name]
    if len(keys) != 1 or not UUID(keys[0]).int:
        raise ValueError('ScreenAnnex output has no unique UUID.')
    return keys[0]


def mode_values(mode):
    return (mode['size']['width'], mode['size']['height'], round(mode['refreshRate'] * 1000))


def set_mode(name, width, height, millihz):
    if not re.fullmatch(r'Virtual-virtual-xdp-kde-io\.github\.joshjarm\.ScreenAnnex(-[0-9]+)?', name):
        raise ValueError('Refusing to modify another display.')
    if not (200 <= width <= 8192 and 200 <= height <= 8192 and 29500 <= millihz <= 144500):
        raise ValueError('Unsupported virtual monitor mode.')

    def matches(mode):
        w, h, hz = mode_values(mode)
        return (w, h) == (width, height) and abs(hz - millihz) <= 500

    output = read_output(name)
    number = output['id']
    key = output_uuid(name)
    if not any(matches(mode) for mode in output['modes']):
        doctor(f'output.{key}.addCustomMode.{width}.{height}.{millihz}.reduced')
        output = read_output(name, number)
    mode = next((m for m in output['modes'] if matches(m)), None)
    if mode is None or not str(mode['id']).isdigit():
        raise ValueError('Requested mode unavailable in Plasma.')
    if mode['id'] != output['currentModeId']:
        doctor(f"output.{key}.mode.{mode['id']}")
        output = read_output(name, number)
    active = next(m for m in output['modes'] if m['id'] == output['currentModeId'])
    if not matches(active):
        raise ValueError('Plasma did not activate the requested mode.')
    return mode_values(active)


def main():
    loop = GLib.MainLoop()
    info = Gio.DBusNodeInfo.new_for_xml(INTERFACE)
    timer = None

    def reset_timeout():
        nonlocal timer
        if timer:
            GLib.source_remove(timer)
        timer = GLib.timeout_add_seconds(30, loop.quit)

    def handle(bus, sender, path, interface, method, params, invocation):
        reset_timeout()
        try:
            mode = set_mode(*params.unpack())
            invocation.return_value(GLib.Variant('(uuu)', mode))
        except Exception as exc:
            invocation.return_dbus_error(BUS + '.ModeError', str(exc) or 'No active mode.')

    def register(bus, name):
        bus.register_object(PATH, info.interfaces[0], handle)
        reset_timeout()

    Gio.bus_own_name(Gio.BusType.SESSION, BUS, Gio.BusNameOwnerFlags.NONE,
                     register, None, lambda *_: loop.quit())
    loop.run()


if __name__ == '__main__':
    main()
