# Glowforge for Home Assistant

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz/docs/faq/custom_repositories)
[![Validate](https://github.com/sp32087/ha-glowforge/actions/workflows/validate.yml/badge.svg)](https://github.com/sp32087/ha-glowforge/actions/workflows/validate.yml)

A custom integration that brings your Glowforge laser into Home Assistant. You can see the machine's status, follow print progress, view the latest lid camera image, get alerts for faults, and cancel a running job.

> **Unofficial.** Glowforge has no public API. This integration uses the same cloud endpoints as the web app at app.glowforge.com, so it can stop working if Glowforge changes them. It is not affiliated with or endorsed by Glowforge.

## Features

- Signs in with your Glowforge email and password through the UI. No YAML needed.
- Supports multiple machines on one account. Each machine becomes its own device.
- Adaptive polling: every 15 s while idle, every 5 s while anything is happening (both adjustable).
- Shows real Proofgrade material names (for example `Corrugated Cardboard, 1/8"`) instead of raw material codes.
- Tracks who started each print and lists every user with access to the machine.
- Gives reliable "job started" and "job finished" triggers for automations.

## Installation

### HACS (recommended)

1. In HACS, open the menu (⋮), choose **Custom repositories**, add `https://github.com/sp32087/ha-glowforge` and pick the **Integration** category.
2. Search for **Glowforge** and install it.
3. Restart Home Assistant.

### Manual

1. Copy `custom_components/glowforge` into your Home Assistant `config/custom_components/` folder.
2. Restart Home Assistant.

## Configuration

Go to **Settings → Devices & Services → Add Integration → Glowforge**. Enter the email and password you use at app.glowforge.com. Every machine on the account is added.

**Options** (on the integration's **Configure** button):

| Option | Default | Range | Used when |
|---|---|---|---|
| Idle poll interval | 15 s | 5–300 | The machine is ready, offline or otherwise idle |
| Active poll interval | 5 s | 3–60 | Any activity is happening: printing, waiting for the button, centering, scanning, and so on |

## Entities

Each machine creates a device with these entities:

### Sensors

| Entity | Description |
|---|---|
| **Status** | Overall machine state, as an enum (see below). Attributes: `raw_state`, `conditions`, `condition_labels`, `activity_type`, `activity_status`, `model`, `tube_type`, `air_filter` |
| **Current job** | Title of the design that is printing |
| **Progress** | Percent complete of the active print |
| **Time remaining** | Seconds left in the active print (duration) |
| **Estimated finish** | Timestamp when the active print should finish |
| **Material** | Material of the current print, or the detected material, resolved to its Proofgrade name. Attributes: `material_code`, `material_type`, `thickness`, `nominal_thickness_mm`, `thumbnail` |
| **Started by** | Email of the account that submitted the current print. Attributes: `user_id`, `name`, `roles`, `owner`, `added_at`, `last_print_at` |
| **&lt;user email&gt;** | One sensor per user with access to the machine. The state is the time they last printed. Attributes: `email`, `name`, `roles`, `owner`, `added_at`. Users added later show up automatically |

**Status values:** `ready`, `busy`, `offline`, `connecting`, `lid_open`, `fault`, `unknown`, `waiting_for_button`, `scanning`, `centering`, `focusing`, `calibrating`, `starting`, `running`, `finishing`, `canceling`, `finished`, `cancelled`, `cooling_down`, `failed`, `expired`, `pausing`, `paused`, `paused_cooling`, `paused_obstacle`, `paused_fan_fault`, `paused_overheated`, `wifi_setup`, `updating`

### Binary sensors

| Entity | Device class | On when |
|---|---|---|
| **Online** | connectivity | The machine is reachable by Glowforge's cloud |
| **Lid** | opening | The lid is open |
| **Waiting for button press** | none | A print is waiting for the physical button on the machine |
| **Printing** | none | A print job exists, from submission through cooldown. See below |
| **Problem** | problem | The machine reports a real fault: coolant too hot or cold, fan fault, overheating, obstacle detected, beam fault, or rear interlock open. Attributes: `conditions`, `condition_labels` |

Routine conditions such as recentering, refocusing, rescanning, reconnecting and updating do **not** turn on **Problem**. They show up in **Status** instead.

### Camera

| Entity | Description |
|---|---|
| **Lid camera** | The latest still image from the lid camera. It is not a live feed: the machine takes a new image itself when it scans (autofocus, print start or finish, and so on) |

### Button

| Entity | Description |
|---|---|
| **Cancel print** | Cancels the queued or running print. Available only while a print is active |

### Switch

| Entity | Description |
|---|---|
| **External air filter** | The "External air filter" machine setting from the web app. Available only to accounts that are allowed to change it |

## Automation tips

### Job started and finished

`binary_sensor.<machine>_printing` turns on when a job is submitted and turns off only after the job is completely done (finished, cancelled or failed, including cooldown). That makes it a reliable trigger in both directions.

Its attributes keep the last job's values after it turns off, so a notification can say what just finished:

- `title`: the design name
- `status`: the last status the job reported
- `started_by`: the email of the account that started it
- `did_run`: `true` if the job actually reached the cutting stage. Use it to tell a job that was cancelled before it started apart from one that ran

```yaml
automation:
  - alias: Glowforge job finished
    triggers:
      - trigger: state
        entity_id: binary_sensor.glowforge_printing
        from: "on"
        to: "off"
    conditions:
      - condition: template
        value_template: "{{ state_attr('binary_sensor.glowforge_printing', 'did_run') }}"
    actions:
      - action: notify.mobile_app_phone
        data:
          title: Glowforge
          message: >
            "{{ state_attr('binary_sensor.glowforge_printing', 'title') }}" is done
            ({{ state_attr('binary_sensor.glowforge_printing', 'status') }}).
```

### Waiting for the button

Glowforge requires a press of the physical button on the machine before it fires the laser. The API has no way to do that remotely. **Waiting for button press** turns on exactly when the press is needed, so you can use it for a reminder, or to trigger a physical button pusher if you have one.

## Limitations

- You cannot start a print remotely. Glowforge requires the physical button.
- The lid camera shows the most recent still image only, and the integration cannot request a new one.
- Everything goes through Glowforge's cloud (`cloud_polling`). If their service is down, the entities become unavailable.
- Your Glowforge password is stored in Home Assistant's config entry, the same way other cloud integrations store theirs.

## License

[MIT](LICENSE)
