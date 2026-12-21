pkgdatadir = join_paths(get_option('prefix'), get_option('datadir'), meson.project_name())
moduledir = join_paths(pkgdatadir, 'screenannex')
gnome = import('gnome')

gnome.compile_resources('screenannex',
  'screenannex.gresource.xml',
  gresource_bundle: true,
  install: true,
  install_dir: pkgdatadir,
)

python = import('python')

conf = configuration_data()
conf.set('PYTHON', python.find_installation('python3').full_path())
conf.set('VERSION', meson.project_version())
conf.set('localedir', join_paths(get_option('prefix'), get_option('localedir')))
conf.set('pkgdatadir', pkgdatadir)

configure_file(
  input: 'screenannex.in',
  output: 'screenannex',
  configuration: conf,
  install: true,
  install_dir: get_option('bindir'),
  install_mode: 'r-xr-xr-x'
)

screenannex_sources = [
  '__init__.py',
  'libcast.py',
  'libmirror.py',
  'libportal.py',
  'libpipeline.py',
  'mh_application.py',
  'mh_cli.py',
  'mh_device_item.py',
  'mh_error_dialogs.py',
  'mh_player.py',
  'mh_prefs_window.py',
  'mh_teleport_dialog.py',
  'mh_window.py',
]

install_data(screenannex_sources, install_dir: moduledir)
