<img src="custom_components/opengym_to_ha/brand/icon.png" width="96" align="right" alt="openGym to HA icon">

# openGym to HA

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz/docs/faq/custom_repositories)
[![Validate](https://github.com/poudenes/OpenGym-To-HA/actions/workflows/validate.yml/badge.svg)](https://github.com/poudenes/OpenGym-To-HA/actions/workflows/validate.yml)

> [!WARNING]
> **This integration is under active development.** Version 0.2.0 contains the skeleton and the data normalisation: you can add your openGym server and the token is checked, but there are **no sensors or cards yet**. Follow the [milestones](#roadmap) below; version 1.0.0 will be the first complete release.

Your self-hosted [openGym](https://opengym.ch) training history in Home Assistant, plus six dashboard cards, in one install. It is the sister project of [Hevy to HA](https://github.com/poudenes/Hevy-To-HA): the same sensors, attributes and cards, but for openGym. Both can run side by side in one Home Assistant.

- **Read-only.** The integration only reads your data with a scoped token. It never changes anything in openGym.
- **Light on your server.** Every poll is one tiny request for a revision number. The full history is only downloaded when something changed.
- **Planned:** sensors for your last workout, streaks, weekly volume, muscle recovery, the next workout from your openGym schedule, body measurements, one sensor per exercise with your PR, long-term statistics, a calendar and six Lovelace cards.

## Requirements

- Home Assistant 2024.12 or newer
- A running [openGym](https://github.com/DuarteSantos8/openGym) server (tested with v1.4) that Home Assistant can reach, preferably over HTTPS. A server that is only reachable inside your home network is fine.
- A scoped API token with the right scopes (see below)

### Create a token in openGym

1. Open openGym and go to **Settings → API tokens**.
2. Create a token, for example called *Home Assistant*.
3. Set these categories to **view** (or apply): **workouts**, **plans**, **bodyweight** and **measurements**. **notes** is optional. Everything else can stay **off**.
4. Copy the token (it starts with `ogt_`). openGym shows it only once.

The integration checks the scopes during setup and tells you which ones are missing. The token is only stored in Home Assistant.

**Leaked a token?** Revoke it in openGym under **Settings → API tokens** and create a new one. Home Assistant then asks you for the new token (re-authentication) and keeps all your entities.

## Installation

### HACS (recommended)

1. Open **HACS**, then the menu in the top-right corner, then **Custom repositories**.
2. Add `https://github.com/poudenes/OpenGym-To-HA` with type **Integration**.
3. Search for **openGym to HA**, download it and restart Home Assistant.
4. Go to **Settings → Devices & services → Add integration → openGym to HA**.
5. Enter the URL of your openGym server (including a sub path if openGym runs under a `BASE_PATH`) and your token.

The setup shows your account name and how many workouts it will import, then asks for units (defaulting to your openGym setting), how often to check for changes (default every 5 minutes) and whether to create long-term statistics. You can change these later under **Configure**. Moved your server? Use **Reconfigure** to change the URL.

### Manual

Copy `custom_components/opengym_to_ha` to `<config>/custom_components/opengym_to_ha`, restart Home Assistant and add the integration as above.

## Entities

*Coming in milestone 3.* The entities will mirror Hevy to HA with the prefix `sensor.opengym_` instead of `sensor.hevy_`, so the cards can use the same attributes.

## Several accounts

Add the integration once per openGym user. Each user gets its own config entry, token and set of entities.

## Long-term statistics

*Coming in milestone 3:* workouts, volume, duration, sets and body weight as statistics (`opengym_to_ha:workouts`, …), with their original dates.

## Actions

*Coming in milestone 3:* read-only actions `opengym_to_ha.get_workout_history`, `opengym_to_ha.get_exercise_catalog` and `opengym_to_ha.get_routines`.

## Cards

*Coming in milestone 4:* six cards (muscle recovery, weekly volume, personal records, activity, last workout and muscle map), identical to the Hevy to HA cards, with openGym's lime accent.

## Options for every card

*Coming in milestone 4:* `title`, `show_header` and `accent_color`.

## Roadmap

1. **Skeleton** ✅ manifest, HACS, CI, config flow with token and scope check, API client.
2. **Normalisation** ✅ openGym state → internal model, muscle mapping, set rules, schedule, with unit tests.
3. **Entities:** coordinator with revision polling, sensors, binary sensors, calendar, button, statistics, actions, event, diagnostics.
4. **Cards:** the six cards and the demo page.
5. **Release 1.0.0:** README with screenshots, translations (English and Dutch).

## Development

### How openGym data is mapped

- **Sets:** only completed sets (`done`) count. Warm-ups (`phase: "warmup"` or `warmup: true`) are not working sets; failure sets and dropsets are. Every drop of a dropset becomes its own set, like in Hevy. Cardio sets with minutes and a speed get a distance (minutes × speed, in your openGym speed unit).
- **Muscles:** openGym's muscle names are translated to Hevy's 17 muscle groups (table `OPENGYM_MUSCLE_MAP` in `const.py`). Custom exercises use their body part. Unknown names count as *other* and are logged once at debug level.
- **Next workout:** taken from your openGym schedule in this order: the day plan for today, the queue, the rotation, the weekly plan, and only then the routine after your last workout.
- **Imported Hevy data** has no set types, so old warm-ups from a Hevy import count as working sets.


- Integration: [`custom_components/opengym_to_ha`](custom_components/opengym_to_ha). The parsing and normalisation code ([`library.py`](custom_components/opengym_to_ha/library.py), [`processing.py`](custom_components/opengym_to_ha/processing.py)) has no Home Assistant imports, so it can be tested on its own.
- Tests: `pytest tests` (the Home Assistant tests need `pytest-homeassistant-custom-component`). Test data is made up; never commit real user data or tokens.
- CI runs HACS validation, hassfest, the full test suite and a check that the version numbers match.

## Credits

- [Hevy to HA](https://github.com/poudenes/Hevy-To-HA): the structure, sensors and cards this project is based on.
- [openGym](https://github.com/DuarteSantos8/openGym) by Duarte Santos (AGPL-3.0). This integration contains no openGym code; it only talks to openGym's API.
- Exercise metadata in openGym comes from [exercises-dataset](https://github.com/hasaneyldrm/exercises-dataset) (MIT). The integration only reads names and muscle groups, never images or videos.

Not affiliated with openGym. The icon is this project's own and is not the openGym logo.

## License

MIT
