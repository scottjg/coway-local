import asyncio
import json
import logging
import ssl
import time
from dataclasses import replace

import aiohttp
import pytest

from custom_components.coway_local import service as service_module
from custom_components.coway_local.broker import topic
from custom_components.coway_local.const import SETTINGS
from custom_components.coway_local.service import LocalService, ServerConfig, local_serial

from .conftest import Fan, SilentFan, enroll, eventually, tls_connection


async def test_setup_token_is_bound_to_one_mac_on_first_enrollment(service):
    pairing = service.begin_pairing()
    bundle = service.setup_bundle(pairing)
    assert pairing.serial is None and pairing.mac is None
    tls = await asyncio.to_thread(ssl.create_default_context, cafile=service.root / "ca.pem")
    url = bundle["certSvrUrl"] + "/VGVzdCBmYW4"
    async with aiohttp.ClientSession(connector=aiohttp.TCPConnector(ssl=tls)) as client:
        for serial, mac in (("PRINTEDSERIAL00001", "001122334455"), ("../bad", "bad")):
            async with client.post(
                url, json={"certToken": pairing.token, "serial": serial, "macAddr": mac}
            ) as response:
                assert response.status == 403
        assert pairing.serial is None and not service.devices

        async def claim(mac):
            async with client.post(
                url, json={"certToken": pairing.token, "serial": local_serial(mac), "macAddr": mac}
            ) as response:
                return response.status

        # Two devices racing to use one token must never both be enrolled.
        statuses = await asyncio.gather(claim("001122334455"), claim("001122334466"))
        assert sorted(statuses) == [200, 403]
        assert len(service.devices) == 1
        assert pairing.serial == local_serial(pairing.mac)
        assert service.devices[pairing.serial]["mac"] == pairing.mac


async def test_new_claim_for_same_fan_revokes_old_setup_capability(service):
    first, _ = await enroll(service)
    second = service.begin_pairing()
    await enroll(service, pairing=second)
    assert second.serial == first.serial == "LOCAL0001122334455"
    assert first.token not in service.pairings
    assert first.download not in service.downloads
    assert second.token in service.pairings
    assert len(service.devices) == 1


async def test_enrollment_is_temporary_and_https_only(service):
    pairing, payload = await enroll(service)
    tls = await asyncio.to_thread(ssl.create_default_context, cafile=service.root / "ca.pem")
    async with aiohttp.ClientSession(connector=aiohttp.TCPConnector(ssl=tls)) as client:
        async with client.get(service.setup_bundle(pairing)["caUrl"]) as response:
            assert response.status == 200
        url = payload["certSvrUrl"]
        for body in (
            {},
            [],
            {"certToken": "wrong"},
            {"certToken": pairing.token, "serial": "OTHER00001", "macAddr": "001122334455"},
            {"certToken": pairing.token, "serial": pairing.serial, "macAddr": "001122334466"},
        ):
            async with client.post(url, json=body) as response:
                assert response.status == 403
        http_base = f"http://127.0.0.1:{service.config.http_port}"
        async with client.post(http_base + "/n/VGVzdCBmYW4", json={}) as response:
            assert response.status == 404
        async with client.get(
            payload["privateUrl"].replace(
                f"https://127.0.0.1:{service.config.https_port}", http_base
            )
        ) as response:
            assert response.status == 404
        pairing.expires = time.time() - 1
        async with client.get(payload["privateUrl"]) as response:
            assert response.status == 404
        async with client.post(
            url,
            json={
                "certToken": pairing.token,
                "serial": pairing.serial,
                "macAddr": pairing.mac,
            },
        ) as response:
            assert response.status == 403


