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
nav{border-bottom:1px solid var(--rule);margin:18px 0;gap:24px}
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
      if (event.target.type === "checkbox")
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
    <p class="hint">${t("Změny se ukládají jen v Home Assistantu. Do váhy se zatím nepřenášejí.", "Changes are stored only in Home Assistant. Scale sync is not available yet.")}</p>
    <div role="alert" id="error" class="error" hidden></div>
    ${this.data ? (this.editor ? this.form() : `<nav>${button("profiles", t("Profily", "Profiles") + " · " + this.data.profiles.length, "", this.tab === "profiles" ? "selected" : "")}${button("backups", t("Zálohy", "Backups") + " · " + this.data.backups.length, "", this.tab === "backups" ? "selected" : "")}</nav>${this.tab === "profiles" ? this.profiles() : this.backups()}`) : ""}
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
  command(cmd, id) {
    const t = this.t.bind(this);
    if (cmd === "menu")
      return this.dispatchEvent(
        new CustomEvent("hass-toggle-menu", { bubbles: true, composed: true }),
      );
    if (cmd === "reload") return this.load("get");
    if (cmd === "profiles" || cmd === "backups") {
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
