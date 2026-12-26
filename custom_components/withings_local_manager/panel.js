// Bundled with the integration. No network connections outside the HA session.
const API = "withings_local_manager/manage";
const FORMAT = "withings-local-manager/1";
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
.chip{display:inline-block;border-radius:9px;background:rgba(38,169,152,.13);padding:5px 9px;margin:5px 5px 0 0;font-size:14px}
button,input,select{font:inherit;color:inherit;min-height:44px;border-radius:11px;padding:9px 14px}
button{border:none;background:rgba(90,145,163,.14);cursor:pointer;font-size:14px;font-weight:600}
button:hover{filter:brightness(.93)}button:focus-visible{outline:3px solid #e6a848}
.primary{color:white;background:var(--accent)}.danger{color:var(--error-color,#b53228);background:transparent}
.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:15px;margin:20px 0}
input:not([type=checkbox]),select{display:block;width:100%;min-width:0;background:var(--card-background-color,#fff);border:1px solid var(--rule);margin-top:5px}
label{font-size:14px}input[type=checkbox]{accent-color:var(--accent);width:19px;min-height:19px;height:19px;vertical-align:middle;margin-right:10px}
.screen{padding:10px 0;border-bottom:1px solid var(--rule)}
.screen button{min-height:36px;width:40px;padding:4px}
.end{margin-top:20px}.error{background:rgba(220,97,62,.13);padding:12px;border-radius:12px;margin:10px 0}
[hidden]{display:none!important}.empty{text-align:center;padding:35px 20px}
@media(max-width:520px){.grid{grid-template-columns:1fr}section,form{padding:15px}.row{gap:8px}main{padding-top:16px}}
`;
class WithingsManager extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this.tab = "profiles";
    this.shadowRoot.addEventListener("click", (event) => {
      const b = event.target.closest("button[data-cmd]");
      if (b && !this.busy) this.command(b.dataset.cmd, b.dataset.id);
    });
    this.shadowRoot.addEventListener("submit", (event) => {
      event.preventDefault();
      if (!this.busy) this.save(new FormData(event.target));
    });
    this.shadowRoot.addEventListener("change", (event) => {
      if (event.target.type === "checkbox" && this.editor)
        this.command("toggle", event.target.value);
      if (event.target.id === "upload") this.importFile(event.target.files[0]);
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
  t(cs, en) {
    return this.lang === "cs" ? cs : en;
  }
  title(key) {
    return this.t(...screens[key]);
  }
  async load(action, params = {}) {
    if (this.busy) return;
    this.busy = true;
    try {
      this.data = await this._hass.callWS({
        type: API,
        action,
        ...(this.data ? { revision: this.data.revision } : {}),
        ...params,
      });
      this.editor = null;
      this.render();
    } catch (error) {
      this.error(error.code);
    } finally {
      this.busy = false;
    }
  }
  error(code) {
    const t = this.t.bind(this);
    const messages = {
      proxy: t(
        "Spojení s proxy se nepodařilo ověřit. Zkontroluj ESPHome a znovu načti stav.",
        "Could not verify the proxy connection. Check ESPHome and refresh the status.",
      ),
      pin: t("Zadej šest číslic z váhy.", "Enter six digits from the scale."),
      review: t(
        "Nejprve zaškrtni potvrzení kontroly všech profilů.",
        "Review the full list and tick the confirmation box first.",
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
    const t = this.t.bind(this);
    this.shadowRoot.innerHTML = `<style>${css}</style><header><button aria-label="Menu" data-cmd="menu">☰</button><b>Withings Local</b></header>
    <main><small>WITHINGS · WBS13</small><h1>Body Smart</h1>
    <p class="hint">${t("Profily se ukládají v Home Assistantu. Přenos přes připojenou proxy vyžaduje samostatné potvrzení.", "Profiles are stored in Home Assistant. Sending via a linked proxy requires separate confirmation.")}</p>
    <div role="alert" id="error" class="error" hidden></div>
    ${this.data ? (this.editor ? this.form() : `<nav>${button("profiles", t("Profily", "Profiles") + " · " + this.data.profiles.length, "", this.tab === "profiles" ? "selected" : "")}${button("backups", t("Zálohy", "Backups") + " · " + this.data.backups.length, "", this.tab === "backups" ? "selected" : "")}${this.data.linked ? button("device", t("Váha", "Scale"), "", this.tab === "device" ? "selected" : "") : ""}</nav>${this.tab === "device" ? this.devicePage() : this.tab === "profiles" ? this.profiles() : this.backups()}`) : ""}
    </main>`;
  }
  profiles() {
    const t = this.t.bind(this),
      list = this.data.profiles;
    return (
      `<div class="row"><h2>${t("Členové domácnosti", "Household")}</h2>${list.length < 8 ? button("add", t("＋ Přidat profil", "+ Add profile"), "", "primary") : "8 / 8"}</div>` +
      (list.length
        ? list
            .map(
              (
                p,
              ) => `<section><div class="row"><h2>${esc(p.name)} <small> · ${esc(p.initials)}</small></h2>${button("edit", t("Upravit", "Edit"), p.id)}</div>
      <p class="hint">${p.height_cm.toLocaleString(this.locale)} cm · ${t("Orientační hmotnost", "Reference weight")} ${p.weight_kg.toLocaleString(this.locale)} kg</p>
      ${p.screens.map((s) => `<span class="chip">${this.title(s)}</span>`).join("")}</section>`,
            )
            .join("")
        : `<section class="empty"><h2>${t("Vytvoř první profil", "Create your first profile")}</h2><p class="hint">${t("Vyber iniciály a obrazovky. Pokud už máš zálohu správce, můžeš ji načíst.", "Choose initials and screens, or load a manager backup.")}</p>${button("backups", t("Otevřít zálohy", "Open backups"))}</section>`)
    );
  }
  backups() {
    const t = this.t.bind(this);
    return (
      `<h2>${t("Zálohy profilů a obrazovek", "Profile and screen backups")}</h2>
      <p class="hint">${t("Uchováváme posledních 20 automatických záloh a až 10 ručních. Stažený JSON obsahuje osobní údaje bez šifrování. Ulož ho bezpečně.", "Keeps 20 automatic and up to 10 manual backups. Downloaded JSON contains unencrypted personal data. Store it securely.")}</p>
      <div class="actions">${button("backup", t("Vytvořit zálohu", "Create backup"), "", "primary")}${button("export", t("Stáhnout aktuální", "Download current"))}${button("import", t("Načíst JSON", "Import JSON"))}
      <input id="upload" type="file" accept=".json,application/json" hidden></div>` +
      this.data.backups
        .map(
          (
            b,
          ) => `<section><b>${b.kind === "manual" ? t("Ruční", "Manual") : t("Automatická", "Automatic")} · ${esc(new Date(b.created).toLocaleString(this.locale))}</b>
      <p class="hint">${b.profiles.length} / 8 · ${b.profiles.map((p) => esc(p.initials)).join(", ")}</p>
      <div class="actions">${button("restore", t("Obnovit", "Restore"), b.id)}${button("export", t("Stáhnout", "Download"), b.id)}${button("delete_backup", t("Smazat", "Delete"), b.id, "danger")}</div></section>`,
        )
        .join("")
    );
  }
  form() {
    const t = this.t.bind(this),
      p = this.editor;
    return `<form autocomplete="off"><h2>${p.id ? t("Upravit profil", "Edit profile") : t("Nový profil", "New profile")}</h2><div class="grid">
    <label>${t("Jméno", "Name")}<input name="name" required maxlength="40" value="${esc(p.name)}"></label>
    <label>${t("Iniciály na váze (1–3 znaky A–Z, 0–9)", "Scale initials (1–3 characters A–Z, 0–9)")}<input name="initials" required maxlength="3" pattern="[a-zA-Z0-9]{1,3}" value="${esc(p.initials)}"></label>
    <label>${t("Datum narození (volitelné)", "Birth date (optional)")}<input type="date" name="birth_date" value="${esc(p.birth_date)}"></label>
    <label>${t("Pohlaví", "Sex")}<select name="sex">${[
      ["unspecified", t("Neuvedeno", "Unspecified")],
      ["female", t("Žena", "Female")],
      ["male", t("Muž", "Male")],
    ]
      .map(
        ([v, n]) =>
          `<option value="${v}" ${p.sex === v ? "selected" : ""}>${n}</option>`,
      )
      .join("")}</select></label>
    <label>${t("Výška", "Height")} (cm)<input type="number" step="0.1" min="0.1" max="300" required name="height_cm" value="${p.height_cm}"></label>
    <label>${t("Orientační hmotnost", "Reference weight")} (kg)<input type="number" step="0.01" min="0.01" max="300" required name="weight_kg" value="${p.weight_kg}"></label>
    </div><h2>${t("Obrazovky váhy", "Scale screens")}</h2>
    <p class="hint">${t("Hmotnost je vždy první. Další obrazovky můžeš vybrat a seřadit.", "Weight always comes first. Select and reorder additional screens.")}</p>
    <div class="actions">${button("minimal", t("Jen hmotnost", "Weight only"))}${button("full", t("Všechny", "All screens"))}</div>
    <div id="screens">${this.screenList()}</div>
    <div class="row end"><div class="actions"><button type="submit" class="primary">${t("Uložit v HA", "Save in HA")}</button>${button("cancel", t("Zrušit", "Cancel"))}</div>
    ${p.id ? button("delete", t("Smazat profil", "Delete profile"), p.id, "danger") : ""}</div></form>`;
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
    data.name = data.name.trim();
    data.initials = data.initials.toUpperCase();
    data.weight_kg = Number(data.weight_kg);
    data.height_cm = Number(data.height_cm);
    data.screens = this.editor.screens;
    const id = this.editor.id;
    this.load(id ? "edit" : "add", id ? { target: id, data } : { data });
  }
  confirmChange(count) {
    return confirm(
      this.t(
        `Nahradit všechny místní profily? Počet profilů po obnově bude ${count}.`,
        `Restore ${count} ${count === 1 ? "profile" : "profiles"}? This will replace all local profiles.`,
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
  disconnectedCallback() {
    clearTimeout(this.poll);
  }
  connectedCallback() {
    if (this.tab === "device" && this.data?.linked && !this.deviceBusy)
      this.deviceRequest("status");
  }
  async deviceRequest(action, extra = {}) {
    if (this.deviceBusy) return;
    clearTimeout(this.poll);
    this.deviceBusy = true;
    const revision = this.data.revision;
    try {
      const answer = await this._hass.callWS({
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
      this.device = answer;
      if (!entering) this.render();
      if (
        ["pairing", "pin"].includes(answer.pair) ||
        ["queued", "sending"].includes(answer.status)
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
  devicePage() {
    const t = this.t.bind(this),
      dev = this.device;
    const refresh = button(
      "dev-status",
      t("Ověřit spojení", "Check connection"),
    );
    if (!dev) return `<section>${refresh}</section>`;
    const messages = {
      seed: t(
        "Výchozí stav pochází z místní zálohy. Aktuální obsah váhy nebyl načten.",
        "The baseline comes from a local backup. Live scale settings have not been read.",
      ),
      rejected: t(
        "Proxy odmítla požadavek před přenosem. Ověř spojení a nastavení.",
        "The proxy rejected the request before transfer. Check the connection and settings.",
      ),
      queued: t(
        "Čekám nejvýše 3 minuty na vážení známé osoby. Telefonu vypni Bluetooth.",
        "Waiting up to 3 minutes for a recognized user to weigh in. Turn off Bluetooth on the phone.",
      ),
      sending: t(
        "Přenáším změny. Vyčkej na potvrzení váhy.",
        "Transferring settings. Waiting for the scale to acknowledge them.",
      ),
      ack: t(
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
        "Chybí známý profil v měření nebo nesouhlasí firmware. Nic neodesláno.",
        "No matching measurement or unsupported firmware. Nothing sent.",
      ),
      uncertain: t(
        "Výsledek není jistý. Přenos se nebude opakovat. Zkontroluj váhu a spojení.",
        "Outcome uncertain. No retry will be made. Check the scale and connection.",
      ),
    };
    const pairing = {
      idle: t(
        "Spárování použij jen u již nastavené váhy. Běžné vážení ho nepotřebuje.",
        "Pair only with an already configured scale. Normal weigh-ins do not need pairing.",
      ),
      pairing: t(
        "Čekám na požadavek PINu z váhy.",
        "Waiting for a PIN request from the scale.",
      ),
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
    const active = ["pin", "pairing"].includes(dev.pair);
    const list = ["added", "edited", "removed"]
      .map((k, i) =>
        dev.changes[k].length
          ? `<p>${[t("Přidat", "Add"), t("Změnit", "Edit"), t("Odebrat", "Remove")][i]} · ${dev.changes[k].map(esc).join(", ")}</p>`
          : "",
      )
      .join("");
    return `<div class="row"><h2>${esc(dev.node)}</h2>${refresh}</div>
    <section><h2>${t("Přenos do váhy", "Send to scale")}</h2>
    <p class="hint">${esc(messages[dev.status] || dev.status)}</p>
    ${
      dev.ticket
        ? dev.status === "queued"
          ? button("dev-cancel", t("Zrušit čekání", "Cancel transfer"))
          : ""
        : !dev.changed
          ? t(
              "Návrh odpovídá poslednímu známému seznamu.",
              "Draft matches the last known list.",
            )
          : `<strong>${this.data.profiles.length} ${t("profilů", "profiles")} · ${dev.changes.screens} ${t("obrazovek", "screens")}</strong>${list}
      ${
        dev.token
          ? `<p class="error">${dev.mode === "screens" ? t("Odešle se celý seznam obrazovek. Profily se nezmění.", "Replace all screen preferences. Profiles stay unchanged.") : t("Odešle se celý seznam osob a obrazovek včetně všech uvedených změn.", "Replace the complete roster and screen preferences with the proposed settings.")}</p>
      <label><input id="reviewed" type="checkbox">${t("Ověřil jsem všechny profily. Od poslední zálohy ani přenosu se ve Withings nic nezměnilo.", "I reviewed all profiles and no other app has changed them since the last backup or transfer.")}</label>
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
    }</section>
    <section><h2>${t("Párování Bluetooth", "Bluetooth pairing")}</h2>
    <p class="hint">${esc(pairing[dev.pair] || dev.pair)}</p>
    ${
      dev.pair === "pin"
        ? `<label>PIN<input type="password" id="pin" maxlength="6" inputmode="numeric" autocomplete="off"></label><div class="end">${button("dev-pin", t("Potvrdit PIN", "Submit PIN"), "", "primary")}</div>`
        : !active && !dev.ticket
          ? button("dev-pair", t("Spárovat váhu", "Pair scale"))
          : ""
    }</section>`;
  }
  deviceCommand(action) {
    if (this.deviceBusy) return;
    const t = this.t.bind(this);
    if (
      action === "pair" &&
      !confirm(
        t(
          "Na již nastavené váze otevři režim párování a vypni Bluetooth telefonu. Zahájit párování?",
          "Open pairing mode on the configured scale and turn off Bluetooth on your phone. Start pairing?",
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
      return this.deviceRequest("send", {
        target: this.device.token,
        confirmed: true,
      });
    }
    if (action === "cancel")
      return this.deviceRequest("cancel", { target: this.device.ticket });
    return this.deviceRequest(action);
  }
  command(cmd, id) {
    if (cmd.startsWith("dev-")) return this.deviceCommand(cmd.slice(4));
    if (cmd === "device") {
      this.tab = "device";
      this.device = null;
      this.render();
      return this.deviceRequest("status");
    }
    const t = this.t.bind(this);
    if (cmd === "menu")
      return this.dispatchEvent(
        new CustomEvent("hass-toggle-menu", { bubbles: true, composed: true }),
      );
    if (cmd === "reload") {
      clearTimeout(this.poll);
      this.tab = "profiles";
      this.device = null;
      return this.load("get");
    }
    if (cmd === "profiles" || cmd === "backups") {
      clearTimeout(this.poll);
      this.tab = cmd;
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
          : structuredClone(this.data.profiles.find((p) => p.id === id));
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
