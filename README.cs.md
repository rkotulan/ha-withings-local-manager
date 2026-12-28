# Withings Local Manager

[English](README.md) · [ESPHome](esphome/README.md) · [Vývoj a vydávání verzí](CONTRIBUTING.cs.md) · [Přehled změn](CHANGELOG.md) · [Licence MIT](LICENSE)

Připoj váhu **Withings Body Smart WBS13** přes Bluetooth k ESP32. Home Assistant uloží měření, profily a zálohy. Panel správce je česky a anglicky. Pro grafy si můžeš přidat [Body Composition Card](https://github.com/rkotulan/ha-body-composition-card).

**Než začneš** — Potřebuješ už aktivovanou váhu a její stávající **32znakový asociační klíč**. Správce klíč nezíská a novou ani resetovanou váhu neaktivuje. Šestimístný kód na displeji slouží jen k párování Bluetooth. Funkční váhu neresetuj. Běžný přenos měření do HA probíhá místně bez přihlášení k Withings. Vlastní připojení váhy k Wi-Fi tím zůstává beze změny.

| Co máš k dispozici | Co můžeš dělat |
| --- | --- |
| Pouze Home Assistant | Připravit až osm profilů, pořadí obrazovek a zálohy ve formátu JSON. |
| Aktivovanou WBS13, klíč a samostatný ESP32 | Přiřadit existující uživatele podle vážení a získat senzory a historii. Seznam lidí a obrazovky ve váze zůstanou beze změny. |
| Navíc ověřenou úplnou zálohu připojení k této váze | Obnovit ID uživatelů a povolit zápis obrazovek nebo profilů. Zápis vyžaduje firmware váhy 1311. |

![Tři ukázkové profily s různými obrazovkami](docs/profiles-cs.png)

## Instalace

1. V HA jako správce s připojeným GitHubem otevři **Nastavení → Marketplace → ⋮ → Vlastní repozitáře → Přidat z odkazu**. Vlož `https://github.com/rkotulan/ha-withings-local-manager`. V [HACS](https://www.hacs.xyz/docs/faq/custom_repositories/) vyber **Vlastní repozitáře → Integrace**.
2. Nainstaluj **Withings Local Manager** a restartuj HA. Při ruční instalaci před restartem zkopíruj obsah `custom_components/withings_local_manager` do `/config/custom_components/withings_local_manager/` tak, aby tam přímo ležel `manifest.json`.
3. V **Nastavení → Zařízení a služby → Přidat integraci** vyber **Withings Local Manager** a potvrď. V postranní nabídce otevři **Withings Local**. Případně obnov stránku.

## První připojení bez zálohy

Použij správce a obě komponenty ESPHome ve verzi **0.15.0**. Příklad je připravený pro NodeMCU-32S, ESPHome 2026.12.2 a ESP-IDF 5.5.6. Samotná běžná Bluetooth proxy komunikaci s váhou nezajistí.

1. V **Profilech** založ každému, koho už váha poznává, místní profil s jedinečnými iniciálami (1–3 písmena A–Z nebo číslice). Pro hmotnost a čas zvol **Jen hmotnost**. Další obrazovky zpřístupní další senzory podle toho, co váha změří.
2. V **Připojení → Hledat váhu** probuď váhu zvážením. Vyhledávání potřebuje čerstvé Bluetooth vysílání zachycené v HA. Ověř správnou váhu a zvol **Použít obě adresy**. Bluetooth a interní adresu můžeš vyplnit i ručně. Samotná síla signálu k ověření nestačí.
3. Otevři **Připojit bez úplné zálohy** a zvol nový název uzlu. Nech vybraný **GitHub · v0.15.0** a zadání klíče váhy v HA. Pokud tag ještě není vydaný nebo máš zdrojové soubory u sebe, vyber **Místní složka components** a zkopíruj `esphome/components` vedle YAML jako `components`.
4. Přes HTTPS otevři **Připravit klíče pro secrets.yaml**. Vlož obě vygenerované položky do `secrets.yaml` v ESPHome, ponech `wifi_ssid` a `wifi_password`. Vymaž schránku i její historii. Název uzlu už neměň. [Ruční nastavení a ukázkový YAML](esphome/README.md#first-connection) jsou k dispozici i bez přístupu ke schránce.
5. Zvol **Stáhnout YAML pro ESP32**, sestav a nahraj firmware v ESPHome. Přidej šifrovaný uzel ESPHome do HA pomocí klíče API. Ve správci obnov seznam zařízení, vyber nový uzel a ověř adresy. Zadej hodnotu položky končící na `_wlm_access` a zvol **Připojit pro čtení**.
6. V **Váha → Asociační klíč** zadej stávající klíč váhy (32 tisknutelných znaků ASCII bez mezer). Potvrď **Uložit do ESP32**. Mění se pouze údaj v proxy. Úspěšné uložení ověří zápis do paměti. Správnost klíče prověří až vážení.
7. Pokud proxy ještě není spárovaná, vypni Bluetooth na okolních telefonech. Dej váhu poblíž proxy, zvol **Váha → Párování Bluetooth → Spárovat váhu** a podrž tlačítko váhy asi tři sekundy. Při *Open Withings App* ho pusť. Šestimístný kód z displeje zadej do panelu. Už spárovanou proxy nepáruj znovu.
8. Po propojení se samostatná záložka **Připojení** přesune pod **Váha → Nastavení připojení**. Tam vyber profil a zvol **Čekat na vážení**. Do pěti minut se zváží jen tato osoba. Před potvrzením zkontroluj iniciály na displeji, hmotnost a čas. Opakuj pro ostatní. Stáhni zálohu přiřazení a zvlášť zálohu historie.

Přiřazení vychází z profilu v okamžiku potvrzení. Pozdější změny návrhu se do něj automaticky nepromítnou. Po restartu počkej na potvrzení profilů v proxy. Nakonec ověř nové vážení.

## Historie a graf

HA kontroluje čekající měření každých 20 sekund. Záznam určuje profil a původní čas s přesností na sekundu. Opakovaný přenos může doplnit chybějící údaje. V **Měření** můžeš přesunout hmotnost a čas ke správné osobě, přiřadit hosta nebo přesun vrátit. Údaje o složení těla se nepřenášejí mezi lidmi. Recorder i paměť váhy zůstávají beze změny.

Nainstaluj **Body Composition Card 0.3.0** a do ruční karty vlož následující YAML. Karta načte potvrzené profily dostupné přihlášenému uživateli.

```yaml
type: custom:body-composition-card
managed: withings
language: auto
days: 7
```

## Úplná záloha připojení a zápis do váhy

1. Na fungujícím úplném připojení dokonči čekající změny a v nabídce **Váha → Nastavení připojení → Záloha připojení** stáhni soubor. Obsahuje ID uživatelů váhy, profily, obrazovky i archivované členy. Historii stáhni zvlášť. Z běžné zálohy profilů ani z přiřazení pro čtení nelze obnovit celý seznam ve váze.
2. Na nové instalaci v **Připojení** načti ověřenou zálohu stejné váhy. Připrav YAML s ověřenými adresami. Tato varianta používá `wlm_access` a `api_encryption_key` bez předpony uzlu. Začni pouze čtením. Pro nový ESP32 povol párování. Po instalaci vyber uzel, zkontroluj váhu i počet profilů, zadej klíč a případně spáruj jako výše.
3. U existujícího propojení otevři **Váha → Nastavení připojení → Výměna proxy**. Nech vyprázdnit frontu, ověř novou proxy, odpoj původní a do dvou minut potvrď výměnu. Starou proxy nech odpojenou. Zkontroluj ruční odkazy na entity.
4. Před povolením `allow_screens` nebo `allow_settings` zkontroluj **všechny** členy. Váha přijímá najednou celý seznam obrazovek, případně všechny profily i obrazovky. HA zná poslední potvrzený seznam. Aktuální seznam neumí z váhy vyčíst, takže změny provedené jinou aplikací se mohou přepsat.

**Uložit** může povolenou změnu zařadit k příštímu rozpoznanému vážení. Další uložení může nahradit čekající změnu. **Uložit v HA** ponechá místní návrh. Po smazání, importu nebo obnovení zkontroluj seznam v záložce **Váha** a odeslání potvrď zvlášť. Než začneš používat jinou aplikaci nebo odebereš integraci, zruš čekající zápis při připojené proxy.

Po přerušení zápisu obrazovek může proxy přenos zopakovat při dalším rozpoznaném vážení. Nejasný výsledek zápisu profilů vyžaduje kontrolu. Pokud váha potvrdila profily, opakují se jen obrazovky. Výsledek ověř na displeji.

![Ukázka úpravy profilu](docs/profile-cs.png)

## Obnova a soukromí

- **Zálohy** uchovávají posledních 20 automatických a až 10 ručních kopií. Samostatnou kopii před zápisem profilů nahradí další zápis. Obnova nejprve uloží současný návrh, pak nahradí celý místní seznam. Historie zůstává zachovaná.
- V záložce **Váha** uvidíš poslední úspěšný přenos, frontu měření a signál Bluetooth. Počty přenosů a starší chyby najdeš v části **Podrobná diagnostika**. Když proxy vysílání nezachytí, chyba se nemusí objevit. Zkontroluj vzdálenost, spojení s telefonem a potvrzení profilů. Pokud fronta neklesá, prověř dostupnost HA. Při prvním připojení bez zálohy drží proxy frontu v RAM. Restart může neodeslaná data smazat. [Uložení do flash a limity](esphome/README.md#measurement-queue).
- Upřednostni HTTPS. Místní HTTP vyžaduje souhlas při každém pokusu. I když prohlížeč klíč šifruje, podvržená stránka jej může zachytit. HA klíč krátce zpracuje v paměti a nezahrnuje jej do záloh správce. Uchovej si bezpečnou kopii pro změnu adres nebo klíče API. [Uložení klíče](esphome/README.md#managed-association-key).
- Exporty a soubory HA obsahují soukromá data. Omez přístup k entitám a chraň zálohy. Po odebrání integrace data zůstávají. Pro úplné odstranění dat správce nejdřív vyprázdni frontu, odeber integraci, zastav HA a odstraň jeho soubory `.storage/withings_local_manager` včetně případných `.bridge`, `.previous_bridge` a `.history` a starších souborů `withings_local_manager_history.json` či `withings_local_manager_bootstrap.json`. Exporty, Recorder, paměť zařízení a systémové zálohy zůstávají zvlášť.

[Postup pro vývojáře](README.md#development). Nezávislý komunitní projekt bez spojení s výrobcem. Celý postup veřejné instalace ještě čeká na ověření s fyzickou váhou.
