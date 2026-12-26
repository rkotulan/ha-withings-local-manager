# Withings Local Manager

Panel pro správu místních profilů, obrazovek a záloh pro Withings Body Smart (WBS13). Panel přebírá jazyk uživatele z Home Assistantu. Při změně mezi češtinou a angličtinou zachová rozepsané údaje. Pro ostatní jazyky použije angličtinu.

**Verze 0.2.0 přidává volitelné připojení ESPHome.** Samotná instalace panelu umožní místní úpravy a zálohy. Záložka **Váha** se objeví po [propojení s upravenou proxy a ověřenou zálohou](esphome/README.md). Běžná Bluetooth proxy nestačí.

## Přenos do váhy

1. **Profily** ukládají návrh do HA. U nového profilu pro váhu vyplň i datum narození a pohlaví. Nové profily automaticky nezískají senzory měření.
2. V **Váha → Zkontrolovat změny** ověř celý seznam. Při změně obrazovek se odesílá jejich úplný seznam. Při změně osob se odesílají všechny osoby i obrazovky. Pokud mezitím proběhla změna v jiné aplikaci, přenos zastav. Panel porovnává návrh s poslední zálohou nebo potvrzeným přenosem. Nečte aktuální seznam ze zařízení.
3. Po zaškrtnutí kontroly a stisknutí **Potvrdit a odeslat** má známý uživatel tři minuty na zvážení. Do zahájení přenosu lze žádost zrušit. Nech záložku otevřenou nebo znovu ověř spojení. Potvrzení příjmu váhou ověř při dalším vážení. Při nejistém výsledku se přenos neopakuje a další zápisy se zablokují.
4. **Spárovat váhu** použij jen u již aktivované váhy, pokud je potřeba obnovit spojení. Vypni Bluetooth telefonu a na váze spusť párování. Po výzvě zadej kód z displeje do panelu. První instalace po resetu není podporovaná.

## Instalace přes Marketplace nebo HACS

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

Data jsou v souboru `.storage/withings_local_manager` a zůstanou tam i po odebrání integrace. Pro úplné smazání odeber integraci, zastav HA a smaž tento soubor i případný soubor připojení .storage/withings_local_manager.bridge obsahující přístupový údaj proxy. Samostatné exporty a systémové zálohy tím nezmizí. Stažené JSON soubory nejsou šifrované. Neposílej je do veřejného hlášení chyby.
