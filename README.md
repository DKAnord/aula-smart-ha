# Aula Smart (Local) for Home Assistant

[![HACS Validation](https://github.com/DKAnord/aula-smart-ha/actions/workflows/validate.yml/badge.svg)](https://github.com/DKAnord/aula-smart-ha/actions/workflows/validate.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

> **English summary:** 100% local, zero-cloud Danish school & daycare analysis engine (`ai_task`) plus optional native entities, blueprints, and Lovelace card for Home Assistant.
> Use it **Engine-only (0 children)** as a drop-in local `ai_task` replacement for cloud AI (Gemini/OpenAI) or heavy LLMs in any Home Assistant automation or Aula companion integration - or select your [`scaarup/aula`](https://github.com/scaarup/aula) children for packing lists, parent tasks, native `todo.*` / `calendar.*` entities, and an optional dashboard card.
> Powered locally by the MIT-licensed [`skole-parser`](https://github.com/taskero-dk/skole-parser) via [`DKAnord/aula-local-engine`](https://github.com/DKAnord/aula-local-engine) (100% read-only against Aula, ~105 MB RSS / ~23 MB V8-heap, `< 50 ms`).

**100 % lokal dansk Aula-motor (`ai_task`) og valgfri familiepakke i Home Assistant - uden cloud-AI, API-nøgler eller tung lokal LLM.**

### Sådan hænger delene sammen (du installerer kun 2 ting)
```text
[1. Add-on: aula-local-engine] ──▶ [2. HACS: aula-smart-ha (denne)] ──▶ [3. Home Assistant]
    Kører analysen lokalt            Giver HA en lokal ai_task            • Kun motor: vælg i PHome Aula / automationer
    (~105 MB RSS / ~23 MB V8-heap)   (+ valgfri lister, kalender & kort)  • Fuld pakke: tilføj egne børn fra scaarup/aula
```
*Selve sprogmotoren ([`taskero-dk/skole-parser`](https://github.com/taskero-dk/skole-parser), MIT) er allerede pakket ind i Add-on'en - du skal aldrig installere den selv.*

### To måder at bruge integrationen på
1. **Kun lokal `ai_task`-motor (0 ekstra Aula-sensorer):** Lad børnefeltet stå tomt i opsætningen. Så får du kun `ai_task.aula_smart_local_lokal_skole_parser` + `motorstatus`, som kan vælges direkte i Home Assistants `ai_task.generate_data` - både i egne automationer/scripts og som lokal AI-erstatning i andre Aula-integrationer (fx [PHome Aula](https://github.com/Vuzeoc/phome-aula), en separat uofficiel HA-integration der læser Aula-beskeder via `ai_task`). Ingen cloud-AI, ingen Ollama/GPU (~105 MB RSS / ~23 MB V8-heap før OCR/ONNX) og `0` ekstra kald mod Aula.
2. **Fuld lokal Aula-pakke (valgfrit):** Vælg dine [`scaarup/aula`](https://github.com/scaarup/aula)-børnesensorer for også at få huskelister, forældreopgaver, ugeplanlæser med Tap-to-Source, renset man–fre-skema, fødselsdage, skole-hjem-samtaler, lur-tidslinje til dagtilbud, lokal PDF-/seddel-scanner, native `todo.*` / `calendar.*`-entiteter, 6 støjfri Blueprints og det medfølgende dashboard-kort (`custom:aula-smart-card`).

---

## Hvorfor lokal analyse?

- **Nul cloud-AI og nul API-nøgler:** Dine børns ugeplaner, opslag, beskeder og fysiske skolesedler forlader aldrig dit eget hjemmenetværk.
- **Nul Recorder-bloat:** Tunge og rige data (fulde ugeplaner, 5-dages skema, fødselsdage, samtaler, søvnintervaller og skjulte punkter) leveres *on-demand* over Home Assistants WebSocket API (`aula_smart/get_rich_data`) i stedet for at fylde Recorder-databasen, og alle sensorattributter holdes under HA Recorders 16 KB-grænse.
- **Hurtig og stabil:** Analyserer hele familiens ugeplaner, 14 dages skema, opslag og beskeder på `< 1 sek.` uden rate-limits eller `503 high demand`-fejl.
- **Forstår danske skoler og daginstitutioner:** Virker med **EasyIQ**, **MinUddannelse**, **Meebook**, **Docendo** samt børnehaver og vuggestuer - inkl. bevægelse ≠ idræt, aflyst idræt/bibliotek på tværs af opslag og skema, temauger, fridage, MobilePay Box og SMS-svarfrister.
- **100 % read-only mod Aula:** Skriver aldrig til Aula og markerer aldrig beskeder eller opslag som læst.
- **Klar uden YAML og nul persondata:** Finder automatisk motoren, dine 1–4+ børn (`🏫` skole / `🧸` dagtilbud) samt `calendar.fodselsdage_*` og `calendar.samtaler_*` fra Aula-integrationen uden manuelle template-sensorer.

---

## Installation (3 hurtige trin)

*Forudsætning: [`scaarup/aula`](https://github.com/scaarup/aula) er allerede installeret (kan springes over, hvis du kun vil bruge den lokale `ai_task`-motor).*

### Trin 1 - Start den lokale motor (1 klik i HAOS)

[![Tilføj Add-on Repository i Home Assistant](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2FDKAnord%2Faula-local-engine)

Klik **Tilføj**, installer **Aula Local Engine (skole-parser)** og klik **Start**. Integrationen finder selv motoren automatisk.

<details>
<summary>Bruger du Home Assistant Container / Docker eller et andet add-on-værtsnavn?</summary>

- **Docker (`docker-compose`):** Kør `aula-local-engine` med [`docker-compose.example.yml`](https://github.com/DKAnord/aula-local-engine/blob/main/docker-compose.example.yml) i [`DKAnord/aula-local-engine`](https://github.com/DKAnord/aula-local-engine). Brug `http://aula-local-engine:8787` (fælles Docker-netværk, anbefalet) eller `http://127.0.0.1:8787` (`network_mode: host`).
- **Manuel HAOS Add-on-adresse:** Find værtsnavnet under **Add-on -> Info -> Værtsnavn** og indtast `http://<værtsnavn>:8787` (standard: `http://77e7bd71-aula-local-engine:8787` eller `http://local-aula-local-engine:8787`).

</details>

### Trin 2 - Installer integrationen i HACS og tilføj i UI

[![Åbn i HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=DKAnord&repository=aula-smart-ha&category=integration)
[![Tilføj Aula Smart (Local) i Home Assistant](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=aula_smart)

1. Download via HACS og genstart Home Assistant.
2. Klik **Tilføj integration** -> bekræft den fundne motor -> vælg dine Aula-børnesensorer *(eller **lad børnefeltet stå tomt** for **Kun motor / `ai_task`-tilstand** med 0 ekstra Aula-sensorer)*.

### Trin 3 - Brug den lokale motor (eller tilføj kortet)

- **Bruger du motoren sammen med en anden integration (fx [PHome Aula](https://github.com/Vuzeoc/phome-aula)) eller i egne automationer:** Vælg **`Aula Smart (Local) Lokal skole-parser`** (`ai_task.aula_smart_local_lokal_skole_parser`) som din AI Task-entitet. Da al analyse sker lokalt på dit eget netværk, behøver du hverken API-nøgle eller anonymisering.
- **Bruger du den fulde pakke med dashboard-kortet:** Genindlæs browser/app -> **Rediger dashboard -> + Tilføj kort -> Aula Smart (Local)** (`custom:aula-smart-card`). Alt tilpasses visuelt uden YAML. *(Vil du hellere bygge selv med indbyggede HA-kort, så se tabellen nedenfor eller [`dashboards/diy_native_entities.yaml`](dashboards/diy_native_entities.yaml).)*

> **Hvorfor 2 repositories (Add-on + HACS)?** Home Assistant tillader kun ren Python i HACS-integrationer, mens den danske `skole-parser` og lokal PDF-/OCR-behandling kører i Node.js/TypeScript. Derfor lever motoren som en letvægts Add-on/Docker-container ([`DKAnord/aula-local-engine`](https://github.com/DKAnord/aula-local-engine)), og HA-broen i HACS ([`DKAnord/aula-smart-ha`](https://github.com/DKAnord/aula-smart-ha)) udstiller den som en indbygget `ai_task`-entitet og valgfri entiteter/kort - samme model som Frigate, Whisper og Music Assistant.

---

## Entiteter du får ud af boksen (byg også dine egne kort)

Du behøver **ikke** bruge det medfølgende custom card. Integrationen opretter 11 samlede familieentiteter + 3 entiteter pr. barn (f.eks. 20 entiteter for 3 børn på HA 2025.8+) på tværs af 14 entitetstyper med flade, læsevenlige attributter - klar til standard **Tile**, **To-Do**, **Calendar**, **Markdown**, **Mushroom**, **Bubble Card** og automationer/TTS:

| Entitet | Tilstand (`state`) | Flade attributter og brug til egne kort |
| --- | --- | --- |
| `sensor.aula_smart_local_naeste_skoledag` | Antal upakkede punkter til aktiv/næste skoledag | `active_day`, `active_day_label` (*I dag* / *I morgen* / *Mandag 14/12*), `summary` (1-linjes tekst), `total_count`, `completed_count`, `remaining_count`, `percent_ready`, `items`, `source_unavailable` |
| `sensor.aula_smart_local_husk` | Samlet antal kommende huskepunkter | `active_day_count`, `remaining_active`, `active_summary`, `items`, `today_items`, `tomorrow_items`, `active_day_items`, `children_status`, `active_lessons` / `today_lessons` / `tomorrow_lessons`, `source_unavailable` |
| `sensor.aula_smart_local_husk_<barn>` | Kommende huskepunkter for barnet | Flade statusfelter direkte på toppen: `presence_state`, `location`, `check_in`, `check_out`, `picked_up_short`, `sleep_today`, `institution_type`, `active_day_count`, `remaining_active`, `active_summary`, `lessons_summary`, `active_lessons`, `items`, `active_items` |
| `sensor.aula_smart_local_foraeldreopgaver` | Antal åbne forældreopgaver | `next_task` (1-linjes næste opgave m. frist), `summary`, `open_count`, `items`, `source_unavailable` |
| `sensor.aula_smart_local_opslag` | Antal relevante opslag/beskeder | `posts_enabled` (`true`/`false`), `total`, `items` (opt-in, slået fra som standard - 100 % read-only) |
| `sensor.aula_smart_local_motorstatus` | `ok` / `source_unavailable` / `degraded` | Diagnostik: `parser_version`, `elapsed_ms`, `source_unavailable`, OCR/ONNX-status |
| `binary_sensor.aula_smart_local_klar_til_skole` | `on`, når hele familiens skoletaske er klar | `percent_ready`, `completed_active`, `remaining_active`, `total_active`, `active_day_label`, `summary`, `source_unavailable` |
| `binary_sensor.aula_smart_local_klar_til_skole_<barn>` | `on`, når barnets skoletaske er klar | `child`, `percent_ready`, `remaining_active`, `total_active`, `active_day_label`, `summary`, `source_unavailable` |
| `todo.aula_smart_local_pakkeliste` | Samlet afkrydsbar pakkeliste (alle børn) | Direkte klar i HA's indbyggede `todo-list`-kort - synkroniserer afkrydsning med alle sensorer og børnelister |
| `todo.aula_smart_local_pakkeliste_<barn>` | Afkrydsbar pakkeliste pr. barn | Direkte klar i HA To-Do (husker afkrydsning og skjulte punkter på tværs af opdateringer; danske `æ/ø/å` normaliseres som `ae/o/a`, f.eks. `Søren` -> `_soren`, `Åse` -> `_ase`) |
| `todo.aula_smart_local_foraeldreopgaver` | Afkrydsbar forældreopgaveliste | Med frist, MobilePay Box og kildecitat |
| `calendar.aula_smart_local_skolekalender` | Indbygget HA-kalender | Ture, deadlines, fødselsdage og skemaændringer (0 synk-scripts, 0 dubletter) |
| `button.aula_smart_local_opdater_nu` | Knap (`mdi:refresh`) | 1-klik øjeblikkelig lokal genanalyse |
| `ai_task.aula_smart_local_lokal_skole_parser` | Lokal `ai_task`-entitet (HA 2025.8+) | Kan vælges i HA's `ai_task.generate_data` i automationer, scripts og andre integrationer til lokal dansk tekstanalyse og PDF-/billed-OCR - 0 cloud-AI |

> **Fail-safe ved Aula-udfald:** Hvis Aula-integrationen midlertidigt går `unavailable` (f.eks. ved Aula-vedligeholdelse), beholder alle entiteter automatisk sidste kendte pakkeliste, børnestatus og skema i stedet for at nulstille til `0`, og sætter `source_unavailable: true` på sensorerne.

---

## Dashboard-kortet `custom:aula-smart-card` (v0.6.7)

Kortet registreres automatisk ved opstart på integrationens egen statiske sti (`/aula_smart/aula-smart-card.js`, rører ikke `/config/www/`), understøtter HA Sections auto-højde og kan tilpasses direkte via **Visual Card Editor** i Home Assistant UI uden YAML.

### Funktioner i kortet

- **Papir & Ler-design, døgnrytme-header og automatisk weekend-til-mandag-skift:** Roligt design med automatisk weekend-skift fra fredag aften (*I dag* → *I morgen* → *Mandag 14/12*), så skoletasken og mandagens skema vises klar i weekenden.
- **Live børnestatus, skoletaske-fremskridt og spotlights:** Adaptivt grid til 1–4+ børn med `7 → SFO`, korte afhenternavne (`Far`/`Mor`), skoletaske-bar (`3/5 pakket` → `✓ Klar til i morgen!`), **Forældre-spotlight** (nærmeste frist) samt **Samtale-spotlight**, når en booket skole-hjem-samtale ligger inden for 14 dage.
- **Daggrupperet tidslinje, 3-vejs afkrydsning samt Skjul & Fortryd:** Aktive punkter ligger øverst på mobil med 3-vejs status (`pakket` / `udfoert` / `Set ✓`), 1-klik **MobilePay Box**-kopiering og SMS-svarlink. Uønsket støj kan skjules fra `ⓘ`-panelet (`Skjul punkt`) med 6 sek. **`Punkt skjult · Fortryd`**-toast og **`Skjulte punkter (N)`** med `Gendan` (synkroniseret på tværs af sensorer, `todo.*`, `calendar.*` og `binary_sensor.*`).
- **Fuld `Ugeplan`-læser (*Denne uge / Næste uge*) + Tap-to-Source:** Læs rensede ugebreve pr. barn i kortet - og tryk **`Åbn i ugeplan →`** i et punkts `ⓘ`-kildecitat for at hoppe til det markerede afsnit i ugeplanen.
- **Renset skema (`Dag | Uge (man–fre)`):** Automatisk UTC→lokal dansk tid, fjernelse af lærernavne og `PÆD`/`Støt`/`TIMA`-støj samt sammenlægning af dobbeltlektioner. Skift mellem dagens/næste skoledags skema og fuld **man–fre-ugeoversigt** med fremhævning af `Idræt`, `Svømning`, `Bibliotek` og `Udeskole`.
- **Fødselsdage, skole-hjem-samtaler og lur-tidslinje til dagtilbud:**
  - Finder automatisk `calendar.fodselsdage_*` (næste 35 dage med `I dag` / `I morgen` / `Om X dage`-mærkater) og `calendar.samtaler_*` (næste 60 dage) fra Aula-integrationen.
  - Viser dagens lur fra `sleepIntervals` som en diskret `12:15–13:45 (1t 30m)`-chip på dagtilbudsbørn (datovalideret mod i dag, så gårsdagens lur ikke vises).
- **Scan / Upload af fysisk skoleseddel og PDF:** Tag et billede fra mobilen eller upload en PDF fra kortets header. Lokalt PDF-tekstlag / dansk Tesseract OCR + `skole-parser` udtrækker redigerbare udkast (titel, dato, type, barn), som du bekræfter i 2 trin før **`Gem til overblik`** - helt lokalt.
- **Lokal søgning i kortet:** Filtrerer direkte i browseren på tværs af pakkeliste, forældreopgaver, opslag, ugeplaner, skema, fødselsdage og samtaler uden ekstra backend-kald.

### Pick-and-Choose i Visual Card Editor

- **3 layouts:** `standard` (mobil/desktop), `compact` (Daily Driver-stribe på forsiden) og `wall_tablet` (bredt 2-kolonners vægskærms-layout).
- **4 farvetemaer:** `auto` (følger HA lys/mørk), `nordic_pine`, `ocean_slate` og `warm_clay`.
- **Individuelle sektioner (alle kan slås til og fra i UI-editoren):**
  - `show_status_strip` - live børnestatus (kommet / SFO / hentet)
  - `show_sleep_timeline` - lur-chip til dagtilbud (`💤`)
  - `show_pack_progress` - skoletaske-fremskridt
  - `show_husk` - huskeliste (*I dag / I morgen / Kommende*)
  - `show_weekplan_tab` - `Ugeplan`-fane (*Denne uge / Næste uge* + Tap-to-Source)
  - `show_parent_tasks` - forældreopgaver og spotlight
  - `show_posts` - støjfri opslag (*Stille indbakke*)
  - `show_schedule` - skema (`Dag` og `Uge (man–fre)`)
  - `show_birthdays_meetings` - fødselsdage (`🎂`) og skole-hjem-samtaler (`🤝`)
  - `show_slip_scanner` - skoleseddel- og PDF-scanner (`📷`)
  - `show_search` - lokal hurtigsøgning (`🔍`)
  - `show_completed` - afkrydsede punkter
  - `show_refresh_button` - opdater-knap (`↻`)
- **Indbygget demo-tilstand (`demo_children: 1..4`):** Sæt `demo_children: 1`, `2`, `3` eller `4` i editoren for straks at afprøve hele v0.6.7-oplevelsen (inkl. Papir & Ler-layout, ugeplaner, man–fre-skema, fødselsdage, booket samtale og lur-chip til dagtilbud) med anonymiserede danske demodata.

```yaml
type: custom:aula-smart-card
title: Skole & Husk
layout: standard          # standard | compact | wall_tablet
accent_theme: auto        # auto | nordic_pine | ocean_slate | warm_clay
show_weekplan_tab: true
show_birthdays_meetings: true
show_slip_scanner: true
show_search: true
show_sleep_timeline: true
demo_children: 0          # 0 = live data, 1..4 = anonymiseret demo-forhåndsvisning
```

### 5 færdige dashboard-skabeloner (`dashboards/`)

Kopier eller lad dig inspirere af de 5 medfølgende pick-and-choose-skabeloner i [`dashboards/`](dashboards/):

- [`dashboards/diy_native_entities.yaml`](dashboards/diy_native_entities.yaml) - **Byg-selv med 100 % indbyggede HA-kort** (`tile`, `todo-list`, `calendar`, `markdown`, `heading`) helt uden custom card.
- [`dashboards/mobile_overview.yaml`](dashboards/mobile_overview.yaml) - Komplet mobiloverblik med ugeplan, skema, fødselsdage, samtaler og seddelscanner.
- [`dashboards/wall_tablet.yaml`](dashboards/wall_tablet.yaml) - Bredt 2-kolonners vægtablet-layout med man–fre-skema, ugeplan, fødselsdage og samtaler.
- [`dashboards/compact_daily_driver.yaml`](dashboards/compact_daily_driver.yaml) - Kompakt Daily Driver-kort + `Klar til skole`-indikator til din hovedside.
- [`dashboards/per_child_tabs_example.yaml`](dashboards/per_child_tabs_example.yaml) - Separate faner pr. barn via `child_filter` (f.eks. skolebarn med ugeplan/skema vs. dagtilbudsbarn med lur-chip).

---

## Services og WebSocket API (også til fysiske skolesedler og n8n)

### Home Assistant Services
- `aula_smart.refresh` - tving øjeblikkelig lokal genanalyse (sikker til vægtablets uden admin-rettigheder).
- `aula_smart.parse_text` - analyser vilkårlig dansk tekst lokalt og få JSON-handlinger retur (kan valgfrit gemmes som note i overblikket).
- `aula_smart.parse_media` *(kræver administrator)* - analyser lokal PDF eller foto af skoleseddel fra en godkendt (allowlisted) HA-filsti (lokalt PDF-tekstlag + dansk Tesseract OCR + `skole-parser`).

### Home Assistant WebSocket & HTTP API (nul Recorder-bloat)
Bruges automatisk af `custom:aula-smart-card` og kan også kaldes fra egne kort:
- `aula_smart/get_rich_data` - henter rensede ugeplaner (`week_plans`), 5-dages man–fre-skema (`week_schedules`), fundne fødselsdage (`birthdays`), bookede samtaler (`meetings`), lur-intervaller for dagtilbud (`sleep_by_child`), SMS-kontaktdata (`rsvp_contacts`) og telefonnummer-baserede MobilePay-numre (`mobilepay_contacts`, begge holdt ude af entitetsattributter), skjulte punkter (`dismissed_items`) og maskerede opslag (`posts`).
- `POST /api/aula_smart/parse_upload` - autentificeret HTTP multipart-upload af billede eller PDF (op til 10 MB) til lokal OCR + `skole-parser` og returnerer redigerbare udkast (`draft_actions`) uden at gemme eller belaste WebSocket-forbindelsen.
- `aula_smart/save_draft` - gemmer brugerens godkendte skoleseddel-udkast fast i `.storage` og genanalyserer straks.
- `aula_smart/dismiss_action` - skjuler eller gendanner et punkt fast på tværs af sensorer, `todo.*`, `calendar.*` og `binary_sensor.*`.

---

## 6 Pick-and-Choose Blueprints (1-klik import)

Alle 6 Blueprints understøtter **flere modtager-telefoner (`notify_devices`)** i samme automatisering og indeholder nul persondata.

| Blueprint | Hvad den gør | 1-klik import |
| --- | --- | --- |
| **Tjek-ind / Tjek-ud (multi-barn og støjfri)** | Én automatisering til 1–4+ børn og begge forældre. Oversætter `7 → SFO`, viser valgfrit placering/`exitWith` og filtrerer natlige `Ikke kommet` / `Ferie/Fri` / `n/a` / `unavailable` fra. | [![Importer](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FDKAnord%2Faula-smart-ha%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Faula_smart%2Fpresence_notify.yaml) |
| **Aften-pakkepåmindelse** | Sender kl. 19:00 morgendagens uafkrydsede pakkeliste og forældreopgaver med frist i morgen - helt tavs, hvis listen er tom. | [![Importer](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FDKAnord%2Faula-smart-ha%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Faula_smart%2Fevening_pack_notify.yaml) |
| **Morgenbriefing** | Valgfrit tidspunkt (standard kl. 07:00) og kun hverdage. Sender dagens uafkrydsede huskepunkter samt eventuelle skemaændringer/ture - helt tavs, hvis listen er tom. | [![Importer](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FDKAnord%2Faula-smart-ha%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Faula_smart%2Fmorning_briefing_notify.yaml) |
| **Push ved nye forældreopgaver** | Øjeblikkelig lokal push ved nye svarfrister, MobilePay-betalinger, samtykker eller forældremøder (sammenligner på opgave-ID, 0 cloud-AI-kald). | [![Importer](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FDKAnord%2Faula-smart-ha%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Faula_smart%2Fnew_weekplan_notify.yaml) |
| **Push ved relevante opslag (støjfri)** | Sender titel + lokal opsummering kun for nyopdagede opslag/beskeder med konkrete handlinger - nul spam for rene info-opslag (kræver, at `enable_posts_messages` er slået til i indstillingerne). | [![Importer](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FDKAnord%2Faula-smart-ha%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Faula_smart%2Frelevant_post_notify.yaml) |
| **Aula Health Watchdog (valgfri)** | Overvåger Aula-børnesensorer og `motorstatus` uafhængigt af hinanden. Kan automatisk genindlæse Aula (med indbygget pause/rate-limit) ved længere tids `unavailable` (standard 30 min.) og give besked ved vedvarende fejl eller `degraded` motor. | [![Importer](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FDKAnord%2Faula-smart-ha%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Faula_smart%2Faula_health_watchdog.yaml) |

---

## Feedback, ønsker og Meebook / andre skoleplatforme

Danske skoler og daginstitutioner formulerer ugeplaner og opslag på mange forskellige måder (**Meebook**, **EasyIQ SkolePortal**, **MinUddannelse**, **Docendo** og børnehaver/vuggestuer). Hvis noget ikke blev fanget korrekt - eller hvis du har en idé til kortet eller en ny funktion - kan du sende feedback med 1 klik via vores [GitHub Issue-skabeloner](https://github.com/DKAnord/aula-smart-ha/issues/new/choose):

- **[Manglende eller forkert huskepunkt (`parser_miss`)](https://github.com/DKAnord/aula-smart-ha/issues/new?template=parser_miss.yml):** Vælg skoleplatform (inkl. **Meebook**) og kildetype (ugeplan, skema, opslag eller PDF/seddel), og indsæt et anonymiseret tekstuddrag uden navne, skoler eller telefonnumre.
- **[Idé eller ønske til ny funktion (`feature_request`)](https://github.com/DKAnord/aula-smart-ha/issues/new?template=feature_request.yml):** Forslag til dashboard-kortet, DIY-entiteter, Blueprints, dagtilbud eller nye platforme.
- **[Fejlrapport (`bug_report`)](https://github.com/DKAnord/aula-smart-ha/issues/new?template=bug_report.yml):** Ved fejl i integrationen, kortet eller en Blueprint. Vedhæft gerne **Indstillinger -> Enheder og tjenester -> Aula Smart (Local) -> ⋮ -> Download diagnostik** (indeholder udelukkende tællere og versioner - 0 persondata).
- *Gælder problemet Aula-login, MitID eller manglende børnesensorer? Opret i stedet en sag på [`scaarup/aula/issues`](https://github.com/scaarup/aula/issues).*

---

## Vedligeholdelse og kreditering

- **Underliggende Aula-forbindelse:** Bygger oven på [`scaarup/aula`](https://github.com/scaarup/aula) (`GPL-3.0`, 100 % read-only separat companion via Home Assistants entiteter og services).
- **Dansk sprogmotor:** Vedligeholdes ét sted i [`taskero-dk/skole-parser`](https://github.com/taskero-dk/skole-parser) (MIT) og synkroniseres automatisk ind i [`DKAnord/aula-local-engine`](https://github.com/DKAnord/aula-local-engine).

*Aula Smart (Local) er et uafhængigt open source-forældreværktøj og er ikke tilknyttet KOMBIT A/S, Aula eller MitID.*
