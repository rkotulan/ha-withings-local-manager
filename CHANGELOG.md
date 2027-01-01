# Withings Local Manager v0.16.0

## English

- Set up a new ESP32 or add the scale to an existing encrypted Bluetooth proxy. Discover the scale from the proxy and supply addresses from Home Assistant.
- Assign new scale users from a weigh-in. Manager keeps the original time, creates sensors and lets you edit profiles and screen order together. Dynamic member lists require no firmware rebuild when a person joins.
- Recover late heart rate readings, keep queued records through interrupted transfers and distinguish missing measurements from Bluetooth errors.
- Keep detected users’ local sensor IDs when importing a matching second-scale backup. Discovery results expire 65 seconds after each observation. Completed sensor transfers tolerate later entity renames.
- **Experimental** features include two scales on one proxy, combined history, Android capture import and taking over an existing roster without a previous full backup. Takeover requires explicit permission and replaces every profile and screen. A missing person would be removed.

**Upgrade from v0.15.0** — Drain both queues, save backups, update Manager first, restart HA and update both ESPHome components together. Keep the existing credentials, addresses and member mode. [Upgrade guide](README.md#upgrade-from-v0150)

An activated Body Smart WBS13 and its existing association key are required. The ordinary single-scale measurement flow was tested on hardware during development. Two-scale operation and first takeover without a backup have only been simulated. The Android importer was tested with synthetic captures.

## Česky

- Připoj váhu přes nový ESP32 nebo stávající šifrovanou Bluetooth proxy. Váhu vyhledáš přímo přes proxy a adresy jí předá Home Assistant.
- Přiřaď nové uživatele podle vážení. Správce zachová původní čas, vytvoří senzory a umožní upravit profil i pořadí obrazovek na jednom místě. U dynamických profilů přidání osoby nevyžaduje nové sestavení firmwaru.
- Správce doplní později přijatý tep a rozliší chybějící měření od chyby Bluetooth. Fronta uchová záznamy při přerušení přenosu.
- Při importu odpovídající zálohy druhé váhy si nalezení uživatelé zachovají místní ID senzorů. Výsledek hledání platí 65 sekund od posledního zachycení váhy. Po dokončeném převodu lze senzory přejmenovat.
- **Experimentální funkce** zahrnují dvě váhy na jedné proxy, společnou historii, import záznamu Androidu a převzetí správy bez předchozí úplné zálohy. Převzetí vyžaduje výslovné povolení a nahradí všechny profily i obrazovky. Chybějící osoba by byla odstraněna.

**Aktualizace z v0.15.0** — Nech vyprázdnit obě fronty, ulož zálohy, aktualizuj správce, restartuj HA a aktualizuj obě komponenty ESPHome současně. Ponech přístupové údaje, adresy a režim profilů. [Postup aktualizace](README.cs.md#aktualizace-z-v0150)

Potřebuješ aktivovanou Body Smart WBS13 a její stávající asociační klíč. Běžný přenos z jedné váhy jsme při vývoji ověřili na zařízení. Provoz dvou vah a první převzetí správy bez zálohy jsme ověřili pouze simulací. Import z Androidu jsme testovali na vytvořených ukázkových záznamech.

---

# Withings Local Manager v0.15.0

This release brings the Home Assistant panel and both ESPHome components together for an **already activated Withings Body Smart WBS13**. You need the existing 32-character association key. The manager cannot retrieve it or activate a factory-new scale.

- Connect a dedicated ESP32 with the setup wizard. Enter or replace the key in HA without rebuilding the firmware. The panel defaults to a versioned GitHub source and managed key entry.
- Match existing users by weighing, keep original measurement times and recover multiple readings from a sync. Review failed transfers, duplicates and queued readings in HA.
- Export mappings and history separately. Correct misassigned weight readings or restore them later. Add [Body Composition Card](https://github.com/rkotulan/ha-body-composition-card) v0.3.0 for charts.
- With a verified full connection backup and firmware 1311, opt into complete screen or roster updates. Review pending changes and restore the previous draft from Backups.

**Upgrade** — Back up your connection, profiles and measurements. Install the integration, restart HA and update both ESPHome components together. Preserve working addresses, API key and pairing. A compiled key may remain as a fallback until a restart and fresh reading confirm the stored key. Keep private backups and firmware out of issue reports.

The public setup has passed simulated HA and Bluetooth sessions and ESP32 builds. A clean installation on physical hardware still needs verification.

[Setup guide](https://github.com/rkotulan/ha-withings-local-manager/tree/v0.15.0) · [Český návod](https://github.com/rkotulan/ha-withings-local-manager/blob/v0.15.0/README.cs.md)

## Česky

Průvodce připraví ESP32 a klíč můžeš zadat přímo v HA. Pro čtení stačí aktivovaná WBS13 a její stávající klíč. Osoby přiřadíš vážením. Zápis obrazovek a profilů vyžaduje úplnou zálohu připojení a firmware váhy 1311. Před aktualizací ulož zálohy připojení, profilů i měření.
