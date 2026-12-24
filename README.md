<img src="custom_components/opengym_to_ha/brand/icon.png" width="96" align="right" alt="openGym to HA icon">

# openGym to HA

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz/docs/faq/custom_repositories)
[![Validate](https://github.com/poudenes/OpenGym-To-HA/actions/workflows/validate.yml/badge.svg)](https://github.com/poudenes/OpenGym-To-HA/actions/workflows/validate.yml)

Your self-hosted [openGym](https://opengym.ch) training history in Home Assistant, plus six dashboard cards, in one install. It is the sister project of [Hevy to HA](https://github.com/poudenes/Hevy-To-HA): the same sensors, attributes and cards, but for openGym. Both can run side by side in one Home Assistant.

- **Read-only.** The integration only reads your data with a scoped token. It never changes anything in openGym.
- **Light on your server.** Every poll is one tiny request for a revision number. The full history is only downloaded when something changed.
- **Everything in one install:** sensors for your last workout, streaks, weekly volume, muscle recovery, the next workout from your openGym schedule, body measurements, one sensor per exercise with your PR, long-term statistics, a calendar and six Lovelace cards.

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

The entities mirror [Hevy to HA](https://github.com/poudenes/Hevy-To-HA) with the prefix `opengym_` instead of `hevy_`, with the same attributes. Every entity also has an `opengym_entry` attribute (the config entry id), so cards can keep several accounts apart.

| Entity | State | Notable attributes |
| --- | --- | --- |
| `sensor.opengym_workout_count` | Number of workouts | `first_workout_date` |
| `sensor.opengym_last_workout_date` | When the last workout started | `workout_dates`, `workout_summaries`, `first_workout_date` |
| `sensor.opengym_last_workout_summary` | Title of the last workout | exercises with sets, duration, volume, `heart_rate_avg`, `heart_rate_max` |
| `sensor.opengym_last_workout_heart_rate` | Average heart rate of the last workout | `max` |
| `sensor.opengym_weekly_workout_count` | Workouts in the last 7 days | |
| `sensor.opengym_current_streak` | Days in a row (one rest day allowed) | |
| `sensor.opengym_muscle_group_summary` | Muscles of the last workout | `muscle_load`, `muscle_load_exercises`, `muscles_due`, `days_since_last` |
| `sensor.opengym_weekly_muscle_volume` | Volume in the last 7 days | per muscle group and exercise |
| `sensor.opengym_weekly_distance` | Distance in the last 7 days | per exercise |
| `sensor.opengym_effort` | Average effort (RPE) of the last 90 days, as in openGym | `hard_pct`, `periods` (30d, 90d, 1y, all: average, % at RPE 7+, rated/estimated sets, histogram, week by week) |
| `sensor.opengym_next_workout` | Next routine from your openGym schedule | `source` (dayPlan, queue, rotation, week or fallback), `is_rest_day`, `days_until_next_workout`, `rotation_position`, `exercises_preview` |
| `sensor.opengym_days_until_next_workout` | 0 on a training day | `is_rest_day`, `source` |
| `sensor.opengym_last_body_measurement` | Date of the last body entry | `history` |
| `sensor.opengym_<exercise>` | Best set of the last session | `personal_record_weight`, `estimated_1rm`, `pr_dates`, `muscle_group`, `equipment`, `progress` (per workout: top set, estimated 1RM, RPE, max reps), `key_lift`, … |
| `sensor.opengym_body_weight`, `sensor.opengym_body_fat`, `sensor.opengym_waist`, … | One sensor per body field you ever logged, including blood pressure and resting pulse | `previous_value`, `change`, `history` |
| `binary_sensor.opengym_worked_out_today` / `_this_week` | | |
| `calendar.opengym_workouts` | Every workout with its exercises | |
| `button.opengym_resync_history` | Forgets the cache and downloads everything again | |
| `sensor.opengym_last_sync` (diagnostic) | Last check | `revision`, `exercise_library`, `unknown_exercise_ids` |

### Event

`opengym_to_ha_workout_added` fires when a sync finds a new workout, with `id`, `title`, `date`, `start_time`, `volume`, `volume_unit`, `duration_minutes` and `config_entry_id`. Handy for automations, for example a notification after training.

## Several accounts

Add the integration once per openGym user. Each user gets its own config entry, token and set of entities.

## Long-term statistics

When enabled, workouts, volume, training time, sets and body weight are written as long-term statistics with their original dates: `opengym_to_ha:workouts`, `opengym_to_ha:volume`, `opengym_to_ha:duration`, `opengym_to_ha:sets` and `opengym_to_ha:body_weight`. A second account gets a suffix. Use them in a *Statistics graph* card for any period.

## Actions

All actions are read-only and answer from the local cache. With more than one account, pass `config_entry_id`.

| Action | Returns |
| --- | --- |
| `opengym_to_ha.get_workout_history` | Workouts of the last `days` (default 30) with exercises and sets |
| `opengym_to_ha.get_exercise_catalog` | The exercises you use, with muscle groups, equipment and type |
| `opengym_to_ha.get_routines` | Your routines and which one is next |

## Cards

The cards are registered automatically. Add them through **Add card** (search for "openGym") or in YAML. They are the [Hevy to HA](https://github.com/poudenes/Hevy-To-HA) cards with openGym's lime accent, minus the live workout card (openGym has its own app for training).

| Card | Type | Data source |
| --- | --- | --- |
| **Muscle recovery** | `custom:opengym-muscle-recovery-card` | `sensor.opengym_muscle_group_summary` |
| **Weekly volume** | `custom:opengym-weekly-volume-card` | `sensor.opengym_weekly_muscle_volume` |
| **Personal records** | `custom:opengym-personal-records-card` | every `sensor.opengym_*` exercise sensor with a PR |
| **Activity** | `custom:opengym-activity-card` | streak, workout counts, worked-out-today and the full workout history |
| **Last workout** | `custom:opengym-last-workout-card` | `sensor.opengym_last_workout_summary` (+ history and next workout) |
| **Muscle map** | `custom:opengym-muscle-map-card` | `sensor.opengym_muscle_group_summary` |
| **Effort** | `custom:opengym-effort-card` | `sensor.opengym_effort` |
| **Exercise progress** | `custom:opengym-exercise-progress-card` | the `progress` attribute of every `sensor.opengym_*` exercise sensor |

### Muscle recovery

<img src="docs/cards/opengym-muscle-recovery-card.png" width="380" alt="Muscle recovery card">

A readiness ring that shows how many muscle groups are ready to train, a **Train next** row of suggestions, and every muscle group sorted by recovery status (overdue > 5 days, train soon 4–5, ready 2–3, almost recovered 1, recovering 0).

```yaml
type: custom:opengym-muscle-recovery-card
entity: sensor.opengym_muscle_group_summary
layout: list            # list | grid
mode: days              # days | fatigue
show_summary: true
show_suggestions: true
hide_muscles: [forearms]
```

With `mode: fatigue` the card uses openGym's fatigue, the same as the muscle map's Fatigue mode. Muscles that are ready to train come first. The ones still recovering follow below, sorted by how long they still need (hours, or days past one day). The colours run smoothly from ready through recovering to fatigued, and you can set your own:

```yaml
type: custom:opengym-muscle-recovery-card
mode: fatigue
fatigue_ready_color: "#22c55e"       # green
fatigue_recovering_color: "#f97316"  # orange
fatigue_fatigued_color: "#ef4444"    # red
```

### Weekly volume

<img src="docs/cards/opengym-weekly-volume-card.png" width="380" alt="Weekly volume card">

Total volume for the rolling 7-day window, stat tiles and ranked bars per muscle group. Tap a muscle group to see which exercises it came from.

```yaml
type: custom:opengym-weekly-volume-card
entity: sensor.opengym_weekly_muscle_volume
unit: kg                # kg | lbs (label only; the integration does the conversion)
show_stats: true
show_share: true
expandable: true
max_items: 0            # 0 = all
```

### Personal records

<img src="docs/cards/opengym-personal-records-card.png" width="380" alt="Personal records card">

Every PR from your exercise sensors, grouped by muscle group or equipment, with filter chips, an estimated 1RM (Epley) and when you last trained it. With several accounts, set `account_entity` to any sensor of that person.

```yaml
type: custom:opengym-personal-records-card
group_by: muscle        # muscle | equipment | none
sort: name              # name | weight | 1rm | recent
show_filter: true
show_1rm: true
show_last_date: true
highlight_days: 7
```

### Activity

<img src="docs/cards/opengym-activity-card-months-on-left.png" width="380" alt="Activity card, horizontal heatmap"> <img src="docs/cards/opengym-activity-card-months-on-top.png" width="380" alt="Activity card, vertical heatmap">

*Left `heatmap_layout: horizontal`, right `heatmap_layout: vertical`.*

Day streak, weekly goal ring, stat tiles, a strip of this week and a heatmap coloured by training volume. The week starts on the day you set in openGym, unless you set `first_day`.

```yaml
type: custom:opengym-activity-card
weekly_goal: 4          # 0 = hide the goal ring
weeks: 16               # horizontal heatmap length, 4–104
heatmap_layout: horizontal  # horizontal = two weeks per row | vertical = a column per week, 7 days high, months on top
vertical_weeks: 14      # vertical heatmap length, 4–53 (14 = about three months)
first_day: ""           # empty = as in openGym; or monday | sunday
show_week: true
show_heatmap: true
```

### Last workout

<img src="docs/cards/opengym-last-workout-card.png" width="380" alt="Last workout card">

Your last workout with volume and duration compared with the previous session of the same routine, stat tiles, the average and maximum heart rate when openGym recorded it, every exercise with set bars and PR badges, and an **Up next** footer with the next routine from your openGym schedule (and when it is planned).

```yaml
type: custom:opengym-last-workout-card
entity: sensor.opengym_last_workout_summary
show_compare: true
show_heart_rate: true
show_exercises: true
show_sets: true
show_next: true
```

### Muscle map

<img src="docs/cards/opengym-muscle-map-card-sets-30d.png" width="260" alt="Muscle map card, Sets"> <img src="docs/cards/opengym-muscle-map-card-fatigue.png" width="260" alt="Muscle map card, Fatigue"> <img src="docs/cards/opengym-muscle-map-card-strength.png" width="260" alt="Muscle map card, Strength">

*Sets (30d), Fatigue and Strength.*

<details><summary>Sets per period: Week, 30d, 90d and All</summary>

<img src="docs/cards/opengym-muscle-map-card-sets-week.png" width="190" alt="Sets, week"> <img src="docs/cards/opengym-muscle-map-card-sets-30d.png" width="190" alt="Sets, 30 days"> <img src="docs/cards/opengym-muscle-map-card-sets-90d.png" width="190" alt="Sets, 90 days"> <img src="docs/cards/opengym-muscle-map-card-sets-all.png" width="190" alt="Sets, all">

</details>

A body, front and back, with every muscle coloured by its working sets (this week, or per week over the last 30 or 90 days or all time, as in openGym), by the sets per week your plan programs (**Planned**), by **fatigue** the way openGym's own Stats page computes it (green when ready, yellow while recovering, red when fatigued), or by retained **strength**. Switch between them in the card. Tap a muscle for its sets and exercises, its fatigue and when it will be ready again, or how many weeks ago you trained it. The body follows the body type set in openGym, unless you set `body`.

Fatigue uses openGym's formula: every set counts by effort (reps in reserve, logged or estimated from your best 1RM), a workout's stimulus is scaled by your recent training load, and it decays with a half-life per muscle (24 h for small muscles, 30 h for large upper-body muscles, 48 h for legs and lower back). The values are in the `muscle_fatigue` attribute of `sensor.opengym_muscle_group_summary`.

Sets count the way openGym's Muscles view does: every completed set that is not a warm-up counts once for the main muscle and 0.4 for a secondary one (openGym's own muscle data per exercise). **Week** is the current calendar week (it follows your week start in openGym); **30d**, **90d** and **All** show the average sets per week over that period (All: since your first workout). **Planned** counts the sets of the routines in your plan for one week: every routine on a weekday plus every session of the queue, or, for a rotation with a weekly target, that many sessions spread over the loop. The values are in the `muscle_sets` and `muscle_planned` attributes; the older `muscle_load` (rolling 7 and 30 days, secondary muscles at half) stays for existing dashboards.

Strength also follows openGym: a muscle stays at 100% for two weeks after you last trained it (a completed, non-warm-up set of an exercise that works it), then halves every four weeks, down to a floor of 50%. The map uses openGym's five colour steps (50, 62.5, 75, 87.5 and 100%). The values are in the `muscle_strength` attribute: `strength`, `level` (0 to 4) and `weeks_since`.

```yaml
type: custom:opengym-muscle-map-card
entity: sensor.opengym_muscle_group_summary
body: ""            # empty = as in openGym; or male | female
view: both          # front | back | both
mode: sets          # sets | fatigue | strength
show_modes: true    # the Sets / Fatigue / Strength switch and the period switch
period: week        # week | 30d | 90d | all | planned (sets; 7d from older configs means week)
target_sets: 0      # sets for the darkest colour; 0 = your most trained muscle
show_legend: true
show_details: true
# Own colours per mode (any CSS colour). Leave them out for the accent colour and openGym's colours.
sets_low_color: "#1e3a8a"          # fewest sets
sets_high_color: "#22d3ee"         # most sets
planned_low_color: ""              # Planned; falls back to the sets colours
planned_high_color: ""
strength_floor_color: "#3b0764"    # 50%
strength_full_color: "#e879f9"     # 100%
fatigue_ready_color: "#22d3ee"
fatigue_recovering_color: "#f59e0b"
fatigue_fatigued_color: "#ef4444"
```

### Effort

<img src="docs/cards/opengym-effort-card.png" width="380" alt="Effort card">

How close to failure you train, as on openGym's Effort card: the average RPE, the share of sets at RPE 7 or harder, a week-by-week line and where your sets land (RPE 10, 9, 8, 7 and 6 or lower). It uses openGym's own rules: a set counts with its logged RPE or RIR, and when fewer than a quarter of your sets are rated, the effort is estimated from your weights against your best set of the last 90 days. Weeks with fewer than two sets are left out.

```yaml
type: custom:opengym-effort-card
entity: sensor.opengym_effort
period: 90d             # 30d | 90d | 1y | all
show_periods: true      # the period switch
show_chart: true        # week by week
show_distribution: true # where the sets land
# Own colours (any CSS colour). Leave them out for shades of the accent colour.
rpe10_color: "#ef4444"
rpe9_color: "#f97316"
rpe8_color: "#facc15"
rpe7_color: "#22d3ee"
rpe6_color: "#475569"   # RPE 6 or lower
line_color: ""          # week-by-week line; empty = the RPE 10 colour
```

### Exercise progress

<img src="docs/cards/opengym-exercise-progress-card-top-set.png" width="380" alt="Exercise progress, Top set"> <img src="docs/cards/opengym-exercise-progress-card-est-1rm.png" width="380" alt="Exercise progress, Est. 1RM">

<img src="docs/cards/opengym-exercise-progress-card-effort.png" width="380" alt="Exercise progress, Effort"> <img src="docs/cards/opengym-exercise-progress-card-max-reps.png" width="380" alt="Exercise progress, Max reps">

*Top set, Est. 1RM, Effort and Max reps.*

Progress per exercise, as openGym's Exercise progress card. Pick the exercise in the card: your openGym key lifts come first (also as chips), then the heaviest. Switch between **Top set** (a fuller dot means a harder session), **Est. 1RM** (Epley, up to 12 reps), **Effort** (average RPE per workout, from 3 rated workouts) and **Max reps**, over 1M, 3M, 1Y or All. Below the chart are your last sessions with their RPE. Warm-ups and drops are left out, as in openGym.

```yaml
type: custom:opengym-exercise-progress-card
exercise: sensor.opengym_lateral_raise_dumbbell  # optional: open on this exercise (sensor or name)
chart: top              # top | e1rm | effort | max
period: all             # 1m | 3m | 1y | all
show_picker: true
show_charts: true
show_periods: true
show_sessions: true
sessions: 5
show_start: true        # on All: your first session under a divider, to see where you started
line_color: ""          # empty = the accent colour
rpe_color: ""           # the RPE dot in the session list; empty = openGym's gold
```

## Options for every card

| Option | Default | Description |
| --- | --- | --- |
| `title` | card name | Header title |
| `show_header` | `true` | Show or hide the header |
| `accent_color` | openGym lime (`#a3e635` dark, `#84cc16` light) | Any CSS colour, e.g. `"#4ECDC4"` for the Hevy teal or `var(--primary-color)` |

## Changelog

- **1.8.0**: Muscle recovery card: `mode: fatigue` shows openGym's fatigue (as the muscle map) with the time each muscle still needs, ready ones first, in colours that blend from `fatigue_ready_color` through `fatigue_recovering_color` to `fatigue_fatigued_color`.
- **1.7.1**: Activity card: the vertical heatmap shows about three months (`vertical_weeks`, 14 by default), with blocks as small as the horizontal layout and about as high.
- **1.7.0**: Activity card: `heatmap_layout: vertical` draws the heatmap with a column per week, seven days high and the months on top.
- **1.6.1**: Exercise progress card: on All, your very first session sits under the recent ones, behind a divider (`show_start`).
- **1.6.0**: Exercise progress card, as in openGym: an exercise picker with your key lifts first, Top set / Est. 1RM / Effort / Max reps over 1M, 3M, 1Y or All, and the last sessions with RPE. Exercise sensors get `progress` and `key_lift` attributes.
- **1.5.0**: Effort card and `sensor.opengym_effort`, as in openGym: average RPE per period (30d, 90d, 1Y, All), week by week and the RPE 10/9/8/7/≤6 distribution, with own colours per RPE.
- **1.4.0**: Planned sets per week from your plan in the muscle map card (`muscle_planned` attribute), and own colours per mode: a low/high range for Sets and Planned, floor/full for Strength and ready/recovering/fatigued for Fatigue.
- **1.3.0**: sets per muscle as in openGym: Week, 30d, 90d and All (per week), with a period switch in the muscle map card and a `muscle_sets` attribute.
- **1.2.0**: retained muscle strength as in openGym, as a `muscle_strength` attribute and a Strength mode in the muscle map card.
- **1.1.1**: muscle fatigue now uses the curated muscle data that openGym keeps beside its exercise library (for example the deadlift also loads quads, adductors and abs), so the values match the openGym portal.
- **1.1.0**: muscle fatigue as in openGym, as a `muscle_fatigue` attribute and a Fatigue mode in the muscle map card.
- **1.0.0**: first complete release. Sensors, binary sensors, calendar, resync button, long-term statistics, actions, the `opengym_to_ha_workout_added` event, diagnostics and six dashboard cards, with English and Dutch translations.

## Development

### How openGym data is mapped

- **Sets:** only completed sets (`done`) count. Warm-ups (`phase: "warmup"` or `warmup: true`) are not working sets; failure sets and dropsets are. Every drop of a dropset becomes its own set, like in Hevy. Cardio sets with minutes and a speed get a distance (minutes × speed, in your openGym speed unit).
- **Muscles:** openGym's muscle names are translated to Hevy's 17 muscle groups (table `OPENGYM_MUSCLE_MAP` in `const.py`). Custom exercises use their body part. Unknown names count as *other* and are logged once at debug level.
- **Exercise library:** read from openGym's web app and cached; checked once a day for a new version. openGym's curated muscle data per exercise (`primaries`, `secondaries`, `muscleWeights`), which sits in the same file, is merged over the records just as the web app does. If it cannot be read, a bundled snapshot of the [exercises-dataset](https://github.com/hasaneyldrm/exercises-dataset) metadata (MIT) is used.
- **Next workout:** taken from your openGym schedule in this order: the day plan for today, the queue, the rotation, the weekly plan, and only then the routine after your last workout.
- **Imported Hevy data** has no set types, so old warm-ups from a Hevy import count as working sets.


- Integration: [`custom_components/opengym_to_ha`](custom_components/opengym_to_ha). The parsing and normalisation code ([`library.py`](custom_components/opengym_to_ha/library.py), [`processing.py`](custom_components/opengym_to_ha/processing.py)) has no Home Assistant imports, so it can be tested on its own.
- Tests: `pytest tests` (the Home Assistant tests need `pytest-homeassistant-custom-component`). Test data is made up; never commit real user data or tokens.
- Cards: one plain JavaScript file with no build step, [`frontend/opengym-cards.js`](custom_components/opengym_to_ha/frontend/opengym-cards.js). Run `python3 -m http.server 8799` in the repo and open `http://localhost:8799/demo/index.html` to preview all six cards with made-up data (`?lang=en`, `?light=1`, `?only=last,act`, `?w=420` help with screenshots).
- CI runs HACS validation, hassfest, the full test suite, a syntax check of the cards and a check that the version numbers match.

## Credits

- [Hevy to HA](https://github.com/poudenes/Hevy-To-HA): the structure, sensors and cards this project is based on.
- [openGym](https://github.com/DuarteSantos8/openGym) by Duarte Santos (AGPL-3.0). This integration contains no openGym code; it only talks to openGym's API.
- Exercise metadata in openGym comes from [exercises-dataset](https://github.com/hasaneyldrm/exercises-dataset) (MIT). The integration only reads names and muscle groups, never images or videos.

Not affiliated with openGym. The icon is this project's own and is not the openGym logo.

## License

MIT
