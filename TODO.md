# Withings Local Manager · Úkoly

- [x] **M31 – opravy po oponentuře**. Samostatný tep před hmotností i po potvrzení, zachování původního času, obnova fronty a historie, odlišení aktuálního nastavení, hostů, archivovaných profilů a konfliktů. Testy zahrnují průchod z C++ do HA.
- [x] **M31 – konfigurace bez osobních údajů v seznamu členů**. Režim `managed_members` načítá potvrzené profily z HA. Místní balíček pro migraci používá anglické stavové kódy a vynechává nefunkční tlačítka. Překlady jsou v panelu HA.
- [ ] **Ověření M31 v provozu**. Přenést výjimky z YAML do HA, nainstalovat nejprve Manager, zkontrolovat frontu a nahrát proxy. Ověřit ID osobních senzorů, historii, přiřazení vážení a doplnění tepu. Zkontrolovat případné externí automatizace závislé na původních stavech.
- [ ] **Podpora více modelů**. M31 odděluje popis WBS13 a odmítá neznámé modely. Pro další model získat anonymizované vzorky z vlastní váhy, ověřit identifikaci, jednotky a metriky, nejprve přidat čtení. Samostatně prověřit párování, profily a obrazovky. Otestovat dvě různé váhy se shodnými ID uživatelů i časy měření na jedné proxy.

- [x] **M27 – hledání na vybrané proxy**. Rozlišit více kandidátů, ověřit čerstvost a konflikty adres. Výběr je ruční, vyhledání nemění aktivní spojení.
- [x] **M28 – dvě váhy na jednom ESP32**. Oddělené klíče, vazby profilů, fronty, potvrzení měření, diagnostika a historie. Jeden Bluetooth klient. Druhá váha pro čtení a místní přiřazování osob. V simulaci ověřen překryv ID a časů, přednost čekající váhy, restart a opakovaný přenos.
- [ ] **Ověření M28 na dvou fyzických vahách**. Zkontrolovat zachování entit a historie první váhy, párování druhé, souběžné probuzení, výpadek HA a restart ESP32 s neodeslanými daty.
- [x] **M28 – správa obou vah**. Odebrání a opětovné připojení druhé váhy, výměna společné proxy, samostatné zápisy po potvrzení úplné zálohy. Ověřeno v simulaci.
- [x] **M29 – společné profily a historie**. Shody podle jména a data narození, ruční potvrzení, společné senzory a historie se zdrojem, samostatné návrhy změn a rozpojení. Testováno na simulovaných datech.
- [ ] **Ověření M29 na dvou fyzických vahách**. Zkontrolovat propojení stejné osoby, měření z obou zdrojů, vynechání a rozpojení na dashboardu.
- [x] **M30 – fronta a tep**. Doplnění údajů před potvrzením i během něj, zachování úplnějšího záznamu při restartu a rozlišení chybějícího tepu, nastavení profilu a chyby přenosu. Ověřeno v simulaci.
- [ ] **Ověření M30 na váze**. Porovnat displej a záznam v HA podle původního času při vážení s tepem i bez něj. Ověřit profil s vypnutým tepem, prázdnou frontu a zachování historie bez duplicit.

- [x] **M32 – Nalezen nový uživatel váhy**. Při běžné synchronizaci nabídnout v HA vytvoření místního profilu nebo propojení s existujícím profilem. Bez pětiminutového čekání, změny YAML nebo nového firmwaru pro každou osobu. Ověřeno v simulaci.
  - Před přiřazením ukázat správci čas a hmotnost k ověření. Přiřazení provést až po jeho potvrzení a zahrnout i první zachycené měření.
  - Pro stejné ID zobrazit jen jednu nabídku. Opakovaný přenos nesmí vytvořit duplicitní měření. Vážení hosta bez ID nabídku nespouští.
  - Po potvrzení vytvořit odpovídající senzory v HA a další měření přiřazovat automaticky. Seznam profilů ve váze ponechat beze změny.
