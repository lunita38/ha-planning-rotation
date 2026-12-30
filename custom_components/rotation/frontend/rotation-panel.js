/* Panneau Rotation : règles, calendriers, seuils, prénoms (lit et écrit les mêmes réglages que « Configurer »). */
const ROLES_CAL = [["gardes", "Gardes (lecture et saisie)"], ["reunions", "Réunions"], ["annexe", "Annexes (heures informatives)"], ["feries", "Jours fériés et vacances (lecture seule)"]];
const MODES = [["duree", "Durée de l'événement"], ["forfait", "Forfait (heures fixes par jour)"], ["aucune", "Aucune heure"], ["exclu", "Ignoré"]];
const FAMILLES = [["garde", "Garde"], ["repos", "Repos"], ["autre", "Autre"], ["annexe", "Annexe"]];
const ROLES = [["", "Aucun"], ["court", "Forfait à part"], ["conge", "Congé"], ["arret", "Arrêt"], ["accole", "Repos collé aux congés"]];
const SEUILS = [["roll_max_h", "Alerte au-delà de (h sur 7 jours glissants)"], ["week_max_h", "Semaine mise en valeur au-delà de (h)"], ["theo_h", "Heures théoriques par jour ouvré"], ["ferie_h", "Heures par jour férié non travaillé"], ["max_h", "Événement exclu au-delà de (h)"], ["night_from", "Nuit à partir de (h)"], ["night_to", "Nuit jusqu'à (h)"]];

const AIDE = {
  regles: "Chaque règle dit comment compter un code écrit dans ton calendrier (ex. « NUIT 20h » compte sa durée, « CA » compte 7 h 30). Touche une règle pour la modifier, « + » pour en ajouter.",
  calendriers: "Les calendriers que Rotation lit pour calculer tes heures. Le premier de « Gardes » reçoit les gardes saisies ; une règle peut écrire ailleurs (ex. ACT-A → ANNEXE).",
  seuils: "Les limites qui déclenchent les alertes (ex. plus de 60 h sur 7 jours glissants) et les horaires de nuit pour les primes.",
  prenoms: "Les prénoms de tes collègues, proposés en un tap quand tu saisis une garde qui en demande un.",
};
const HINT = {
  mode: "Durée : on compte les heures de l'événement. Forfait : toujours le même nombre d'heures par jour (ex. CA = 7,5 h). Aucune : l'événement n'apporte pas d'heures.",
  heures: "Seulement pour un forfait.",
  famille: "Sert à ranger la règle dans les totaux (gardes, repos, autres, annexes).",
  role: "Cas particuliers : congé et arrêt forment des bandes sur la grille.",
  groupe: "Regroupe les codes dans les totaux de l'année (ex. « Nuits »).",
  libelle: "Nom lisible à la place du code (vide = le code).",
  couleur: "Couleur du code sur la grille.",
  cal: "Où cette règle écrit quand tu la saisis. Vide = le calendrier de gardes par défaut.",
  prime: "Les heures de nuit et de week-end de ce code comptent pour les primes.",
  prenom: "À la saisie, un repère orange « ? » rappelle que le prénom de la collègue manque.",
  debut: "Heure de début proposée à la saisie. Vide : déduite de ce qui existe déjà dans ton calendrier.",
  fin: "Heure de fin (si elle est avant le début, c'est le lendemain : ex. 20:00 → 08:00).",
  journee: "L'événement est écrit sur toute la journée, sans heures. Début et fin sont alors ignorés.",
  cumulable: "Peut s'ajouter à un autre code le même jour (ex. FORFAIT, REUNION). Sinon, un seul code par jour.",
};
const hint = (k) => `<div class="hint">${HINT[k]}</div>`;
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

class RotationPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._tab = "regles";
    this._cfg = null;
    this._edit = null; // {code, rule, isNew}
    this._msg = "";
  }
  set hass(h) { const first = !this._hass; this._hass = h; if (first) this._load(); }
  set narrow(n) { const ch = this._narrow !== n; this._narrow = n; if (ch && this._cfg) this._render(); }
  set panel(p) { this._panel = p; }

  async _load() {
    // Après un enregistrement, l'intégration se recharge quelques secondes : on réessaie.
    for (let i = 0; i < 8; i++) {
      try { this._cfg = await this._hass.callWS({ type: "rotation/config_get" }); this._msg = this._msg.startsWith("Lecture") ? "" : this._msg; break; }
      catch (e) {
        this._msg = "Lecture impossible : " + (e.message || e);
        if (e && e.code !== "not_loaded") break;
        await new Promise((r) => setTimeout(r, 1000));
      }
    }
    this._render();
  }
  async _save(part, okMsg) {
    try {
      await this._hass.callWS({ type: "rotation/config_set", ...part });
      this._msg = okMsg || "Enregistré.";
      await this._load();
    } catch (e) { this._msg = "Erreur : " + (e.message || e); this._render(); }
  }

  _calName(id) { const s = this._hass.states[id]; return (s && s.attributes.friendly_name) || id; }

  _render() {
    const c = this._cfg;
    const tabs = [["regles", "Règles"], ["calendriers", "Calendriers"], ["seuils", "Seuils"], ["prenoms", "Prénoms"]];
    let body = "";
    if (!c) body = `<p class="sub">${esc(this._msg || "Chargement…")}</p>`;
    else if (this._tab === "regles") body = this._rules() + `<div class="btn2" data-backup>💾 Sauvegarder les règles</div><div class="btn2" data-restore>📥 Restaurer une sauvegarde</div>`;
    else if (this._tab === "calendriers") body = this._cals();
    else if (this._tab === "seuils") body = this._seuils();
    else body = this._prenoms();
    const nr = c ? Object.keys(c.regles).length : 0;
    this.shadowRoot.innerHTML = `<style>
      :host{display:block;background:var(--primary-background-color);color:var(--primary-text-color);min-height:100vh;font-family:var(--paper-font-body1_-_font-family,Roboto,sans-serif)}
      .wrap{max-width:720px;margin:0 auto;padding:10px 10px 90px}
      .menu{background:rgba(255,255,255,.18);border:0;color:#fff;border-radius:50%;width:36px;height:36px;display:inline-flex;align-items:center;justify-content:center;flex:none;padding:0}.ban{display:flex;align-items:center;gap:12px}.bt{min-width:0}.ban{border-radius:14px;background:linear-gradient(135deg,#546e7a,#6d8791);color:#fff;padding:12px 16px;font-weight:600;font-size:18px;position:relative;overflow:hidden}
      .ban small{display:block;font-weight:400;font-size:12px;opacity:.85}
      .ban:after{content:"⚙️";position:absolute;right:12px;top:2px;font-size:40px;opacity:.25}
      .tabs{display:flex;gap:6px;margin:10px 0;flex-wrap:wrap}
      .tab{border:1px solid var(--divider-color);border-radius:16px;padding:6px 12px;font-size:13px;background:var(--card-background-color);cursor:pointer}
      .tab.on{background:var(--primary-color);color:#fff;border-color:var(--primary-color)}
      .grp{text-transform:capitalize;margin:12px 2px 4px;font-size:12px;color:var(--secondary-text-color);font-weight:600}
      .r{display:flex;align-items:center;gap:8px;background:var(--card-background-color);border:1px solid var(--divider-color);border-radius:12px;margin-bottom:5px;padding:9px 11px;font-size:14px;cursor:pointer}
      .r b{flex:1;font-weight:500}.r small{display:block;color:var(--secondary-text-color);font-size:11px;font-weight:400}
      .dot{width:12px;height:12px;border-radius:6px;flex:none;background:var(--secondary-text-color)}
      .pill{font-size:10px;border-radius:9px;padding:2px 7px;background:color-mix(in srgb,var(--primary-color) 18%,transparent);color:var(--primary-color)}
      .pill.o{background:color-mix(in srgb,#e08a00 20%,transparent);color:#c07000}
      .sub{color:var(--secondary-text-color);font-size:13px}
      .fab{position:fixed;right:18px;bottom:18px;width:54px;height:54px;border-radius:27px;background:var(--primary-color);color:#fff;font-size:30px;text-align:center;line-height:52px;cursor:pointer}
      .dim{position:fixed;inset:0;background:rgba(0,0,0,.4);z-index:5}
      .sheet{position:fixed;left:0;right:0;bottom:0;max-height:88vh;overflow:auto;background:var(--card-background-color);border-radius:18px 18px 0 0;padding:14px 16px 20px;z-index:6;max-width:720px;margin:0 auto}
      .sheet h3{margin:0 0 10px}
      label{display:block;font-size:11px;color:var(--secondary-text-color);margin:8px 0 3px}
      input,select{width:100%;box-sizing:border-box;padding:9px 10px;border-radius:10px;border:1px solid var(--divider-color);background:var(--primary-background-color);color:var(--primary-text-color);font-size:14px}
      input[type=color]{padding:2px;height:38px}
      .row{display:flex;gap:8px}.row>div{flex:1}
      .sw{display:flex;align-items:center;justify-content:space-between;padding:9px 2px;border-bottom:1px solid var(--divider-color);font-size:14px}
      .sw input{width:auto}
      .btn{margin-top:12px;border-radius:12px;background:var(--primary-color);color:#fff;text-align:center;padding:12px;font-weight:600;cursor:pointer}
      .btn2{margin-top:8px;border-radius:12px;border:1px solid var(--divider-color);text-align:center;padding:10px;font-size:14px;cursor:pointer}
      .btn2.red{color:var(--error-color,#c0392b)}.btn.red{background:var(--error-color,#c0392b)}
      .warnbox{background:color-mix(in srgb,#e53935 14%,transparent);border:1px solid #e53935;border-radius:10px;padding:8px 10px;margin:10px 0 6px;font-size:13px}.cc{width:20px;height:20px;padding:0;border:0;border-radius:50%;background:none;vertical-align:middle;margin-right:6px}.chips{display:flex;flex-wrap:wrap;gap:6px;margin:6px 0}.chip{border:1px solid var(--divider-color);border-radius:16px;padding:5px 11px;font-size:13px;background:var(--card-background-color)}
      .help{background:color-mix(in srgb,var(--primary-color) 10%,transparent);border-radius:12px;padding:9px 12px;font-size:13px;margin:0 0 8px}.hint{font-size:11px;color:var(--secondary-text-color);margin:3px 2px 0}.msg{margin:8px 2px;font-size:13px;color:var(--primary-color)}
    </style>
    <div class="wrap"><div class="ban">${this._narrow ? '<button class="menu" data-menu aria-label="Menu de Home Assistant"><svg viewBox="0 0 24 24" width="24" height="24"><path fill="currentColor" d="M3 6h18v2H3V6m0 5h18v2H3v-2m0 5h18v2H3v-2z"/></svg></button>' : ""}<div class="bt">Rotation · Réglages<small>${nr} règles · calendriers, seuils et prénoms</small></div></div>
    <div class="tabs">${tabs.map(([k, l]) => `<span class="tab ${this._tab === k ? "on" : ""}" data-tab="${k}">${l}</span>`).join("")}</div>
    <div class="help">${AIDE[this._tab]}</div>${this._msg ? `<div class="msg">${esc(this._msg)}</div>` : ""}${body}</div>
    ${this._tab === "regles" && c ? `<div class="fab" data-add>+</div>` : ""}${this._edit ? this._sheet() : ""}${this._backup ? this._backupSheet() : ""}${this._restore ? this._restoreSheet() : ""}`;
    this._bind();
  }

  _rules() {
    const rules = this._cfg.regles, groups = {};
    Object.entries(rules).forEach(([code, r]) => { (groups[r.groupe || r.famille || "Autres"] = groups[r.groupe || r.famille || "Autres"] || []).push([code, r]); });
    return Object.keys(groups).sort().map((g) => `<div class="grp">${esc(g)}</div>` + groups[g].sort((a, b) => a[0].localeCompare(b[0])).map(([code, r]) => `
      <div class="r" data-code="${esc(code)}"><i class="dot" style="${r.couleur ? "background:" + esc(r.couleur) : ""}"></i>
      <b>${esc(r.libelle || code)}<small>${esc((MODES.find((m) => m[0] === r.mode) || [])[1] || r.mode)}${r.mode === "forfait" ? " · " + r.heures + " h" : ""}${r.role ? " · " + esc((ROLES.find((x) => x[0] === r.role) || [])[1]) : ""}${r.calendrier ? " · écrit dans " + esc(this._calName(r.calendrier)) : ""}</small></b>
      ${r.prenom ? '<span class="pill o">prénom</span>' : ""}${r.cumulable ? '<span class="pill">cumulable</span>' : ""}${r.journee ? '<span class="pill">journée</span>' : r.debut && r.fin ? `<span class="pill">${esc(r.debut)}–${esc(r.fin)}</span>` : ""}</div>`).join("")).join("") || '<p class="sub">Aucune règle.</p>';
  }

  _cals() {
    const c = this._cfg, all = Object.keys(this._hass.states).filter((e) => e.startsWith("calendar.")).sort();
    return ROLES_CAL.map(([k, l]) => `<div class="grp">${l}</div><div class="chips">${(c.calendriers[k] || []).map((id) => `<span class="chip"><input type="color" class="cc" data-calcol="${id}" value="${esc((c.couleurs_cal || {})[id] || "#4f8cff")}"><span data-rm="${k}|${id}">${esc(this._calName(id))} ✕</span></span>`).join("") || '<span class="sub">Aucun</span>'}</div>
      <select data-addcal="${k}"><option value="">+ Ajouter un calendrier…</option>${all.filter((e) => !(c.calendriers[k] || []).includes(e)).map((e) => `<option value="${e}">${esc(this._calName(e))}</option>`).join("")}</select>`).join("")
      + `<p class="sub">La pastille de couleur sert à afficher les événements sans code dans la carte de saisie, et les codes dont la règle n'a pas de couleur.</p><p class="sub">Le premier calendrier de « Gardes » reçoit la saisie par défaut ; une règle peut imposer un autre calendrier d'écriture (ACT-A et ACT-B → ANNEXE).</p>`;
  }

  _seuils() {
    const r = this._cfg.reglages;
    return SEUILS.map(([k, l]) => `<label>${l}</label><input type="number" step="0.25" data-seuil="${k}" value="${esc(r[k])}">`).join("")
      + `<div class="sw">Jours fériés de week-end comptés<input type="checkbox" data-seuil-b="ferie_weekend" ${r.ferie_weekend ? "checked" : ""}></div><div class="btn" data-save-seuils>Enregistrer</div>`;
  }

  _prenoms() {
    const p = this._cfg.prenoms;
    return `<p class="sub">Prénoms de collègues proposés en un tap lors de la saisie.</p><div class="chips">${p.map((n) => `<span class="chip" data-rmp="${esc(n)}">${esc(n)} ✕</span>`).join("") || '<span class="sub">Aucun</span>'}</div>
      <div class="row"><div><input id="np" placeholder="Nouveau prénom"></div><div style="flex:none"><div class="btn2" data-addp style="margin:0;padding:9px 14px">Ajouter</div></div></div>`;
  }

  _sheet() {
    const { code, rule: r, isNew } = this._edit;
    const sel = (id, opts, val) => `<select id="${id}">${opts.map(([v, l]) => `<option value="${v}" ${v === val ? "selected" : ""}>${esc(l)}</option>`).join("")}</select>`;
    const cals = [["", "Calendrier de saisie par défaut"], ...Object.keys(this._hass.states).filter((e) => e.startsWith("calendar.")).sort().map((e) => [e, this._calName(e)])];
    const sw = (id, l, v, k) => `<div class="sw">${l}<input type="checkbox" id="${id}" ${v ? "checked" : ""}></div>${hint(k)}`;
    return `<div class="dim" data-close></div><div class="sheet"><h3>${isNew ? "Nouvelle règle" : esc(code)}</h3>
      <label>Code (tel qu'écrit dans le calendrier)</label><input id="f-code" placeholder="ex. NUIT 20h" value="${esc(isNew ? "" : code)}">${isNew ? "" : '<div class="sub">Modifier ce code renomme la règle : les événements déjà écrits dans le calendrier gardent leur ancien titre.</div>'}
      <div class="row"><div><label>Comportement</label>${sel("f-mode", MODES, r.mode)}${hint("mode")}</div><div><label>Heures (forfait)</label><input id="f-heures" type="number" step="0.25" value="${esc(r.heures)}">${hint("heures")}</div></div>
      <div class="row"><div><label>Famille</label>${sel("f-famille", FAMILLES, r.famille)}${hint("famille")}</div><div><label>Rôle particulier</label>${sel("f-role", ROLES, r.role || "")}${hint("role")}</div></div>
      <div class="row"><div><label>Groupe</label><input id="f-groupe" value="${esc(r.groupe)}">${hint("groupe")}</div><div><label>Nom affiché</label><input id="f-libelle" value="${esc(r.libelle)}">${hint("libelle")}</div></div>
      <div class="row"><div><label>Couleur</label><input id="f-couleur" type="color" value="${/^#[0-9a-f]{6}$/i.test(r.couleur || "") ? r.couleur : "#9e9e9e"}">${hint("couleur")}</div><div><label>Calendrier d'écriture</label>${sel("f-cal", cals, r.calendrier || "")}${hint("cal")}</div></div>
      <div class="row"><div><label>Début</label><input id="f-debut" type="time" value="${esc(r.debut || "")}"${r.journee ? " disabled" : ""}>${hint("debut")}</div><div><label>Fin</label><input id="f-fin" type="time" value="${esc(r.fin || "")}"${r.journee ? " disabled" : ""}>${hint("fin")}</div></div>
      ${sw("f-journee", "Toute la journée (sans heures)", r.journee, "journee")}
      ${sw("f-prime", "Compte pour les primes", r.prime, "prime")}${sw("f-prenom", "Prénom de la collègue obligatoire", r.prenom, "prenom")}${sw("f-cumulable", "Cumulable avec un autre code le même jour", r.cumulable, "cumulable")}
      <div class="btn" data-ok>Enregistrer</div>${isNew ? "" : this._confirmDel ? `<div class="warnbox">Supprimer définitivement la règle « ${esc(code)} » ? Les événements déjà écrits dans ton agenda ne sont pas touchés, mais ils ne seront plus comptés.</div><div class="btn red" data-del-ok>Oui, supprimer la règle</div>` : '<div class="btn2 red" data-del>Supprimer cette règle</div>'}<div class="btn2" data-close>Annuler</div></div>`;
  }

  _backupJson() {
    const c = this._cfg;
    return JSON.stringify({ sauvegarde_rotation: new Date().toISOString().slice(0, 10), regles: c.regles, reglages: c.reglages, calendriers: c.calendriers, prenoms: c.prenoms, couleurs_cal: c.couleurs_cal }, null, 2);
  }

  _backupSheet() {
    return `<div class="dim" data-close-backup></div><div class="sheet"><h3>Sauvegarde des règles</h3>
      <div class="sub">Copie ce texte dans une note, ou télécharge-le : il contient toutes tes règles, seuils, calendriers et prénoms.</div>
      <textarea id="bk" readonly style="width:100%;height:180px;margin:8px 0;box-sizing:border-box;font:11px monospace;background:var(--card-background-color);color:inherit;border:1px solid var(--divider-color);border-radius:10px;padding:8px">${esc(this._backupJson())}</textarea>
      <div class="btn" data-copy>Copier</div><div class="btn2" data-dl>Télécharger le fichier</div><div class="btn2" data-close-backup>Fermer</div></div>`;
  }

  _restoreSheet() {
    const r = this._restore, p = r.parsed;
    return `<div class="dim" data-close-restore></div><div class="sheet"><h3>Restaurer une sauvegarde</h3>
      ${p ? `<div class="warnbox">Cette sauvegarde contient <b>${Object.keys(p.regles || {}).length} règles</b>${p.prenoms ? `, ${p.prenoms.length} prénoms` : ""}${p.calendriers ? ", les calendriers" : ""}${p.reglages ? " et les seuils" : ""}. Elle <b>remplace</b> tes réglages actuels.</div>
        <div class="btn red" data-restore-ok>Oui, tout remplacer</div>`
      : `<div class="sub">Colle ici le texte copié avec « Sauvegarder les règles ».</div>
        <textarea id="rs" style="width:100%;height:160px;margin:8px 0;box-sizing:border-box;font:11px monospace;background:var(--card-background-color);color:inherit;border:1px solid var(--divider-color);border-radius:10px;padding:8px"></textarea>
        ${r.err ? `<div class="warnbox">${esc(r.err)}</div>` : ""}<div class="btn" data-restore-check>Vérifier</div>`}
      <div class="btn2" data-close-restore>Annuler</div></div>`;
  }

  _bind() {
    const $ = (s) => this.shadowRoot.querySelectorAll(s), on = (s, f) => $(s).forEach((e) => e.addEventListener("click", () => f(e)));
    on("[data-backup]", () => { this._backup = true; this._render(); });
    on("[data-close-backup]", () => { this._backup = false; this._render(); });
    on("[data-restore]", () => { this._restore = {}; this._render(); });
    on("[data-close-restore]", () => { this._restore = null; this._render(); });
    on("[data-restore-check]", () => {
      try {
        const p = JSON.parse(this.shadowRoot.getElementById("rs").value);
        if (!p || typeof p.regles !== "object" || Array.isArray(p.regles) || !Object.keys(p.regles).length) throw new Error("Aucune règle trouvée dans ce texte.");
        const bad = Object.entries(p.regles).find(([k, v]) => !v || typeof v !== "object" || !v.mode);
        if (bad) throw new Error("La règle « " + bad[0] + " » est incomplète.");
        this._restore = { parsed: p };
      } catch (e) { this._restore = { err: "Texte illisible : " + (e.message || e) }; }
      this._render();
    });
    on("[data-restore-ok]", () => {
      const p = this._restore.parsed, d = { regles: p.regles };
      ["reglages", "calendriers", "prenoms", "couleurs_cal"].forEach((k) => { if (p[k]) d[k] = p[k]; });
      this._restore = null; this._save(d, "Sauvegarde restaurée.");
    });
    on("[data-copy]", async () => {
      const t = this.shadowRoot.getElementById("bk");
      try { await navigator.clipboard.writeText(t.value); this._msg = "Copié."; }
      catch (e) { t.removeAttribute("readonly"); t.select(); document.execCommand && document.execCommand("copy"); this._msg = "Copié (ou sélectionné : copie-le à la main)."; }
      this._backup = false; this._render();
    });
    on("[data-dl]", () => {
      const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([this._backupJson()], { type: "application/json" }));
      a.download = "rotation-sauvegarde.json"; document.body.appendChild(a); a.click(); a.remove();
    });
    on("[data-menu]", () => this.dispatchEvent(new CustomEvent("hass-toggle-menu", { bubbles: true, composed: true })));
    on("[data-tab]", (e) => { this._tab = e.dataset.tab; this._msg = ""; this._render(); });
    on("[data-code]", (e) => { this._confirmDel = false; this._edit = { code: e.dataset.code, rule: { ...this._cfg.regles[e.dataset.code] }, isNew: false }; this._render(); });
    on("[data-add]", () => { this._edit = { code: "", rule: { mode: "duree", heures: 0, prime: true, famille: "garde", couleur: "", role: "", groupe: "", libelle: "", prenom: false, cumulable: false, calendrier: "", journee: false, debut: "", fin: "" }, isNew: true }; this._render(); });
    on("[data-close]", () => { this._edit = null; this._confirmDel = false; this._render(); });
    on("[data-ok]", () => this._okRule());
    on("[data-del]", () => { this._confirmDel = true; this._render(); });
    on("[data-del-ok]", () => { const regles = { ...this._cfg.regles }; delete regles[this._edit.code]; this._edit = null; this._confirmDel = false; this._save({ regles }, "Règle supprimée."); });
    $("[data-calcol]").forEach((i) => i.addEventListener("change", () => this._save({ couleurs_cal: { ...(this._cfg.couleurs_cal || {}), [i.dataset.calcol]: i.value } }, "Couleur enregistrée.")));
    on("[data-rm]", (e) => { const [k, id] = e.dataset.rm.split("|"); const cal = { ...this._cfg.calendriers, [k]: this._cfg.calendriers[k].filter((x) => x !== id) }; this._save({ calendriers: cal }); });
    $("[data-addcal]").forEach((s) => s.addEventListener("change", () => { if (!s.value) return; const k = s.dataset.addcal; this._save({ calendriers: { ...this._cfg.calendriers, [k]: [...(this._cfg.calendriers[k] || []), s.value] } }); }));
    on("[data-save-seuils]", () => { const r = {}; $("[data-seuil]").forEach((i) => (r[i.dataset.seuil] = Number(i.value))); $("[data-seuil-b]").forEach((i) => (r[i.dataset.seuilB] = i.checked)); this._save({ reglages: r }); });
    on("[data-addp]", () => { const v = this.shadowRoot.getElementById("np").value.trim(); if (v) this._save({ prenoms: [...new Set([...this._cfg.prenoms, v])] }); });
    on("[data-rmp]", (e) => this._save({ prenoms: this._cfg.prenoms.filter((n) => n !== e.dataset.rmp) }));
  }

  _okRule() {
    const g = (id) => this.shadowRoot.getElementById(id);
    const code = g("f-code").value.trim(), ancien = this._edit.isNew ? "" : this._edit.code;
    if (!code) { this._msg = "Le code est obligatoire."; this._render(); return; }
    const rule = { mode: g("f-mode").value, heures: Number(g("f-heures").value || 0), prime: g("f-prime").checked, famille: g("f-famille").value,
      couleur: g("f-couleur").value === "#9e9e9e" && !this._edit.rule.couleur ? "" : g("f-couleur").value, role: g("f-role").value, groupe: g("f-groupe").value.trim(),
      libelle: g("f-libelle").value.trim(), prenom: g("f-prenom").checked, cumulable: g("f-cumulable").checked, calendrier: g("f-cal").value,
      journee: g("f-journee").checked, debut: g("f-debut").value, fin: g("f-fin").value };
    const regles = { ...this._cfg.regles };
    if (ancien && ancien !== code) {
      if (Object.keys(regles).some((k) => k !== ancien && k.toUpperCase() === code.toUpperCase())) { this._msg = "Une règle porte déjà ce code."; this._render(); return; }
      delete regles[ancien];
    }
    this._edit = null;
    this._save({ regles: { ...regles, [code]: rule } }, ancien && ancien !== code ? "Règle renommée." : "Règle enregistrée.");
  }
}
customElements.define("rotation-panel", RotationPanel);
