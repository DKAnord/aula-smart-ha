# Changelog

## 0.6.8 - Code-review-hærdning: storage-retry, frister, skema- & titelgrænser

- **Storage- & fallback-sikkerhed (`AS-01`, `AS-02`, `AS-05`):** Rejser nu `ConfigEntryNotReady` (automatisk HA setup-retry) ved operationelle `.storage`-læsefejl i stedet for at starte med tom state (mens korrupt JSON stadig gendannes), afgrænser engine-only fallback til engine-only snapshots, og omdanner ugyldige `/health`-capability-blokke til `EngineConnectionError`.
- **Søskende-, AI- & fristrettelser (`AS-03`, `AS-04`, `AS-06`, `AS-07`):** Scoper automatiske note-ID'er til barnet, bevarer eksplicit tom `enabled_gear_rules` i AI week-plan kald, medtager `deadline` i `urgent`-klassificering, og bevarer separat redigerbar `deadline` (normaliseret til `YYYY-MM-DD`) gennem slip-review og `save_draft`.
- **Skema- & payload-paritet (`SP-05`-spejl, `AE-06`, `AS-08`):** Fletter kun tilstødende lektioner i `aula_collector.py` når noter er kompatible (aflyste/forskellige noter holdes adskilt, mens manglende rum-note på fortsættelsesblokke fortsat flettes), trunkerer overdimensionerede Aula-titler/`id`/`publishedAt` til motorens 256-tegns grænse mens den fulde titel bevares HTML-escaped i `html`, og tilføjer et fastlåst `engine-contract` CI-job mod `aula-local-engine`.

## 0.6.7 - HACS-review: telefonbaseret MobilePay, maskeringsfinpudsning & Recorder-beskyttelse

- **MobilePay-telefonnumre ude af entitetsattributter (`phone_privacy.py`, `sensor_helpers.py`, `calendar.py`, `todo.py`, `rich_data.py`, `aula-smart-card.js`):** Udelader 8-cifrede (og `+CC`/`00CC`) telefonbaserede `mobilePayBox`-værdier fra `mobilepay_box`-sensorattributten samt kalender- og To-Do-beskrivelser (`Beløb: X kr.` bevares); ægte bokskoder som `1234AB` og `54321` forbliver uændrede. Telefonbaserede MobilePay-numre leveres i stedet via `aula_smart/get_rich_data` (`mobilepay_contacts`) og lægges ind i kortet, så kopier-knappen virker uændret.
- **Udvidet telefonmaskering & Recorder-hygiejne (`phone_privacy.py`, `slug_helpers.py`, `calendar.py`, `aula_collector.py`, `active_window.py`, `rich_data.py`):** Udskilt i `phone_privacy.py` (`slug_helpers.py` re-eksporterer). Bevarer årstalsintervaller (`2026-2027`, `2020-2025`) og URL-stier (`https://example.invalid/12345678`) samt klokkeslæt (`08.00-13.15`), samtidig med at `SMS/20304050`, `tlf./20 30 40 50`, blandede separatorer, `2030.4050` og `(20) 30 40 50` maskeres. Tilføjet `_unrecorded_attributes` (`message`, `location`, `description`) på `AulaSmartCalendar`, maskering på `location`, skemanoter, WS `dismissed_items` og `posts` (via `compact_post()`), samt filtrering af telefonnumre i `format_picked_up_short()` (også gennem `active_window.py`).

## 0.6.6 - HACS-review: privatliv i entitetsattributter & HTTP multipart-upload