- [ ] **Ověření M32 na jedné váze**. Po nasazení ověřit nové ID, jedno potvrzení, zachování prvního měření a další přenos do stejných senzorů. Zkontrolovat, že host nevyvolá nabídku a zůstanou původní entity i historie. Test se dvěma fyzickými váhami je odložený.
- [x] **M33 – [ověření čtení profilů a obrazovek](docs/M33.cs.md)**. U WBS13 s firmwarem 1311 nebylo v běžné komunikaci nalezeno čtení celého seznamu. Příkaz 1293 vrací pouze limit a verzi. Ověřeno staticky na firmwaru a aplikaci pro Android.
- [x] **M34 – [import z Androidu](README.cs.md#import-z-androidu-experimentální)**. Místní čtení BTSnoop a ZIP v prohlížeči, porovnání s návrhem, výběr osob, automatická záloha a uložení pouze do HA. Testy panelu a HA Core probíhají odděleně od skutečné instalace.
- [ ] **M34 – ověřit původní nezměněný záznam Androidu**. Porovnat poslední úplný přenos s uloženou zálohou včetně pořadí obrazovek. Dosud ověřena data zálohy se simulovanými Bluetooth pakety.
- [x] **M35 – doplnění profilu po vážení**. Oznámení v HA bez osobních údajů, předvyplněná orientační hmotnost, potvrzení místního profilu nebo propojení, senzory a původní čas prvního vážení.
- [x] **M36 – průvodce prvním připojením**. ESP32, hledání aktivované váhy, stávající klíč, kontrola párování a postupné vážení. Import z Androidu zůstává v Zálohách. Ověřeno v simulaci.
- [x] **M35 na zařízení**. Ověřena nabídka nového uživatele, první vážení a další přiřazení. Volba příjmu dalších údajů v HA sama nezmění obrazovky váhy.
- [ ] **M36 na čisté instalaci**. Ověřit celý průchod bez připojené proxy. Zachovat stávající domácí připojení i historii.
- [x] **M37 – společná správa profilů a obrazovek**. Jeden seznam, editor, místní příjem měření a samostatná kontrola při převzetí nalezených osob do spravovaného seznamu. Ověřeno v simulaci.
- [x] **M37 na zařízení**. Potvrzeno převzetí nalezeného profilu, zachování ID, historie a senzorů. Záloha připojení uložena.
- [ ] **M37 samostatné obrazovky**. Ověřit následnou změnu pořadí obrazovek přes editor na displeji váhy.
- [x] **M38 – převzetí správy bez předchozí zálohy**. Volitelné povolení v ESPHome, kontrola jednotlivých profilů, počtu uživatelů, potvrzení přenosu a automatická záloha. Ověřeno v simulaci včetně částečného potvrzení a obnovy.
- [ ] **M38 na zařízení**. Ověřit na samostatné instalaci s aktivovanou váhou a známým klíčem. Zkontrolovat displej, následnou úpravu obrazovek, restart proxy a obnovení zálohy. Domácí připojení ponechat beze změny.

- [x] **M38 na spravované váze**. Tři vážení přijata bez duplicit a bez opakování. Zachována historie, přiřazení a obrazovky. První převzetí bez zálohy zůstává samostatný test.
- [x] **M39 – příprava v0.16.0**. Průvodce pro GitHub i místní zdroje, soulad verzí, dvojjazyčné návody a kontrola obsahu obou balíčků.
- [x] **M40 – místní ověření vydání**. Test ZIPů na HA Core 2026.12.3 pokrývá aktualizaci z veřejné v0.15.0 a obnovu do prázdného úložiště v režimu čtení i správy. Simulovaná proxy ověřuje chybu zápisu na disk, výpadek před potvrzením, opakování a pozdní tep. Firmware pro NodeMCU-32S byl sestaven bez nahrání do zařízení. [Postup testu](CONTRIBUTING.cs.md#ověření-aktualizace-z-v0150).
- [x] **M40 – oponentura**. Regresní testy pokrývají opakované načtení dokončeného převodu po přejmenování či smazání entity, zachování ID při převzetí druhé váhy a časovou platnost pozdních výsledků hledání.
- [ ] **Vydání v0.16.0**. Spustit kontroly na GitHubu. Po vytvoření tagu ověřit načtení komponent přímo z GitHubu. Ověřit čistou instalaci a aktualizaci přes Marketplace nebo HACS s fyzickou váhou.
