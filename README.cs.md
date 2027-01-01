# Withings Local Manager

[English](README.md) · [ESPHome](esphome/README.md) · [Vývoj a vydávání verzí](CONTRIBUTING.cs.md) · [Přehled změn](CHANGELOG.md) · [Licence MIT](LICENSE)

Připoj váhu **Withings Body Smart WBS13** přes Bluetooth k ESP32. Home Assistant uloží měření, profily a zálohy. Panel správce je česky a anglicky. Pro grafy si můžeš přidat [Body Composition Card](https://github.com/rkotulan/ha-body-composition-card).

**Než začneš** — Potřebuješ už aktivovanou váhu a její stávající **32znakový asociační klíč**. Správce klíč nezíská a novou ani resetovanou váhu neaktivuje. Šestimístný kód na displeji slouží jen k párování Bluetooth. Funkční váhu neresetuj. Běžný přenos měření do HA probíhá místně bez přihlášení k Withings. Vlastní připojení váhy k Wi-Fi tím zůstává beze změny.

| Co máš k dispozici | Co můžeš dělat |
| --- | --- |
| Pouze Home Assistant | Připravit až osm profilů, pořadí obrazovek a zálohy ve formátu JSON. |
| Aktivovanou WBS13, klíč a kompatibilní ESP32 | Přiřadit existující uživatele podle vážení a získat senzory a historii. Seznam lidí a obrazovky ve váze zůstanou beze změny. |
| Navíc ověřenou úplnou zálohu připojení k této váze | Obnovit ID uživatelů a povolit zápis obrazovek nebo profilů. Zápis vyžaduje firmware váhy 1311. |
| Povolené převzetí správy a přiřazení všech osob (experimentální) | Převzít správu profilů a obrazovek bez předchozí zálohy připojení na aktivované WBS13 s firmwarem 1311. |

![Tři ukázkové profily s různými obrazovkami](docs/profiles-cs.png)

## Instalace

1. V HA jako správce s připojeným GitHubem otevři **Nastavení → Marketplace → ⋮ → Vlastní repozitáře → Přidat z odkazu**. Vlož `https://github.com/rkotulan/ha-withings-local-manager`. V [HACS](https://www.hacs.xyz/docs/faq/custom_repositories/) vyber **Vlastní repozitáře → Integrace**.
2. Nainstaluj **Withings Local Manager** a restartuj HA. Při ruční instalaci před restartem zkopíruj obsah `custom_components/withings_local_manager` do `/config/custom_components/withings_local_manager/` tak, aby tam přímo ležel `manifest.json`.
3. V **Nastavení → Zařízení a služby → Přidat integraci** vyber **Withings Local Manager** a potvrď. V postranní nabídce otevři **Withings Local**. Případně obnov stránku.

## Aktualizace z v0.15.0

1. Nech dokončit přenosy oběma směry. Zálohuj HA, konfiguraci ESPHome, připojení a zvlášť historii měření.
2. Aktualizuj správce na v0.16.0 a restartuj HA. V existujícím YAML aktualizuj `ref` obou komponent na `v0.16.0` nebo vyměň obě místní složky komponent. Ponech název uzlu, klíče, adresy i dosavadní režim profilů.
3. Nahraj firmware a v záložce **Váha** ověř spojení. Po jednom vážení zkontroluj čas, přiřazení a prázdnou frontu. Přechod z pevných ID v YAML na profily z HA je samostatný volitelný krok.

Před vydáním tagu použij **Místní složka components** a zkopíruj `esphome/components` vedle hlavního YAML. Po vydání stačí vybrat GitHub.

## První připojení bez zálohy

### Průvodce prvním připojením

![Příprava proxy s komponentami z GitHubu](docs/setup-cs.png)

Potřebuješ aktivovanou váhu, její stávající asociační klíč a pro automatickou detekci obě komponenty ESPHome z tohoto vydání. Průvodce propojí váhu se správcem pro čtení. Váhu neresetuj. Telefon ani záznam Bluetooth k přiřazení osob nepotřebuješ.

1. V prázdném správci zvol **Profily → Začít nastavení**. Pokud nevidíš kompatibilní ESP32, připrav nový uzel nebo balíček pro stávající proxy. Ponech **GitHub · v0.16.0**, zadání klíče v HA a předávání adres z HA. Doplň položky v `secrets.yaml`, nahraj firmware a přidej šifrovaný uzel do HA. Obnov seznam.
2. Vyber ESP32, zadej kód správce `wlm_access` a zvol **Hledat přes proxy**. Do minuty se zvaž, vyber správnou váhu a potvrď **Připojit pro čtení**. Toto vážení slouží k vyhledání.
3. V kroku **Zadej asociační klíč** ulož klíč váhy do ESP32, pokud chybí. Kód správce a klíč váhy jsou různé údaje.
4. Zkontroluj párování. U spárované proxy se uloženou vazbou pokračuj rovnou k vážení. Jinak spáruj přes Bluetooth a zadej PIN z displeje. Po přerušení pokračuj z **Profilů**.
5. Otevři **Profily** a počkej na výzvu k vážení. Každý se postupně zváží pod svými iniciálami. Po každé osobě potvrď přiřazení podle času a hmotnosti.

### Převzetí správy bez zálohy (experimentální)

Potřebuješ již aktivovanou váhu a její platný asociační klíč. Pokud chceš jen přijímat měření, zůstaň u průvodce prvním připojením. Pokud už Manager spravuje celý seznam, pokračuj běžnými úpravami v Profilech.

1. V prvním kroku průvodce zaškrtni **Povolit pozdější převzetí správy v HA**. Předávání adres z HA a klíč v ESP32 ponech zapnuté. Na starší proxy pro čtení s `learn_members: true` a `address_from_ha: true` aktualizuj komponenty, přidej pod `body_smart` volbu `allow_takeover: true` a jednou nahraj firmware. Nezapínej přitom `allow_settings` ani `allow_screens`.
2. Dokonči připojení podle průvodce. Nech každého uživatele váhy zvážit pod vlastním jménem a potvrď přiřazení. Každé ID potřebuje vlastní profil. Vyřeš čekající a ignorované nabídky. Pokud více ID sdílí jeden profil nebo některou osobu nemůžeš ověřit, zůstaň u čtení.
3. V **Profilech** zvol u každé osoby **Upravit**. Ověř iniciály, jméno, datum narození, pohlaví, výšku i orientační hmotnost. Vyber a seřaď obrazovky. **Uložit v HA** připraví osobu ke kontrole. Vážení neposkytuje původní osobní nastavení ani pořadí obrazovek.
4. V náhledu porovnej seznam se všemi lidmi na váze, včetně těch, kteří se delší dobu nevážili. Zadej skutečný počet uživatelů. **Přenos nahradí všechny profily i obrazovky. Chybějící osoba by byla odstraněna.** Pokud si nejsi jistý, nic nepotvrzuj. Původní stav váhy nelze z měření zpětně sestavit.
5. Zvol **Potvrdit a odeslat** a jednou se zvaž. Po potvrzení profilů i obrazovek uloží HA první úplnou zálohu připojení. Při částečném potvrzení nejprve dokonči obrazovky na záložce **Váha**. Při dalším vážení ověř jejich pořadí.
6. Na záložce **Váha → Nastavení připojení → Záloha připojení** můžeš stáhnout **První potvrzenou zálohu**. Je to první potvrzený stav po převzetí. Pozdější změny zahrnuje běžná záloha připojení. Oba soubory obsahují osobní údaje v otevřeném JSON. Ulož je bezpečně. Historii zálohuj zvlášť, klíč váhy zůstává mimo export.

Pokud začínáš se starou zálohou přiřazení pro čtení, ověř označené osoby novým vážením během stejného běhu HA. Obnovená historie sama o sobě přiřazení nepotvrdí.

### Ruční připojení

Použij správce a obě komponenty ESPHome ve verzi **0.16.0**. Příklad je připravený pro NodeMCU-32S, ESPHome 2026.12.2 a ESP-IDF 5.5.6. Samotná běžná Bluetooth proxy komunikaci s váhou nezajistí.

1. V **Profilech** založ každému, koho už váha poznává, místní profil s jedinečnými iniciálami (1–3 písmena A–Z nebo číslice). Pro hmotnost a čas zvol **Jen hmotnost**. Další obrazovky zpřístupní další senzory podle toho, co váha změří.
2. Můžeš [vyhledat váhu po instalaci ESP32](#m27) a tento krok přeskočit. Pro pevné adresy zvol v **Připojení** možnost **Hledat přes Bluetooth v HA** a zvaž se. Ověř správnou váhu a zvol **Použít tuto váhu**. Ruční zadání najdeš pod **Adresy váhy a ruční zadání**.
3. Otevři **Připojit bez úplné zálohy** a zvol nový název uzlu. Nech vybraný **GitHub · v0.16.0** a zadání klíče váhy v HA. Pokud tag ještě není vydaný nebo máš zdrojové soubory u sebe, vyber **Místní složka components** a zkopíruj `esphome/components` vedle YAML jako `components`.
4. Přes HTTPS otevři **Připravit klíče pro secrets.yaml**. Vlož obě vygenerované položky do `secrets.yaml` v ESPHome, ponech `wifi_ssid` a `wifi_password`. Vymaž schránku i její historii. Název uzlu už neměň. [Ruční nastavení a ukázkový YAML](esphome/README.md#first-connection) jsou k dispozici i bez přístupu ke schránce.
5. Zvol **Stáhnout YAML pro ESP32**, sestav a nahraj firmware v ESPHome. Přidej šifrovaný uzel ESPHome do HA pomocí klíče API. Ve správci obnov seznam zařízení, vyber nový uzel a ověř adresy. Zadej hodnotu položky končící na `_wlm_access` a zvol **Připojit pro čtení**.
6. V **Váha → Asociační klíč** zadej stávající klíč váhy (32 tisknutelných znaků ASCII bez mezer). Potvrď **Uložit do ESP32**. Mění se pouze údaj v proxy. Úspěšné uložení ověří zápis do paměti. Správnost klíče prověří až vážení.
7. Pokud proxy ještě není spárovaná, vypni Bluetooth na okolních telefonech. Dej váhu poblíž proxy, zvol **Váha → Párování Bluetooth → Spárovat váhu** a podrž tlačítko váhy asi tři sekundy. Při *Open Withings App* ho pusť. Šestimístný kód z displeje zadej do panelu. Už spárovanou proxy nepáruj znovu.
8. Po propojení se samostatná záložka **Připojení** přesune pod **Váha → Nastavení připojení**. Tam vyber profil a zvol **Čekat na vážení**. Do pěti minut se zváží jen tato osoba. Před potvrzením zkontroluj iniciály na displeji, hmotnost a čas. Opakuj pro ostatní. Stáhni zálohu přiřazení a zvlášť zálohu historie.

Přiřazení vychází z profilu v okamžiku potvrzení. Pozdější změny návrhu se do něj automaticky nepromítnou. Po restartu počkej na potvrzení profilů v proxy. Nakonec ověř nové vážení.

### Přidání váhy na stávající Bluetooth proxy

Pro první připojení ke čtení můžeš v krocích 3–5 použít běžnou proxy s ESP-IDF, šifrovaným API a volným Bluetooth spojením. Pokud už proxy obsahuje `body_smart` nebo `withings_manager`, další kopii nepřidávej.

1. Zálohuj původní konfiguraci. Zaškrtni **Použít stávající Bluetooth proxy** a zadej její název z `esphome.name`. Ponech zadání klíče váhy v HA. Do `secrets.yaml` přidej jen nově připravený kód správce. Původní klíč API zůstává.
2. Zvol **Stáhnout balíček pro proxy**. Soubor ulož jako `packages/withings.yaml` vedle hlavního YAML proxy. Pokud už máš oddíl `packages`, přidej do něj jen druhý řádek.

```yaml
packages:
  withings: !include packages/withings.yaml
```

3. Zkontroluj nastavení Bluetooth. Balíček počítá se třemi spojeními proxy a jedním pro váhu, potřebuje `io_capability: keyboard_display`. Nastavení v hlavním YAML má přednost. Ověř konfiguraci, sestav a nahraj firmware. V Manageru obnov seznam uzlů a pokračuj připojením pro čtení. Další osoby přiřadíš v HA bez úprav YAML.

<a id="m27"></a>
### Vyhledání přes proxy

1. Použij Manager i komponenty ESPHome ze stejného vydání. V kroku 3 vyber **GitHub · v0.16.0**, zadání klíče z HA a **Předávat adresy váhy z HA**. Nainstaluj firmware podle kroků 4–5. V YAML zůstane pouze nulová adresa Bluetooth klienta.
2. V **Připojení** obnov seznam, vyber šifrovanou proxy a zadej její kód správce. Zvol **Hledat přes proxy** a do minuty se zvaž. Nepouštěj párování. Vyhledání funguje i bez dalšího Bluetooth přijímače v HA.
3. U správné váhy klikni na **Použít tuto váhu**. Obě adresy se doplní. Pokud je vidět více vah, ověř je podle času probuzení a technických údajů. Při nejasnostech počkej, až vysílání vyprší, a probuď jen svou váhu. Potom potvrď připojení pro čtení a pokračuj krokem 6.

Proxy zachytí až osm dvojic adres v jednom hledání. Starší firmware v0.15.0 podporuje hledání přes Bluetooth v HA.

Po restartu ESP32 čeká na první spojení s Managerem přes šifrované API. Potom funguje i při dočasném výpadku HA. Cíl je pevný do dalšího restartu. Předání adres nenahrazuje párování ani asociační klíč. Stávající konfigurace s pevnými adresami fungují dál.

Přechod ze senzorů ESPHome na senzory Manageru vyžaduje [samostatný plán převodu](esphome/README.md#existing-sensor-transfer-m26). Samotná změna adres vlastnictví senzorů nemění.

<a id="m28"></a>

### Dvě váhy na jedné proxy (experimentální)

Použij dvě již aktivované váhy Body Smart WBS13. Manager i firmware proxy musí být ze stejného vydání. Na proxy zapni šifrované API, `address_from_ha`, `allow_key_update` a `store_history`. První váhu připoj podle postupu výše. Počkej na dokončení případného zápisu profilů a obrazovek.

1. Jako správce otevři **Váha → Nastavení připojení → Vyhledat a přidat druhou váhu**. Klikni na **Hledat přes proxy** a do minuty se zvaž na druhé váze.
2. Ověř, která váha se právě probudila. U ní zvol **Přidat druhou váhu** a potvrď **Přidat váhu**. Manager se znovu načte. YAML už kvůli druhé váze měnit nemusíš.
3. Přepni na **Váha 2** a ulož do ESP32 její vlastní asociační klíč. Pokud je potřeba spárování Bluetooth, použij ho na této kartě. Vyžaduje `allow_pairing`.
4. Vytvoř místní profily pro druhou váhu a každému přiřaď nové vážení. Zkontroluj čas a hmotnost před potvrzením. Profily se mezi váhami automaticky neslučují.

První váha si zachová ID entit, historii i možnosti zápisu. Každá má vlastní klíč, frontu, diagnostiku, senzory a historii. Pro uchování neodeslaných měření po restartu ESP32 je potřeba podporovaná konfigurace s `persist_history`.

ESP32 připojuje vždy jednu váhu. Druhá dostane při dalším vysílání přednost až na osm sekund. Pokud mezitím usne, může být nutné ji znovu probudit. Dvě fyzické váhy současně jsme zatím netestovali.

#### Správa druhé váhy

- **Zápis profilů a obrazovek** zapneš na **Váha 2 → Váha → Nastavení připojení → Správa profilů a obrazovek**. Vyber úplnou zálohu připojení druhé váhy a ověř všechny iniciály. U starší zálohy bez adres nejprve přiřaď všechny osoby podle kroku 4. Manager porovná ID osob a iniciály. U zálohy s oběma adresami můžeš krok 4 přeskočit. Samotné přiřazení z vážení k zápisu nestačí.
- **Potvrzení zálohy** uloží stávající neprázdný návrh do záloh a načte profily do HA. Do váhy zatím nic neposílá. Další změny na záložce Profily mohou při vážení nahradit celý seznam. Před potvrzením proto ověř, že záloha je aktuální. Úplnost seznamu neumí váha sama potvrdit. Firmware musí mít `allow_screens` pro obrazovky nebo `allow_settings` pro obojí.
- **Odebrat druhou váhu** najdeš ve stejném nastavení. Nech nejdřív dokončit přenosy. Po odpojení zůstanou v HA profily, historie a zálohy, v ESP32 klíč a Bluetooth párování. Opětovné přidání stejné dvojice adres obnoví místní vazby. Před další úpravou ověř, že se mezitím profily ve váze nezměnily.
- **Výměna proxy** se spouští z první váhy pro obě najednou. Zálohuj obě připojení a historie. Původní proxy nech zapnutou, dokud Manager neověří obě fronty a novou proxy. Po ověření už nikoho nevaž, odpoj starou proxy a potvrď přepnutí do dvou minut. Na nové proxy nastav samostatně klíče a párování pro obě váhy.

<a id="m29"></a>

### Společné profily a historie (experimentální)

V HA můžeš propojit profily ze [dvou vah](#m28). Pro zobrazení zdroje měření použij verzi karty Body Composition Card s podporou společné historie. Funkci jsme zatím testovali v simulaci.

1. Na obou váhách přiřaď uživatele k profilům. V záložce **Osoby** najdeš možné shody podle jména a vyplněného data narození. U jména se přehlíží velikost písmen a nadbytečné mezery. Diakritika zůstává významná. Hmotnost ani iniciály o shodě nerozhodují.
2. Zvol **Porovnat**, zkontroluj obě osoby a potvrď **Propojit**. Při více možnostech vyber jen správnou dvojici. Bez potvrzení se nic nepropojí. Počáteční údaje společné osoby se převezmou z váhy 1.
3. **Společná historie** ukáže původní časy, zdrojovou váhu i vynechaná vážení. Obě měření ze stejné sekundy zůstanou v seznamu. Pro aktuální stav má při shodě času přednost platné měření z váhy 1. Složení těla se vždy bere ze stejného měření jako hmotnost.
4. **Upravit osobu** uloží společné údaje do HA. U váhy s povoleným zápisem zvol **Připravit návrh** a na příslušné záložce **Váha** jej před přenosem zkontroluj. Iniciály a obrazovky zůstávají pro každou váhu zvlášť. Existující rozpracovaný návrh se nepřepíše.

Každá propojená osoba má vlastní sadu senzorů označenou **Společné**. Uživatel s přístupem k nim vidí údaje z obou vah. Zkontroluj jejich oprávnění v HA. Atribut `scale_number` označuje zdroj posledního platného měření. Původní entity obou vah zůstávají zachované pro automatizace. V automatickém výběru karty (`managed: withings`) společná osoba zastoupí oba profily. Ručně zadané entity zůstávají beze změny.

**Rozpojit** zastaví aktualizaci společných senzorů a opět nabídne profily zvlášť. Záznamy se mezi váhami nekopírují. Oprava nebo vynechání záznamu se ukládá u původní váhy a platí i po rozpojení. Propojení ukládá HA do soukromého úložiště `withings_local_manager.people`. Při přenosu na jinou instalaci použij úplnou zálohu HA. Export jedné váhy vazby mezi váhami neobsahuje.

### Fronta, tep a profily z HA

Aktualizuj nejdřív Manager a potom firmware proxy. Před aktualizací i návratem ke starší verzi nech vyprázdnit frontu v ESP32. Pro již propojenou váhu s potvrzenými profily lze zvolit předávání adres z HA. Volba `managed_members: true` přenese do proxy i potvrzená ID a rozsah měření jednotlivých profilů. Přidání osoby nevyžaduje nové sestavení. Pro první přiřazení uživatele zůstává samostatný režim `learn_members`.

Při přechodu ze statického seznamu nejdřív ověř, že osobní senzory už spravuje HA. Dřívější výjimky `ignore_timestamp` převeď na vynechaná měření v HA. Úprava samotného YAML nepřenáší historii senzorů ESPHome.

V **Měření** a ve společné historii uvidíš tep u konkrétního vážení. Na záložce **Váha** se po dokončení přenosu a vyprázdnění fronty zobrazí poslední uložené vážení s původním časem. Může být starší než poslední spojení.

- **Bez údaje o tepu** znamená, že v záznamu chybí hodnota. Důvod není známý. Stav měření tepu v profilu se uvádí zvlášť a platí k dnešku.
- **Tep čeká na hmotnost** znamená, že HA dostal samotný tep. Spojí ho jen s měřením stejné váhy, původního profilu a stejné sekundy. Samotný tep nevytvoří bod v grafu. HA uchová až 256 nejnovějších čekajících tepů na profil včetně zálohy historie.
- **Přenos se nezdařil** se týká pokusu o spojení nebo synchronizaci. Z tohoto pokusu nelze posoudit, jestli váha tep změřila.

Podrobná diagnostika uvádí zvlášť konflikty hmotnosti v proxy a HA. Odchylka do 0,05 gramu pokrývá zaokrouhlení při přenosu. Při větším rozdílu zůstane původní záznam beze změny. Podporovaný model je zatím Body Smart (WBS13). Vyhledání kandidáta Withings samo o sobě nepotvrzuje podporu daného modelu.

### Nový uživatel při běžném vážení

Automatické rozpoznání vyžaduje odpovídající verzi správce i proxy s `managed_members` nebo `learn_members`. Po připojení počkej na první synchronizaci správce s proxy. Další osoby už nevyžadují úpravu YAML, nový firmware ani spuštění pětiminutového čekání.

1. Ať se člověk zváží pod svým profilem na váze. Váha musí předat hmotnost a dosud neznámé ID. Host, samostatný tep ani starý záznam z doby před zapnutím detekce nabídku nespustí.
2. V záložce **Profily** ověř čas a hmotnost u nabídky **Nalezen nový uživatel váhy**. Nabídky vidí jen správce. Každé ID má jednu nabídku. **Ignorovat** po potvrzení skryje i další nabídky pro stejné ID. Nabídky můžeš znovu zapnout volbou **Znovu nabízet ignorované po dalším vážení**. Každá z těchto osob se musí znovu zvážit.
3. Zvol **Vytvořit profil** a doplň jméno, datum narození, pohlaví a výšku. Orientační hmotnost se předvyplní. Její změna zachová naměřenou hmotnost a čas v historii. Pro další vážení můžeš povolit i tep a složení těla.
4. Pokud už osoba profil má, zvol **Přiřadit k existujícímu**. Obě ID pak sdílejí historii a senzory. Před potvrzením ověř, že patří téže osobě. Počkej na potvrzení z proxy a zkontroluj další vážení.

Při nové nabídce HA zobrazí jedno společné upozornění pro danou váhu bez osobních údajů. Odkaz otevře správce. U druhé váhy vyber příslušnou záložku. Zavření upozornění nabídku neodstraní. Po vyřízení poslední nabídky upozornění zmizí.

Před přiřazením se uchová jen první zachycená hmotnost a čas pro každé ID. Do převzetí správcem je nabídka v operační paměti proxy. Potom přežije restart HA. Nový místní profil má senzory hmotnosti a času. Pro budoucí měření můžeš zapnout i další údaje. Celkem lze přiřadit osm ID na váhu.

Přiřazení nemění váhu. Nové místní vazby jsou součástí úplné zálohy HA. Samotný export profilů je neobsahuje.

### Profily a obrazovky na jednom místě

![Úprava profilu a pořadí obrazovek](docs/profile-cs.png)

V **Profilech** zvol u přiřazené osoby **Upravit**. Volba příjmu tepu a složení těla v HA sama o sobě nezapíná měření na váze. U připojení jen pro čtení můžeš u nalezeného uživatele změnit jeho místní údaje a příjem měření. Pro přechod na správu bez zálohy viz postup převzetí správy výše.

Pokud už Manager spravuje seznam této váhy a proxy povoluje zápis profilů (`allow_settings`), můžeš převzít i další nalezené osoby.

1. Doplň každou nalezenou osobu. Zkontroluj iniciály, datum narození, pohlaví, výšku i orientační hmotnost. Iniciály a pořadí obrazovek jsou jen návrh, z vážení je nelze vyčíst. Hmotnost je vždy první. Další obrazovky vyber a seřaď šipkami. Původní spravované profily zatím neměň.
2. **Uložit v HA** uloží návrh. Až budou připravené všechny nalezené profily, otevře se kontrola přenosu. Vrátíš se k ní přes **Zkontrolovat přenos**. Čekající nebo ignorované ID, případně více ID sdílejících jeden profil, brání převzetí.
3. Ověř celý seznam včetně osob, které se delší dobu nevážily. **Chybějící osoba by byla z váhy odstraněna.** Předchozí záloha ze správce zahrnuje jen dříve známý seznam. Pokud vše souhlasí, potvrď převzetí a zvol **Potvrdit a odeslat**. Přenos proběhne při dalším vážení. Po zhasnutí displeje ověř obrazovky při novém vážení.
4. Po potvrzení příjmu zůstávají původní ID i historie. Stáhni novou zálohu připojení. Další samostatné změny obrazovek se při běžném uložení zařadí do fronty bez přepisování osobních údajů.

### Import z Androidu (experimentální)

Správce může načíst návrh profilů a pořadí obrazovek ze záznamu komunikace aplikace Withings s Body Smart. [Jaké údaje posílá telefon](docs/M33.cs.md). Funkce je součástí HA Manageru a nevyžaduje změnu firmwaru proxy.

1. Použij vlastní úplný záznam Bluetooth HCI z Androidu. Musí obsahovat přenos profilů i obrazovek a obě potvrzení od váhy. Běžné vážení nemusí tyto údaje obsahovat. Po zachycení vypni záznam HCI.
2. V HA vyber správnou váhu a otevři **Zálohy → Import z Androidu → Vybrat záznam Bluetooth**. Vyber `btsnoop_hci.log`, `btsnoop_hci.log.last` (do 64 MiB) nebo běžný ZIP hlášení Androidu (do 512 MiB) s těmito soubory. Pokud prohlížeč ZIP nerozbalí, vyber samotný log.
3. Vyber přenos podle času a zvol **Porovnat s HA**. Nejnovější úplný přenos je první. Zkontroluj zdroj, jména, iniciály, narození, pohlaví, výšku, referenční hmotnost a pořadí obrazovek. Datum narození se převádí podle časového pásma HA. U staršího záznamu mohou být některé hodnoty zastaralé.
4. Zaškrtni pouze osoby, které chceš přidat nebo upravit. **Uložit do návrhu** vytvoří automatickou zálohu a ponechá ostatní osoby beze změny. Porovnání platí deset minut v otevřeném spojení. Při změně návrhu proveď nové porovnání.

Import nemění přiřazení měření, historii ani váhu. Zachová místní ID známých osob. U nové osoby potvrď přiřazení měření zvlášť. Záznam nenahrazuje úplnou zálohu připojení. Před případným ručním odesláním všech profilů ověř jejich aktuálnost a přiřazení.

Zpracování probíhá v prohlížeči. Do HA se při porovnání předá jen čas, identifikace váhy a vybraná pole osob a obrazovek z jednoho přenosu. Celý ZIP nebo log může obsahovat citlivé údaje dalších zařízení. Nesdílej jej a nevkládej ho do `www`. Čtečka podporuje dosud ověřené obrazovky WBS13 s firmwarem 1311. Neúplný přenos ani neznámou obrazovku nelze importovat.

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
