# Coway Local

A Home Assistant custom integration for local control of Coway air purifiers, tested with the **AP-1022K**.

Using this integration disconnects your fan from the Coway cloud. The fan is paired with Home Assistant directly: the integration runs its own MQTT broker, and the fan connects to that instead. The Coway mobile app no longer controls a fan set up this way.

Setup is done from a web page that uses Web Bluetooth to give the fan your Wi-Fi details and the address of your Home Assistant instance. Chrome only allows Web Bluetooth on HTTPS pages, so the setup page is hosted on GitHub Pages instead of being served by Home Assistant.

This is experimental. It implements the protocol observed on one AP-1022K, and the other models it has been used with are the AP-1720G, Airmega 300S and Mighty-S. See [Compatibility](#compatibility).

## What you get

- **Fan:** power, three manual speeds, smart mode, and either sleep or Eco.
- **Settings:** panel light, timer, smart-mode sensitivity, pre-filter cleaning cycle.
- **Sensors:** PM2.5 or PM10, ambient light, air quality level, pre-filter remaining, MAX2 filter remaining, filter alerts, cover open.
- **Status:** a connection sensor, a refresh button, and a last-seen timestamp (disabled by default).

A fan gets the sensors and alerts it actually reports, so the list differs by model. They appear when the fan first reports them, which can be a few minutes after setup.

**To enable Eco**, select Eco once on the fan’s control panel while it’s connected to Coway Local. When the fan reports mode 6, Home Assistant replaces Sleep with Eco for that fan. It remembers this across mode changes and restarts.

## Requirements

- Home Assistant Core **2026.10.2** or newer.
- A fixed LAN address for Home Assistant. Reserve it in your router: the address is written into the fan, and the fan must be set up again if it changes.
- **For Bluetooth setup**, Chrome on a Mac or Android device within Bluetooth range of the fan. **For hotspot setup**, a Wi-Fi computer running macOS, Linux or Windows.
- A 2.4 GHz Wi-Fi network for the fan.

## Install

**With HACS:** open the repository in HACS with the button below, install **Coway Local**, and restart Home Assistant.

[![Open the Coway Local repository in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=scottjg&repository=coway-local&category=integration)

If the button does not reach your Home Assistant, add `https://github.com/scottjg/coway-local` in HACS as a custom repository with category **Integration**.

**Manually:** copy `custom_components/coway_local` into your Home Assistant configuration directory and restart. The release ZIP has the same layout and can be extracted into `/config`.

After the restart, add the integration with the button below, or find **Coway Local** under **Settings → Devices & services → Add integration**.

[![Add the Coway Local integration to Home Assistant](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=coway_local)

The form shows the LAN address that Home Assistant detected for itself. In most installations you only need to confirm it and submit.

- **Address:** change it only if the fan cannot reach Home Assistant there. With Docker bridge networking, enter the Docker host’s LAN address instead of the detected container address.
- **Advanced settings:** the three TCP ports the fan connects to (HTTP **8080**, HTTPS **9443**, MQTT **9883**), the listen address, and the setup page URL. The defaults suit most installations.

If the integration shows “setup retrying”, a port is probably in use. Choose another under **Configure → Server settings**.

## Add a fan

1. Open **Coway Local → Configure → Add or provision a fan**. The Bluetooth setup page opens in a new tab. If the browser blocks it, use the **Open website** button. Keep the Home Assistant dialog open.
2. Put the fan in Wi-Fi setup mode by holding down its **Mode** button, or whichever button controls the fan speed.
3. Follow the wizard: choose the fan, choose a Wi-Fi network and enter its password, review, and connect.
4. The browser returns to Home Assistant when Bluetooth setup succeeds. Home Assistant then waits for the fan to connect, which can take another 2 minutes. Leave the dialog open until **Fan ready** appears.

The setup link expires after 15 minutes. If it expires, or the fan leaves setup mode, start again from step 1.

The Wi-Fi password is typed into the setup page and sent to the fan over Bluetooth. Home Assistant never receives or stores it.

### Fans that set up over their own hotspot

Use this method if the Coway app asks you to join the fan’s Wi-Fi network. This worked for the Airmega 250S (`02F9R`) and EU Mighty-S (`02FMF`).

1. Open **Coway Local → Configure → Add or provision a fan** as above, and on the setup page choose **Set up over the fan’s hotspot**. Any browser will do.
2. Stay on your usual network, choose your operating system and run the command shown.
   - **Mac or Linux** — Paste it into Terminal. [`softap.sh`](web/v1/softap.sh) needs bash, `openssl` and `curl`.
   - **Windows (experimental)** — Download [`softap.ps1`](web/v1/softap.ps1) from the setup page to a local folder. Review it, then right-click the file and select **Properties → Unblock** if shown. Open Windows PowerShell in that folder and paste the command. It uses the built-in Windows PowerShell 5.1. The owner in [issue 9](https://github.com/scottjg/coway-local/issues/9) used a custom version on Windows 11. The version here has been tested with a simulated fan.
3. When it asks, turn the fan on and put it in setup mode. On the Airmega 250S, hold **Filter Reset** and **Wi-Fi** together for 3 seconds, until the Wi-Fi light blinks. On the EU Mighty-S (`02FMF`), hold the same buttons for more than 3 seconds until it chimes. Join the computer to the fan’s hotspot.
4. Choose your Wi-Fi network and enter its password. The script sends the fan the same settings the Bluetooth page would.
5. Rejoin your usual network. The script opens Home Assistant, which waits for the fan to connect.

The command contains the setup link, so it expires with it.

## Troubleshooting

| Problem | What to check |
| --- | --- |
| The fan does not appear in the Bluetooth picker | The fan is in setup mode and you are using Chrome on a Mac or Android device. A fan with no Bluetooth setup never appears: use **Set up over the fan’s hotspot**. |
| Wi-Fi connection fails | The network is 2.4 GHz and the password is correct. Put the fan back in setup mode and try again. |
| Setup stalls after Wi-Fi connects | The fan cannot reach Home Assistant. Check the configured address, the three ports, and any firewall or VLAN rules between them. |
| The integration shows “setup retrying” | Usually a port conflict, or the credential storage is unreadable. |
| Controls are unavailable | Check the connection sensor, that the fan has power, and that it can still reach Home Assistant. Restarting the integration does not require setting the fan up again. |
| A repair notice says the address changed | Home Assistant no longer has the address the fan was given. Restore the address, or set the new one under **Server settings** and set the fan up again. |

## Networking

The fan connects to Home Assistant on the three configured TCP ports. Changing the address or ports means setting up each fan again.

| Deployment | What to do |
| --- | --- |
| Home Assistant OS | Nothing extra. The ports are opened on the Home Assistant machine itself. |
| Container, host network | Use the Docker host’s LAN address. |
| Container, bridge network | Use the Docker host’s LAN address, and publish all three ports with the same number inside and outside: `8080:8080`, `9443:9443`, `9883:9883`. |
| Fans on a separate VLAN | Allow the fans to reach Home Assistant on the three ports. |

Keep these ports on your trusted LAN. Do not forward them from the Internet.

Home Assistant itself can stay on plain HTTP. The setup page talks to the fan over Bluetooth and then sends the browser back to Home Assistant with a one-use link; it makes no other requests to Home Assistant.

<details>
<summary>What each port carries</summary>

- **HTTP (8080):** the fan downloads the local certificate authority’s public certificate. The fan’s firmware does this over plain HTTP.
- **HTTPS (9443):** the fan enrolls and downloads its own certificate and private key. Each setup link is valid for 15 minutes and for one fan.
- **MQTT over TLS (9883):** the fan’s ongoing connection. It must present its enrolled certificate. The firmware needs TLS 1.2 with `AES128-SHA256`.

Each fan can publish and subscribe only on its own topics. The broker serves these fans only; it does not replace Home Assistant’s MQTT integration.

</details>

## The setup page

The setup page is a static site with no backend, analytics, or third-party scripts. By default the integration uses the copy published from this repository at `https://scottjg.github.io/coway-local/`.

To host your own:

- **On a static HTTPS host:** publish the `web/` directory and enter its URL as the setup page URL in the integration’s advanced settings.
- **On the computer you run setup from:** serve it locally, set the setup page URL to `http://localhost:18765/`, and open the setup link in Chrome on that same computer. This also works without Internet access.

  ```sh
  python3 -m http.server 18765 --bind 127.0.0.1 --directory web
  ```

The page is versioned by setup-link format. The integration appends `v1/` to the configured URL, so each installed release opens a page that understands its links. Enter the URL without the `v1/`.

## Backup and removal

Certificates and keys are stored in `/config/.storage/coway_local/`. Include that directory in your backups. If it is lost, each fan must be set up again.

- **Restarting or reloading** the integration disconnects the fans briefly. They reconnect on their own.
- **Removing a fan** in Home Assistant revokes its access and deletes its credentials. It does not reset the fan itself.
- **Removing the integration** keeps the stored credentials, so reinstalling it restores your fans.

## Compatibility

Tested on one AP-1022K (MCU firmware `V1.0.0.1`, Wi-Fi firmware `000011`), set up from Chrome on macOS into Home Assistant OS 18.3 with Core 2026.10.2. Setup, control, sensors, and reconnecting after a restart work on that fan.

Also used with three AP-1720G (Airmega 250S) on Home Assistant Core 2026.11.1, firmware versions not recorded:

- **Product code `02FWK`**, set up over Bluetooth like the AP-1022K.
- **Product code `02F9R`**, two fans with no Bluetooth setup, set up over their own hotspot with [`web/v1/softap.sh`](web/v1/softap.sh). These need the certificate server's replies in compact JSON and their reports accepted on the `MEvent` topic. [HOTSPOT_SETUP.md](HOTSPOT_SETUP.md) has the details.

On all three, sensors and reconnecting after a Home Assistant restart work, and fan speed control was tried on a `02F9R`. The AP-1720G's own modes, such as rapid mode, and its light settings are not mapped: the controls use the AP-1022K's.

An Airmega 300S and a Mighty-S were set up by a user over Bluetooth on Home Assistant Core 2026.12.1 ([issue 6](https://github.com/scottjg/coway-local/issues/6)). Power, timer, sensitivity and the filter readings worked. Their diagnostics showed that they report PM10 and an air quality level, with no PM2.5 or ambient light, and that their panel light is only on or off. The entities for those were written from that data and have not been tried on the fans.

An EU Mighty-S (AP-1512HHS, `02FMF`, MCU `V1.0.0.1`, Wi-Fi `000013`) worked over its hotspot with a standalone copy of the server ([issue 9](https://github.com/scottjg/coway-local/issues/9)). The owner confirmed power, speeds 1–3, smart mode, Eco (`A1011.0002 = 6`), panel light, PM10, air quality level and reconnects. The fan did not confirm sleep.

A Mighty-S paired over Bluetooth also rejected sleep. Selecting Eco on the panel produced `A1010.0002 = 6` and `A1012.0002 = 6` ([issue 12](https://github.com/scottjg/coway-local/issues/12)). Either report enables the Eco preset.

Not tested: other models, other firmware, and Home Assistant Container networking.

Other models may get through Bluetooth setup, because the picker accepts any device that advertises like a Coway fan in setup mode ([how discovery works](BLE_DISCOVERY.md)). That does not make them compatible: the controls use the AP-1022K’s mappings.

Not implemented: modes other than smart, sleep and Eco, air-quality metrics other than PM2.5 and PM10, and firmware updates.

### Panel light

The panel light is one setting, `0007`, with two meanings. On the AP-1022K it is a level from 1 to 4. On the Airmega 300S and Mighty-S it is 2 for on and 0 for off, and the other values do nothing.

No report names the model, so the integration guesses: a fan that reports ambient light gets the **Lighting level** select, and one that does not gets the **Panel light** switch. That rule fits the fans seen so far and is not documented by Coway. If it is wrong for a fan, set that fan’s **Panel light type** to *Levels* or *On/off*.

To report a model that is not mapped, download the integration’s diagnostics, which include each fan’s latest reports as sent, and attach them to an issue with the model name.

### Sensor mappings

The measurements come from the fan’s periodic `A1020` reports. The level, alerts and covers come from its settings report, `A1010`.

| Sensor | Attribute | Meaning |
| --- | --- | --- |
| PM2.5 | `A1020.0001` | Concentration in μg/m³ |
| PM10 | `A1020.0002` | Concentration in μg/m³ |
| Ambient light | `A1020.0007` | Illuminance in lx. The scaling has not been calibrated. |
| Pre-filter remaining | `A1020.0011` | `100 − usage`: percent remaining until cleaning |
| MAX2 filter remaining | `A1020.0012` | `100 − usage`: percent remaining until replacement |
| Air quality level | `A1010.000E`, or `A1010.002F` on the AP-1022K | The fan’s own grade of the air. 1 is the cleanest; the rest of the scale is not documented. |
| Pre-filter alert | `A1010.0018` | On when the pre-filter is due for cleaning |
| MAX2 filter alert | `A1010.0019` | On when the filter is due for replacement |
| Cover, Second cover | `A1010.0021`, `A1010.0022` | On when the cover is open |

PM2.5, PM10, the level, the alerts and the covers are named in the code tables of [Coway’s web app](https://iocare2.coway.com/), in its static scripts. The pre-filter alert was seen on with the pre-filter at 0% remaining; the MAX2 alert and the covers have not been seen on. The standard light and filter mappings agree with [PyCoway’s sensor codes](https://github.com/Antonio112009/pycoway/blob/9d5929bee7f4d3a61e45275bb6486669b4b3474e/src/pycoway/constants.py) and [filter conversion](https://github.com/Antonio112009/pycoway/blob/9d5929bee7f4d3a61e45275bb6486669b4b3474e/src/pycoway/devices/parser.py).

**EU Mighty-S exception (experimental).** When a fan reports PM10, `A1020.0012` and `A1020.0013` without `A1020.0011`, the integration treats `0012` as pre-filter and `0013` as MAX2. This matches the owner's earlier cloud readings (69% and 37%). A report before and after cleaning and resetting just the pre-filter would help verify the assignment. Both alert values were zero, so the alert mapping is still unverified on this model.

A sensor shows “unknown” until the fan’s first report after connecting, and when the fan reports a value that is out of range.

## Development

```sh
python3.14 -m venv .venv
.venv/bin/pip install -r requirements-test.txt
.venv/bin/pytest -q
.venv/bin/ruff check .
node --test tests/web.test.mjs tests/softap.test.mjs
.venv/bin/python scripts/package.py
```

The Python tests run the service and a real Home Assistant instance against loopback HTTP, TLS, and MQTT sockets with temporary credentials. No test needs a fan. The hotspot tests use Windows PowerShell on Windows and bash elsewhere. To test PowerShell on a Mac or Linux computer, run `COWAY_POWERSHELL=pwsh node --test tests/softap.test.mjs`.

To try the setup wizard with a simulated fan, run `python tests/browser/serve.py` and open `http://localhost:18765/preview`.

Things to know before changing code:

- **aMQTT is pinned to 0.12.1** because the broker overrides its private hooks. Re-run the tests before changing the pin.
- **The setup page deploys from `main`.** Any change under `web/` goes live through the GitHub Pages workflow, for every installed release on that link format. A change that older releases cannot handle needs a new `web/v2/` directory and a bump to `SETUP_FORMAT` in `const.py`; `web/v1/` stays published.
- **The site root serves the 0.4.2 page**, which releases up to 0.4.2 open. The workflow builds it from the `v0.4.2` tag.

## License

MIT. The broker includes behavior adapted from aMQTT, whose copyright and license are preserved in `LICENSE.amqtt`.

This project is not affiliated with Coway and is not an official Home Assistant integration.
