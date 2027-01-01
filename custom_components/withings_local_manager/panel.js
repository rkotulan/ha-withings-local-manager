// Bundled with the integration. No network connections outside the HA session.
const VERSION = "0.16.0";
const API = "withings_local_manager/manage";
const FORMAT = "withings-local-manager/1";
const LOCAL_MAP = "withings-local-mapping/1";
const DEFAULT_MODEL = {code: "WBS13", name: "Body Smart", tested_firmware: 1311};
const CARD =
  "type: custom:body-composition-card\nmanaged: withings\nlanguage: auto\ndays: 7\n";
const weightFormat = new Intl.NumberFormat("en-US", {
  useGrouping: false,
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});
const formWeight = (kg) => (kg === "" ? "" : weightFormat.format(kg));
const screens = {
  weight: ["Hmotnost", "Weight"],
  fat_mass: ["Tělesný tuk", "Fat mass"],
  muscle_mass: ["Svalová hmota", "Muscle mass"],
  visceral_fat: ["Viscerální tuk", "Visceral fat"],
  heart_rate: ["Tep", "Heart rate"],
};
const esc = (value) =>
  String(value).replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
const button = (cmd, label, id = "", cls = "", accessibleName = "") =>
  `<button type="button" class="${cls}" data-cmd="${cmd}" data-id="${esc(id)}"${accessibleName ? ` aria-label="${esc(accessibleName)}"` : ""}>${label}</button>`;
const css = `
:host{display:block;height:100%;overflow:auto;background:var(--primary-background-color,#f3f6f7);color:var(--primary-text-color,#162d39);font:16px/1.5 var(--paper-font-body1_-_font-family,system-ui,sans-serif);--accent:#00756e;--ink:var(--secondary-text-color,#526672);--rule:var(--divider-color,#d9e3e7)}
*{box-sizing:border-box}
header,.row,.actions,nav{display:flex;align-items:center;gap:12px}
header{height:60px;padding:0 12px;background:var(--app-header-background-color,#00685f);color:var(--app-header-text-color,#fff)}
header button{background:transparent;color:inherit;font-size:23px;padding:2px 10px}
main{width:min(100%,850px);padding:24px 16px 70px;margin:auto}
h1,h2,p{margin:0}h1{font-size:clamp(25px,5vw,34px);letter-spacing:-.7px}h2{font-size:19px}
small,.hint{color:var(--ink);font-size:14px}.hint{margin:6px 0 16px}
nav{border-bottom:1px solid var(--rule);margin:18px 0;gap:12px;flex-wrap:wrap}
nav button{background:none;color:var(--ink);padding:9px 2px;border-radius:0;border-bottom:3px solid transparent}
nav .selected{color:inherit;border-bottom-color:#22ad9e}
section,form{background:var(--card-background-color,#fff);border:1px solid var(--rule);border-radius:18px;padding:19px;margin:12px 0;overflow-wrap:anywhere}
.row{justify-content:space-between;flex-wrap:wrap}.actions{gap:8px;flex-wrap:wrap}
.sync{display:flex;align-items:center;gap:7px;font-size:14px;margin:6px 0;color:var(--ink)}
.sync::before{content:"";width:10px;height:10px;border-radius:50%;background:var(--dot,#929aa5);flex:none}
.orange{--dot:#e39222}.green{--dot:#21a675}.blue{--dot:#409afa}.red{--dot:#e35454}
.chip{display:inline-block;border-radius:9px;background:rgba(38,169,152,.13);padding:5px 9px;margin:5px 5px 0 0;font-size:14px}
button,input,select{font:inherit;color:inherit;min-height:44px;border-radius:11px;padding:9px 14px}
button{border:none;background:rgba(90,145,163,.14);cursor:pointer;font-size:14px;font-weight:600}
button:hover{filter:brightness(.93)}button:focus-visible{outline:3px solid #e6a848}
.primary{color:white;background:var(--accent)}.danger{color:var(--error-color,#b53228);background:transparent}
.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:15px;margin:20px 0}
.health{container-type:inline-size}
.health dl{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:14px 10px;margin:14px 0}
.health h3{margin:18px 0 0;padding-top:15px;border-top:1px solid var(--rule);font-size:17px}
.health h3+dl{grid-template-columns:repeat(3,minmax(0,1fr))}
.health .chip.failed{background:rgba(235,143,12,.18)}
.health .chip.idle{background:rgba(90,145,163,.14)}
@container (max-width:620px){.health dl,.health h3+dl{grid-template-columns:repeat(2,minmax(0,1fr))}}
@container (max-width:265px){.health dl,.health h3+dl{grid-template-columns:1fr}}
.health dt{font-size:13px;color:var(--ink)}.health dd{margin:2px 0;font-weight:600;font-variant-numeric:tabular-nums}
.health .warn{border-inline-start:3px solid var(--warning-color,#d78113);padding-inline-start:10px}
.health p:last-child{margin-bottom:0}
input:not([type=checkbox]),select{display:block;width:100%;min-width:0;background:var(--card-background-color,#fff);border:1px solid var(--rule);margin-top:5px}
label{font-size:14px}input[type=checkbox]{accent-color:var(--accent);width:19px;min-height:19px;height:19px;vertical-align:middle;margin-right:10px}
.screen{padding:10px 0;border-bottom:1px solid var(--rule)}
.screen:not(.record) button{min-height:36px;width:40px;padding:4px}
.end{margin-top:20px}.error{background:rgba(220,97,62,.13);padding:12px;border-radius:12px;margin:10px 0}
[hidden]{display:none!important}.empty{text-align:center;padding:35px 20px}
pre{white-space:pre-wrap;overflow-wrap:anywhere;padding:12px;background:rgba(38,169,152,.08);border-radius:10px}
.candidate{padding:14px 0;border-bottom:1px solid var(--rule);font-size:14px}
.scales{margin:14px 0 0;padding:4px;gap:4px;border:1px solid var(--rule);border-radius:16px}
.scales button{flex:1;background:transparent}
.scales button[aria-pressed=true]{color:var(--primary-text-color);background:color-mix(in srgb,#15afa0 20%,transparent);box-shadow:inset 0 0 0 1px #15afa0}
.candidate:last-child{border-bottom:0}
.candidate code{font-size:14px;letter-spacing:.02em}
#nearby{margin-top:10px}
#reading-check .actions{margin-top:12px}
.health dd{overflow-wrap:anywhere}
.http-warning{margin:14px 0;padding:14px 16px;border:1px solid rgba(222,150,35,.48);border-radius:13px;background:rgba(222,150,35,.09);font-size:14px}
.http-warning strong{display:flex;align-items:center;gap:8px;font-size:15px}
.http-warning svg{flex:none;color:var(--warning-color,#d78113)}
.http-warning p{margin:7px 0 11px}
.http-warning label{display:flex;align-items:flex-start;cursor:pointer;font-weight:600}
.http-warning input[type=checkbox]{flex:none;margin:1px 10px 0 0}
.key-dialog{width:min(440px,calc(100vw - 28px));max-width:none;max-height:calc(100dvh - 36px);padding:24px;border:1px solid var(--rule);border-radius:22px;background:var(--card-background-color,#fff);color:inherit;box-shadow:0 20px 70px #0004;overscroll-behavior:contain}
.key-dialog::backdrop{background:rgba(6,15,22,.58);backdrop-filter:blur(4px)}
.key-dialog.capture{width:min(640px,calc(100vw - 24px));padding:20px;overflow-wrap:anywhere}
.key-dialog.capture h2{margin-bottom:14px}
.key-dialog.capture p{margin:12px 0}
.key-dialog.capture .actions{position:sticky;bottom:-20px;background:var(--card-background-color,#fff);border-top:1px solid var(--rule);padding:14px 0;margin:6px 0 -12px}
.capture .member{padding:12px 0;border-top:1px solid var(--rule)}
.capture .member .chip{margin:0 0 0 auto;white-space:nowrap;font-size:13px}
.capture .member label b{min-width:0}
.capture .member label:has(input:checked) .chip{color:white;background:var(--accent)}
.capture .source{border-left:3px solid #e39222;padding-left:9px}
.capture .source.match{border-color:#15afa0}
.capture .member label{display:flex;align-items:center;gap:10px;font-weight:600;cursor:pointer}
.capture .member input{flex:none}
.capture dl{display:grid;grid-template-columns: minmax(78px,27%) 1fr;gap:5px 12px;font-size:14px;margin:9px 0 0}
.capture dt,.capture del{color:var(--ink)}.capture dd{margin:0}.capture button:disabled{opacity:.5;cursor:default}
.key-dialog h2{font-size:21px;line-height:1.3;letter-spacing:-.3px}
.key-dialog .key-icon{display:grid;place-items:center;flex:none;width:46px;height:46px;border-radius:15px;background:rgba(32,174,157,.14);color:color-mix(in srgb,#15afa0 66%,currentColor)}
.key-dialog .heading{display:flex;align-items:center;gap:14px}
.key-dialog .target{margin:21px 0 16px;padding:12px 15px;border-radius:13px;background:rgba(90,145,163,.10);overflow-wrap:anywhere}
.key-dialog .target small{display:block;font-size:13px}
.key-dialog .target b{font-size:16px}
.key-dialog p{color:var(--ink);font-size:15px}
.key-dialog .actions{justify-content:flex-end;margin-top:24px;gap:10px}
.key-dialog button{padding-inline:19px}
.key-dialog button:focus-visible{outline:2px solid color-mix(in srgb,#15afa0 66%,currentColor);outline-offset:2px}
.key-dialog .cancel{background:rgba(90,145,163,.08)}
.key-dialog .cancel:hover{background:rgba(90,145,163,.12)}
.steps{display:flex;gap:6px;margin:12px 0 16px}
.steps span{height:5px;border-radius:4px;background:var(--rule);flex:1}
.steps .done{background:#22ad9e}
.guide small{font-weight:600;letter-spacing:.04em}

.key-dialog.enroll .grid{gap:10px;margin:10px 0}
.key-dialog.enroll .target{margin:12px 0;padding:9px 12px}
.key-dialog.enroll .actions{margin-top:16px}
.key-dialog.enroll p{font-size:14px;margin-top:8px}
.key-dialog.enroll .metrics{display:flex;align-items:flex-start}
.key-dialog.enroll .metrics input{flex:none;margin:1px 9px 0 0}
@media(max-width:420px){.key-dialog{padding:18px}.key-dialog h2{font-size:19px}.key-dialog button{padding-inline:12px}.key-dialog .actions{gap:10px}}
.fold{border-top:1px solid var(--rule);padding:0}
.fold>summary{list-style:none;padding:14px 0;font-weight:600;display:flex;align-items:center;justify-content:space-between;gap:12px}
.fold>summary::-webkit-details-marker{display:none}
.fold>summary::after,.more::after{content:"";width:8px;height:8px;border:solid var(--ink);border-width:0 2px 2px 0;transform:rotate(45deg);margin:0 5px 4px;flex:none}
.fold[open]>summary::after{transform:rotate(225deg);margin:4px 5px 0}
.fold>summary:focus-visible{outline:2px solid #22ad9e}
.fold[open]{padding-bottom:14px}
.tools{padding-block:3px}
.tools>.fold:first-child{border-top:0}
.tools .fold section{padding:0;border:0;margin:0}
.more{background:none;display:flex;align-items:center;text-align:left;width:100%;border-radius:0;padding:14px 0;justify-content:space-between;border-top:1px solid var(--rule);font-size:16px}
.more::after{transform:rotate(-45deg);margin-bottom:0}
.health .overview dl{grid-template-columns:repeat(3,minmax(0,1fr));margin:18px 0}
.overview dd{font-size:18px}
@container(max-width:495px){.health .overview dl{grid-template-columns:repeat(2,minmax(0,1fr))}.overview dl div:first-child{grid-column:1/-1}.overview dd{font-size:16px}}
.health>.fold:last-child{margin-bottom:-12px}
.tools #lab[open]{padding-bottom:18px}
#reading-check{margin:8px 0 16px}
#reading-check p{font-size:14px;color:var(--ink)}
#scale-info dl{grid-template-columns:repeat(auto-fit,minmax(min(100%,165px),1fr))}
.summary-line{display:flex;gap:8px;align-items:center;flex-wrap:wrap}
.summary-line .sync{margin:0}
.summary-line .chip{margin:0 0 0 auto}
@media(max-width:430px){nav{gap:6px;justify-content:space-between}nav button{font-size:13px}}
summary{cursor:pointer}button:disabled{opacity:.55;cursor:default}
@media(max-width:520px){.grid{grid-template-columns:1fr}section,form{padding:15px}.row{gap:8px}main{padding-top:16px}}
`;
class WithingsManager extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this.checkRun = 0;
    this.scanRun = 0;
    this.tab = "profiles";
    this.shadowRoot.addEventListener("click", (event) => {
      const b = event.target.closest("button[data-cmd]");
      if (b && !this.busy) this.command(b.dataset.cmd, b.dataset.id);
    });
    this.shadowRoot.addEventListener("toggle", ({ target }) => {
      if (target.id !== "scale-key" || target.open) return;
      const field = target.querySelector("#association");
      if (field) field.value = "";
      this.lockHttpKey();
    }, true);
    this.shadowRoot.addEventListener("submit", (event) => {
      event.preventDefault();
      if (!this.busy) this.save(new FormData(event.target));
    });
    this.shadowRoot.addEventListener("input", ({ target }) => {
      if (["start-access", "setup-access"].includes(target.id))
        this.resetRadio();
      const fields = {
        "start-address": "start-identity",
        "ble-address": "scale-identity",
      };
      if (
        ![...Object.keys(fields), ...Object.values(fields)].includes(target.id)
      )
        return;
      this.selectedScale = null;
      if (fields[target.id])
        this.shadowRoot.getElementById(fields[target.id]).value = "";
      for (const check of this.shadowRoot.querySelectorAll(
        "#setup-confirm,#start-confirm",
      ))
        check.checked = false;
      const box = this.shadowRoot.getElementById("nearby");
      if (box) box.innerHTML = this.nearbyList(this.discovery);
    });
    this.shadowRoot.addEventListener("change", (event) => {
      if (["start-proxy", "setup-node"].includes(event.target.id)) {
        this.shadowRoot.querySelector("#start-access,#setup-access").value = "";
        this.resetRadio();
      }
      if (event.target.id === "start-source")
        this.shadowRoot.getElementById("start-local-hint").hidden = event.target.value !== "local";
      if (["start-managed", "node-managed", "start-address-ha"].includes(event.target.id)) {
        const get = (id) => this.shadowRoot.getElementById(id);
        const start = event.target.id.startsWith("start-");
        const option = get(start ? "start-address-ha" : "node-address-ha");
        if (option) {
          const enabled = get(start ? "start-managed" : "node-managed").checked;
          option.disabled = !enabled;
          option.closest("div").hidden = !enabled;
          if (!enabled) option.checked = false;
          if (start) {
            const takeover = get("start-takeover");
            takeover.disabled = !option.checked;
            if (takeover.disabled) takeover.checked = false;
          }
        }
      }
      if (event.target.id === "receive-details" && this.editor)
        this.editor.screens = event.target.checked ? ["weight", "heart_rate"] : ["weight"];
      else if (event.target.closest("#screens") && event.target.type === "checkbox" && this.editor)
        this.command("toggle", event.target.value);
      if (event.target.id === "trust-http") {
        const input = this.shadowRoot.getElementById("association");
        input.value = "";
        input.disabled = !event.target.checked;
        this.shadowRoot.getElementById("key-entry").hidden = input.disabled;
      }
      if (event.target.id === "start-shared") {
        const shared = event.target.checked;
        const get = (id) => this.shadowRoot.getElementById(id);
        for (const element of this.shadowRoot.querySelectorAll("[data-shared]"))
          element.hidden = element.dataset.shared !== String(shared);
        const node = get("start-node");
        node.value = shared ? "" : node.defaultValue;
        node.placeholder = shared ? "bluetooth-proxy" : "";
        if (get("secret-status")) get("secret-status").textContent = "";
        if (get("start-key")) get("start-key").value = "";
        node.focus();
      }
      if (event.target.id === "start-managed") {
        const managed = event.target.checked;
        const field = this.shadowRoot.getElementById("start-key");
        if (field) {
          field.value = "";
          field.closest("label").hidden = managed;
          this.shadowRoot.getElementById("secret-status").textContent = "";
        }
      }
      if (event.target.id === "upload") this.importFile(event.target.files[0]);
      if (event.target.id === "android-log") this.readAndroid(event.target);
      if (event.target.id === "person")
        this.records("list", { source: event.target.value, offset: 0 });
      if (event.target.id === "history-file") this.importHistory(event.target);
      if (event.target.id === "roster-file") this.readRoster(event.target);
    });
  }
  set hass(value) {
    if (!value) return;
    this._hass = value;
    const locale = value.language || value.locale?.language || "en";
    if (this.locale === locale) return;
    this.locale = locale;
    this.lang = /^cs(-|$)/i.test(locale) ? "cs" : "en";
    if (!this.started) {
      this.started = true;
      return this.load("get");
    }
    // Rebuild translated labels without saving or discarding an open draft.
    const form = this.shadowRoot.querySelector("form");
    const draft = form && new FormData(form);
    const error = this.shadowRoot.querySelector("#error");
    this.render();
    if (draft) {
      const fields = this.shadowRoot.querySelector("form").elements;
      for (const [key, val] of draft) fields.namedItem(key).value = val;
    }
    if (error && !error.hidden) this.error(error.dataset.code);
  }
  callWS(message) {
    return this._hass.callWS(this.scale ? { ...message, scale: this.scale } : message);
  }
  switcher() {
    const second = this.data?.second_scale;
    if (!second || this.editor || !this.selectScale) return "";
    const t = this.t.bind(this);
    return `<div class="row scales" role="group" aria-label="${t("Váhy", "Scales")}">
      <button data-cmd="scale-one" aria-pressed="${!this.scale}">${t("Váha 1", "Scale 1")}</button>
      <button data-cmd="scale-two" aria-pressed="${!!this.scale}">${t("Váha 2", "Scale 2")} · ${esc(second.slice(-5))}</button>
    </div>`;
  }
  t(cs, en) {
    return this.lang === "cs" ? cs : en;
  }
  weight(kg) {
    return kg.toLocaleString(this.locale, {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    });
  }
  title(key) {
    return this.t(...screens[key]);
  }
  async load(action, params = {}) {
    if (this.busy) return;
    this.busy = true;
    try {
      this.data = await this.callWS({
        type: API,
        watch: this.tab !== "backups" || ["restore", "import"].includes(action),
        include_scale_backup: true,
        action,
        ...(this.data ? { revision: this.data.revision } : {}),
        ...params,
      });
      this.editor = null;
      if (["edit_reader","edit"].includes(action) && (this.isReader(params.target) || params.prepare_member) && this.reviewReaders()) {
        this.command("review-readers");
        return;
      }
      if (["restore", "import"].includes(action)) this.tab = "profiles";
      this.render();
      if (this.openDevice && this.data.linked) {
        this.openDevice = false;
        this.command("device");
      }
    } catch (error) {
      this.error(error.code);
    } finally {
      this.busy = false;
    }
  }
  error(code) {
    const t = this.t.bind(this);
    const messages = {
      takeover_yaml: t("Vyber klíč v ESP32 a předávání adres z HA.", "Select key storage on ESP32 and addresses from HA."),
      member_count: t("Počet osob na váze musí odpovídat seznamu. Pokud někdo chybí, vrať se do Profilů.", "The number of users on the scale must match the list. Return to Profiles if anyone is missing."),
      incomplete: t("Seznam není úplný. Vyřeš nové uživatele a zkontroluj návrhy v Profilech.", "The roster is incomplete. Resolve new users and check drafts in Profiles."),
      capture_invalid: t("Soubor není platný záznam Android BTSnoop ani podporovaný ZIP.", "Choose a valid Android BTSnoop log or supported bugreport ZIP."),
      capture_missing: t("ZIP neobsahuje btsnoop_hci.log ani jeho předchozí verzi.", "The ZIP has no btsnoop_hci.log or previous log."),
      capture_size: t("Podporujeme log do 64 MiB a běžný ZIP do 512 MiB.", "Use a log up to 64 MiB or a standard ZIP up to 512 MiB."),
      capture_zip: t("Prohlížeč neumí rozbalit tento ZIP. Vyber přímo btsnoop_hci.log.", "This browser cannot unpack the ZIP. Select btsnoop_hci.log directly."),
      capture_incomplete: t("Chybí úplný potvrzený přenos profilů a obrazovek. Samotné vážení nestačí.", "No complete acknowledged transfer of profiles and screens. A weigh-in alone is insufficient."),
      capture_screen: t("Přenos obsahuje nepodporované obrazovky. Nelze bezpečně obnovit pořadí.", "The transfer contains unsupported screens. Their order cannot be restored safely."),
      capture_model: t("Tento import je ověřený pro Body Smart s firmwarem 1311.", "This import is verified for Body Smart firmware 1311."),
      capture_full: t("Po sloučení by bylo více než osm profilů. Vyber méně osob.", "The merged draft would exceed eight profiles. Select fewer people."),
      capture_worker: t("Čtečku se nepodařilo spustit nebo zpracování trvalo příliš dlouho.", "The reader could not start or took too long."),
      key_encryption: t("Klíč se nepodařilo zašifrovat. Zkus HA otevřít přes HTTPS.", "Could not encrypt the key. Try opening HA over HTTPS."),
      key_format: t("Zadej přesně 32 tisknutelných znaků ASCII bez mezer.", "Enter exactly 32 printable ASCII characters without spaces."),
      key_storage: t("Uložení klíče nelze potvrdit. Ověř spojení a stav ESP32.", "Could not confirm key storage. Check the connection and ESP32 status."),
      scan_unsupported: t("Tato proxy nepodporuje místní hledání. Použij Bluetooth v HA nebo aktualizuj firmware proxy.", "This proxy cannot scan directly. Use HA Bluetooth or update the proxy firmware."),
      scan_full: t("Proxy zachytila příliš mnoho vah. Počkej minutu a probuď jen svou váhu.", "Too many scales nearby. Wait a minute and wake only your scale."),
      wrong_scale: t(
        "Ověř obě adresy váhy. Nepoužívej zástupné hodnoty.",
        "Check both scale addresses. Do not use placeholders.",
      ),
      incompatible: t(
        "Tuto verzi protokolu nelze použít. Ověř firmware proxy a verzi správce.",
        "Unsupported protocol. Check the proxy firmware and manager version.",
      ),
      old_online: t(
        "Původní proxy je stále online. Odpoj ji a znovu ověř náhradní zařízení.",
        "The original proxy is still online. Disconnect it and check the replacement again.",
      ),
      busy_proxy: t(
        "Proxy přenáší data, má nevyřízená měření nebo chybu paměti. Zkontroluj stav obou zařízení.",
        "A proxy is busy, has pending readings or a storage fault. Check both devices.",
      ),
      collision: t(
        "Ve stejnou sekundu už existuje jiné měření. Nic se nezměnilo.",
        "Another reading exists at this second. Nothing changed.",
      ),
      proxy: t(
        "Spojení s proxy se nepodařilo ověřit. Zkontroluj ESPHome a znovu načti stav.",
        "Could not verify the proxy connection. Check ESPHome and refresh the status.",
      ),
      pin: t("Zadej šest číslic z váhy.", "Enter six digits from the scale."),
      disabled: t(
        "Proxy tuto operaci nepovoluje. Znovu ověř spojení.",
        "The proxy does not allow this operation. Check the connection again.",
      ),
      review: t(
        "Nejprve zaškrtni potvrzení kontroly všech profilů.",
        "Review the full list and tick the confirmation box first.",
      ),
      removal: t(
        "Potvrď také odebrání označených osob z váhy.",
        "Confirm removal of the listed people from the scale.",
      ),
      recovery: t(
        "Potvrď opakování původního seznamu po nejistém přenosu.",
        "Confirm resending the original list after uncertain delivery.",
      ),
      details: t(
        "Pro přenos vyplň pohlaví a datum narození.",
        "Enter sex and date of birth for the transfer.",
      ),
      device_name: t(
        "Jméno pro váhu může mít po převodu na latinku 1 až 16 znaků.",
        "The name must have 1–16 characters after conversion to ASCII.",
      ),
      roster: t(
        "Zkontroluj původ profilů, velikost seznamu a hmotnost do 200 kg.",
        "Check profile origin, list size and the 200 kg weight limit.",
      ),
      empty: t("Prázdný seznam nelze odeslat.", "Cannot send an empty list."),
      pending: t(
        "Počkej na dokončení předchozího požadavku.",
        "Wait for the previous request to finish.",
      ),
      same: t("Žádné změny k přenosu.", "No changes to send."),
      same_time: t("Profil už v tento okamžik má jiné měření. Ověř vybranou osobu.", "This profile already has a reading at that time. Check the selected person."),
      duplicate: t(
        "Tyto iniciály už někdo používá.",
        "These initials are taken.",
      ),
      stale: t(
        "Seznam se mezitím změnil. Obnov zobrazení a zkontroluj úpravy.",
        "Another session changed this list. Refresh and review your changes.",
      ),
      storage: t(
        "Uložení se nepodařilo ověřit.",
        "The save could not be verified.",
      ),
      date: t("Zkontroluj datum narození.", "Check the birth date."),
      limit: t(
        "Nejprve smaž jednu z deseti ručních záloh.",
        "Delete one of the ten manual backups first.",
      ),
      invalid: t(
        "Zkontroluj údaje a formát zálohy.",
        "Check the profile or backup format.",
      ),
    };
    if (!this.shadowRoot.querySelector("#error")) this.render();
    const box = this.shadowRoot.querySelector("#error");
    box.dataset.code = code;
    box.innerHTML =
      (Object.hasOwn(messages, code)
        ? messages[code]
        : t("Panel není dostupný.", "Panel unavailable.")) +
      " " +
      button("reload", t("Načíst znovu", "Reload"));
    box.hidden = false;
    box.scrollIntoView({ block: "nearest" });
  }
  render() {
    this.shadowRoot.querySelector(".key-dialog")?.close();
    this.stopSetupChecks();
    this.watchProfiles();
    const model = this.data?.model || DEFAULT_MODEL;
    const t = this.t.bind(this);
    this.shadowRoot.innerHTML = `<style>${css}</style><header><button aria-label="Menu" data-cmd="menu">☰</button><b>Withings Local</b></header>
    <main><small>WITHINGS · ${esc(model.code)}</small><h1>${esc(model.name)}</h1>${this.switcher()}
    ${this.tab === "profiles" && !this.editor && this.data?.profiles.length && !this.data.detection?.local_only ? `<p class="hint">${t("Profily se zálohují v Home Assistantu. Stav přenosu najdeš u každého profilu.", "Home Assistant backs up profiles. Each profile shows its transfer status.")}</p>` : ""}
    <div role="alert" id="error" class="error" hidden></div>
    ${this.data ? (this.editor ? this.form() : `<nav>${this.navigation()}</nav>${this.tab === "people" ? this.peoplePage() : this.tab === "setup" ? this.setupPage() : this.tab === "device" ? this.devicePage() : this.tab === "records" ? this.recordsPage() : this.tab === "profiles" ? this.profiles() : this.backups()}`) : ""}
    </main>`;
  }
  navigation() {
    const t = this.t.bind(this);
    const tabs = {
      profiles: t("Profily", "Profiles") + " · " + this.household().length,
      ...(this.data.second_scale ? {people:t("Osoby", "People")} : {}),
      backups: t("Zálohy", "Backups") + " · " + this.data.backups.length,
    };
    if (this.data.linked)
      Object.assign(tabs, {
        records: t("Měření", "Measurements"),
        device: t("Váha", "Scale"),
      });
    else tabs.setup = t("Připojení", "Connection");
    const selected = this.data.linked && this.tab === "setup" ? "device" : this.tab;
    return Object.entries(tabs)
      .map(([id, title]) =>
        button(id, title, "", selected === id ? "selected" : ""),
      )
      .join("");
  }
  fold(id, title, content, expand = false) {
    // Preserve open groups during status polling and language changes.
    const open = expand || this.shadowRoot.getElementById(id)?.open;
    return `<details class="fold" id="${id}" ${open ? "open" : ""}><summary>${title}</summary>${content}</details>`;
  }
  versionNotice(info) {
    const t = this.t.bind(this);
    const labels = {
      legacy: t(
        "Starší firmware bez čísla verze. Výměna vyžaduje novou proxy s podporou výměny.",
        "Older firmware without a version report. Choose a compatible replacement proxy.",
      ),
      compatible: t("Kompatibilní firmware", "Compatible firmware"),
      incompatible: t(
        "Nekompatibilní protokol nebo jiná váha. Přenos pozastaven.",
        "Incompatible protocol or different scale. Transfer paused.",
      ),
      offline: t(
        "Proxy je offline nebo nelze ověřit přístup.",
        "Proxy offline or access unavailable.",
      ),
    };
    if (!labels[info.compatibility]) return "";
    return `<p class="hint">${labels[info.compatibility]} ${esc(info.firmware || "")} · ${t("Správce", "Manager")} ${VERSION}</p>`;
  }
  addressFields(info, first) {
    const t = this.t.bind(this);
    return `<details class="end" id="manual-addresses">
      <summary>${t("Adresy váhy a ruční zadání", "Scale addresses and manual entry")}</summary>
      <div class="grid">
        <label>${t("Bluetooth adresa váhy", "Scale Bluetooth address")}<input id="${first ? "start-address" : "ble-address"}" maxlength="17" placeholder="XX:XX:XX:XX:XX:XX" value="${esc(info.address || this.roster?.address || "")}"></label>
        <label>${t("Interní adresa, jen pokud se liší", "Internal address, only if different")}<input id="${first ? "start-identity" : "scale-identity"}" maxlength="17" value="${esc(info.identity || this.roster?.identity || "")}"></label>
      </div>
    </details>`;
  }
  firmwareForm(info) {
    const t = this.t.bind(this);
    return `<details class="end"><summary>${t("Připravit YAML pro nový ESP32", "Prepare YAML for a new ESP32")}</summary>
    <p class="hint">${t("Pro samostatný NodeMCU-32S. Připrav secrets.yaml, soubor vygeneruj a nahraj v ESPHome. Obsahuje ID členů. Zachovej původní konfiguraci sdílené proxy. Pro místní sestavení zkopíruj složku esphome/components vedle YAML.", "For a standalone NodeMCU-32S. Prepare secrets.yaml, generate the file and install it in ESPHome. It contains member IDs. Preserve the existing shared proxy configuration. For local builds, copy the esphome/components folder next to the YAML.")}</p>
    <div class="grid">
      <label>${t("Název nového uzlu", "New node name")}<input id="new-node" maxlength="31" value="${info.linked ? "body-smart-new" : "body-smart-lab"}"></label>
      ${this.sourceOption("component-source")}
    </div>
    ${info.linked ? this.addressFields(info, false) : ""}
    <label>${t("Oprávnění po instalaci", "Access after installation")}<select id="writes">
      ${this.discovery?.managed_second ? "" : `<option value="none">${t("Pouze čtení měření", "Read measurements only")}</option>`}
      <option value="screens">${t("Čtení a změny obrazovek", "Read and edit screens")}</option>
      <option value="profiles">${t("Čtení, obrazovky a profily", "Read, edit screens and profiles")}</option>
    </select></label>
    <p class="hint">${t("S povoleným zápisem může Uložit zařadit změny do fronty pro další vážení. Oprávnění změníš novým sestavením firmwaru.", "With writes enabled, Save can queue changes for the next weigh-in. Rebuild firmware to change permissions.")}</p>
    ${this.keyOption("node-managed")}
    ${this.addressOption("node-address-ha")}
    <label><input id="enable-pair" type="checkbox">${t("Povolit ruční párování v HA", "Allow manual pairing in HA")}</label><br>
    <label><input id="node-provision" type="checkbox">${t("Lokální klíč pro TOVÁRNÍ váhu (experimentální). Vyžaduje klíč v ESP32 a párování.", "Local key for a FACTORY scale (experimental). Requires ESP32 key storage and pairing.")}</label><br>
    <label><input id="flash" type="checkbox">${t("Uchovat čekající měření při restartu ESP32", "Keep queued readings across ESP32 restarts")}</label>
    <p class="hint">${t("Ukládá ID a měření do flash bez dodatečného šifrování.", "Stores IDs and readings in flash without additional encryption.")}</p>
    ${button("setup-yaml", t("Stáhnout YAML", "Download YAML"))}</details>`;
  }
  sourceOption(id) {
    const t = this.t.bind(this);
    return `<label>${t("Zdroj komponent", "Component source")}<select id="${id}">
      <option value="local">${t("Místní složka components", "Local components folder")}</option>
      <option value="github" selected>GitHub · v${VERSION}</option>
    </select></label>`;
  }
  keyOption(id) {
    return `<label><input type="checkbox" id="${id}" checked ${this.data.second_scale ? "disabled" : ""}>${this.t("Zadat klíč váhy až po propojení v HA (Váha → Asociační klíč)", "Enter the scale key after linking in HA (Scale → Association key)")}</label><br>`;
  }
  addressOption(id, auto = false) {
    if (this.data.second_scale)
      return `<label><input id="${id}" type="checkbox" checked disabled>${this.t("Adresy a profily obou vah z HA", "Both scales use addresses and profiles from HA")}</label>`;
    const managed = id === "node-address-ha";
    return `<div><label><input id="${id}" type="checkbox" ${auto ? "checked" : ""}>${this.t("Předávat adresy váhy z HA", "Supply scale addresses from HA")}</label>
      <p class="hint">${managed
        ? this.t("Proxy načte adresy i potvrzené profily z HA. Změny profilů nevyžadují nový firmware.", "The proxy gets both addresses and confirmed profiles from HA. Profile changes need no firmware rebuild.")
        : this.t("Po restartu čeká ESP32 na adresy od Manageru. Při připojení ověř obě adresy.", "After restart, ESP32 waits for addresses from Manager. Verify both addresses when linking.")}</p></div>`;
  }
  firstForm(info, guided = false) {
    const t = this.t.bind(this);
    const existing = info.linked;
    const node = existing ? "body-smart-new" : "body-smart-start";
    return `<section><h2>${guided ? t("Příprava proxy", "Prepare the proxy") : t("Připojit bez úplné zálohy", "Connect without a full backup")}</h2>
    <p class="hint">${t("Pro aktivovanou váhu se známým klíčem. Členy přiřadíš podle nového vážení. Do váhy se nezapisují profily ani obrazovky.", "For an activated scale with an existing key. Link each person using a fresh weigh-in. Profiles and screens on the scale stay unchanged.")}</p>
    ${guided ? `<p class="hint">${t("Pro automatické rozpoznání uživatelů použij komponenty ze stejného vydání jako správce.", "For automatic user detection, use components from the same release as the manager.")}</p>` : ""}
    ${guided ? "" : "<h3>1 · ESPHome</h3>"}
    <label><input id="start-shared" type="checkbox">${t("Použít stávající Bluetooth proxy", "Use an existing Bluetooth proxy")}</label>
    <div class="grid">
      <label>${t("Název uzlu ESPHome", "ESPHome node name")}<input id="start-node" maxlength="31" value="${node}"></label>
      ${this.sourceOption("start-source")}
    </div>
    <p class="hint" data-shared="false">${t("Pro nový uzel NodeMCU-32S ponech v secrets.yaml wifi_ssid a wifi_password.", "For a new NodeMCU-32S node, keep wifi_ssid and wifi_password in secrets.yaml.")}</p>
    <p class="hint" data-shared="true" hidden>${t("Zadej stávající název proxy z ESPHome. Potřebuješ ESP32 s ESP-IDF, šifrovaným API a jedním volným Bluetooth spojením. Pro proxy bez komponenty Withings Local.", "Enter the current ESPHome node name. Use an ESP32 with ESP-IDF, encrypted API and one free Bluetooth connection. For proxies without Withings Local.")}</p>
    <p class="hint" id="start-local-hint" hidden>${t("U místního zdroje zkopíruj esphome/components vedle hlavního YAML.", "For local builds, copy esphome/components next to the main YAML.")}</p>
    ${existing ? this.addressFields(info, true) : ""}
    ${this.keyOption("start-managed")}
    ${this.addressOption("start-address-ha", guided)}
    <label><input id="start-takeover" type="checkbox" ${guided ? "" : "disabled"}>${t("Povolit pozdější převzetí správy v HA (experimentální)", "Allow later takeover in HA (experimental)")}</label>
    <p class="hint">${t("Vyžaduje klíč v ESP32 a adresy z HA. Zápis povolíš až po kontrole všech osob.", "Requires key storage on ESP32 and addresses from HA. Writes require a separate review of all users.")}</p>
    ${
      navigator.clipboard?.writeText
        ? `<details><summary>${t("Připravit klíče pro secrets.yaml", "Prepare keys for secrets.yaml")}</summary>
    <p class="hint" data-shared="false">${t("Kód správce a klíč API vzniknou v prohlížeči.", "Your browser creates the access code and API key.")}</p>
    <p class="hint" data-shared="true" hidden>${t("Stávající klíč API zůstane stejný. Prohlížeč připraví kód správce.", "Your existing API key stays unchanged. The browser generates a manager access code.")}</p>
    <p class="hint">${t("Asociační klíč váhy zůstane mimo zprávy správce i stažený YAML. Položky přidej do secrets.yaml, nepřepisuj jiné klíče a vymaž schránku.", "The scale key stays out of manager requests and downloaded YAML. Append the entries to secrets.yaml, keep other keys intact and clear the clipboard.")}</p>
    <label hidden>${t("Stávající asociační klíč váhy (32 znaků)", "Existing scale association key (32 characters)")}<input type="password" id="start-key" autocomplete="off"></label>
    <div class="end">${button("secret-copy", t("Vytvořit a zkopírovat položky", "Generate and copy entries"))}</div>
    <p id="secret-status" role="status"></p></details>`
        : `<p class="hint">${t("Pro přípravu klíčů otevři HA přes HTTPS s přístupem ke schránce. Jinak je vyplň přímo v ESPHome podle staženého YAML.", "To prepare credentials open HA over HTTPS with clipboard access, or supply them directly in ESPHome using the downloaded YAML.")}</p>`
    }
    <div class="end">${button("setup-learn_yaml", `<span data-shared="false">${t("Stáhnout YAML pro ESP32", "Download ESP32 YAML")}</span><span data-shared="true" hidden>${t("Stáhnout balíček pro proxy", "Download proxy package")}</span>`)}</div>
    <p class="hint end" data-shared="false">${t("Nainstaluj YAML v ESPHome, přidej šifrovaný uzel do HA a obnov seznam. Potom znovu ověř adresy.", "Install the YAML in ESPHome, add the encrypted node to HA, refresh devices and check the addresses again.")}</p>
    <div data-shared="true" hidden>
      <p class="hint">${t("Stažený soubor ulož do podsložky packages vedle YAML proxy. Do hlavního YAML přidej tyto řádky. Pokud už máš packages, přidej jen druhý řádek.", "Save the download in a packages subfolder next to the proxy YAML. Add these lines to the main YAML. If packages already exists, add only the second line.")}</p>
      <pre style="white-space:pre-wrap;overflow-wrap:anywhere">packages:
  withings: !include packages/withings.yaml</pre>
      <p class="hint">${t("Ověř konfiguraci, nahraj firmware proxy a obnov seznam zařízení.", "Validate the configuration, install the proxy firmware and refresh the device list.")}</p>
    </div>
    ${!guided && !existing && info.nodes.length ? this.startConfirmation() : ""}
    </section>`;
  }
  startConfirmation(guided = false) {
    const t = this.t.bind(this);
    return `${guided ? "" : "<h3>2 · Home Assistant</h3>"}
    <label><input id="start-confirm" type="checkbox">${t("Ověřil jsem, že uzel patří této váze.", "I verified the node belongs to this scale.")}</label>
    <div class="end">${button("setup-start", t("Připojit pro čtení", "Connect for reading"), "", "primary")}</div>`;
  }
  async copySecrets() {
    const get = (id) => this.shadowRoot.getElementById(id);
    const node = get("start-node").value.trim();
    const key = get("start-key"),
      status = get("secret-status");
    if (!/^[a-z0-9][a-z0-9-]{0,29}[a-z0-9]$/.test(node))
      return get("start-node").focus();
    const managed = get("start-managed").checked;
    if (!managed && !/^[!-~]{32}$/.test(key.value)) {
      status.textContent = this.t(
        "Ověř 32 znaků bez mezer.",
        "Check for 32 characters without spaces.",
      );
      return key.focus();
    }
    const prefix = node.replaceAll("-", "_");
    try {
      const random = () => crypto.getRandomValues(new Uint8Array(32));
      const access = Array.from(random(), (v) =>
        v.toString(16).padStart(2, "0"),
      ).join("");
      const shared = get("start-shared").checked;
      const lines = [
        ["wlm_access", access],
        ...(shared ? [] : [["api_encryption_key", btoa(String.fromCharCode(...random()))]]),
        ...(managed ? [] : [["scale_association_key", key.value]]),
      ].map(([k, v]) => `${prefix}_${k}: ${JSON.stringify(v)}`);
      await navigator.clipboard.writeText(lines.join("\n") + "\n");
      status.textContent = this.t(
        "Zkopírováno. Ulož do secrets.yaml a použij stejný název uzlu při stažení YAML.",
        "Copied. Save in secrets.yaml and use the same node name for the YAML.",
      );
      get("start-node").readOnly = true;
      get("start-shared").disabled = true;
    } catch {
      status.textContent = this.t(
        "Otevři HA přes HTTPS a povol schránku. Klíče můžeš zadat přímo v ESPHome podle názvů v YAML.",
        "Open HA over HTTPS and allow clipboard access, or enter the keys in ESPHome using the names in the YAML.",
      );
    } finally {
      key.value = "";
    }
  }
  inspectionForm() {
    const t = this.t.bind(this);
    return `<section class="tools"><details class="fold" id="lab">
    <summary>${t("Zjistit stav instalace bez klíče", "Check installation state without a scale key")}</summary>
    <p class="hint">${t("Experiment pro samostatný ESP32 a testovací WBS13 s firmwarem 1311. Váhu neresetuj. Kontrola nezíská klíč, nedokončí instalaci a nečte měření.", "Experimental check for a separate ESP32 and a test WBS13 running firmware 1311. Do not reset the scale. This cannot retrieve keys, complete installation or read measurements.")}</p>
    <div class="grid"><label>${t("Testovací uzel", "Lab node")}<input id="lab-node" value="body-smart-check" maxlength="31"></label>
    <label>${t("Bluetooth adresa testovací váhy", "Test scale Bluetooth address")}<input id="lab-address" placeholder="XX:XX:XX:XX:XX:XX" maxlength="17"></label></div>
    ${button("lab-yaml", t("Stáhnout testovací YAML", "Download inspection YAML"))}
    <p class="hint end">${t("V secrets.yaml připrav wifi_ssid, wifi_password, api_encryption_key a wlm_access. Po instalaci přidej uzel do HA a obnov seznam.", "Set wifi_ssid, wifi_password, api_encryption_key and wlm_access in secrets.yaml. Install it, add the node to HA and refresh devices.")}</p>
    <label>wlm_access<input type="password" id="lab-access" maxlength="64" autocomplete="off"></label>
    <p class="end"><label><input id="lab-confirm" type="checkbox">${t("Ověřil jsem adresu a souhlasím s uložením párování Bluetooth. Na váze se může ukázat Setup failed.", "I checked the address and consent to storing a Bluetooth bond. The scale may show Setup failed.")}</label></p>
    <div class="actions end">${button("lab-start", t("Spustit kontrolu", "Start check"))}${button("lab-status", t("Zjistit výsledek", "Check result"))}${button("lab-stop", t("Zrušit kontrolu", "Cancel check"))}</div>
    <p id="lab-result" class="end" role="status"></p>
    <div id="lab-entry" hidden><label>PIN<input type="password" id="lab-pin" inputmode="numeric" autocomplete="off" maxlength="6"></label>${button("lab-pin", t("Potvrdit PIN", "Submit PIN"))}</div>
    </details></section>`;
  }
  async inspect(action) {
    const form = this.shadowRoot.getElementById("lab");
    if (!form?.isConnected) return;
    if (form.dataset.busy) {
      if (form.dataset.busy === "status" && ["pin", "stop"].includes(action))
        form.dataset.next = action;
      return;
    }
    const get = (id) => form.querySelector("#lab-" + id);
    const t = this.t.bind(this);
    const request = {
      type: "withings_local_manager/setup",
      action: "inspect_" + action,
      node: get("node").value.trim(),
      address: get("address").value.trim(),
    };
    if (action !== "yaml") {
      if (!/^[a-f0-9]{64}$/.test(get("access").value))
        return get("access").focus();
      request.access = get("access").value;
      if (action === "start") {
        if (!get("confirm").checked) return get("confirm").focus();
        request.confirmed = true;
      }
      if (action === "pin") {
        if (!/^[0-9]{6}$/.test(get("pin").value)) return get("pin").focus();
        request.pin = get("pin").value;
        get("pin").value = "";
      }
    }
    clearTimeout(this.labTimer);
    form.dataset.busy = action;
    for (const id of ["node", "address", "access", "confirm"])
      get(id).disabled = true;
    let active = false;
    try {
      const state = await this.callWS(request);
      if (!form.isConnected) return;
      if (action === "yaml") return this.download(state, request.node, true);
      const messages = {
        idle: t("Kontrola neběží.", "No check in progress."),
        pairing: t(
          "Na testovací váze podrž tlačítko do „Open Withings App“ a pusť ho. Kontrola čeká nejvýše 90 sekund.",
          "Hold the test scale button until ‘Open Withings App’ and release. The check waits up to 90 seconds.",
        ),
        pin: t(
          "Zadej šestimístný PIN z displeje váhy.",
          "Enter the six-digit PIN from the scale.",
        ),
        verifying: t(
          "Čekám na stav instalace.",
          "Waiting for installation state.",
        ),
        pair_cancelled: t("Kontrola zrušena.", "Check cancelled."),
        pair_failed: t(
          "Spojení se nezdařilo. Stav instalace neznáme.",
          "Connection failed. Installation state unknown.",
        ),
        installed: t(
          "Váha hlásí dokončenou instalaci (00). Přístup k měřením nebyl ověřen.",
          "Scale reports installed (00). Reading access has not been verified.",
        ),
        factory: t(
          "Váha hlásí tovární stav (01). První aktivace vyžaduje další kroky.",
          "Scale reports factory state (01). Initial activation still needs further steps.",
        ),
        unsupported_fw: t(
          "Jiná verze firmwaru. Stav nelze ověřit.",
          "Unsupported firmware. State unverified.",
        ),
        unknown_state: t(
          "Odpověď nebo identitu váhy nelze ověřit.",
          "Could not verify the reply or scale identity.",
        ),
        association_required: t(
          "Váha žádá ověření klíčem. Stav neznáme.",
          "The scale requested authentication. State unknown.",
        ),
      };
      active = ["pairing", "pin", "verifying"].includes(state);
      get("result").textContent = messages[state];
      get("entry").hidden = state !== "pin";
      if (active)
        this.labTimer = setTimeout(() => {
          if (form.isConnected) this.inspect("status");
        }, 1500);
    } catch {
      if (form.isConnected) {
        get("result").textContent = t(
          "Ověř adresu, testovací firmware a přístup k uzlu.",
          "Check the address, inspection firmware and node access.",
        );
        get("entry").hidden = true;
      }
    } finally {
      delete form.dataset.busy;
      for (const id of ["node", "address", "access", "confirm"])
        get(id).disabled = active;
      for (const cmd of ["start", "yaml"])
        form.querySelector(`[data-cmd="lab-${cmd}"]`).disabled = active;
      if (!active) {
        get("access").value = get("pin").value = "";
        get("confirm").checked = false;
      }
      const next = form.dataset.next;
      delete form.dataset.next;
      if (active && next && form.isConnected) this.inspect(next);
    }
  }
  replacementForm(info) {
    const t = this.t.bind(this);
    const nodes = info.nodes.filter((n) => n !== info.linked);
    return `<section>
    ${this.data.second_scale ? `<p class="hint">${t("Vyměníš proxy pro obě váhy. Nech původní proxy zapnutou až do ověření obou front. Nová proxy musí přebírat adresy z HA. Klíče a párování nastav pro každou váhu zvlášť.", "This moves both scales. Keep the old proxy online until both queues have been checked. Use addresses from HA on the new proxy. Set up keys and pairing for each scale separately.")}</p>` : ""}
    <p class="hint">${t("Stáhni zálohu připojení a historii. Nech původní proxy předat čekající měření. Novou proxy přidej do ESPHome pod jiným názvem. K váze ji spáruješ zvlášť.", "Back up the connection and history. Let the original proxy deliver pending readings. Add the new proxy to ESPHome under a different name. Pair it to the scale separately.")}</p>
    ${info.local_only ? this.firstForm(info) : this.firmwareForm(info)}
    ${
      nodes.length
        ? `<div class="grid">
    <label>${t("Nová proxy", "New proxy")}<select id="replacement"><option value="">${t("Vyber proxy", "Choose proxy")}</option>${nodes.map((n) => `<option value="${esc(n)}">${esc(n)}</option>`).join("")}</select></label>
    <label>wlm_access<input type="password" id="replacement-key" maxlength="64" autocomplete="off"></label>
    <label>${t("Bluetooth adresa váhy", "Scale Bluetooth address")}<input id="verify-address" value="${esc(info.address || "")}" maxlength="17"></label></div>
    ${button("setup-preview_proxy", t("Ověřit náhradní proxy", "Check replacement"))}
    <div id="switch-preview" role="status"></div>`
        : `<p class="hint end">${t("Po přidání nové proxy obnov seznam zařízení.", "Refresh devices after adding the new proxy.")}</p>`
    }</section>`;
  }
  showReplacement(summary) {
    const t = this.t.bind(this);
    const rights = {
      none: t("Pouze čtení", "Read only"),
      screens: t("Obrazovky", "Screens"),
      profiles: t("Profily a obrazovky", "Profiles and screens"),
    };
    this.switchToken = summary.token;
    this.shadowRoot.getElementById("switch-preview").innerHTML =
      `<h3>${esc(this.discovery.linked)} → ${esc(summary.node)}</h3>
      <p>${esc(summary.address)} · ${esc(summary.identity || "")} · ${esc(summary.firmware)}</p>
      ${summary.second ? `<p>${t("Váha 2", "Scale 2")} · ${esc(summary.second.identity)} · ${summary.second.profiles} · ${rights[summary.second.writes]}</p>` : ""}
      <p>${t("Počet profilů", "Profiles")} · ${summary.profiles} · ${rights[summary.writes]} · ${summary.pair ? t("Párování povoleno", "Pairing enabled") : t("Párování vypnuto", "Pairing disabled")}</p>
      ${this.discovery.legacy_sensors ? `<p class="hint">${t("Pro starší senzory vzniknou nové entity v HA. Ruční vazby v kartách a automatizacích bude potřeba upravit.", "HA will create new entities for legacy sensors. Update manual references in cards and automations.")}</p>` : ""}
      <p class="hint">${t("Původní připojení se uloží do soukromé zálohy HA. Nepřenesená měření zůstanou na původní proxy.", "HA will save the old connection privately. Unsent readings stay on the original proxy.")}</p>
      <label><input type="checkbox" id="disconnected">${summary.second ? t("Ověřil jsem obě váhy i oprávnění a odpojil původní proxy.", "I verified both scales and permissions and disconnected the old proxy.") : t("Ověřil jsem váhu i oprávnění a původní proxy je odpojená.", "I verified the scale and permissions and disconnected the old proxy.")}</label>
      <div class="end">${button("setup-replace_proxy", t("Přepnout na novou proxy", "Switch to new proxy"), "", "primary")}</div>`;
  }
  connectionStatus(info) {
    const t = this.t.bind(this),
      readings = info.verified || [];
    return `<section class="tools">${this.fold("latest-readings", t("Poslední měření podle profilu", "Latest readings by profile"), `
    ${readings.length ? readings.map((r) => `<p class="chip">${esc(r.name)} · ${esc(new Date(r.at * 1000).toLocaleString(this.locale))}</p>`).join("") : `<p class="hint">${t("Zatím není uložené žádné vážení. Po přenosu obnov seznam.", "No readings saved yet. Refresh devices after the transfer.")}</p>`}
    <p class="hint">${t("Časy posledních uložených měření v HA mohou zahrnovat i obnovenou historii.", "Last readings saved in HA may include restored history.")}</p>`)}
    ${this.fold("card-config", "Body Composition Card", `
    <p class="hint">${t("Po instalaci karty z Marketplace vlož tento YAML do ruční karty. Profily se načtou podle oprávnění uživatele.", "After installing the card from Marketplace, paste this YAML into a manual card. Profiles follow each user’s permissions.")}</p>
    <pre>${CARD}</pre>${button("card-yaml", t("Stáhnout konfiguraci karty", "Download card configuration"))}`)}</section>`;
  }
  learnForm(info) {
    const t = this.t.bind(this);
    const choices = this.data.profiles.filter(
      (p) => !info.mapped.includes(p.id),
    );
    const l = this.learning || {};
    const profile = this.data.profiles.find((p) => p.id === l.target);
    const messages = {
      waiting: t(
        "Teď se zvaž jen jednou. Ověř iniciály na váze. Čekám nejvýše 5 minut.",
        "Weigh once now. Check the initials on the scale. Waiting for up to 5 minutes.",
      ),
      saved: t(
        "První vážení bylo uloženo. Další měření se přiřadí automaticky.",
        "First reading saved. Future readings will be matched automatically.",
      ),
      expired: t(
        "Čas vypršel. Spusť nové měření.",
        "Time expired. Start a new check.",
      ),
      stopped: t(
        "Čekání skončilo bez přiřazení.",
        "Stopped without assigning a profile.",
      ),
      multiple: t(
        "Přišlo více měření. Zkus to znovu jen s jednou osobou.",
        "Multiple readings received. Retry with only one person.",
      ),
      guest: t(
        "Váha označila osobu jako hosta. Vyber na váze správný profil a opakuj test.",
        "Guest reading received. Select the correct profile on the scale and retry.",
      ),
      known: t(
        "Tento profil váhy už je přiřazený.",
        "This scale profile is already assigned.",
      ),
    };
    return `<section><h2>${t("Přiřazení prvního vážení", "Match a first weigh-in")}</h2>
    <p class="hint">${t("Nejdřív spáruj nový ESP32 v záložce Váha. Vyber místní profil pro osobu, kterou váha už pozná. Volba pouze hmotnosti uloží jen hmotnost a čas. Ostatní profily uloží i dostupné složení těla. Nastavení váhy se nemění.", "First pair the new ESP32 on the Scale tab. Choose a local profile for someone the scale already recognizes. Weight-only profiles save just weight and time. Other profiles also save available composition data. Scale settings stay unchanged.")}</p>
    <p role="status">${messages[l.state] || ""}</p>
    ${
      l.token
        ? `<p class="end"><b>${esc(profile?.name || "")} · ${esc(profile?.initials || "")}</b></p>
      ${
        l.state === "review"
          ? `<p>${this.weight(l.kg)} kg · ${esc(new Date(l.at * 1000).toLocaleString(this.locale))}</p>
      <label><input id="learn-confirm" type="checkbox">${t("Iniciály na váze, čas a hmotnost patří této osobě.", "The initials on the scale, time and weight match this person.")}</label>`
          : ""
      }
      <div class="actions end">${l.state === "review" ? button("learn-confirm", t("Potvrdit přiřazení", "Confirm match"), "", "primary") : button("learn-read", t("Zkontrolovat přenos", "Check transfer"))}${button("learn-stop", t("Zrušit", "Cancel"))}</div>`
        : `<div class="actions end">${choices.length ? `<label>${t("Profil", "Profile")}<select id="learn-person">${choices.map((p) => `<option value="${p.id}">${esc(p.name)} · ${esc(p.initials)}</option>`).join("")}</select></label>${button("learn-start", t("Čekat na vážení", "Wait for reading"), "", "primary")}` : ""}
      ${this.data.profiles.length < 8 ? button("add", t("Přidat profil", "Add profile")) : ""}</div>`
    }
    </section>`;
  }
  async learn(action) {
    if (
      this.busy ||
      this.tab !== "setup" ||
      !this.discovery?.local_only ||
      this.editor
    )
      return;
    clearTimeout(this.learnTimer);
    const l = this.learning || {};
    const target =
      action === "start"
        ? this.shadowRoot.getElementById("learn-person").value
        : l.target;
    const check = this.shadowRoot.getElementById("learn-confirm");
    if (action === "confirm" && !check.checked) return check.focus();
    this.busy = true;
    try {
      const result = await this.callWS({
        type: "withings_local_manager/setup",
        action: "learn_" + action,
        revision: this.data.revision,
        target,
        ...(action === "start" ? {} : { token: l.token }),
        confirmed: action === "confirm",
      });
      this.learning = ["waiting", "review"].includes(result.state)
        ? { ...result, target, token: result.token || l.token }
        : result;
      if (result.state === "saved")
        this.discovery = await this.callWS({
          type: "withings_local_manager/setup",
          action: "scan",
        });
      if (result.state === "waiting" && this.isConnected)
        this.learnTimer = setTimeout(() => this.learn("read"), 3000);
      if (result.state !== l.state || result.state !== "waiting") this.render();
    } catch (e) {
      if (e.code === "stale") {
        this.learning = null;
        this.render();
      }
      this.error(e.code);
    } finally {
      this.busy = false;
    }
  }
  radioNode() {
    return this.discovery.linked || this.shadowRoot.querySelector("#start-proxy,#setup-node")?.value;
  }
  resetRadio() {
    const root = this.shadowRoot;
    this.stopSearch();
    for (const check of root.querySelectorAll("#setup-confirm,#start-confirm"))
      check.checked = false;
    if (this.selectedScale?.node) {
      this.selectedScale = null;
      for (const field of root.querySelectorAll("#start-address,#start-identity,#ble-address,#scale-identity"))
        field.value = "";
    }
    if (this.discovery?.nearby?.some(d => d.node)) {
      this.discovery.nearby = [];
      root.getElementById("nearby")?.replaceChildren();
    }
  }
  stopSearch() {
    clearTimeout(this.findTimer);
    this.scanRun++;
    for (const b of this.shadowRoot.querySelectorAll('[data-cmd="discover"],[data-cmd="radio-scan"]'))
      b.disabled = false;
    this.shadowRoot.getElementById("scan-status")?.replaceChildren();
  }
  candidateAge(d) {
    if (d.age == null) return null;
    return (
      d.age +
      Math.floor(
        (performance.now() - (this.nearbyAt ?? performance.now())) / 1000,
      )
    );
  }
  nearbyList(info) {
    const t = this.t.bind(this);
    if (!info.nearby && (info.nodes?.length || info.linked))
        return `<p>${t("Bluetooth v HA není dostupné. Vyhledání přes proxy funguje samostatně.", "HA Bluetooth is unavailable. Direct discovery via the proxy works independently.")}</p>`;
    if (!info.nearby)
      return `<p>${t("Bluetooth v HA není dostupné. Adresy můžeš zadat ručně.", "HA Bluetooth is unavailable. You can enter addresses manually.")}</p>`;
    if (!info.nearby.length)
      return `<p>${t("HA zatím váhu nezachytil. Probuď ji běžným vážením.", "No scale detected yet. Wake it with a normal weigh-in.")}</p>`;
    return info.nearby
      .map((d) => {
        const age = this.candidateAge(d);
        const stale = age == null || age > 120;
        const linked = info.linked && info.address?.toUpperCase() === d.address;
        const mismatch =
          (linked &&
            d.identity &&
            info.identity &&
            info.identity !== d.identity) ||
          (!linked &&
            info.linked &&
            d.identity &&
            info.identity === d.identity);
        const selected =
          this.selectedScale?.address === d.address &&
          (this.selectedScale?.identity === d.identity ||
            this.roster?.format === LOCAL_MAP);
        const note =
          d.conflict || mismatch
            ? t(
                "Neshoda identifikátorů. Zkontroluj obě adresy.",
                "Conflicting identities. Check both addresses.",
              )
            : !d.identity
              ? t(
                  "Párovací vysílání bez interní adresy. Počkej na běžné vážení.",
                  "Pairing advertisement without an internal address. Wait for a normal weigh-in.",
                )
              : stale
                ? t(
                    "Staré vysílání. Znovu probuď váhu.",
                    "Old advertisement. Wake the scale again.",
                  )
                : linked
                  ? t("Adresa propojené váhy", "Linked scale address")
                  : "";
        return `<div class="row candidate"><div><strong>Withings · ${esc(d.identity?.slice(-5) || "BLE")}</strong> <small>${esc(d.rssi)} dBm${age == null ? "" : " · " + esc(age) + " s"}</small>
        <details><summary>${t("Technické údaje", "Technical details")}</summary>
        <p>BLE <code>${esc(d.address)}</code></p><p>ID <code>${esc(d.identity || "—")}</code></p>
        </details>
        ${note ? `<small>${note}</small>` : ""}</div>
        ${info.can_add_second && !info.pending && d.node && !note && age < 65 && this.selectScale
          ? button("add-second", t("Přidat druhou váhu", "Add second scale"), d.address, "primary")
          : info.linked || note ? "" : button("use-scale", selected ? t("Vybráno", "Selected") : t("Použít tuto váhu", "Use this scale"), d.address, selected ? "" : "primary")}</div>`;
      })
      .join("");
  }
  async addSecond(address) {
    const info = this.discovery;
    const d = info?.nearby?.find(item => item.address === address);
    if (!info?.can_add_second || !d?.identity || d.conflict || !d.node ||
        d.node !== info.linked || this.scale || !this.selectScale) return;
    if (this.candidateAge(d) >= 65) return this.error("stale");
    this.stopSearch();
    const t = this.t.bind(this);
    const dialog = document.createElement("dialog");
    dialog.className = "key-dialog";
    dialog.setAttribute("aria-labelledby", "second-title");
    dialog.innerHTML = `<h2 id="second-title">${t("Přidat druhou váhu?", "Add second scale?")}</h2>
      <div class="target"><small>${esc(d.node)}</small><b>Withings · ${esc(d.identity)}</b></div>
      <p>${t("Druhá váha bude mít vlastní klíč, místní profily a historii. Propojení znovu načte správce. Nastavení první váhy zůstane beze změny.",
        "The second scale will have its own key, local profiles and history. Linking reloads Manager and keeps the first scale’s settings.")}</p>
      <div class="actions"><button type="button" class="cancel" autofocus>${t("Zrušit", "Cancel")}</button>
      <button type="button" class="primary">${t("Přidat váhu", "Add scale")}</button></div>`;
    this.shadowRoot.append(dialog);
    const accepted = await new Promise(resolve => {
      dialog.onclose = () => { dialog.remove(); resolve(dialog.returnValue === "add"); };
      dialog.querySelector(".cancel").onclick = () => dialog.close();
      dialog.querySelector(".primary").onclick = () => dialog.close("add");
      dialog.showModal();
    });
    if (!accepted || !this.isConnected || this.busy) return;
    this.busy = true;
    try {
      const identity = await this.callWS({
        type: "withings_local_manager/setup", action: "add_second", confirmed: true,
        node: d.node, address: d.address, identity: d.identity, revision: this.data.revision,
      });
      if (identity === d.identity && this.isConnected) this.selectScale(identity, true);
    } catch (e) {
      this.error(e.code);
    } finally {
      this.busy = false;
    }
  }
  secondSettings(info) {
    const t = this.t.bind(this);
    if (info.pending) return `<p class="hint">${t("Počkej na dokončení zápisu.", "Wait for the write to finish.")}</p>`;
    const manage = info.local_only ? this.fold("manage-settings", t("Správa profilů a obrazovek", "Manage profiles and screens"), `
      <p class="hint">${t("Načti úplnou zálohu připojení této váhy. Starší záloha bez adres vyžaduje přiřazení všech osob se stejnými iniciálami. Bez zálohy použij převzetí správy v Profilech, pokud ho proxy umožňuje.", "Load the full connection backup for this scale. Older backups without addresses require all users to be assigned with matching initials. Without a backup, use takeover in Profiles if the proxy supports it.")}</p>
      <input hidden type="file" id="roster-file" accept=".json">
      ${button("setup-import", t("Vybrat zálohu", "Choose backup"))}
      ${this.roster ? button("confirm-manage", t("Zkontrolovat profily", "Review profiles"), "", "primary") : ""}`) : "";
    return manage + this.fold("unlink-settings", t("Odebrat druhou váhu", "Unlink second scale"), `
      <p class="hint">${t("Odebrání zastaví přenosy druhé váhy. První váha zůstane připojená.", "Unlinking stops transfers for the second scale. The first stays connected.")}</p>
      ${button("confirm-unlink", t("Odebrat druhou váhu", "Unlink second scale"))}`);
  }
  async confirmSecond(manage) {
    const info = this.discovery, t = this.t.bind(this);
    if (this.busy || !this.scale || this.scale !== info?.identity || info.pending) return;
    const doc = manage ? this.roster : null;
    if (manage && (!doc || doc.format === LOCAL_MAP)) return this.error("roster");
    const title = manage ? t("Povolit správu druhé váhy?", "Enable management of scale 2?") : t("Odebrat druhou váhu?", "Unlink second scale?");
    const dialog = document.createElement("dialog");
    dialog.className = "key-dialog";
    dialog.setAttribute("aria-labelledby", "second-change");
    dialog.innerHTML = `<h2 id="second-change">${title}</h2>
      <div class="target"><small>${esc(info.linked)}</small><b>${esc(info.model?.name || "Withings")} · ${esc(info.identity)}</b></div>
      ${manage ? `<p>${doc.base.profiles.map(p => esc(p.initials)).join(" · ")}</p>
        <p>${t("Potvrď, že záloha obsahuje všechny aktuální profily této váhy. Nahradí návrh v HA a původní návrh se zálohuje. Do váhy se teď nic neodešle. Při další změně se může přepsat celý seznam.", "Confirm this backup contains all current profiles of this scale. It replaces the draft in HA after a backup. Nothing is sent now. Later edits can replace the whole list.")}</p>` :
        `<p>${t("Historie, profily a zálohy zůstanou v HA pro opětovné připojení. Klíč a párování na ESP32 zůstanou uložené. Váha se neresetuje.", "History, profiles and backups stay in HA for relinking. The key and pairing stay on the ESP32. The scale will not be reset.")}</p>`}
      <div class="actions"><button type="button" class="cancel" autofocus>${t("Zrušit", "Cancel")}</button>
      <button type="button" class="primary">${manage ? t("Potvrdit úplnou zálohu", "Confirm full backup") : t("Odebrat váhu", "Unlink scale")}</button></div>`;
    this.shadowRoot.append(dialog);
    const accepted = await new Promise(resolve => {
      dialog.onclose = () => { dialog.remove(); resolve(dialog.returnValue === "ok"); };
      dialog.querySelector(".cancel").onclick = () => dialog.close();
      dialog.querySelector(".primary").onclick = () => dialog.close("ok");
      dialog.showModal();
    });
    if (!accepted || !this.isConnected || this.busy) return;
    this.busy = true;
    try {
      await this.callWS({type:"withings_local_manager/setup", action:manage ? "manage_second" : "unlink_second",
        address:info.address, identity:info.identity, confirmed:true, revision:this.data.revision,
        ...(manage ? {document:doc} : {})});
      this.selectScale(manage ? this.scale : null, true);
    } catch (e) { this.error(e.code); }
    finally { this.busy = false; }
  }
  chooseScale(address) {
    const info = this.discovery;
    const d = info?.nearby?.find((item) => item.address === address);
    if (!d?.identity || d.conflict || info.linked || d.age == null) return;
    if (d.node && d.node !== this.radioNode()) return;
    if (this.candidateAge(d) > 120) {
      this.shadowRoot.getElementById("nearby").innerHTML =
        this.nearbyList(info);
      return;
    }
    if (
      this.roster?.format === LOCAL_MAP &&
      (this.roster.address?.toUpperCase() !== d.address ||
        (this.roster.identity &&
          this.roster.identity.toUpperCase() !== d.identity))
    )
      return this.error("wrong_scale");
    const identity =
      this.roster?.format === LOCAL_MAP
        ? this.roster.identity || ""
        : d.identity;
    this.stopSearch();
    this.selectedScale = { address: d.address, identity, node: d.node };
    for (const [a, i] of [
      ["start-address", "start-identity"],
      ["ble-address", "scale-identity"],
    ]) {
      const field = this.shadowRoot.getElementById(a);
      if (!field) continue;
      field.value = d.address;
      this.shadowRoot.getElementById(i).value = identity;
    }
    for (const el of this.shadowRoot.querySelectorAll(
      "#setup-confirm,#start-confirm",
    ))
      el.checked = false;
    this.shadowRoot.getElementById("nearby").innerHTML = this.nearbyList(info);
    this.shadowRoot.getElementById("error").hidden = true;
  }
  async findScales(radio = false) {
    const box = this.shadowRoot.getElementById("nearby");
    const btn = this.shadowRoot.querySelector(radio ? '[data-cmd="radio-scan"]' : '[data-cmd="discover"]');
    if (!box || !btn || btn.disabled) return;
    const node = radio && this.radioNode();
    const access = this.shadowRoot.querySelector("#start-access,#setup-access");
    if (radio && !node) return this.shadowRoot.querySelector("#start-proxy,#setup-node")?.focus();
    if (radio && !this.discovery.linked && !/^[a-f0-9]{64}$/.test(access?.value || ""))
      return this.error("proxy");
    this.resetRadio();
    const run = this.scanRun;
    const active = () => box.isConnected && this.scanRun === run && (!radio || node === this.radioNode());
    const status = this.shadowRoot.getElementById("scan-status");
    const source = radio ? node : "HA";
    this.shadowRoot.getElementById("error").hidden = true;
    box.replaceChildren();
    const until = Date.now() + 60000;
    btn.disabled = true;
    status.textContent = source + " · " + this.t("Hledám… Teď se zvaž.", "Listening… Weigh yourself now.");
    const tick = async (start = false) => {
      if (!active()) return;
      try {
        const items = await this.callWS({
          type: "withings_local_manager/setup",
          action: radio ? "discover_proxy" : "discover",
          ...(radio ? { node, start } : {}),
          ...(radio && !this.discovery.linked ? { access: access.value } : {}),
        });
        if (!active()) return;
        this.discovery.nearby = items;
        this.nearbyAt = performance.now();
        box.innerHTML = radio && !items.length ? "" : this.nearbyList(this.discovery);
        if (
          items &&
          Date.now() < until &&
          (radio || !items.some(
            (d) =>
              d.identity &&
              !d.conflict &&
              d.age != null &&
              d.age <= 10 &&
              (!this.discovery.linked || this.discovery.address === d.address),
          ))
        ) {
          this.findTimer = setTimeout(tick, 4000);
          return;
        }
        status.textContent = source + " · " + (items?.length
          ? this.t("Hledání dokončeno", "Scan complete")
          : this.t("Bez výsledků. Zkus vážení blíž k přijímači.", "No results. Try weighing closer to the receiver."));
      } catch (e) {
        if (!active()) return;
        status.textContent = "";
        this.error(e.code);
      }
      btn.disabled = false;
    };
    await tick(true);
  }
  wizard(info) {
    const t = this.t.bind(this),
      scale = info.scale,
      unknown = t("Neověřeno", "Unverified");
    const bond = {
      saved: t("Uloženo v ESP32", "Saved on ESP32"),
      missing: t("V ESP32 nenalezeno", "Missing on ESP32"),
    };
    const install = {
      installed: t("Dokončena · 00", "Installed · 00"),
      factory: t("Tovární stav · 01", "Factory state · 01"),
    };
    const pairing = {
      pin: t("Čeká na PIN", "Waiting for PIN"),
      pairing: t("Párování", "Pairing"),
      verifying: t("Ověřování", "Verifying"),
      pair_failed: t("Poslední párování selhalo", "Last pairing failed"),
      pair_cancelled: t("Párování zrušeno", "Pairing cancelled"),
      paired: t("Párování potvrzeno", "Pairing confirmed"),
    };
    const notes = [];
    if (
      info.address &&
      info.nearby?.some(
        (d) =>
          d.age != null &&
          d.age <= 120 &&
          ((d.address === info.address &&
            (d.conflict ||
              (d.identity && info.identity && d.identity !== info.identity))) ||
            (d.address !== info.address &&
              d.identity &&
              info.identity === d.identity)),
      )
    )
      notes.push(
        t(
          "Zachycené adresy nesouhlasí s proxy. Ověř v YAML mac_address a device_address.",
          "The observed addresses differ from the proxy. Check mac_address and device_address in YAML.",
        ),
      );
    if (info.compatibility !== "compatible")
      notes.push(
        t(
          "Zkontroluj napájení proxy a její připojení k ESPHome v HA.",
          "Check proxy power and its ESPHome connection in HA.",
        ),
      );
    else if (!scale || scale.error)
      notes.push(
        scale?.error
          ? t(
              "Stav váhy se nepodařilo načíst. Obnov seznam zařízení.",
              "Scale status unavailable. Refresh devices.",
            )
          : t(
              "Údaje o instalaci a párování vyžadují firmware s podporou kontroly váhy. Přenos lze ověřit i se starší proxy.",
              "Installation and pairing details require firmware with support for scale checks. You can still check a reading with an older proxy.",
            ),
      );
    else if (scale.installation === "factory")
      notes.push(
        t(
          "Váha hlásí tovární stav. Nejprve dokonči instalaci u výrobce.",
          "The scale reports factory state. Finish manufacturer setup first.",
        ),
      );
    else if (scale.bond === "missing")
      notes.push(
        t(
          "Na kartě Váha zkontroluj asociační klíč a potom otevři Párování Bluetooth.",
          "On the Scale tab, check the association key and then open Bluetooth pairing.",
        ),
      );
    else if (!scale.firmware)
      notes.push(
        t(
          "Verze váhy se načte při dalším spojení. Potom obnov seznam zařízení.",
          "Refresh devices after the next connection to see the scale firmware.",
        ),
      );
    else if (scale.firmware !== (info.model || DEFAULT_MODEL).tested_firmware)
      notes.push(
        t(
          `Testováno s firmwarem váhy ${esc((info.model || DEFAULT_MODEL).tested_firmware)}. Tato verze zatím nebyla ověřena.`,
          `Tested with scale firmware ${esc((info.model || DEFAULT_MODEL).tested_firmware)}. This version has not been verified.`,
        ),
      );
    const data = [
      [
        t("Model v konfiguraci", "Configured scale model"),
        info.compatibility === "compatible" ? [(info.model || DEFAULT_MODEL).name, (info.model || DEFAULT_MODEL).code].join(" · ") : unknown,
      ],
      [t("Firmware váhy", "Scale firmware"), scale?.firmware || unknown],
      [
        t("Stav instalace", "Installation state"),
        install[scale?.installation] || unknown,
      ],
      [t("Párování BLE", "BLE pairing"), bond[scale?.bond] || unknown],
      [t("Bluetooth adresa", "Bluetooth address"), info.address || "—"],
      [t("Interní adresa", "Internal address"), info.identity || "—"],
    ];
    if (pairing[scale?.pair]) notes.push(pairing[scale.pair]);
    return `<section class="health"><h2>${t("Ověření přenosu", "Reading check")}</h2>
      ${notes.map((n) => `<p class="hint warn">${n}</p>`).join("")}
      <div id="reading-check" role="status">${this.checkView(info)}</div>
      ${this.fold("scale-info", t("Údaje o váze a Bluetooth", "Scale and Bluetooth details"),
        `<dl>${data.map(([label, value]) => `<div><dt>${label}</dt><dd>${esc(value)}</dd></div>`).join("")}</dl>`)}
      </section>`;
  }
  checkView(info) {
    const t = this.t.bind(this),
      check = this.readingCheck;
    if (!info.readers && !info.mapped?.length && info.local_only)
      return `<p>${t("Nejprve přiřaď první vážení k profilu.", "Assign a first reading to a profile first.")}</p>`;
    const state = check?.state;
    const active = ["waiting", "guest", "starting"].includes(state);
    const messages = {
      starting: t("Připravuji kontrolu…", "Preparing the check…"),
      waiting: t(
        "Teď se jednou zvaž. HA čeká až 5 minut na nové měření známé osoby.",
        "Weigh once now. HA will wait up to 5 minutes for a new reading from a known person.",
      ),
      expired: t(
        "Nové měření nedorazilo. Na kartě Váha zkontroluj poslední spojení a frontu.",
        "No new reading arrived. Check the last connection and queue on the Scale tab.",
      ),
      guest: t(
        "Vážení hosta. Zkontroluj iniciály na váze, čekám na známý profil.",
        "Guest reading. Check the initials on the scale. Still waiting for a known profile.",
      ),
      received: t("Nové měření uloženo v HA", "New reading saved in HA"),
      error: t(
        "Kontrola není dostupná. Ověř spojení a přiřazení profilů.",
        "Check unavailable. Verify connectivity and profile mappings.",
      ),
    };
    const problems = {
      proxy: t(
        "Čekám na připojení proxy.",
        "Waiting for the proxy connection.",
      ),
      roster: t("Zkontroluj přiřazení profilů.", "Check profile mappings."),
      storage: t(
        "HA zatím nepotvrdil uložení měření.",
        "HA has not confirmed storage yet.",
      ),
      ack: t(
        "Čekám na potvrzení přenosu.",
        "Waiting for the transfer acknowledgement.",
      ),
      incompatible: t(
        "Ověř verzi a adresy v proxy.",
        "Check the version and addresses in the proxy.",
      ),
      disabled: t(
        "Zapni ukládání historie v ESPHome.",
        "Enable history on ESPHome.",
      ),
    };
    const hint =
      problems[check?.problem] ||
      messages[state] ||
      t(
        "Spusť kontrolu před vážením. Starší měření a obnovená historie se nezapočítají.",
        "Start before weighing. Older readings and restored history do not count.",
      );
    return `<p class="hint">${hint}</p>${(check?.readings || []).map((r) => `<p class="chip">${esc(r.name)} · ${esc(new Date(r.at * 1000).toLocaleString(this.locale))}</p>`).join("")}
      <div class="actions">${active ? button("verify-stop", t("Ukončit kontrolu", "Stop check")) : button("verify-start", t("Ověřit nové vážení", "Check new reading"), "", "primary")}</div>`;
  }
  async verifyReading(action) {
    clearTimeout(this.checkTimer);
    const box = this.shadowRoot.getElementById("reading-check");
    if (!box) return;
    const run = ++this.checkRun;
    const draw = () => {
      box.innerHTML = this.checkView(this.discovery);
    };
    if (action === "stop") {
      this.readingCheck = null;
      return draw();
    }
    if (action === "start") {
      this.readingCheck = { state: "starting" };
      draw();
    }
    const token = this.readingCheck?.token;
    try {
      const reply = await this.callWS({
        type: "withings_local_manager/setup",
        action: "verify_" + action,
        ...(token ? { token } : {}),
      });
      if (!box.isConnected || run !== this.checkRun) return;
      this.readingCheck = { token, ...reply };
      if (["waiting", "guest"].includes(reply.state))
        this.checkTimer = setTimeout(() => {
          if (box.isConnected) this.verifyReading("read");
        }, 4000);
    } catch (e) {
      if (!box.isConnected || run !== this.checkRun) return;
      this.readingCheck = { state: "error" };
    }
    draw();
  }
  guide(step, hint, action = "") {
    const t = this.t.bind(this);
    const titles = [t("Připoj ESP32", "Connect ESP32"), t("Vyhledej váhu", "Find your scale"),
      t("Zadej asociační klíč", "Enter the association key"), t("Ověř párování Bluetooth", "Check Bluetooth pairing"),
      t("Postupně se zvažte", "Weigh in one at a time")];
    return `<section class="guide"><small>${t("První nastavení", "First setup")} · ${step} / 5</small>
      <div class="steps" aria-hidden="true">${titles.map((_, i) => `<span class="${i < step ? "done" : ""}"></span>`).join("")}</div>
      <h2>${titles[step - 1]}</h2><p class="hint">${hint}</p>${action}</section>`;
  }
  get firstReader() {
    const d = this.data.detection;
    return d?.local_only && !d.mapped && !d.linked.length && !d.pending.length;
  }
  get readyToWeigh() {
    const dev = this.device;
    return ["stored", "firmware"].includes(dev?.key_source) &&
      dev.scale?.installation !== "factory" && (dev.pair === "paired" ||
        (dev.pair === "idle" && dev.scale?.bond === "saved"));
  }
  weighStep(onDevice) {
    const t = this.t.bind(this), d = this.data.detection;
    if (d.checked && !d.enabled)
      return this.guide(5, t("Proxy nepodporuje automatickou detekci. Přiřaď uživatele ručně v nastavení připojení.", "This proxy lacks automatic detection. Use manual assignment in connection settings."),
        button("setup", t("Ruční přiřazení", "Manual assignment")));
    const hint = !d.routed || !d.enabled
      ? t("Čekám na potvrzení detekce z proxy. Před vážením otevři Profily a počkej na výzvu.", "Waiting for the proxy to confirm detection. Open Profiles and wait for the prompt before weighing.")
      : t("Zvaž se u proxy a zkontroluj své iniciály na váze. V Profilech potvrď, kdo se vážil. Pak pokračujte další osobou. Host se nenabídne.", "Weigh near the proxy and check your initials on the scale. Confirm the person in Profiles, then repeat for each member. Guests are skipped.");
    return this.guide(5, hint, onDevice ? button("guide-profiles", t("Otevřít profily", "Open profiles"), "", "primary")
      : button("guide-profiles", t("Zkontrolovat měření", "Check for readings")));
  }
  deviceGuide(dev) {
    const t = this.t.bind(this);
    if (dev.scale?.installation === "factory")
      return dev.provision
        ? this.guide(3, t("Tovární váha. Vygeneruj nový klíč a ulož ho do ESP32 (zálohuje se v HA), pak ho zapiš do váhy tlačítkem u párování.", "Factory scale. Generate a new key and save it to ESP32 (HA keeps a backup), then write it to the scale from the pairing section."))
        : `<section>${t("Váha je v továrním stavu. Nejdřív ji aktivuj u výrobce.", "Factory state detected. Activate the scale with the manufacturer first.")}</section>`;
    if (!["stored", "firmware"].includes(dev.key_source))
      return this.guide(3, dev.key_backup
        ? t("HA má zálohu klíče. Obnov ho do ESP32 v sekci Asociační klíč.", "HA holds a backup of the key. Restore it to ESP32 in the Association key section.")
        : t("Použij stávající klíč aktivované váhy. Uloží se do ESP32.", "Use the existing key of an activated scale. It will be stored on ESP32."));
    if (this.readyToWeigh) return this.weighStep(true);
    return this.guide(4, !dev.can_pair
      ? t("Povol párování ve firmwaru proxy a znovu ověř spojení.", "Enable pairing in the proxy firmware and check the connection again.")
      : dev.scale?.bond === "missing" || dev.pair !== "idle"
        ? t("Na váze otevři režim párování, v HA zvol Spárovat váhu a zadej PIN z displeje. Váhu neresetuj.", "Open pairing mode on the scale, choose Pair scale in HA and enter the displayed PIN. Do not reset the scale.")
        : t("Stav párování není známý. Ověř spojení. Pokud tato proxy ještě není spárovaná, otevři párování Bluetooth.", "Pairing status is unknown. Check the connection. Open Bluetooth pairing if this proxy is not paired yet."));
  }
  setupPage() {
    const t = this.t.bind(this);
    let info = this.discovery;
    const scan = button(
      "setup",
      t("Načíst dostupná zařízení", "Refresh devices"),
    );
    const heading = this.data.linked
      ? `<div class="row"><h2>${t("Nastavení připojení", "Connection settings")}</h2>${button("back-scale", t("← Zpět na váhu", "← Back to scale"))}</div>`
      : "";
    if (!info) return heading + `<section>${scan}</section>`;
    const choices = info.nodes
      .map((node) => `<option value="${esc(node)}">${esc(node)}</option>`)
      .join("");
    const first = !this.roster || this.roster.format === LOCAL_MAP;
    const radio = info.linked || choices;
    const guided = !this.data.linked && !this.roster && !this.data.profiles.length;
    const search = `<section>${info.linked || guided ? "" : `<div class="row"><h2>${t("Vyhledání váhy", "Scale discovery")}</h2>${scan}</div>`}
    ${!info.linked && choices ? `<div class="grid">
      <label>ESPHome<select id="${first ? "start-proxy" : "setup-node"}">${info.nodes.length === 1 ? "" : `<option value="">${t("Vyber proxy", "Choose proxy")}</option>`}${choices}</select></label>
      <label>${t("Kód správce", "Manager access code")} · wlm_access<input type="password" id="${first ? "start-access" : "setup-access"}" maxlength="64" autocomplete="off"></label>
    </div>` : ""}
    <p class="hint">${info.linked ? t("Hledání nemění připojenou váhu.", "Scanning leaves the linked scale unchanged.") : radio
      ? t("Zadej kód správce, spusť hledání a zvaž se do minuty. Vyber svou váhu. Obě adresy se doplní automaticky.", "Enter the manager access code, start searching and weigh yourself within a minute. Select your scale to fill both addresses.")
      : t("Připoj ESP32 s komponentou Withings a obnov seznam, nebo zkus vyhledání přes Bluetooth v HA.", "Connect an ESP32 with the Withings component and refresh, or try HA Bluetooth.")}</p>
    <div class="row">${radio ? button("radio-scan", t("Hledat přes proxy", "Find via proxy"), "", "primary") : ""}
    ${button("discover", t("Hledat přes Bluetooth v HA", "Find via HA Bluetooth"))}</div>
    <p class="hint" id="scan-status" role="status"></p>
    <div id="nearby" aria-live="polite">${this.nearbyList(info)}</div>
    ${info.linked ? "" : this.addressFields(this.selectedScale || info, first)}
    ${guided && choices ? this.startConfirmation(true) : ""}</section>`;
    if (this.data.linked) {
      const local = info.local_only;
      const backup = local
        ? t("Záloha přiřazení obsahuje osobní údaje. Změny návrhů po potvrzení neovlivní přiřazené profily ani nastavení váhy.", "Mapping backups contain personal data. Later draft edits leave confirmed mappings and scale settings unchanged.")
        : t("Záloha obsahuje profily, obrazovky a ID pro obnovu historie. Klíče ani měření neobsahuje. Soubor s osobními údaji není šifrovaný.", "The backup includes profiles, screens and IDs for restoring history. Keys and measurements are excluded. This file contains unencrypted personal data.");
      const download = local
        ? (info.mapped.length ? button("setup-export", t("Stáhnout zálohu přiřazení", "Download mapping backup")) : "")
        : info.pending ? t("Počkej na potvrzení všech změn.", "Wait for all changes to be confirmed.") : button("setup-export", t("Stáhnout zálohu připojení", "Download connection backup")) +
          (info.first_backup ? button("setup-export_first", t("První potvrzená záloha", "First confirmed backup")) : "");
      return heading + `<section>
        <div class="row"><h2>${local ? t("Místní profily", "Local profiles") : t("Propojeno", "Linked")} · ${esc(info.linked)}</h2>${scan}</div>
        ${this.versionNotice(info)}
        ${this.fold("backup-settings", local ? t("Záloha přiřazení", "Mapping backup") : t("Záloha připojení", "Connection backup"), `<p class="hint">${backup}</p>${download}`)}
      </section>` +
        (local && this.data.detection?.enabled
          ? `<section><p>${t("Nové uživatele najdeš po vážení v Profilech.", "Review new users in Profiles after weighing.")}</p>
             ${button("guide-profiles", t("Otevřít profily", "Open profiles"))}
             ${this.fold("manual-enrollment", t("Ruční přiřazení", "Manual assignment"), this.learnForm(info))}</section>`
          : local ? this.learnForm(info) : "") +
        this.wizard(info) + this.connectionStatus(info) +
        `<section class="tools">${this.fold("find-settings", info.can_add_second && !info.pending
            ? t("Vyhledat a přidat druhou váhu", "Find and add a second scale")
            : t("Vyhledání váhy", "Scale discovery"), search)}
        ${this.scale ? this.secondSettings(info) : (info.pending && !local) ? "" : this.fold("replace-settings", t("Výměna proxy", "Replace proxy"), this.replacementForm(info))}</section>` +
        (this.scale || local || info.pending ? "" : this.inspectionForm());
    }
    if (this.selectedScale && this.roster?.format !== LOCAL_MAP)
      info = { ...info, ...this.selectedScale };
    const names = this.roster?.base.profiles
      .map((p) => esc(p.initials))
      .join(" · ");
    const initial = guided && choices
      ? this.guide(2, t("Vyber ESP32 s komponentou Withings Local. Po vyhledání potvrď správnou váhu.", "Choose an ESP32 with Withings Local. Confirm the correct scale after discovery."), scan) +
        search +
        this.fold("guide-yaml", t("Připravit jinou proxy", "Prepare another proxy"), this.firstForm(info, true))
      : guided
        ? this.guide(1, t("Zatím nevidím žádnou kompatibilní proxy. Připrav ESP32 níže, přidej ho do HA a obnov seznam.", "No compatible proxy found yet. Prepare your ESP32 below, add it to HA and refresh devices."), scan) +
          this.firstForm(info, true) + this.fold("guide-search", t("Ruční výběr váhy", "Manual scale selection"), search)
        : search +
      (!this.roster || this.roster.format === LOCAL_MAP
        ? this.firstForm(info)
        : "");
    const advanced = `<section><h2>${t("Obnova ze zálohy", "Restore from backup")}</h2>
      <p class="hint">${t("Použij ověřenou zálohu připojení nebo původní bootstrap JSON z této váhy. Běžná záloha návrhů neobsahuje ID zařízení. Stávající návrhy se zachovají.", "Use a trusted connection backup or original bootstrap JSON from this scale. Ordinary draft backups lack device IDs. Existing drafts will be preserved.")}</p>
      <input hidden type="file" id="roster-file" accept=".json">
      ${button("setup-import", t("Načíst soubor", "Choose file"))} ${names ? `<span class="chip">${names}</span>` : ""}</section>
      ${
        names && this.roster.format !== LOCAL_MAP
          ? `<section><h2>2 · ${t("Proxy s komponentou Withings", "Withings-enabled proxy")}</h2>
      ${this.firmwareForm(info)}
      ${
        choices
          ? `
      <p class="hint">${t("Použij zabezpečené připojení k HA. Zadej přístupový kód správce z ESPHome, nikoli PIN váhy. Ověření a propojení do váhy nic nezapíšou.", "Use a secure HA connection. Enter the ESPHome manager access code. Keep the scale PIN separate. Linking does not write to the scale.")}</p>
      <label><input type="checkbox" id="setup-confirm">${t("Ověřil jsem, že proxy a záloha patří stejné váze.", "I verified the proxy and backup belong to the same scale.")}</label>
      <div class="end">${button("setup-connect", t("Ověřit a propojit", "Verify and link"), "", "primary")}</div>`
          : `<p class="hint">${t("Přidej proxy s wlm_control do ESPHome v HA a obnov seznam zařízení.", "Add the proxy with wlm_control to ESPHome in HA, then refresh devices.")}</p>`
      }</section>`
          : ""
      }` +
      this.inspectionForm();
    return initial + (guided ? this.fold("guide-advanced", t("Obnova a diagnostika", "Restore and diagnostics"), advanced) : advanced);
  }
  async readRoster(input) {
    const file = input.files[0];
    if (!file || this.busy) return;
    this.roster = null;
    this.busy = true;
    try {
      if (file.size > 1024 * 1024) throw Error();
      const doc = JSON.parse(await file.text());
      if (
        doc.format !== "withings-local-roster/1" &&
        doc.format !== LOCAL_MAP &&
        !(doc.node && doc.access && !doc.format)
      )
        throw Error();
      if (
        !Array.isArray(doc.base?.profiles) ||
        !doc.base.profiles.length ||
        !doc.base.profiles.every((p) => p?.initials) ||
        !Array.isArray(doc.base.users)
      )
        throw Error();
      if (this.scale && doc.format === LOCAL_MAP) throw Error();
      if (doc.format === LOCAL_MAP) this.selectedScale = null;
      this.roster = {
        format: doc.format || "withings-local-roster/1",
        ...(doc.format === "withings-local-roster/1" && doc.takeover === true ? {takeover:true} : {}),
        ...(doc.format === LOCAL_MAP || doc.identity || doc.address
          ? { address: doc.address, identity: doc.identity }
          : {}),
        base: doc.base,
        archive: doc.archive || {},
      };
      this.render();
      if (this.scale) this.shadowRoot.getElementById("manage-settings").open = true;
    } catch {
      this.render();
      this.error("roster");
    } finally {
      this.busy = false;
    }
  }
  async setupRequest(action) {
    if (this.busy) return;
    const get = (id) => this.shadowRoot.getElementById(id);
    if (action === "start" && !get("start-address").value.trim()) {
      get("manual-addresses").open = true;
      return this.error("wrong_scale");
    }
    const request = {
      type: "withings_local_manager/setup",
      action,
      revision: this.data.revision,
    };
    if (action === "scan" && this.data.linked && !this.scale) request.include_slots = true;
    if (action === "learn_yaml" || action === "start") {
      Object.assign(request, {
        node: get("start-node").value.trim(),
        address: get("start-address").value.trim(),
        identity: get("start-identity").value.trim(),
        source: get("start-source").value,
        managed_key: get("start-managed").checked,
      });
      if (action === "learn_yaml" && get("start-shared").checked)
        request.shared_proxy = true;
      if (action === "learn_yaml" && get("start-address-ha").checked)
        request.address_from_ha = true;
      if (action === "learn_yaml" && get("start-takeover").checked) {
        if (!request.address_from_ha || !request.managed_key)
          return this.error("takeover_yaml");
        request.allow_takeover = true;
      }
      if (action === "start") {
        const access = get("start-access");
        if (!get("start-confirm").checked) return get("start-confirm").focus();
        if (!get("start-proxy").value) return get("start-proxy").focus();
        if (!/^[a-f0-9]{64}$/.test(access.value)) return this.error("proxy");
        Object.assign(request, {
          action: "connect",
          node: get("start-proxy").value,
          access: access.value,
          confirmed: true,
          local_only: true,
          ...(this.roster ? { document: this.roster } : {}),
        });
        access.value = "";
      }
    }
    if (action === "connect") {
      if (!get("setup-confirm").checked) return get("setup-confirm").focus();
      const access = get("setup-access");
      if (!get("setup-node").value) return get("setup-node").focus();
      if (!/^[a-f0-9]{64}$/.test(access.value)) return this.error("proxy");
      Object.assign(request, {
        node: get("setup-node").value,
        address: get("ble-address").value.trim(),
        identity: get("scale-identity").value.trim(),
        access: access.value,
        confirmed: true,
        document: this.roster,
      });
      access.value = "";
    }
    if (action === "preview_proxy" || action === "replace_proxy") {
      const applying = action === "replace_proxy";
      if (applying && !get("disconnected").checked)
        return get("disconnected").focus();
      const field = get("replacement-key");
      if (!get("replacement").value) return get("replacement").focus();
      if (!/^[a-f0-9]{64}$/.test(field.value)) return this.error("proxy");
      if (this.data.second_scale) request.identity = this.data.second_scale;
      Object.assign(request, {
        node: get("replacement").value,
        access: field.value,
        address: get("verify-address").value.trim(),
      });
      if (applying) {
        Object.assign(request, {
          token: this.switchToken,
          confirmed: true,
          disconnected: true,
        });
        field.value = "";
      }
      get("switch-preview").replaceChildren();
    }
    if (action === "yaml")
      Object.assign(request, {
        node: get("new-node").value.trim(),
        writes: get("writes").value,
        flash: get("flash").checked,
        source: get("component-source").value,
        managed_key: get("node-managed").checked,
        ...(get("node-address-ha").checked ? { address_from_ha: true } : {}),
        address: get("ble-address").value.trim(),
        identity: get("scale-identity").value.trim(),
        pairing: get("enable-pair").checked,
        ...(get("node-provision")?.checked ? { provision_key: true } : {}),
        ...(this.data.linked ? {} : { document: this.roster }),
      });
    if (request.action === "connect") {
      if (this.selectedScale?.node && this.selectedScale.node !== request.node)
        return this.error("wrong_scale");
      this.stopSearch();
    }
    if (["yaml", "learn_yaml"].includes(request.action) &&
        !request.address_from_ha && !request.address) {
      get("manual-addresses").open = true;
      return this.error("wrong_scale");
    }
    this.busy = true;
    try {
      const result = await this.callWS(request);
      if (action === "preview_proxy") return this.showReplacement(result);
      if (action === "export_first") return this.download(result, "first-connection");
      if (action === "export") return this.download(result, "connection");
      if (action === "yaml" || action === "learn_yaml")
        return this.download(result, request.shared_proxy ? "withings" : request.node, true);
      if (request.action === "connect" || action === "replace_proxy") {
        this.roster = null;
        this.selectedScale = null;
        this.data = await this.callWS({ type: API, action: "get" });
        if (action === "start" && this.firstReader) return this.command("device");
        this.discovery = await this.callWS({
          type: request.type,
          action: "scan",
        });
      } else this.discovery = result;
      this.nearbyAt = performance.now();
      this.render();
    } catch (e) {
      this.error(e.code);
    } finally {
      this.busy = false;
    }
  }
  download(doc, name, yaml = false) {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(
      new Blob([yaml ? doc : JSON.stringify(doc)], {
        type: yaml ? "text/yaml" : "application/json",
      }),
    );
    a.download = yaml
      ? name + ".yaml"
      : "withings-" +
        name +
        "-" +
        new Date().toISOString().replaceAll(":", "-") +
        ".json";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 30000);
  }
  async records(action, extra = {}) {
    if (this.busy) return;
    this.busy = true;
    try {
      const { revision, source, offset } = this.book || {};
      const result = await this.callWS({
        type: "withings_local_manager/records",
        action,
        revision,
        source,
        offset,
        ...extra,
      });
      if (action === "export") return this.download(result, "history");
      this.book = result;
      this.render();
    } catch (e) {
      this.error(e.code);
    } finally {
      this.busy = false;
    }
  }
  async importHistory(input) {
    const file = input.files[0];
    input.value = "";
    if (
      !file ||
      !confirm(
        this.t(
          "Doplnit chybějící měření ze zálohy? Stávající záznamy zůstanou zachované.",
          "Add missing readings from the backup? Existing records will be preserved.",
        ),
      )
    )
      return;
    try {
      const document = JSON.parse(await file.text());
      await this.records("restore", { document, confirmed: true });
    } catch {
      this.error("invalid");
    }
  }
  pulseBadge(pulse) {
    if (!pulse) return "";
    const t = this.t.bind(this);
    const badge = {
      received: ["green", t("Tep", "Heart rate") + " · " + pulse.bpm + " bpm"],
      missing: ["gray", t("Bez údaje o tepu", "No heart rate recorded")],
    }[pulse.state];
    const setting = pulse.setting === "off"
      ? t("Tep je teď v profilu vypnutý", "Heart rate currently off in profile")
      : pulse.setting === "unknown" ? t("Nastavení neověřeno", "Settings unverified")
      : pulse.setting === "on" ? t("Tep je teď v profilu zapnutý", "Heart rate currently on in profile") : "";
    return badge ? `<span class="sync ${badge[0]}">${esc(badge[1])}</span>${setting ? ` <small>${setting}</small>` : ""}` : "";
  }
  recordsPage() {
    const t = this.t.bind(this),
      b = this.book;
    if (!b) return button("records", t("Načíst měření", "Load readings"));
    const options = (names, selected) =>
      Object.entries(names)
        .map(
          ([id, label]) =>
            `<option value="${esc(id)}" ${id === selected ? "selected" : ""}>${esc(label)}</option>`,
        )
        .join("");
    const names = {
      guest: t("Nepřiřazené", "Unassigned") + " · " + b.guests,
      ...b.names,
    };
    return `<section><div class="row"><h2>${t("Historie měření", "Measurement history")}</h2>${button("records", t("Aktualizovat", "Refresh"))}</div>
    <p class="hint">${t("Vyber původní profil. Při přeřazení se přenese jen hmotnost a čas. Původní měření zůstane uložené a změnu lze vrátit.", "Select the original profile. Only weight and time are reassigned. The original reading is retained and the change is reversible.")}</p>
    <label>${t("Původní profil", "Original profile")}<select id="person">${options(names, b.source)}</select></label>
    ${
      b.rows
        .map((r) => {
          const targets = { ...b.active };
          delete targets[b.source];
          return `<div class="screen record"><div class="row"><div><strong>${this.weight(r.kg)} kg</strong> · ${esc(new Date(r.at * 1000).toLocaleString(this.locale))}
        ${this.pulseBadge(r.pulse)}
        ${r.excluded ? `<small>${t("Vynecháno", "Excluded")}</small>` : ""}</div>
        ${
          r.to
            ? `<div class="actions">→ ${esc(b.names[r.to])} ${button("rec-undo", t("Vrátit", "Undo"), r.at)}</div>`
            : `<div class="actions"><label><select aria-label="${t("Cílový profil", "Destination profile")}" id="to-${r.at}"><option value="">${t("Vybrat osobu", "Choose person")}</option>${options(targets)}</select></label>${button("rec-move", t("Přiřadit", "Assign"), r.at)}</div>`
        }</div></div>`;
        })
        .join("") || `<p class="hint">${t("Žádná měření", "No readings")}</p>`
    }
    <div class="actions end">${b.offset ? button("rec-page", t("Novější", "Newer"), b.offset - 25) : ""}${b.total ? `${b.offset + 1}–${b.offset + b.rows.length} / ${b.total}` : ""}${b.offset + 25 < b.total ? button("rec-page", t("Starší", "Older"), b.offset + 25) : ""}</div></section>
    <section><h2>${t("Záloha historie", "History backup")}</h2><p class="hint">${t("Soubor obsahuje citlivá měření všech profilů včetně oprav. Ulož ho bezpečně, není šifrovaný.", "The unencrypted file contains all members’ measurements and edits. Keep it private.")}</p>
    <div class="actions">${button("rec-export", t("Stáhnout historii", "Download history"))}${button("rec-import", t("Obnovit ze souboru", "Restore from file"))}</div>
    <input id="history-file" type="file" accept=".json" hidden>
    ${b.added != null ? `<p role="status">${t("Doplněno", "Added")} · ${b.added}</p>` : ""}</section>`;
  }
  canSync() {
    return this.data?.sync?.eligible?.includes(this.editor?.id || "add");
  }
  syncBadge(state) {
    if (!state || state === "local") return "";
    const t = this.t.bind(this);
    const labels = {
      draft: ["gray", t("Jen v HA", "Only in HA")],
      seed: ["gray", t("Ze zálohy", "From backup")],
      unchanged: ["green", t("Beze změny", "Unchanged")],
      ack: ["green", t("Synchronizováno", "Synced")],
      offline: ["gray", t("Proxy není dostupná", "Proxy unavailable")],
      unverified: ["red", t("Uloženo v HA, přenos neověřen. Zkontroluj záložku Váha.", "Saved in HA. Check delivery on the Scale tab.")],
      uncertain: ["red", t("Příjem nepotvrzen. Zkontroluj váhu.", "Delivery uncertain. Check the scale.")],
      partial: ["red", t("Profily přijaty, obrazovky nepotvrzeny", "Profiles received, screens unconfirmed")],
      stopped: ["gray", t("Opakování zastaveno", "Retries stopped")],
      cancelled: ["gray", t("Přenos zrušen", "Transfer cancelled")],
    };
    const [color, label] =
      ["profiles_queued", "queued", "retry", "screens_retry", "handoff"].includes(state)
        ? ["orange", t("Čeká na další vážení", "Waiting for next weigh-in")]
        : ["profiles_received", "sending"].includes(state)
          ? ["blue", t("Probíhá přenos", "Transferring")]
          : labels[state] || ["red", t("Přenos selhal", "Transfer failed")];
    return `<span class="sync ${color}">${label}</span>`;
  }
  watchProfiles() {
    clearTimeout(this.syncTimer);
    if (!this.isConnected || this.tab !== "profiles" || this.editor) return;
    const sync = this.data?.sync;
    const watch = ["offline", "unverified", "profiles_queued", "queued", "sending", "retry", "handoff", "profiles_received", "screens_retry"].includes(sync?.status);
    if (!watch && !this.data?.detection) return;
    this.syncTimer = setTimeout(async () => {
      const current = this.data;
      if (this.busy || this.shadowRoot.querySelector("dialog[open]")) return this.watchProfiles();
      try {
        const updated = await this.callWS({type: API, action: "get", watch, include_scale_backup: true});
        if (this.isConnected && this.tab === "profiles" && !this.editor &&
            !this.busy && this.data === current && !this.shadowRoot.querySelector("dialog[open]")) {
          if (!watch && (current.revision !== updated.revision ||
              JSON.stringify(current.detection) !== JSON.stringify(updated.detection))) return this.load("get");
          if (!watch) updated.sync = current.sync;
          this.data = updated;
          if (current.revision !== updated.revision ||
              JSON.stringify(current.detection) !== JSON.stringify(updated.detection) ||
              JSON.stringify(current.sync) !== JSON.stringify(updated.sync)) this.render();
        }
      } catch {
        // Keep the last known state while HA reconnects.
      }
      this.watchProfiles();
    }, sync?.pending ? 3000 : 10000);
  }
  async peopleRequest(action, extra = {}) {
    if (this.busy) return;
    this.busy = true;
    try {
      // People span both scales and never use the per-scale routing prefix.
      const result = await this._hass.callWS({
        type:"withings_local_manager/people", action, ...extra,
      });
      if (!this.isConnected || this.tab !== "people") return;
      if (action === "readings") this.readings = result;
      else {
        this.directory = result;
        this.readings = null;
        if (action === "draft") this.data = await this.callWS({type:API, action:"get", watch:true, include_scale_backup:true});
      }
      this.render();
    } catch (e) { this.error(e.code); }
    finally { this.busy = false; }
  }
  peoplePage() {
    const t = this.t.bind(this), d = this.directory;
    if (!d) return `<section>${t("Načítám osoby…", "Loading people…")}</section>`;
    const dob = p => p.birth_date ? new Date(p.birth_date+"T12:00:00").toLocaleDateString(this.locale) : t("Chybí datum narození", "Birth date missing");
    const scale = i => t("Váha ", "Scale ") + i;
    const heading = `<div class="row"><h2>${t("Společné profily", "Combined profiles")}</h2>${button("people",t("Obnovit", "Refresh"))}</div>`;
    if (this.readings) {
      const {rows,person,offset,total} = this.readings;
      const name = d.people.find(p => p.id === person)?.name || "";
      return `<section><div class="row"><h2>${esc(name)} · ${total}</h2>${button("people",t("Zpět k osobám","Back to people"))}</div>
        <p class="hint">${t("Původní časy měření. Opravy prováděj u zdrojové váhy.", "Original measurement times. Make corrections on the source scale.")}</p>
        ${rows.map(r => `<div class="row"><div><b>${this.weight(r.kg)} kg</b> · ${scale(r.origin)}
        ${this.pulseBadge(r.pulse)}
        ${r.excluded ? `<span class="chip">${r.moved ? t("Přeřazeno","Reassigned") : t("Vynecháno","Excluded")}</span>` : ""}</div>
        <small>${esc(new Date(r.at*1000).toLocaleString(this.locale))}</small></div>`).join("") || t("Zatím žádná měření.", "No measurements yet.")}
        <div class="actions">${offset ? button("person-page",t("Novější","Newer"),offset-25) : ""}
        ${offset+rows.length < total ? button("person-page",t("Starší","Older"),offset+25) : ""}</div></section>`;
    }
    const status = {
      local:t("Jen čtení","Read only"), pending:t("Čeká na potvrzení váhy","Awaiting scale confirmation"),
      same:t("Údaje souhlasí","Details match"), prepared:t("Návrh připravený v HA","Draft ready in HA"),
      conflict:t("Zkontroluj rozpracovaný návrh","Review existing draft"),
    };
    const people = d.people.map(p => `<section>
      <div class="row"><h2>${esc(p.name)}</h2>${button("person-read",t("Společná historie","Combined history"),p.id,"primary")}</div>
      <p class="hint">${dob(p)} · ${p.height_cm} cm · ${this.weight(p.weight_kg)} kg</p>
      ${p.weight ? `<p class="hint">${esc(p.weight)}</p>` : ""}
      ${p.members.map((m,i) => `<div class="row"><span>${scale(i+1)} · ${esc(m.initials)} · ${esc(m.name)}</span>
        ${p.status[i] === "different" ? button("person-draft",t("Připravit návrh", "Prepare draft"), p.id+"."+ (i+1))
          : `<span class="chip">${status[p.status[i]]}</span>`}</div>`).join("")}
      ${p.status.includes("prepared") ? `<p class="hint">${t("Na příslušné váze otevři záložku Váha a zkontroluj změny před odesláním.", "Select the corresponding scale and open Scale to review changes before sending.")}</p>` : ""}
      <div class="actions">${button("person-edit",t("Upravit osobu","Edit person"),p.id)}
        ${button("person-unlink",t("Rozpojit","Unlink"),p.id,"danger")}</div></section>`).join("");
    const suggestions = d.candidates.map((pair, i) => {
      const [a,b] = pair.map((id,j) => d.choices[j].find(p => p.id === id));
      return `<section><div class="row"><h2>${esc(a.name)} · ${dob(a)}</h2>${button("person-link",t("Porovnat","Compare"),i)}</div>
        <div class="grid">${[a,b].map((p,n) => `<span>${scale(n+1)} · ${esc(p.initials)} · ${esc(p.name)}</span>`).join("")}</div></section>`;
    }).join("");
    const unmatched = d.choices.flatMap((list,i) => list.filter(p => !d.candidates.some(pair => pair[i] === p.id))
      .map(p => `<p>${scale(i+1)} · ${esc(p.name)} · ${dob(p)}</p>`)).join("");
    return heading + people + `<h2>${t("Možné shody","Possible matches")} · ${d.candidates.length}</h2>
      <p class="hint">${t("Porovnáváme jen jméno a vyplněné datum narození u přiřazených profilů. Každé spojení potvrzuješ ručně.", "Only mapped profiles with matching names and birth dates are suggested. You confirm every link.")}</p>` +
      suggestions + (unmatched ? `<section>${this.fold("unmatched",t("Bez shody","No match"),unmatched)}</section>` : "");
  }
  async personDialog(action, id) {
    const d = this.directory, t = this.t.bind(this);
    const [key, side] = id.split(".");
    const pair = action === "link" ? d.candidates[Number(key)] : null;
    const p = pair ? null : d.people.find(p => p.id === key);
    const members = pair ? pair.map((pid,i) => d.choices[i].find(m => m.id === pid)) : p.members;
    const title = {
      link:t("Propojit profily?", "Link profiles?"), unlink:t("Rozpojit profily?", "Unlink profiles?"),
      edit:t("Upravit společné údaje", "Edit shared details"), draft:t("Připravit návrh pro váhu ", "Prepare draft for scale ") + side,
    }[action];
    const dialog = document.createElement("dialog");
    dialog.className = "key-dialog";
    dialog.setAttribute("aria-labelledby","person-title");
    let body;
    if (action === "edit") {
      body = `<label>${t("Jméno","Name")}<input name="name" required maxlength="40" value="${esc(p.name)}"></label>
        <label>${t("Datum narození","Birth date")}<input name="birth_date" type="date" required value="${esc(p.birth_date)}"></label>
        <label>${t("Pohlaví","Sex")}<select name="sex">${[["unspecified",t("Neuvedeno","Unspecified")],["male",t("Muž","Male")],["female",t("Žena","Female")]].map(([v,label])=>`<option value="${v}" ${p.sex===v?"selected":""}>${label}</option>`).join("")}</select></label>
        <div class="grid"><label>${t("Výška (cm)","Height (cm)")}<input name="height_cm" type="number" step="0.1" required min="1" max="300" value="${p.height_cm}"></label>
        <label>${t("Hmotnost (kg)","Weight (kg)")}<input name="weight_kg" type="number" step="0.01" required min="0.01" max="200" value="${p.weight_kg}"></label></div>
        <p>${t("Uloží se pouze společný profil v HA. Návrh pro každou váhu připravíš zvlášť.", "This saves the shared HA profile only. Prepare each scale’s draft separately.")}</p>`;
    } else {
      body = members.map((m,i) => `<div class="target"><small>${t("Váha ","Scale ")}${i+1} · ${esc(m.initials)}</small><b>${esc(m.name)} · ${esc(m.birth_date)}</b>
        <small>${m.height_cm} cm · ${this.weight(m.weight_kg)} kg</small></div>`).join("");
      body += `<p>${action === "link" ? t("Potvrď, že jde o stejnou osobu. Společný profil převezme údaje z váhy 1. Kdo má přístup ke společným senzorům, uvidí měření z obou vah. Váhy se nezmění.", "Confirm this is the same person. Scale 1 supplies the initial details. Anyone with access to the combined sensors can see readings from both scales. Neither scale will change.")
        : action === "unlink" ? t("Společné senzory přestanou aktualizovat hodnoty. Původní profily a záznamy obou vah zůstanou zachované.", "Combined sensors will stop updating. Both original profiles and their readings will remain intact.")
        : t("Přepíšeš osobní údaje v návrhu této váhy. Iniciály a obrazovky zůstanou zachované. Přenos potvrdíš zvlášť v záložce Váha.", "Replace personal details in this scale’s draft. Initials and screens stay unchanged. Confirm the transfer separately on the Scale tab.")}</p>`;
    }
    dialog.innerHTML = `<h2 id="person-title">${title}</h2>${body}
      <div class="actions"><button type="button" class="cancel" autofocus>${t("Zrušit","Cancel")}</button>
      <button type="button" class="primary">${pair ? t("Propojit","Link") : action==="unlink" ? t("Rozpojit","Unlink") : t("Uložit v HA","Save in HA")}</button></div>`;
    this.shadowRoot.append(dialog);
    const params = {revision:d.revision, confirmed:true, ...(pair ? {profiles:pair} : {person:key})};
    if (side) params.origin = Number(side);
    dialog.querySelector(".cancel").onclick = () => dialog.close();
    dialog.querySelector(".primary").onclick = () => {
      if (action === "edit") {
        params.fields = {};
        for (const field of dialog.querySelectorAll("input,select")) {
          if (!field.reportValidity()) return;
          params.fields[field.name] = field.type === "number" ? field.valueAsNumber : field.value.trim();
        }
      }
      dialog.close("ok");
    };
    dialog.onclose = () => {
      dialog.remove();
      if (dialog.returnValue === "ok" && this.isConnected) this.peopleRequest(action,params);
    };
    dialog.showModal();
  }
  household() {
    const list = this.data.profiles;
    return list.concat((this.data.detection?.readers || []).filter(p => !list.some(d => d.id === p.id)));
  }
  isReader(id) {
    return !!this.data.detection?.readers?.some(p => p.id === id);
  }
  needsPlan(id) {
    return this.isReader(id) && !this.data.profiles.some(p => p.id === id);
  }
  preparing(id) {
    return this.data.detection?.local_only && this.data.sync?.takeover && !this.data.sync.pending &&
      (this.isReader(id) || this.data.detection.assigned?.includes(id));
  }
  reviewReaders() {
    const d = this.data.detection, sync = this.data.sync;
    return d?.can_review && (sync?.writes === "profiles" || (sync?.takeover && d.routed)) && !sync.pending;
  }
  foundUsers() {
    const t = this.t.bind(this), d = this.data.detection;
    if (!d) return "";
    const candidates = d.pending.map(sample => `<section>
      <h2>${t("Nalezen nový uživatel váhy", "New scale user detected")}</h2>
      <p><b>${this.weight(sample.kg)} kg</b> · ${esc(new Date(sample.at * 1000).toLocaleString(this.locale))}</p>
      <p class="hint">${d.full ? t("Všech osm míst pro přiřazení je obsazeno.", "All eight assignments are in use.")
        : t("Ověř, kdo se vážil. Přiřazení změní jen historii a senzory v HA.", "Check who weighed in. Assignment only affects history and sensors in HA.")}</p>
      <div class="actions">
        ${d.full ? "" : button("found-new", t("Vytvořit profil", "Create profile"), sample.token, "primary")}
        ${!d.full && d.targets.length ? button("found-link", t("Přiřadit k existujícímu", "Link to existing profile"), sample.token) : ""}
        ${button("found-ignore", t("Ignorovat", "Ignore"), sample.token)}
      </div></section>`).join("");
    const aliases = d.linked.filter(item => !item.local);
    const aliasList = aliases.map(item => `<span class="chip">${esc(item.name)} · ${t("další ID váhy", "additional scale ID")}</span>`).join("");
    let note = "";
    if (d.linked.length && !d.routed)
      note = t("Čekám na potvrzení přiřazení z proxy.", "Waiting for the proxy to confirm assignments.");
    else if (aliases.length || d.ignored)
      note = t("Některá ID jsou ignorovaná nebo sdílejí profil. Přenos celého seznamu je pozastaven.", "Some IDs are ignored or share a profile. Full roster transfers are paused.");
    else if (d.local_only && (d.linked.length || d.mapped)) {
      const total = (d.readers?.length || 0) + (d.assigned?.length || 0);
      const ready = this.household().filter(p => this.preparing(p.id) && this.data.prepared?.includes(p.id)).length;
      note = this.data.sync?.pending
        ? t("Převzetí správy čeká na potvrzení váhou. Stav najdeš na záložce Váha.", "Waiting for acknowledgement from the scale. See the Scale tab for delivery status.")
        : !this.data.sync?.takeover
          ? t("Připojení je pouze pro čtení. Úpravy platí jen v HA. Pro správu bez zálohy je třeba proxy s povoleným převzetím.", "Read-only connection. Edits apply only in HA. Management without a backup requires a proxy with takeover enabled.")
          : this.household().length !== total
            ? t("Nejdřív přiřaď každý návrh k vážení. Do váhy se zatím nic neodesílá.", "Assign every draft to a weigh-in first. Nothing has been sent to the scale.")
            : t("Převzetí správy bez zálohy · ", "Take over without a backup · ") + ready + " / " + total +
              t(" připraveno. Každý se musí zvážit pod svým jménem. U všech osob zkontroluj údaje a obrazovky přes Upravit. Až do potvrzení se mění jen HA.", " ready. Everyone must weigh in under their own name. Use Edit to check each person's details and screens. Only HA changes until confirmation.");
    }
    else if (d.readers?.length && !this.data.sync?.pending)
      note = this.data.sync?.writes !== "profiles"
        ? t("Převzetí uživatelů vyžaduje připojenou proxy s povoleným zápisem profilů.", "Taking over users requires an online proxy with profile writes enabled.")
        : this.reviewReaders()
          ? t("Před prvním přenosem zkontroluj všechny osoby a jejich obrazovky.", "Review everyone and their screens before the first transfer.")
          : t("Doplň všechny nalezené profily. Stávající profily zatím ponech beze změny.", "Complete all detected profiles. Leave existing profiles unchanged for now.");
    return candidates + aliasList + (note ? `<p class="hint" role="status">${note}</p>` : "") +
      (d.ignored ? d.rechecking
        ? `<p class="hint">${t("Čekám na nové vážení dříve ignorovaných osob.", "Waiting for previously ignored users to weigh in again.")}</p>`
        : button("recheck-users", t("Znovu nabízet ignorované po dalším vážení", "Suggest ignored users again after their next weigh-in")) : "") +
      (this.reviewReaders() ? button("review-readers", t("Zkontrolovat přenos", "Review transfer"), "", "primary") : "");
  }
  foundDialog(cmd, token) {
    const d = this.data.detection, t = this.t.bind(this);
    const sample = d?.pending.find(p => p.token === token);
    if (!sample) return;
    const create = cmd === "found-new", ignore = cmd === "found-ignore";
    const dialog = document.createElement("dialog");
    dialog.className = "key-dialog enroll";
    dialog.setAttribute("aria-labelledby", "found-title");
    const title = create ? t("Nový místní profil", "New local profile") : ignore
      ? t("Ignorovat uživatele?", "Ignore this user?") : t("Přiřadit k profilu", "Link to profile");
    const fields = create ? `<label>${t("Jméno", "Name")}<input name="name" maxlength="40" required pattern=".*\\S.*"></label>
      <div class="grid">
        <label>${t("Datum narození", "Birth date")}<input type="date" name="birth_date" required max="${new Date().toISOString().slice(0,10)}"></label>
        <label>${t("Pohlaví", "Sex")}<select name="sex" required>
          <option value="">${t("Vyber", "Select")}</option>
          <option value="female">${t("Žena", "Female")}</option>
          <option value="male">${t("Muž", "Male")}</option>
          <option value="unspecified">${t("Neuvedeno", "Unspecified")}</option>
        </select></label>
        <label>${t("Výška", "Height")} (cm)<input name="height_cm" type="number" step="0.1" min="0.1" max="300" required></label>
        <label>${t("Orientační hmotnost", "Reference weight")} (kg)<input name="weight_kg" type="number" step="0.01" min="0.01" max="200" value="${formWeight(sample.kg)}" required></label>
      </div>
      <label class="metrics"><input type="checkbox" name="details">${t("Přijímat v HA i tep a složení těla. Obrazovky váhy se tím nezmění.", "Receive heart rate and body composition in HA. This leaves the scale screens unchanged.")}</label>`
      : ignore ? "" : `<label>${t("Profil", "Profile")}<select required><option value="">${t("Vyber osobu", "Select a person")}</option>
        ${d.targets.map(p => `<option value="${esc(p.id)}">${esc(p.name)} · ${esc(p.initials)}</option>`).join("")}</select></label>`;
    dialog.innerHTML = `<h2 id="found-title">${title}</h2>
      <div class="target"><b>${this.weight(sample.kg)} kg</b><small>${esc(new Date(sample.at * 1000).toLocaleString(this.locale))}</small></div>
      ${fields}<p>${ignore ? t("Tato nabídka zmizí. Další vážení se stejným ID můžeš znovu povolit v Profilech.", "Hide this offer. You can resume suggestions for this ID in Profiles.")
        : t("HA uloží původní vážení a další přiřadí automaticky. Váha se nezmění.", "HA saves the original reading and assigns future ones automatically. The scale stays unchanged.")}</p>
      ${!create && !d.local_only ? `<p class="hint">${t("Ignorované ID nebo více ID u jednoho profilu zablokují zápis seznamu do váhy.", "Ignored IDs or several IDs sharing a profile block roster writes.")}</p>` : ""}
      <div class="actions"><button type="button" class="cancel" autofocus>${t("Zrušit", "Cancel")}</button>
      <button type="button" class="primary">${ignore ? t("Ignorovat", "Ignore") : t("Potvrdit přiřazení", "Confirm assignment")}</button></div>`;
    dialog.querySelector(".cancel").onclick = () => dialog.close();
    dialog.querySelector(".primary").onclick = () => {
      const data = {};
      for (const field of dialog.querySelectorAll("input,select")) {
        if (!field.reportValidity()) return;
        if (create) data[field.name] = field.type === "checkbox" ? field.checked
          : field.type === "number" ? field.valueAsNumber : field.value.trim();
      }
      const params = {token, confirmed: true};
      if (create) params.data = data;
      else if (!ignore) params.target = dialog.querySelector("select").value;
      dialog.close();
      this.load(ignore ? "ignore_user" : "assign_user", params);
    };
    dialog.onclose = () => dialog.remove();
    this.shadowRoot.append(dialog);
    dialog.showModal();
  }
  profiles() {
    const t = this.t.bind(this),
      list = this.household();
    if (!this.data.linked && !list.length)
      return this.guide(1, t("Připrav si aktivovanou váhu a její asociační klíč. Připojíme proxy, najdeme váhu a ověříme párování. Profily doplníš po prvním vážení.", "Have an activated scale and its association key ready. Connect a proxy, find the scale and check pairing. Complete profiles after weighing."),
        `<div class="actions">${button("guide-start", t("Začít nastavení", "Start setup"), "", "primary")}${button("add", t("Vytvořit návrh profilu", "Create profile draft"))}</div>`);
    if (this.firstReader && !list.length) {
      if (this.readyToWeigh) return this.weighStep(false);
      return `<section><h2>${t("Dokonči připojení váhy", "Finish connecting your scale")}</h2>
        <p class="hint">${t("Ověř klíč a párování. Potom se postupně zvažte.", "Check the key and pairing, then weigh in one at a time.")}</p>
        ${button("guide-device", t("Pokračovat v nastavení", "Continue setup"), "", "primary")}</section>`;
    }
    if (!list.length && this.data.detection?.local_only) return this.foundUsers();
    return (
      this.foundUsers() +
      `<div role="status">${this.syncBadge(this.data.detection?.readers?.length && this.data.sync?.status === "ack" ? "" : this.data.sync?.status)}</div>${this.data.sync?.draft ? `<p class="hint">${t("Některé změny jsou jen v HA. Projdi je v záložce Váha.", "Some changes are local. Review them on the Scale tab.")}</p>` : ""}<div class="row"><h2>${t("Členové domácnosti", "Household")}</h2>${list.length < 8 ? button("add", t("＋ Přidat profil", "+ Add profile"), "", "primary") : "8 / 8"}</div>` +
      (list.length
        ? list.map(p => this.profileCard(p)).join("")
        : this.data.detection?.linked.length || this.data.detection?.pending.length ? ""
        : `<section class="empty"><h2>${t("Vytvoř první profil", "Create your first profile")}</h2><p class="hint">${t("Vyber iniciály a obrazovky. Pokud už máš zálohu správce, můžeš ji načíst.", "Choose initials and screens, or load a manager backup.")}</p>${button("backups", t("Otevřít zálohy", "Open backups"))}</section>`)
    );
  }
  profileCard(p) {
    const t = this.t.bind(this), reader = this.isReader(p.id);
    const status = this.data.sync?.members?.[p.id] || (reader ? "draft" : "");
    const note = this.data.detection?.local_only
      ? t("Místní profil pro příjem měření.", "Local profile for receiving readings.")
      : t("Nalezený profil. Zkontroluj iniciály a nastav obrazovky váhy.", "Detected profile. Check the initials and set the scale screens.");
    return `<section><div class="row"><h2>${esc(p.name)}${p.initials ? ` <small> · ${esc(p.initials)}</small>` : ""}</h2>${button("edit", t("Upravit","Edit"), p.id)}</div>
      ${this.syncBadge(status)}
      ${p.height_cm ? `<p class="hint">${p.height_cm.toLocaleString(this.locale)} cm · ${t("Orientační hmotnost", "Reference weight")} ${this.weight(p.weight_kg)} kg</p>` : ""}
      ${this.preparing(p.id) && this.data.detection.unverified?.includes(p.id)
        ? `<p class="hint">${t("Ověř přiřazení novým vážením pod tímto jménem.", "Verify this assignment by weighing again under this name.")}</p>`
        : this.preparing(p.id) && !this.data.prepared?.includes(p.id)
        ? `<p class="hint">${t("Ke kontrole · ověř iniciály a obrazovky", "To review · check initials and screens")}</p>`
        : reader && this.data.detection.local_only && !this.preparing(p.id) ? `<p class="hint">${note}</p><span class="chip">${p.screens.length > 1
        ? t("Hmotnost, tep a složení těla", "Weight, heart rate and body composition")
        : t("Jen hmotnost", "Weight only")}</span>`
        : this.needsPlan(p.id) ? `<div class="hint">${note}</div>`
        : p.screens.map(s => `<span class="chip">${this.title(s)}</span>`).join("")}</section>`;
  }
  backupCard(backup) {
    const t = this.t.bind(this);
    const { id, kind, created, profiles } = backup;
    const protectedCopy = kind === "scale";
    const title = protectedCopy
      ? t("Před posledním zápisem do váhy", "Before the last write to the scale")
      : kind === "manual" ? t("Ruční", "Manual") : t("Automatická", "Automatic");
    const timestamp = created ? " · " + esc(new Date(created).toLocaleString(this.locale)) : "";
    const screens = profiles.reduce((count, p) => count + p.screens.length, 0);
    return `<section>
      <b>${title}${timestamp}</b>
      <p class="hint">${t("Profily", "Profiles")} ${profiles.length} / 8 · ${t("Obrazovky", "Screens")} ${screens}<br>${profiles.map((p) => esc(p.initials)).join(" · ")}</p>
      ${protectedCopy ? `<p class="hint">${t("Tuto zálohu nahradí další zápis profilů do váhy.", "The next profile write will replace this backup.")}</p>` : ""}
      <div class="actions">
        ${button("restore", t("Obnovit", "Restore"), id)}
        ${button("export", t("Stáhnout", "Download"), id)}
        ${protectedCopy ? "" : button("delete_backup", t("Smazat", "Delete"), id, "danger")}
      </div></section>`;
  }
  async readAndroid(input) {
    const file = input.files[0];
    input.value = "";
    if (!file || this.busy) return;
    const t = this.t.bind(this), start = this.data, scale = this.scale;
    const label = this.shadowRoot.getElementById("capture-status");
    this.shadowRoot.getElementById("error").hidden = true;
    label.textContent = t("Hledám potvrzené přenosy…", "Looking for acknowledged transfers…");
    this.busy = true;
    let worker, timer;
    try {
      worker = new Worker(`/withings_local_manager/android.js?v=${VERSION}`);
      const {reports, error} = await new Promise((resolve, reject) => {
        timer = setTimeout(reject, 45000);
        worker.onerror = () => reject();
        worker.onmessage = event => resolve(event.data);
        worker.postMessage(file);
      });
      if (error) return this.error(error);
      if (this.isConnected && this.tab === "backups" && start === this.data && this.scale === scale)
        this.androidDialog(reports);
    } catch { this.error("capture_worker"); }
    finally {
      clearTimeout(timer);
      worker?.terminate();
      this.busy = false;
      label.textContent = "";
    }
  }
  androidDialog(reports) {
    const t = this.t.bind(this);
    const dialog = document.createElement("dialog");
    const count = n => this.lang === "cs"
      ? n+" "+(n === 1 ? "profil" : n < 5 ? "profily" : "profilů")
      : n+" "+(n === 1 ? "profile" : "profiles");
    dialog.className = "key-dialog capture";
    dialog.setAttribute("aria-labelledby","capture-title");
    dialog.innerHTML = `<h2 id="capture-title">${t("Import z Androidu","Import from Android")}</h2>
      <label>${t("Potvrzený přenos","Acknowledged transfer")}<select>${reports.map((r,i) =>
        `<option value="${i}">${esc(new Date(r.at).toLocaleString(this.locale))} · ${count(r.users.length)}${r.identity ? " · …"+esc(r.identity.slice(-5)) : ""}</option>`
      ).join("")}</select></label>
      <p id="capture-privacy">${t("Do HA se pro porovnání odešlou jen údaje o vybraném přenosu, osobách a obrazovkách. Záznam zůstane v prohlížeči.", "Only the selected transfer metadata, profile fields and screens go to HA for comparison. The log stays in your browser.")}</p>
      <div id="differences"></div>
      <div class="actions"><button type="button" class="cancel">${t("Zrušit","Cancel")}</button>
      <button type="button" class="primary">${t("Porovnat s HA","Compare with HA")}</button></div>`;
    const select = dialog.querySelector("select"), apply = dialog.querySelector(".primary");
    const cancel = dialog.querySelector(".cancel"), body = dialog.querySelector("#differences");
    const rev = this.data.revision, scale = this.scale;
    const send = (action, params) => this._hass.callWS({type:API, action, revision:rev,
      ...(scale ? {scale} : {}), ...params});
    let review, saving = false;
    const clear = () => {
      if (review) send("android_cancel",{token:review.token}).catch(() => {});
      review = null;
      body.replaceChildren();
      dialog.querySelector("#capture-privacy").hidden = false;
      apply.disabled = false;
      apply.textContent = t("Porovnat s HA","Compare with HA");
    };
    const choices = () => [...body.querySelectorAll("input:checked")].map(b => Number(b.value));
    body.onchange = () => {
      apply.disabled = !choices().length;
      apply.textContent = t("Uložit do návrhu","Save to draft") + " (" + choices().length + ")";
    };
    select.onchange = clear;
    cancel.onclick = () => dialog.close();
    dialog.oncancel = e => { if (saving) e.preventDefault(); };
    dialog.onclose = () => { clear(); dialog.remove(); };
    apply.onclick = async () => {
      if (saving) return;
      select.disabled = apply.disabled = cancel.disabled = saving = true;
      try {
        if (!review) {
          review = await send("android_preview", {data:reports[select.selectedIndex]});
          if (!dialog.open) return clear();
          dialog.querySelector("#capture-privacy").hidden = true;
          body.innerHTML = this.androidChanges(review);
          body.onchange();
          return;
        }
        const result = await send("android_apply", {token:review.token, confirmed:true,
          data:{selected:choices()}, include_scale_backup:true});
        review = null;
        dialog.close();
        if (this.scale === scale && this.isConnected) {
          this.data = result;
          this.render();
          this.shadowRoot.getElementById("capture-status").textContent =
            t("Návrh uložen. Předchozí stav je v automatických zálohách. Váha se nezměnila.",
              "Draft saved. The previous draft is in automatic backups. The scale is unchanged.");
        }
      } catch (e) {
        dialog.close();
        this.error(e.code);
      } finally {
        saving = select.disabled = cancel.disabled = false;
      }
    };
    this.shadowRoot.append(dialog);
    dialog.showModal();
  }
  androidChanges(review) {
    const t = this.t.bind(this);
    const fields = {name:t("Jméno","Name"), initials:t("Iniciály","Initials"),
      birth_date:t("Narození","Birth date"), sex:t("Pohlaví","Sex"), height_cm:t("Výška","Height"),
      weight_kg:t("Hmotnost","Weight"), screens:t("Obrazovky","Screens")};
    const format = (key,v) => {
      if (key === "screens") return v.map(s => this.title(s)).join(" → ");
      if (key === "height_cm") return v.toLocaleString(this.locale)+" cm";
      if (key === "weight_kg") return this.weight(v)+" kg";
      if (key === "sex") return {male:t("Muž","Male"),female:t("Žena","Female")}[v] || "—";
      return v || "—";
    };
    const rows = review.rows.map(({before,after,reason},i) => {
      const blocked = ["conflict","archived"].includes(reason);
      const changes = Object.keys(fields).filter(key => before
        ? JSON.stringify(before[key]) !== JSON.stringify(after[key]) : !["name","initials"].includes(key));
      const status = blocked ? (reason === "conflict" ? t("Konflikt přiřazení","Conflicting assignment") :
        t("Archivovaný profil","Archived profile")) : !changes.length ? t("Beze změny","Unchanged")
        : !before ? t("Přidat","Add") : t("Upravit","Update");
      return `<div class="member"><label><input type="checkbox" value="${i}" ${blocked || !changes.length ? "disabled" : ""}>
        <b>${esc(after.name)} · ${esc(after.initials)}</b><span class="chip">${status}</span></label>
        <dl>${changes.map(k=>`<dt>${fields[k]}</dt><dd>${before ? `<del>${esc(format(k,before[k]))}</del> → ` : ""}${esc(format(k,after[k]))}</dd>`).join("")}</dl></div>`;
    }).join("");
    return `<p class="source ${review.verified ? "match" : ""}">${review.verified ? t("Adresa váhy odpovídá.","Scale address matches.") :
      t("Adresu váhy nelze ověřit. Zkontroluj osoby i čas záznamu.","Scale address unverified. Check the people and capture time.")}</p>
      <p>${t("Vyber osoby. HA zálohuje návrh a upraví jen vybrané profily. Přiřazení měření ani váha se nezmění.",
        "Choose people. HA backs up the draft and updates selected profiles only. Reading assignments and the scale stay unchanged.")}</p>
      ${review.kept ? `<p>${t("Mimo přenos zůstává v návrhu", "Draft profiles outside this transfer")} · ${Number(review.kept)}</p>` : ""}${rows}`;
  }
  backups() {
    const t = this.t.bind(this);
    return `<h2>${t("Zálohy profilů a obrazovek", "Profile and screen backups")}</h2>
      <p class="hint">${t("Obnova nahradí jen návrh v HA. Přenos do váhy potvrdíš zvlášť v záložce Váha.", "Restoring replaces only the draft in HA. Confirm delivery separately on the Scale tab.")}</p>
      <div class="actions">${button("backup", t("Vytvořit zálohu", "Create backup"), "", "primary")}${button("export", t("Stáhnout aktuální", "Download current"))}${button("import", t("Načíst JSON", "Import JSON"))}
      <input id="upload" type="file" accept=".json,application/json" hidden></div>
      <section><h2>${t("Import z Androidu","Import from Android")}</h2>
        <p class="hint">${t("Vyber btsnoop_hci.log nebo ZIP s hlášením Androidu. Celý soubor se zpracuje v prohlížeči. Před uložením vybereš osoby a zkontroluješ změny.",
          "Choose btsnoop_hci.log or an Android bugreport ZIP. Your browser reads the file locally. Choose people and review changes before saving.")}</p>
        ${button("android-log",t("Vybrat záznam Bluetooth","Choose Bluetooth log"))}
        <input hidden type="file" id="android-log" accept=".log,.last,.zip,.btsnoop,application/zip">
        <div role="status" id="capture-status"></div></section>
      <p class="hint">${t("Uchováváme posledních 20 automatických záloh a až 10 ručních. Stažený JSON obsahuje osobní údaje bez šifrování. Ulož ho bezpečně.", "Keeps 20 automatic and up to 10 manual backups. Downloaded JSON contains unencrypted personal data. Store it securely.")}</p>
      ${this.data.backups.map((b) => this.backupCard(b)).join("")}`;
  }
  form() {
    const t = this.t.bind(this), p = this.editor, reader = this.isReader(p.id);
    const preparing = this.preparing(p.id);
    const local = this.data.detection?.local_only && !preparing;
    const takeover = preparing || (reader && this.data.sync?.writes === "profiles" && !local);
    const proposed = (preparing && !this.data.prepared?.includes(p.id)) || (this.needsPlan(p.id) && !local);
    const help = local && reader
      ? t("Hmotnost a čas se ukládají vždy. Zde vybereš, co má HA přijímat. Obrazovky váhy se nezmění.", "Weight and time are always recorded. Choose what HA receives. The scale screens stay unchanged.")
      : proposed ? t("Vážení neobsahuje iniciály ani pořadí obrazovek. Níže je návrh. Ověř iniciály a vyber požadované obrazovky.", "Readings omit initials and screen order. Check the suggested initials and choose the screens you want.")
      : t("Hmotnost je vždy první. Další obrazovky můžeš vybrat a seřadit.", "Weight always comes first. Select and reorder additional screens.");
    return `<form autocomplete="off"><h2>${p.id ? t("Upravit profil", "Edit profile") : t("Nový profil", "New profile")}</h2><div class="grid">
    <label>${t("Jméno", "Name")}<input name="name" required maxlength="40" value="${esc(p.name)}"></label>
    <label>${t("Iniciály na váze (1–3 znaky A–Z, 0–9)", "Scale initials (1–3 characters A–Z, 0–9)")}<input name="initials" required maxlength="3" pattern="[a-zA-Z0-9]{1,3}" value="${esc(p.initials)}"></label>
    <label>${takeover ? t("Datum narození", "Birth date") : t("Datum narození (volitelné)", "Birth date (optional)")}<input type="date" name="birth_date" ${takeover ? "required" : ""} value="${esc(p.birth_date)}"></label>
    <label>${t("Pohlaví", "Sex")}<select name="sex">${[
      ["unspecified", t("Neuvedeno", "Unspecified")],
      ["female", t("Žena", "Female")],
      ["male", t("Muž", "Male")],
    ]
      .map(
        ([v, n]) =>
          `<option value="${v}" ${takeover && v === "unspecified" ? "disabled" : ""} ${p.sex === v ? "selected" : ""}>${n}</option>`,
      )
      .join("")}</select></label>
    <label>${t("Výška", "Height")} (cm)<input type="number" step="0.1" min="0.1" max="300" required name="height_cm" value="${p.height_cm}"></label>
    <label>${t("Orientační hmotnost", "Reference weight")} (kg)<input type="number" step="0.01" min="0.01" max="300" required name="weight_kg" value="${formWeight(p.weight_kg)}"></label>
    </div><h2>${local && reader ? t("Příjem měření v HA","Readings in HA") : t("Obrazovky váhy", "Scale screens")}</h2>
    <p class="hint">${help}</p>
    ${local && reader
      ? `<label><input id="receive-details" type="checkbox" ${p.screens.length > 1 ? "checked" : ""}>${t("Přijímat také tep a složení těla, pokud je váha změří", "Also receive heart rate and body composition when measured")}</label>`
      : `<div class="actions">${button("minimal", t("Jen hmotnost", "Weight only"))}${button("full", t("Všechny", "All screens"))}</div>
    <div id="screens">${this.screenList()}</div>`}
    <p class="hint">${takeover ? t("První přenos vyžaduje kontrolu celého seznamu. Po potvrzení se nastavení odešle při dalším vážení.", "Review the full list before the first transfer. After confirmation, settings are sent at the next weigh-in.")
      : this.canSync() ? (this.data.sync.writes === "screens"
      ? t("Při dalším vážení se přenesou jen změny obrazovek. Úpravy osob zůstanou v HA.", "Screen-only edits sync at the next weigh-in. Personal details stay in HA.")
      : t("Uložením zařadíš celý seznam k přenosu při dalším vážení. Nové uložení nahradí čekající změny.", "Saving queues the full list for the next weigh-in, replacing any waiting changes."))
      : t("Uloží se pouze návrh v HA.", "Only the local draft will be saved.")}</p>
    <div class="row end"><div class="actions"><button type="submit" class="primary">${this.canSync() ? t("Uložit", "Save") : t("Uložit v HA", "Save in HA")}</button>${button("cancel", t("Zrušit", "Cancel"))}</div>
    ${p.id && !reader ? button("delete", t("Smazat profil", "Delete profile"), p.id, "danger") : ""}</div></form>`;
  }
  screenList() {
    const list = this.editor.screens;
    const all = list.concat(
      Object.keys(screens).filter((k) => !list.includes(k)),
    );
    return all
      .map(
        (
          s,
          i,
        ) => `<div class="row screen"><label><input type="checkbox" value="${s}" ${s === "weight" ? "disabled" : ""} ${list.includes(s) ? "checked" : ""}>${this.title(s)}</label>
      <div class="actions">${i > 1 && i < list.length ? button("up", "↑", s, "", this.t("Posunout nahoru", "Move up") + " · " + this.title(s)) : ""}${i > 0 && i < list.length - 1 ? button("down", "↓", s, "", this.t("Posunout dolů", "Move down") + " · " + this.title(s)) : ""}</div></div>`,
      )
      .join("");
  }
  save(form) {
    const data = Object.fromEntries(form);
    if ((this.preparing(this.editor.id) || (this.isReader(this.editor.id) &&
        this.data.sync?.writes === "profiles" && !this.data.detection.local_only)) && !["male","female"].includes(data.sex))
      return this.error("details");
    data.name = data.name.trim();
    data.initials = data.initials.toUpperCase();
    // A screen edit must not round an imported weight into a profile change.
    const original = this.editor.weight_kg;
    const entered = Number(data.weight_kg);
    data.weight_kg =
      this.editor.id && entered === Number(formWeight(original))
        ? original
        : entered;
    data.height_cm = Number(data.height_cm);
    data.screens = this.editor.screens;
    const id = this.editor.id;
    const sync = !!this.canSync() && (this.data.sync.writes === "profiles" ||
      Object.keys(data).every(k => k === "screens" || data[k] === this.editor[k]));
    this.load(this.needsPlan(id) ? "edit_reader" : id ? "edit" : "add", { ...(id ? { target: id } : {}), ...(this.preparing(id) ? {prepare_member:true} : {}), data, sync });
  }
  confirmChange(count) {
    return confirm(
      this.t(
        `Nahradit návrh v HA ze zálohy? Počet profilů po obnově bude ${count}. Původní návrh se před změnou zálohuje. Do váhy se nic neodešle.`,
        `Restore ${count} ${count === 1 ? "profile" : "profiles"} to the HA draft? The current draft will be backed up before it changes. Nothing will be sent to the scale.`,
      ),
    );
  }
  async importFile(file) {
    if (!file) return;
    const input = this.shadowRoot.querySelector("#upload");
    input.value = "";
    try {
      if (file.size > 65536) throw Error();
      const data = JSON.parse(await file.text());
      if (
        data.format !== FORMAT ||
        !Array.isArray(data.profiles) ||
        data.profiles.length > 8
      )
        throw Error();
      if (this.confirmChange(data.profiles.length))
        await this.load("import", { data });
    } catch {
      this.error("invalid");
    }
  }
  stopSetupChecks() {
    this.scanRun++;
    clearTimeout(this.checkTimer);
    clearTimeout(this.findTimer);
    this.checkRun++;
    this.readingCheck = null;
  }
  disconnectedCallback() {
    this.shadowRoot.querySelector(".key-dialog")?.close();
    this.lockHttpKey();
    clearTimeout(this.syncTimer);
    this.stopSetupChecks();
    clearTimeout(this.learnTimer);
    for (const field of this.shadowRoot.querySelectorAll(
      "#start-key,#start-access,#association",
    ))
      field.value = "";
    clearTimeout(this.labTimer);
    for (const field of this.shadowRoot.querySelectorAll(
      "#lab-access, #lab-pin",
    )) {
      field.value = "";
      field.disabled = false;
    }
    clearTimeout(this.poll);
    this.stopDiagnostics();
  }
  connectedCallback() {
    this.watchProfiles();
    if (this.tab === "device" && this.data?.linked && !this.deviceBusy) {
      this.deviceRequest("status");
      this.readDiagnostics();
    }
  }
  async deviceRequest(action, extra = {}) {
    if (this.deviceBusy) return;
    clearTimeout(this.poll);
    this.deviceBusy = true;
    const revision = this.data.revision;
    try {
      const answer = await this.callWS({
        type: "withings_local_manager/device",
        action,
        revision,
        ...extra,
      });
      if (
        this.tab !== "device" ||
        !this.isConnected ||
        this.data.revision !== revision
      )
        return;
      const entering =
        answer.pair === "pin" &&
        this.device?.pair === "pin" &&
        action === "status" &&
        this.shadowRoot.querySelector("#pin");
      if (!answer.key_source && this.device?.key_source)
        answer.key_source = this.device.key_source;
      if (answer.key_backup === undefined && this.device?.key_backup !== undefined)
        answer.key_backup = this.device.key_backup;
      this.device = answer;
      if (!entering) this.render();
      if (
        ["pairing", "pin", "verifying"].includes(answer.pair) ||
        (!answer.token &&
          [
            "queued",
            "sending",
            "retry",
            "handoff",
            "profiles_queued",
            "profiles_received",
            "screens_retry",
          ].includes(answer.status))
      ) {
        this.poll = setTimeout(() => this.deviceRequest("status"), 2000);
      }
    } catch (error) {
      if (this.tab === "device") {
        this.device = null;
        this.render();
        this.error(error.code);
      }
    } finally {
      this.deviceBusy = false;
    }
  }
  profileDiff(profile, before) {
    const t = this.t.bind(this);
    const labels = {
      name: t("Jméno", "Name"),
      initials: t("Iniciály", "Initials"),
      height_cm: t("Výška", "Height"),
      weight_kg: t("Orientační hmotnost", "Reference weight"),
      birth_date: t("Datum narození", "Birth date"),
      sex: t("Pohlaví", "Sex"),
    };
    const format = (key, value) => {
      if (key === "weight_kg") return this.weight(value) + " kg";
      if (key === "height_cm") return value.toLocaleString(this.locale) + " cm";
      if (key === "sex")
        return value === "female"
          ? t("Žena", "Female")
          : value === "male"
            ? t("Muž", "Male")
            : "—";
      return value || "—";
    };
    return Object.keys(labels)
      .filter((key) => Object.hasOwn(before || {}, key))
      .map(
        (key) =>
          `<div class="chip">${labels[key]} · ${esc(format(key, before[key]))} → <strong>${esc(format(key, profile[key]))}</strong></div>`,
      )
      .join("");
  }
  stopDiagnostics() {
    clearTimeout(this.statsTimer);
    this.statsRequest = null;
  }
  async readDiagnostics() {
    this.stopDiagnostics();
    if (!this.isConnected || this.tab !== "device") return;
    const request = (this.statsRequest = {});
    let data;
    try {
      data = await this.callWS({
        type: "withings_local_manager/device",
        action: "diagnostics",
      });
    } catch {
      data = { state: "offline" };
    }
    if (
      this.statsRequest !== request ||
      !this.isConnected ||
      this.tab !== "device"
    )
      return;
    this.stats = data;
    // Keep the disclosure, PIN, review checkboxes and key entry untouched.
    const { overview, detail } = this.health();
    const box = this.shadowRoot.getElementById("transfer-health");
    if (box) {
      box.innerHTML = overview;
      this.shadowRoot.getElementById("transfer-detail").innerHTML = detail;
      this.shadowRoot.getElementById("diagnostics").hidden = !detail;
    }
    this.statsTimer = setTimeout(() => this.readDiagnostics(), 10000);
  }
  health() {
    const t = this.t.bind(this),
      data = this.stats,
      d = data?.transfer;
    const title = t("Přenosy z váhy", "Scale transfers");
    const at = (seconds) =>
      seconds
        ? new Date(seconds * 1000).toLocaleString(
            this.lang === "cs" ? "cs-CZ" : "en-GB",
            {
              day: "numeric",
              month: "short",
              hour: "2-digit",
              minute: "2-digit",
              second: "2-digit",
            },
          )
        : "—";
    if (!d) {
      const notice = !data
        ? t("Načítám diagnostiku…", "Loading diagnostics…")
        : data.state === "legacy"
          ? t(
              "Pro diagnostiku aktualizuj firmware proxy.",
              "Update the proxy firmware to enable diagnostics.",
            )
          : data.state === "invalid"
            ? t("Neplatná odpověď proxy.", "Invalid proxy response.")
            : t(
                "Proxy není dostupná. Spojení znovu ověřím za 10 sekund.",
                "Proxy unavailable. Checking again in 10 seconds.",
              );
      return { overview: `<h2>${title}</h2><p class="hint">${notice}</p>`, detail: "" };
    }
    const phases = {
      idle: t("Čekám na váhu", "Waiting for scale"),
      connecting: t("Připojování", "Connecting"),
      security: t("Šifrování spojení", "Securing link"),
      subscribe: t("Odběr oznámení", "Subscribing"),
      identify: t("Ověření váhy", "Identifying scale"),
      count: t("Počet záznamů", "Reading count"),
      read: t("Čtení měření", "Reading measurements"),
      settings: t("Přenos nastavení", "Sending settings"),
      sync: t("Dokončování", "Finishing"),
      complete: t("Přenos dokončen", "Transfer complete"),
      failed: t("Přenos se nezdařil", "Transfer failed"),
    };
    const errors = {
      timeout: t("Vypršel čas", "Timed out"),
      security: t("Chyba zabezpečení", "Security error"),
      incomplete: t("Neúplný seznam", "Incomplete list"),
      busy: t("Váha je zaneprázdněná", "Scale busy"),
      full: t("Plná fronta", "Queue full"),
      link: t("Ztráta spojení", "Connection lost"),
      protocol: t("Chyba komunikace", "Communication error"),
    };
    const issues = {
      incompatible: t(
        "Verze firmwaru nebo nastavená váha neodpovídá správci.",
        "Firmware or configured scale is incompatible with the manager.",
      ),
      waiting: t(
        "Čekám na první kontrolu fronty.",
        "Waiting for first queue check.",
      ),
      receiving: t("HA zpracovává historii.", "HA is processing history."),
      disabled: t("Historie je vypnutá.", "History is disabled."),
      roster: t(
        "Neznámé ID osoby. Zkontroluj propojení profilů.",
        "Unknown user ID. Check profile bindings.",
      ),
      proxy: t("HA nedokázal načíst frontu.", "HA could not read the queue."),
      invalid: t("Neplatná dávka měření.", "Invalid measurement batch."),
      storage: t(
        "HA neověřil uložení. Data zůstala ve frontě.",
        "HA could not verify storage. Data remains queued.",
      ),
      ack: t(
        "Chybí potvrzení proxy. Opakování nevytvoří duplicity.",
        "Proxy acknowledgement missing. Replays are deduplicated.",
      ),
    };
    const storage = {
      ram: t("Pouze RAM", "RAM only"),
      flash: t("Záloha v ESP32", "ESP32 backup"),
      error: t("Chyba zálohy", "Backup error"),
      off: t("Vypnuto", "Disabled"),
    };
    const metrics = (rows) =>
      `<dl>${rows
        .map(([k, v]) => `<div><dt>${k}</dt><dd>${esc(v)}</dd></div>`)
        .join("")}</dl>`;
    const saved = data.last_reading;
    const result = saved?.kind === "guest" ? t("Host", "Guest")
      : saved?.kind === "archived" ? t("Archivovaný profil", "Archived profile")
      : this.pulseBadge(saved?.pulse);
    const reading = d.phase === "complete" && !d.queued && data.problem === "none" && saved
      ? `<div class="row"><small>${t("Poslední uložené vážení", "Latest saved weighing")} · ${at(saved.at)}</small>${result}</div>`
      : "";
    const overview = `<div class="row"><h2>${title}</h2><span class="chip ${esc(d.phase)}">${phases[d.phase]}</span></div>
      ${metrics([
        [t("Poslední úspěšný přenos", "Last successful transfer"), at(d.success)],
        [t("Fronta měření", "Reading queue"), d.queued ? d.queued + " / " + d.capacity : t("Prázdná", "Empty")],
        [t("Signál Bluetooth", "Bluetooth signal"), d.rssi ? d.rssi + " dBm" : "—"],
      ])}
      ${reading}
      ${data.pending_pulses ? `<p class="hint">${t("Tep čeká na hmotnost", "Heart rate awaiting weight")} · ${esc(data.pending_pulses)}</p>` : ""}
      ${d.phase === "failed" ? `<p class="warn">${phases[d.error_phase]} · ${errors[d.error]}. ${t("Z tohoto pokusu nelze posoudit tep.", "This attempt cannot confirm heart rate.")}</p>` : ""}
      ${data.routes === false ? `<p class="warn">${t("Proxy zatím nepotvrdila profily.", "Waiting for proxy profile confirmation.")}</p>` : ""}
      ${d.storage === "error" ? `<p class="warn">${t("Záloha ve flash není spolehlivá. Nech proxy zapnutou, dokud HA frontu nepřevezme.", "Flash backup unavailable. Keep the proxy powered until HA drains the queue.")}</p>` : ""}
      ${issues[data.problem] ? `<p class="warn">${issues[data.problem]}</p>` : ""}`;
    const detail = `${metrics([
        [t("Úspěšné přenosy", "Successful transfers"), d.ok],
        [t("Neúspěšné přenosy", "Failed transfers"), d.failed],
        [t("Opakované pokusy", "Retries"), d.retries],
        [t("Poslední kontakt", "Last contact"), at(d.seen)],
        [t("Skupiny dat", "Data groups"), d.groups + " / " + d.expected],
        [
          t("Délka přenosu", "Duration"),
          d.ms
            ? (d.ms / 1000).toLocaleString(this.lang, {
                maximumFractionDigits: 1,
              }) + " s"
            : "—",
        ],
      ])}
      <p class="hint">${t("Údaje od restartu proxy. Skupiny dat mohou zahrnovat i starší měření.", "Since proxy restart. Data groups can include older readings.")}</p>
      ${d.failed ? `<p class="warn">${t("Poslední chyba", "Last failure")} · ${at(d.failure)} · ${phases[d.error_phase]} · ${errors[d.error]}</p>` : ""}
      <h3>${t("Uložení v Home Assistantu", "Home Assistant storage")}</h3>
      ${metrics([
        [t("Kapacita fronty", "Queue capacity"), d.capacity],
        [t("Konflikty hmotnosti v proxy", "Weight conflicts on proxy"), d.conflicts ?? "—"],
        [t("Konflikty hmotnosti v HA", "Weight conflicts in HA"), data.conflicts ?? "—"],
        [t("Ochrana fronty", "Queue protection"), storage[d.storage]],
        [
          t("Profily v proxy", "Proxy profiles"),
          data.routes == null
            ? "—"
            : data.routes
              ? t("Potvrzeno", "Confirmed")
              : t("Čeká na potvrzení", "Awaiting confirmation"),
        ],
        [t("Obnoveno po restartu", "Restored on boot"), d.restored],
        [t("Poslední potvrzení", "Last acknowledgement"), at(data.last_ack)],
        [t("Poslední uložení", "Last save"), at(data.last_saved)],
        [
          t("Nová vážení při uložení", "New readings at last save"),
          data.last_saved ? data.last_added : "—",
        ],
      ])}
      <p class="hint">${t("Časy uložení a potvrzení platí od načtení integrace. Aktualizace každých 10 sekund.", "Save and acknowledgement times cover this integration session. Refreshes every 10 seconds.")}</p>`;
    return { overview, detail };
  }
  devicePage() {
    const t = this.t.bind(this),
      dev = this.device;
    const refresh = button(
      "dev-status",
      t("Ověřit spojení", "Check connection"),
    );
    const { overview, detail } = this.health();
    const diagnostics = `<section class="health">
      <div id="transfer-health" class="overview">${overview}</div>
      <details class="fold" id="diagnostics" ${detail ? "" : "hidden"} ${this.shadowRoot.getElementById("diagnostics")?.open ? "open" : ""}>
        <summary>${t("Podrobná diagnostika", "Detailed diagnostics")}</summary><div id="transfer-detail">${detail}</div>
      </details></section>`;
    const settings = button("setup", t("Nastavení připojení", "Connection settings"), "", "more");
    if (!dev) return `<section>${refresh}${settings}</section>${diagnostics}`;
    const messages = {
      seed: t(
        "Výchozí stav pochází z místní zálohy. Aktuální obsah váhy nebyl načten.",
        "The baseline comes from a local backup. Live scale settings have not been read.",
      ),
      rejected: t(
        "Proxy odmítla požadavek před přenosem. Ověř spojení a nastavení.",
        "The proxy rejected the request before transfer. Check the connection and settings.",
      ),
      queued: dev.durable
        ? t(
            "Obrazovky čekají na další vážení známé osoby. Čekání nemá časový limit. Další uložení může nahradit čekající seznam.",
            "Screen settings will wait for the next recognized weigh-in without a time limit. A new save can replace the queued settings.",
          )
        : t(
            "Čekám nejvýše 3 minuty na vážení známé osoby. Telefonu vypni Bluetooth.",
            "Waiting up to 3 minutes for a recognized user to weigh in. Turn off Bluetooth on the phone.",
          ),
      profiles_queued: t(
        "Profily čekají v proxy na nové vážení známé osoby. Do zahájení přenosu můžeš čekání zrušit.",
        "Profiles are queued on the proxy for a new recognized weigh-in. You can cancel before the transfer starts.",
      ),
      profiles_received: t(
        "Váha potvrdila profily. Čekám na potvrzení obrazovek.",
        "The scale acknowledged the profiles. Waiting for the screen acknowledgement.",
      ),
      screens_retry: t(
        "Profily jsou potvrzené. Při dalším vážení proxy zopakuje pouze přenos obrazovek.",
        "Profiles acknowledged. Only the screen list will be retried at the next recognized weigh-in.",
      ),
      partial: t(
        "Váha potvrdila profily. Přenos obrazovek se nedokončil.",
        "The scale acknowledged the profiles. Screen transfer was incomplete.",
      ),
      sending: t(
        "Přenáším změny. Vyčkej na potvrzení váhy.",
        "Transferring settings. Waiting for the scale to acknowledge them.",
      ),
      handoff: t(
        "Předchozí přenos už začal. Nový seznam čeká v HA na jeho dokončení.",
        "The previous transfer has started. HA will queue the new list once it finishes.",
      ),
      retry: t(
        "Chybí potvrzení váhy. Při dalším vážení známé osoby proxy znovu pošle celý potvrzený seznam obrazovek.",
        "No acknowledgement from the scale. The full approved screen list will be sent again at the next recognized weigh-in.",
      ),
      stopped: t(
        "Další pokusy jsou zrušené. Předchozí pokus mohl obrazovky změnit.",
        "Retries cancelled. A previous attempt may have changed the screens.",
      ),
      refused: t(
        "Váha vrátila chybu. Další pokusy jsou zastavené. Zkontroluj obrazovky.",
        "The scale returned an error. Retries stopped. Check the screens.",
      ),
      ack: dev.changed ? t("Návrh v HA obsahuje neodeslané změny.", "The HA draft has unsent changes.") : t(
        "Váha potvrdila příjem. Výsledek ověř při dalším vážení.",
        "The scale acknowledged receipt. Verify the result at the next weigh-in.",
      ),
      expired: t(
        "Čas vypršel bez zápisu.",
        "The request expired before writing.",
      ),
      cancelled: t(
        "Přenos byl před odesláním zrušen.",
        "Cancelled before writing.",
      ),
      mismatch: t(
        "Chybí nové vážení známé osoby, nesouhlasí čas nebo firmware. Nic se neodeslalo.",
        "No fresh reading from a known user, clock mismatch or unsupported firmware. Nothing sent.",
      ),
      uncertain: t(
        "Výsledek není jistý. Přenos se nebude opakovat. Zkontroluj váhu a spojení.",
        "Outcome uncertain. No retry will be made. Check the scale and connection.",
      ),
    };
    const pairing = {
      idle: t(
        "Pokud přenos funguje, párování přeskoč. Jinak vypni Bluetooth telefonu a zvol Spárovat váhu. Podrž tlačítko váhy asi tři sekundy do „Open Withings App“ a pusť ho. Váhu neresetuj.",
        "Skip pairing if transfers work. Otherwise turn off phone Bluetooth and choose Pair scale. Hold the scale button for about three seconds until ‘Open Withings App’ and release. Do not reset the scale.",
      ),
      pairing: t(
        "Na váze podrž tlačítko do „Open Withings App“ a pusť ho. Čekám na PIN nejvýše 90 sekund.",
        "Hold the scale button until “Open Withings App” appears, then release it. Waiting up to 90 seconds for a PIN.",
      ),
      verifying: t(
        "Čekám na potvrzení váhy.",
        "Waiting for the scale to confirm.",
      ),
      pair_cancelled: t("Párování zrušeno.", "Pairing cancelled."),
      paired: t(
        "Váha potvrdila dokončení párování.",
        "The scale confirmed pairing.",
      ),
      pair_failed: t(
        "Párování se nepotvrdilo. Zkontroluj displej váhy.",
        "Pairing was not confirmed. Check the scale display.",
      ),
      pin: t(
        "Zadej šest číslic z displeje váhy.",
        "Enter the six digits on the scale display.",
      ),
    };
    const active = ["pin", "pairing", "verifying"].includes(dev.pair);
    const canSend =
      dev.writes === "profiles" ||
      (dev.writes === "screens" && dev.screens_only);
    const access =
      dev.writes === "profiles"
        ? t("Profily a obrazovky", "Profiles and screens")
        : dev.writes === "screens"
          ? t("Jen obrazovky", "Screens only")
          : t("Pouze čtení", "Read only");
    const review = dev.token
      ? (dev.review_profiles || this.data.profiles)
          .map(
            (p, i) =>
              `<div class="screen"><strong>${esc(p.initials)} · ${esc(dev.names?.[i] || p.name)}</strong>
       ${this.profileDiff(p, dev.old_values?.[i])}
       ${dev.mode === "profiles" ? `<div class="hint">${esc(p.height_cm)} cm · ${esc(this.weight(p.weight_kg))} kg · ${esc(p.birth_date || "—")} · ${esc(p.sex === "female" ? t("Žena", "Female") : p.sex === "male" ? t("Muž", "Male") : "—")}</div>` : ""}
       <div>${p.screens.map((key, index) => `<span class="chip">${index + 1}. ${this.title(key)}</span>`).join("")}</div></div>`,
          )
          .join("")
      : "";
    const list = ["added", "edited", "removed"]
      .map((k, i) =>
        dev.changes[k].length
          ? `<p>${[t("Přidat", "Add"), t("Změnit", "Edit"), t("Odebrat", "Remove")][i]} · ${dev.changes[k].map(esc).join(", ")}</p>`
          : "",
      )
      .join("");
    const synced = dev.status === "ack" && !dev.changed && !dev.ticket && !dev.token && !dev.recovery && !dev.screens_unconfirmed;
    const transfer = synced
      ? `<section class="summary-line"><strong>${t("Nastavení váhy", "Scale settings")}</strong><span class="sync green">${t("Váha potvrdila příjem", "Scale acknowledged")}</span><span class="chip">${access}</span></section>`
      : `<section><h2>${t("Přenos do váhy", "Send to scale")}</h2>
    <span class="chip">${access}</span>
    <p class="hint">${dev.recovery ? t("Výsledek zápisu osob není jistý. Po kontrole váhy můžeš znovu potvrdit původní seznam. Novější úpravy návrhu se neodešlou.", "Profile delivery is uncertain. After checking the scale you can review and resend the original list. Later draft edits will stay local.") : esc(messages[dev.status] || dev.status)}</p>
    ${
      dev.ticket &&
      ["queued", "retry", "profiles_queued", "screens_retry"].includes(
        dev.status,
      ) &&
      !dev.token
        ? button(
            "dev-cancel",
            ["retry", "screens_retry"].includes(dev.status)
              ? t("Zastavit opakování", "Stop retries")
              : t("Zrušit čekání", "Cancel transfer"),
          )
        : ""
    }
    ${dev.screens_unconfirmed ? `<p class="error">${t("Obrazovky nejsou ověřené. Zkontroluj seznam a potvrď jejich přenos.", "Screen settings are unconfirmed. Review the list and confirm the screen transfer.")}</p>` : ""}
    ${
      dev.ticket && !dev.recovery && !(dev.replace && dev.changed)
        ? ""
        : !dev.changed
          ? t(
              "Návrh odpovídá poslednímu známému seznamu.",
              "Draft matches the last known list.",
            )
          : `<strong>${dev.recovery ? t("Původní seznam", "Original list") : this.data.profiles.length + " " + t("profilů", "profiles")} · ${dev.changes.screens} ${t("obrazovek", "screens")}</strong>${list}
      ${
        !canSend
          ? `<p class="hint">${t("Úpravy zůstanou v HA. Proxy nepovoluje odeslání těchto změn.", "Edits stay in HA. The proxy does not permit sending these changes.")}</p>`
          : dev.token
            ? `${review}<p class="error">${dev.mode === "screens" ? t("Odešle se celý seznam obrazovek. Profily se nezmění.", "Replace all screen preferences. Profiles stay unchanged.") : t("Odešle se celý seznam osob a obrazovek včetně všech uvedených změn.", "Replace the complete roster and screen preferences with the proposed settings.")}</p>
      ${dev.durable && dev.mode === "screens" ? `<p>${t("Po potvrzení bude čekat jen tento seznam. Pokud nepřijde potvrzení příjmu, proxy přenos zopakuje při dalším vážení známé osoby.", "Only this list will remain queued. If the acknowledgement is lost, the proxy will retry at the next recognized weigh-in.")}</p>` : ""}
      ${dev.profile_queue && !dev.initial ? `<p class="hint">${t("Před odesláním HA uloží poslední známý seznam. Proxy počká na vážení bez časového limitu. Nepotvrzený zápis osob se automaticky neopakuje.", "HA saves the last known list before sending. The proxy waits for a weigh-in without a deadline. An unacknowledged roster is never replayed automatically.")}</p>` : ""}
      ${dev.initial ? `<label>${t("Kolik uživatelů má váha celkem?", "How many users are on the scale?")}<input type="number" id="member-count" min="1" max="8" step="1" required></label>
      <p class="hint">${t("Váha neumí potvrdit úplnost seznamu. Původní nastavení nelze z vážení obnovit. Po potvrzení profilů i obrazovek HA uloží první úplnou zálohu.", "The scale cannot verify the roster. Weigh-ins cannot restore the original settings. HA saves a first full backup after both profiles and screens are acknowledged.")}</p>` : ""}
      ${dev.adopting ? `<p class="error">${t("Převzít správu", "Take over management")} · ${dev.adopting.map(esc).join(", ")}<br>
      ${t("ID, historie a senzory zůstanou stejné. Osobní údaje i obrazovky těchto profilů se nahradí návrhem z HA. Chybějící osoba by byla z váhy odstraněna.", "IDs, history and sensors stay the same. HA will replace the personal details and screens of these profiles. Anyone missing from the list would be removed from the scale.")}</p>`
      : dev.changes.added.length ? `<p class="hint">${t("Senzory správce se vytvoří po potvrzení profilu. Samostatné senzory ESPHome vyžadují vlastní nastavení.", "Manager sensors appear after acknowledgement. Separate ESPHome sensors require configuration.")}</p>` : ""}
      ${dev.changes.removed.length ? `<p class="error"><label><input id="remove-confirmed" type="checkbox">${t("Souhlasím s odebráním z váhy", "Remove from the scale")} · ${dev.changes.removed.map(esc).join(", ")}</label></p>` : ""}
      ${dev.recovery ? `<p class="error"><label><input id="retry-confirmed" type="checkbox">${t("Zkontroloval jsem váhu a chci znovu odeslat tento původní seznam.", "I checked the scale and want to resend this original list.")}</label></p>` : ""}
      <label><input id="reviewed" type="checkbox">${dev.adopting
        ? t("Na seznamu jsou všichni uživatelé váhy. Ověřil jsem jejich údaje a souhlasím s převzetím správy.", "Everyone on the scale is listed. I verified the details and agree to take over management.")
        : t("Ověřil jsem všechny profily. Od poslední zálohy ani přenosu se ve Withings nic nezměnilo.", "I reviewed all profiles and no other app has changed them since the last backup or transfer.")}</label>
      <div class="actions end">${button("dev-send", t("Potvrdit a odeslat", "Confirm and send"), "", "primary")}${button("dev-status", t("Zpět", "Back"))}</div>`
            : active
              ? ""
              : button(
                  "dev-preview",
                  t("Zkontrolovat změny", "Review changes"),
                  "",
                  "primary",
                )
      }`
    }</section>`;
    const pair = `<p class="hint">${dev.key_source === "missing" ? t("Nejdřív ulož asociační klíč do ESP32.", "Save the association key to ESP32 first.") : dev.can_pair ? esc(pairing[dev.pair] || dev.pair) : t("Párování je v proxy vypnuté.", "Pairing is disabled on this proxy.")}</p>
    ${
      !dev.can_pair
        ? ""
        : dev.pair === "pin"
          ? `<label>PIN<input type="password" id="pin" maxlength="6" inputmode="numeric" autocomplete="off"></label><div class="end">${button("dev-pin", t("Potvrdit PIN", "Submit PIN"), "", "primary")}</div>`
          : !active && !dev.ticket && dev.key_source !== "missing"
            ? button("dev-pair", t("Spárovat váhu", "Pair scale"))
            : ""
    }${dev.provision && dev.key_source === "stored" && dev.can_pair && !active && dev.pair !== "pin" && !dev.ticket ? button("dev-provision", t("Zapsat klíč do váhy", "Write key to scale")) : ""}${dev.can_pair && ["pairing", "pin"].includes(dev.pair) ? button("dev-stop_pair", t("Zrušit párování", "Cancel pairing")) : ""}`;
    const guided = this.firstReader;
    const missingBond = guided && dev.scale?.bond === "missing" && ["stored", "firmware"].includes(dev.key_source);
    return `<div class="row"><h2>${esc(dev.node)}</h2>${refresh}</div>
      ${dev.compatibility === "compatible" ? "" : this.versionNotice(dev)}
      ${guided ? this.deviceGuide(dev) : diagnostics + transfer}
      <section class="tools">${this.associationForm(dev, active)}
        ${this.fold("pairing", t("Párování Bluetooth", "Bluetooth pairing"), pair, active || missingBond || dev.pair === "pair_failed")}
        ${settings}
      </section>${guided ? diagnostics + transfer : ""}`;
  }
  lockHttpKey() {
    const trust = this.shadowRoot.getElementById("trust-http");
    if (!trust) return;
    trust.checked = false;
    const input = this.shadowRoot.getElementById("association");
    input.disabled = true;
    input.value = "";
    this.shadowRoot.getElementById("key-entry").hidden = true;
  }
  httpWarning() {
    const t = this.t.bind(this);
    return `<div class="http-warning">
      <strong><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <path d="M10.3 4a2 2 0 0 1 3.4 0l8 14a2 2 0 0 1-1.7 3H4a2 2 0 0 1-1.7-3Z M12 9v4 M12 17h.01"/>
      </svg>${t("Připojení přes HTTP", "Connected over HTTP")}</strong>
      <p id="http-risk">${t(
        "Panel klíč před odesláním zašifruje. Přes HTTP ale může někdo v síti stránku změnit a klíč při zadávání získat. Pokud můžeš, použij HTTPS.",
        "The panel encrypts the key before sending it. Over HTTP, someone on the network could change this page and capture the key as you enter it. Use HTTPS if possible.",
      )}</p>
      <label><input id="trust-http" type="checkbox" autocomplete="off" aria-describedby="http-risk" aria-controls="key-entry">${t(
        "Důvěřuji této síti a chci pokračovat přes HTTP",
        "I trust this network and want to continue over HTTP",
      )}</label>
    </div>`;
  }
  associationForm(dev, active) {
    const t = this.t.bind(this);
    const source = dev.key_source;
    if (!source) return "";
    const labels = {
      unsupported: t("Tato verze proxy nepodporuje změnu klíče. Nejprve nahraj firmware 0.15.0 nebo novější.", "Update the proxy to 0.15.0 or later to change the key."),
      disabled: t("V ESPHome povol allow_key_update a jednou nahraj firmware.", "Enable allow_key_update in ESPHome and install the firmware once."),
      missing: t("Klíč zatím chybí", "Key required"),
      firmware: t("Používá se klíč z firmwaru", "Using the firmware key"),
      stored: t("Klíč uložený v ESP32", "Key stored on ESP32"),
      storage_error: t("Uložený klíč nelze načíst. Ověř nastavení uzlu a zadej klíč znovu.", "Could not load the saved key. Check node configuration and enter the key again."),
    };
    const enabled = ["stored", "missing", "firmware", "storage_error"].includes(source);
    const locked = active || dev.ticket || dev.token || dev.screens_unconfirmed;
    const canRestore = dev.key_backup && ["missing", "storage_error"].includes(source);
    let body = "";
    if (enabled && locked)
      body = t("Nejdřív dokonči párování nebo přenos nastavení.", "Finish pairing or the settings transfer first.");
    else if (enabled && !canRestore && !this.canSealKey())
      body = t("Pro zadání klíče otevři Home Assistant přes HTTPS.", "Open Home Assistant over HTTPS to enter the key.");
    else if (enabled) {
      const http = location.protocol === "http:";
      const restore = canRestore
        ? `<p class="hint" role="status">${t("HA má zálohu klíče. Obnov ho do tohoto ESP32 bez nového párování.", "HA holds a backup of the key. Restore it to this ESP32 without re-pairing.")}</p>
        <div class="end">${button("restore-association", t("Obnovit klíč z HA", "Restore key from HA"), "", "primary")}</div>`
        : "";
      const entry = this.canSealKey()
        ? `${http ? this.httpWarning() : ""}
        <div id="key-entry" ${http ? "hidden" : ""}>
        <p class="hint">${dev.provision
          ? t("Tovární váha: vygeneruj nový klíč a ulož do ESP32. Klíč se zazálohuje v HA. Nikdy na aktivované váze.", "Factory scale: generate a new key and save it to ESP32. HA keeps a backup. Never on an activated scale.")
          : t("Zadej stávající klíč aktivované váhy. Změní se pouze klíč v ESP32. Správnost ověř novým vážením.", "Enter the existing key of an activated scale. Only the ESP32 will change. Verify with a new weigh-in.")}</p>
        <p class="hint" id="key-backup" role="status" hidden>${t("Klíč se uloží i v HA a půjde obnovit na nové ESP. Pro jistotu si ho můžeš poznamenat.", "The key is also saved in HA and can be restored to a new ESP. You may note it down as an extra backup.")}</p>
        <label>${t("Asociační klíč váhy (32 znaků)", "Scale association key (32 characters)")}<input type="password" id="association" ${http ? "disabled" : ""} autocomplete="off" spellcheck="false" autocapitalize="off"></label>
        <div class="end">${dev.provision ? button("generate-key", t("Vygenerovat nový klíč", "Generate new key")) : ""}${button("save-association", t("Uložit do ESP32", "Save to ESP32"), "", "primary")}</div></div>`
        : "";
      body = `${restore}${entry}`;
    }
    return this.fold("scale-key", t("Asociační klíč", "Association key"),
      `<p class="hint" role="status">${esc(labels[source] || "")}</p>${body}`,
      source === "missing" || source === "storage_error");
  }
  confirmAssociation(dev) {
    const t = this.t.bind(this);
    const dialog = document.createElement("dialog");
    dialog.className = "key-dialog";
    dialog.setAttribute("aria-labelledby", "key-title");
    dialog.setAttribute("aria-describedby", "key-target key-detail");
    const detail = dev.key_source === "firmware"
      ? t("ESP32 začne používat nový klíč. Původní klíč zůstane ve firmwaru jako záloha.",
          "ESP32 will use the new key. The firmware key will remain as a fallback.")
      : dev.key_source === "missing"
        ? t("ESP32 použije tento klíč k připojení k váze.",
            "ESP32 will use this key to connect to the scale.")
        : t("Nový klíč nahradí klíč uložený v paměti ESP32.",
            "The new key will replace the one stored on ESP32.");
    dialog.innerHTML = `
      <div class="heading">
        <span class="key-icon" aria-hidden="true">
          <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
            <circle cx="8" cy="15.5" r="5.5"/><path d="M12 11.6 21 2.6m-2.5 2.5 3 3m-6-0.1 2.2 2.2"/>
          </svg>
        </span>
        <h2 id="key-title">${t("Uložit asociační klíč?", "Save association key?")}</h2>
      </div>
      <div class="target" id="key-target"><small>${t("Cílová proxy", "Target proxy")}</small><b>${esc(dev.node)}${this.scale ? " · " + esc(this.scale) : ""}</b></div>
      <p id="key-detail">${detail} ${t("Nastavení váhy se nezmění.", "Scale settings will stay the same.")}</p>
      <div class="actions">
        <button type="button" class="cancel" autofocus>${t("Zrušit", "Cancel")}</button>
        <button type="button" class="primary">${t("Uložit do ESP32", "Save to ESP32")}</button>
      </div>`;
    this.shadowRoot.append(dialog);
    return new Promise((resolve) => {
      dialog.onclose = () => {
        dialog.remove();
        resolve(dialog.returnValue === "save");
      };
      dialog.querySelector(".cancel").onclick = () => dialog.close();
      dialog.querySelector(".primary").onclick = () => dialog.close("save");
      dialog.showModal();
    });
  }
  canSealKey() {
    return !!(window.isSecureContext && window.crypto?.subtle) ||
      (location.protocol === "http:" && typeof window.crypto?.getRandomValues === "function" &&
        typeof sealHttpKey === "function");
  }
  async sealKey(spki, raw) {
    try {
      if (!window.isSecureContext || !window.crypto?.subtle) {
        if (location.protocol !== "http:") throw new Error();
        return sealHttpKey(spki, raw);
      }
      const algorithm = {name: "RSA-OAEP", hash: "SHA-256"};
      const pub = await crypto.subtle.importKey("spki", Uint8Array.from(atob(spki), c => c.charCodeAt(0)), algorithm, false, ["encrypt"]);
      const sealed = await crypto.subtle.encrypt(algorithm, pub, raw);
      return btoa(String.fromCharCode(...new Uint8Array(sealed)));
    } catch {
      throw Object.assign(new Error(), {code: "key_encryption"});
    }
  }
  async saveAssociation() {
    const input = this.shadowRoot.getElementById("association");
    const trust = this.shadowRoot.getElementById("trust-http");
    if (!input || input.disabled || this.deviceBusy || !this.canSealKey()) return;
    if (location.protocol === "http:" && !trust?.checked) return;
    if (!/^[!-~]{32}$/.test(input.value)) {
      input.value = "";
      return this.error("key_format");
    }
    const dev = this.device;
    const raw = new TextEncoder().encode(input.value);
    input.value = "";
    this.lockHttpKey();
    trust?.focus({preventScroll: true});
    this.busy = this.deviceBusy = true;
    const req = {type: "withings_local_manager/association", node: dev.node, revision: this.data.revision};
    try {
      if (!(await this.confirmAssociation(dev))) return;
      if (!input.isConnected || this.tab !== "device" || this.device !== dev ||
          this.data.revision !== req.revision || dev.node !== req.node) return;
      const offer = await this.callWS({...req, action: "prepare"});
      const envelope = await this.sealKey(offer.public, raw);
      raw.fill(0);
      if (!this.isConnected || this.tab !== "device" || this.device !== dev) return;
      const result = await this.callWS({
        ...req, action: "save", confirmed: true, token: offer.token,
        envelope,
      });
      if (result.source !== "stored") return this.error("key_storage");
      dev.key_source = result.source;
      const fold = this.shadowRoot.getElementById("scale-key");
      if (this.firstReader && fold) fold.open = false;
      if (this.isConnected && this.tab === "device" && this.device === dev) this.render();
    } catch (error) {
      this.error(error.code || "key_storage");
    } finally {
      raw.fill(0);
      this.busy = this.deviceBusy = false;
    }
  }
  async restoreAssociation() {
    // Re-deliver the key HA already holds to a replaced or reset ESP. No key
    // entry, sealing or browser crypto is needed, so this also works over HTTP.
    const dev = this.device;
    if (!dev || this.deviceBusy) return;
    const t = this.t.bind(this);
    if (!confirm(t("Obnovit uložený klíč z HA do tohoto ESP32?", "Restore the saved key from HA to this ESP32?")))
      return;
    const req = {type: "withings_local_manager/association", node: dev.node, revision: this.data.revision};
    this.busy = this.deviceBusy = true;
    try {
      const result = await this.callWS({...req, action: "restore", confirmed: true});
      if (result.source !== "stored") return this.error("key_storage");
      dev.key_source = result.source;
      if (this.isConnected && this.tab === "device" && this.device === dev) this.render();
    } catch (error) {
      this.error(error.code || "key_storage");
    } finally {
      this.busy = this.deviceBusy = false;
    }
  }
  generateKey() {
    // Mint the key in the browser so the admin may note it before it is sealed,
    // stored on ESP32 and backed up in HA. Printable ASCII 33..126, as firmware.
    const input = this.shadowRoot.getElementById("association");
    if (!input || input.disabled || this.deviceBusy) return;
    const bytes = new Uint8Array(32);
    crypto.getRandomValues(bytes);
    input.value = Array.from(bytes, (b) => String.fromCharCode(33 + (b % 94))).join("");
    input.type = "text";
    const note = this.shadowRoot.getElementById("key-backup");
    if (note) note.hidden = false;
    input.focus();
  }
  deviceCommand(action) {
    if (this.deviceBusy) return;
    const t = this.t.bind(this);
    if (
      action === "provision" &&
      !confirm(
        t(
          "Zapsat nově vygenerovaný klíč do TOVÁRNÍ váhy? Nikdy na aktivované váze.",
          "Write the newly generated key to a FACTORY scale? Never on an activated scale.",
        ),
      )
    )
      return;
    if (
      action === "pair" &&
      !confirm(
        t(
          "Vypni Bluetooth telefonu. Spustit párování s již nastavenou váhou? Váhu neresetuj.",
          "Turn off Bluetooth on your phone. Pair with the activated scale? Do not reset the scale.",
        ),
      )
    )
      return;
    if (action === "pin") {
      const input = this.shadowRoot.querySelector("#pin");
      if (!/^[0-9]{6}$/.test(input.value)) return this.error("pin");
      const pin = input.value;
      input.value = "";
      return this.deviceRequest("pin", { pin });
    }
    if (action === "send") {
      if (
        !this.device?.token ||
        !this.shadowRoot.querySelector("#reviewed")?.checked
      )
        return this.error("review");
      const removal =
        this.shadowRoot.querySelector("#remove-confirmed")?.checked === true;
      if (this.device.changes.removed.length && !removal)
        return this.error("removal");
      const recovery =
        this.shadowRoot.querySelector("#retry-confirmed")?.checked === true;
      if (this.device.recovery && !recovery) return this.error("recovery");
      const count = this.shadowRoot.querySelector("#member-count")?.valueAsNumber;
      if (this.device.initial && count !== this.device.adopting.length)
        return this.error("member_count");
      return this.deviceRequest("send", {
        ...(this.device.initial ? {member_count:count} : {}),
        target: this.device.token,
        confirmed: true,
        ...(this.device.adopting ? {confirm_adoption: true} : {}),
        confirm_removal: removal,
        confirm_recovery: recovery,
      });
    }
    if (action === "cancel")
      return this.deviceRequest("cancel", { target: this.device.ticket });
    return this.deviceRequest(action);
  }
  command(cmd, id) {
    if (cmd === "guide-start") return this.command("setup");
    if (cmd === "guide-device") return this.command("device");
    if (cmd === "guide-profiles") return this.command("profiles");
    if (cmd === "recheck-users") return this.load("recheck_users", {confirmed: true});
    if (cmd.startsWith("found-")) return this.foundDialog(cmd, id);
    if (cmd === "people") {
      this.stopDiagnostics();
      clearTimeout(this.poll);
      clearTimeout(this.learnTimer);
      this.tab = "people";
      this.directory = this.readings = null;
      this.render();
      return this.peopleRequest("list");
    }
    if (cmd === "person-read" || cmd === "person-page")
      return this.peopleRequest("readings", cmd === "person-read" ? {person:id} : {person:this.readings.person, offset:Number(id)});
    if (cmd.startsWith("person-")) return this.personDialog(cmd.slice(7),id);
    if (cmd === "add-second") return this.addSecond(id);
    if ((cmd === "scale-one" || cmd === "scale-two") && this.selectScale) {
      if (this.deviceBusy || this.busy || this.editor) return;
      const next = cmd === "scale-two" ? this.data.second_scale : null;
      if (next !== this.scale) this.selectScale(next);
      return;
    }
    if (cmd === "radio-scan") return this.findScales(true);
    if (cmd === "discover") return this.findScales();
    if (cmd === "use-scale") return this.chooseScale(id);
    if (cmd.startsWith("verify-")) return this.verifyReading(cmd.slice(7));
    if (cmd === "save-association") return this.saveAssociation();
    if (cmd === "restore-association") return this.restoreAssociation();
    if (cmd === "generate-key") return this.generateKey();
    if (cmd === "secret-copy") return this.copySecrets();
    if (cmd === "card-yaml")
      return this.download(CARD, "body-composition-card", true);
    if (cmd.startsWith("learn-")) return this.learn(cmd.slice(6));
    if (cmd.startsWith("lab-")) return this.inspect(cmd.slice(4));
    if (cmd === "setup") {
      clearTimeout(this.learnTimer);
      this.stopDiagnostics();
      clearTimeout(this.poll);
      this.tab = "setup";
      this.discovery = null;
      this.render();
      return this.setupRequest("scan");
    }
    if (cmd === "confirm-manage" || cmd === "confirm-unlink")
      return this.confirmSecond(cmd === "confirm-manage");
    if (cmd === "setup-import")
      return this.shadowRoot.querySelector("#roster-file").click();
    if (cmd.startsWith("setup-")) return this.setupRequest(cmd.slice(6));
    if (cmd === "records") {
      this.stopDiagnostics();
      clearTimeout(this.poll);
      this.tab = "records";
      this.render();
      return this.records("list");
    }
    if (cmd === "rec-page") return this.records("list", { offset: Number(id) });
    if (cmd === "rec-export") return this.records("export");
    if (cmd === "rec-import")
      return this.shadowRoot.querySelector("#history-file").click();
    if (cmd === "rec-move" || cmd === "rec-undo") {
      const target =
        cmd === "rec-move"
          ? this.shadowRoot.querySelector("#to-" + id).value
          : "";
      if (cmd === "rec-move" && !target)
        return this.shadowRoot.querySelector("#to-" + id).focus();
      const prompt = target
        ? this.t(
            "Přiřadit hmotnost a čas osobě ",
            "Assign weight and time to ",
          ) +
          this.book.active[target] +
          "?"
        : this.t(
            "Vrátit původní přiřazení?",
            "Restore the original assignment?",
          );
      if (confirm(prompt))
        return this.records("move", {
          at: Number(id),
          target,
          confirmed: true,
        });
      return;
    }
    if (cmd === "dev-status") this.readDiagnostics();
    if (cmd.startsWith("dev-")) return this.deviceCommand(cmd.slice(4));
    if (cmd === "device" || cmd === "back-scale" || cmd === "review-readers") {
      clearTimeout(this.learnTimer);
      this.tab = "device";
      this.stats = null;
      this.device = null;
      this.render();
      this.readDiagnostics();
      return this.deviceRequest(cmd === "review-readers" ? "preview" : "status");
    }
    const t = this.t.bind(this);
    if (cmd === "menu")
      return this.dispatchEvent(
        new CustomEvent("hass-toggle-menu", { bubbles: true, composed: true }),
      );
    if (cmd === "reload") {
      this.stopDiagnostics();
      clearTimeout(this.poll);
      this.tab = "profiles";
      this.device = null;
      return this.load("get");
    }
    if (cmd === "profiles" || cmd === "backups") {
      this.stopDiagnostics();
      clearTimeout(this.poll);
      this.tab = cmd;
      if (this.data.linked) return this.load("get");
      return this.render();
    }
    if (cmd === "cancel") {
      this.editor = null;
      return this.render();
    }
    if (cmd === "add" || cmd === "edit") {
      this.editor =
        cmd === "add"
          ? {
              name: "",
              initials: "",
              birth_date: "",
              sex: "unspecified",
              height_cm: "",
              weight_kg: "",
              screens: ["weight"],
            }
          : structuredClone(this.household().find((p) => p.id === id));
      if (this.needsPlan(id)) {
        this.editor = {initials:"", birth_date:"", height_cm:"", weight_kg:"", sex:"unspecified", ...this.editor};
        if (this.editor.screens.length > 1 && (!this.data.detection.local_only || this.preparing(id)))
          this.editor.screens = ["weight","heart_rate","muscle_mass","fat_mass","visceral_fat"];
      }
      this.render();
      this.shadowRoot.querySelector('[name="name"]').focus();
      return;
    }
    if (["up", "down", "minimal", "full", "toggle"].includes(cmd)) {
      const list = this.editor.screens,
        i = list.indexOf(id);
      if (cmd === "minimal") this.editor.screens = ["weight"];
      if (cmd === "full") this.editor.screens = Object.keys(screens);
      if (cmd === "toggle" && id !== "weight")
        i < 0 ? list.push(id) : list.splice(i, 1);
      if (cmd === "up" || cmd === "down") {
        const j = i + (cmd === "up" ? -1 : 1);
        if (i > 0 && j > 0 && j < list.length)
          [list[i], list[j]] = [list[j], list[i]];
      }
      this.shadowRoot.querySelector("#screens").innerHTML = this.screenList();
      return;
    }
    if (cmd === "backup") return this.load("backup");
    if (cmd === "android-log") return this.shadowRoot.getElementById("android-log").click();
    if (cmd === "import")
      return this.shadowRoot.querySelector("#upload").click();
    const profiles = id
      ? this.data.backups.find((b) => b.id === id)?.profiles
      : this.data.profiles;
    if (cmd === "export") {
      const blob = new Blob(
        [JSON.stringify({ format: FORMAT, profiles }, null, 2)],
        { type: "application/json" },
      );
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download =
        "withings-backup-" +
        new Date().toISOString().replaceAll(":", "-") +
        ".json";
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 30000);
      return;
    }
    if (cmd === "restore" && this.confirmChange(profiles.length))
      return this.load(cmd, { target: id });
    if (
      cmd === "delete" &&
      confirm(
        t(
          "Smazat místní profil? Před změnou vznikne záloha.",
          "Delete this local profile? A backup will be created.",
        ),
      )
    )
      return this.load(cmd, { target: id });
    if (
      cmd === "delete_backup" &&
      confirm(
        t("Trvale smazat tuto zálohu?", "Permanently delete this backup?"),
      )
    )
      return this.load(cmd, { target: id });
  }
}
if (!customElements.get("withings-local-manager"))
  customElements.define("withings-local-manager", WithingsManager);

// Each view has immutable routing. Retiring the old view also stops its timers
// and keeps outstanding HA responses and PIN dialogs on the original scale.
class WithingsScalePanel extends HTMLElement {
  set hass(value) {
    this.currentHass = value;
    if (!this.view) this.show(null);
    else this.view.hass = value;
  }
  show(identity, openDevice = false) {
    this.style.display = "block";
    this.style.height = "100%";
    const view = document.createElement("withings-local-manager");
    view.scale = identity;
    view.openDevice = openDevice;
    view.selectScale = (next, open) => {
      if (this.view === view) this.show(next, open);
    };
    this.view = view;
    this.replaceChildren(view);
    view.hass = this.currentHass;
  }
}
if (!customElements.get("withings-scale-panel"))
  customElements.define("withings-scale-panel", WithingsScalePanel);

// Generated by tools/http-key/build.mjs — npm ci && npm run build in tools/http-key
/*! node-forge (BSD-3-Clause)
Copyright (c) 2010, Digital Bazaar, Inc.
All rights reserved.

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are met:
    * Redistributions of source code must retain the above copyright
      notice, this list of conditions and the following disclaimer.
    * Redistributions in binary form must reproduce the above copyright
      notice, this list of conditions and the following disclaimer in the
      documentation and/or other materials provided with the distribution.
    * Neither the name of Digital Bazaar, Inc. nor the
      names of its contributors may be used to endorse or promote products
      derived from this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND
ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED
WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
DISCLAIMED. IN NO EVENT SHALL DIGITAL BAZAAR BE LIABLE FOR ANY
DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES
(INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES;
LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND
ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT
(INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS
SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
*/
function sealHttpKey(spki, bytes) {
var httpKey=(()=>{var pr=Object.create;var gt=Object.defineProperty;var dr=Object.getOwnPropertyDescriptor;var gr=Object.getOwnPropertyNames;var vr=Object.getPrototypeOf,yr=Object.prototype.hasOwnProperty;var ie=(t=>typeof require<"u"?require:typeof Proxy<"u"?new Proxy(t,{get:(e,r)=>(typeof require<"u"?require:e)[r]}):t)(function(t){if(typeof require<"u")return require.apply(this,arguments);throw Error('Dynamic require of "'+t+'" is not supported')});var P=(t,e)=>()=>{try{return e||t((e={exports:{}}).exports,e),e.exports}catch(r){throw e=0,r}},mr=(t,e)=>{for(var r in e)gt(t,r,{get:e[r],enumerable:!0})},ae=(t,e,r,i)=>{if(e&&typeof e=="object"||typeof e=="function")for(let a of gr(e))!yr.call(t,a)&&a!==r&&gt(t,a,{get:()=>e[a],enumerable:!(i=dr(e,a))||i.enumerable});return t};var vt=(t,e,r)=>(r=t!=null?pr(vr(t)):{},ae(e||!t||!t.__esModule?gt(r,"default",{value:t,enumerable:!0}):r,t)),Sr=t=>ae(gt({},"__esModule",{value:!0}),t);var F=P((Na,ne)=>{ne.exports={options:{usePureJavaScript:!1}}});var fe=P((La,oe)=>{var Rt={};oe.exports=Rt;var se={};Rt.encode=function(t,e,r){if(typeof e!="string")throw new TypeError('"alphabet" must be a string.');if(r!==void 0&&typeof r!="number")throw new TypeError('"maxline" must be a number.');var i="";if(!(t instanceof Uint8Array))i=Br(t,e);else{var a=0,n=e.length,s=e.charAt(0),o=[0];for(a=0;a<t.length;++a){for(var u=0,f=t[a];u<o.length;++u)f+=o[u]<<8,o[u]=f%n,f=f/n|0;for(;f>0;)o.push(f%n),f=f/n|0}for(a=0;t[a]===0&&a<t.length-1;++a)i+=s;for(a=o.length-1;a>=0;--a)i+=e[o[a]]}if(r){var h=new RegExp(".{1,"+r+"}","g");i=i.match(h).join(`\r
`)}return i};Rt.decode=function(t,e){if(typeof t!="string")throw new TypeError('"input" must be a string.');if(typeof e!="string")throw new TypeError('"alphabet" must be a string.');var r=se[e];if(!r){r=se[e]=[];for(var i=0;i<e.length;++i)r[e.charCodeAt(i)]=i}t=t.replace(/\s/g,"");for(var a=e.length,n=e.charAt(0),s=[0],i=0;i<t.length;i++){var o=r[t.charCodeAt(i)];if(o===void 0)return;for(var u=0,f=o;u<s.length;++u)f+=s[u]*a,s[u]=f&255,f>>=8;for(;f>0;)s.push(f&255),f>>=8}for(var h=0;t[h]===n&&h<t.length-1;++h)s.push(0);return typeof Buffer<"u"?Buffer.from(s.reverse()):new Uint8Array(s.reverse())};function Br(t,e){var r=0,i=e.length,a=e.charAt(0),n=[0];for(r=0;r<t.length();++r){for(var s=0,o=t.at(r);s<n.length;++s)o+=n[s]<<8,n[s]=o%i,o=o/i|0;for(;o>0;)n.push(o%i),o=o/i|0}var u="";for(r=0;t.at(r)===0&&r<t.length()-1;++r)u+=a;for(r=n.length-1;r>=0;--r)u+=e[n[r]];return u}});var q=P((Ra,ce)=>{var ue=F(),he=fe(),c=ce.exports=ue.util=ue.util||{};(function(){if(typeof process<"u"&&process.nextTick&&!process.browser){c.nextTick=process.nextTick,typeof setImmediate=="function"?c.setImmediate=setImmediate:c.setImmediate=c.nextTick;return}if(typeof setImmediate=="function"){c.setImmediate=function(){return setImmediate.apply(void 0,arguments)},c.nextTick=function(o){return setImmediate(o)};return}if(c.setImmediate=function(o){setTimeout(o,0)},typeof window<"u"&&typeof window.postMessage=="function"){let o=function(u){if(u.source===window&&u.data===t){u.stopPropagation();var f=e.slice();e.length=0,f.forEach(function(h){h()})}};var s=o,t="forge.setImmediate",e=[];c.setImmediate=function(u){e.push(u),e.length===1&&window.postMessage(t,"*")},window.addEventListener("message",o,!0)}if(typeof MutationObserver<"u"){var r=Date.now(),i=!0,a=document.createElement("div"),e=[];new MutationObserver(function(){var u=e.slice();e.length=0,u.forEach(function(f){f()})}).observe(a,{attributes:!0});var n=c.setImmediate;c.setImmediate=function(u){Date.now()-r>15?(r=Date.now(),n(u)):(e.push(u),e.length===1&&a.setAttribute("a",i=!i))}}c.nextTick=c.setImmediate})();c.isNodejs=typeof process<"u"&&process.versions&&process.versions.node;c.globalScope=(function(){return c.isNodejs?global:typeof self>"u"?window:self})();c.isArray=Array.isArray||function(t){return Object.prototype.toString.call(t)==="[object Array]"};c.isArrayBuffer=function(t){return typeof ArrayBuffer<"u"&&t instanceof ArrayBuffer};c.isArrayBufferView=function(t){return t&&c.isArrayBuffer(t.buffer)&&t.byteLength!==void 0};function lt(t){if(!(t===8||t===16||t===24||t===32))throw new Error("Only 8, 16, 24, or 32 bits supported: "+t)}c.ByteBuffer=kt;function kt(t){if(this.data="",this.read=0,typeof t=="string")this.data=t;else if(c.isArrayBuffer(t)||c.isArrayBufferView(t))if(typeof Buffer<"u"&&t instanceof Buffer)this.data=t.toString("binary");else{var e=new Uint8Array(t);try{this.data=String.fromCharCode.apply(null,e)}catch{for(var r=0;r<e.length;++r)this.putByte(e[r])}}else(t instanceof kt||typeof t=="object"&&typeof t.data=="string"&&typeof t.read=="number")&&(this.data=t.data,this.read=t.read);this._constructedStringLength=0}c.ByteStringBuffer=kt;var Cr=4096;c.ByteStringBuffer.prototype._optimizeConstructedString=function(t){this._constructedStringLength+=t,this._constructedStringLength>Cr&&(this.data.substr(0,1),this._constructedStringLength=0)};c.ByteStringBuffer.prototype.length=function(){return this.data.length-this.read};c.ByteStringBuffer.prototype.isEmpty=function(){return this.length()<=0};c.ByteStringBuffer.prototype.putByte=function(t){return this.putBytes(String.fromCharCode(t))};c.ByteStringBuffer.prototype.fillWithByte=function(t,e){t=String.fromCharCode(t);for(var r=this.data;e>0;)e&1&&(r+=t),e>>>=1,e>0&&(t+=t);return this.data=r,this._optimizeConstructedString(e),this};c.ByteStringBuffer.prototype.putBytes=function(t){return this.data+=t,this._optimizeConstructedString(t.length),this};c.ByteStringBuffer.prototype.putString=function(t){return this.putBytes(c.encodeUtf8(t))};c.ByteStringBuffer.prototype.putInt16=function(t){return this.putBytes(String.fromCharCode(t>>8&255)+String.fromCharCode(t&255))};c.ByteStringBuffer.prototype.putInt24=function(t){return this.putBytes(String.fromCharCode(t>>16&255)+String.fromCharCode(t>>8&255)+String.fromCharCode(t&255))};c.ByteStringBuffer.prototype.putInt32=function(t){return this.putBytes(String.fromCharCode(t>>24&255)+String.fromCharCode(t>>16&255)+String.fromCharCode(t>>8&255)+String.fromCharCode(t&255))};c.ByteStringBuffer.prototype.putInt16Le=function(t){return this.putBytes(String.fromCharCode(t&255)+String.fromCharCode(t>>8&255))};c.ByteStringBuffer.prototype.putInt24Le=function(t){return this.putBytes(String.fromCharCode(t&255)+String.fromCharCode(t>>8&255)+String.fromCharCode(t>>16&255))};c.ByteStringBuffer.prototype.putInt32Le=function(t){return this.putBytes(String.fromCharCode(t&255)+String.fromCharCode(t>>8&255)+String.fromCharCode(t>>16&255)+String.fromCharCode(t>>24&255))};c.ByteStringBuffer.prototype.putInt=function(t,e){lt(e);var r="";do e-=8,r+=String.fromCharCode(t>>e&255);while(e>0);return this.putBytes(r)};c.ByteStringBuffer.prototype.putSignedInt=function(t,e){return t<0&&(t+=2<<e-1),this.putInt(t,e)};c.ByteStringBuffer.prototype.putBuffer=function(t){return this.putBytes(t.getBytes())};c.ByteStringBuffer.prototype.getByte=function(){return this.data.charCodeAt(this.read++)};c.ByteStringBuffer.prototype.getInt16=function(){var t=this.data.charCodeAt(this.read)<<8^this.data.charCodeAt(this.read+1);return this.read+=2,t};c.ByteStringBuffer.prototype.getInt24=function(){var t=this.data.charCodeAt(this.read)<<16^this.data.charCodeAt(this.read+1)<<8^this.data.charCodeAt(this.read+2);return this.read+=3,t};c.ByteStringBuffer.prototype.getInt32=function(){var t=this.data.charCodeAt(this.read)<<24^this.data.charCodeAt(this.read+1)<<16^this.data.charCodeAt(this.read+2)<<8^this.data.charCodeAt(this.read+3);return this.read+=4,t};c.ByteStringBuffer.prototype.getInt16Le=function(){var t=this.data.charCodeAt(this.read)^this.data.charCodeAt(this.read+1)<<8;return this.read+=2,t};c.ByteStringBuffer.prototype.getInt24Le=function(){var t=this.data.charCodeAt(this.read)^this.data.charCodeAt(this.read+1)<<8^this.data.charCodeAt(this.read+2)<<16;return this.read+=3,t};c.ByteStringBuffer.prototype.getInt32Le=function(){var t=this.data.charCodeAt(this.read)^this.data.charCodeAt(this.read+1)<<8^this.data.charCodeAt(this.read+2)<<16^this.data.charCodeAt(this.read+3)<<24;return this.read+=4,t};c.ByteStringBuffer.prototype.getInt=function(t){lt(t);var e=0;do e=(e<<8)+this.data.charCodeAt(this.read++),t-=8;while(t>0);return e};c.ByteStringBuffer.prototype.getSignedInt=function(t){var e=this.getInt(t),r=2<<t-2;return e>=r&&(e-=r<<1),e};c.ByteStringBuffer.prototype.getBytes=function(t){var e;return t?(t=Math.min(this.length(),t),e=this.data.slice(this.read,this.read+t),this.read+=t):t===0?e="":(e=this.read===0?this.data:this.data.slice(this.read),this.clear()),e};c.ByteStringBuffer.prototype.bytes=function(t){return typeof t>"u"?this.data.slice(this.read):this.data.slice(this.read,this.read+t)};c.ByteStringBuffer.prototype.at=function(t){return this.data.charCodeAt(this.read+t)};c.ByteStringBuffer.prototype.setAt=function(t,e){return this.data=this.data.substr(0,this.read+t)+String.fromCharCode(e)+this.data.substr(this.read+t+1),this};c.ByteStringBuffer.prototype.last=function(){return this.data.charCodeAt(this.data.length-1)};c.ByteStringBuffer.prototype.copy=function(){var t=c.createBuffer(this.data);return t.read=this.read,t};c.ByteStringBuffer.prototype.compact=function(){return this.read>0&&(this.data=this.data.slice(this.read),this.read=0),this};c.ByteStringBuffer.prototype.clear=function(){return this.data="",this.read=0,this};c.ByteStringBuffer.prototype.truncate=function(t){var e=Math.max(0,this.length()-t);return this.data=this.data.substr(this.read,e),this.read=0,this};c.ByteStringBuffer.prototype.toHex=function(){for(var t="",e=this.read;e<this.data.length;++e){var r=this.data.charCodeAt(e);r<16&&(t+="0"),t+=r.toString(16)}return t};c.ByteStringBuffer.prototype.toString=function(){return c.decodeUtf8(this.bytes())};function Er(t,e){e=e||{},this.read=e.readOffset||0,this.growSize=e.growSize||1024;var r=c.isArrayBuffer(t),i=c.isArrayBufferView(t);if(r||i){r?this.data=new DataView(t):this.data=new DataView(t.buffer,t.byteOffset,t.byteLength),this.write="writeOffset"in e?e.writeOffset:this.data.byteLength;return}this.data=new DataView(new ArrayBuffer(0)),this.write=0,t!=null&&this.putBytes(t),"writeOffset"in e&&(this.write=e.writeOffset)}c.DataBuffer=Er;c.DataBuffer.prototype.length=function(){return this.write-this.read};c.DataBuffer.prototype.isEmpty=function(){return this.length()<=0};c.DataBuffer.prototype.accommodate=function(t,e){if(this.length()>=t)return this;e=Math.max(e||this.growSize,t);var r=new Uint8Array(this.data.buffer,this.data.byteOffset,this.data.byteLength),i=new Uint8Array(this.length()+e);return i.set(r),this.data=new DataView(i.buffer),this};c.DataBuffer.prototype.putByte=function(t){return this.accommodate(1),this.data.setUint8(this.write++,t),this};c.DataBuffer.prototype.fillWithByte=function(t,e){this.accommodate(e);for(var r=0;r<e;++r)this.data.setUint8(t);return this};c.DataBuffer.prototype.putBytes=function(t,e){if(c.isArrayBufferView(t)){var r=new Uint8Array(t.buffer,t.byteOffset,t.byteLength),i=r.byteLength-r.byteOffset;this.accommodate(i);var a=new Uint8Array(this.data.buffer,this.write);return a.set(r),this.write+=i,this}if(c.isArrayBuffer(t)){var r=new Uint8Array(t);this.accommodate(r.byteLength);var a=new Uint8Array(this.data.buffer);return a.set(r,this.write),this.write+=r.byteLength,this}if(t instanceof c.DataBuffer||typeof t=="object"&&typeof t.read=="number"&&typeof t.write=="number"&&c.isArrayBufferView(t.data)){var r=new Uint8Array(t.data.byteLength,t.read,t.length());this.accommodate(r.byteLength);var a=new Uint8Array(t.data.byteLength,this.write);return a.set(r),this.write+=r.byteLength,this}if(t instanceof c.ByteStringBuffer&&(t=t.data,e="binary"),e=e||"binary",typeof t=="string"){var n;if(e==="hex")return this.accommodate(Math.ceil(t.length/2)),n=new Uint8Array(this.data.buffer,this.write),this.write+=c.binary.hex.decode(t,n,this.write),this;if(e==="base64")return this.accommodate(Math.ceil(t.length/4)*3),n=new Uint8Array(this.data.buffer,this.write),this.write+=c.binary.base64.decode(t,n,this.write),this;if(e==="utf8"&&(t=c.encodeUtf8(t),e="binary"),e==="binary"||e==="raw")return this.accommodate(t.length),n=new Uint8Array(this.data.buffer,this.write),this.write+=c.binary.raw.decode(n),this;if(e==="utf16")return this.accommodate(t.length*2),n=new Uint16Array(this.data.buffer,this.write),this.write+=c.text.utf16.encode(n),this;throw new Error("Invalid encoding: "+e)}throw Error("Invalid parameter: "+t)};c.DataBuffer.prototype.putBuffer=function(t){return this.putBytes(t),t.clear(),this};c.DataBuffer.prototype.putString=function(t){return this.putBytes(t,"utf16")};c.DataBuffer.prototype.putInt16=function(t){return this.accommodate(2),this.data.setInt16(this.write,t),this.write+=2,this};c.DataBuffer.prototype.putInt24=function(t){return this.accommodate(3),this.data.setInt16(this.write,t>>8&65535),this.data.setInt8(this.write,t>>16&255),this.write+=3,this};c.DataBuffer.prototype.putInt32=function(t){return this.accommodate(4),this.data.setInt32(this.write,t),this.write+=4,this};c.DataBuffer.prototype.putInt16Le=function(t){return this.accommodate(2),this.data.setInt16(this.write,t,!0),this.write+=2,this};c.DataBuffer.prototype.putInt24Le=function(t){return this.accommodate(3),this.data.setInt8(this.write,t>>16&255),this.data.setInt16(this.write,t>>8&65535,!0),this.write+=3,this};c.DataBuffer.prototype.putInt32Le=function(t){return this.accommodate(4),this.data.setInt32(this.write,t,!0),this.write+=4,this};c.DataBuffer.prototype.putInt=function(t,e){lt(e),this.accommodate(e/8);do e-=8,this.data.setInt8(this.write++,t>>e&255);while(e>0);return this};c.DataBuffer.prototype.putSignedInt=function(t,e){return lt(e),this.accommodate(e/8),t<0&&(t+=2<<e-1),this.putInt(t,e)};c.DataBuffer.prototype.getByte=function(){return this.data.getInt8(this.read++)};c.DataBuffer.prototype.getInt16=function(){var t=this.data.getInt16(this.read);return this.read+=2,t};c.DataBuffer.prototype.getInt24=function(){var t=this.data.getInt16(this.read)<<8^this.data.getInt8(this.read+2);return this.read+=3,t};c.DataBuffer.prototype.getInt32=function(){var t=this.data.getInt32(this.read);return this.read+=4,t};c.DataBuffer.prototype.getInt16Le=function(){var t=this.data.getInt16(this.read,!0);return this.read+=2,t};c.DataBuffer.prototype.getInt24Le=function(){var t=this.data.getInt8(this.read)^this.data.getInt16(this.read+1,!0)<<8;return this.read+=3,t};c.DataBuffer.prototype.getInt32Le=function(){var t=this.data.getInt32(this.read,!0);return this.read+=4,t};c.DataBuffer.prototype.getInt=function(t){lt(t);var e=0;do e=(e<<8)+this.data.getInt8(this.read++),t-=8;while(t>0);return e};c.DataBuffer.prototype.getSignedInt=function(t){var e=this.getInt(t),r=2<<t-2;return e>=r&&(e-=r<<1),e};c.DataBuffer.prototype.getBytes=function(t){var e;return t?(t=Math.min(this.length(),t),e=this.data.slice(this.read,this.read+t),this.read+=t):t===0?e="":(e=this.read===0?this.data:this.data.slice(this.read),this.clear()),e};c.DataBuffer.prototype.bytes=function(t){return typeof t>"u"?this.data.slice(this.read):this.data.slice(this.read,this.read+t)};c.DataBuffer.prototype.at=function(t){return this.data.getUint8(this.read+t)};c.DataBuffer.prototype.setAt=function(t,e){return this.data.setUint8(t,e),this};c.DataBuffer.prototype.last=function(){return this.data.getUint8(this.write-1)};c.DataBuffer.prototype.copy=function(){return new c.DataBuffer(this)};c.DataBuffer.prototype.compact=function(){if(this.read>0){var t=new Uint8Array(this.data.buffer,this.read),e=new Uint8Array(t.byteLength);e.set(t),this.data=new DataView(e),this.write-=this.read,this.read=0}return this};c.DataBuffer.prototype.clear=function(){return this.data=new DataView(new ArrayBuffer(0)),this.read=this.write=0,this};c.DataBuffer.prototype.truncate=function(t){return this.write=Math.max(0,this.length()-t),this.read=Math.min(this.read,this.write),this};c.DataBuffer.prototype.toHex=function(){for(var t="",e=this.read;e<this.data.byteLength;++e){var r=this.data.getUint8(e);r<16&&(t+="0"),t+=r.toString(16)}return t};c.DataBuffer.prototype.toString=function(t){var e=new Uint8Array(this.data,this.read,this.length());if(t=t||"utf8",t==="binary"||t==="raw")return c.binary.raw.encode(e);if(t==="hex")return c.binary.hex.encode(e);if(t==="base64")return c.binary.base64.encode(e);if(t==="utf8")return c.text.utf8.decode(e);if(t==="utf16")return c.text.utf16.decode(e);throw new Error("Invalid encoding: "+t)};c.createBuffer=function(t,e){return e=e||"raw",t!==void 0&&e==="utf8"&&(t=c.encodeUtf8(t)),new c.ByteBuffer(t)};c.fillString=function(t,e){for(var r="";e>0;)e&1&&(r+=t),e>>>=1,e>0&&(t+=t);return r};c.xorBytes=function(t,e,r){for(var i="",a="",n="",s=0,o=0;r>0;--r,++s)a=t.charCodeAt(s)^e.charCodeAt(s),o>=10&&(i+=n,n="",o=0),n+=String.fromCharCode(a),++o;return i+=n,i};c.hexToBytes=function(t){var e="",r=0;for(t.length&!0&&(r=1,e+=String.fromCharCode(parseInt(t[0],16)));r<t.length;r+=2)e+=String.fromCharCode(parseInt(t.substr(r,2),16));return e};c.bytesToHex=function(t){return c.createBuffer(t).toHex()};c.int32ToBytes=function(t){return String.fromCharCode(t>>24&255)+String.fromCharCode(t>>16&255)+String.fromCharCode(t>>8&255)+String.fromCharCode(t&255)};var j="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/=",tt=[62,-1,-1,-1,63,52,53,54,55,56,57,58,59,60,61,-1,-1,-1,64,-1,-1,-1,0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,-1,-1,-1,-1,-1,-1,26,27,28,29,30,31,32,33,34,35,36,37,38,39,40,41,42,43,44,45,46,47,48,49,50,51],le="123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz";c.encode64=function(t,e){for(var r="",i="",a,n,s,o=0;o<t.length;)a=t.charCodeAt(o++)&255,n=t.charCodeAt(o++),s=t.charCodeAt(o++),r+=j.charAt(a>>2),r+=j.charAt((a&3)<<4|(n&255)>>4),isNaN(n)?r+="==":(r+=j.charAt((n&15)<<2|(s&255)>>6),r+=isNaN(s)?"=":j.charAt(s&63)),e&&r.length>e&&(i+=r.substr(0,e)+`\r
`,r=r.substr(e));return i+=r,i};c.decode64=function(t){t=t.replace(/[^A-Za-z0-9\+\/\=]/g,"");for(var e="",r,i,a,n,s=0;s<t.length;){if(r=tt[t.charCodeAt(s++)-43],i=tt[t.charCodeAt(s++)-43],a=tt[t.charCodeAt(s++)-43],n=tt[t.charCodeAt(s++)-43],r===64||i===64||a===64&&n!==64&&n!==void 0)throw new Error('Invalid base64 data; misplaced "=".');e+=String.fromCharCode(r<<2|i>>4),a!==64&&(e+=String.fromCharCode((i&15)<<4|a>>2),n!==64&&(e+=String.fromCharCode((a&3)<<6|n)))}return e};c.encodeUtf8=function(t){return unescape(encodeURIComponent(t))};c.decodeUtf8=function(t){return decodeURIComponent(escape(t))};c.binary={raw:{},hex:{},base64:{},base58:{},baseN:{encode:he.encode,decode:he.decode}};c.binary.raw.encode=function(t){return String.fromCharCode.apply(null,t)};c.binary.raw.decode=function(t,e,r){var i=e;i||(i=new Uint8Array(t.length)),r=r||0;for(var a=r,n=0;n<t.length;++n)i[a++]=t.charCodeAt(n);return e?a-r:i};c.binary.hex.encode=c.bytesToHex;c.binary.hex.decode=function(t,e,r){var i=e;i||(i=new Uint8Array(Math.ceil(t.length/2))),r=r||0;var a=0,n=r;for(t.length&1&&(a=1,i[n++]=parseInt(t[0],16));a<t.length;a+=2)i[n++]=parseInt(t.substr(a,2),16);return e?n-r:i};c.binary.base64.encode=function(t,e){for(var r="",i="",a,n,s,o=0;o<t.byteLength;)a=t[o++],n=t[o++],s=t[o++],r+=j.charAt(a>>2),r+=j.charAt((a&3)<<4|n>>4),isNaN(n)?r+="==":(r+=j.charAt((n&15)<<2|s>>6),r+=isNaN(s)?"=":j.charAt(s&63)),e&&r.length>e&&(i+=r.substr(0,e)+`\r
`,r=r.substr(e));return i+=r,i};c.binary.base64.decode=function(t,e,r){var i=e;i||(i=new Uint8Array(Math.ceil(t.length/4)*3)),t=t.replace(/[^A-Za-z0-9\+\/\=]/g,""),r=r||0;for(var a,n,s,o,u=0,f=r;u<t.length;)a=tt[t.charCodeAt(u++)-43],n=tt[t.charCodeAt(u++)-43],s=tt[t.charCodeAt(u++)-43],o=tt[t.charCodeAt(u++)-43],i[f++]=a<<2|n>>4,s!==64&&(i[f++]=(n&15)<<4|s>>2,o!==64&&(i[f++]=(s&3)<<6|o));return e?f-r:i.subarray(0,f)};c.binary.base58.encode=function(t,e){return c.binary.baseN.encode(t,le,e)};c.binary.base58.decode=function(t,e){return c.binary.baseN.decode(t,le,e)};c.text={utf8:{},utf16:{}};c.text.utf8.encode=function(t,e,r){t=c.encodeUtf8(t);var i=e;i||(i=new Uint8Array(t.length)),r=r||0;for(var a=r,n=0;n<t.length;++n)i[a++]=t.charCodeAt(n);return e?a-r:i};c.text.utf8.decode=function(t){return c.decodeUtf8(String.fromCharCode.apply(null,t))};c.text.utf16.encode=function(t,e,r){var i=e;i||(i=new Uint8Array(t.length*2));var a=new Uint16Array(i.buffer);r=r||0;for(var n=r,s=r,o=0;o<t.length;++o)a[s++]=t.charCodeAt(o),n+=2;return e?n-r:i};c.text.utf16.decode=function(t){return String.fromCharCode.apply(null,new Uint16Array(t.buffer))};c.deflate=function(t,e,r){if(e=c.decode64(t.deflate(c.encode64(e)).rval),r){var i=2,a=e.charCodeAt(1);a&32&&(i=6),e=e.substring(i,e.length-4)}return e};c.inflate=function(t,e,r){var i=t.inflate(c.encode64(e)).rval;return i===null?null:c.decode64(i)};var Dt=function(t,e,r){if(!t)throw new Error("WebStorage not available.");var i;if(r===null?i=t.removeItem(e):(r=c.encode64(JSON.stringify(r)),i=t.setItem(e,r)),typeof i<"u"&&i.rval!==!0){var a=new Error(i.error.message);throw a.id=i.error.id,a.name=i.error.name,a}},Ut=function(t,e){if(!t)throw new Error("WebStorage not available.");var r=t.getItem(e);if(t.init)if(r.rval===null){if(r.error){var i=new Error(r.error.message);throw i.id=r.error.id,i.name=r.error.name,i}r=null}else r=r.rval;return r!==null&&(r=JSON.parse(c.decode64(r))),r},Tr=function(t,e,r,i){var a=Ut(t,e);a===null&&(a={}),a[r]=i,Dt(t,e,a)},Ar=function(t,e,r){var i=Ut(t,e);return i!==null&&(i=r in i?i[r]:null),i},Ir=function(t,e,r){var i=Ut(t,e);if(i!==null&&r in i){delete i[r];var a=!0;for(var n in i){a=!1;break}a&&(i=null),Dt(t,e,i)}},br=function(t,e){Dt(t,e,null)},yt=function(t,e,r){var i=null;typeof r>"u"&&(r=["web","flash"]);var a,n=!1,s=null;for(var o in r){a=r[o];try{if(a==="flash"||a==="both"){if(e[0]===null)throw new Error("Flash local storage not available.");i=t.apply(this,e),n=a==="flash"}(a==="web"||a==="both")&&(e[0]=localStorage,i=t.apply(this,e),n=!0)}catch(u){s=u}if(n)break}if(!n)throw s;return i};c.setItem=function(t,e,r,i,a){yt(Tr,arguments,a)};c.getItem=function(t,e,r,i){return yt(Ar,arguments,i)};c.removeItem=function(t,e,r,i){yt(Ir,arguments,i)};c.clearItems=function(t,e,r){yt(br,arguments,r)};c.isEmpty=function(t){for(var e in t)if(t.hasOwnProperty(e))return!1;return!0};c.format=function(t){for(var e=/%./g,r,i,a=0,n=[],s=0;r=e.exec(t);){i=t.substring(s,e.lastIndex-2),i.length>0&&n.push(i),s=e.lastIndex;var o=r[0][1];switch(o){case"s":case"o":a<arguments.length?n.push(arguments[a+++1]):n.push("<?>");break;case"%":n.push("%");break;default:n.push("<%"+o+"?>")}}return n.push(t.substring(s)),n.join("")};c.formatNumber=function(t,e,r,i){var a=t,n=isNaN(e=Math.abs(e))?2:e,s=r===void 0?",":r,o=i===void 0?".":i,u=a<0?"-":"",f=parseInt(a=Math.abs(+a||0).toFixed(n),10)+"",h=f.length>3?f.length%3:0;return u+(h?f.substr(0,h)+o:"")+f.substr(h).replace(/(\d{3})(?=\d)/g,"$1"+o)+(n?s+Math.abs(a-f).toFixed(n).slice(2):"")};c.formatSize=function(t){return t>=1073741824?t=c.formatNumber(t/1073741824,2,".","")+" GiB":t>=1048576?t=c.formatNumber(t/1048576,2,".","")+" MiB":t>=1024?t=c.formatNumber(t/1024,0)+" KiB":t=c.formatNumber(t,0)+" bytes",t};c.bytesFromIP=function(t){return t.indexOf(".")!==-1?c.bytesFromIPv4(t):t.indexOf(":")!==-1?c.bytesFromIPv6(t):null};c.bytesFromIPv4=function(t){if(t=t.split("."),t.length!==4)return null;for(var e=c.createBuffer(),r=0;r<t.length;++r){var i=parseInt(t[r],10);if(isNaN(i))return null;e.putByte(i)}return e.getBytes()};c.bytesFromIPv6=function(t){var e=0;t=t.split(":").filter(function(s){return s.length===0&&++e,!0});for(var r=(8-t.length+e)*2,i=c.createBuffer(),a=0;a<8;++a){if(!t[a]||t[a].length===0){i.fillWithByte(0,r),r=0;continue}var n=c.hexToBytes(t[a]);n.length<2&&i.putByte(0),i.putBytes(n)}return i.getBytes()};c.bytesToIP=function(t){return t.length===4?c.bytesToIPv4(t):t.length===16?c.bytesToIPv6(t):null};c.bytesToIPv4=function(t){if(t.length!==4)return null;for(var e=[],r=0;r<t.length;++r)e.push(t.charCodeAt(r));return e.join(".")};c.bytesToIPv6=function(t){if(t.length!==16)return null;for(var e=[],r=[],i=0,a=0;a<t.length;a+=2){for(var n=c.bytesToHex(t[a]+t[a+1]);n[0]==="0"&&n!=="0";)n=n.substr(1);if(n==="0"){var s=r[r.length-1],o=e.length;!s||o!==s.end+1?r.push({start:o,end:o}):(s.end=o,s.end-s.start>r[i].end-r[i].start&&(i=r.length-1))}e.push(n)}if(r.length>0){var u=r[i];u.end-u.start>0&&(e.splice(u.start,u.end-u.start+1,""),u.start===0&&e.unshift(""),u.end===7&&e.push(""))}return e.join(":")};c.estimateCores=function(t,e){if(typeof t=="function"&&(e=t,t={}),t=t||{},"cores"in c&&!t.update)return e(null,c.cores);if(typeof navigator<"u"&&"hardwareConcurrency"in navigator&&navigator.hardwareConcurrency>0)return c.cores=navigator.hardwareConcurrency,e(null,c.cores);if(typeof Worker>"u")return c.cores=1,e(null,c.cores);if(typeof Blob>"u")return c.cores=2,e(null,c.cores);var r=URL.createObjectURL(new Blob(["(",function(){self.addEventListener("message",function(s){for(var o=Date.now(),u=o+4;Date.now()<u;);self.postMessage({st:o,et:u})})}.toString(),")()"],{type:"application/javascript"}));i([],5,16);function i(s,o,u){if(o===0){var f=Math.floor(s.reduce(function(h,l){return h+l},0)/s.length);return c.cores=Math.max(1,f),URL.revokeObjectURL(r),e(null,c.cores)}a(u,function(h,l){s.push(n(u,l)),i(s,o-1,u)})}function a(s,o){for(var u=[],f=[],h=0;h<s;++h){var l=new Worker(r);l.addEventListener("message",function(d){if(f.push(d.data),f.length===s){for(var m=0;m<s;++m)u[m].terminate();o(null,f)}}),u.push(l)}for(var h=0;h<s;++h)u[h].postMessage(h)}function n(s,o){for(var u=[],f=0;f<s;++f)for(var h=o[f],l=u[f]=[],d=0;d<s;++d)if(f!==d){var m=o[d];(h.st>m.st&&h.st<m.et||m.st>h.st&&m.st<h.et)&&l.push(d)}return u.reduce(function(y,B){return Math.max(y,B.length)},0)}}});var Ft=P((ka,pe)=>{var ct=F();ct.pki=ct.pki||{};var Pt=pe.exports=ct.pki.oids=ct.oids=ct.oids||{};function v(t,e){Pt[t]=e,Pt[e]=t}function x(t,e){Pt[t]=e}v("1.2.840.113549.1.1.1","rsaEncryption");v("1.2.840.113549.1.1.4","md5WithRSAEncryption");v("1.2.840.113549.1.1.5","sha1WithRSAEncryption");v("1.2.840.113549.1.1.7","RSAES-OAEP");v("1.2.840.113549.1.1.8","mgf1");v("1.2.840.113549.1.1.9","pSpecified");v("1.2.840.113549.1.1.10","RSASSA-PSS");v("1.2.840.113549.1.1.11","sha256WithRSAEncryption");v("1.2.840.113549.1.1.12","sha384WithRSAEncryption");v("1.2.840.113549.1.1.13","sha512WithRSAEncryption");v("1.3.101.112","EdDSA25519");v("1.2.840.10040.4.3","dsa-with-sha1");v("1.3.14.3.2.7","desCBC");v("1.3.14.3.2.26","sha1");v("1.3.14.3.2.29","sha1WithRSASignature");v("2.16.840.1.101.3.4.2.1","sha256");v("2.16.840.1.101.3.4.2.2","sha384");v("2.16.840.1.101.3.4.2.3","sha512");v("2.16.840.1.101.3.4.2.4","sha224");v("2.16.840.1.101.3.4.2.5","sha512-224");v("2.16.840.1.101.3.4.2.6","sha512-256");v("1.2.840.113549.2.2","md2");v("1.2.840.113549.2.5","md5");v("1.2.840.113549.1.7.1","data");v("1.2.840.113549.1.7.2","signedData");v("1.2.840.113549.1.7.3","envelopedData");v("1.2.840.113549.1.7.4","signedAndEnvelopedData");v("1.2.840.113549.1.7.5","digestedData");v("1.2.840.113549.1.7.6","encryptedData");v("1.2.840.113549.1.9.1","emailAddress");v("1.2.840.113549.1.9.2","unstructuredName");v("1.2.840.113549.1.9.3","contentType");v("1.2.840.113549.1.9.4","messageDigest");v("1.2.840.113549.1.9.5","signingTime");v("1.2.840.113549.1.9.6","counterSignature");v("1.2.840.113549.1.9.7","challengePassword");v("1.2.840.113549.1.9.8","unstructuredAddress");v("1.2.840.113549.1.9.14","extensionRequest");v("1.2.840.113549.1.9.20","friendlyName");v("1.2.840.113549.1.9.21","localKeyId");v("1.2.840.113549.1.9.22.1","x509Certificate");v("1.2.840.113549.1.12.10.1.1","keyBag");v("1.2.840.113549.1.12.10.1.2","pkcs8ShroudedKeyBag");v("1.2.840.113549.1.12.10.1.3","certBag");v("1.2.840.113549.1.12.10.1.4","crlBag");v("1.2.840.113549.1.12.10.1.5","secretBag");v("1.2.840.113549.1.12.10.1.6","safeContentsBag");v("1.2.840.113549.1.5.13","pkcs5PBES2");v("1.2.840.113549.1.5.12","pkcs5PBKDF2");v("1.2.840.113549.1.12.1.1","pbeWithSHAAnd128BitRC4");v("1.2.840.113549.1.12.1.2","pbeWithSHAAnd40BitRC4");v("1.2.840.113549.1.12.1.3","pbeWithSHAAnd3-KeyTripleDES-CBC");v("1.2.840.113549.1.12.1.4","pbeWithSHAAnd2-KeyTripleDES-CBC");v("1.2.840.113549.1.12.1.5","pbeWithSHAAnd128BitRC2-CBC");v("1.2.840.113549.1.12.1.6","pbewithSHAAnd40BitRC2-CBC");v("1.2.840.113549.2.7","hmacWithSHA1");v("1.2.840.113549.2.8","hmacWithSHA224");v("1.2.840.113549.2.9","hmacWithSHA256");v("1.2.840.113549.2.10","hmacWithSHA384");v("1.2.840.113549.2.11","hmacWithSHA512");v("1.2.840.113549.3.7","des-EDE3-CBC");v("2.16.840.1.101.3.4.1.2","aes128-CBC");v("2.16.840.1.101.3.4.1.22","aes192-CBC");v("2.16.840.1.101.3.4.1.42","aes256-CBC");v("2.5.4.3","commonName");v("2.5.4.4","surname");v("2.5.4.5","serialNumber");v("2.5.4.6","countryName");v("2.5.4.7","localityName");v("2.5.4.8","stateOrProvinceName");v("2.5.4.9","streetAddress");v("2.5.4.10","organizationName");v("2.5.4.11","organizationalUnitName");v("2.5.4.12","title");v("2.5.4.13","description");v("2.5.4.15","businessCategory");v("2.5.4.17","postalCode");v("2.5.4.42","givenName");v("2.5.4.65","pseudonym");v("1.3.6.1.4.1.311.60.2.1.2","jurisdictionOfIncorporationStateOrProvinceName");v("1.3.6.1.4.1.311.60.2.1.3","jurisdictionOfIncorporationCountryName");v("2.16.840.1.113730.1.1","nsCertType");v("2.16.840.1.113730.1.13","nsComment");x("2.5.29.1","authorityKeyIdentifier");x("2.5.29.2","keyAttributes");x("2.5.29.3","certificatePolicies");x("2.5.29.4","keyUsageRestriction");x("2.5.29.5","policyMapping");x("2.5.29.6","subtreesConstraint");x("2.5.29.7","subjectAltName");x("2.5.29.8","issuerAltName");x("2.5.29.9","subjectDirectoryAttributes");x("2.5.29.10","basicConstraints");x("2.5.29.11","nameConstraints");x("2.5.29.12","policyConstraints");x("2.5.29.13","basicConstraints");v("2.5.29.14","subjectKeyIdentifier");v("2.5.29.15","keyUsage");x("2.5.29.16","privateKeyUsagePeriod");v("2.5.29.17","subjectAltName");v("2.5.29.18","issuerAltName");v("2.5.29.19","basicConstraints");x("2.5.29.20","cRLNumber");x("2.5.29.21","cRLReason");x("2.5.29.22","expirationDate");x("2.5.29.23","instructionCode");x("2.5.29.24","invalidityDate");x("2.5.29.25","cRLDistributionPoints");x("2.5.29.26","issuingDistributionPoint");x("2.5.29.27","deltaCRLIndicator");x("2.5.29.28","issuingDistributionPoint");x("2.5.29.29","certificateIssuer");x("2.5.29.30","nameConstraints");v("2.5.29.31","cRLDistributionPoints");v("2.5.29.32","certificatePolicies");x("2.5.29.33","policyMappings");x("2.5.29.34","policyConstraints");v("2.5.29.35","authorityKeyIdentifier");x("2.5.29.36","policyConstraints");v("2.5.29.37","extKeyUsage");x("2.5.29.46","freshestCRL");x("2.5.29.54","inhibitAnyPolicy");v("1.3.6.1.4.1.11129.2.4.2","timestampList");v("1.3.6.1.5.5.7.1.1","authorityInfoAccess");v("1.3.6.1.5.5.7.3.1","serverAuth");v("1.3.6.1.5.5.7.3.2","clientAuth");v("1.3.6.1.5.5.7.3.3","codeSigning");v("1.3.6.1.5.5.7.3.4","emailProtection");v("1.3.6.1.5.5.7.3.8","timeStamping")});var Ot=P((Da,me)=>{var L=F();q();Ft();var S=me.exports=L.asn1=L.asn1||{};S.Class={UNIVERSAL:0,APPLICATION:64,CONTEXT_SPECIFIC:128,PRIVATE:192};S.Type={NONE:0,BOOLEAN:1,INTEGER:2,BITSTRING:3,OCTETSTRING:4,NULL:5,OID:6,ODESC:7,EXTERNAL:8,REAL:9,ENUMERATED:10,EMBEDDED:11,UTF8:12,ROID:13,SEQUENCE:16,SET:17,PRINTABLESTRING:19,IA5STRING:22,UTCTIME:23,GENERALIZEDTIME:24,BMPSTRING:30};S.maxDepth=256;S.create=function(t,e,r,i,a){if(L.util.isArray(i)){for(var n=[],s=0;s<i.length;++s)i[s]!==void 0&&n.push(i[s]);i=n}var o={tagClass:t,type:e,constructed:r,composed:r||L.util.isArray(i),value:i};return a&&"bitStringContents"in a&&(o.bitStringContents=a.bitStringContents,o.original=S.copy(o)),o};S.copy=function(t,e){var r;if(L.util.isArray(t)){r=[];for(var i=0;i<t.length;++i)r.push(S.copy(t[i],e));return r}return typeof t=="string"?t:(r={tagClass:t.tagClass,type:t.type,constructed:t.constructed,composed:t.composed,value:S.copy(t.value,e)},e&&!e.excludeBitStringContents&&(r.bitStringContents=t.bitStringContents),r)};S.equals=function(t,e,r){if(L.util.isArray(t)){if(!L.util.isArray(e)||t.length!==e.length)return!1;for(var i=0;i<t.length;++i)if(!S.equals(t[i],e[i]))return!1;return!0}if(typeof t!=typeof e)return!1;if(typeof t=="string")return t===e;var a=t.tagClass===e.tagClass&&t.type===e.type&&t.constructed===e.constructed&&t.composed===e.composed&&S.equals(t.value,e.value);return r&&r.includeBitStringContents&&(a=a&&t.bitStringContents===e.bitStringContents),a};S.getBerValueLength=function(t){var e=t.getByte();if(e!==128){var r,i=e&128;return i?r=t.getInt((e&127)<<3):r=e,r}};function pt(t,e,r){if(r>e){var i=new Error("Too few bytes to parse DER.");throw i.available=t.length(),i.remaining=e,i.requested=r,i}}var wr=function(t,e){var r=t.getByte();if(e--,r!==128){var i,a=r&128;if(!a)i=r;else{var n=r&127;pt(t,e,n),i=t.getInt(n<<3)}if(i<0)throw new Error("Negative length: "+i);return i}};S.fromDer=function(t,e){e===void 0&&(e={strict:!0,parseAllBytes:!0,decodeBitStrings:!0}),typeof e=="boolean"&&(e={strict:e,parseAllBytes:!0,decodeBitStrings:!0}),"strict"in e||(e.strict=!0),"parseAllBytes"in e||(e.parseAllBytes=!0),"decodeBitStrings"in e||(e.decodeBitStrings=!0),"maxDepth"in e||(e.maxDepth=S.maxDepth),typeof t=="string"&&(t=L.util.createBuffer(t));var r=t.bytes(),i=t.length(),a=mt(t,t.length(),0,e);if(e.parseAllBytes&&t.length()!==0){var n=new Error("Unparsed DER bytes remain after ASN.1 parsing.");throw n.byteCount=i,n.remaining=t.length(),n}return ge(r.slice(0,i-t.length())),a};function ge(t){if(/[\u0100-\uffff]/.test(t))throw new Error("ASN.1 data contains a character above 0xFF.")}function mt(t,e,r,i){if(r>=i.maxDepth)throw new Error("ASN.1 parsing error: Max depth exceeded.");var a,n=t.read;pt(t,e,2);var s=t.getByte();e--;var o=s&192,u=s&31;a=t.length();var f=wr(t,e);if(e-=a-t.length(),f!==void 0&&f>e){if(i.strict){var h=new Error("Too few bytes to read ASN.1 value.");throw h.available=t.length(),h.remaining=e,h.requested=f,h}f=e}var l,d,m=(s&32)===32;if(m)if(l=[],f===void 0)for(;;){if(pt(t,e,2),t.bytes(2)==="\0\0"){t.getBytes(2),e-=2;break}a=t.length(),l.push(mt(t,e,r+1,i)),e-=a-t.length()}else for(;f>0;)a=t.length(),l.push(mt(t,f,r+1,i)),e-=a-t.length(),f-=a-t.length();if(l===void 0&&o===S.Class.UNIVERSAL&&u===S.Type.BITSTRING&&(d=t.bytes(f)),l===void 0&&i.decodeBitStrings&&o===S.Class.UNIVERSAL&&u===S.Type.BITSTRING&&f>1){var y=t.read,B=e,C=0;if(u===S.Type.BITSTRING&&(pt(t,e,1),C=t.getByte(),e--),C===0)try{a=t.length();var T={strict:!0,decodeBitStrings:!1,maxDepth:i.maxDepth},I=mt(t,f-1,r+1,T),k=a-t.length();e-=k,u==S.Type.BITSTRING&&k++;var V=I.tagClass;k===f&&(V===S.Class.UNIVERSAL||V===S.Class.CONTEXT_SPECIFIC)&&(l=[I])}catch{}l===void 0&&(t.read=y,e=B)}if(l===void 0){if(f===void 0){if(i.strict)throw new Error("Non-constructed ASN.1 object of indefinite length.");f=e}if(u===S.Type.BMPSTRING)for(l="";f>0;f-=2)pt(t,e,2),l+=String.fromCharCode(t.getInt16()),e-=2;else l=t.getBytes(f),e-=f}var O=d===void 0?null:{bitStringContents:d},M=S.create(o,u,m,l,O);if(m&&o===S.Class.UNIVERSAL&&u===S.Type.SEQUENCE){var st=t.read;t.read=n,Object.defineProperty(M,"receivedBytes",{value:t.bytes(st-n)}),t.read=st}return M}S.toDer=function(t){var e=L.util.createBuffer(),r=t.tagClass|t.type,i=L.util.createBuffer(),a=!1;if("bitStringContents"in t&&(a=!0,t.original&&(a=S.equals(t,t.original))),a)i.putBytes(t.bitStringContents);else if(t.composed){t.constructed?r|=32:i.putByte(0);for(var n=0;n<t.value.length;++n)t.value[n]!==void 0&&i.putBuffer(S.toDer(t.value[n]))}else if(t.type===S.Type.BMPSTRING)for(var n=0;n<t.value.length;++n)i.putInt16(t.value.charCodeAt(n));else ge(t.value),t.type===S.Type.INTEGER&&t.value.length>1&&(t.value.charCodeAt(0)===0&&(t.value.charCodeAt(1)&128)===0||t.value.charCodeAt(0)===255&&(t.value.charCodeAt(1)&128)===128)?i.putBytes(t.value.substr(1)):i.putBytes(t.value);if(e.putByte(r),i.length()<=127)e.putByte(i.length()&127);else{var s=i.length(),o="";do o+=String.fromCharCode(s&255),s=s>>>8;while(s>0);e.putByte(o.length|128);for(var n=o.length-1;n>=0;--n)e.putByte(o.charCodeAt(n))}return e.putBuffer(i),e};S.oidToDer=function(t){if(!/^(0|[1-9][0-9]*)(\.(0|[1-9][0-9]*))+$/.test(t))throw new Error("Invalid OID; expected two or more decimal arcs separated by dots.");var e=t.split("."),r=L.util.createBuffer(),i=parseInt(e[0],10),a=parseInt(e[1],10);if(!(i>=0&&i<=2&&a>=0)||i<2&&a>39)throw new Error("Invalid OID; the first two arcs are out of range.");for(var n,s,o,u,f=1;f<e.length;++f){if(n=!0,s=[],o=f===1?40*i+a:parseInt(e[f],10),o>4294967295)throw new Error("OID value too large; max is 32-bits.");do u=o&127,o=o>>>7,n||(u|=128),s.push(u),n=!1;while(o>0);for(var h=s.length-1;h>=0;--h)r.putByte(s[h])}return r};S.derToOid=function(t){var e;typeof t=="string"&&(t=L.util.createBuffer(t));for(var r,i=0,a=!0;t.length()>0;){if(i>70368744177663)throw new Error("OID value too large; max is 53-bits.");r=t.getByte(),i=i*128,r&128?i+=r&127:(i+=r,a?(e=i<80?Math.floor(i/40)+"."+i%40:"2."+(i-80),a=!1):e+="."+i,i=0)}return e};function ve(t,e,r,i,a,n){if(!(t>=0&&e>=0&&e<=11&&r>=1&&i>=0&&i<=23&&a>=0&&a<=59&&n>=0&&n<=60))return!1;var s=new Date(0);return s.setUTCFullYear(t,e+1,0),r<=s.getUTCDate()}function ye(t){var e=/([+-])(\d\d)'?(\d\d)'?$/.exec(t);if(!e)return null;var r=parseInt(e[2],10),i=parseInt(e[3],10);return r>23||i>59?NaN:(r*60+i)*(e[1]==="+"?6e4:-6e4)}S.utcTimeToDate=function(t){var e=new Date,r=parseInt(t.substr(0,2),10);r=r>=50?1900+r:2e3+r;var i=parseInt(t.substr(2,2),10)-1,a=parseInt(t.substr(4,2),10),n=parseInt(t.substr(6,2),10),s=parseInt(t.substr(8,2),10),o=0;if(t.length>11){var u=t.charAt(10),f=10;u!=="+"&&u!=="-"&&(o=parseInt(t.substr(10,2),10),f+=2)}if(!ve(r,i,a,n,s,o))return new Date(NaN);if(e.setUTCFullYear(r,i,a),e.setUTCHours(n,s,o,0),f&&(u=t.charAt(f),u==="+"||u==="-")){var h=ye(t.substr(f));e.setTime(h===null?NaN:+e-h)}return e};S.generalizedTimeToDate=function(t){var e=new Date,r=parseInt(t.substr(0,4),10),i=parseInt(t.substr(4,2),10)-1,a=parseInt(t.substr(6,2),10),n=parseInt(t.substr(8,2),10),s=parseInt(t.substr(10,2),10),o=parseInt(t.substr(12,2),10),u=0,f=0,h=!1;t.charAt(t.length-1)==="Z"&&(h=!0);var l=ye(t);if(l!==null&&(f=-l,h=!0),!ve(r,i,a,n,s,o))return new Date(NaN);if(t.charAt(14)==="."){var d=/^\.\d+/.exec(t.substr(14));u=d?parseFloat(d[0])*1e3:NaN}return h?(e.setUTCFullYear(r,i,a),e.setUTCHours(n,s,o,u),e.setTime(+e+f)):(e.setFullYear(r,i,a),e.setHours(n,s,o,u)),e};S.dateToUtcTime=function(t){if(typeof t=="string")return t;var e="",r=[];r.push((""+t.getUTCFullYear()).substr(2)),r.push(""+(t.getUTCMonth()+1)),r.push(""+t.getUTCDate()),r.push(""+t.getUTCHours()),r.push(""+t.getUTCMinutes()),r.push(""+t.getUTCSeconds());for(var i=0;i<r.length;++i)r[i].length<2&&(e+="0"),e+=r[i];return e+="Z",e};S.dateToGeneralizedTime=function(t){if(typeof t=="string")return t;var e="",r=[];r.push(""+t.getUTCFullYear()),r.push(""+(t.getUTCMonth()+1)),r.push(""+t.getUTCDate()),r.push(""+t.getUTCHours()),r.push(""+t.getUTCMinutes()),r.push(""+t.getUTCSeconds());for(var i=0;i<r.length;++i)r[i].length<2&&(e+="0"),e+=r[i];return e+="Z",e};S.integerToDer=function(t){var e=L.util.createBuffer();if(t>=-128&&t<128)return e.putSignedInt(t,8);if(t>=-32768&&t<32768)return e.putSignedInt(t,16);if(t>=-8388608&&t<8388608)return e.putSignedInt(t,24);if(t>=-2147483648&&t<2147483648)return e.putSignedInt(t,32);var r=new Error("Integer too large; max is 32-bits.");throw r.integer=t,r};S.derToInteger=function(t){typeof t=="string"&&(t=L.util.createBuffer(t));var e=t.length()*8;if(e>32)throw new Error("Integer too large; max is 32-bits.");return t.getSignedInt(e)};S.validate=function(t,e,r,i){var a=!1;if((t.tagClass===e.tagClass||typeof e.tagClass>"u")&&(t.type===e.type||typeof e.type>"u"))if(t.constructed===e.constructed||typeof e.constructed>"u"){if(a=!0,e.value&&L.util.isArray(e.value))for(var n=0,s=0;a&&s<e.value.length;++s){var o=e.value[s];a=!!o.optional;var u=t.value[n];if(!u){o.optional||(a=!1,i&&i.push("["+e.name+'] Missing required element. Expected tag class "'+o.tagClass+'", type "'+o.type+'"'));continue}var f=typeof o.tagClass<"u"&&typeof o.type<"u";if(f&&(u.tagClass!==o.tagClass||u.type!==o.type))if(o.optional){a=!0;continue}else{a=!1,i&&i.push("["+e.name+"] Tag mismatch. Expected ("+o.tagClass+","+o.type+"), got ("+u.tagClass+","+u.type+")");break}var h=S.validate(u,o,r,i);if(h)++n,a=!0;else if(o.optional)a=!0;else{a=!1;break}}if(a&&r&&(e.capture&&(r[e.capture]=t.value),e.captureAsn1&&(r[e.captureAsn1]=t),e.captureBitStringContents&&"bitStringContents"in t&&(r[e.captureBitStringContents]=t.bitStringContents),e.captureBitStringValue&&"bitStringContents"in t)){var l;if(t.bitStringContents.length<2)r[e.captureBitStringValue]="";else{var d=t.bitStringContents.charCodeAt(0);if(d!==0)throw new Error("captureBitStringValue only supported for zero unused bits");r[e.captureBitStringValue]=t.bitStringContents.slice(1)}}}else i&&i.push("["+e.name+'] Expected constructed "'+e.constructed+'", got "'+t.constructed+'"');else i&&(t.tagClass!==e.tagClass&&i.push("["+e.name+'] Expected tag class "'+e.tagClass+'", got "'+t.tagClass+'"'),t.type!==e.type&&i.push("["+e.name+'] Expected type "'+e.type+'", got "'+t.type+'"'));return a};var de=/[^\\u0000-\\u00ff]/;S.prettyPrint=function(t,e,r){var i="";e=e||0,r=r||2,e>0&&(i+=`
`);for(var a="",n=0;n<e*r;++n)a+=" ";switch(i+=a+"Tag: ",t.tagClass){case S.Class.UNIVERSAL:i+="Universal:";break;case S.Class.APPLICATION:i+="Application:";break;case S.Class.CONTEXT_SPECIFIC:i+="Context-Specific:";break;case S.Class.PRIVATE:i+="Private:";break}if(t.tagClass===S.Class.UNIVERSAL)switch(i+=t.type,t.type){case S.Type.NONE:i+=" (None)";break;case S.Type.BOOLEAN:i+=" (Boolean)";break;case S.Type.INTEGER:i+=" (Integer)";break;case S.Type.BITSTRING:i+=" (Bit string)";break;case S.Type.OCTETSTRING:i+=" (Octet string)";break;case S.Type.NULL:i+=" (Null)";break;case S.Type.OID:i+=" (Object Identifier)";break;case S.Type.ODESC:i+=" (Object Descriptor)";break;case S.Type.EXTERNAL:i+=" (External or Instance of)";break;case S.Type.REAL:i+=" (Real)";break;case S.Type.ENUMERATED:i+=" (Enumerated)";break;case S.Type.EMBEDDED:i+=" (Embedded PDV)";break;case S.Type.UTF8:i+=" (UTF8)";break;case S.Type.ROID:i+=" (Relative Object Identifier)";break;case S.Type.SEQUENCE:i+=" (Sequence)";break;case S.Type.SET:i+=" (Set)";break;case S.Type.PRINTABLESTRING:i+=" (Printable String)";break;case S.Type.IA5String:i+=" (IA5String (ASCII))";break;case S.Type.UTCTIME:i+=" (UTC time)";break;case S.Type.GENERALIZEDTIME:i+=" (Generalized time)";break;case S.Type.BMPSTRING:i+=" (BMP String)";break}else i+=t.type;if(i+=`
`,i+=a+"Constructed: "+t.constructed+`
`,t.composed){for(var s=0,o="",n=0;n<t.value.length;++n)t.value[n]!==void 0&&(s+=1,o+=S.prettyPrint(t.value[n],e+1,r),n+1<t.value.length&&(o+=","));i+=a+"Sub values: "+s+o}else{if(i+=a+"Value: ",t.type===S.Type.OID){var u=S.derToOid(t.value);i+=u,L.pki&&L.pki.oids&&u in L.pki.oids&&(i+=" ("+L.pki.oids[u]+") ")}if(t.type===S.Type.INTEGER)try{i+=S.derToInteger(t.value)}catch{i+="0x"+L.util.bytesToHex(t.value)}else if(t.type===S.Type.BITSTRING){if(t.value.length>1?i+="0x"+L.util.bytesToHex(t.value.slice(1)):i+="(none)",t.value.length>0){var f=t.value.charCodeAt(0);f==1?i+=" (1 unused bit shown)":f>1&&(i+=" ("+f+" unused bits shown)")}}else if(t.type===S.Type.OCTETSTRING)de.test(t.value)||(i+="("+t.value+") "),i+="0x"+L.util.bytesToHex(t.value);else if(t.type===S.Type.UTF8)try{i+=L.util.decodeUtf8(t.value)}catch(h){if(h.message==="URI malformed")i+="0x"+L.util.bytesToHex(t.value)+" (malformed UTF8)";else throw h}else t.type===S.Type.PRINTABLESTRING||t.type===S.Type.IA5String?i+=t.value:de.test(t.value)?i+="0x"+L.util.bytesToHex(t.value):t.value.length===0?i+="[null]":i+=t.value}return i}});var Vt=P((Ua,be)=>{var St=F();q();be.exports=St.jsbn=St.jsbn||{};var $,_r=0xdeadbeefcafe,Se=(_r&16777215)==15715070;function g(t,e,r){this.data=[],t!=null&&(typeof t=="number"?this.fromNumber(t,e,r):e==null&&typeof t!="string"?this.fromString(t,256):this.fromString(t,e))}St.jsbn.BigInteger=g;function _(){return new g(null)}function xr(t,e,r,i,a,n){for(;--n>=0;){var s=e*this.data[t++]+r.data[i]+a;a=Math.floor(s/67108864),r.data[i++]=s&67108863}return a}function Nr(t,e,r,i,a,n){for(var s=e&32767,o=e>>15;--n>=0;){var u=this.data[t]&32767,f=this.data[t++]>>15,h=o*u+f*s;u=s*u+((h&32767)<<15)+r.data[i]+(a&1073741823),a=(u>>>30)+(h>>>15)+o*f+(a>>>30),r.data[i++]=u&1073741823}return a}function Be(t,e,r,i,a,n){for(var s=e&16383,o=e>>14;--n>=0;){var u=this.data[t]&16383,f=this.data[t++]>>14,h=o*u+f*s;u=s*u+((h&16383)<<14)+r.data[i]+a,a=(u>>28)+(h>>14)+o*f,r.data[i++]=u&268435455}return a}St.util.isNodejs?(g.prototype.am=Be,$=28):Se&&navigator.appName=="Microsoft Internet Explorer"?(g.prototype.am=Nr,$=30):Se&&navigator.appName!="Netscape"?(g.prototype.am=xr,$=26):(g.prototype.am=Be,$=28);g.prototype.DB=$;g.prototype.DM=(1<<$)-1;g.prototype.DV=1<<$;var Mt=52;g.prototype.FV=Math.pow(2,Mt);g.prototype.F1=Mt-$;g.prototype.F2=2*$-Mt;var Lr="0123456789abcdefghijklmnopqrstuvwxyz",Bt=new Array,ot,z;ot=48;for(z=0;z<=9;++z)Bt[ot++]=z;ot=97;for(z=10;z<36;++z)Bt[ot++]=z;ot=65;for(z=10;z<36;++z)Bt[ot++]=z;function Ce(t){return Lr.charAt(t)}function Ee(t,e){var r=Bt[t.charCodeAt(e)];return r??-1}function Rr(t){for(var e=this.t-1;e>=0;--e)t.data[e]=this.data[e];t.t=this.t,t.s=this.s}function kr(t){this.t=1,this.s=t<0?-1:0,t>0?this.data[0]=t:t<-1?this.data[0]=t+this.DV:this.t=0}function et(t){var e=_();return e.fromInt(t),e}function Dr(t,e){var r;if(e==16)r=4;else if(e==8)r=3;else if(e==256)r=8;else if(e==2)r=1;else if(e==32)r=5;else if(e==4)r=2;else{this.fromRadix(t,e);return}this.t=0,this.s=0;for(var i=t.length,a=!1,n=0;--i>=0;){var s=r==8?t[i]&255:Ee(t,i);if(s<0){t.charAt(i)=="-"&&(a=!0);continue}a=!1,n==0?this.data[this.t++]=s:n+r>this.DB?(this.data[this.t-1]|=(s&(1<<this.DB-n)-1)<<n,this.data[this.t++]=s>>this.DB-n):this.data[this.t-1]|=s<<n,n+=r,n>=this.DB&&(n-=this.DB)}r==8&&(t[0]&128)!=0&&(this.s=-1,n>0&&(this.data[this.t-1]|=(1<<this.DB-n)-1<<n)),this.clamp(),a&&g.ZERO.subTo(this,this)}function Ur(){for(var t=this.s&this.DM;this.t>0&&this.data[this.t-1]==t;)--this.t}function Pr(t){if(this.s<0)return"-"+this.negate().toString(t);var e;if(t==16)e=4;else if(t==8)e=3;else if(t==2)e=1;else if(t==32)e=5;else if(t==4)e=2;else return this.toRadix(t);var r=(1<<e)-1,i,a=!1,n="",s=this.t,o=this.DB-s*this.DB%e;if(s-- >0)for(o<this.DB&&(i=this.data[s]>>o)>0&&(a=!0,n=Ce(i));s>=0;)o<e?(i=(this.data[s]&(1<<o)-1)<<e-o,i|=this.data[--s]>>(o+=this.DB-e)):(i=this.data[s]>>(o-=e)&r,o<=0&&(o+=this.DB,--s)),i>0&&(a=!0),a&&(n+=Ce(i));return a?n:"0"}function Fr(){var t=_();return g.ZERO.subTo(this,t),t}function Or(){return this.s<0?this.negate():this}function Mr(t){var e=this.s-t.s;if(e!=0)return e;var r=this.t;if(e=r-t.t,e!=0)return this.s<0?-e:e;for(;--r>=0;)if((e=this.data[r]-t.data[r])!=0)return e;return 0}function Ct(t){var e=1,r;return(r=t>>>16)!=0&&(t=r,e+=16),(r=t>>8)!=0&&(t=r,e+=8),(r=t>>4)!=0&&(t=r,e+=4),(r=t>>2)!=0&&(t=r,e+=2),(r=t>>1)!=0&&(t=r,e+=1),e}function Kr(){return this.t<=0?0:this.DB*(this.t-1)+Ct(this.data[this.t-1]^this.s&this.DM)}function Vr(t,e){var r;for(r=this.t-1;r>=0;--r)e.data[r+t]=this.data[r];for(r=t-1;r>=0;--r)e.data[r]=0;e.t=this.t+t,e.s=this.s}function qr(t,e){for(var r=t;r<this.t;++r)e.data[r-t]=this.data[r];e.t=Math.max(this.t-t,0),e.s=this.s}function zr(t,e){var r=t%this.DB,i=this.DB-r,a=(1<<i)-1,n=Math.floor(t/this.DB),s=this.s<<r&this.DM,o;for(o=this.t-1;o>=0;--o)e.data[o+n+1]=this.data[o]>>i|s,s=(this.data[o]&a)<<r;for(o=n-1;o>=0;--o)e.data[o]=0;e.data[n]=s,e.t=this.t+n+1,e.s=this.s,e.clamp()}function Gr(t,e){e.s=this.s;var r=Math.floor(t/this.DB);if(r>=this.t){e.t=0;return}var i=t%this.DB,a=this.DB-i,n=(1<<i)-1;e.data[0]=this.data[r]>>i;for(var s=r+1;s<this.t;++s)e.data[s-r-1]|=(this.data[s]&n)<<a,e.data[s-r]=this.data[s]>>i;i>0&&(e.data[this.t-r-1]|=(this.s&n)<<a),e.t=this.t-r,e.clamp()}function Hr(t,e){for(var r=0,i=0,a=Math.min(t.t,this.t);r<a;)i+=this.data[r]-t.data[r],e.data[r++]=i&this.DM,i>>=this.DB;if(t.t<this.t){for(i-=t.s;r<this.t;)i+=this.data[r],e.data[r++]=i&this.DM,i>>=this.DB;i+=this.s}else{for(i+=this.s;r<t.t;)i-=t.data[r],e.data[r++]=i&this.DM,i>>=this.DB;i-=t.s}e.s=i<0?-1:0,i<-1?e.data[r++]=this.DV+i:i>0&&(e.data[r++]=i),e.t=r,e.clamp()}function Wr(t,e){var r=this.abs(),i=t.abs(),a=r.t;for(e.t=a+i.t;--a>=0;)e.data[a]=0;for(a=0;a<i.t;++a)e.data[a+r.t]=r.am(0,i.data[a],e,a,0,r.t);e.s=0,e.clamp(),this.s!=t.s&&g.ZERO.subTo(e,e)}function Qr(t){for(var e=this.abs(),r=t.t=2*e.t;--r>=0;)t.data[r]=0;for(r=0;r<e.t-1;++r){var i=e.am(r,e.data[r],t,2*r,0,1);(t.data[r+e.t]+=e.am(r+1,2*e.data[r],t,2*r+1,i,e.t-r-1))>=e.DV&&(t.data[r+e.t]-=e.DV,t.data[r+e.t+1]=1)}t.t>0&&(t.data[t.t-1]+=e.am(r,e.data[r],t,2*r,0,1)),t.s=0,t.clamp()}function Zr(t,e,r){var i=t.abs();if(!(i.t<=0)){var a=this.abs();if(a.t<i.t){e?.fromInt(0),r!=null&&this.copyTo(r);return}r==null&&(r=_());var n=_(),s=this.s,o=t.s,u=this.DB-Ct(i.data[i.t-1]);u>0?(i.lShiftTo(u,n),a.lShiftTo(u,r)):(i.copyTo(n),a.copyTo(r));var f=n.t,h=n.data[f-1];if(h!=0){var l=h*(1<<this.F1)+(f>1?n.data[f-2]>>this.F2:0),d=this.FV/l,m=(1<<this.F1)/l,y=1<<this.F2,B=r.t,C=B-f,T=e??_();for(n.dlShiftTo(C,T),r.compareTo(T)>=0&&(r.data[r.t++]=1,r.subTo(T,r)),g.ONE.dlShiftTo(f,T),T.subTo(n,n);n.t<f;)n.data[n.t++]=0;for(;--C>=0;){var I=r.data[--B]==h?this.DM:Math.floor(r.data[B]*d+(r.data[B-1]+y)*m);if((r.data[B]+=n.am(0,I,r,C,0,f))<I)for(n.dlShiftTo(C,T),r.subTo(T,r);r.data[B]<--I;)r.subTo(T,r)}e!=null&&(r.drShiftTo(f,e),s!=o&&g.ZERO.subTo(e,e)),r.t=f,r.clamp(),u>0&&r.rShiftTo(u,r),s<0&&g.ZERO.subTo(r,r)}}}function Yr(t){var e=_();return this.abs().divRemTo(t,null,e),this.s<0&&e.compareTo(g.ZERO)>0&&t.subTo(e,e),e}function it(t){this.m=t}function Jr(t){return t.s<0||t.compareTo(this.m)>=0?t.mod(this.m):t}function Xr(t){return t}function $r(t){t.divRemTo(this.m,null,t)}function jr(t,e,r){t.multiplyTo(e,r),this.reduce(r)}function ti(t,e){t.squareTo(e),this.reduce(e)}it.prototype.convert=Jr;it.prototype.revert=Xr;it.prototype.reduce=$r;it.prototype.mulTo=jr;it.prototype.sqrTo=ti;function ei(){if(this.t<1)return 0;var t=this.data[0];if((t&1)==0)return 0;var e=t&3;return e=e*(2-(t&15)*e)&15,e=e*(2-(t&255)*e)&255,e=e*(2-((t&65535)*e&65535))&65535,e=e*(2-t*e%this.DV)%this.DV,e>0?this.DV-e:-e}function at(t){this.m=t,this.mp=t.invDigit(),this.mpl=this.mp&32767,this.mph=this.mp>>15,this.um=(1<<t.DB-15)-1,this.mt2=2*t.t}function ri(t){var e=_();return t.abs().dlShiftTo(this.m.t,e),e.divRemTo(this.m,null,e),t.s<0&&e.compareTo(g.ZERO)>0&&this.m.subTo(e,e),e}function ii(t){var e=_();return t.copyTo(e),this.reduce(e),e}function ai(t){for(;t.t<=this.mt2;)t.data[t.t++]=0;for(var e=0;e<this.m.t;++e){var r=t.data[e]&32767,i=r*this.mpl+((r*this.mph+(t.data[e]>>15)*this.mpl&this.um)<<15)&t.DM;for(r=e+this.m.t,t.data[r]+=this.m.am(0,i,t,e,0,this.m.t);t.data[r]>=t.DV;)t.data[r]-=t.DV,t.data[++r]++}t.clamp(),t.drShiftTo(this.m.t,t),t.compareTo(this.m)>=0&&t.subTo(this.m,t)}function ni(t,e){t.squareTo(e),this.reduce(e)}function si(t,e,r){t.multiplyTo(e,r),this.reduce(r)}at.prototype.convert=ri;at.prototype.revert=ii;at.prototype.reduce=ai;at.prototype.mulTo=si;at.prototype.sqrTo=ni;function oi(){return(this.t>0?this.data[0]&1:this.s)==0}function fi(t,e){if(t>4294967295||t<1)return g.ONE;var r=_(),i=_(),a=e.convert(this),n=Ct(t)-1;for(a.copyTo(r);--n>=0;)if(e.sqrTo(r,i),(t&1<<n)>0)e.mulTo(i,a,r);else{var s=r;r=i,i=s}return e.revert(r)}function ui(t,e){var r;return t<256||e.isEven()?r=new it(e):r=new at(e),this.exp(t,r)}g.prototype.copyTo=Rr;g.prototype.fromInt=kr;g.prototype.fromString=Dr;g.prototype.clamp=Ur;g.prototype.dlShiftTo=Vr;g.prototype.drShiftTo=qr;g.prototype.lShiftTo=zr;g.prototype.rShiftTo=Gr;g.prototype.subTo=Hr;g.prototype.multiplyTo=Wr;g.prototype.squareTo=Qr;g.prototype.divRemTo=Zr;g.prototype.invDigit=ei;g.prototype.isEven=oi;g.prototype.exp=fi;g.prototype.toString=Pr;g.prototype.negate=Fr;g.prototype.abs=Or;g.prototype.compareTo=Mr;g.prototype.bitLength=Kr;g.prototype.mod=Yr;g.prototype.modPowInt=ui;g.ZERO=et(0);g.ONE=et(1);function hi(){var t=_();return this.copyTo(t),t}function li(){if(this.s<0){if(this.t==1)return this.data[0]-this.DV;if(this.t==0)return-1}else{if(this.t==1)return this.data[0];if(this.t==0)return 0}return(this.data[1]&(1<<32-this.DB)-1)<<this.DB|this.data[0]}function ci(){return this.t==0?this.s:this.data[0]<<24>>24}function pi(){return this.t==0?this.s:this.data[0]<<16>>16}function di(t){return Math.floor(Math.LN2*this.DB/Math.log(t))}function gi(){return this.s<0?-1:this.t<=0||this.t==1&&this.data[0]<=0?0:1}function vi(t){if(t==null&&(t=10),this.signum()==0||t<2||t>36)return"0";var e=this.chunkSize(t),r=Math.pow(t,e),i=et(r),a=_(),n=_(),s="";for(this.divRemTo(i,a,n);a.signum()>0;)s=(r+n.intValue()).toString(t).substr(1)+s,a.divRemTo(i,a,n);return n.intValue().toString(t)+s}function yi(t,e){this.fromInt(0),e==null&&(e=10);for(var r=this.chunkSize(e),i=Math.pow(e,r),a=!1,n=0,s=0,o=0;o<t.length;++o){var u=Ee(t,o);if(u<0){t.charAt(o)=="-"&&this.signum()==0&&(a=!0);continue}s=e*s+u,++n>=r&&(this.dMultiply(i),this.dAddOffset(s,0),n=0,s=0)}n>0&&(this.dMultiply(Math.pow(e,n)),this.dAddOffset(s,0)),a&&g.ZERO.subTo(this,this)}function mi(t,e,r){if(typeof e=="number")if(t<2)this.fromInt(1);else for(this.fromNumber(t,r),this.testBit(t-1)||this.bitwiseTo(g.ONE.shiftLeft(t-1),Kt,this),this.isEven()&&this.dAddOffset(1,0);!this.isProbablePrime(e);)this.dAddOffset(2,0),this.bitLength()>t&&this.subTo(g.ONE.shiftLeft(t-1),this);else{var i=new Array,a=t&7;i.length=(t>>3)+1,e.nextBytes(i),a>0?i[0]&=(1<<a)-1:i[0]=0,this.fromString(i,256)}}function Si(){var t=this.t,e=new Array;e[0]=this.s;var r=this.DB-t*this.DB%8,i,a=0;if(t-- >0)for(r<this.DB&&(i=this.data[t]>>r)!=(this.s&this.DM)>>r&&(e[a++]=i|this.s<<this.DB-r);t>=0;)r<8?(i=(this.data[t]&(1<<r)-1)<<8-r,i|=this.data[--t]>>(r+=this.DB-8)):(i=this.data[t]>>(r-=8)&255,r<=0&&(r+=this.DB,--t)),(i&128)!=0&&(i|=-256),a==0&&(this.s&128)!=(i&128)&&++a,(a>0||i!=this.s)&&(e[a++]=i);return e}function Bi(t){return this.compareTo(t)==0}function Ci(t){return this.compareTo(t)<0?this:t}function Ei(t){return this.compareTo(t)>0?this:t}function Ti(t,e,r){var i,a,n=Math.min(t.t,this.t);for(i=0;i<n;++i)r.data[i]=e(this.data[i],t.data[i]);if(t.t<this.t){for(a=t.s&this.DM,i=n;i<this.t;++i)r.data[i]=e(this.data[i],a);r.t=this.t}else{for(a=this.s&this.DM,i=n;i<t.t;++i)r.data[i]=e(a,t.data[i]);r.t=t.t}r.s=e(this.s,t.s),r.clamp()}function Ai(t,e){return t&e}function Ii(t){var e=_();return this.bitwiseTo(t,Ai,e),e}function Kt(t,e){return t|e}function bi(t){var e=_();return this.bitwiseTo(t,Kt,e),e}function Te(t,e){return t^e}function wi(t){var e=_();return this.bitwiseTo(t,Te,e),e}function Ae(t,e){return t&~e}function _i(t){var e=_();return this.bitwiseTo(t,Ae,e),e}function xi(){for(var t=_(),e=0;e<this.t;++e)t.data[e]=this.DM&~this.data[e];return t.t=this.t,t.s=~this.s,t}function Ni(t){var e=_();return t<0?this.rShiftTo(-t,e):this.lShiftTo(t,e),e}function Li(t){var e=_();return t<0?this.lShiftTo(-t,e):this.rShiftTo(t,e),e}function Ri(t){if(t==0)return-1;var e=0;return(t&65535)==0&&(t>>=16,e+=16),(t&255)==0&&(t>>=8,e+=8),(t&15)==0&&(t>>=4,e+=4),(t&3)==0&&(t>>=2,e+=2),(t&1)==0&&++e,e}function ki(){for(var t=0;t<this.t;++t)if(this.data[t]!=0)return t*this.DB+Ri(this.data[t]);return this.s<0?this.t*this.DB:-1}function Di(t){for(var e=0;t!=0;)t&=t-1,++e;return e}function Ui(){for(var t=0,e=this.s&this.DM,r=0;r<this.t;++r)t+=Di(this.data[r]^e);return t}function Pi(t){var e=Math.floor(t/this.DB);return e>=this.t?this.s!=0:(this.data[e]&1<<t%this.DB)!=0}function Fi(t,e){var r=g.ONE.shiftLeft(t);return this.bitwiseTo(r,e,r),r}function Oi(t){return this.changeBit(t,Kt)}function Mi(t){return this.changeBit(t,Ae)}function Ki(t){return this.changeBit(t,Te)}function Vi(t,e){for(var r=0,i=0,a=Math.min(t.t,this.t);r<a;)i+=this.data[r]+t.data[r],e.data[r++]=i&this.DM,i>>=this.DB;if(t.t<this.t){for(i+=t.s;r<this.t;)i+=this.data[r],e.data[r++]=i&this.DM,i>>=this.DB;i+=this.s}else{for(i+=this.s;r<t.t;)i+=t.data[r],e.data[r++]=i&this.DM,i>>=this.DB;i+=t.s}e.s=i<0?-1:0,i>0?e.data[r++]=i:i<-1&&(e.data[r++]=this.DV+i),e.t=r,e.clamp()}function qi(t){var e=_();return this.addTo(t,e),e}function zi(t){var e=_();return this.subTo(t,e),e}function Gi(t){var e=_();return this.multiplyTo(t,e),e}function Hi(){var t=_();return this.squareTo(t),t}function Wi(t){var e=_();return this.divRemTo(t,e,null),e}function Qi(t){var e=_();return this.divRemTo(t,null,e),e}function Zi(t){var e=_(),r=_();return this.divRemTo(t,e,r),new Array(e,r)}function Yi(t){this.data[this.t]=this.am(0,t-1,this,0,0,this.t),++this.t,this.clamp()}function Ji(t,e){if(t!=0){for(;this.t<=e;)this.data[this.t++]=0;for(this.data[e]+=t;this.data[e]>=this.DV;)this.data[e]-=this.DV,++e>=this.t&&(this.data[this.t++]=0),++this.data[e]}}function dt(){}function Ie(t){return t}function Xi(t,e,r){t.multiplyTo(e,r)}function $i(t,e){t.squareTo(e)}dt.prototype.convert=Ie;dt.prototype.revert=Ie;dt.prototype.mulTo=Xi;dt.prototype.sqrTo=$i;function ji(t){return this.exp(t,new dt)}function ta(t,e,r){var i=Math.min(this.t+t.t,e);for(r.s=0,r.t=i;i>0;)r.data[--i]=0;var a;for(a=r.t-this.t;i<a;++i)r.data[i+this.t]=this.am(0,t.data[i],r,i,0,this.t);for(a=Math.min(t.t,e);i<a;++i)this.am(0,t.data[i],r,i,0,e-i);r.clamp()}function ea(t,e,r){--e;var i=r.t=this.t+t.t-e;for(r.s=0;--i>=0;)r.data[i]=0;for(i=Math.max(e-this.t,0);i<t.t;++i)r.data[this.t+i-e]=this.am(e-i,t.data[i],r,0,0,this.t+i-e);r.clamp(),r.drShiftTo(1,r)}function ft(t){this.r2=_(),this.q3=_(),g.ONE.dlShiftTo(2*t.t,this.r2),this.mu=this.r2.divide(t),this.m=t}function ra(t){if(t.s<0||t.t>2*this.m.t)return t.mod(this.m);if(t.compareTo(this.m)<0)return t;var e=_();return t.copyTo(e),this.reduce(e),e}function ia(t){return t}function aa(t){for(t.drShiftTo(this.m.t-1,this.r2),t.t>this.m.t+1&&(t.t=this.m.t+1,t.clamp()),this.mu.multiplyUpperTo(this.r2,this.m.t+1,this.q3),this.m.multiplyLowerTo(this.q3,this.m.t+1,this.r2);t.compareTo(this.r2)<0;)t.dAddOffset(1,this.m.t+1);for(t.subTo(this.r2,t);t.compareTo(this.m)>=0;)t.subTo(this.m,t)}function na(t,e){t.squareTo(e),this.reduce(e)}function sa(t,e,r){t.multiplyTo(e,r),this.reduce(r)}ft.prototype.convert=ra;ft.prototype.revert=ia;ft.prototype.reduce=aa;ft.prototype.mulTo=sa;ft.prototype.sqrTo=na;function oa(t,e){var r=t.bitLength(),i,a=et(1),n;if(r<=0)return a;r<18?i=1:r<48?i=3:r<144?i=4:r<768?i=5:i=6,r<8?n=new it(e):e.isEven()?n=new ft(e):n=new at(e);var s=new Array,o=3,u=i-1,f=(1<<i)-1;if(s[1]=n.convert(this),i>1){var h=_();for(n.sqrTo(s[1],h);o<=f;)s[o]=_(),n.mulTo(h,s[o-2],s[o]),o+=2}var l=t.t-1,d,m=!0,y=_(),B;for(r=Ct(t.data[l])-1;l>=0;){for(r>=u?d=t.data[l]>>r-u&f:(d=(t.data[l]&(1<<r+1)-1)<<u-r,l>0&&(d|=t.data[l-1]>>this.DB+r-u)),o=i;(d&1)==0;)d>>=1,--o;if((r-=o)<0&&(r+=this.DB,--l),m)s[d].copyTo(a),m=!1;else{for(;o>1;)n.sqrTo(a,y),n.sqrTo(y,a),o-=2;o>0?n.sqrTo(a,y):(B=a,a=y,y=B),n.mulTo(y,s[d],a)}for(;l>=0&&(t.data[l]&1<<r)==0;)n.sqrTo(a,y),B=a,a=y,y=B,--r<0&&(r=this.DB-1,--l)}return n.revert(a)}function fa(t){var e=this.s<0?this.negate():this.clone(),r=t.s<0?t.negate():t.clone();if(e.compareTo(r)<0){var i=e;e=r,r=i}var a=e.getLowestSetBit(),n=r.getLowestSetBit();if(n<0)return e;for(a<n&&(n=a),n>0&&(e.rShiftTo(n,e),r.rShiftTo(n,r));e.signum()>0;)(a=e.getLowestSetBit())>0&&e.rShiftTo(a,e),(a=r.getLowestSetBit())>0&&r.rShiftTo(a,r),e.compareTo(r)>=0?(e.subTo(r,e),e.rShiftTo(1,e)):(r.subTo(e,r),r.rShiftTo(1,r));return n>0&&r.lShiftTo(n,r),r}function ua(t){if(t<=0)return 0;var e=this.DV%t,r=this.s<0?t-1:0;if(this.t>0)if(e==0)r=this.data[0]%t;else for(var i=this.t-1;i>=0;--i)r=(e*r+this.data[i])%t;return r}function ha(t){if(this.signum()<=0||t.signum()<=0)return g.ZERO;var e=t.isEven();if(this.isEven()&&e||t.signum()==0)return g.ZERO;for(var r=t.clone(),i=this.clone(),a=et(1),n=et(0),s=et(0),o=et(1);r.signum()!=0;){for(;r.isEven();)r.rShiftTo(1,r),e?((!a.isEven()||!n.isEven())&&(a.addTo(this,a),n.subTo(t,n)),a.rShiftTo(1,a)):n.isEven()||n.subTo(t,n),n.rShiftTo(1,n);for(;i.isEven();)i.rShiftTo(1,i),e?((!s.isEven()||!o.isEven())&&(s.addTo(this,s),o.subTo(t,o)),s.rShiftTo(1,s)):o.isEven()||o.subTo(t,o),o.rShiftTo(1,o);r.compareTo(i)>=0?(r.subTo(i,r),e&&a.subTo(s,a),n.subTo(o,n)):(i.subTo(r,i),e&&s.subTo(a,s),o.subTo(n,o))}if(i.compareTo(g.ONE)!=0)return g.ZERO;if(o.compareTo(t)>=0)return o.subtract(t);if(o.signum()<0)o.addTo(t,o);else return o;return o.signum()<0?o.add(t):o}var H=[2,3,5,7,11,13,17,19,23,29,31,37,41,43,47,53,59,61,67,71,73,79,83,89,97,101,103,107,109,113,127,131,137,139,149,151,157,163,167,173,179,181,191,193,197,199,211,223,227,229,233,239,241,251,257,263,269,271,277,281,283,293,307,311,313,317,331,337,347,349,353,359,367,373,379,383,389,397,401,409,419,421,431,433,439,443,449,457,461,463,467,479,487,491,499,503,509,521,523,541,547,557,563,569,571,577,587,593,599,601,607,613,617,619,631,641,643,647,653,659,661,673,677,683,691,701,709,719,727,733,739,743,751,757,761,769,773,787,797,809,811,821,823,827,829,839,853,857,859,863,877,881,883,887,907,911,919,929,937,941,947,953,967,971,977,983,991,997],la=(1<<26)/H[H.length-1];function ca(t){var e,r=this.abs();if(r.t==1&&r.data[0]<=H[H.length-1]){for(e=0;e<H.length;++e)if(r.data[0]==H[e])return!0;return!1}if(r.isEven())return!1;for(e=1;e<H.length;){for(var i=H[e],a=e+1;a<H.length&&i<la;)i*=H[a++];for(i=r.modInt(i);e<a;)if(i%H[e++]==0)return!1}return r.millerRabin(t)}function pa(t){var e=this.subtract(g.ONE),r=e.getLowestSetBit();if(r<=0)return!1;for(var i=e.shiftRight(r),a=da(),n,s=0;s<t;++s){do n=new g(this.bitLength(),a);while(n.compareTo(g.ONE)<=0||n.compareTo(e)>=0);var o=n.modPow(i,this);if(o.compareTo(g.ONE)!=0&&o.compareTo(e)!=0){for(var u=1;u++<r&&o.compareTo(e)!=0;)if(o=o.modPowInt(2,this),o.compareTo(g.ONE)==0)return!1;if(o.compareTo(e)!=0)return!1}}return!0}function da(){return{nextBytes:function(t){for(var e=0;e<t.length;++e)t[e]=Math.floor(Math.random()*256)}}}g.prototype.chunkSize=di;g.prototype.toRadix=vi;g.prototype.fromRadix=yi;g.prototype.fromNumber=mi;g.prototype.bitwiseTo=Ti;g.prototype.changeBit=Fi;g.prototype.addTo=Vi;g.prototype.dMultiply=Yi;g.prototype.dAddOffset=Ji;g.prototype.multiplyLowerTo=ta;g.prototype.multiplyUpperTo=ea;g.prototype.modInt=ua;g.prototype.millerRabin=pa;g.prototype.clone=hi;g.prototype.intValue=li;g.prototype.byteValue=ci;g.prototype.shortValue=pi;g.prototype.signum=gi;g.prototype.toByteArray=Si;g.prototype.equals=Bi;g.prototype.min=Ci;g.prototype.max=Ei;g.prototype.and=Ii;g.prototype.or=bi;g.prototype.xor=wi;g.prototype.andNot=_i;g.prototype.not=xi;g.prototype.shiftLeft=Ni;g.prototype.shiftRight=Li;g.prototype.getLowestSetBit=ki;g.prototype.bitCount=Ui;g.prototype.testBit=Pi;g.prototype.setBit=Oi;g.prototype.clearBit=Mi;g.prototype.flipBit=Ki;g.prototype.add=qi;g.prototype.subtract=zi;g.prototype.multiply=Gi;g.prototype.divide=Wi;g.prototype.remainder=Qi;g.prototype.divideAndRemainder=Zi;g.prototype.modPow=oa;g.prototype.modInverse=ha;g.prototype.pow=ji;g.prototype.gcd=fa;g.prototype.isProbablePrime=ca;g.prototype.square=Hi});var _e=P((Pa,we)=>{var D=F();q();we.exports=D.cipher=D.cipher||{};D.cipher.algorithms=D.cipher.algorithms||{};D.cipher.createCipher=function(t,e){var r=t;if(typeof r=="string"&&(r=D.cipher.getAlgorithm(r),r&&(r=r())),!r)throw new Error("Unsupported algorithm: "+t);return new D.cipher.BlockCipher({algorithm:r,key:e,decrypt:!1})};D.cipher.createDecipher=function(t,e){var r=t;if(typeof r=="string"&&(r=D.cipher.getAlgorithm(r),r&&(r=r())),!r)throw new Error("Unsupported algorithm: "+t);return new D.cipher.BlockCipher({algorithm:r,key:e,decrypt:!0})};D.cipher.registerAlgorithm=function(t,e){t=t.toUpperCase(),D.cipher.algorithms[t]=e};D.cipher.getAlgorithm=function(t){return t=t.toUpperCase(),t in D.cipher.algorithms?D.cipher.algorithms[t]:null};var qt=D.cipher.BlockCipher=function(t){this.algorithm=t.algorithm,this.mode=this.algorithm.mode,this.blockSize=this.mode.blockSize,this._finish=!1,this._input=null,this.output=null,this._op=t.decrypt?this.mode.decrypt:this.mode.encrypt,this._decrypt=t.decrypt,this.algorithm.initialize(t)};qt.prototype.start=function(t){t=t||{};var e={};for(var r in t)e[r]=t[r];e.decrypt=this._decrypt,this._finish=!1,this._input=D.util.createBuffer(),this.output=t.output||D.util.createBuffer(),this.mode.start(e)};qt.prototype.update=function(t){for(t&&this._input.putBuffer(t);!this._op.call(this.mode,this._input,this.output,this._finish)&&!this._finish;);this._input.compact()};qt.prototype.finish=function(t){t&&(this.mode.name==="ECB"||this.mode.name==="CBC")&&(this.mode.pad=function(r){return t(this.blockSize,r,!1)},this.mode.unpad=function(r){return t(this.blockSize,r,!0)});var e={};return e.decrypt=this._decrypt,e.overflow=this._input.length()%this.blockSize,!(!this._decrypt&&this.mode.pad&&!this.mode.pad(this._input,e)||(this._finish=!0,this.update(),this._decrypt&&this.mode.unpad&&!this.mode.unpad(this.output,e))||this.mode.afterFinish&&!this.mode.afterFinish(this.output,e))}});var Le=P((Fa,Ne)=>{var R=F();q();R.cipher=R.cipher||{};var b=Ne.exports=R.cipher.modes=R.cipher.modes||{};b.ecb=function(t){t=t||{},this.name="ECB",this.cipher=t.cipher,this.blockSize=t.blockSize||16,this._ints=this.blockSize/4,this._inBlock=new Array(this._ints),this._outBlock=new Array(this._ints)};b.ecb.prototype.start=function(t){};b.ecb.prototype.encrypt=function(t,e,r){if(t.length()<this.blockSize&&!(r&&t.length()>0))return!0;for(var i=0;i<this._ints;++i)this._inBlock[i]=t.getInt32();this.cipher.encrypt(this._inBlock,this._outBlock);for(var i=0;i<this._ints;++i)e.putInt32(this._outBlock[i])};b.ecb.prototype.decrypt=function(t,e,r){if(t.length()<this.blockSize&&!(r&&t.length()>0))return!0;for(var i=0;i<this._ints;++i)this._inBlock[i]=t.getInt32();this.cipher.decrypt(this._inBlock,this._outBlock);for(var i=0;i<this._ints;++i)e.putInt32(this._outBlock[i])};b.ecb.prototype.pad=function(t,e){var r=t.length()===this.blockSize?this.blockSize:this.blockSize-t.length();return t.fillWithByte(r,r),!0};b.ecb.prototype.unpad=function(t,e){if(e.overflow>0)return!1;var r=t.length();if(r===0)return!0;var i=t.at(r-1);if(i===0||i>this.blockSize||i>r)return!1;for(var a=2;a<=i;++a)if(t.at(r-a)!==i)return!1;return t.truncate(i),!0};b.cbc=function(t){t=t||{},this.name="CBC",this.cipher=t.cipher,this.blockSize=t.blockSize||16,this._ints=this.blockSize/4,this._inBlock=new Array(this._ints),this._outBlock=new Array(this._ints)};b.cbc.prototype.start=function(t){if(t.iv===null){if(!this._prev)throw new Error("Invalid IV parameter.");this._iv=this._prev.slice(0)}else if("iv"in t)this._iv=Et(t.iv,this.blockSize),this._prev=this._iv.slice(0);else throw new Error("Invalid IV parameter.")};b.cbc.prototype.encrypt=function(t,e,r){if(t.length()<this.blockSize&&!(r&&t.length()>0))return!0;for(var i=0;i<this._ints;++i)this._inBlock[i]=this._prev[i]^t.getInt32();this.cipher.encrypt(this._inBlock,this._outBlock);for(var i=0;i<this._ints;++i)e.putInt32(this._outBlock[i]);this._prev=this._outBlock};b.cbc.prototype.decrypt=function(t,e,r){if(t.length()<this.blockSize&&!(r&&t.length()>0))return!0;for(var i=0;i<this._ints;++i)this._inBlock[i]=t.getInt32();this.cipher.decrypt(this._inBlock,this._outBlock);for(var i=0;i<this._ints;++i)e.putInt32(this._prev[i]^this._outBlock[i]);this._prev=this._inBlock.slice(0)};b.cbc.prototype.pad=function(t,e){var r=t.length()===this.blockSize?this.blockSize:this.blockSize-t.length();return t.fillWithByte(r,r),!0};b.cbc.prototype.unpad=function(t,e){if(e.overflow>0)return!1;var r=t.length();if(r===0)return!0;var i=t.at(r-1);if(i===0||i>this.blockSize||i>r)return!1;for(var a=2;a<=i;++a)if(t.at(r-a)!==i)return!1;return t.truncate(i),!0};b.cfb=function(t){t=t||{},this.name="CFB",this.cipher=t.cipher,this.blockSize=t.blockSize||16,this._ints=this.blockSize/4,this._inBlock=null,this._outBlock=new Array(this._ints),this._partialBlock=new Array(this._ints),this._partialOutput=R.util.createBuffer(),this._partialBytes=0};b.cfb.prototype.start=function(t){if(!("iv"in t))throw new Error("Invalid IV parameter.");this._iv=Et(t.iv,this.blockSize),this._inBlock=this._iv.slice(0),this._partialBytes=0};b.cfb.prototype.encrypt=function(t,e,r){var i=t.length();if(i===0)return!0;if(this.cipher.encrypt(this._inBlock,this._outBlock),this._partialBytes===0&&i>=this.blockSize){for(var a=0;a<this._ints;++a)this._inBlock[a]=t.getInt32()^this._outBlock[a],e.putInt32(this._inBlock[a]);return}var n=(this.blockSize-i)%this.blockSize;n>0&&(n=this.blockSize-n),this._partialOutput.clear();for(var a=0;a<this._ints;++a)this._partialBlock[a]=t.getInt32()^this._outBlock[a],this._partialOutput.putInt32(this._partialBlock[a]);if(n>0)t.read-=this.blockSize;else for(var a=0;a<this._ints;++a)this._inBlock[a]=this._partialBlock[a];if(this._partialBytes>0&&this._partialOutput.getBytes(this._partialBytes),n>0&&!r)return e.putBytes(this._partialOutput.getBytes(n-this._partialBytes)),this._partialBytes=n,!0;e.putBytes(this._partialOutput.getBytes(i-this._partialBytes)),this._partialBytes=0};b.cfb.prototype.decrypt=function(t,e,r){var i=t.length();if(i===0)return!0;if(this.cipher.encrypt(this._inBlock,this._outBlock),this._partialBytes===0&&i>=this.blockSize){for(var a=0;a<this._ints;++a)this._inBlock[a]=t.getInt32(),e.putInt32(this._inBlock[a]^this._outBlock[a]);return}var n=(this.blockSize-i)%this.blockSize;n>0&&(n=this.blockSize-n),this._partialOutput.clear();for(var a=0;a<this._ints;++a)this._partialBlock[a]=t.getInt32(),this._partialOutput.putInt32(this._partialBlock[a]^this._outBlock[a]);if(n>0)t.read-=this.blockSize;else for(var a=0;a<this._ints;++a)this._inBlock[a]=this._partialBlock[a];if(this._partialBytes>0&&this._partialOutput.getBytes(this._partialBytes),n>0&&!r)return e.putBytes(this._partialOutput.getBytes(n-this._partialBytes)),this._partialBytes=n,!0;e.putBytes(this._partialOutput.getBytes(i-this._partialBytes)),this._partialBytes=0};b.ofb=function(t){t=t||{},this.name="OFB",this.cipher=t.cipher,this.blockSize=t.blockSize||16,this._ints=this.blockSize/4,this._inBlock=null,this._outBlock=new Array(this._ints),this._partialOutput=R.util.createBuffer(),this._partialBytes=0};b.ofb.prototype.start=function(t){if(!("iv"in t))throw new Error("Invalid IV parameter.");this._iv=Et(t.iv,this.blockSize),this._inBlock=this._iv.slice(0),this._partialBytes=0};b.ofb.prototype.encrypt=function(t,e,r){var i=t.length();if(t.length()===0)return!0;if(this.cipher.encrypt(this._inBlock,this._outBlock),this._partialBytes===0&&i>=this.blockSize){for(var a=0;a<this._ints;++a)e.putInt32(t.getInt32()^this._outBlock[a]),this._inBlock[a]=this._outBlock[a];return}var n=(this.blockSize-i)%this.blockSize;n>0&&(n=this.blockSize-n),this._partialOutput.clear();for(var a=0;a<this._ints;++a)this._partialOutput.putInt32(t.getInt32()^this._outBlock[a]);if(n>0)t.read-=this.blockSize;else for(var a=0;a<this._ints;++a)this._inBlock[a]=this._outBlock[a];if(this._partialBytes>0&&this._partialOutput.getBytes(this._partialBytes),n>0&&!r)return e.putBytes(this._partialOutput.getBytes(n-this._partialBytes)),this._partialBytes=n,!0;e.putBytes(this._partialOutput.getBytes(i-this._partialBytes)),this._partialBytes=0};b.ofb.prototype.decrypt=b.ofb.prototype.encrypt;b.ctr=function(t){t=t||{},this.name="CTR",this.cipher=t.cipher,this.blockSize=t.blockSize||16,this._ints=this.blockSize/4,this._inBlock=null,this._outBlock=new Array(this._ints),this._partialOutput=R.util.createBuffer(),this._partialBytes=0};b.ctr.prototype.start=function(t){if(!("iv"in t))throw new Error("Invalid IV parameter.");this._iv=Et(t.iv,this.blockSize),this._inBlock=this._iv.slice(0),this._partialBytes=0};b.ctr.prototype.encrypt=function(t,e,r){var i=t.length();if(i===0)return!0;if(this.cipher.encrypt(this._inBlock,this._outBlock),this._partialBytes===0&&i>=this.blockSize)for(var a=0;a<this._ints;++a)e.putInt32(t.getInt32()^this._outBlock[a]);else{var n=(this.blockSize-i)%this.blockSize;n>0&&(n=this.blockSize-n),this._partialOutput.clear();for(var a=0;a<this._ints;++a)this._partialOutput.putInt32(t.getInt32()^this._outBlock[a]);if(n>0&&(t.read-=this.blockSize),this._partialBytes>0&&this._partialOutput.getBytes(this._partialBytes),n>0&&!r)return e.putBytes(this._partialOutput.getBytes(n-this._partialBytes)),this._partialBytes=n,!0;e.putBytes(this._partialOutput.getBytes(i-this._partialBytes)),this._partialBytes=0}Tt(this._inBlock)};b.ctr.prototype.decrypt=b.ctr.prototype.encrypt;b.gcm=function(t){t=t||{},this.name="GCM",this.cipher=t.cipher,this.blockSize=t.blockSize||16,this._ints=this.blockSize/4,this._inBlock=new Array(this._ints),this._outBlock=new Array(this._ints),this._partialOutput=R.util.createBuffer(),this._partialBytes=0,this._R=3774873600};b.gcm.prototype.start=function(t){var e=xe(t.iv);if(e===null||e.length()===0)throw new Error("Invalid IV parameter.");this._cipherLength=0;var r=R.util.createBuffer();if(t.additionalData!==void 0&&t.additionalData!==null&&(r=xe(t.additionalData),r===null))throw new Error("Invalid additional data parameter.");if(t.tagLength!==void 0&&t.tagLength!==null?this._tagLength=Number(t.tagLength):this._tagLength=128,[128,120,112,104,96,64,32].indexOf(this._tagLength)===-1)throw new Error("Invalid tag length.");if(this._tag=null,t.decrypt&&(this._tag=R.util.createBuffer(t.tag).getBytes(),this._tag.length!==this._tagLength/8))throw new Error("Authentication tag does not match tag length.");this._hashBlock=new Array(this._ints),this.tag=null,this._hashSubkey=new Array(this._ints),this.cipher.encrypt([0,0,0,0],this._hashSubkey),this.componentBits=4,this._m=this.generateHashTable(this._hashSubkey,this.componentBits);var i=e.length();if(i===12)this._j0=[e.getInt32(),e.getInt32(),e.getInt32(),1];else{for(this._j0=[0,0,0,0];e.length()>0;)this._j0=this.ghash(this._hashSubkey,this._j0,[e.getInt32(),e.getInt32(),e.getInt32(),e.getInt32()]);this._j0=this.ghash(this._hashSubkey,this._j0,[0,0].concat(zt(i*8)))}this._inBlock=this._j0.slice(0),Tt(this._inBlock),this._partialBytes=0,r=R.util.createBuffer(r),this._aDataLength=zt(r.length()*8);var a=r.length()%this.blockSize;for(a&&r.fillWithByte(0,this.blockSize-a),this._s=[0,0,0,0];r.length()>0;)this._s=this.ghash(this._hashSubkey,this._s,[r.getInt32(),r.getInt32(),r.getInt32(),r.getInt32()])};b.gcm.prototype.encrypt=function(t,e,r){var i=t.length();if(i===0)return!0;if(this.cipher.encrypt(this._inBlock,this._outBlock),this._partialBytes===0&&i>=this.blockSize){for(var a=0;a<this._ints;++a)e.putInt32(this._outBlock[a]^=t.getInt32());this._cipherLength+=this.blockSize}else{var n=(this.blockSize-i)%this.blockSize;n>0&&(n=this.blockSize-n),this._partialOutput.clear();for(var a=0;a<this._ints;++a)this._partialOutput.putInt32(t.getInt32()^this._outBlock[a]);if(n<=0||r){if(r){var s=i%this.blockSize;this._cipherLength+=s,this._partialOutput.truncate(this.blockSize-s)}else this._cipherLength+=this.blockSize;for(var a=0;a<this._ints;++a)this._outBlock[a]=this._partialOutput.getInt32();this._partialOutput.read-=this.blockSize}if(this._partialBytes>0&&this._partialOutput.getBytes(this._partialBytes),n>0&&!r)return t.read-=this.blockSize,e.putBytes(this._partialOutput.getBytes(n-this._partialBytes)),this._partialBytes=n,!0;e.putBytes(this._partialOutput.getBytes(i-this._partialBytes)),this._partialBytes=0}this._s=this.ghash(this._hashSubkey,this._s,this._outBlock),Tt(this._inBlock)};b.gcm.prototype.decrypt=function(t,e,r){var i=t.length();if(i<this.blockSize&&!(r&&i>0))return!0;this.cipher.encrypt(this._inBlock,this._outBlock),Tt(this._inBlock),this._hashBlock[0]=t.getInt32(),this._hashBlock[1]=t.getInt32(),this._hashBlock[2]=t.getInt32(),this._hashBlock[3]=t.getInt32(),this._s=this.ghash(this._hashSubkey,this._s,this._hashBlock);for(var a=0;a<this._ints;++a)e.putInt32(this._outBlock[a]^this._hashBlock[a]);i<this.blockSize?this._cipherLength+=i%this.blockSize:this._cipherLength+=this.blockSize};b.gcm.prototype.afterFinish=function(t,e){var r=!0;e.decrypt&&e.overflow&&t.truncate(this.blockSize-e.overflow),this.tag=R.util.createBuffer();var i=this._aDataLength.concat(zt(this._cipherLength*8));this._s=this.ghash(this._hashSubkey,this._s,i);var a=[];this.cipher.encrypt(this._j0,a);for(var n=0;n<this._ints;++n)this.tag.putInt32(this._s[n]^a[n]);return this.tag.truncate(this.tag.length()%(this._tagLength/8)),e.decrypt&&this.tag.bytes()!==this._tag&&(r=!1),r};b.gcm.prototype.multiply=function(t,e){for(var r=[0,0,0,0],i=e.slice(0),a=0;a<128;++a){var n=t[a/32|0]&1<<31-a%32;n&&(r[0]^=i[0],r[1]^=i[1],r[2]^=i[2],r[3]^=i[3]),this.pow(i,i)}return r};b.gcm.prototype.pow=function(t,e){for(var r=t[3]&1,i=3;i>0;--i)e[i]=t[i]>>>1|(t[i-1]&1)<<31;e[0]=t[0]>>>1,r&&(e[0]^=this._R)};b.gcm.prototype.tableMultiply=function(t){for(var e=[0,0,0,0],r=0;r<32;++r){var i=r/8|0,a=t[i]>>>(7-r%8)*4&15,n=this._m[r][a];e[0]^=n[0],e[1]^=n[1],e[2]^=n[2],e[3]^=n[3]}return e};b.gcm.prototype.ghash=function(t,e,r){return e[0]^=r[0],e[1]^=r[1],e[2]^=r[2],e[3]^=r[3],this.tableMultiply(e)};b.gcm.prototype.generateHashTable=function(t,e){for(var r=8/e,i=4*r,a=16*r,n=new Array(a),s=0;s<a;++s){var o=[0,0,0,0],u=s/i|0,f=(i-1-s%i)*e;o[u]=1<<e-1<<f,n[s]=this.generateSubHashTable(this.multiply(o,t),e)}return n};b.gcm.prototype.generateSubHashTable=function(t,e){var r=1<<e,i=r>>>1,a=new Array(r);a[i]=t.slice(0);for(var n=i>>>1;n>0;)this.pow(a[2*n],a[n]=[]),n>>=1;for(n=2;n<i;){for(var s=1;s<n;++s){var o=a[n],u=a[s];a[n+s]=[o[0]^u[0],o[1]^u[1],o[2]^u[2],o[3]^u[3]]}n*=2}for(a[0]=[0,0,0,0],n=i+1;n<r;++n){var f=a[n^i];a[n]=[t[0]^f[0],t[1]^f[1],t[2]^f[2],t[3]^f[3]]}return a};function Et(t,e){if(typeof t=="string"&&(t=R.util.createBuffer(t)),R.util.isArray(t)&&t.length>4){var r=t;t=R.util.createBuffer();for(var i=0;i<r.length;++i)t.putByte(r[i])}if(t.length()<e)throw new Error("Invalid IV length; got "+t.length()+" bytes and expected "+e+" bytes.");if(!R.util.isArray(t)){for(var a=[],n=e/4,i=0;i<n;++i)a.push(t.getInt32());t=a}return t}function xe(t){return typeof t=="string"||R.util.isArrayBuffer(t)||R.util.isArrayBufferView(t)&&t.BYTES_PER_ELEMENT===1||typeof t=="object"&&t!==null&&typeof t.data=="string"&&typeof t.read=="number"?R.util.createBuffer(t):null}function Tt(t){t[t.length-1]=t[t.length-1]+1&4294967295}function zt(t){return[t/4294967296|0,t&4294967295]}});var Pe=P((Oa,Ue)=>{var N=F();_e();Le();q();Ue.exports=N.aes=N.aes||{};N.aes.startEncrypting=function(t,e,r,i){var a=At({key:t,output:r,decrypt:!1,mode:i});return a.start(e),a};N.aes.createEncryptionCipher=function(t,e){return At({key:t,output:null,decrypt:!1,mode:e})};N.aes.startDecrypting=function(t,e,r,i){var a=At({key:t,output:r,decrypt:!0,mode:i});return a.start(e),a};N.aes.createDecryptionCipher=function(t,e){return At({key:t,output:null,decrypt:!0,mode:e})};N.aes.Algorithm=function(t,e){Wt||ke();var r=this;r.name=t,r.mode=new e({blockSize:16,cipher:{encrypt:function(i,a){return Ht(r._w,i,a,!1)},decrypt:function(i,a){return Ht(r._w,i,a,!0)}}}),r._init=!1};N.aes.Algorithm.prototype.initialize=function(t){if(!this._init){var e=t.key,r;if(typeof e=="string"&&(e.length===16||e.length===24||e.length===32))e=N.util.createBuffer(e);else if(N.util.isArray(e)&&(e.length===16||e.length===24||e.length===32)){r=e,e=N.util.createBuffer();for(var i=0;i<r.length;++i)e.putByte(r[i])}if(!N.util.isArray(e)){r=e,e=[];var a=r.length();if(a===16||a===24||a===32){a=a>>>2;for(var i=0;i<a;++i)e.push(r.getInt32())}}if(!N.util.isArray(e)||!(e.length===4||e.length===6||e.length===8))throw new Error("Invalid key parameter.");var n=this.mode.name,s=["CFB","OFB","CTR","GCM"].indexOf(n)!==-1;this._w=De(e,t.decrypt&&!s),this._init=!0}};N.aes._expandKey=function(t,e){return Wt||ke(),De(t,e)};N.aes._updateBlock=Ht;ht("AES-ECB",N.cipher.modes.ecb);ht("AES-CBC",N.cipher.modes.cbc);ht("AES-CFB",N.cipher.modes.cfb);ht("AES-OFB",N.cipher.modes.ofb);ht("AES-CTR",N.cipher.modes.ctr);ht("AES-GCM",N.cipher.modes.gcm);function ht(t,e){var r=function(){return new N.aes.Algorithm(t,e)};N.cipher.registerAlgorithm(t,r)}var Wt=!1,ut=4,K,Gt,Re,nt,W;function ke(){Wt=!0,Re=[0,1,2,4,8,16,32,64,128,27,54];for(var t=new Array(256),e=0;e<128;++e)t[e]=e<<1,t[e+128]=e+128<<1^283;K=new Array(256),Gt=new Array(256),nt=new Array(4),W=new Array(4);for(var e=0;e<4;++e)nt[e]=new Array(256),W[e]=new Array(256);for(var r=0,i=0,a,n,s,o,u,f,h,e=0;e<256;++e){o=i^i<<1^i<<2^i<<3^i<<4,o=o>>8^o&255^99,K[r]=o,Gt[o]=r,u=t[o],a=t[r],n=t[a],s=t[n],f=u<<24^o<<16^o<<8^(o^u),h=(a^n^s)<<24^(r^s)<<16^(r^n^s)<<8^(r^a^s);for(var l=0;l<4;++l)nt[l][r]=f,W[l][o]=h,f=f<<24|f>>>8,h=h<<24|h>>>8;r===0?r=i=1:(r=a^t[t[t[a^s]]],i^=t[t[i]])}}function De(t,e){for(var r=t.slice(0),i,a=1,n=r.length,s=n+6+1,o=ut*s,u=n;u<o;++u)i=r[u-1],u%n===0?(i=K[i>>>16&255]<<24^K[i>>>8&255]<<16^K[i&255]<<8^K[i>>>24]^Re[a]<<24,a++):n>6&&u%n===4&&(i=K[i>>>24]<<24^K[i>>>16&255]<<16^K[i>>>8&255]<<8^K[i&255]),r[u]=r[u-n]^i;if(e){var f,h=W[0],l=W[1],d=W[2],m=W[3],y=r.slice(0);o=r.length;for(var u=0,B=o-ut;u<o;u+=ut,B-=ut)if(u===0||u===o-ut)y[u]=r[B],y[u+1]=r[B+3],y[u+2]=r[B+2],y[u+3]=r[B+1];else for(var C=0;C<ut;++C)f=r[B+C],y[u+(3&-C)]=h[K[f>>>24]]^l[K[f>>>16&255]]^d[K[f>>>8&255]]^m[K[f&255]];r=y}return r}function Ht(t,e,r,i){var a=t.length/4-1,n,s,o,u,f;i?(n=W[0],s=W[1],o=W[2],u=W[3],f=Gt):(n=nt[0],s=nt[1],o=nt[2],u=nt[3],f=K);var h,l,d,m,y,B,C;h=e[0]^t[0],l=e[i?3:1]^t[1],d=e[2]^t[2],m=e[i?1:3]^t[3];for(var T=3,I=1;I<a;++I)y=n[h>>>24]^s[l>>>16&255]^o[d>>>8&255]^u[m&255]^t[++T],B=n[l>>>24]^s[d>>>16&255]^o[m>>>8&255]^u[h&255]^t[++T],C=n[d>>>24]^s[m>>>16&255]^o[h>>>8&255]^u[l&255]^t[++T],m=n[m>>>24]^s[h>>>16&255]^o[l>>>8&255]^u[d&255]^t[++T],h=y,l=B,d=C;r[0]=f[h>>>24]<<24^f[l>>>16&255]<<16^f[d>>>8&255]<<8^f[m&255]^t[++T],r[i?3:1]=f[l>>>24]<<24^f[d>>>16&255]<<16^f[m>>>8&255]<<8^f[h&255]^t[++T],r[2]=f[d>>>24]<<24^f[m>>>16&255]<<16^f[h>>>8&255]<<8^f[l&255]^t[++T],r[i?1:3]=f[m>>>24]<<24^f[h>>>16&255]<<16^f[l>>>8&255]<<8^f[d&255]^t[++T]}function At(t){t=t||{};var e=(t.mode||"CBC").toUpperCase(),r="AES-"+e,i;t.decrypt?i=N.cipher.createDecipher(r,t.key):i=N.cipher.createCipher(r,t.key);var a=i.start;return i.start=function(n,s){var o=null;s instanceof N.util.ByteBuffer&&(o=s,s={}),s=s||{},s.output=o,s.iv=n,a.call(i,s)},i}});var Qt=P((Ma,Fe)=>{var It=F();Fe.exports=It.md=It.md||{};It.md.algorithms=It.md.algorithms||{}});var Yt=P((Ka,qe)=>{var Q=F();Qt();q();var Me=qe.exports=Q.sha256=Q.sha256||{};Q.md.sha256=Q.md.algorithms.sha256=Me;Me.create=function(){Ke||ga();var t=null,e=Q.util.createBuffer(),r=new Array(64),i={algorithm:"sha256",blockLength:64,digestLength:32,messageLength:0,fullMessageLength:null,messageLengthSize:8};return i.start=function(){i.messageLength=0,i.fullMessageLength=i.messageLength64=[];for(var a=i.messageLengthSize/4,n=0;n<a;++n)i.fullMessageLength.push(0);return e=Q.util.createBuffer(),t={h0:1779033703,h1:3144134277,h2:1013904242,h3:2773480762,h4:1359893119,h5:2600822924,h6:528734635,h7:1541459225},i},i.start(),i.update=function(a,n){n==="utf8"&&(a=Q.util.encodeUtf8(a));var s=a.length;i.messageLength+=s,s=[s/4294967296>>>0,s>>>0];for(var o=i.fullMessageLength.length-1;o>=0;--o)i.fullMessageLength[o]+=s[1],s[1]=s[0]+(i.fullMessageLength[o]/4294967296>>>0),i.fullMessageLength[o]=i.fullMessageLength[o]>>>0,s[0]=s[1]/4294967296>>>0;return e.putBytes(a),Oe(t,r,e),(e.read>2048||e.length()===0)&&e.compact(),i},i.digest=function(){var a=Q.util.createBuffer();a.putBytes(e.bytes());var n=i.fullMessageLength[i.fullMessageLength.length-1]+i.messageLengthSize,s=n&i.blockLength-1;a.putBytes(Zt.substr(0,i.blockLength-s));for(var o,u,f=i.fullMessageLength[0]*8,h=0;h<i.fullMessageLength.length-1;++h)o=i.fullMessageLength[h+1]*8,u=o/4294967296>>>0,f+=u,a.putInt32(f>>>0),f=o>>>0;a.putInt32(f);var l={h0:t.h0,h1:t.h1,h2:t.h2,h3:t.h3,h4:t.h4,h5:t.h5,h6:t.h6,h7:t.h7};Oe(l,r,a);var d=Q.util.createBuffer();return d.putInt32(l.h0),d.putInt32(l.h1),d.putInt32(l.h2),d.putInt32(l.h3),d.putInt32(l.h4),d.putInt32(l.h5),d.putInt32(l.h6),d.putInt32(l.h7),d},i};var Zt=null,Ke=!1,Ve=null;function ga(){Zt="\x80",Zt+=Q.util.fillString("\0",64),Ve=[1116352408,1899447441,3049323471,3921009573,961987163,1508970993,2453635748,2870763221,3624381080,310598401,607225278,1426881987,1925078388,2162078206,2614888103,3248222580,3835390401,4022224774,264347078,604807628,770255983,1249150122,1555081692,1996064986,2554220882,2821834349,2952996808,3210313671,3336571891,3584528711,113926993,338241895,666307205,773529912,1294757372,1396182291,1695183700,1986661051,2177026350,2456956037,2730485921,2820302411,3259730800,3345764771,3516065817,3600352804,4094571909,275423344,430227734,506948616,659060556,883997877,958139571,1322822218,1537002063,1747873779,1955562222,2024104815,2227730452,2361852424,2428436474,2756734187,3204031479,3329325298],Ke=!0}function Oe(t,e,r){for(var i,a,n,s,o,u,f,h,l,d,m,y,B,C,T,I=r.length();I>=64;){for(f=0;f<16;++f)e[f]=r.getInt32();for(;f<64;++f)i=e[f-2],i=(i>>>17|i<<15)^(i>>>19|i<<13)^i>>>10,a=e[f-15],a=(a>>>7|a<<25)^(a>>>18|a<<14)^a>>>3,e[f]=i+e[f-7]+a+e[f-16]|0;for(h=t.h0,l=t.h1,d=t.h2,m=t.h3,y=t.h4,B=t.h5,C=t.h6,T=t.h7,f=0;f<64;++f)s=(y>>>6|y<<26)^(y>>>11|y<<21)^(y>>>25|y<<7),o=C^y&(B^C),n=(h>>>2|h<<30)^(h>>>13|h<<19)^(h>>>22|h<<10),u=h&l|d&(h^l),i=T+s+o+Ve[f]+e[f],a=n+u,T=C,C=B,B=y,y=m+i>>>0,m=d,d=l,l=h,h=i+a>>>0;t.h0=t.h0+h|0,t.h1=t.h1+l|0,t.h2=t.h2+d|0,t.h3=t.h3+m|0,t.h4=t.h4+y|0,t.h5=t.h5+B|0,t.h6=t.h6+C|0,t.h7=t.h7+T|0,I-=64}}});var Ge=P((Va,ze)=>{var Z=F();q();var bt=null;Z.util.isNodejs&&!Z.options.usePureJavaScript&&!process.versions["node-webkit"]&&(bt=ie("crypto"));var va=ze.exports=Z.prng=Z.prng||{};va.create=function(t){for(var e={plugin:t,key:null,seed:null,time:null,reseeds:0,generated:0,keyBytes:""},r=t.md,i=new Array(32),a=0;a<32;++a)i[a]=r.create();e.pools=i,e.pool=0,e.generate=function(f,h){if(!h)return e.generateSync(f);var l=e.plugin.cipher,d=e.plugin.increment,m=e.plugin.formatKey,y=e.plugin.formatSeed,B=Z.util.createBuffer();e.key=null,C();function C(T){if(T)return h(T);if(B.length()>=f)return h(null,B.getBytes(f));if(e.generated>1048575&&(e.key=null),e.key===null)return Z.util.nextTick(function(){n(C)});var I=l(e.key,e.seed);e.generated+=I.length,B.putBytes(I),e.key=m(l(e.key,d(e.seed))),e.seed=y(l(e.key,e.seed)),Z.util.setImmediate(C)}},e.generateSync=function(f){var h=e.plugin.cipher,l=e.plugin.increment,d=e.plugin.formatKey,m=e.plugin.formatSeed;e.key=null;for(var y=Z.util.createBuffer();y.length()<f;){e.generated>1048575&&(e.key=null),e.key===null&&s();var B=h(e.key,e.seed);e.generated+=B.length,y.putBytes(B),e.key=d(h(e.key,l(e.seed))),e.seed=m(h(e.key,e.seed))}return y.getBytes(f)};function n(f){if(e.pools[0].messageLength>=32)return o(),f();var h=32-e.pools[0].messageLength<<5;e.seedFile(h,function(l,d){if(l)return f(l);e.collect(d),o(),f()})}function s(){if(e.pools[0].messageLength>=32)return o();var f=32-e.pools[0].messageLength<<5;e.collect(e.seedFileSync(f)),o()}function o(){e.reseeds=e.reseeds===4294967295?0:e.reseeds+1;var f=e.plugin.md.create();f.update(e.keyBytes);for(var h=1,l=0;l<32;++l)e.reseeds%h===0&&(f.update(e.pools[l].digest().getBytes()),e.pools[l].start()),h=h<<1;e.keyBytes=f.digest().getBytes(),f.start(),f.update(e.keyBytes);var d=f.digest().getBytes();e.key=e.plugin.formatKey(e.keyBytes),e.seed=e.plugin.formatSeed(d),e.generated=0}function u(f){var h=null,l=Z.util.globalScope,d=l.crypto||l.msCrypto;d&&d.getRandomValues&&(h=function(O){return d.getRandomValues(O)});var m=Z.util.createBuffer();if(h)for(;m.length()<f;){var y=Math.max(1,Math.min(f-m.length(),65536)/4),B=new Uint32Array(Math.floor(y));try{h(B);for(var C=0;C<B.length;++C)m.putInt32(B[C])}catch(O){if(!(typeof QuotaExceededError<"u"&&O instanceof QuotaExceededError))throw O}}if(m.length()<f)for(var T,I,k,V=Math.floor(Math.random()*65536);m.length()<f;){I=16807*(V&65535),T=16807*(V>>16),I+=(T&32767)<<16,I+=T>>15,I=(I&2147483647)+(I>>31),V=I&4294967295;for(var C=0;C<3;++C)k=V>>>(C<<3),k^=Math.floor(Math.random()*256),m.putByte(k&255)}return m.getBytes(f)}return bt?(e.seedFile=function(f,h){bt.randomBytes(f,function(l,d){if(l)return h(l);h(null,d.toString("binary"))})},e.seedFileSync=function(f){return bt.randomBytes(f).toString("binary")}):(e.seedFile=function(f,h){try{h(null,u(f))}catch(l){h(l)}},e.seedFileSync=u),e.collect=function(f){for(var h=f.length,l=0;l<h;++l)e.pools[e.pool].update(f.substr(l,1)),e.pool=e.pool===31?0:e.pool+1},e.collectInt=function(f,h){for(var l="",d=0;d<h;d+=8)l+=String.fromCharCode(f>>d&255);e.collect(l)},e.registerWorker=function(f){if(f===self)e.seedFile=function(l,d){function m(y){var B=y.data;B.forge&&B.forge.prng&&(self.removeEventListener("message",m),d(B.forge.prng.err,B.forge.prng.bytes))}self.addEventListener("message",m),self.postMessage({forge:{prng:{needed:l}}})};else{var h=function(l){var d=l.data;d.forge&&d.forge.prng&&e.seedFile(d.forge.prng.needed,function(m,y){f.postMessage({forge:{prng:{err:m,bytes:y}}})})};f.addEventListener("message",h)}},e}});var wt=P((qa,Jt)=>{var U=F();Pe();Yt();Ge();q();(function(){if(U.random&&U.random.getBytes){Jt.exports=U.random;return}(function(t){var e={},r=new Array(4),i=U.util.createBuffer();e.formatKey=function(l){var d=U.util.createBuffer(l);return l=new Array(4),l[0]=d.getInt32(),l[1]=d.getInt32(),l[2]=d.getInt32(),l[3]=d.getInt32(),U.aes._expandKey(l,!1)},e.formatSeed=function(l){var d=U.util.createBuffer(l);return l=new Array(4),l[0]=d.getInt32(),l[1]=d.getInt32(),l[2]=d.getInt32(),l[3]=d.getInt32(),l},e.cipher=function(l,d){return U.aes._updateBlock(l,d,r,!1),i.putInt32(r[0]),i.putInt32(r[1]),i.putInt32(r[2]),i.putInt32(r[3]),i.getBytes()},e.increment=function(l){return++l[3],l},e.md=U.md.sha256;function a(){var l=U.prng.create(e);return l.getBytes=function(d,m){return l.generate(d,m)},l.getBytesSync=function(d){return l.generate(d)},l}var n=a(),s=null,o=U.util.globalScope,u=o.crypto||o.msCrypto;if(u&&u.getRandomValues&&(s=function(l){return u.getRandomValues(l)}),U.options.usePureJavaScript||!U.util.isNodejs&&!s){if(typeof window>"u"||window.document,n.collectInt(+new Date,32),typeof navigator<"u"){var f="";for(var h in navigator)try{typeof navigator[h]=="string"&&(f+=navigator[h])}catch{}n.collect(f),f=null}t&&(t().mousemove(function(l){n.collectInt(l.clientX,16),n.collectInt(l.clientY,16)}),t().keypress(function(l){n.collectInt(l.charCode,8)}))}if(!U.random)U.random=n;else for(var h in n)U.random[h]=n[h];U.random.createInstance=a,Jt.exports=U.random})(typeof jQuery<"u"?jQuery:null)})()});var Ye=P((za,Ze)=>{var Y=F();Qt();q();var We=Ze.exports=Y.sha1=Y.sha1||{};Y.md.sha1=Y.md.algorithms.sha1=We;We.create=function(){Qe||ya();var t=null,e=Y.util.createBuffer(),r=new Array(80),i={algorithm:"sha1",blockLength:64,digestLength:20,messageLength:0,fullMessageLength:null,messageLengthSize:8};return i.start=function(){i.messageLength=0,i.fullMessageLength=i.messageLength64=[];for(var a=i.messageLengthSize/4,n=0;n<a;++n)i.fullMessageLength.push(0);return e=Y.util.createBuffer(),t={h0:1732584193,h1:4023233417,h2:2562383102,h3:271733878,h4:3285377520},i},i.start(),i.update=function(a,n){n==="utf8"&&(a=Y.util.encodeUtf8(a));var s=a.length;i.messageLength+=s,s=[s/4294967296>>>0,s>>>0];for(var o=i.fullMessageLength.length-1;o>=0;--o)i.fullMessageLength[o]+=s[1],s[1]=s[0]+(i.fullMessageLength[o]/4294967296>>>0),i.fullMessageLength[o]=i.fullMessageLength[o]>>>0,s[0]=s[1]/4294967296>>>0;return e.putBytes(a),He(t,r,e),(e.read>2048||e.length()===0)&&e.compact(),i},i.digest=function(){var a=Y.util.createBuffer();a.putBytes(e.bytes());var n=i.fullMessageLength[i.fullMessageLength.length-1]+i.messageLengthSize,s=n&i.blockLength-1;a.putBytes(Xt.substr(0,i.blockLength-s));for(var o,u,f=i.fullMessageLength[0]*8,h=0;h<i.fullMessageLength.length-1;++h)o=i.fullMessageLength[h+1]*8,u=o/4294967296>>>0,f+=u,a.putInt32(f>>>0),f=o>>>0;a.putInt32(f);var l={h0:t.h0,h1:t.h1,h2:t.h2,h3:t.h3,h4:t.h4};He(l,r,a);var d=Y.util.createBuffer();return d.putInt32(l.h0),d.putInt32(l.h1),d.putInt32(l.h2),d.putInt32(l.h3),d.putInt32(l.h4),d},i};var Xt=null,Qe=!1;function ya(){Xt="\x80",Xt+=Y.util.fillString("\0",64),Qe=!0}function He(t,e,r){for(var i,a,n,s,o,u,f,h,l=r.length();l>=64;){for(a=t.h0,n=t.h1,s=t.h2,o=t.h3,u=t.h4,h=0;h<16;++h)i=r.getInt32(),e[h]=i,f=o^n&(s^o),i=(a<<5|a>>>27)+f+u+1518500249+i,u=o,o=s,s=(n<<30|n>>>2)>>>0,n=a,a=i;for(;h<20;++h)i=e[h-3]^e[h-8]^e[h-14]^e[h-16],i=i<<1|i>>>31,e[h]=i,f=o^n&(s^o),i=(a<<5|a>>>27)+f+u+1518500249+i,u=o,o=s,s=(n<<30|n>>>2)>>>0,n=a,a=i;for(;h<32;++h)i=e[h-3]^e[h-8]^e[h-14]^e[h-16],i=i<<1|i>>>31,e[h]=i,f=n^s^o,i=(a<<5|a>>>27)+f+u+1859775393+i,u=o,o=s,s=(n<<30|n>>>2)>>>0,n=a,a=i;for(;h<40;++h)i=e[h-6]^e[h-16]^e[h-28]^e[h-32],i=i<<2|i>>>30,e[h]=i,f=n^s^o,i=(a<<5|a>>>27)+f+u+1859775393+i,u=o,o=s,s=(n<<30|n>>>2)>>>0,n=a,a=i;for(;h<60;++h)i=e[h-6]^e[h-16]^e[h-28]^e[h-32],i=i<<2|i>>>30,e[h]=i,f=n&s|o&(n^s),i=(a<<5|a>>>27)+f+u+2400959708+i,u=o,o=s,s=(n<<30|n>>>2)>>>0,n=a,a=i;for(;h<80;++h)i=e[h-6]^e[h-16]^e[h-28]^e[h-32],i=i<<2|i>>>30,e[h]=i,f=n^s^o,i=(a<<5|a>>>27)+f+u+3395469782+i,u=o,o=s,s=(n<<30|n>>>2)>>>0,n=a,a=i;t.h0=t.h0+a|0,t.h1=t.h1+n|0,t.h2=t.h2+s|0,t.h3=t.h3+o|0,t.h4=t.h4+u|0,l-=64}}});var $e=P((Ga,Xe)=>{var J=F();q();wt();Ye();var Je=Xe.exports=J.pkcs1=J.pkcs1||{};Je.encode_rsa_oaep=function(t,e,r){var i,a,n,s;typeof r=="string"?(i=r,a=arguments[3]||void 0,n=arguments[4]||void 0):r&&(i=r.label||void 0,a=r.seed||void 0,n=r.md||void 0,r.mgf1&&r.mgf1.md&&(s=r.mgf1.md)),n?n.start():n=J.md.sha1.create(),s||(s=n);var o=Math.ceil(t.n.bitLength()/8),u=o-2*n.digestLength-2;if(e.length>u){var f=new Error("RSAES-OAEP input message length is too long.");throw f.length=e.length,f.maxLength=u,f}i||(i=""),n.update(i,"raw");for(var h=n.digest(),l="",d=u-e.length,m=0;m<d;m++)l+="\0";var y=h.getBytes()+l+""+e;if(!a)a=J.random.getBytes(n.digestLength);else if(a.length!==n.digestLength){var f=new Error("Invalid RSAES-OAEP seed. The seed length must match the digest length.");throw f.seedLength=a.length,f.digestLength=n.digestLength,f}var B=_t(a,o-n.digestLength-1,s),C=J.util.xorBytes(y,B,y.length),T=_t(C,n.digestLength,s),I=J.util.xorBytes(a,T,a.length);return"\0"+I+C};Je.decode_rsa_oaep=function(t,e,r){var i,a,n;typeof r=="string"?(i=r,a=arguments[3]||void 0):r&&(i=r.label||void 0,a=r.md||void 0,r.mgf1&&r.mgf1.md&&(n=r.mgf1.md));var s=Math.ceil(t.n.bitLength()/8);if(e.length!==s){var C=new Error("RSAES-OAEP encoded message length is invalid.");throw C.length=e.length,C.expectedLength=s,C}if(a===void 0?a=J.md.sha1.create():a.start(),n||(n=a),s<2*a.digestLength+2)throw new Error("RSAES-OAEP key is too short for the hash function.");i||(i=""),a.update(i,"raw");for(var o=a.digest().getBytes(),u=e.charAt(0),f=e.substring(1,a.digestLength+1),h=e.substring(1+a.digestLength),l=_t(h,a.digestLength,n),d=J.util.xorBytes(f,l,f.length),m=_t(d,s-a.digestLength-1,n),y=J.util.xorBytes(h,m,h.length),B=y.substring(0,a.digestLength),C=u!=="\0",T=0;T<a.digestLength;++T)C|=o.charAt(T)!==B.charAt(T);for(var I=1,k=a.digestLength,V=a.digestLength;V<y.length;V++){var O=y.charCodeAt(V),M=O&1^1,st=I?65534:0;C|=O&st,I=I&M,k+=I}if(C||y.charCodeAt(k)!==1)throw new Error("Invalid RSAES-OAEP padding.");return y.substring(k+1)};function _t(t,e,r){r||(r=J.md.sha1.create());for(var i="",a=Math.ceil(e/r.digestLength),n=0;n<a;++n){var s=String.fromCharCode(n>>24&255,n>>16&255,n>>8&255,n&255);r.start(),r.update(t+s),i+=r.digest().getBytes()}return i.substring(0,e)}});var je=P((Ha,$t)=>{var rt=F();q();Vt();wt();(function(){if(rt.prime){$t.exports=rt.prime;return}var t=$t.exports=rt.prime=rt.prime||{},e=rt.jsbn.BigInteger,r=[6,4,2,4,2,4,6,2],i=new e(null);i.fromInt(30);var a=function(l,d){return l|d};t.generateProbablePrime=function(l,d,m){typeof d=="function"&&(m=d,d={}),d=d||{};var y=d.algorithm||"PRIMEINC";typeof y=="string"&&(y={name:y}),y.options=y.options||{};var B=d.prng||rt.random,C={nextBytes:function(T){for(var I=B.getBytesSync(T.length),k=0;k<T.length;++k)T[k]=I.charCodeAt(k)}};if(y.name==="PRIMEINC")return n(l,C,y.options,m);throw new Error("Invalid prime generation algorithm: "+y.name)};function n(l,d,m,y){return"workers"in m?u(l,d,m,y):s(l,d,m,y)}function s(l,d,m,y){var B=f(l,d),C=0,T=h(B.bitLength());"millerRabinTests"in m&&(T=m.millerRabinTests);var I=10;"maxBlockTime"in m&&(I=m.maxBlockTime),o(B,l,d,C,T,I,y)}function o(l,d,m,y,B,C,T){var I=+new Date;do{if(l.bitLength()>d&&(l=f(d,m)),l.isProbablePrime(B))return T(null,l);l.dAddOffset(r[y++%8],0)}while(C<0||+new Date-I<C);rt.util.setImmediate(function(){o(l,d,m,y,B,C,T)})}function u(l,d,m,y){if(typeof Worker>"u")return s(l,d,m,y);var B=f(l,d),C=m.workers,T=m.workLoad||100,I=T*30/8,k=m.workerScript||"forge/prime.worker.js";if(C===-1)return rt.util.estimateCores(function(O,M){O&&(M=2),C=M-1,V()});V();function V(){C=Math.max(1,C);for(var O=[],M=0;M<C;++M)O[M]=new Worker(k);for(var st=C,M=0;M<C;++M)O[M].addEventListener("message",lr);var Nt=!1;function lr(ee){if(!Nt){--st;var re=ee.data;if(re.found){for(var Lt=0;Lt<O.length;++Lt)O[Lt].terminate();return Nt=!0,y(null,new e(re.prime,16))}B.bitLength()>l&&(B=f(l,d));var cr=B.toString(16);ee.target.postMessage({hex:cr,workLoad:T}),B.dAddOffset(I,0)}}}}function f(l,d){var m=new e(l,d),y=l-1;return m.testBit(y)||m.bitwiseTo(e.ONE.shiftLeft(y),a,m),m.dAddOffset(31-m.mod(i).byteValue(),0),m}function h(l){return l<=100?27:l<=150?18:l<=200?15:l<=250?12:l<=300?9:l<=350?8:l<=400?7:l<=500?6:l<=600?5:l<=800?4:l<=1250?3:2}})()});var fr=P((Wa,or)=>{var E=F();Ot();Vt();Ft();$e();je();wt();q();typeof w>"u"&&(w=E.jsbn.BigInteger);var w,jt=E.util.isNodejs?ie("crypto"):null,p=E.asn1,G=E.util;E.pki=E.pki||{};or.exports=E.pki.rsa=E.rsa=E.rsa||{};var A=E.pki,ma=[6,4,2,4,2,4,6,2],Sa={name:"PrivateKeyInfo",tagClass:p.Class.UNIVERSAL,type:p.Type.SEQUENCE,constructed:!0,value:[{name:"PrivateKeyInfo.version",tagClass:p.Class.UNIVERSAL,type:p.Type.INTEGER,constructed:!1,capture:"privateKeyVersion"},{name:"PrivateKeyInfo.privateKeyAlgorithm",tagClass:p.Class.UNIVERSAL,type:p.Type.SEQUENCE,constructed:!0,value:[{name:"AlgorithmIdentifier.algorithm",tagClass:p.Class.UNIVERSAL,type:p.Type.OID,constructed:!1,capture:"privateKeyOid"}]},{name:"PrivateKeyInfo",tagClass:p.Class.UNIVERSAL,type:p.Type.OCTETSTRING,constructed:!1,capture:"privateKey"}]},Ba={name:"RSAPrivateKey",tagClass:p.Class.UNIVERSAL,type:p.Type.SEQUENCE,constructed:!0,value:[{name:"RSAPrivateKey.version",tagClass:p.Class.UNIVERSAL,type:p.Type.INTEGER,constructed:!1,capture:"privateKeyVersion"},{name:"RSAPrivateKey.modulus",tagClass:p.Class.UNIVERSAL,type:p.Type.INTEGER,constructed:!1,capture:"privateKeyModulus"},{name:"RSAPrivateKey.publicExponent",tagClass:p.Class.UNIVERSAL,type:p.Type.INTEGER,constructed:!1,capture:"privateKeyPublicExponent"},{name:"RSAPrivateKey.privateExponent",tagClass:p.Class.UNIVERSAL,type:p.Type.INTEGER,constructed:!1,capture:"privateKeyPrivateExponent"},{name:"RSAPrivateKey.prime1",tagClass:p.Class.UNIVERSAL,type:p.Type.INTEGER,constructed:!1,capture:"privateKeyPrime1"},{name:"RSAPrivateKey.prime2",tagClass:p.Class.UNIVERSAL,type:p.Type.INTEGER,constructed:!1,capture:"privateKeyPrime2"},{name:"RSAPrivateKey.exponent1",tagClass:p.Class.UNIVERSAL,type:p.Type.INTEGER,constructed:!1,capture:"privateKeyExponent1"},{name:"RSAPrivateKey.exponent2",tagClass:p.Class.UNIVERSAL,type:p.Type.INTEGER,constructed:!1,capture:"privateKeyExponent2"},{name:"RSAPrivateKey.coefficient",tagClass:p.Class.UNIVERSAL,type:p.Type.INTEGER,constructed:!1,capture:"privateKeyCoefficient"}]},Ca={name:"RSAPublicKey",tagClass:p.Class.UNIVERSAL,type:p.Type.SEQUENCE,constructed:!0,value:[{name:"RSAPublicKey.modulus",tagClass:p.Class.UNIVERSAL,type:p.Type.INTEGER,constructed:!1,capture:"publicKeyModulus"},{name:"RSAPublicKey.exponent",tagClass:p.Class.UNIVERSAL,type:p.Type.INTEGER,constructed:!1,capture:"publicKeyExponent"}]},Ea=E.pki.rsa.publicKeyValidator={name:"SubjectPublicKeyInfo",tagClass:p.Class.UNIVERSAL,type:p.Type.SEQUENCE,constructed:!0,captureAsn1:"subjectPublicKeyInfo",value:[{name:"SubjectPublicKeyInfo.AlgorithmIdentifier",tagClass:p.Class.UNIVERSAL,type:p.Type.SEQUENCE,constructed:!0,value:[{name:"AlgorithmIdentifier.algorithm",tagClass:p.Class.UNIVERSAL,type:p.Type.OID,constructed:!1,capture:"publicKeyOid"}]},{name:"SubjectPublicKeyInfo.subjectPublicKey",tagClass:p.Class.UNIVERSAL,type:p.Type.BITSTRING,constructed:!1,value:[{name:"SubjectPublicKeyInfo.subjectPublicKey.RSAPublicKey",tagClass:p.Class.UNIVERSAL,type:p.Type.SEQUENCE,constructed:!0,optional:!0,captureAsn1:"rsaPublicKey"}]}]},Ta={name:"DigestInfo",tagClass:p.Class.UNIVERSAL,type:p.Type.SEQUENCE,constructed:!0,value:[{name:"DigestInfo.DigestAlgorithm",tagClass:p.Class.UNIVERSAL,type:p.Type.SEQUENCE,constructed:!0,value:[{name:"DigestInfo.DigestAlgorithm.algorithmIdentifier",tagClass:p.Class.UNIVERSAL,type:p.Type.OID,constructed:!1,capture:"algorithmIdentifier"},{name:"DigestInfo.DigestAlgorithm.parameters",tagClass:p.Class.UNIVERSAL,type:p.Type.NULL,capture:"parameters",optional:!0,constructed:!1}]},{name:"DigestInfo.digest",tagClass:p.Class.UNIVERSAL,type:p.Type.OCTETSTRING,constructed:!1,capture:"digest"}]},tr=function(t,e,r){var i=[p.create(p.Class.UNIVERSAL,p.Type.OID,!1,p.oidToDer(t).getBytes())];return r&&i.push(p.create(p.Class.UNIVERSAL,p.Type.NULL,!1,"")),p.toDer(p.create(p.Class.UNIVERSAL,p.Type.SEQUENCE,!0,[p.create(p.Class.UNIVERSAL,p.Type.SEQUENCE,!0,i),p.create(p.Class.UNIVERSAL,p.Type.OCTETSTRING,!1,e)])).getBytes()},Aa=function(t){var e;if(t.algorithm in A.oids)e=A.oids[t.algorithm];else{var r=new Error("Unknown message digest algorithm.");throw r.algorithm=t.algorithm,r}var i=p.oidToDer(e).getBytes(),a=p.create(p.Class.UNIVERSAL,p.Type.SEQUENCE,!0,[]),n=p.create(p.Class.UNIVERSAL,p.Type.SEQUENCE,!0,[]);n.value.push(p.create(p.Class.UNIVERSAL,p.Type.OID,!1,i)),n.value.push(p.create(p.Class.UNIVERSAL,p.Type.NULL,!1,""));var s=p.create(p.Class.UNIVERSAL,p.Type.OCTETSTRING,!1,t.digest().getBytes());return a.value.push(n),a.value.push(s),p.toDer(a).getBytes()},nr=function(t,e,r){if(r){if(e.e.compareTo(w.ONE)<=0||!e.e.testBit(0))throw new Error("Invalid RSA public key; the public exponent must be an odd number of at least 3.");var i=e.n.bitLength();if(i>16384)throw new Error("Invalid RSA public key; the modulus is larger than 16384 bits.");if(e.e.compareTo(e.n)>=0||i>3072&&e.e.bitLength()>64)throw new Error("Invalid RSA public key; the public exponent is too large for the modulus.");return t.modPow(e.e,e.n)}if(!e.p||!e.q)return t.modPow(e.d,e.n);e.dP||(e.dP=e.d.mod(e.p.subtract(w.ONE))),e.dQ||(e.dQ=e.d.mod(e.q.subtract(w.ONE))),e.qInv||(e.qInv=e.q.modInverse(e.p));var a;do a=new w(E.util.bytesToHex(E.random.getBytes(e.n.bitLength()/8)),16);while(a.compareTo(e.n)>=0||!a.gcd(e.n).equals(w.ONE));t=t.multiply(a.modPow(e.e,e.n)).mod(e.n);var n=t.mod(e.p).modPow(e.dP,e.p),s=t.mod(e.q).modPow(e.dQ,e.q),o=n.subtract(s).multiply(e.qInv).mod(e.p).multiply(e.q).add(s);return o=o.multiply(a.modInverse(e.n)).mod(e.n),o};A.rsa.encrypt=function(t,e,r){var i=r,a,n=Math.ceil(e.n.bitLength()/8);r!==!1&&r!==!0?(i=r===2,a=sr(t,e,r)):(a=E.util.createBuffer(),a.putBytes(t));for(var s=new w(a.toHex(),16),o=nr(s,e,i),u=o.toString(16),f=E.util.createBuffer(),h=n-Math.ceil(u.length/2);h>0;)f.putByte(0),--h;return f.putBytes(E.util.hexToBytes(u)),f.getBytes()};A.rsa.decrypt=function(t,e,r,i){var a=Math.ceil(e.n.bitLength()/8);if(t.length!==a){var n=new Error("Encrypted message length is invalid.");throw n.length=t.length,n.expected=a,n}var s=new w(E.util.createBuffer(t).toHex(),16);if(s.compareTo(e.n)>=0)throw new Error("Encrypted message is invalid.");for(var o=nr(s,e,r),u=o.toString(16),f=E.util.createBuffer(),h=a-Math.ceil(u.length/2);h>0;)f.putByte(0),--h;return f.putBytes(E.util.hexToBytes(u)),i!==!1?xt(f.getBytes(),e,r):f.getBytes()};A.rsa.createKeyPairGenerationState=function(t,e,r){if(typeof t=="string"&&(t=parseInt(t,10)),t=t||2048,typeof t!="number"||!isFinite(t)||t<256||Math.floor(t)!==t)throw new Error("Invalid RSA modulus size; it must be an integer of at least 256 bits.");if(e=e||65537,typeof e!="number"||e<3||e>4294967295||e%2!==1)throw new Error("Invalid RSA public exponent; it must be an odd integer from 3 to 2^32 - 1.");r=r||{};var i=r.prng||E.random,a={nextBytes:function(o){for(var u=i.getBytesSync(o.length),f=0;f<o.length;++f)o[f]=u.charCodeAt(f)}},n=r.algorithm||"PRIMEINC",s;if(n==="PRIMEINC")s={algorithm:n,state:0,bits:t,rng:a,eInt:e,e:new w(null),p:null,q:null,qBits:t>>1,pBits:t-(t>>1),pqState:0,num:null,keys:null},s.e.fromString(e.toString(16),16);else throw new Error("Invalid key generation algorithm: "+n);return s};A.rsa.stepKeyPairGenerationState=function(t,e){"algorithm"in t||(t.algorithm="PRIMEINC");var r=new w(null);r.fromInt(30);for(var i=0,a=function(l,d){return l|d},n=+new Date,s,o=0;t.keys===null&&(e<=0||o<e);){if(t.state===0){var u=t.p===null?t.pBits:t.qBits,f=u-1;t.pqState===0?(t.num=new w(u,t.rng),t.num.testBit(f)||t.num.bitwiseTo(w.ONE.shiftLeft(f),a,t.num),t.num.dAddOffset(31-t.num.mod(r).byteValue(),0),i=0,++t.pqState):t.pqState===1?t.num.bitLength()>u?t.pqState=0:t.num.isProbablePrime(ba(t.num.bitLength()))?++t.pqState:t.num.dAddOffset(ma[i++%8],0):t.pqState===2?t.pqState=t.num.subtract(w.ONE).gcd(t.e).compareTo(w.ONE)===0?3:0:t.pqState===3&&(t.pqState=0,t.p===null?t.p=t.num:t.q=t.num,t.p!==null&&t.q!==null&&++t.state,t.num=null)}else if(t.state===1)t.p.compareTo(t.q)<0&&(t.num=t.p,t.p=t.q,t.q=t.num),++t.state;else if(t.state===2)t.p1=t.p.subtract(w.ONE),t.q1=t.q.subtract(w.ONE),t.phi=t.p1.multiply(t.q1),++t.state;else if(t.state===3)t.phi.gcd(t.e).compareTo(w.ONE)===0?++t.state:(t.p=null,t.q=null,t.state=0);else if(t.state===4)t.n=t.p.multiply(t.q),t.n.bitLength()===t.bits?++t.state:(t.q=null,t.state=0);else if(t.state===5){var h=t.e.modInverse(t.phi);t.keys={privateKey:A.rsa.setPrivateKey(t.n,t.e,h,t.p,t.q,h.mod(t.p1),h.mod(t.q1),t.q.modInverse(t.p)),publicKey:A.rsa.setPublicKey(t.n,t.e)}}s=+new Date,o+=s-n,n=s}return t.keys!==null};A.rsa.generateKeyPair=function(t,e,r,i){if(arguments.length===1?typeof t=="object"?(r=t,t=void 0):typeof t=="function"&&(i=t,t=void 0):arguments.length===2?typeof t=="number"?typeof e=="function"?(i=e,e=void 0):typeof e!="number"&&(r=e,e=void 0):(r=t,i=e,t=void 0,e=void 0):arguments.length===3&&(typeof e=="number"?typeof r=="function"&&(i=r,r=void 0):(i=r,r=e,e=void 0)),r=r||{},t===void 0&&(t=r.bits||2048),e===void 0&&(e=r.e||65537),!E.options.usePureJavaScript&&!r.prng&&t>=256&&t<=16384&&(e===65537||e===3)){if(i){if(er("generateKeyPair"))return jt.generateKeyPair("rsa",{modulusLength:t,publicExponent:e,publicKeyEncoding:{type:"spki",format:"pem"},privateKeyEncoding:{type:"pkcs8",format:"pem"}},function(o,u,f){if(o)return i(o);i(null,{privateKey:A.privateKeyFromPem(f),publicKey:A.publicKeyFromPem(u)})});if(rr("generateKey")&&rr("exportKey"))return G.globalScope.crypto.subtle.generateKey({name:"RSASSA-PKCS1-v1_5",modulusLength:t,publicExponent:ar(e),hash:{name:"SHA-256"}},!0,["sign","verify"]).then(function(o){return G.globalScope.crypto.subtle.exportKey("pkcs8",o.privateKey)}).then(void 0,function(o){i(o)}).then(function(o){if(o){var u=A.privateKeyFromAsn1(p.fromDer(E.util.createBuffer(o)));i(null,{privateKey:u,publicKey:A.setRsaPublicKey(u.n,u.e)})}});if(ir("generateKey")&&ir("exportKey")){var a=G.globalScope.msCrypto.subtle.generateKey({name:"RSASSA-PKCS1-v1_5",modulusLength:t,publicExponent:ar(e),hash:{name:"SHA-256"}},!0,["sign","verify"]);a.oncomplete=function(o){var u=o.target.result,f=G.globalScope.msCrypto.subtle.exportKey("pkcs8",u.privateKey);f.oncomplete=function(h){var l=h.target.result,d=A.privateKeyFromAsn1(p.fromDer(E.util.createBuffer(l)));i(null,{privateKey:d,publicKey:A.setRsaPublicKey(d.n,d.e)})},f.onerror=function(h){i(h)}},a.onerror=function(o){i(o)};return}}else if(er("generateKeyPairSync")){var n=jt.generateKeyPairSync("rsa",{modulusLength:t,publicExponent:e,publicKeyEncoding:{type:"spki",format:"pem"},privateKeyEncoding:{type:"pkcs8",format:"pem"}});return{privateKey:A.privateKeyFromPem(n.privateKey),publicKey:A.publicKeyFromPem(n.publicKey)}}}var s=A.rsa.createKeyPairGenerationState(t,e,r);if(!i)return A.rsa.stepKeyPairGenerationState(s,0),s.keys;Ia(s,r,i)};A.setRsaPublicKey=A.rsa.setPublicKey=function(t,e){var r={n:t,e};return r.encrypt=function(i,a,n){if(typeof a=="string"?a=a.toUpperCase():a===void 0&&(a="RSAES-PKCS1-V1_5"),a==="RSAES-PKCS1-V1_5")a={encode:function(o,u,f){return sr(o,u,2).getBytes()}};else if(a==="RSA-OAEP"||a==="RSAES-OAEP")a={encode:function(o,u){return E.pkcs1.encode_rsa_oaep(u,o,n)}};else if(["RAW","NONE","NULL",null].indexOf(a)!==-1)a={encode:function(o){return o}};else if(typeof a=="string")throw new Error('Unsupported encryption scheme: "'+a+'".');var s=a.encode(i,r,!0);return A.rsa.encrypt(s,r,!0)},r.verify=function(i,a,n,s){typeof n=="string"?n=n.toUpperCase():n===void 0&&(n="RSASSA-PKCS1-V1_5"),s===void 0&&(s={_parseAllDigestBytes:!0,_skipPaddingChecks:!1}),"_parseAllDigestBytes"in s||(s._parseAllDigestBytes=!0),"_skipPaddingChecks"in s||(s._skipPaddingChecks=!1),n==="RSASSA-PKCS1-V1_5"?n={verify:function(u,f){f=xt(f,r,!0,void 0,s);var h=p.fromDer(f,{parseAllBytes:s._parseAllDigestBytes}),l={},d=[];if(!p.validate(h,Ta,l,d)||h.value.length!==2){var m=new Error("ASN.1 object does not contain a valid RSASSA-PKCS1-v1_5 DigestInfo value.");throw m.errors=d,m}var y=p.derToOid(l.algorithmIdentifier);if(!(y===E.oids.md2||y===E.oids.md5||y===E.oids.sha1||y===E.oids.sha224||y===E.oids.sha256||y===E.oids.sha384||y===E.oids.sha512||y===E.oids["sha512-224"]||y===E.oids["sha512-256"])){var m=new Error("Unknown RSASSA-PKCS1-v1_5 DigestAlgorithm identifier.");throw m.oid=y,m}if((y===E.oids.md2||y===E.oids.md5)&&!("parameters"in l))throw new Error("ASN.1 object does not contain a valid RSASSA-PKCS1-v1_5 DigestInfo value. Missing algorithm identifier NULL parameters.");var B=tr(y,l.digest,!0),C=tr(y,l.digest,!1);if(f.substring(0,B.length)!==B&&f.substring(0,C.length)!==C)throw new Error("ASN.1 object does not contain a valid RSASSA-PKCS1-v1_5 DigestInfo value.");return u===l.digest}}:(n==="NONE"||n==="NULL"||n===null)&&(n={verify:function(u,f){return f=xt(f,r,!0,void 0,s),u===f}});var o=A.rsa.decrypt(a,r,!0,!1);return n.verify(i,o,r.n.bitLength())},r};A.setRsaPrivateKey=A.rsa.setPrivateKey=function(t,e,r,i,a,n,s,o){var u={n:t,e,d:r,p:i,q:a,dP:n,dQ:s,qInv:o};return u.decrypt=function(f,h,l){typeof h=="string"?h=h.toUpperCase():h===void 0&&(h="RSAES-PKCS1-V1_5");var d=A.rsa.decrypt(f,u,!1,!1);if(h==="RSAES-PKCS1-V1_5")h={decode:xt};else if(h==="RSA-OAEP"||h==="RSAES-OAEP")h={decode:function(m,y){return E.pkcs1.decode_rsa_oaep(y,m,l)}};else if(["RAW","NONE","NULL",null].indexOf(h)!==-1)h={decode:function(m){return m}};else throw new Error('Unsupported encryption scheme: "'+h+'".');return h.decode(d,u,!1)},u.sign=function(f,h){var l=!1;typeof h=="string"&&(h=h.toUpperCase()),h===void 0||h==="RSASSA-PKCS1-V1_5"?(h={encode:Aa},l=1):(h==="NONE"||h==="NULL"||h===null)&&(h={encode:function(){return f}},l=1);var d=h.encode(f,u.n.bitLength());return A.rsa.encrypt(d,u,l)},u};A.wrapRsaPrivateKey=function(t){return p.create(p.Class.UNIVERSAL,p.Type.SEQUENCE,!0,[p.create(p.Class.UNIVERSAL,p.Type.INTEGER,!1,p.integerToDer(0).getBytes()),p.create(p.Class.UNIVERSAL,p.Type.SEQUENCE,!0,[p.create(p.Class.UNIVERSAL,p.Type.OID,!1,p.oidToDer(A.oids.rsaEncryption).getBytes()),p.create(p.Class.UNIVERSAL,p.Type.NULL,!1,"")]),p.create(p.Class.UNIVERSAL,p.Type.OCTETSTRING,!1,p.toDer(t).getBytes())])};A.privateKeyFromAsn1=function(t){var e={},r=[];if(p.validate(t,Sa,e,r)&&(t=p.fromDer(E.util.createBuffer(e.privateKey))),e={},r=[],!p.validate(t,Ba,e,r)){var i=new Error("Cannot read private key. ASN.1 object does not contain an RSAPrivateKey.");throw i.errors=r,i}if(e.privateKeyVersion!=="\0"||t.value.length!==9)throw new Error("Cannot read private key. Only two-prime RSAPrivateKey version 0 is supported.");var a,n,s,o,u,f,h,l;return a=E.util.createBuffer(e.privateKeyModulus).toHex(),n=E.util.createBuffer(e.privateKeyPublicExponent).toHex(),s=E.util.createBuffer(e.privateKeyPrivateExponent).toHex(),o=E.util.createBuffer(e.privateKeyPrime1).toHex(),u=E.util.createBuffer(e.privateKeyPrime2).toHex(),f=E.util.createBuffer(e.privateKeyExponent1).toHex(),h=E.util.createBuffer(e.privateKeyExponent2).toHex(),l=E.util.createBuffer(e.privateKeyCoefficient).toHex(),A.setRsaPrivateKey(new w(a,16),new w(n,16),new w(s,16),new w(o,16),new w(u,16),new w(f,16),new w(h,16),new w(l,16))};A.privateKeyToAsn1=A.privateKeyToRSAPrivateKey=function(t){return p.create(p.Class.UNIVERSAL,p.Type.SEQUENCE,!0,[p.create(p.Class.UNIVERSAL,p.Type.INTEGER,!1,p.integerToDer(0).getBytes()),p.create(p.Class.UNIVERSAL,p.Type.INTEGER,!1,X(t.n)),p.create(p.Class.UNIVERSAL,p.Type.INTEGER,!1,X(t.e)),p.create(p.Class.UNIVERSAL,p.Type.INTEGER,!1,X(t.d)),p.create(p.Class.UNIVERSAL,p.Type.INTEGER,!1,X(t.p)),p.create(p.Class.UNIVERSAL,p.Type.INTEGER,!1,X(t.q)),p.create(p.Class.UNIVERSAL,p.Type.INTEGER,!1,X(t.dP)),p.create(p.Class.UNIVERSAL,p.Type.INTEGER,!1,X(t.dQ)),p.create(p.Class.UNIVERSAL,p.Type.INTEGER,!1,X(t.qInv))])};A.publicKeyFromAsn1=function(t){var e={},r=[];if(p.validate(t,Ea,e,r)){var i=p.derToOid(e.publicKeyOid);if(i!==A.oids.rsaEncryption){var a=new Error("Cannot read public key. Unknown OID.");throw a.oid=i,a}t=e.rsaPublicKey}if(r=[],!p.validate(t,Ca,e,r)){var a=new Error("Cannot read public key. ASN.1 object does not contain an RSAPublicKey.");throw a.errors=r,a}var n=E.util.createBuffer(e.publicKeyModulus).toHex(),s=E.util.createBuffer(e.publicKeyExponent).toHex();return A.setRsaPublicKey(new w(n,16),new w(s,16))};A.publicKeyToAsn1=A.publicKeyToSubjectPublicKeyInfo=function(t){return p.create(p.Class.UNIVERSAL,p.Type.SEQUENCE,!0,[p.create(p.Class.UNIVERSAL,p.Type.SEQUENCE,!0,[p.create(p.Class.UNIVERSAL,p.Type.OID,!1,p.oidToDer(A.oids.rsaEncryption).getBytes()),p.create(p.Class.UNIVERSAL,p.Type.NULL,!1,"")]),p.create(p.Class.UNIVERSAL,p.Type.BITSTRING,!1,[A.publicKeyToRSAPublicKey(t)])])};A.publicKeyToRSAPublicKey=function(t){return p.create(p.Class.UNIVERSAL,p.Type.SEQUENCE,!0,[p.create(p.Class.UNIVERSAL,p.Type.INTEGER,!1,X(t.n)),p.create(p.Class.UNIVERSAL,p.Type.INTEGER,!1,X(t.e))])};function sr(t,e,r){var i=E.util.createBuffer(),a=Math.ceil(e.n.bitLength()/8);if(t.length>a-11){var n=new Error("Message is too long for PKCS#1 v1.5 padding.");throw n.length=t.length,n.max=a-11,n}i.putByte(0),i.putByte(r);var s=a-3-t.length,o;if(r===0||r===1){o=r===0?0:255;for(var u=0;u<s;++u)i.putByte(o)}else for(;s>0;){for(var f=0,h=E.random.getBytes(s),u=0;u<s;++u)o=h.charCodeAt(u),o===0?++f:i.putByte(o);s=f}return i.putByte(0),i.putBytes(t),i}function xt(t,e,r,i,a){var n=Math.ceil(e.n.bitLength()/8),s=E.util.createBuffer(t),o=s.getByte(),u=s.getByte();if(o!==0||r&&u!==0&&u!==1||!r&&u!==2||r&&u===0&&typeof i>"u")throw new Error("Encryption block is invalid.");var f=0;if(u===0){f=n-3-i;for(var h=0;h<f;++h)if(s.getByte()!==0)throw new Error("Encryption block is invalid.")}else if(u===1){for(f=0;s.length()>1;){if(s.getByte()!==255){--s.read;break}++f}if(f<8&&!(a&&a._skipPaddingChecks))throw new Error("Encryption block is invalid.")}else if(u===2){for(f=0;s.length()>1;){if(s.getByte()===0){--s.read;break}++f}if(f<8&&!(a&&a._skipPaddingChecks))throw new Error("Encryption block is invalid.")}var l=s.getByte();if(l!==0||f!==n-3-s.length())throw new Error("Encryption block is invalid.");return s.getBytes()}function Ia(t,e,r){typeof e=="function"&&(r=e,e={}),e=e||{};var i={algorithm:{name:e.algorithm||"PRIMEINC",options:{workers:e.workers||2,workLoad:e.workLoad||100,workerScript:e.workerScript}}};"prng"in e&&(i.prng=e.prng),a();function a(){n(t.pBits,function(o,u){if(o)return r(o);if(t.p=u,t.q!==null)return s(o,t.q);n(t.qBits,s)})}function n(o,u){E.prime.generateProbablePrime(o,i,u)}function s(o,u){if(o)return r(o);if(t.q=u,t.p.compareTo(t.q)<0){var f=t.p;t.p=t.q,t.q=f}if(t.p.subtract(w.ONE).gcd(t.e).compareTo(w.ONE)!==0){t.p=null,a();return}if(t.q.subtract(w.ONE).gcd(t.e).compareTo(w.ONE)!==0){t.q=null,n(t.qBits,s);return}if(t.p1=t.p.subtract(w.ONE),t.q1=t.q.subtract(w.ONE),t.phi=t.p1.multiply(t.q1),t.phi.gcd(t.e).compareTo(w.ONE)!==0){t.p=t.q=null,a();return}if(t.n=t.p.multiply(t.q),t.n.bitLength()!==t.bits){t.q=null,n(t.qBits,s);return}var h=t.e.modInverse(t.phi);t.keys={privateKey:A.rsa.setPrivateKey(t.n,t.e,h,t.p,t.q,h.mod(t.p1),h.mod(t.q1),t.q.modInverse(t.p)),publicKey:A.rsa.setPublicKey(t.n,t.e)},r(null,t.keys)}}function X(t){var e=t.toString(16);e[0]>="8"&&(e="00"+e);var r=E.util.hexToBytes(e);return r.length>1&&(r.charCodeAt(0)===0&&(r.charCodeAt(1)&128)===0||r.charCodeAt(0)===255&&(r.charCodeAt(1)&128)===128)?r.substr(1):r}function ba(t){return t<=100?27:t<=150?18:t<=200?15:t<=250?12:t<=300?9:t<=350?8:t<=400?7:t<=500?6:t<=600?5:t<=800?4:t<=1250?3:2}function er(t){return E.util.isNodejs&&typeof jt[t]=="function"}function rr(t){return typeof G.globalScope<"u"&&typeof G.globalScope.crypto=="object"&&typeof G.globalScope.crypto.subtle=="object"&&typeof G.globalScope.crypto.subtle[t]=="function"}function ir(t){return typeof G.globalScope<"u"&&typeof G.globalScope.msCrypto=="object"&&typeof G.globalScope.msCrypto.subtle=="object"&&typeof G.globalScope.msCrypto.subtle[t]=="function"}function ar(t){for(var e=E.util.hexToBytes(t.toString(16)),r=new Uint8Array(e.length),i=0;i<e.length;++i)r[i]=e.charCodeAt(i);return r}});var _a={};mr(_a,{seal:()=>wa});var ur=vt(F()),Qa=vt(fr()),hr=vt(Ot()),te=vt(Yt());function wa(t,e){let r=ur.default.pki.publicKeyFromAsn1(hr.default.fromDer(atob(t)));if(r.n.bitLength()!==2048||r.e.toString()!=="65537")throw new Error("Unexpected manager key");let i=window.crypto.getRandomValues(new Uint8Array(32));try{return btoa(r.encrypt(String.fromCharCode(...e),"RSA-OAEP",{md:te.default.create(),mgf1:{md:te.default.create()},seed:String.fromCharCode(...i)}))}finally{i.fill(0)}}return Sr(_a);})();
  return httpKey.seal(spki, bytes);
}
