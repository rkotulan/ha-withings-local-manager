# Withings Local Manager

Panel pro správu místních profilů, obrazovek a záloh pro Withings Body Smart (WBS13). Panel přebírá jazyk uživatele z Home Assistantu. Při změně mezi češtinou a angličtinou zachová rozepsané údaje. Pro ostatní jazyky použije angličtinu.

**Verze 0.1.1 ukládá změny pouze v Home Assistantu.** Panel začíná prázdný. Nenahrává firmware, nečte ani nepřepisuje profily v přístroji a nezasahuje do historie měření. Stávající přenos měření může dál běžet nezávisle.

## Instalace

1. [Otevři repozitář v HACS](https://my.home-assistant.io/redirect/hacs_repository/?owner=rkotulan&repository=ha-withings-local-manager&category=integration) nebo vyber v HACS **⋮ → Vlastní repozitáře**. Přidej `https://github.com/rkotulan/ha-withings-local-manager` jako **Integrace**.
2. Vyhledej **Withings Local Manager**, stáhni ho a restartuj Home Assistant.
3. V **Nastavení → Zařízení a služby → Přidat integraci** vyber **Withings Local Manager** a potvrď přidání.
4. V postranním panelu otevři **Withings Local**. Položku uvidí správci. Pokud chybí, obnov stránku.

## Profily a obrazovky

Přidej až osm členů. Každý musí mít vlastní iniciály o délce jednoho až tří znaků A–Z nebo 0–9. Zadej výšku a orientační hmotnost. Datum narození a pohlaví jsou volitelné.

První obrazovkou je vždy hmotnost. Pro další obrazovky lze vybrat a seřadit tělesný tuk, svalovou hmotu, viscerální tuk a tep. Můžeš také použít volbu **Jen hmotnost**. Jde o návrh nastavení pro jednotlivé osoby.

![Ukázka úpravy místního profilu](docs/profile-cs.png)

## Zálohy

Před změnou seznamu, importem nebo obnovou vznikne automatická záloha. Zůstává posledních 20 automatických záloh a až 10 ručních. Záloha obsahuje všechny místní profily a pořadí obrazovek. Při obnově se nahrazuje celý místní seznam.

Tlačítkem **Stáhnout aktuální** uložíš seznam jako soubor JSON. Obnovit lze pouze formát tohoto správce. Původní zálohy samotné váhy, starší soubory DPAPI ani zálohy systému HA nelze přímo načíst.

Data jsou v souboru `.storage/withings_local_manager` a zůstanou tam i po odebrání integrace. Pro úplné smazání odeber integraci, zastav HA a smaž pouze tento soubor. Samostatné exporty a systémové zálohy tím nezmizí. Stažené JSON soubory nejsou šifrované. Neposílej je do veřejného hlášení chyby.
