"""Exercise the packaged GTK player, preferences and receiver teardown."""

import os
import sys
from unittest.mock import Mock, patch

os.environ['GSETTINGS_BACKEND'] = 'memory'
os.environ['XDG_CURRENT_DESKTOP'] = 'KDE'
from gi.repository import GLib, Gio

Gio.resources_register(Gio.Resource.load('/app/share/screenannex/screenannex.gresource'))
from screenannex.mh_application import ScreenAnnexApplication, MhPreferencesWindow, MirrorService
from screenannex.mh_teleport_dialog import MhTeleportDialog
from screenannex.libpipeline import Gst
from screenannex.libmirror import Session
from gi.repository import Adw, Gtk


def active_dialog(kind):
    dialogs = [w for w in Gtk.Window.list_toplevels() if isinstance(w, kind) and w.get_visible()]
    assert len(dialogs) == 1, dialogs
    return dialogs[0]


def check_manual(app, window, service):
    with patch.object(service, 'start_stream') as start:
        app.activate_action('connect-manually', None)
        dialog = active_dialog(MhTeleportDialog)
        dialog.host_entry.set_text('127.0.0.1')
        dialog.port_entry.set_text('6902')
        dialog.resolution.set_text('2560x1440')
        dialog.refresh.set_text('144')
        for field, value in [(dialog.port_entry, '65536'), (dialog.host_entry, ''),
                             (dialog.resolution, '2560x0'), (dialog.refresh, 'oops')]:
            previous = field.get_text()
            field.set_text(value)
            dialog.connect_button.emit('clicked')
            assert field.has_css_class('error')
            start.assert_not_called()
            field.set_text(previous)
        dialog.connect_button.emit('clicked')
        device = app.net_service.device_list['127.0.0.1:6902']
        start.assert_called_once_with(device, 2560, 1440, refresh=144)
        start.reset_mock()
        device.refresh_millihz = 119880
        window.start_device(device)
        start.assert_not_called()
        active_dialog(Adw.MessageDialog).close()
        start.assert_not_called()
        window.start_device(device)
        prompt = active_dialog(Adw.MessageDialog)
        prompt.emit('response', 'match')
        prompt.destroy()
        start.assert_called_once_with(device, 2560, 1440, refresh=120)
        print('Manual connection, validation and refresh confirmation passed.')

        start.reset_mock()
        session = Session(Mock(), device=device)
        key = (device.ips[0], device.port)
        other = Mock()
        service.sessions[key] = session
        service.sessions[('127.0.0.1', 6903)] = other
        window._lower_rate(session, 59.94)
        prompt = active_dialog(Adw.MessageDialog)
        start.assert_not_called()
        prompt.emit('response', 'match')
        prompt.destroy()
        start.assert_called_once_with(device, 2560, 1440, refresh=60)
        other.close.assert_not_called()
        start.reset_mock()
        window._lower_rate(session, 59.94)
        prompt = active_dialog(Adw.MessageDialog)
        service.stop_stream(*key)
        prompt.emit('response', 'match')
        prompt.destroy()
        start.assert_not_called()
        other.close.assert_not_called()
        service.stop_all_streams()
        print('Per-display retry and stale prompt checks passed.')


def check():
    service = MirrorService()
    net = Mock(device_list={})
    net.get_iface_ips.return_value = ['127.0.0.1']
    net.data.resolutions = ['1280x720']
    net.data.refresh_millihz = 60000
    app = ScreenAnnexApplication(net, service, 0, False, 'test-version')
    app.register()
    app.activate()
    window = app.props.active_window
    assert window.get_title() == 'ScreenAnnex'
    app.activate_action('about', None)
    about = window.get_visible_dialog()
    assert isinstance(about, Adw.AboutDialog)
    assert about.get_version() == 'test-version'
    assert about.get_application_icon() == app.get_application_id()
    assert about.get_issue_url() == 'https://github.com/joshjarm/ScreenAnnex/issues'
    about.force_close()
    check_manual(app, window, service)
    prefs = MhPreferencesWindow(transient_for=window)
    prefs.pref_framerate.props.value = 120
    prefs.pref_desktop_type.set_selected(2)
    assert service.gsettings.get_int('framerate') == 120
    assert service.gsettings.get_string('de-type') == 'portal'
    prefs.destroy()
    window.switch_role_cb(None)
    assert window.player
    pipe = window.player.pipeline
    port = pipe.get_by_name('receiver').props.port
    assert port > 0
    source = ('videotestsrc is-live=true pattern=checkers-8 horizontal-speed=1 ! '
              'video/x-raw,width=1280,height=720,framerate=60/1')
    send = service.pipeline_service.create_sender_pipeline(source, '127.0.0.1', port,
                                                            1280, 720, 60000)
    try:
        send.set_state(Gst.State.PLAYING)
        loop = GLib.MainLoop()
        GLib.timeout_add_seconds(4, loop.quit)
        loop.run()
        picture = window.player.get_first_child()
        paintable = picture.get_paintable()
        print('Paintable dimensions:', paintable.get_intrinsic_width(), paintable.get_intrinsic_height())
        assert paintable.get_intrinsic_width() == 1280
        assert paintable.get_intrinsic_height() == 720
        assert pipe.get_by_name('decoded').props.stats.get_value('num-buffers') > 30
        assert 'RTP packets lost' in window.server_ip_list.get_text()
        window.switch_role_cb(None)
        assert not window.player and pipe.get_state(0)[1] == Gst.State.NULL
        net.mdns_stop_announce.assert_called_once()
        window.close()
    finally:
        send.set_state(Gst.State.NULL)
        app.quit()


if __name__ == '__main__':
    # Exceptions in GTK callbacks normally print a traceback and keep running.
    failures = []

    def record_failure(kind, error, traceback):
        failures.append(error)
        sys.__excepthook__(kind, error, traceback)

    sys.excepthook = record_failure
    check()
    assert not failures, failures
