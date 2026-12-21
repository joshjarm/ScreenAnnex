"""One asynchronous ScreenCast portal session per virtual monitor."""

import os
import uuid

from gi.repository import Gio, GLib

DESKTOP = 'org.freedesktop.portal.Desktop'
ROOT = '/org/freedesktop/portal/desktop'
CAST = 'org.freedesktop.portal.ScreenCast'
REQUEST = 'org.freedesktop.portal.Request'
SESSION = 'org.freedesktop.portal.Session'
HELPER = 'io.github.joshjarm.ScreenAnnex.Plasma'
HELPER_PATH = '/io/github/joshjarm/ScreenAnnex/Plasma'
VIRTUAL = 4
EMBEDDED = 2
FLAGS = Gio.DBusCallFlags.NONE


def token():
    return 'mh_' + uuid.uuid4().hex


def source_options(properties):
    if not properties.get('AvailableSourceTypes', 0) & VIRTUAL:
        raise RuntimeError('The desktop portal does not advertise virtual monitors. '
                           'On Plasma, check the Wayland session and xdg-desktop-portal-kde.')
    if not properties.get('AvailableCursorModes', 0) & EMBEDDED:
        raise RuntimeError('The desktop cannot include the pointer in this stream.')
    return {'types': GLib.Variant('u', VIRTUAL),
            'multiple': GLib.Variant('b', False),
            'cursor_mode': GLib.Variant('u', EMBEDDED)}


class PortalCapture:
    def __init__(self, bus, ready, ended):
        self.bus = bus
        self.ready = ready
        self.ended = ended
        self.pending = self.session = self.fd = None
        self.output = ''
        self.actual_mode = None
        self.response_id = self.closed_id = self.owner_id = 0
        self.cancel = Gio.Cancellable()
        self.sender = bus.get_unique_name()[1:].replace('.', '_')

    def start(self, width, height, millihz):
        self.mode = (width, height, millihz)
        self.owner_id = self.bus.signal_subscribe(
            'org.freedesktop.DBus', 'org.freedesktop.DBus', 'NameOwnerChanged',
            '/org/freedesktop/DBus', DESKTOP, Gio.DBusSignalFlags.NONE,
            self._owner_changed)
        self.bus.call(DESKTOP, ROOT, 'org.freedesktop.DBus.Properties', 'GetAll',
                      GLib.Variant('(s)', (CAST,)), None, FLAGS, 5000, self.cancel,
                      self._properties)

    def _owner_changed(self, bus, sender, path, interface, signal, params):
        if params.unpack()[1]:
            self.ended('The desktop portal restarted.')

    def _properties(self, bus, result):
        try:
            properties, = bus.call_finish(result).unpack()
            if self.cancel.is_cancelled():
                return
            self.options = source_options(properties)
            self._request('CreateSession', (), {
                'session_handle_token': GLib.Variant('s', token())})
        except Exception as exc:
            self._error(exc)

    def _error(self, exc):
        if not self.cancel.is_cancelled():
            self.ended(str(exc))

    def _request(self, method, args, options):
        # Install the match before issuing the call. Fast backends may send
        # Response before Gio dispatches the method completion callback.
        ident = token()
        self.pending = f'{ROOT}/request/{self.sender}/{ident}'
        self.response_id = self.bus.signal_subscribe(
            DESKTOP, REQUEST, 'Response', self.pending, None,
            Gio.DBusSignalFlags.NONE, self._response, method)
        signature = {'CreateSession': '(a{sv})', 'SelectSources': '(oa{sv})',
                     'Start': '(osa{sv})'}[method]
        options = dict(options, handle_token=GLib.Variant('s', ident))
        self.bus.call(DESKTOP, ROOT, CAST, method,
                      GLib.Variant(signature, (*args, options)), None, FLAGS,
                      10000, self.cancel, self._requested, self.pending)

    def _requested(self, bus, result, expected):
        try:
            path, = bus.call_finish(result).unpack()
            if self.pending == expected and path != expected:
                self._close_path(path, REQUEST)
                raise RuntimeError('Unexpected portal request handle.')
        except (GLib.Error, RuntimeError) as exc:
            self._error(exc)

    def _response(self, bus, sender, path, interface, signal, parameters, method):
        if self.pending != path:
            return
        bus.signal_unsubscribe(self.response_id)
        self.response_id = 0
        self.pending = None
        code, data = parameters.unpack()
        if code:
            self.ended(None if code == 1 else f'The desktop portal declined {method}.')
            return
        try:
            if method == 'CreateSession':
                self.session = data['session_handle']
                self.closed_id = bus.signal_subscribe(
                    DESKTOP, SESSION, 'Closed', self.session, None,
                    Gio.DBusSignalFlags.NONE, self._closed)
                self._request('SelectSources', (self.session,), self.options)
            elif method == 'SelectSources':
                self._request('Start', (self.session, ''), {})
            else:
                (self.node, props), = data['streams']
                if props.get('source_type') != VIRTUAL:
                    raise RuntimeError('Only a new virtual monitor can be shared.')
                self.serial = props.get('pipewire-serial') or None
                self.output = props.get('mapping_id', '')
                if self.output.startswith('Virtual-virtual-xdp-kde-'):
                    bus.call(HELPER, HELPER_PATH, HELPER + '1', 'SetVirtualMode',
                             GLib.Variant('(suuu)', (self.output, *self.mode)),
                             GLib.VariantType.new('(uuu)'), FLAGS, 8000,
                             self.cancel, self._configured)
                else:
                    self._open()
        except Exception as exc:
            self._error(exc)

    def _configured(self, bus, result):
        try:
            self.actual_mode = bus.call_finish(result).unpack()
            print('Plasma virtual mode (width, height, mHz):', self.actual_mode)
        except GLib.Error as exc:
            print('Automatic Plasma mode selection unavailable:', exc.message)
        if not self.cancel.is_cancelled():
            self._open()

    def _open(self):
        self.bus.call_with_unix_fd_list(
            DESKTOP, ROOT, CAST, 'OpenPipeWireRemote',
            GLib.Variant('(oa{sv})', (self.session, {})),
            GLib.VariantType.new('(h)'), FLAGS, 5000, None, self.cancel,
            self._opened)

    def _opened(self, bus, result):
        try:
            reply, descriptors = bus.call_with_unix_fd_list_finish(result)
            if self.cancel.is_cancelled():
                return
            self.fd = descriptors.get(reply.unpack()[0])
            self.ready(self.node, self.fd, self.serial)
        except Exception as exc:
            self._error(exc)

    def _closed(self, *args):
        self.session = None
        self.ended(None)

    def _close_path(self, path, interface):
        self.bus.call(DESKTOP, path, interface, 'Close', None, None,
                      Gio.DBusCallFlags.NO_AUTO_START, 2000, None, None)

    def close(self):
        if self.cancel.is_cancelled():
            return
        self.cancel.cancel()
        for subscription in (self.response_id, self.closed_id, self.owner_id):
            if subscription:
                self.bus.signal_unsubscribe(subscription)
        if self.pending:
            self._close_path(self.pending, REQUEST)
            self.pending = None
        if self.session:
            self._close_path(self.session, SESSION)
            self.session = None
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None