async def test_certificate_server_replies_in_compact_json(service):
    # The hotspot-setup AP-1720G (02F9R) rejects a reply written with spaces.
    pairing = service.begin_pairing()
    tls = await asyncio.to_thread(ssl.create_default_context, cafile=service.root / "ca.pem")
    url = service.setup_bundle(pairing)["certSvrUrl"] + "/VGVzdCBmYW4"
    mac = "001122334455"
    async with aiohttp.ClientSession(connector=aiohttp.TCPConnector(ssl=tls)) as client:
        for body, status in (
            ({}, 403),
            ({"certToken": pairing.token, "serial": local_serial(mac), "macAddr": mac}, 200),
        ):
            async with client.post(url, json=body) as response:
                assert response.status == status
                text = await response.text()
            assert text == json.dumps(json.loads(text), separators=(",", ":"))
            assert ('"success":true' if status == 200 else '"success":false') in text


async def test_fan_commands_reserved_events_and_acknowledgements(service, fan):
    assert service.states[fan.serial].online
    assert not service.pairings and not service.downloads
    for setting, (_, _, values) in SETTINGS.items():
        for value in values:
            await service.set(fan.serial, setting, value)
    assert service.states[fan.serial].prefilter_cycle == 224
    assert service.states[fan.serial].settings["000A"] == 3
    request = fan.messages.get_nowait()
    assert len(request["header"]["requestId"]) == 16
    for denied in ("#", "$aws/#", topic("MControl", "OTHER00001"), topic("BEvent", fan.serial)):
        await asyncio.to_thread(fan.subscribe, denied, False)
    fan.respond = False
    with pytest.raises(TimeoutError):
        await service.command(fan.serial, timeout=0.15)
    assert not service.pending
    await asyncio.to_thread(fan.close)
    await eventually(lambda: not service.states[fan.serial].online)
    with pytest.raises(ConnectionError):
        await service.command(fan.serial)


async def test_identity_cannot_impersonate_or_evict_another_fan(service, fan):
    await enroll(service, "LOCAL0001122334466", "001122334466")
    impostor = await asyncio.to_thread(
        Fan, service.root, service.config.mqtt_port, fan.serial, "LOCAL0001122334466"
    )
    try:
        await asyncio.to_thread(impostor.open, False)
        await asyncio.sleep(0.15)
        assert impostor.connections.empty()
        assert service.states[fan.serial].online
        await service.set(fan.serial, "speed", "2")
    finally:
        await asyncio.to_thread(impostor.close)
    other = await asyncio.to_thread(
        Fan, service.root, service.config.mqtt_port, "LOCAL0001122334466"
    )
    try:
        await asyncio.to_thread(other.open)
        await eventually(lambda: bool(service.states[other.serial].settings))
        await service.set(other.serial, "speed", "3")
        assert service.states[fan.serial].settings["0003"] == 2
        assert service.states[other.serial].settings["0003"] == 3
        await asyncio.gather(
            service.set(fan.serial, "prefilter_cycle", "2 weeks"),
            service.set(other.serial, "prefilter_cycle", "4 weeks"),
        )
        saved = json.loads((service.root / "devices.json").read_text())["devices"]
        assert saved[fan.serial]["prefilter_cycle"] == 112
        assert saved[other.serial]["prefilter_cycle"] == 224
    finally:
        await asyncio.to_thread(other.close)


async def test_missing_certificate_rejected(service):
    context = await asyncio.to_thread(ssl.create_default_context, cafile=service.root / "ca.pem")
    context.maximum_version = ssl.TLSVersion.TLSv1_2
    with pytest.raises((ConnectionError, ssl.SSLError)):
        await asyncio.open_connection("127.0.0.1", service.config.mqtt_port, ssl=context)


async def test_wrong_direction_publications_are_dropped(service, fan):
    original = service.states[fan.serial].settings["0003"]
    forged = json.dumps(
        {
            "header": {"prodId": fan.serial, "API_NO": "A1010"},
            "attributes": {"A1010.0003": 3},
        }
    )
    for denied in (
        topic("MControl", fan.serial),
        topic("BEvent", "LOCAL0001122334466"),
        topic("MEvent", "LOCAL0001122334466"),
        "$SYS/test",
    ):
        await asyncio.to_thread(fan.publish, denied, forged)
    await asyncio.sleep(0.05)
    assert service.states[fan.serial].settings["0003"] == original
    await service.set(fan.serial, "speed", "2")


