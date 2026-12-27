# DWD Weather Warnings · CAP beta

**2026.12.27b2 · Experimental Home Assistant custom component**

This independent fork reads the [official German DWD CAP STATUS archive](https://opendata.dwd.de/weather/alerts/cap/COMMUNEUNION_DWD_STAT/) for a fixed municipal warning area. It preserves current and advance warning sensor keys. It has no dependency on a separate PC, dashboard, or AppDaemon installation.

## Scope

- Use an existing verified nine-digit **COMMUNEUNION** identifier starting with **8**. A new entry uses the original WFS API to validate the ID, so initial setup can fail during a WFS outage. Names, other region types and device trackers continue to use WFS. Each CAP entry downloads its own snapshot.
- Check the exact warning area before use. A syntactically valid code alone cannot establish that the area exists or is still covered. The CAP path uses a numeric device label. Existing unique IDs are preserved.
- Polls every five minutes. Failed updates use a bounded delay of 1, 2, 4, 8, 16 or 30 minutes. Home Assistant manages initial setup retries. The last accepted data stays in memory. An invalid update marks sensors unavailable.
- The publication estimate uses HTTP Last-Modified with a 20-minute age limit. Fetch time, sent, onset and expiry are checked separately. ZIP and XML checks apply to the entire snapshot. A missing expiry on a lake or sea warning outside the target area no longer rejects unrelated municipalities. Missing expiry in the selected area still fails closed.
- The parser targets the observed German CAP profile. A valid empty snapshot can return zero. Local validation cannot establish upstream completeness. Check the [official DWD warning service](https://www.dwd.de/DE/wetter/warnungen_gemeinden/warnWetter_node.html) independently.

## Try it in an isolated Home Assistant environment

1. Save your existing configuration and any installed custom version. This component shares the built-in integration domain and overrides it for the entire instance.
2. Copy `custom_components/dwd_weather_warnings` under the test instance's `config/custom_components/` and restart the test instance.
3. Add DWD Weather Warnings, enter the verified numeric area identifier and check both sensors against the DWD source. Avoid duplicate entries. To roll back, restore the previous component and restart the test instance.

## Checks

From the repository root with Python 3.12 or newer, run `python -B tests/test_cap.py` and `python -B tests/test_coordinator.py`. These offline fixtures exercise parsing, duplicates, failure states, recovery, sensor attributes, stable IDs and WFS routing using simulated platform services.

The coordinator and sensor classes also passed a separate in-memory test with Home Assistant 2026.12.2 using synthetic alerts. Full installation, sustained operation of this build and a local live severe warning remain unverified. The parallel comparison used an earlier parser and was still in progress at publication.

## Deutsch

Bei numerischen Gemeinde-Warnzellen mit neun Stellen und führender 8 liest diese Beta die amtlichen CAP-Statusdaten. Neue Einträge benötigen zur ersten Prüfung weiterhin WFS. Bei fehlenden, veralteten oder ungültigen Daten sind die Sensoren nicht verfügbar. Ein Ausfall ist keine Entwarnung. Bitte zunächst in einer getrennten Testinstanz prüfen. Die Komponente ersetzt dort die gleichnamige Standardintegration.

See [NOTICE](NOTICE.md) and [Apache-2.0](LICENSE.md) for attribution and changes.

## Optional regional outlook · Nordbayern

For fixed municipal warning areas in Upper and Middle Franconia (prefix 8094 or 8095), enable **Wetterausblick Nordbayern** in the entity registry on one entry. Disabled by default. This sensor is regional and separate from current and advance warning levels. It does not send notifications or switch devices.

The sensor checks the [DWD regional text index](https://opendata.dwd.de/weather/text_forecasts/html/) every 30 minutes while enabled. It reuses unchanged publications. Attributes include selected passages of DWMO VHDL54 and VHDL50–52, a headline, topic headings, source URL and publication, check and validity timestamps (Unix seconds). Match days by local date in Europe/Berlin. The text filter keeps general lowland forecasts and tries to exclude passages about Lower Franconia, the Upper Palatinate, Bavarian Forest and mountain peaks. Ambiguous clauses may be omitted or misclassified. Never use these hints as a local alarm or all-clear. Invalid reports make this sensor unavailable without affecting CAP.

**Deutsch** · Der optionale Sensor für Ober- und Mittelfranken ist standardmäßig deaktiviert. Bei Bedarf bei einem Eintrag aktivieren. „Hinweis“ bedeutet, dass die Textauswahl für die Region einschließlich Flachland eine Gefahrenrubrik enthält. Die Auswahl nach Ortsnamen und Höhenlagen kann ungenau sein. Die amtlichen Warnstufen bleiben unabhängig.

Offline tests: `python -B tests/test_outlook.py`. The dashboard and mail integration are installation-specific and not required by this component.
