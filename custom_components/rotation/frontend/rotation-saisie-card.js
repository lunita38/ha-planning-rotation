/* Carte « rotation-saisie-card » : grille des semaines cliquable pour saisir et corriger les événements des calendriers.
   - Toucher un jour : feuille du jour (événements, prénom, ajout d'un code, corrections).
   - Choisir un code puis toucher des jours : saisie rapide ; la gomme vide un jour.
   - « + » : autre événement (réunion, annexe…) dans le calendrier de son choix.
   Les écritures passent par les commandes « rotation/saisie_action » (administrateur). */
const JOURS = ["L", "M", "M", "J", "V", "S", "D"];
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const pad = (n) => String(n).padStart(2, "0");
const iso = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
const parse = (s) => { const [y, m, d] = s.split("-").map(Number); return new Date(y, m - 1, d); };
const addDays = (d, n) => { const x = new Date(d); x.setDate(x.getDate() + n); return x; };
const monday = (d) => addDays(d, -((d.getDay() + 6) % 7));
const norm = (s) => String(s || "").toUpperCase().replace(/[\[\](){}]/g, "").replace(/[\s\-_.]/g, "");
const FAM = { garde: "#4f8cff", repos: "#9e9e9e", autre: "#26a69a", annexe: "#ab47bc" };
const hm = (t) => (t.length > 10 ? t.slice(11, 16) : "");

class RotationSaisieCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._start = monday(new Date());
    this._weeks = 5;
    this._data = null;
    this._active = null; // {type: "code", code} | {type: "gomme"}
    this._sheet = null;
    this._toast = "";
    this._busy = false;
  }
  setConfig(config) { this._config = config || {}; this._weeks = Math.min(Math.max(+this._config.semaines || 5, 3), 9); }
  getCardSize() { return 8; }
  static getStubConfig() { return {}; }
  set hass(h) { const first = !this._hass; this._hass = h; if (first) this._load(); }

  async _load() {
    const end = addDays(this._start, this._weeks * 7 - 1);
    for (let i = 0; i < 8; i++) {
      try {
        this._data = await this._hass.callWS({ type: "rotation/saisie_data", start: iso(this._start), end: iso(end) });
        this._index();
        break;
      } catch (e) {
        this._toast = "Lecture impossible : " + (e.message || e);
        if (e && e.code !== "not_loaded") break;
        await new Promise((r) => setTimeout(r, 1000));  // l'intégration se recharge après un réglage
      }
    }
    this._render();
  }
  _index() {
    const d = this._data;
    this._keys = {};
    Object.keys(d.regles).forEach((k) => { this._keys[norm(k)] = k; });
    this._byDay = {};
    d.events.forEach((e) => { (this._byDay[e.jour] = this._byDay[e.jour] || []).push(e); });
    this._manque = new Set(d.manque);
  }
  _rule(summary) {
    const n = norm(summary);
    let k = this._keys[n];
    if (!k) k = Object.keys(this._data.regles).find((x) => x.endsWith("*") && n.startsWith(norm(x.slice(0, -1))));
    return k ? { key: k, ...this._data.regles[k] } : null;
  }
  _color(summary, kind) {
    const r = this._rule(summary);
    if (r && r.couleur) return r.couleur;
    if (r) return FAM[r.famille] || FAM.garde;
    return kind === "ferie" ? "#e53935" : kind === "reunion" ? FAM.autre : kind === "annexe" ? FAM.annexe : "#78909c";
  }
  _isPrenom(e) { return e.prenom_ok && e.all_day && !this._rule(e.summary); }
  _palette() {
    const r = this._data.regles;
    return Object.keys(r).filter((k) => !k.endsWith("*") && r[k].mode !== "exclu")
      .sort((a, b) => ((r[a].groupe || "~") + a).localeCompare((r[b].groupe || "~") + b, "fr"));
  }

  async _act(msg, okMsg) {
    this._busy = true; this._render();
    try { await this._hass.callWS({ type: "rotation/saisie_action", ...msg }); this._toast = okMsg || ""; }
    catch (e) { this._toast = "⚠ " + (e.message || JSON.stringify(e)); }
    this._busy = false;
    await this._load();
  }

  _tapDay(jour) {
    const a = this._active;
    if (a && a.type === "code") return this._act({ action: "saisir", jour, code: a.code }, `${a.code} ajouté le ${jour.slice(8)}/${jour.slice(5, 7)}`);
    if (a && a.type === "gomme") return this._act({ action: "vider", jour }, "Jour vidé");
    this._sheet = { type: "day", jour }; this._toast = ""; this._render();
  }

  _render() {
    const d = this._data;
    const root = this.shadowRoot;
    if (!d) { root.innerHTML = `<style>${this._css()}</style><ha-card><div class="pad">${esc(this._toast) || "Chargement…"}</div></ha-card>`; return; }
    const today = iso(new Date());
    const mois = addDays(this._start, 14).toLocaleDateString("fr-FR", { month: "long", year: "numeric" });
    const pal = this._palette();
    let h = `<style>${this._css()}</style><ha-card>
      <div class="head"><button class="ic" data-a="prev">‹</button><div class="ttl">${esc(mois)}<small>${this._weeks} semaines</small></div>
        <button class="ic" data-a="next">›</button><button class="chip" data-a="today">Aujourd'hui</button><button class="plus" data-a="add" title="Autre événement">＋</button></div>
      <div class="pal">
        <button class="chip gomme ${this._active && this._active.type === "gomme" ? "on" : ""}" data-a="gomme"><ha-icon icon="mdi:eraser"></ha-icon> Gomme</button>
        ${pal.map((k) => `<button class="chip ${this._active && this._active.code === k ? "on" : ""}" data-code="${esc(k)}" style="--c:${esc(this._color(k))}"><i></i>${esc(d.regles[k].libelle || k)}</button>`).join("")}
      </div>
      ${this._active ? `<div class="mode">${this._active.type === "gomme" ? "Gomme : touche un jour pour le vider" : `Saisie rapide « ${esc(this._active.code)} » : touche les jours`} <button class="chip" data-a="stop">Terminer</button></div>` : ""}
      <div class="grid"><div class="dow">${JOURS.map((j) => `<span>${j}</span>`).join("")}</div>`;
    for (let w = 0; w < this._weeks; w++) {
      h += `<div class="row">`;
      for (let i = 0; i < 7; i++) {
        const dt = addDays(this._start, w * 7 + i), k = iso(dt);
        const evs = (this._byDay[k] || []).slice().sort((a, b) => (a.start < b.start ? -1 : 1));
        const fer = evs.filter((e) => e.kind === "ferie");
        const chips = evs.filter((e) => e.kind !== "ferie" && !this._isPrenom(e));
        const pre = evs.filter((e) => this._isPrenom(e));
        h += `<div class="cell ${k === today ? "today" : ""} ${i > 4 ? "we" : ""} ${fer.length ? "fer" : ""} ${dt.getDate() === 1 ? "m1" : ""}" data-day="${k}">
          <b>${dt.getDate()}${dt.getDate() === 1 ? `<em>${dt.toLocaleDateString("fr-FR", { month: "short" })}</em>` : ""}${this._manque.has(k) ? '<span class="q" title="Prénom manquant">?</span>' : ""}</b>
          ${chips.slice(0, 3).map((e) => `<span class="ev" style="--c:${esc(this._color(e.summary, e.kind))}">${esc(e.summary)}</span>`).join("")}
          ${chips.length > 3 ? `<span class="more">+${chips.length - 3}</span>` : ""}
          ${pre.map((e) => `<span class="pre">${esc(e.summary)}</span>`).join("")}
          ${fer.slice(0, 1).map((e) => `<span class="fe">${esc(e.summary)}</span>`).join("")}</div>`;
      }
      h += `</div>`;
    }
    h += `</div>${this._toast ? `<div class="toast">${esc(this._toast)}</div>` : ""}${this._busy ? '<div class="busy">Enregistrement…</div>' : ""}`;
    h += this._sheetHtml() + `</ha-card>`;
    root.innerHTML = h;
    this._bind();
  }

  _sheetHtml() {
    const s = this._sheet, d = this._data;
    if (!s) return "";
    let body = "";
    if (s.type === "day") {
      const evs = (this._byDay[s.jour] || []).slice().sort((a, b) => (a.start < b.start ? -1 : 1));
      const dt = parse(s.jour);
      const t0 = dt.toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long" });
      const titre = t0.charAt(0).toUpperCase() + t0.slice(1);
      const pren = evs.find((e) => this._isPrenom(e));
      body = `<h3>${esc(titre)}</h3>`;
      if (this._manque.has(s.jour)) body += `<div class="warn">Prénom manquant : un code de ce jour l'exige.</div>`;
      body += `<div class="lst">` + (evs.length ? evs.map((e) => {
        const heures = e.all_day ? "journée" : `${hm(e.start)}–${hm(e.end)}`;
        const nom = esc(d.noms[e.cal] || e.cal);
        return `<div class="item"><span class="ev big" style="--c:${esc(this._color(e.summary, e.kind))}">${esc(e.summary)}</span>
          <span class="sub">${heures} · ${nom}${e.editable ? "" : " · lecture seule"}</span>
          ${e.editable ? `<button class="ic" data-edit="${evs.indexOf(e)}">✎</button><button class="ic" data-del="${evs.indexOf(e)}">🗑</button>` : ""}</div>`;
      }).join("") : `<div class="sub">Aucun événement.</div>`) + `</div>`;
      body += `<div class="lab">Prénom de la collègue${pren ? ` : <b>${esc(pren.summary)}</b>` : ""}</div><div class="pal wrap">
        ${d.prenoms.map((p) => `<button class="chip ${pren && pren.summary === p ? "on" : ""}" data-pren="${esc(p)}">${esc(p)}</button>`).join("")}
        <input id="pn" placeholder="Autre prénom" /><button class="chip" data-pren-ok="1">OK</button>${pren ? '<button class="chip" data-pren="">Retirer</button>' : ""}</div>`;
      body += `<div class="lab">Ajouter un code</div><div class="pal wrap">${this._palette().map((k) => `<button class="chip" data-addcode="${esc(k)}" style="--c:${esc(this._color(k))}"><i></i>${esc(d.regles[k].libelle || k)}</button>`).join("")}</div>
        <div class="btns"><button class="chip" data-a="addday">＋ Autre événement ce jour</button><button class="chip" data-a="close">Fermer</button></div>`;
    } else {
      const e = s.ev || {};
      const cals = [...d.calendriers.gardes, ...d.calendriers.reunions, ...d.calendriers.annexe];
      const all = e.all_day !== false;
      body = `<h3>${s.ev ? "Corriger l'événement" : "Nouvel événement"}</h3>
        <label>Calendrier</label><select id="f-cal">${cals.map((c) => `<option value="${esc(c)}" ${(e.cal || s.cal || cals[0]) === c ? "selected" : ""}>${esc(d.noms[c] || c)}</option>`).join("")}</select>
        <label>Titre</label><input id="f-sum" value="${esc(e.summary || "")}" />
        <label>Jour</label><input id="f-jour" type="date" value="${esc(e.jour || s.jour || iso(new Date()))}" />
        <label class="chk"><input id="f-all" type="checkbox" ${all ? "checked" : ""} /> Journée entière</label>
        <div class="two" id="f-h" style="${all ? "display:none" : ""}"><div><label>Début</label><input id="f-deb" type="time" value="${esc(e.all_day === false ? hm(e.start) : "09:00")}" /></div>
        <div><label>Fin</label><input id="f-fin" type="time" value="${esc(e.all_day === false ? hm(e.end) : "10:00")}" /></div></div>
        <label>Lieu (facultatif)</label><input id="f-lieu" value="${esc(e.location || "")}" />
        <div class="btns"><button class="chip on" data-a="save">Enregistrer</button>${s.ev ? '<button class="chip" data-a="del-ev">Supprimer</button>' : ""}<button class="chip" data-a="close">Annuler</button></div>`;
    }
    return `<div class="back" data-a="close"></div><div class="sheet">${body}</div>`;
  }

  _bind() {
    const q = (sel) => this.shadowRoot.querySelectorAll(sel);
    const on = (sel, fn) => q(sel).forEach((el) => el.addEventListener("click", (ev) => { ev.stopPropagation(); fn(el, ev); }));
    const nav = (n) => { this._start = addDays(this._start, n * 7); this._data = null; this._render(); this._load(); };
    on("[data-day]", (el) => this._tapDay(el.dataset.day));
    on("[data-code]", (el) => { const c = el.dataset.code; this._active = this._active && this._active.code === c ? null : { type: "code", code: c }; this._render(); });
    on('[data-a="gomme"]', () => { this._active = this._active && this._active.type === "gomme" ? null : { type: "gomme" }; this._render(); });
    on('[data-a="stop"]', () => { this._active = null; this._render(); });
    on('[data-a="prev"]', () => nav(-(this._weeks - 1)));
    on('[data-a="next"]', () => nav(this._weeks - 1));
    on('[data-a="today"]', () => { this._start = monday(new Date()); this._data = null; this._render(); this._load(); });
    on('[data-a="add"]', () => { this._sheet = { type: "form", jour: iso(new Date()) }; this._render(); });
    on('[data-a="addday"]', () => { this._sheet = { type: "form", jour: this._sheet.jour }; this._render(); });
    on('[data-a="close"]', () => { this._sheet = null; this._render(); });
    const jour = this._sheet && this._sheet.jour;
    on("[data-addcode]", (el) => { this._sheet = null; this._act({ action: "saisir", jour, code: el.dataset.addcode }, "Ajouté"); });
    on("[data-pren]", (el) => { this._sheet = null; this._act({ action: "prenom", jour, prenom: el.dataset.pren }, "Prénom enregistré"); });
    on("[data-pren-ok]", () => { const v = (this.shadowRoot.getElementById("pn").value || "").trim(); if (v) { this._sheet = null; this._act({ action: "prenom", jour, prenom: v }, "Prénom enregistré"); } });
    const evs = jour ? (this._byDay[jour] || []).slice().sort((a, b) => (a.start < b.start ? -1 : 1)) : [];
    on("[data-edit]", (el) => { this._sheet = { type: "form", jour, ev: evs[+el.dataset.edit] }; this._render(); });
    on("[data-del]", (el) => { const e = evs[+el.dataset.del]; this._sheet = null; this._act({ action: "supprimer", calendrier: e.cal, uid: e.uid, recurrence_id: e.rid, copies: e.copies }, "Supprimé"); });
    const all = this.shadowRoot.getElementById("f-all");
    if (all) all.addEventListener("change", () => { this.shadowRoot.getElementById("f-h").style.display = all.checked ? "none" : ""; });
    on('[data-a="save"]', () => {
      const g = (i) => this.shadowRoot.getElementById(i);
      const s = this._sheet, e = s.ev;
      const msg = { action: e ? "modifier" : "ajouter", calendrier: g("f-cal").value, summary: g("f-sum").value, jour: g("f-jour").value,
        journee_entiere: g("f-all").checked, lieu: g("f-lieu").value };
      if (!msg.journee_entiere) { msg.debut = g("f-deb").value; msg.fin = g("f-fin").value; }
      if (e) { msg.ancien_calendrier = e.cal; msg.uid = e.uid; msg.recurrence_id = e.rid; msg.copies = e.copies; }
      this._sheet = null; this._act(msg, "Enregistré");
    });
    on('[data-a="del-ev"]', () => { const e = this._sheet.ev; this._sheet = null; this._act({ action: "supprimer", calendrier: e.cal, uid: e.uid, recurrence_id: e.rid, copies: e.copies }, "Supprimé"); });
  }

  _css() {
    return `:host{display:block}
    ha-card{display:block;padding:8px 6px 10px;position:relative;overflow:hidden}.pad{padding:16px}
    .head{display:flex;align-items:center;gap:6px;padding:2px 4px 6px}.ttl{flex:1;font-weight:600;text-transform:capitalize;line-height:1.1}.ttl small{display:block;font-weight:400;opacity:.6;font-size:11px;text-transform:none}
    button{font:inherit;color:inherit;cursor:pointer}
    .ic{background:none;border:0;font-size:22px;padding:2px 8px;line-height:1}
    .plus{width:36px;height:36px;border-radius:50%;border:0;background:var(--primary-color);color:#fff;font-size:22px;line-height:1}
    .chip{display:inline-flex;align-items:center;gap:5px;border:1px solid var(--divider-color);background:var(--card-background-color);border-radius:16px;padding:5px 10px;font-size:13px;white-space:nowrap;flex:none}
    .chip i{width:10px;height:10px;border-radius:50%;background:var(--c,#78909c);display:inline-block}
    .chip.on{background:color-mix(in srgb,var(--primary-color) 22%,transparent);border-color:var(--primary-color);font-weight:600}
    .chip ha-icon{--mdc-icon-size:16px}
    .pal{display:flex;gap:6px;overflow-x:auto;padding:4px;scrollbar-width:thin}.pal.wrap{flex-wrap:wrap;overflow:visible}
    .pal input{border:1px solid var(--divider-color);border-radius:16px;padding:5px 10px;background:var(--card-background-color);color:inherit;width:120px}
    .mode{margin:2px 4px 6px;padding:6px 10px;border-radius:10px;background:color-mix(in srgb,var(--primary-color) 16%,transparent);display:flex;align-items:center;justify-content:space-between;gap:8px;font-size:13px}
    .grid{padding:0 2px}.dow,.row{display:grid;grid-template-columns:repeat(7,1fr);gap:3px}.dow{font-size:11px;opacity:.6;text-align:center;padding-bottom:2px}.row{margin-bottom:3px}
    .cell{min-height:66px;border-radius:10px;background:color-mix(in srgb,var(--primary-text-color) 5%,transparent);padding:3px 3px 4px;overflow:hidden;cursor:pointer;display:flex;flex-direction:column;gap:2px;min-width:0}
    .cell.we{background:color-mix(in srgb,#3fa0f2 10%,transparent)}.cell.fer{background:color-mix(in srgb,#e53935 10%,transparent)}
    .cell.today{outline:2px solid var(--primary-color)}
    .cell b{font-size:12px;display:flex;align-items:center;gap:3px}.cell b em{font-style:normal;font-weight:400;opacity:.6;font-size:10px}
    .q{margin-left:auto;background:#fb8c00;color:#fff;border-radius:50%;width:15px;height:15px;font-size:10px;display:inline-flex;align-items:center;justify-content:center}
    .ev{display:block;background:color-mix(in srgb,var(--c) 30%,transparent);border-left:3px solid var(--c);border-radius:4px;font-size:10px;line-height:1.25;padding:0 3px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
    .ev.big{display:inline-block;font-size:13px;padding:2px 6px;max-width:100%}
    .more,.pre,.fe{font-size:9.5px;opacity:.75;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.pre{font-style:italic}.fe{color:#e53935;opacity:1}
    .toast{margin:6px 4px 0;padding:6px 10px;border-radius:10px;font-size:13px;background:color-mix(in srgb,var(--primary-text-color) 8%,transparent)}
    .busy{position:absolute;inset:0;background:color-mix(in srgb,var(--card-background-color) 60%,transparent);display:flex;align-items:center;justify-content:center;font-weight:600}
    .back{position:absolute;inset:0;background:rgba(0,0,0,.45);z-index:2}
    .sheet{position:absolute;left:0;right:0;bottom:0;z-index:3;max-height:88%;overflow:auto;background:var(--card-background-color);border-radius:16px 16px 0 0;padding:12px 14px 16px;box-shadow:0 -4px 16px rgba(0,0,0,.3)}
    .sheet h3{margin:0 0 8px}.lab,label{display:block;font-size:12px;opacity:.7;margin:10px 0 4px}
    label.chk{display:flex;gap:6px;align-items:center;opacity:1;font-size:14px}
    .sheet input[type=text],.sheet input:not([type]),.sheet input[type=date],.sheet input[type=time],.sheet select{width:100%;box-sizing:border-box;padding:8px;border-radius:8px;border:1px solid var(--divider-color);background:var(--card-background-color);color:inherit;font:inherit}
    .two{display:grid;grid-template-columns:1fr 1fr;gap:8px}.btns{display:flex;gap:8px;margin-top:14px;flex-wrap:wrap}
    .lst .item{display:flex;align-items:center;gap:6px;flex-wrap:wrap;padding:4px 0;border-bottom:1px solid var(--divider-color)}.sub{font-size:12px;opacity:.65;flex:1;min-width:120px}
    .warn{background:color-mix(in srgb,#fb8c00 25%,transparent);border-radius:8px;padding:6px 10px;font-size:13px;margin-bottom:6px}`;
  }
}
if (!customElements.get("rotation-saisie-card")) customElements.define("rotation-saisie-card", RotationSaisieCard);
window.customCards = window.customCards || [];
window.customCards.push({ type: "rotation-saisie-card", name: "Rotation : saisie", description: "Grille des semaines pour saisir et corriger les événements des calendriers." });