async def test_reports_on_mevent_are_accepted(service, fan):
    # The hotspot-setup AP-1720G (02F9R) reports on MEvent instead of BEvent.
    report = {"header": {"prodId": fan.serial, "API_NO": "A1010"}, "attributes": {}}
    for speed in (3, 2):
        report["attributes"] = {"A1010.0003": speed}
        await asyncio.to_thread(fan.publish, topic("MEvent", fan.serial), json.dumps(report))
        await eventually(lambda: service.states[fan.serial].settings["0003"] == speed)


async def test_dropped_publications_are_reported_once_without_identity(service, fan, caplog):
    caplog.set_level(logging.WARNING, logger="custom_components.coway_local.broker")
    for _ in range(3):
        await asyncio.to_thread(fan.publish, topic("MUnknown", fan.serial), "{}")
    # A command round trip shows the broker has handled the publications.
    await service.set(fan.serial, "speed", "2")
    messages = [r.getMessage() for r in caplog.records if r.name.endswith(".broker")]
    assert messages == [
        "Dropped a fan publication on IoCare/MUnknown/002AIR007/<serial>, "
        "which the broker does not accept"
    ]


async def test_diagnostics_include_reports_as_sent(service, fan):
    report = {"A1020.0001": 7, "A1020.0099": 42, "A1020.0100": "text", "other": [1.5, None]}
    await asyncio.to_thread(fan.report, report)
    await eventually(lambda: service.states[fan.serial].reports.get("A1020") == report)
    device = service.diagnostics()["devices"][0]
    assert device["last_reports"]["A1020"] == report
    assert fan.serial not in json.dumps(service.diagnostics())


async def test_reported_attributes_decide_capabilities_and_persist(service, fan):
    serial = fan.serial
    # The status reply has arrived; no measurement report has.
    assert service.reports(serial, "A1010.0007") is True
    assert service.reports(serial, "A1010.0018") is False
    assert service.reports(serial, "A1020.0001") is None
    assert service.reports(serial, "A1010.0018", "A1020.0001") is None
    assert service.light_type(serial) is None

    await asyncio.to_thread(fan.report, {"A1020.0002": "not a number", "bad": 1, 7: 2})
    await eventually(lambda: service.reports(serial, "A1020.0001") is False)
    assert service.reports(serial, "A1020.0002") is True
    assert service.light_type(serial) == "on_off"
    await asyncio.to_thread(fan.report, {"A1020.0007": 100})
    await eventually(lambda: service.light_type(serial) == "levels")

    await service.set_light_type(serial, "on_off")
    with pytest.raises(ValueError):
        await service.set_light_type(serial, "dimmer")
    await asyncio.to_thread(fan.close)
    await service.stop()
    await service.start()
    assert service.light_type(serial) == "on_off"
    assert service.reports(serial, "A1020.0002", "A1020.0001") is True
    await service.set_light_type(serial, None)
    assert service.light_type(serial) == "levels"
    await asyncio.to_thread(fan.open)


async def test_eco_requires_a_valid_mode_report_and_is_remembered_per_fan(service):
    first, _ = await enroll(service)
    other, _ = await enroll(service, mac="001122334466")

    async def report(api, attributes):
        body = {"header": {"prodId": first.serial, "API_NO": api}, "attributes": attributes}
        await service.message(first.serial, topic("BEvent", first.serial), json.dumps(body))

    await report("A1020", {"A1020.0002": 6})
    await report("A1011", {"A1011.0002": 6})
    await report("A1010", {"A1012.0002": 6})
    await report("A1010", {"A1010.0002": "6"})
    await report("A1012", {"A1012.0002": 6.0})
    assert not service.has_reported_eco(first.serial)

    await report("A1010", {"A1010.0002": 6})
    assert service.has_reported_eco(first.serial)
    assert not service.has_reported_eco(other.serial)

    await enroll(service)
    assert service.has_reported_eco(first.serial)
    await service.remove(first.serial)
    await enroll(service)
    assert not service.has_reported_eco(first.serial)


