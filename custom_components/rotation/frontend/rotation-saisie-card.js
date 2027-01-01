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
    this._weeks = 4;
    this._data = null;
    this._active = null; // {type: "code", code} | {type: "gomme"}
    this._sheet = null;
    this._toast = "";
    this._busy = false;
  }
  setConfig(config) { this._config = config || {}; this._weeks = Math.min(Math.max(+this._config.semaines || 4, 3), 9); }
  getCardSize() { return 8; }
  static getStubConfig() { return {}; }
  set hass(h) { const first = !this._hass; this._hass = h; if (first) this._load(); }

  async _load() {
    const end = addDays(this._start, this._weeks * 7 - 1 + 8);
    for (let i = 0; i < 8; i++) {
      try {
        this._data = await this._hass.callWS({ type: "rotation/saisie_data", start: iso(addDays(this._start, -8)), end: iso(end) });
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
    const n = norm(summary), raw = String(summary || "").toUpperCase().trim();
    let k = this._keys[n];
    if (!k) k = Object.keys(this._data.regles).find((x) => x.endsWith("*") && x.length > 1 && raw.startsWith(x.slice(0, -1).toUpperCase()));
    return k ? { key: k, ...this._data.regles[k] } : null;
  }
  _calColor(cal) { return (this._data.couleurs && this._data.couleurs[cal]) || "#78909c"; }
  _color(summary, kind, cal) {
    const r = this._rule(summary);
    if (r && r.couleur === "n") return "var(--primary-text-color)";
    if (r && r.couleur) return r.couleur;
    if (r) return this._calColor(cal || r.calendrier || (this._data.calendriers.gardes || [])[0]);
    return kind === "ferie" ? "#e53935" : this._calColor(cal);
  }
  _isPrenom(e) { return e.prenom_ok && e.all_day && !this._rule(e.summary); }
  _palette(rapide) {
    const r = this._data.regles;
    return Object.keys(r).filter((k) => !k.endsWith("*") && r[k].mode !== "exclu" && !(rapide && r[k].masque))
      .sort((a, b) => ((r[a].groupe || "~") + a).localeCompare((r[b].groupe || "~") + b, "fr"));
  }

  _ek(e) { return [e.cal, e.summary, e.start, e.end, e.all_day].join("|"); }

  // « Annuler » : on compare les événements avant et après l'action et on fait l'inverse
  _prepareUndo(avant) {
    if (!avant || !this._data) return;
    const k0 = new Set(avant.map((e) => this._ek(e))), k1 = new Set(this._data.events.map((e) => this._ek(e)));
    const del = this._data.events.filter((e) => !k0.has(this._ek(e)) && e.editable);
    const add = avant.filter((e) => !k1.has(this._ek(e)) && e.editable);
    clearTimeout(this._undoT);
    this._undo = del.length || add.length ? { del, add } : null;
    if (this._undo) this._undoT = setTimeout(() => { this._undo = null; this._render(); }, 12000);
  }

  async _undoRun() {
    const u = this._undo; if (!u) return;
    this._undo = null; clearTimeout(this._undoT); this._busy = true; this._render();
    try {
      for (const e of u.del) await this._hass.callWS({ type: "rotation/saisie_action", action: "supprimer", calendrier: e.cal, uid: e.uid, recurrence_id: e.rid, copies: e.copies });
      for (const e of u.add) {
        const m = { type: "rotation/saisie_action", action: "ajouter", calendrier: e.cal, summary: e.summary, jour: e.jour, journee_entiere: !!e.all_day, lieu: e.location || "" };
        if (e.all_day) { const f = iso(addDays(parse(String(e.end).slice(0, 10)), -1)); if (f > e.jour) m.jour_fin = f; }
        else { m.debut = hm(e.start); m.fin = hm(e.end); }
        if (this._isPrenom(e)) m.description = e.summary;
        await this._hass.callWS(m);
      }
      this._toast = "Action annulée";
    } catch (err) { this._toast = "⚠ Annulation impossible : " + (err.message || JSON.stringify(err)); }
    this._busy = false;
    await this._load();
  }

  async _act(msg, okMsg) {
    this._busy = true; this._render();
    const avant = this._data ? this._data.events.map((e) => ({ ...e })) : null;
    let reussi = false;
    const liste = Array.isArray(msg) ? msg : [msg];
    msg = liste[0];
    try { for (const m of liste) await this._hass.callWS({ type: "rotation/saisie_action", ...m }); this._toast = okMsg || ""; reussi = true; }
    catch (e) {
      const m = e.message || JSON.stringify(e);
      // jour déjà occupé : proposer le remplacement plutôt que de laisser croire à un refus
      this._toast = msg.action === "saisir" && !msg.remplacer && /un seul code par jour/.test(m)
        ? m.replace(/ : un seul code par jour\.?$/, "") + " — touche à nouveau ce jour pour le remplacer par " + msg.code
        : "⚠ " + m;
    }
    this._busy = false;
    await this._load();
    if (reussi) { this._prepareUndo(avant); this._render(); }
  }

  // codes et prénom d'un jour, prêts à être réécrits ailleurs
  _movable(jour) { return (this._byDay[jour] || []).filter((e) => e.editable && e.kind !== "ferie" && (this._isCode(e) || (this._isPrenom(e) && this._nomCourt(e)))); }
  _nomCourt(e) { const t = e.summary || ""; return t.length <= 18 && t.split(/[\s\/]+/).filter(Boolean).length <= 2 && !/\d/.test(t); }

  _moveMsgs(evs, cible) {
    return evs.map((e) => {
      const m = { action: "modifier", calendrier: e.cal, uid: e.uid, recurrence_id: e.rid, copies: e.copies, summary: e.summary, jour: cible, journee_entiere: !!e.all_day, lieu: e.location || "" };
      if (e.all_day) { const n = Math.round((parse(String(e.end).slice(0, 10)) - parse(String(e.start).slice(0, 10))) / 864e5) - 1; if (n > 0) m.jour_fin = iso(addDays(parse(cible), n)); }
      else { m.debut = hm(e.start); m.fin = hm(e.end); }
      if (this._isPrenom(e)) m.description = e.summary;
      return m;
    });
  }

  _moveDays(a, b) {
    const ea = this._movable(a), eb = this._movable(b);
    if (!ea.length) { this._toast = "Rien à déplacer ce jour-là."; return this._render(); }
    const f = (j) => `${j.slice(8)}/${j.slice(5, 7)}`;
    return this._act([...this._moveMsgs(ea, b), ...this._moveMsgs(eb, a)], eb.length ? `${f(a)} et ${f(b)} échangés` : `${f(a)} déplacé vers ${f(b)}`);
  }

  async _saveModeles(modeles, okMsg) {
    this._busy = true; this._render();
    try { await this._hass.callWS({ type: "rotation/config_set", modeles }); this._toast = okMsg; }
    catch (e) { this._toast = "⚠ " + (e.message || JSON.stringify(e)); }
    this._busy = false;
    await this._load();
  }

  _weekDays(jour) { const l = monday(parse(jour)); return [0, 1, 2, 3, 4, 5, 6].map((i) => iso(addDays(l, i))); }

  _saveWeek(jour, nom) {
    const items = [];
    this._weekDays(jour).forEach((j, i) => this._movable(j).forEach((e) => {
      const it = { d: i, summary: e.summary, cal: e.cal, all_day: !!e.all_day, prenom: this._isPrenom(e) };
      if (e.all_day) it.span = Math.max(1, Math.round((parse(String(e.end).slice(0, 10)) - parse(String(e.start).slice(0, 10))) / 864e5));
      else { it.debut = hm(e.start); it.fin = hm(e.end); }
      items.push(it);
    }));
    if (!items.length) { this._toast = "Cette semaine n'a ni code ni prénom à enregistrer."; return this._render(); }
    return this._saveModeles({ ...(this._data.modeles || {}), [nom]: items }, `Semaine type « ${nom} » enregistrée (${items.length} éléments).`);
  }

  _applyWeek(jour, nom) {
    const items = (this._data.modeles || {})[nom] || [], jours = this._weekDays(jour);
    const msgs = jours.map((j) => ({ action: "vider", jour: j }));
    items.forEach((it) => {
      const j = jours[it.d];
      const m = { action: "ajouter", calendrier: it.cal, summary: it.summary, jour: j, journee_entiere: !!it.all_day, lieu: "" };
      if (it.all_day) { if ((it.span || 1) > 1) m.jour_fin = iso(addDays(parse(j), it.span - 1)); }
      else { m.debut = it.debut; m.fin = it.fin; }
      if (it.prenom) m.description = it.summary;
      msgs.push(m);
    });
    return this._act(msgs, `« ${nom} » appliquée à la semaine du ${jours[0].slice(8)}/${jours[0].slice(5, 7)}`);
  }

  _tapDay(jour) {
    const a = this._active;
    if (a && a.type === "code") {
      // nouvel appui sur le même jour dans les 2 s : le code qu'on vient de poser est remplacé
      const l = this._last, rec = !!l && l.jour === jour && Date.now() - l.t < 2000;
      this._last = { jour, t: Date.now() };
      return this._act({ action: "saisir", jour, code: a.code, ...(rec ? { remplacer: true } : {}) },
        `${a.code} ${rec ? "remplace" : "ajouté"} le ${jour.slice(8)}/${jour.slice(5, 7)}`).then(() => { if (this._last) this._last.t = Date.now(); });
    }
    if (a && a.type === "gomme") return this._act({ action: "vider", jour }, "Jour vidé");
    if (a && a.type === "savewk") { this._active = null; return this._saveWeek(jour, a.name); }
    if (a && a.type === "applywk") return this._applyWeek(jour, a.model);
    if (a && a.type === "move") {
      if (!a.src) { a.src = jour; this._toast = `Jour de départ : ${jour.slice(8)}/${jour.slice(5, 7)}. Touche la destination.`; return this._render(); }
      if (a.src === jour) { a.src = null; this._toast = "Déplacement annulé."; return this._render(); }
      const src = a.src; a.src = null;
      return this._moveDays(src, jour);
    }
    this._sheet = { type: "day", jour }; this._toast = ""; this._render();
  }

  _render() {
    const d = this._data;
    const root = this.shadowRoot;
    if (!d) { root.innerHTML = `<style>${this._css()}</style><ha-card><div class="pad">${esc(this._toast) || "Chargement…"}</div></ha-card>`; return; }
    const today = iso(new Date());
    const mois = addDays(this._start, 14).toLocaleDateString("fr-FR", { month: "long", year: "numeric" });
    const pal = this._palette(true);
    const act = this._active;
    const chipHtml = (k) => `<button class="sol ${act && act.code === k ? "on" : ""}" data-code="${esc(k)}" style="${esc(this._pill(k))}">${esc(d.regles[k].libelle || k)}</button>`;
    let h = `<style>${this._css()}</style><ha-card>
      <div class="head"><button class="ic" data-a="prevp" aria-label="Période précédente">«</button><button class="ic" data-a="prev" aria-label="Semaine précédente">‹</button><div class="ttl">${esc(mois)}</div>
        <button class="ic" data-a="next" aria-label="Semaine suivante">›</button><button class="ic" data-a="nextp" aria-label="Période suivante">»</button><button class="chip sm" data-a="today">Aujourd'hui</button><button class="plus" data-a="add" title="Autre événement">＋</button></div>
      <div class="grid">${this._headHtml(today)}`;
    this._bands = this._computeBands();
    const days = [];
    for (let i = 0; i < this._weeks * 7; i++) days.push(this._info(iso(addDays(this._start, i)), today));
    for (let w = 0; w < this._weeks; w++) {
      h += `<div class="row">${days.slice(w * 7, w * 7 + 7).map((d, i) => this._cellHtml(d, w * 7 + i, days)).join("")}</div>`;
    }
    h += `</div><div class="tools">
      <button class="gom ${act && act.type === "gomme" ? "on" : ""}" data-a="gomme" title="Vider un jour"><ha-icon icon="mdi:eraser"></ha-icon></button>
      <button class="gom ${act && act.type === "move" ? "on" : ""}" data-a="move" title="Déplacer ou échanger un jour"><ha-icon icon="mdi:swap-horizontal"></ha-icon></button>
      <button class="gom ${act && (act.type === "savewk" || act.type === "applywk") ? "on" : ""}" data-a="modeles" title="Semaines types"><ha-icon icon="mdi:calendar-week"></ha-icon></button>
      ${act ? `<button class="stopb" data-a="stop">✕ Terminer</button>` : '<span class="tip">Gomme, déplacement ou code, puis touche les jours</span>'}
    </div><div class="pal2">${pal.map(chipHtml).join("")}</div>${this._toast ? `<div class="toast">${esc(this._toast)}${this._undo ? ' <button class="chip sm" data-a="undo">↶ Annuler</button>' : ""}</div>` : ""}${this._busy ? '<div class="busy">Enregistrement…</div>' : ""}`;
    h += this._sheetHtml() + `</ha-card>`;
    root.innerHTML = h;
    this._bind();
  }

  _headHtml(today) {
    const col = today >= iso(this._start) && today <= iso(addDays(this._start, this._weeks * 7 - 1)) ? (parse(today).getDay() + 6) % 7 : -1;
    return `<div class="dow">${JOURS.map((l, i) => i === col
      ? `<div><span class="tdy">${l}</span></div>`
      : `<div class="${i >= 5 ? "wk" : ""}">${l}</div>`).join("")}</div>`;
  }
  _isCode(e) {
    return !!this._rule(e.summary) || /^[\[\{\(]/.test(e.summary || "") || (!e.all_day && new Date(e.end) - new Date(e.start) > 3600000);
  }
  _pal(e) {
    const r = this._rule(e.summary), c = r && r.couleur;
    if (c === "n") return { neutral: true };
    if (c && c[0] === "#") return { hex: c };
    if (/^\[/.test(e.summary || "")) return { hex: "#D81B60" };
    return { hex: this._calColor(e.cal) };
  }
  _computeBands() {
    const keys = [];
    for (let i = -8; i < this._weeks * 7 + 8; i++) keys.push(iso(addDays(this._start, i)));
    const gar = (k) => (this._byDay[k] || []).filter((e) => e.kind === "garde");
    const role = (e) => { const r = this._rule(e.summary); return r ? r.role : ""; };
    const hasCode = (k) => gar(k).some((e) => this._isCode(e));
    const fer = (k) => (this._byDay[k] || []).some((e) => e.kind === "ferie");
    const wk = (k) => (parse(k).getDay() + 6) % 7 >= 5;
    const atRaw = {}, caRaw = {}, at = {}, band = {};
    keys.forEach((k) => {
      atRaw[k] = gar(k).some((e) => this._isCode(e) && (role(e) === "arret" || /^\{/.test(e.summary)));
      caRaw[k] = (this._byDay[k] || []).some((e) => role(e) === "conge");
    });
    keys.forEach((k, i) => {
      at[k] = atRaw[k];
      if (!at[k] && wk(k) && !hasCode(k)) {
        let j = i - 1; while (j >= 0 && wk(keys[j]) && !hasCode(keys[j])) j--;
        let j2 = i + 1; while (j2 < keys.length && wk(keys[j2]) && !hasCode(keys[j2])) j2++;
        if (j >= 0 && j2 < keys.length && atRaw[keys[j]] && atRaw[keys[j2]]) at[k] = true;
      }
    });
    keys.forEach((k) => { band[k] = !!caRaw[k] && !fer(k) && !at[k]; });
    const isRc = (k) => gar(k).some((e) => role(e) === "accole");
    const emptyWk = (k) => wk(k) && !hasCode(k) && !fer(k);
    const nb = (i, dir) => {
      let j = i + dir;
      while (j >= 0 && j < keys.length && emptyWk(keys[j]) && !band[keys[j]]) j += dir;
      return j >= 0 && j < keys.length && !!band[keys[j]];
    };
    for (let it = 0; it < 14; it++) {
      let changed = false;
      keys.forEach((k, i) => {
        if (band[k] || fer(k) || at[k]) return;
        if (isRc(k) && (nb(i, -1) || nb(i, 1))) { band[k] = true; changed = true; }
        else if (emptyWk(k) && nb(i, -1) && nb(i, 1)) { band[k] = true; changed = true; }
      });
      if (!changed) break;
    }
    const out = {};
    keys.forEach((k) => { out[k] = at[k] ? "at" : (band[k] ? "ca" : ""); });
    return out;
  }
  _hm(e) { return e.all_day ? "" : `${hm(e.start)}–${hm(e.end)}`; }
  _info(k, today) {
    const evs = (this._byDay[k] || []).slice().sort((a, b) => (a.start < b.start ? -1 : 1));
    const gar = evs.filter((e) => e.kind === "garde");
    const codes = gar.filter((e) => this._isCode(e));
    const ann = evs.filter((e) => e.kind === "annexe" && this._rule(e.summary));
    const up = (e) => norm(e.summary);
    const cme = codes.find((e) => up(e) === "CME");
    let main = codes.find((e) => up(e) !== "CME" && !/^\{/.test(e.summary)) || codes.find((e) => up(e) !== "CME") || codes[0];
    let sub = "";
    if (!main && ann.length) { main = ann[0]; sub = ann.slice(0, 2).map((e) => this._hm(e)).join(" / "); }
    const rule = main && this._rule(main.summary);
    const nonCodes = gar.filter((e) => !this._isCode(e));
    const isName = (e) => e.summary.length <= 18 && e.summary.split(/[\s\/]+/).filter(Boolean).length <= 2 && !/\d/.test(e.summary);
    const names = rule && rule.prenom ? nonCodes.filter((e) => isName(e)) : [];
    const otherDescs = nonCodes.filter((e) => !names.includes(e));
    // un événement d'un calendrier de réunions n'est jamais un code, même s'il dure plus d'une heure
    const autres = evs.filter((e) => e.kind !== "ferie" && !(e.kind === "garde" && this._isCode(e)) && !names.includes(e) && !(e.kind === "annexe" && this._rule(e.summary)));
    // un titre inconnu en journée entière est une note, pas un événement à case pleine
    const notes = autres.filter((e) => e.all_day), others = autres.filter((e) => !e.all_day);
    const needs = !!(rule && rule.prenom);
    const mate = names.map((e) => e.summary).join(" / ");
    if (main && !sub) {
      if (up(main) === "CME") sub = this._hm(main);
      else if (evs.some((e) => e.kind === "reunion") && rule && rule.famille === "autre") sub = evs.filter((e) => e.kind === "reunion").slice(0, 2).map((e) => this._hm(e)).join(" / ");
    }
    if (main && !sub && up(main) !== "CME") { const n0 = otherDescs[0] || notes[0]; if (n0) sub = n0.summary; }
    const hasCme = !!cme && !!main && up(main) !== "CME";
    if (hasCme) sub = (sub ? sub + " · " : "") + "CME " + this._hm(cme);
    const band = (this._bands && this._bands[k]) || "";
    const atEv = gar.find((e) => this._isCode(e) && (/^\{/.test(e.summary) || (this._rule(e.summary) || {}).role === "arret"));
    // événements de la journée qui n'apparaissent pas dans la case : on le signale par « +N »
    const vus = new Set([main, hasCme ? cme : null, ...names].filter(Boolean));
    if (main && up(main) !== "CME") { const n0 = otherDescs[0] || notes[0]; if (n0 && sub === n0.summary) vus.add(n0); }
    if (!main) notes.forEach((e) => vus.add(e));
    if (main && evs.some((e) => e.kind === "reunion") && rule && (up(main) === "REU" || rule.famille === "autre")) evs.filter((e) => e.kind === "reunion").slice(0, 2).forEach((e) => vus.add(e));
    if (main && ann.length && ann.includes(main)) ann.slice(0, 2).forEach((e) => vus.add(e));
    if (!main || !sub) others.slice(0, 2).forEach((e) => vus.add(e));
    const hidden = evs.filter((e) => e.kind !== "ferie" && !vus.has(e)).length;
    const dt = parse(k);
    return { key: k, hidden, num: dt.getDate(), mon: dt.getMonth(), we: (dt.getDay() + 6) % 7 >= 5, today: k === today, past: k < today,
      ferie: (evs.find((e) => e.kind === "ferie") || {}).summary || "", atName: atEv ? atEv.summary : "{AT}", bandCode: (atEv ? atEv.summary : ((evs.find((e) => (this._rule(e.summary) || {}).role === "conge") || evs.find((e) => (this._rule(e.summary) || {}).role === "accole") || {}).summary || "")), others, note: notes.map((e) => e.summary).join(" · "), main, rule, mate, needs, missing: this._manque.has(k), hasCme, sub, band,
      extra: evs.filter((e) => e.kind !== "ferie" && e !== main && e !== cme && !names.includes(e) && !(gar.includes(e) && codes.includes(e))).length };
  }
  _cellHtml(d, idx, days) {
    const col = idx % 7, GOLD = "#F2C230", WE = "#3FA0F2";
    const sh = [];
    if (d.today) { sh.push("inset 0 0 0 3px var(--primary-color)"); sh.push("inset 0 0 0 5px var(--card-background-color)"); }
    if (d.ferie) sh.push(`inset 0 0 0 ${d.today ? 7 : 2}px ${GOLD}`);
    if (this._active && this._active.type === "move" && this._active.src === d.key) sh.push("inset 0 0 0 4px #e65100");
    const base = `box-shadow:${sh.join(",") || "none"};`;
    const num = (mode) => d.ferie ? `<span class="np" style="background:${GOLD};color:#14171c">${d.num === 1 ? "" : "★ "}${d.num}</span>`
      : d.today ? `<span class="np" style="background:var(--primary-color);color:#fff">${d.num}</span>`
      : d.we ? `<span class="np" style="background:${mode === "solid" ? "rgba(0,0,0,.34)" : WE};color:#fff">${d.num}</span>`
      : `<span class="nn">${d.num}</span>`;
    const mois = d.num === 1 ? `<span class="mo">${["janv", "févr", "mars", "avr", "mai", "juin", "juil", "août", "sept", "oct", "nov", "déc"][d.mon]}</span>` : "";
    const more = d.hidden ? `<span class="more" title="Plus d'événements dans le détail du jour">+${d.hidden}</span>` : "";
    const head = (mode, right) => `<div class="hd">${num(mode)}<span class="rt">${right || mois}${more}</span></div>`;
    const auj = '<div class="auj">AUJ.</div>';
    const sub = (t) => t ? `<div class="sb">${esc(t)}</div>` : (d.today ? auj : '<div style="min-height:11px"></div>');
    const op = d.past ? 0.62 : 1;
    const q = d.missing ? '<span class="qq" title="Prénom manquant">?</span>' : "";
    const wrap = (inner, style) => `<div class="cell" data-day="${d.key}" style="${base}${style};opacity:${op}">${inner}</div>`;
    if (d.band) {
      const same = (j) => days[j] && days[j].band === d.band;
      const prev = col > 0 && same(idx - 1), next = col < 6 && same(idx + 1);
      let s0 = idx; while (s0 % 7 > 0 && same(s0 - 1)) s0--;
      let e0 = idx; while (e0 % 7 < 6 && same(e0 + 1)) e0++;
      const isAt = d.band === "at";
      // série de jours au même code : un libellé par série (les jours sans code reprennent celui d'à côté)
      const lbl = []; for (let j = s0; j <= e0; j++) lbl.push(days[j].bandCode || "");
      for (let j = 1; j < lbl.length; j++) if (!lbl[j]) lbl[j] = lbl[j - 1];
      for (let j = lbl.length - 2; j >= 0; j--) if (!lbl[j]) lbl[j] = lbl[j + 1];
      const my = lbl[idx - s0];
      let a0 = idx - s0; while (a0 > 0 && lbl[a0 - 1] === my) a0--;
      let a1 = idx - s0; while (a1 < lbl.length - 1 && lbl[a1 + 1] === my) a1++;
      const show = idx - s0 === a0 + Math.floor((a1 - a0) / 2);
      const w = isAt ? 1.5 : 2, r1 = prev ? 0 : 12, r2 = next ? 0 : 12, CAC = "#D81B60";
      const st = `border-style:solid;border-width:${w}px ${next ? 0 : w}px ${w}px ${prev ? 0 : w}px;margin:0 ${next ? -2 : 0}px 0 ${prev ? -2 : 0}px;border-radius:${r1}px ${r2}px ${r2}px ${r1}px;`
        + (isAt ? "border-color:color-mix(in srgb,var(--primary-text-color) 60%,transparent);background:repeating-linear-gradient(135deg,color-mix(in srgb,var(--primary-text-color) 22%,transparent) 0 6px,transparent 6px 12px);"
          : `border-color:${CAC};background:color-mix(in srgb,${CAC} 22%,transparent);color:color-mix(in srgb,${CAC} 85%,var(--primary-text-color));`);
      const lab = show ? (isAt ? `<div class="big" style="font-size:13px">${esc(my || "{AT}")}</div>` : `<div class="big" style="font-size:11px;display:flex;flex-direction:column;align-items:center"><ha-icon icon="mdi:beach" style="--mdc-icon-size:16px"></ha-icon>${esc(my || "CA")}</div>`) : "<div></div>";
      return wrap(`${head("plain")}${lab}${d.today ? auj : '<div style="min-height:11px"></div>'}`, st);
    }
    if (!d.main) {
      let bg = "color-mix(in srgb,var(--primary-text-color) 4%,transparent)", bd = "1.5px solid color-mix(in srgb,var(--primary-text-color) 30%,transparent)";
      if (d.ferie) { bg = `color-mix(in srgb,${GOLD} 20%,transparent)`; bd = `2px solid color-mix(in srgb,${GOLD} 75%,transparent)`; }
      else if (d.we) { bg = `color-mix(in srgb,${WE} 14%,transparent)`; bd = `1.5px solid color-mix(in srgb,${WE} 55%,transparent)`; }
      const lab = `<div class="rest"><span>${d.ferie ? "férié" : "repos"}</span>${this._chips(d)}${d.ferie ? `<small>${esc(d.ferie)}</small>` : ""}${d.note ? `<small class="nt">${esc(d.note)}</small>` : ""}${d.today ? auj : ""}</div>`;
      return wrap(`${head("plain", q)}${lab}`, `border-radius:12px;background:${bg};border:${bd}`);
    }
    const g = d.main, p = this._pal(g);
    const r = d.rule || {};
    const rest = /^\[/.test(g.summary) || r.famille === "repos" || r.famille === "annexe";
    let bg, fg, bd;
    if (rest) { const c = p.neutral ? "var(--primary-text-color)" : p.hex; bg = `color-mix(in srgb,${c} 8%,transparent)`; fg = `color-mix(in srgb,${c} 85%,var(--primary-text-color))`; bd = `2px solid ${c}`; }
    else if (p.neutral) { bg = "var(--primary-text-color)"; fg = "var(--card-background-color)"; bd = "2px solid transparent"; }
    else { const n = parseInt(p.hex.slice(1), 16), lum = 0.299 * (n >> 16) + 0.587 * ((n >> 8) & 255) + 0.114 * (n & 255); bg = p.hex; fg = lum > 150 ? "#14171c" : "#fff"; bd = `2px solid color-mix(in srgb,${p.hex} 70%,#000)`; }
    const prov = /^\(/.test(g.summary);
    if (prov) bd = bd.replace("solid", "dashed");
    const t = (r.libelle || g.summary), fs = t.length <= 3 ? 15 : t.length <= 5 ? 12.5 : t.length <= 8 ? 10.5 : 9;
    const cme = d.hasCme ? '<span class="cme">CME</span>' : "";
    let low;
    if (d.needs && d.mate) low = `<div class="mate"><ha-icon icon="mdi:account-multiple"></ha-icon>${esc(d.mate)}</div>`;
    else if (d.needs) low = '<div class="mate miss" title="Prénom manquant"><ha-icon icon="mdi:account-question"></ha-icon>?</div>';
    else low = d.sub || !d.others.length ? sub(d.sub) : this._chips(d);
    return wrap(`${head(rest ? "plain" : "solid", cme)}<div class="big" style="font-size:${fs}px;${prov ? "font-style:italic" : ""}">${esc(t)}</div>${low}`,
      `border-radius:12px;background:${bg};color:${fg};border:${bd}`);
  }

  // style d'une pastille de code, identique à celui des cases de la grille
  _pill(summary, kind, cal) {
    const r = this._rule(summary), c0 = this._color(summary, kind, cal);
    const neutral = c0.startsWith("var(");
    const rest = /^\[/.test(summary || "") || (r && (r.famille === "repos" || r.famille === "annexe"));
    const prov = /^\(/.test(summary || "");
    const ln = prov ? "dashed" : "solid";
    if (rest) { const c = neutral ? "var(--primary-text-color)" : c0; return `background:color-mix(in srgb,${c} 8%,transparent);color:color-mix(in srgb,${c} 85%,var(--primary-text-color));border:2px ${ln} ${c}`; }
    if (neutral) return `background:var(--primary-text-color);color:var(--card-background-color);border:2px ${ln} transparent`;
    const n = parseInt(c0.slice(1), 16), fg = 0.299 * (n >> 16) + 0.587 * ((n >> 8) & 255) + 0.114 * (n & 255) > 150 ? "#14171c" : "#fff";
    return `background:${c0};color:${fg};border:2px ${ln} color-mix(in srgb,${c0} 70%,#000)`;
  }

  _chips(d) {
    return d.others.slice(0, 2).map((e) => {
      const c = this._calColor(e.cal), n = parseInt(c.slice(1), 16);
      const fg = 0.299 * (n >> 16) + 0.587 * ((n >> 8) & 255) + 0.114 * (n & 255) > 150 ? "#14171c" : "#fff";
      return `<div class="evc" style="background:${c};color:${fg}">${esc(e.summary || "(sans titre)")}</div>`;
    }).join("") + (d.others.length > 2 ? `<div class="evc">+${d.others.length - 2}</div>` : "");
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
        return `<div class="item"><span class="sol" style="${esc(this._pill(e.summary, e.kind, e.cal))}">${esc(e.summary)}</span>
          <span class="sub">${heures} · ${nom}${e.editable ? "" : " · lecture seule"}</span>
          ${e.editable ? `<button class="ic" data-edit="${evs.indexOf(e)}">✎</button><button class="ic" data-del="${evs.indexOf(e)}">🗑</button>` : ""}</div>`;
      }).join("") : `<div class="sub">Aucun événement.</div>`) + `</div>`;
      body += `<div class="lab">Prénom de la collègue${pren ? ` : <b>${esc(pren.summary)}</b>` : ""}</div><div class="pal wrap">
        ${d.prenoms.map((p) => `<button class="chip ${pren && pren.summary === p ? "on" : ""}" data-pren="${esc(p)}">${esc(p)}</button>`).join("")}
        <input id="pn" placeholder="Autre prénom" /><button class="chip" data-pren-ok="1">OK</button>${pren ? '<button class="chip" data-pren="">Retirer</button>' : ""}</div>`;
      body += `<div class="lab">Ajouter un code</div><div class="pal wrap">${this._palette().map((k) => `<button class="sol" data-addcode="${esc(k)}" style="${esc(this._pill(k))}">${esc(d.regles[k].libelle || k)}</button>`).join("")}</div>
        <div class="btns"><button class="chip" data-a="addday">＋ Autre événement ce jour</button><button class="chip" data-a="close">Fermer</button></div>`;
    } else if (s.type === "modeles") {
      const mod = d.modeles || {}, noms = Object.keys(mod);
      body = `<h3>Semaines types</h3><div class="sub">Une semaine type garde les codes et prénoms de chaque jour. Appliquée à une semaine, elle remplace ses codes et prénoms.</div>
        <div class="lst">${noms.length ? noms.map((n) => `<div class="item"><b>${esc(n)}</b><span class="sub">${mod[n].length} éléments</span>
          ${s.confirm === n ? `<button class="chip on" data-mod-del-ok="${esc(n)}">Oui, supprimer</button>` : `<button class="chip on" data-mod-apply="${esc(n)}">Appliquer</button><button class="ic" data-mod-del="${esc(n)}">🗑</button>`}</div>`).join("") : '<div class="sub">Aucune semaine type enregistrée.</div>'}</div>
        <div class="lab">Enregistrer une semaine</div><div class="pal wrap"><input id="mn" placeholder="Nom (ex. Semaine A)" /><button class="chip on" data-mod-save="1">Choisir la semaine</button></div>
        <div class="btns"><button class="chip" data-a="close">Fermer</button></div>`;
    } else {
      const e = s.ev ? s.ev : { ...(s.draft || {}), all_day: s.draft ? s.draft.all : undefined, start: s.draft && s.draft.deb, end: s.draft && s.draft.fin, location: s.draft && s.draft.lieu };
      const CATS = [["gardes", "Gardes"], ["reunions", "Réunions"], ["annexe", "Annexe"]];
      const cals = [...d.calendriers.gardes, ...d.calendriers.reunions, ...d.calendriers.annexe];
      const cur = e.cal || s.cal || cals[0];
      const cat = s.cat || (CATS.find(([k]) => (d.calendriers[k] || []).includes(cur)) || CATS[0])[0];
      const dispo = (d.calendriers[cat] || []).length ? d.calendriers[cat] : cals;
      const all = s.draft && !s.ev ? !!s.draft.all : e.all_day !== false;
      body = `<h3>${s.ev ? "Corriger l'événement" : "Nouvel événement"}</h3>
        ${s.ev ? "" : `<label>Catégorie</label>`}<div class="pal wrap">${s.ev ? "" : CATS.filter(([k]) => (d.calendriers[k] || []).length).map(([k, l]) => `<button class="chip ${cat === k ? "on" : ""}" data-cat="${k}">${l}</button>`).join("")}</div>
        <label>Calendrier</label><select id="f-cal">${(s.ev ? cals : dispo).map((c) => `<option value="${esc(c)}" ${cur === c ? "selected" : ""}>${esc(d.noms[c] || c)}</option>`).join("")}</select>
        <label>Titre</label><input id="f-sum" value="${esc(e.summary || "")}" />
        <label>Jour</label><input id="f-jour" type="date" value="${esc(e.jour || s.jour || iso(new Date()))}" />
        <label class="chk"><input id="f-all" type="checkbox" ${all ? "checked" : ""} /> Journée entière</label>
        <div class="two" id="f-h" style="${all ? "display:none" : ""}"><div><label>Début</label><input id="f-deb" type="time" value="${esc(s.draft && !s.ev ? (s.draft.deb || "09:00") : e.all_day === false ? hm(e.start) : "09:00")}" /></div>
        <div><label>Fin</label><input id="f-fin" type="time" value="${esc(s.draft && !s.ev ? (s.draft.fin || "10:00") : e.all_day === false ? hm(e.end) : "10:00")}" /></div></div>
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
    on('[data-a="undo"]', () => this._undoRun());
    on('[data-a="modeles"]', () => { this._sheet = { type: "modeles" }; this._render(); });
    on("[data-mod-apply]", (el) => { this._active = { type: "applywk", model: el.dataset.modApply }; this._sheet = null; this._toast = `Touche un jour de la semaine où appliquer « ${el.dataset.modApply} ».`; this._render(); });
    on("[data-mod-save]", () => { const n = (this.shadowRoot.getElementById("mn").value || "").trim(); if (!n) { this._toast = "Donne d'abord un nom."; return this._render(); } this._active = { type: "savewk", name: n }; this._sheet = null; this._toast = `Touche un jour de la semaine à enregistrer sous « ${n} ».`; this._render(); });
    on("[data-mod-del]", (el) => { this._sheet = { type: "modeles", confirm: el.dataset.modDel }; this._render(); });
    on("[data-mod-del-ok]", (el) => { const m = { ...(this._data.modeles || {}) }; delete m[el.dataset.modDelOk]; this._sheet = null; this._saveModeles(m, "Semaine type supprimée."); });
    on('[data-a="move"]', () => { this._active = this._active && this._active.type === "move" ? null : { type: "move", src: null }; this._toast = this._active ? "Touche le jour à déplacer, puis le jour de destination (s'il est occupé, les deux sont échangés)." : ""; this._render(); });
    on('[data-a="gomme"]', () => { this._active = this._active && this._active.type === "gomme" ? null : { type: "gomme" }; this._render(); });
    on('[data-a="stop"]', () => { this._active = null; this._render(); });
    on('[data-a="prevp"]', () => nav(-(this._weeks - 1)));
    on('[data-a="nextp"]', () => nav(this._weeks - 1));
    on('[data-a="prev"]', () => nav(-1));
    on('[data-a="next"]', () => nav(1));
    on('[data-a="today"]', () => { this._start = monday(new Date()); this._data = null; this._render(); this._load(); });
    on('[data-a="add"]', () => { this._sheet = { type: "form", jour: iso(new Date()) }; this._render(); });
    on('[data-a="addday"]', () => { this._sheet = { type: "form", jour: this._sheet.jour }; this._render(); });
    on('[data-a="close"]', () => { this._sheet = null; this._render(); });
    on("[data-cat]", (el) => { const g = (i) => this.shadowRoot.getElementById(i); const s0 = this._sheet; if (s0.ev) return;
      s0.cat = el.dataset.cat; s0.draft = { summary: g("f-sum").value, jour: g("f-jour").value, all: g("f-all").checked, deb: g("f-deb").value, fin: g("f-fin").value, lieu: g("f-lieu").value }; s0.cal = null; this._render(); });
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
    .head{display:flex;align-items:center;gap:6px;padding:2px 4px 6px}.ttl{flex:1;font-weight:600;text-transform:capitalize;line-height:1.1}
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
    .grid{padding:0 2px}.dow,.row{display:grid;grid-template-columns:repeat(7,minmax(0,1fr));gap:4px}.dow{padding-bottom:4px}.dow>div{text-align:center;font-size:10.5px;font-weight:700;line-height:16px;color:var(--secondary-text-color)}.dow .wk{color:#3FA0F2;font-weight:800}
    .tdy{display:inline-block;min-width:16px;padding:0 5px;border-radius:9px;background:var(--primary-color);color:#fff;font-size:10.5px;font-weight:800;line-height:16px}.row{margin-bottom:4px}
    .cell{position:relative;box-sizing:border-box;min-width:0;height:74px;overflow:hidden;padding:6px 4px 4px;display:flex;flex-direction:column;align-items:center;justify-content:space-between;white-space:normal;cursor:pointer}
    .hd{align-self:stretch;display:flex;justify-content:space-between;align-items:flex-start;gap:2px}
    .np{padding:0 4px;border-radius:8px;font-size:9.5px;font-weight:800;line-height:14px;white-space:nowrap}.nn{font-size:9.5px;font-weight:700;line-height:14px;opacity:.85}.mo{font-size:7px;letter-spacing:-.2px;font-weight:800;line-height:14px;opacity:.85}
    .auj{padding:0 4px;border-radius:5px;background:var(--primary-color);color:#fff;font-size:7.5px;font-weight:800;line-height:11px;letter-spacing:.3px}
    .big{font-weight:800;line-height:1.05;text-align:center;overflow-wrap:anywhere}
    .sb{max-width:100%;font-size:8px;line-height:1.1;text-align:center;opacity:.92;overflow-wrap:anywhere;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.evc{font-size:8px;font-weight:700;line-height:1.15;border-radius:6px;padding:1px 4px;margin-top:1px;max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;box-sizing:border-box}
    .rest{display:flex;flex-direction:column;align-items:center;gap:2px;max-width:100%}.rest span{font-size:10px;font-weight:700;line-height:1.1;color:var(--secondary-text-color)}.rest small{font-size:8px;line-height:1.1;text-align:center;color:var(--secondary-text-color);overflow-wrap:anywhere}
    .rt{display:inline-flex;align-items:center;gap:3px}.more{min-width:16px;padding:0 4px;border-radius:8px;background:var(--primary-text-color);color:var(--card-background-color);font-size:9px;font-weight:800;line-height:14px;text-align:center;box-sizing:border-box}
    .cme{padding:0 3px;border-radius:5px;background:rgba(0,0,0,.28);color:#fff;font-size:8px;font-weight:800}
    .mate{max-width:100%;box-sizing:border-box;display:inline-flex;align-items:center;gap:2px;padding:0 4px;border-radius:7px;background:color-mix(in srgb,currentColor 22%,transparent);font-size:9.5px;font-weight:700;line-height:13px;white-space:nowrap;overflow:hidden}.mate ha-icon{--mdc-icon-size:11px}
    .mate.miss{background:#fb8c00;color:#fff}
    .qq{margin-left:auto;background:#fb8c00;color:#fff;border-radius:50%;width:15px;height:15px;font-size:10px;font-weight:800;display:inline-flex;align-items:center;justify-content:center}
    .ev{display:block;background:color-mix(in srgb,var(--c) 30%,transparent);border-left:3px solid var(--c);border-radius:4px;font-size:10px;line-height:1.25;padding:0 3px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.ev.big{display:inline-block;font-size:13px;padding:2px 6px;max-width:100%}
    .chip.sm{padding:3px 9px;font-size:12px}.head{padding:0 2px 4px}.ic{font-size:20px;padding:0 5px}.plus{width:30px;height:30px;font-size:19px}
    .tools{display:flex;align-items:center;gap:8px;padding:6px 4px 2px}
    .gom{display:inline-flex;align-items:center;justify-content:center;width:36px;height:36px;border-radius:50%;border:1px solid var(--divider-color);background:color-mix(in srgb,var(--primary-text-color) 8%,var(--card-background-color));color:var(--primary-text-color);padding:0;flex:none}
    .gom ha-icon{--mdc-icon-size:21px}.gom.on{background:var(--primary-text-color);color:var(--card-background-color);box-shadow:0 0 0 2px var(--card-background-color),0 0 0 4px var(--primary-color)}
    .stopb{border:1px solid var(--divider-color);background:var(--card-background-color);border-radius:8px;padding:4px 10px;font-size:12.5px;font-weight:700}.tip{font-size:11.5px;opacity:.6}
    .pal2{display:flex;flex-wrap:wrap;gap:5px;padding:4px 4px 2px}
    .sol{border:2px solid transparent;border-radius:13px;padding:4px 10px;font-size:12px;font-weight:800;line-height:1.2;white-space:nowrap}
    .sol.on{box-shadow:0 0 0 2px var(--card-background-color),0 0 0 4px var(--primary-color);transform:scale(1.04)}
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
