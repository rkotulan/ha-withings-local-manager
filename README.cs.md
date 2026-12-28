# Withings Local Manager

Panel pro správu místních profilů, obrazovek a záloh pro Withings Body Smart (WBS13). Panel přebírá jazyk uživatele z Home Assistantu. Při změně mezi češtinou a angličtinou zachová rozepsané údaje. Pro ostatní jazyky použije angličtinu.

**Vývojová verze 0.15.0 (M23)** umožňuje zadat stávající asociační klíč váhy přímo ve správci. Pro místní návrhy a zálohy stačí [instalace správce](#instalace-přes-marketplace-nebo-hacs). Pro spojení s váhou potřebuješ ESP32 s komponentami `body_smart` a `withings_manager`.

## Asociační klíč v ESP32 (M23)

Pro aktivovanou váhu se známým klíčem. Klíč se mění jen v proxy. Správce ho z váhy nezískává a neprovádí aktivaci. Šestimístný párovací PIN je jiný údaj.

1. Použij správce a obě komponenty ESPHome ve verzi 0.15.0. V průvodci při přípravě YAML zaškrtni **Zadat klíč váhy až po propojení v HA**. Při ruční úpravě vlož do stávajícího bloku `body_smart` volbu `allow_key_update: true`. Vyžaduje nastavený klíč `api.encryption.key`. Kód správce `wlm_access` zůstává stejný.
2. Pokud nechceš mít asociační klíč v sestaveném firmwaru, vynech řádek `association_key`. Při migraci můžeš řádek ponechat. Platný klíč v paměti ESP32 má přednost. Firmware nahraj jednou a propoj uzel se správcem. Bez klíče vyčká proxy na jeho zadání.
3. Otevři HA jako správce, ideálně přes HTTPS. Ve **Withings Local → Váha → Asociační klíč** zadej 32 tisknutelných znaků ASCII bez mezer a potvrď **Uložit do ESP32**. Při párování, spojení s váhou nebo čekajícím zápisu nastavení nejdřív počkej na dokončení. Další změny klíče už kompilaci nevyžadují.
4. Uložení potvrzuje zápis a kontrolní čtení v ESP32. Správnost klíče ověř novým vážením. Při překlepu zadej správný klíč znovu. Volba nezasahuje do profilů ani párování.

**Místní HTTP** můžeš použít po zaškrtnutí „Důvěřuji této síti a chci pokračovat přes HTTP“. Souhlas platí pro jeden pokus. Prohlížeč klíč před odesláním zašifruje, ale HTTP neověřuje pravost panelu ani serveru. Někdo s přístupem k síťovému provozu by mohl stránku změnit a zadávaný klíč získat. Na veřejné nebo sdílené síti použij HTTPS. Při chybě šifrování se klíč neodešle.

Asociační klíč se na okamžik zpracuje v paměti HA. Správce ho neukládá do souborů ani záloh. V ESP32 je uložen šifrovaně a svázán s adresami váhy a klíčem API. Po změně adresy nebo klíče API může být potřeba znovu ho zadat. Uchovej si vlastní bezpečnou kopii. Šifrování záznamu samo o sobě nechrání před přečtením celého firmwaru. [Podrobnosti](esphome/README.md#managed-association-key-m23).

## Průvodce připojením M15

1. V **Připojení** otevři **Hledat váhu** a probuď Body Smart běžným vážením. Panel po dobu až jedné minuty kontroluje vysílání zachycená integrací Bluetooth v HA. Při více váhách zkontroluj obě adresy. Síla signálu sama o sobě osobní váhu jednoznačně neurčuje.
2. U nového připojení stiskni **Použít obě adresy**. Do návrhu YAML se doplní Bluetooth adresa (`mac_address`) a interní adresa (`device_address`). U již propojené váhy slouží hledání jen k porovnání. Vysílání bez identifikátoru, starší než dvě minuty nebo s rozpornými údaji nelze vybrat. Adresy lze zadat i ručně.
3. Pro první propojení pokračuj postupem níže podle typu zálohy. Pokud už měření chodí do HA, ponech zapojení, profily a párování beze změny. M15 používá stejnou historii jako M13.
4. V **Kontrola připojení** rozlišuj verzi komponenty ESPHome a firmware váhy. Proxy M15 umí ohlásit uloženou vazbu Bluetooth. Údaje z váhy načte při běžném spojení, po restartu mohou do dalšího spojení chybět. Pak stiskni **Načíst dostupná zařízení**. Uložené párování ani stav instalace 00 nezaručují přenos dat.
5. U přiřazeného profilu zvol **Ověřit nové vážení**, vyčkej na výzvu a jednou se zvaž. Panel čeká až pět minut a po uložení zobrazí jméno a původní čas. Zkontroluj shodu s iniciálami na váze. Obnovená historie, starší údaje, host a opakovaný přenos stejného měření se jako úspěch nepočítají. Při potížích otevři diagnostiku na kartě **Váha**.

S proxy M13 funguje vyhledání v HA a kontrola nového měření. Stav párování, verze váhy a stav instalace vyžadují komponentu M15. Průvodce nespouští párování ani aktivaci nové váhy. Pokud síťová integrace Bluetooth není dostupná, lze při instalaci vyplnit adresy ručně.

## První připojení bez zálohy

Tento režim je určen pro aktivovanou Body Smart, která už rozpoznává vážené osoby. Potřebuješ její stávající 32znakový asociační klíč. PIN z displeje slouží jen k párování. Pokud už přenos funguje, stávající připojení ponech. Váhu neresetuj.

1. V **Profily** vytvoř místní profil pro každou osobu. Vyber jen hmotnost pro ukládání hmotnosti a času. Při výběru více obrazovek se ukládají i další dostupné údaje. V tomto režimu se nastavení displeje ani uživatelé ve váze nemění.
2. Otevři HA jako správce přes HTTPS. V **Připojení → Připojit bez úplné zálohy** zvol nový název samostatného ESP32 a ověř adresu váhy. V režimu M23 vytvoří průvodce jen dvě položky pro `secrets.yaml`. Při původním způsobu připraví tři položky. Prohlížeč k názvům přidá předponu podle uzlu a vytvoří kód správce a klíč API. Zadaný klíč váhy přidá pouze u původního způsobu. Schránka obsahuje tajné údaje v čitelné podobě. Po vložení ji vymaž včetně historie. Pokud nechceš používat schránku, vyplň stejné položky přímo v ESPHome podle staženého YAML.
3. Použij stávající `wifi_ssid` a `wifi_password`. Stáhni YAML, vedle něj ulož `esphome/components` jako `components` a nainstaluj jej do samostatného NodeMCU-32S. Přidej šifrovaný uzel do HA a obnov seznam. Ověř adresu a uzel, zadej kód končící v názvu položky na `_wlm_access` a zvol **Připojit pro čtení**.
4. V režimu M23 nejdřív ulož klíč podle návodu výše. Novou proxy spáruj v záložce **Váha**. Potom v **Připojení** vyber jednu osobu a zvol **Čekat na vážení**. Během pěti minut se má zvážit pouze ona, jednou. Potvrď shodu iniciál na váze, hmotnosti a času. Host, více různých vážení nebo již přiřazená osoba přiřazení zastaví. Pro další členy postup zopakuj.
5. Stáhni zálohu přiřazení. Soubor obsahuje osobní údaje, patří jedné váze a obnovuje místní vazby pouze pro čtení. Historii zálohuj zvlášť. Po instalaci [Body Composition Card](https://github.com/rkotulan/ha-body-composition-card) přidej ruční kartu pomocí vytvořené konfigurace. Režim `managed: withings` načítá dostupné profily automaticky.

Přiřazení používá profil platný při potvrzení. Pozdější úpravy návrhu ho samy nezmění. HA ukládá potvrzené vazby i historii. Testovací uzel drží čekající měření v RAM, takže při restartu ESP32 lze nepředaná měření ztratit. Po restartu vyčkej na obnovení vazeb z HA. Zápis úplného seznamu osob a obrazovek vyžaduje samostatný postup s úplnou zálohou.

## Experimentální kontrola stavu instalace

V **Připojení → Zjistit stav instalace bez klíče** může správce připravit samostatný ESP32 pro testovací WBS13 s firmwarem 1311. Kontrola je ověřená v simulaci. Běžně používanou váhu nech připojenou a neresetuj ji. Párování Bluetooth může uložit vazbu v obou zařízeních a na displeji se může ukázat „Setup failed“.

1. Zadej nový název uzlu a ověřenou Bluetooth adresu testovací váhy. Stáhni testovací YAML a vedle něj zkopíruj `esphome/components` jako `components`. V `secrets.yaml` stačí Wi-Fi, klíč šifrovaného API a vlastní `wlm_access` podle návodu níže. Nepřidávej klíč váhy ani profily.
2. Přidej samostatný uzel do ESPHome v HA a obnov seznam. Přes zabezpečené spojení s HA zadej znovu název, adresu a kód správce. Potvrď souhlas s párováním a spusť kontrolu. Až na výzvu probuď testovací váhu v režimu párování a případný šestimístný PIN zadej do panelu. Limit je 90 sekund. Před odesláním PINu lze kontrolu zrušit.
3. Výsledek **01** znamená tovární stav, **00** znamená, že váha hlásí dokončenou instalaci. Pokud žádá ověření klíčem, vrátí neznámou verzi nebo nesouhlasí identita, stav zůstane neurčený. Výsledek lze znovu načíst do restartu uzlu nebo další kontroly.

Kontrola se zastaví po úvodním dotazu. Nezíská klíč, nezaloží účet ani neověří přenos měření. [Technické poznámky a rozsah testů](esphome/protocol.md#installation-check).

## Připojení s úplnou zálohou pro správu váhy

Začni s aktivovanou Body Smart (WBS13), ověřenou zálohou připojení a asociačním klíčem váhy. Běžný export profilů ani PIN z displeje tyto podklady nenahradí. Pokud je nemáš, můžeš zatím spravovat místní návrhy. Váhu neresetuj. Správce nezískává klíče a neumí aktivovat novou váhu po vybalení.

1. Pokud je váha propojená, připojení ponech. Jakmile jsou všechny změny potvrzené, v záložce **Připojení** si stáhni zálohu připojení. Obsahuje potvrzené profily, ID osob ve váze, obrazovky a archivované členy. Uchovej ji v soukromí. Historii zálohuj zvlášť v **Měření**. Běžné zálohy profilů obnovují pouze návrhy.
2. Na nové instalaci otevři **Připojení** jako správce přes zabezpečené spojení s HA. Načti ověřenou zálohu připojení nebo původní bootstrap JSON. Přístupový kód ze souboru průvodce zahodí. Vyhledání Bluetooth používá nedávná vysílání zachycená v HA. Nalezené kandidáty a cílovou proxy ověř podle vlastní konfigurace.
3. Rozbal **Připravit YAML pro nový ESP32** pro samostatný NodeMCU-32S. Zvol jedinečný název, ověřenou Bluetooth adresu váhy a případně odlišnou interní adresu. Po vydání značky `v0.15.0` si ESPHome stáhne komponenty z GitHubu při sestavení. Před vydáním zvol místní zdroj a zkopíruj `esphome/components` vedle YAML jako `components`. Stažený YAML obsahuje ID členů. Nepřepisuj jím sdílenou proxy.
4. V ESPHome připrav v `secrets.yaml` údaje `wifi_ssid`, `wifi_password`, šifrovací klíč API `api_encryption_key`, vlastní náhodný kód správce `wlm_access` o 64 malých hexadecimálních znacích a jen při vložení klíče do firmwaru také `scale_association_key`. Začni čtením. Pro ESP32 bez uloženého párování povol ruční párování. Volitelně zapni ukládání fronty do flash. Sestav a nahraj YAML v ESPHome, přidej uzel do HA a obnov seznam v průvodci. Vyber uzel, zadej `wlm_access` a ověř, že záloha patří stejné váze. Správce zkontroluje spojení a u M11 také ID profilů v konfiguraci proxy. Ponechá stávající návrhy a znovu načte integraci.
5. Zkontroluj záložku **Váha**. Párování obnovuj jen v případě potřeby. Spusť ho ručně, probuď váhu v párovacím režimu a zadej PIN z displeje do HA. Váhu neresetuj. Postup vyžaduje už aktivovanou váhu a její platný asociační klíč. Jde o vývojovou verzi určenou k ověření na skutečném zařízení.

### Výměna proxy bez změny profilů

1. V **Váha** zkontroluj dokončení přenosů a prázdnou frontu. Stáhni zálohu připojení i historii. Pokud starý ESP32 selhal, měření čekající jen na něm nelze obnovit ze správce.
2. V **Připojení → Výměna proxy** připrav nový uzel M11 s jiným názvem, stejnou váhou a potvrzenými ID. Použij vlastní přístupový kód nového uzlu. Povolení zápisu profilů zahrnuje i obrazovky. Při výměně se do váhy nic neposílá.
3. Zvol **Ověřit náhradní proxy**. Zkontroluj adresy, verzi, oprávnění a počet profilů. Odpoj původní proxy, počkej, až ji HA uvidí offline, a do dvou minut potvrď přepnutí. Vyprší-li náhled, ověř zařízení znovu. Při nedokončeném zápisu do váhy nejprve vyřeš jeho stav.
4. Obnov párování nového ESP32 a zkontroluj první vážení. Historie a opravy v HA zůstávají. Pro starší senzory ESPHome vzniknou nové entity správce. Ruční odkazy v kartách a automatizacích uprav. Původní uzel nech odpojený.

Správce kontroluje protokol při komunikaci. Starší verze bez hlášení verze se označí jako starší firmware. Nahrazení vyžaduje kompatibilní M11. Přístupové údaje původního propojení se při výměně uloží do soukromého souboru `.storage/withings_local_manager.previous_bridge`. Při úplném odstranění dat zahrň i tento soubor.

## Měření v M9

Při zapnuté historii posílá HA každých 20 sekund do proxy číselná ID potvrzených profilů a příznak podrobných měření. Váhu tím neprobouzí. Před vážením vyčkej na **Profily v proxy → Potvrzeno**. Při zapnuté obnově fronty se ID a čekající měření ukládají do NVS bez dodatečného šifrování. Změna seznamu počká na vyprázdnění fronty.

Profily bez starší vazby na senzor hmotnosti získají v HA čas a hmotnost. U profilů s dalšími obrazovkami vznikne i osm senzorů tělesných hodnot. Po odstranění profilu budou nedostupné. Stávající vazby ponech, ať nevzniknou dvojí senzory. Body Composition Card 0.3.0 podporuje automatické doplnění přes `managed: withings`.

V **Měření** vyber původní osobu nebo **Nepřiřazené**, vyber cílový profil a potvrď. U původního řádku lze změnu vrátit. Přenáší se jen hmotnost a čas. Paměť váhy, stavy ESPHome a Recorder zůstanou beze změny. Ukládají se výslovná měření hosta, nejednoznačná ID se přeskočí. Záloha zahrnuje historii správce včetně oprav a vyřazení. Obnova doplní chybějící záznamy, zachová stávající úpravy a odmítne konfliktní hmotnosti a neznámé profily. Soubor není šifrovaný, ulož ho bezpečně.

### Vlastní ESPHome komponenta pod MIT

V adresáři [esphome](esphome/README.md) je experimentální Bluetooth klient `body_smart` a správce `withings_manager`. [Ukázka konfigurace](esphome/body-smart.example.yaml) potřebuje již aktivovanou váhu, její asociační klíč a číselná ID uživatelů. Na WBS13 s firmwarem 1311 jsme v soukromé variantě ověřili čtení měření a změnu pořadí obrazovek. Párování a zápis profilů přes M6 jsou zatím ověřené jen v simulaci.

V sekci `body_smart` jsou ve výchozím stavu všechny tři přepínače vypnuté. Změna vyžaduje sestavení a nahrání firmwaru. Starší proxy bez údajů o oprávněních zobrazí nový panel v režimu pouze pro čtení.

| Přepínač | Co povolí |
| --- | --- |
| `allow_pairing` | Ruční obnovení párování přes záložku Váha. Čekání lze zrušit do odeslání PINu. |
| `allow_screens` | Přenos pořadí a výběru obrazovek bez změny osob. |
| `allow_settings` | Přenos celého seznamu osob i obrazovek. Zahrnuje i samotné obrazovky. |

Pro první zkoušku zápisu doporučujeme jen `allow_screens`. Změň pořadí dvou obrazovek jednoho profilu a ověř výsledek na displeji. Původní pořadí vrať dalším uložením. Obnova zálohy v HA sama nic do váhy neposílá.

## Diagnostika v M8

Při chybě `notify error` před čtením dat se proxy odpojí. Pokud stejná spárovaná váha znovu vysílá, může se proxy už po 1,5 sekundy jednou připojit znovu. Když váha mezitím usne, další příležitostí je nové vážení. V diagnostice zůstane čas původní chyby i po úspěšném přenosu.

Jako správce otevři **Withings Local → Váha → Přenosy z váhy**. Údaje se na otevřené záložce obnovují každých deset sekund nebo hned po kliknutí na **Ověřit spojení**. Se starší M7 dál funguje historie, počítadla vyžadují M8.

- **Bluetooth** ukazuje signál při posledním kontaktu, fázi a délku přenosu, počty skupin dat, opakování a výsledek. Počítadla běží od restartu proxy. Párování se do přenosů nezahrnuje. Pokud proxy vůbec nezachytí vysílání váhy, nepozná ani případné zmeškané vážení.
- **Uložení v Home Assistantu** ukazuje stav fronty, počet obnovených položek a časy uložení a potvrzení od načtení integrace. Opakované údaje může HA potvrdit bez dalšího uložení. U velké dávky zobrazuje počet nových vážení při poslední kontrole, která změnila historii.
- **Poslední chyba** zůstane vidět s časem a fází i po úspěšném přenosu. Jestli je Bluetooth v pořádku, ale fronta se nevyprázdní, ověř propojení s HA, profily a úložiště.

Pro obnovu fronty zapni pod `body_smart` volby `store_history: true` a `persist_history: true`. Výchozí stav obou voleb je vypnuto. Čekající měření, časy a číselná ID osob se uloží do flash ESP32. Komponenta je sama nešifruje. Po potvrzení celé fronty se záznam odstraní. Před vypnutím této funkce nech frontu vyprázdnit. Při chybě zálohy může část dat zůstat jen v RAM. M8 prošla simulovaným restartem, zkouškou v HA Core a sestavením pro ESP32. Výpadek napájení na skutečné proxy zatím ověřený není.

## Historie vážení v M7 a M8

1. Po propojení s proxy zkontroluj profily a stáhni aktuální seznam z panelu. Pro každého člena najdi jeho místní 32znakové `id`. V konfigurační složce HA vytvoř soukromý soubor `withings_local_manager_history.json`. Každému senzoru hmotnosti přiřaď odpovídající profil, například `{"sensor.ukazka_hmotnost":"0123456789abcdef0123456789abcdef"}`. Při změně přiřazení senzorů soubor aktualizuj.
2. Znovu načti integraci. V M7 zapni pod `body_smart` volbu `store_history: true` a nahraj firmware. Párování a zápis nastavení mohou zůstat vypnuté. HA každých 20 sekund kontroluje frontu. Ukládá přiřazená vážení včetně nastavených veličin podle profilu a původní sekundy UTC. Opakovaný přenos může doplnit chybějící údaje. Dvě vážení stejné osoby ve stejné sekundě se sloučí.
3. V Body Composition Card 0.2.0 nastav `weight` a `measured_at`. Uživatel s právem číst senzor hmotnosti získá přístup k hmotnostem za posledních 32 dní a k označení chyb. Jen správce může označit chybu nebo záznam vrátit do grafu. Paměť váhy, aktuální senzory i Recorder zůstávají beze změny.

Soubor `.storage/withings_local_manager.history` uchovává vážení i označení chyb bez automatického mazání. Zálohy profilů v panelu historii neobsahují. Při zálohování nebo úplném odstranění zahrň i historii a soubor přiřazení. Pokud jsou údaje jen v RAM, po restartu je lze doplnit z dalšího přenosu, pokud je váha ještě poskytne. U soukromé verze M7 jsme na WBS13 s firmwarem 1311 ověřili dodatečné doplnění vážení při dalším přenosu.

## Přenos do váhy

1. V **Profilech** zadej u nového člena i datum narození a pohlaví. S připojenou proxy podporující `status_v4` a povoleným zápisem profilů tlačítko **Uložit** zálohuje návrh a zařadí změnu k přenosu při příštím vážení známé osoby. Další uložení nahradí čekající změny, dokud přenos nezačal. Stav sleduj u profilu. Senzory správce vzniknou po potvrzení profilu.
2. **Uložit v HA** ponechá návrh místně. Při omezení na obrazovky se automaticky přenesou jen samostatné změny obrazovek. Po odebrání profilu, obnově či importu zálohy nebo při dalších neodeslaných změnách použij **Váha → Zkontrolovat změny** a po kontrole **Potvrdit a odeslat**.
3. Váha dostává vždy celý seznam obrazovek a při úpravě osob také všechny profily. Správce porovnává změny s místní zálohou nebo posledním potvrzením. Aktuální seznam z váhy nepřečte. Pokud někdo změnil údaje v jiné aplikaci, před uložením seznam zkontroluj. Výsledek přenosu ověř při dalším vážení.

### Čekání na vážení

S proxy podporující `status_v3` zůstává v HA jediný potvrzený seznam obrazovek bez časového limitu. Můžeš zavřít panel. Nové potvrzení nahradí čekající seznam, pouhé uložení úprav ho nezmění. Po restartu proxy obnoví HA frontu při další kontrole spojení. Dokud proxy čeká, můžeš přenos zrušit. Před změnami v jiné aplikaci nebo odebráním integrace čekání zruš i na proxy.

Přenos spustí nové vážení známé osoby. Když se spojení přeruší bez potvrzení, proxy při dalším takovém vážení odešle celý seznam od začátku. Zastavení opakování nevrátí změny z dřívějšího pokusu. Při výslovné chybě váhy nebo neočekávané odpovědi se automatické pokusy zastaví.

### Profily v M6

U proxy s `allow_settings: true` a podporou `status_v4` uvidíš v náhledu původní a nové údaje. Odebrání osob vyžaduje další potvrzení. HA před přenosem uloží poslední známý seznam. V **Zálohách** najdeš tuto kopii pod názvem **Před posledním zápisem do váhy**. Další zápis profilů ji nahradí. Můžeš si ji stáhnout, nezapočítává se do limitů automatických ani ručních záloh.

U libovolné zálohy zvol **Obnovit** a potvrď nahrazení návrhu. Před změnou HA automaticky zálohuje současný návrh a potom zobrazí obnovené profily. Historie měření zůstane zachovaná. Přenos obnoveného seznamu do váhy musíš schválit zvlášť v záložce **Váha**.

Proxy drží schválené profily v paměti až do nového vážení známé osoby. Panel můžeš zavřít. Před zahájením lze přenos zrušit. Starší firmware má pro profily limit tří minut.

- Když váha potvrdí osoby a spojení se přeruší, proxy příště zopakuje pouze obrazovky. Při zastavení opakování zůstanou profily potvrzené a obrazovky lze znovu zkontrolovat.
- Při ztrátě potvrzení osob nebo restartu proxy bez známého výsledku se přenos osob automaticky neopakuje. Ověř stav váhy. Pokud chceš přenos zopakovat, v náhledu potvrď původní seznam včetně původních identifikátorů. Novější návrh zůstane uložený v HA.

### Párování

**Spárovat váhu** použij jen u již aktivované váhy, pokud je potřeba obnovit spojení. Vypni Bluetooth telefonu. U nového klienta nejprve spusť párování v panelu a potom na váze. Po výzvě zadej kód z displeje do panelu. První instalace po resetu není podporovaná.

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
