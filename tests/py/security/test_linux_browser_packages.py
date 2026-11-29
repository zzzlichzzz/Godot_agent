"""Desktop dependency setup: the reported Mint 22.1/driver 114 case and its trust boundary."""
from python.substrate.llm.browser import linux_packages as pkg


def mint(monkeypatch):
    monkeypatch.setattr(pkg, '_release', lambda: {'ID':'linuxmint', 'VERSION_ID':'22.1', 'UBUNTU_CODENAME':'noble'})
    monkeypatch.setattr(pkg, '_executable', lambda path: path in ('/usr/bin/apt-get','/usr/bin/pkexec'))
    for key in (pkg.CHROME, pkg.DRIVER): monkeypatch.delenv(key, raising=False)


def test_mint_missing_chromium_uses_only_its_native_package_then_rechecks(monkeypatch):
    mint(monkeypatch)
    assert pkg.offer() == 'mint22'
    seen = []
    def install(argv, **kwargs):
        seen.append(argv)
        assert kwargs['cwd'] == '/' and kwargs['env']['PATH'] == '/usr/bin:/bin'
        monkeypatch.setattr(pkg, 'system_pair', lambda: ('/usr/bin/chromium','/usr/bin/chromedriver'))
        return 0
    monkeypatch.setattr(pkg.subprocess, 'call', install)
    assert pkg.install('mint22') == 0
    assert seen == [['/usr/bin/pkexec','--disable-internal-agent','/usr/bin/apt-get','--assume-yes','--no-remove','install','chromium']]
    assert pkg.install('mint22') == 0 and len(seen) == 1


def test_refuse_other_distro_arbitrary_arguments_and_explicit_paths(monkeypatch):
    mint(monkeypatch)
    monkeypatch.setattr(pkg.subprocess,'call',lambda *a, **k: (_ for _ in ()).throw(AssertionError('unexpected process')))
    for key in ('debian','mint22;other','--allow-unauthenticated'): assert pkg.install(key) != 0
    monkeypatch.setenv(pkg.DRIVER, '/custom/driver')
    assert not pkg.offer() and pkg.install('mint22') != 0
    monkeypatch.delenv(pkg.DRIVER)
    for release in ({'ID':'ubuntu','ID_LIKE':'debian'}, {'ID':'linuxmint','VERSION_ID':'6'}, {}):
        monkeypatch.setattr(pkg,'_release',lambda: release)
        assert not pkg.offer() and pkg.install('mint22') != 0


def test_cancel_or_unsuccessful_install_is_not_success(monkeypatch):
    mint(monkeypatch)
    for status in (126,127,100,0):
        monkeypatch.setattr(pkg.subprocess,'call',lambda *a, **k: status)
        assert pkg.install('mint22') == (126 if status == 126 else 1)


def test_retry_prefers_mint_pair_over_driver_114_without_server_restart(monkeypatch):
    mint(monkeypatch)
    legacy = '/usr/local/bin/chromedriver'
    installed = {'/usr/bin/apt-get', '/usr/bin/pkexec', legacy}
    monkeypatch.setattr(pkg, '_executable', installed.__contains__)
    monkeypatch.setattr(pkg.shutil, 'which', lambda name: legacy)
    assert pkg.offer() == 'mint22' and pkg.browser_paths()[1] == legacy
    installed.update(('/usr/bin/chromium', '/usr/bin/chromedriver'))
    versions = {'/usr/bin/chromium': b'Chromium 158.0.8127.88',
                '/usr/bin/chromedriver': b'ChromeDriver 158.0.8127.88 (build)',
                legacy: b'ChromeDriver 114.0.5735.90 (build)'}
    monkeypatch.setattr(pkg.subprocess, 'check_output', lambda argv, **kw: versions[argv[0]])
    assert pkg.browser_paths() == ('/usr/bin/chromium', '/usr/bin/chromedriver') and pkg.offer() is None
    versions['/usr/bin/chromedriver'] = versions[legacy]
    assert pkg.offer() == 'mint22'


def test_debian_selects_the_native_driver_package(monkeypatch):
    mint(monkeypatch)
    monkeypatch.setattr(pkg, '_release', lambda: {'ID':'debian'})
    assert pkg.DependencyError('missing driver').browser_setup == {'id':'debian', 'packages':'chromium chromium-driver'}


def test_check_reports_why_the_install_button_is_unavailable_without_installing(monkeypatch):
    mint(monkeypatch)
    monkeypatch.setattr(pkg.subprocess, 'call', lambda *a, **kw: (_ for _ in ()).throw(AssertionError('install during check')))
    monkeypatch.setattr(pkg, '_executable', lambda path: path == '/usr/bin/apt-get')
    assert pkg.check() == pkg.Check.NO_TOOLS and pkg.offer() is None
    monkeypatch.setenv(pkg.DRIVER, '/explicit/driver')
    assert pkg.check() == pkg.Check.CUSTOM and pkg.offer() is None
    monkeypatch.delenv(pkg.DRIVER)
    monkeypatch.setattr(pkg, '_release', lambda: {'ID':'ubuntu'})
    assert pkg.check() == pkg.Check.UNSUPPORTED
    monkeypatch.setattr(pkg.Path, 'is_file', lambda self: self.name == '.flatpak-info')
    assert pkg.check() == pkg.Check.FLATPAK and pkg.offer() is None
