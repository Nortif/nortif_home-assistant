<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/logo-on-dark.svg">
    <img src="docs/images/logo-on-light.svg" alt="Nortif" width="260">
  </picture>
</p>

<h1 align="center">Nortif for Home Assistant</h1>

<p align="center">
  See and move your antenna rotators from Home Assistant: live azimuth and elevation, presets,<br>
  and an antenna card that draws your antenna the way Nortif Control does.
</p>

<p align="center">
  <a href="https://hacs.xyz"><img src="https://img.shields.io/badge/HACS-Custom-41BDF5?style=for-the-badge" alt="HACS Custom"></a>
  <a href="https://github.com/Nortif/nortif_home-assistant/releases"><img src="https://img.shields.io/github/v/release/Nortif/nortif_home-assistant?style=for-the-badge&color=01A0E9" alt="Release"></a>
  <img src="https://img.shields.io/badge/Home%20Assistant-2026.10%2B-18BCF2?style=for-the-badge&logo=homeassistant&logoColor=white" alt="Home Assistant 2026.10 or later">
  <br>
  <a href="https://github.com/Nortif/nortif_home-assistant/actions/workflows/validate.yml"><img src="https://img.shields.io/github/actions/workflow/status/Nortif/nortif_home-assistant/validate.yml?branch=main&label=validate&style=for-the-badge" alt="Validate"></a>
  <a href="https://github.com/Nortif/nortif_home-assistant/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/Nortif/nortif_home-assistant/ci.yml?branch=main&label=tests&style=for-the-badge" alt="Tests"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-042143?style=for-the-badge" alt="License Apache-2.0"></a>
</p>

> [!NOTE]
> **In development.** The first release is not out yet. This page describes what the integration will do; install it once a release appears on the [Releases](https://github.com/Nortif/nortif_home-assistant/releases) page.

## What you get

- **Live antenna position.** Azimuth and elevation of every rotator of your Nortif Drives, updated as the antenna moves.
- **An antenna card.** Your antenna on a polar map centred on your station, or on a compass rose, plus an elevation gauge. Click or drag to point the antenna, or type a bearing.
- **Presets.** Send the antenna to one of your Drive's presets from the card, a dashboard or an automation.
- **Stop.** Stop every rotator of a Drive with one button.
- **Actions for automations.** Rotate to a bearing, go to a preset, stop and clear a fault.
- **State and alerts.** Whether each rotator is idle, moving or in fault, and whether the Drive is online.

## Requirements

- Home Assistant 2026.10 or later.
- A Nortif Drive in a station in your Nortif Control account.
- A personal API token from Nortif Control (**Settings → API**). Choose **Read only** to monitor, or **Read and control** to also move the antenna.

## Install

### With HACS (recommended)

[![Open your Home Assistant instance and open this repository in HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Nortif&repository=nortif_home-assistant&category=integration)

Or by hand:

1. In HACS, open the menu **⋮ → Custom repositories**.
2. Add `https://github.com/Nortif/nortif_home-assistant` with the type **Integration**.
3. Search for **Nortif**, open it and choose **Download**.
4. Restart Home Assistant.

### Manually

1. Download `nortif.zip` from the latest [release](https://github.com/Nortif/nortif_home-assistant/releases).
2. Unzip it into `config/custom_components/nortif/` of your Home Assistant.
3. Restart Home Assistant.

## Set up

[![Open your Home Assistant instance and start setting up Nortif.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=nortif)

1. Go to **Settings → Devices & services → Add integration** and choose **Nortif**.
2. Paste your API token and choose your stations.

Each Nortif Drive becomes a device with its rotators. The antenna card is added to your dashboards automatically: edit a dashboard, choose **Add card** and pick **Nortif antenna**.

## Antenna card

The **Nortif antenna** card shows a Drive like Nortif Control: the antenna (solid blue) and its target (dashed green) on a polar map centred on your station, with the night side, or on a compass rose, and the elevation on its gauge.

- **Point the antenna:** click or drag on the map or on the elevation gauge; the move is sent when you release.
- **Type a bearing:** enter an azimuth, an elevation or both, and choose **Go**. While a rotator moves, the button is **Stop**.
- **Presets:** one button per preset of the Drive; the preset the antenna is at is marked.

Add it from the card picker, or in YAML:

```yaml
type: custom:nortif-antenna-card
device_id: 0a1b2c3d4e5f60718293a4b5c6d7e8f9
view: globe # or rose
show_presets: true
title: Tower # optional; the Drive's name by default
```

The card follows Home Assistant's language and its light or dark theme.

## Entities

Every Drive gets these entities. Rotators are named by their role in Nortif Control: **Azimuth** and **Elevation**, or the rotator's own name when a Drive has two rotators with the same role.

| Entity                           | Shows                                                                                         |
| -------------------------------- | --------------------------------------------------------------------------------------------- |
| Azimuth, Elevation               | Position of the rotator, in degrees                                                           |
| Azimuth state, Elevation state   | Idle, moving clockwise, moving counter-clockwise, stopping or fault                           |
| Azimuth target, Elevation target | Where the rotator is going; unknown while it is idle                                          |
| Preset                           | The Drive's presets. Choose one to send the antenna there; shows the preset the antenna is at |
| Stop                             | Stops every rotator of the Drive                                                              |
| Online                           | Whether the Drive is connected to Nortif Control                                              |

While a Drive is offline, its entities except **Online** are unavailable.

## Actions

| Action               | Does                                                                |
| -------------------- | ------------------------------------------------------------------- |
| `nortif.rotate`      | Turns the antenna to an `azimuth` (0–360°), an `elevation`, or both |
| `nortif.goto_preset` | Sends the antenna to a `preset`, by its name or ID                  |
| `nortif.stop`        | Stops every rotator of the Drive at once                            |
| `nortif.clear_fault` | Clears the fault of the Drive's rotators                            |

Each action takes the Drive as `device_id`. Moves sent in quick succession are combined, and the latest one wins; **Stop** always goes first. For example, to point the antenna at a satellite pass from an automation:

```yaml
action: nortif.rotate
data:
  device_id: 0a1b2c3d4e5f60718293a4b5c6d7e8f9
  azimuth: 135
  elevation: 25
```

Moving the antenna needs a token with **Read and control** access. With a **Read only** token, the entities work and the actions answer that the token cannot move the antenna.

## Privacy and limits

- Home Assistant talks only to the Nortif Control API, over HTTPS. Your token is kept in Home Assistant's storage and never written to logs.
- Nortif Control allows each token 120 requests and 60 commands per minute and 2 live connections. The integration uses one live connection per station and spaces out commands, so a fast automation does not hit these limits.

## Support

- Questions and problems: [open an issue](https://github.com/Nortif/nortif_home-assistant/issues).
- Nortif documentation: [docs.nortif.com](https://docs.nortif.com).

## License

[Apache License 2.0](LICENSE).