- **Privatliv & telefonnummer-maskering (`slug_helpers.py`, `sensor_helpers.py`, `calendar.py`, `todo.py`, `aula_collector.py`, `rich_data.py`):** Fjernede `rsvp_phone` og `sms_rsvp_href` fra sensorattributter samt telefonlinjer fra kalender- og To-Do-beskrivelser; maskerede telefonnumre og `sms:`/`tel:`-URI'er i citater, titler, opslag og børnekommentarer via `mask_phone_numbers()` før trunkering; flyttede RSVP SMS-kontaktdata til `aula_smart/get_rich_data` (`rsvp_contacts`) så kortets SMS-knap fortsat virker uden PII i entitetsattributter.
- **HTTP multipart-upload i stedet for base64 over WebSocket (`upload_view.py`, `websocket_api.py`, `__init__.py`, `manifest.json`, `aula-smart-card.js`, `README.md`):** Erstattede WebSocket-kommandoen `aula_smart/parse_upload` med et autentificeret `HomeAssistantView` (`POST /api/aula_smart/parse_upload`) med streamet 10 MB-grænse via `hass.fetchWithAuth` og `FormData`, flyttede `http` til `dependencies`, og ensrettede 10 MB-grænsen på tværs af backend, kort og README.
- **Privatlivs-, SSRF- & diagnostikhærdning:** Blokeret C0/DEL-kontroltegn, afsluttende punktum (`169.254.169.254.`), `0.0.0.0/8`, ugyldige IPv6- og ikke-kanoniske oktal-/hex-/heltals-/korte IPv4-formater i `validate_engine_url()`, afvist kontroltegn (rå og `%00`–`%1f`/`%7f`) samt ekstra `&`-parametre i `sanitize_sms_href()`, brudt `__cause__`-kæden (`from None`) og fjernet URL/query/svar-body fra `EngineConnectionError` i `engine_client.py`, samt indsnævret `diagnostics.py` med allowlist/semver-validering på `institution_types`, `parser_version`, `enabled_gear_rules`, numeriske felter og case-insensitiv rekursiv `TO_REDACT`-redaktion (+ regressionstests).
- **Backend & sikkerhedshærdning:** Rettet `probatio.Schema`/HA `selector.Selector`-serialisering i `ai_task.py`, erstattet `_force_next`-bool med sekvenstællere og ryddet `_last_input_hash` ved `EngineConnectionError` i `coordinator.py`, skiftet 5 `from err` til `from None`, strammet `sanitize_sms_href()` + link-local/unspecified IP-blokering + `allow_redirects=False`, tilføjet per-entry/bruger OCR-upload throttling og `async_remove_entry`, og opdateret `OptionsFlow` til HA `2024.12+`.
- **Frontend-kort (`aula-smart-card.js`):** Rettet WCAG-kontrast (fjernet opacity på `.circ-meta`/`.feedback-link`, `.day-bar-count` baggrund), `.cc-sleep` `box-sizing: border-box` og smal-kort wrapping, `_maybeFetchRichData()` cache-nøgle m. `husk_entity`, demo→live kladderydning, detach/reattach flag-reset (`_refreshing`, `_copiedBox`, `_toast`, `_richLoading`), `unknown`-tilstand, `aria-label` på scanner-felter samt +3 pytest- og sektion 20 JS-regressionstests.

## 0.6.5 - Privatlivs-, recorder- & ai_task-hærdning

- **Privatliv & fejlredaktion (`diagnostics.py`, `coordinator.py`, `ai_task.py`, `websocket_api.py`):** Saniterer motorfejl via `sanitize_last_error()`, fjerner børnenavne fra advarselslogs og strammer base64-uploadvalidering via `content_base64` på executor-tråden.
- **Recorder-hygiejne (`sensor.py`, `binary_sensor.py`):** Udvider `_unrecorded_attributes` på sensorer og binære `Klar til skole`-sensorer, så midlertidige børne-/status-/URL-attributter ikke skriver unødigt til Recorder.
- **Lokal `ai_task` & kort (`ai_task.py`, `aula-smart-card.js`, `release.yml`):** Finpudser ugeplan-genkendelse og `*_json`-felter (`events_json`, `husk_json`, `actions_json`, `parent_tasks_json`), indsnævrer idræts-fremhævning i kortet (fjerner falsk match på `bevægelse`), udskifter demo-MobilePay Box med placeholder `1234AB` og fjerner den duplikerede `dist/aula-smart-card.js` (release pakker nu direkte fra `custom_components/aula_smart/frontend/aula-smart-card.js`).

## 0.6.4 - HA Core & HACS-hærdning (MRO, event-loop, Lovelace 2024.12+, WS-sikkerhed & reconfigure)

- **Lokal `ai_task` (`ai_task.py`):**
  - Retter arverækkefølgen (MRO) til `(CoordinatorEntity[AulaSmartCoordinator], ai_task.AITaskEntity)`, så `available`-tilstand og koordinator-opdateringer følger motorens status.
  - Genbruger fælles `device_info(entry)` fra `sensor_helpers.py` (undgår Device Registry-konflikt) og flytter `mimetypes.guess_type()` ind i executor-tråden i `_read_attachment_bytes()`.