async def test_persistence_reload_and_removal(service, fan):
    ca = (service.root / "ca.pem").read_bytes()
    cert = (service.root / "devices" / f"{fan.serial}.pem").read_bytes()
    await asyncio.to_thread(fan.close)
    await service.stop()
    await service.start()
    assert (service.root / "ca.pem").read_bytes() == ca
    assert (service.root / "devices" / f"{fan.serial}.pem").read_bytes() == cert
    await asyncio.to_thread(fan.open)
    await eventually(lambda: service.states[fan.serial].online)
    await service.set(fan.serial, "speed", "3")
    diagnostics = json.dumps(service.diagnostics())
    assert fan.serial not in diagnostics and "127.0.0.1" not in diagnostics
    assert service.diagnostics()["devices"][0]["last_reports"]
    await service.remove(fan.serial)
    assert not service.devices
    assert not (service.root / "devices" / f"{fan.serial}.key").exists()
    await asyncio.to_thread(fan.close)
    while not fan.connections.empty():
        fan.connections.get_nowait()
    await asyncio.to_thread(fan.open, False)
    await asyncio.sleep(0.05)
    assert fan.connections.empty()
    with pytest.raises(ConnectionError):
        await service.command(fan.serial)


async def test_partial_start_failure_releases_listeners(service, tmp_path):
    failed = LocalService(
        tmp_path / "failure",
        replace(
            service.config, http_port=service.config.https_port, https_port=service.config.http_port
        ),
    )
    with pytest.raises(OSError):
        await failed.start()
    assert not failed.runners and not failed.started
    await service.stop()
    await failed.start()
    await failed.stop()


async def test_reconnect_closes_the_connection_it_replaces(service):
    await enroll(service)
    first = await asyncio.to_thread(SilentFan, service.root, service.config.mqtt_port)
    second = await asyncio.to_thread(SilentFan, service.root, service.config.mqtt_port)
    try:
        assert await asyncio.to_thread(first.closed.wait, 4)
        assert not second.closed.is_set()
        (listener,) = service.broker._servers.values()
        await eventually(lambda: listener.conn_count == 1)
        await eventually(lambda: service.states["LOCAL0001122334455"].online)
    finally:
        first.close()
        second.close()


async def test_stop_does_not_wait_for_unresponsive_connections(service):
    await enroll(service)
    # This fan has stopped reading: it neither acknowledges the QoS 1 refresh
    # sent when it subscribes nor answers when the broker closes the connection.
    dead = await asyncio.to_thread(SilentFan, service.root, service.config.mqtt_port, reading=False)
    # This connection never sends CONNECT, so aMQTT never tracks it.
    idle = await asyncio.to_thread(tls_connection, service.root, service.config.mqtt_port)
    try:
        await eventually(lambda: service.states["LOCAL0001122334455"].online)
        started = time.monotonic()
        async with asyncio.timeout(10):
            await service.stop()
        assert time.monotonic() - started < 3
    finally:
        dead.close()
        idle.close()


async def test_stop_gives_up_on_a_step_that_hangs(service, monkeypatch, caplog):
    monkeypatch.setattr(service_module, "STOP_STEP_SECONDS", 0.2)
    broker = service.broker
    shutdown = broker.shutdown

    async def hang():
        await shutdown()
        await asyncio.Event().wait()

    monkeypatch.setattr(broker, "shutdown", hang)
    async with asyncio.timeout(3):
        await service.stop()
    assert "Stopping the MQTT broker took over 0.2 seconds" in caplog.text
    # The steps after the one that hung still ran.
    assert not service.runners
    with pytest.raises(OSError):
        await asyncio.open_connection("127.0.0.1", service.config.http_port)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"host": "0.0.0.0"},
        {"host": "::1"},
        {"mqtt_port": 80},
        {"mqtt_port": 8080},
        {"provisioner_url": "http://example.com"},
        {"provisioner_url": "https://example.com/#secret"},
    ],
)
def test_invalid_server_configuration(kwargs):
    with pytest.raises(ValueError):
        ServerConfig(**({"host": "192.0.2.1"} | kwargs)).validate()
