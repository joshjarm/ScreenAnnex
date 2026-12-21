"""Receiver widget and its complete GStreamer pipeline."""

import gi
gi.require_version('Gst', '1.0')
gi.require_version('Gtk', '4.0')
from gi.repository import Gst, Gtk, GLib
from time import monotonic

from .libpipeline import PipelineService
from .mh_error_dialogs import MhErrorDialogs


class GstMirrorWidget(Gtk.Box):
    def __init__(self, port_sink, parent_window):
        super().__init__(hexpand=True, vexpand=True)
        self.parent_window = parent_window
        service = PipelineService()
        media = service.create_sink_pipeline(port_sink)
        sink = Gst.ElementFactory.make(service.find_sink(), 'sink')
        if not sink:
            raise RuntimeError('Could not initialize the video sink.')
        self.pipeline = Gst.Pipeline.new(None)
        self.pipeline.add(media)
        self.pipeline.add(sink)
        if not media.link(sink):
            raise RuntimeError('Could not connect the decoder to the video sink.')
        if sink.find_property('paintable'):
            widget = Gtk.Picture.new_for_paintable(sink.props.paintable)
            widget.set_content_fit(Gtk.ContentFit.CONTAIN)
        else:
            widget = sink.props.widget
        widget.set_hexpand(True)
        widget.set_vexpand(True)
        widget.add_css_class('mirror-widget')
        self.append(widget)
        self.timer = 0
        bus = self.pipeline.get_bus()
        bus.add_signal_watch()
        self.handler = bus.connect('message', self._message)
        if self.pipeline.set_state(Gst.State.PLAYING) == Gst.StateChangeReturn.FAILURE:
            self.stop()
            raise RuntimeError('Could not start video reception. Check the port and decoder.')
        self.last_time, self.last_count = monotonic(), 0
        self.last_lost = self.last_pushed = 0
        if self.pipeline.get_by_name('decoded'):
            self.timer = GLib.timeout_add_seconds(2, self._stats)

    def _stats(self):
        count = self.pipeline.get_by_name('decoded').props.stats.get_value('num-buffers')
        now = monotonic()
        fps = (count - self.last_count) / (now - self.last_time)
        self.last_time, self.last_count = now, count
        jitter = self.pipeline.get_by_name('jitter')
        network = ''
        if jitter:
            stats = jitter.props.stats
            lost = stats.get_value('num-lost')
            pushed = stats.get_value('num-pushed')
            missing = lost - self.last_lost
            received = pushed - self.last_pushed
            self.last_lost, self.last_pushed = lost, pushed
            if missing or received:
                network = f'{missing} of {missing + received} RTP packets lost'
                if missing and not fps:
                    network += ' · Try a lower sender bitrate'
            else:
                network = 'No new video packets'
        self.parent_window.update_receiver_status(fps, network)
        return True

    def _message(self, bus, message):
        if message.type in (Gst.MessageType.ERROR, Gst.MessageType.EOS):
            self.parent_window.switch_role_cb(None)
            if message.type == Gst.MessageType.ERROR:
                error, debug = message.parse_error()
                print(debug)
                MhErrorDialogs(self.parent_window).pipeline_error(error.message)

    def stop(self):
        if self.pipeline:
            if self.timer:
                GLib.source_remove(self.timer)
            bus = self.pipeline.get_bus()
            bus.disconnect(self.handler)
            bus.remove_signal_watch()
            self.pipeline.set_state(Gst.State.NULL)
            self.pipeline = None