- **Opstart, Lovelace & services (`__init__.py`, `coordinator.py`):**
  - Erstatter synkron `importlib.util.find_spec()` på event-loopet med zero-I/O-tjek (`sys.modules` / `Platform.AI_TASK`).
  - Retter automatisk Lovelace-ressourceregistrering for både HA 2024.12-2025.1 (`dict`) og 2025.2+ (`LovelaceData`), kalder `async_load()` før opslag og beskytter mod YAML-tilstand.
  - Tilføjer eksplicit `vol.Schema({})` på `aula_smart.refresh`, 50.000 tegns maksgrænse på `aula_smart.parse_text` og 12.000 tegns loft på gemte noter i `coordinator.async_add_note()`.
- **WebSocket-hærdning (`websocket_api.py`):**
  - Tjekker 10 MB base64-grænsen før dekodning, flytter `base64.b64decode()` til executor-tråden, strammer `items`-skemaet i `aula_smart/save_draft` til `[dict]` og redakterer interne fejl/URL'er i `send_error` (bevarer adgang for husstandens tablets).
- **Reconfigure, oversættelser & dokumentation (`config_flow.py`, `strings.json`, `translations/`, `README.md`, `aula-smart-card.js`):**
  - Rydder eventuel gammel `children`-nøgle fra `options` og opdaterer integrationstitlen ved skift mellem Kun motor (0 børn) og Fuld pakke i Reconfigure.
  - Fjerner ubrugt `no_children_selected`-oversættelsesnøgle, opdaterer `README.md` (RAM-tal, 11 familieentiteter / 14 entitetstyper, version `v0.6.4`) og skifter demo-SMS-nummer til `12345678`.

## 0.6.3 - Lokal `ai_task` ugeoverblik-opgradering (flerbørns-sektioner, linjeskift & `/v1/reconcile`-udstyrsregler)

- **Lokal `ai_task` (`ai_task.aula_smart_local_lokal_skole_parser`):**
  - Opdeler flerbørns-prompter med `=== <Barn> ===`-sektioner pr. barn og bevarer barnenavn i både `tekst`/`resume` og `husk`-feltet.
  - Gendanner strukturelle linjeskift før ugedags-overskrifter, dato-punkter og lektionstider, når eksterne integrationer sender fladgjort HTML-ugeplanstekst.
  - Router ugeplan-/ugeoverblik-kald via `/v1/reconcile`, så `ai_task`-brugere (fx `phome_aula.ugens_overblik`) automatisk får fulde lokale udstyrsregler med (`Husk idrætstøj`, `Husk biblioteksbøger`, `Husk svømmetøj` m.fl.).

## 0.6.2 - Recorder-hygiejne (`_unrecorded_attributes`) & dublet-dedup for fælles opslag

- **Recorder-hygiejne (`sensor.py`):** Udelukker `updated`, `elapsed_ms` og store liste-/skema-attributter via `_unrecorded_attributes` på alle sensorer, så Home Assistants Recorder-database undgår tusindvis af overflødige skriveoperationer (UI, kort og templates ser stadig 100 % af attributterne live).
- **Dublet-dedup for fælles opslag (`storage_helpers.py`):** Når et fælles opslag uden barnenavn (`child: ""`) matcher samme dato og titel som et allerede kendt barn-specifikt punkt, foldes den barnløse dublet væk på tværs af `sensor`, `todo`, `calendar` og `binary_sensor`.

## 0.6.1 - Lokal `ai_task`-hærdning (tomme opslagsdage, emne-kontekst og klokkeslæt)

- **Lokal `ai_task` (`ai_task.aula_smart_local_lokal_skole_parser`):**
  - Undgår fallback til prompt-instruktioner på stille dage med `0` `<<<TAG ... TAG>>>`-datablokke (returnerer rent dansk svar og tomt `husk`-felt).
  - Sender besked-emne (`subjectHint`) samt `publishedDateIso` med til `skole-parser` og udtrækker start-/sluttidspunkter fra `timePlace` til `events_json` (`start`, `slut`, `hele_dagen`).

## 0.6.0 - Papir & Ler-redesign, Aula-udfald fail-safe, DIY-entiteter & hærdning

