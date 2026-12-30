import socket
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from service_core import (Config, Service, ServiceRunner, default_config,
                          duplicate_ports, load_config, port_open, save_config)


def test_presets():
    cfg = default_config()
    names = [s.name for s in cfg.services]
    assert names == ["固定資産簿価管理", "図書館ESL", "ネットスーパー管理画面",
                     "脆弱性管理", "ASP商材管理"]
    assert all(not s.autostart and not s.show_console for s in cfg.services)
    assert cfg.resident is True


def test_config_roundtrip(tmp_path):
    cfg = default_config()
    cfg.services[0].directory = r"C:\services\fixed-assets"
    cfg.services[0].port = 3400
    cfg.services[0].autostart = True
    cfg.services[1].show_console = True
    cfg.start_with_windows = True
    path = tmp_path / "services.json"
    save_config(cfg, path)
    loaded = load_config(path)
    assert loaded.services[0].port == 3400
    assert loaded.services[0].autostart is True
    assert loaded.services[1].show_console is True
    assert loaded.start_with_windows is True


def test_first_run_creates_presets(tmp_path):
    path = tmp_path / "services.json"
    cfg = load_config(path)
    assert path.exists()
    assert len(cfg.services) == 5


def test_url_and_validation():
    s = Service(name="x", port=8080, url_path="admin")
    assert s.url == "http://localhost:8080/admin"
    assert Service(name="").validate()
    assert Service(name="x", port=70000).validate()
    assert Service(name="x", port=0).validate() == []


def test_duplicate_ports():
    services = [Service(name="a", port=3000), Service(name="b", port=3000),
                Service(name="c", port=3001), Service(name="d", port=0),
                Service(name="e", port=0)]
    assert duplicate_ports(services) == {3000: ["a", "b"]}


def test_port_open_and_status(tmp_path):
    with socket.socket() as srv:
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        port = srv.getsockname()[1]
        assert port_open(port) is True
        runner = ServiceRunner(log_dir=tmp_path)
        assert runner.status(Service(name="x", port=port)) == "running"
    assert port_open(port) is False
    assert runner.status(Service(name="x", port=port)) == "stopped"
    assert runner.status(Service(name="x", port=0)) == "unknown"


def test_start_requires_directory(tmp_path):
    runner = ServiceRunner(log_dir=tmp_path)
    ok, msg = runner.start(Service(name="x", directory=""))
    assert ok is False and "ディレクトリ" in msg
    ok, _ = runner.start(Service(name="x", directory=str(tmp_path / "nope")))
    assert ok is False


def test_start_stop_real_process(tmp_path):
    # A tiny HTTP server as a stand-in service (hidden console + log).
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    service = Service(
        name="dummy", directory=str(tmp_path), port=port,
        command=f'"{sys.executable}" -m http.server {port} --bind 127.0.0.1')
    runner = ServiceRunner(log_dir=tmp_path / "logs")
    ok, msg = runner.start(service)
    assert ok, msg
    try:
        assert runner.wait_running(service, timeout=15)
        assert runner.status(service) == "running"
        # Starting again is a no-op.
        ok, _ = runner.start(service)
        assert ok
    finally:
        ok, msg = runner.stop(service)
    assert ok, msg
    assert runner.status(service) == "stopped"
    assert runner.log_path(service).exists()
