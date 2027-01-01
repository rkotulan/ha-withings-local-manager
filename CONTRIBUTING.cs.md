# Vývoj a vydávání verzí · Withings Local Manager

[English](CONTRIBUTING.md) · [Český návod](README.cs.md) · [Konfigurace CI](.github/workflows/checks.yml)

**Sloučení do `main` spustí kontroly a připraví balíčky ke stažení.** Tag i veřejné vydání na GitHubu vytváří správce projektu ručně.

## Od změny k vydání

1. Pro novou změnu založ krátkodobou větev z aktuálního `develop`, například `feature/nazev-zmeny`. Otevři pull request do `develop`. V popisu uveď, co se změnilo a jak jsi to ověřil. Používej smyšlené údaje. Vynech osobní měření, přístupové údaje a soukromé zálohy.
2. Až budou změny připravené k vydání, aktualizuj verzi a [přehled změn](CHANGELOG.md) v `develop`. Otevři pull request z `develop` do `main` a zkontroluj celý rozdíl proti veřejné větvi.
3. Po úspěšných kontrolách změny sluč. V **Actions → Checks** počkej na výsledek pro nový commit v `main`. Poznamenej si jeho SHA pro vytvoření tagu.

## Kdy běží CI

| Událost na GitHubu | Kontroly a ověření balíčků | Balíčky ke stažení |
| --- | --- | --- |
| Samotný push do `feature/*` bez otevřeného pull requestu | Ne | Ne |
| Otevření nebo aktualizace pull requestu do `develop` či `main` | Ano | Ne |
| Push do `develop` | Ano | Ne |
| Push do `main` včetně sloučení | Ano | Po úspěchu |
| Push tagu `v*` | Ano, včetně ověření verze | Po úspěchu |

Úloha `package` čeká na `tests`, `esphome`, `hacs`, `hassfest`. Potom sestaví balíčky z kontrolovaného commitu a ověří jejich SHA-256. Při chybě nejdřív oprav příčinu v `develop`. Sloučení pouze v místním Gitu nespustí GitHub Actions.

## Chráněná větev pro vydání

Pravidlo **Develop to main** na GitHubu vyžaduje pro `main` pull request a šest úspěšných kontrol. [Kontrola release-source](.github/workflows/release-source.yml) ověří, že změny přicházejí z větve `develop` tohoto repozitáře. Dalších pět kontrol tvoří `tests`, `esphome`, `hacs`, `hassfest` a `package`. Veřejnou výchozí větví zůstává `main`. Pracuj v `develop` nebo do ní posílej pull requesty z pracovních větví.

Při sloučení do `main` použij merge commit. Před další prací ho přenes zpět do `develop`. V čisté pracovní kopii spusť následující příkazy.

```sh
git fetch origin
git switch develop
git merge --ff-only origin/develop
git merge --ff-only origin/main
git push origin develop
```

Pokud se větve rozešly, sluč `origin/main` do aktualizované větve `develop`, vyřeš případné konflikty a spusť kontroly. K synchronizaci nepoužívej vynucený push.

## Příprava verze

1. Verzi správce a obou komponent ESPHome měň společně. Výchozí údaj je v [manifest.json](custom_components/withings_local_manager/manifest.json). Sjednoť ho s `__init__.py`, `node.txt`, `panel.js` a [control.h](esphome/components/withings_manager/control.h). Zkontroluj také odkazy na tag v návodech.
2. Spusť `python -m unittest discover -s tests`. [Test verze](tests/test_release.py) porovnává manifest s údaji v panelu, šabloně, firmwaru a přehledu změn.
3. Pro kontrolu ukázek spusť v prostředí s ESPHome `python tests/check_esphome.py`. Do vydání tagu používej místní zdroj komponent. CI kontroluje konfigurace. Sestavení firmwaru a zkoušku na skutečné váze ověř zvlášť.

Balíčky můžeš ověřit místně příkazem `python tools/package.py packages` z kořene repozitáře. Skript čte commit `HEAD`. Cílová složka `packages` ještě nesmí existovat.

### Ověření aktualizace z v0.15.0

Test vyžaduje Python 3.14 a Home Assistant Core 2026.12.3. Použij důvěryhodný [vydaný ZIP správce](https://github.com/rkotulan/ha-withings-local-manager/releases/download/v0.15.0/withings-local-manager-0.15.0.zip) a kandidáta vytvořeného z aktuálního commitu. Skript ověří SHA-256 starého ZIPu a spouští kód obou verzí. Nepoužívej neověřené archivy.

```sh
python tests/upgrade_smoke.py withings-local-manager-0.15.0.zip packages/withings-local-manager-0.16.0.zip
```

Každý krok běží v samostatném procesu s dočasným úložištěm HA. Test nahradí ESPHome simulovanou službou. Ověří režim čtení i správu, stabilitu ID senzorů, obnovu záloh, chybu zápisu na disk a opakování po ztrátě potvrzení. Instalaci přes Marketplace a měření na skutečné váze ověř samostatně.

## Vydání na GitHubu

- [ ] Vytvoř tag `vX.Y.Z` na ověřeném commitu z `main` a odešli jen tento tag. Například verzi `0.16.0` odpovídá `v0.16.0`. Při neshodě verze úloha `package` selže.
- [ ] V **Actions → Checks** vyber běh pro tag a ověř SHA commitu. Po úspěchu stáhni artefakt `withings-local-<SHA>` a rozbal vnější archiv.
- [ ] V rozbalené složce spusť `sha256sum --check SHA256SUMS.txt`. V PowerShellu můžeš porovnat výstup `Get-FileHash -Algorithm SHA256 -Path *.zip` s odpovídajícím řádkem v `SHA256SUMS.txt`.
- [ ] V **Releases** připrav vydání pro existující tag. Vlož poznámky k této verzi a přilož `withings-local-manager-<version>.zip`, `body-smart-esphome-<version>.zip` a `SHA256SUMS.txt`. Oba ZIPy ponech zabalené. Před zveřejněním ověř načtení komponent ESPHome z nového tagu. Soukromý firmware do vydání nepatří.
- [ ] Zveřejni vydání a ověř instalaci i aktualizaci přes Marketplace nebo HACS. Zkontroluj načtení panelu a nové vážení na již aktivované váze.