- **Papir & Ler-redesign af `custom:aula-smart-card`:**
  - Nyt roligt dansk forældre-design med Hero-fokuskort ("På skolen"-højdepunkter + skoletaske-fremskridt), bundankrede navigationsfaner, live `sync-clock`, tydeligt banner ved `source_unavailable` eller 0 konfigurerede entiteter samt automatisk WebSocket-retry og ren `disconnectedCallback()`-oprydning.
- **Fail-safe ved Aula-udfald & robust gendannelse:**
  - Bevarer sidste kendte pakkeliste, børnestatus og skema ved midlertidigt Aula-udfald (`source_unavailable: true`) i stedet for at nulstille til `0`, og gendanner pænt ved korrupt `.storage`.
- **DIY native HA-entiteter + 5 dashboard-skabeloner:**
  - Flade, tile-/markdown-venlige attributter (`sensor.aula_smart_local_naeste_skoledag`, per-barn `klar_til_skole_<barn>` & `husk_<barn>`, `todo.aula_smart_local_pakkeliste`) samt ny 5. dashboard-skabelon [`dashboards/diy_native_entities.yaml`](dashboards/diy_native_entities.yaml) helt uden custom card. Alle 5 dashboards opdateret til moderne HA `heading`-kort og `perform-action` (`button.press`).
- **Dansk `æ/ø/å`-slugging & Recorder 16 KB-hærdning:**
  - Konsistent dansk normalisering (`Søren` -> `_soren`, `Åse` -> `_ase`, `Lærke` -> `_laerke`) på tværs af backend og kort-entitetsopslag samt streng 16 KB Recorder-beskyttelse på alle sensor-attributter.
- **HAOS Add-on repo auto-discovery:**
  - Config Flow opdager nu automatisk både det officielle add-on-slug (`http://77e7bd71-aula-local-engine:8787`) og `http://local-aula-local-engine:8787`, og dokumenterer *Add-on -> Info -> Værtsnavn* samt Docker Container URLs.
- **Hærdede Blueprints & CI:**
  - Alle 6 Blueprints normaliserer nu `notify_devices`, beskytter mod `None`-enhedsnavne, diff'er nye forældreopgaver og opslag på ID, filtrerer `n/a` i `presence_notify.yaml` og undgår at `aula_offline`-cooldown blokerer `engine_degraded`.

## 0.5.0 - Komplet lokal skole- og familieoplevelse i HAOS

- **Nul Recorder-bloat via HA WebSocket API (`rich_data.py` & `websocket_api.py`):**
  - `aula_smart/get_rich_data` leverer rensede ugeplaner (`week_plans`), 5-dages lokale skemaer (`week_schedules`), auto-opdagede fødselsdage (`birthdays`), bookede samtaler (`meetings`), dagtilbud lur-intervaller (`sleep_by_child`), skjulte punkter (`dismissed_items`) og opslag (`posts`) *on-demand* uden at belaste Home Assistants Recorder-database.
  - `aula_smart/parse_upload` & `aula_smart/save_draft` driver indbygget 2-trins lokal scanning/upload af fysiske skolesedler og PDF'er (op til 10 MB, PDF-tekst + dansk Tesseract OCR + `skole-parser` → redigerbare udkast → gem til `.storage`).
  - `aula_smart/dismiss_action` gemmer skjulte punkter persistent i `.storage` og skjuler/gendanner straks på tværs af `sensor`, `todo`, `calendar` og `binary_sensor`.
- **Auto-opdagede fødselsdage, skole-hjem-samtaler & dagtilbud lur-tidslinje (0 opsætning):**
  - Auto-opdager `calendar.fodselsdage_*` (næste 35 dage med `I dag` / `I morgen` / `Om X dage`-piller) og `calendar.samtaler_*` (næste 60 dage + `🤝` Samtale-Spotlight inden for 14 dage) fra Aula-integrationen.
  - Udtrækker dagens lur fra `sleepIntervals` (strengt datovalideret mod dagens dato) og viser `sleep_today` som diskret `💤 12:15–13:45 (1t 30m)`-chip på børnekortet.
- **Komplet `custom:aula-smart-card` v0.5.0 & Visual Card Editor:**
  - **Fuld `Ugeplan`-fane** (*Denne uge / Næste uge* pr. barn) + **Tap-to-Source** (`Åbn i ugeplan →` fra `ⓘ`-kildecitat med fremhævet match).
  - **Skema-skuffe med `Dag | Uge (Man–Fre)`-skift** (renset 5-dages overblik med varm fremhævning af `Idræt`, `Svømning`, `Bibliotek`, `Udeskole`).
  - **📷 Skoleseddel-/PDF-scanner modal** (2-trins redigerbar bekræftelse + `Gemt til overblik ✓`-toast) & **🔍 Lokal hurtigsøgning** (0 ms på tværs af handlinger, opslag, ugeplaner, skema, fødselsdage og samtaler).
  - **Skjul støj (`Skjul punkt`) + 6 sek. `Punkt skjult · Fortryd`-toast** + `Skjulte punkter (N)` med 1-klik `Gendan`.
  - **5 nye pick-and-choose toggles i Visual Card Editor:** `show_weekplan_tab`, `show_birthdays_meetings`, `show_slip_scanner`, `show_search` og `show_sleep_timeline` (alle også fuldt demonstreret i `demo_children: 1..4`).
- **Opdaterede dashboard-skabeloner:** Alle 4 skabeloner i `dashboards/` udvidet med de nye v0.5.0-toggles uden PII.

## 0.4.0 — Lokalt skema, above-the-fold layout & dagtilbud-detektion

- **Skema-oprydning & lokal tidszone (`aula_collector.py`):** Konverterer UTC-lektioner til HA's lokale tidszone, fjerner lærernavne samt `PÆD`/`Støt`/`TIMA`-støj, udvider danske fagforkortelser (`DAN` → `Dansk`, `IDR` → `Idræt`, osv.) og sammenlægger sammenhængende dobbeltlektioner.
- **Automatisk dagtilbud-detektion:** Skelner præcist mellem skole (`🏫`) og børnehave/vuggestue (`🧸`), også ved opgradering af eksisterende konfigurationer.
- **Above-the-fold mobil-UX:** Sammenklappelig skema-stribe som standard i `standard`-layout, strammet Forældre-Spotlight så fristen aldrig afskæres på 390 px mobil, og 3-vejs afkrydsning (`pakket` / `udfoert` / `Set ✓`).

## 0.3.0 — Circadian header, Weekend→Mandag rollover & HA Sections auto-højde

- **Smart næste-skoledag rollover:** Fredag aften efter børnene er gået (samt lørdag og søndag) ruller automatisk frem til mandag (`Mandag DD/MM`, `is_weekend_rollover: true`) inkl. synkroniserede `active_lessons`.
- **Circadian header, daggrupperet tidslinje & korte afhenternavne (`picked_up_short`):** Oversætter f.eks. `"... (Far)"` → `Far` for ren 1-linjes mobilvisning, tilføjer Forældre-Spotlight og fjerner faste `rows` i `getGridOptions()` for fejlfri HA Sections auto-højde.

## 0.1.0 - Første udgivelse

- **Zero-YAML Config Flow & Options Flow:** Auto-opdager `aula-local-engine` samt 1–4+ børnesensorer og skoleskema-kalendere fra Aula-integrationen.
- **100 % lokal analyse uden cloud-AI:** Drevet af `skole-parser` (MIT, [`taskero-dk/skole-parser`](https://github.com/taskero-dk/skole-parser)) med ugeplaner, skema-sikkerhedsnet, kryds-kilde reconciler (`reconcileFamilyAulaPlan`), automatisk `I dag → I morgen`-skift (`Gået`/`Tjekket ud`/aftenvindue) og støjfri opslag/besked-triage (100 % read-only).
- **Native Home Assistant-entiteter (0 template-sensorer):** `sensor.*`, `binary_sensor.aula_smart_local_klar_til_skole`, `button.aula_smart_local_opdater_nu`, afkrydsbare `todo.*`-lister og native `calendar.aula_smart_local_skolekalender`.
- **Services:** `aula_smart.refresh`, `aula_smart.parse_text` og `aula_smart.parse_media` (lokal PDF-tekst + dansk Tesseract OCR).
- **Adaptivt Lovelace-kort (`custom:aula-smart-card`) + Visual Card Editor:** 3 layouts (`standard`, `compact`, `wall_tablet`), 4 temaer (`auto`, `nordic_pine`, `ocean_slate`, `warm_clay`), `demo_children: 1..4` og 4 færdige dashboard-skabeloner i `dashboards/`.
- **6 støjfri Pick-and-Choose Blueprints (multi-mobil)** samt privacy-safe Diagnostics uden PII.
