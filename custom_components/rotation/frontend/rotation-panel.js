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
  recopie: "Copie (ou déplace) les événements d'un calendrier vers un autre. Tu vois toujours un rapport avant que quoi que ce soit soit écrit.",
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
  meme: "Pour changer de code sans casser l'historique : si ce code et celui choisi tombent le même jour, ils ne sont comptés qu'une fois (même forfait, ou même événement aux mêmes horaires).",
  masque: "Le code n'apparaît plus dans la barre de la saisie rapide. Il reste proposé dans la fenêtre du jour et continue d'être compté.",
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
    const tabs = [["regles", "Règles"], ["calendriers", "Calendriers"], ["seuils", "Seuils"], ["prenoms", "Prénoms"], ["recopie", "Recopie"]];
    let body = "";
    if (!c) body = `<p class="sub">${esc(this._msg || "Chargement…")}</p>`;
    else if (this._tab === "regles") body = this._rules() + `<div class="btn2" data-backup>💾 Sauvegarder les règles</div><div class="btn2" data-restore>📥 Restaurer une sauvegarde</div>`;
    else if (this._tab === "calendriers") body = this._cals();
    else if (this._tab === "seuils") body = this._seuils();
    else if (this._tab === "recopie") body = this._rc_view();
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
      .r.al{margin-left:18px;border-style:dashed}.pill.lnk{cursor:pointer;text-decoration:underline}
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
      .stp{display:flex;align-items:center;gap:6px;font-size:12px;margin:4px 0 10px;color:var(--secondary-text-color)}.stp i{font-style:normal;width:22px;height:22px;border-radius:11px;background:var(--divider-color);color:var(--primary-text-color);display:inline-flex;align-items:center;justify-content:center;font-size:12px;flex:none}.stp i.on{background:var(--primary-color);color:#fff}.stp i.ok{background:#43a047;color:#fff}.stp s{flex:1;height:1px;background:var(--divider-color)}
      .cal{display:flex;align-items:center;gap:10px;background:var(--card-background-color);border:1px solid var(--divider-color);border-radius:12px;margin-bottom:6px;padding:9px 11px;font-size:14px;cursor:pointer}.cal.on{border-color:var(--primary-color);background:color-mix(in srgb,var(--primary-color) 12%,transparent)}.cal small{display:block;font-size:11px;color:var(--secondary-text-color)}.cal b{flex:1;font-weight:500}.cal .rad{width:18px;height:18px;border-radius:9px;border:2px solid var(--secondary-text-color);flex:none}.cal.on .rad{border-color:var(--primary-color);background:radial-gradient(var(--primary-color) 45%,transparent 50%)}
      .chip.on{background:var(--primary-color);color:#fff;border-color:var(--primary-color)}.chip{cursor:pointer}
      .kpi{display:flex;gap:6px;margin:8px 0}.kpi div{flex:1;text-align:center;border:1px solid var(--divider-color);border-radius:12px;padding:8px 2px;background:var(--card-background-color);font-size:11px;color:var(--secondary-text-color)}.kpi b{display:block;font-size:22px;color:var(--primary-text-color)}
      .susp{display:flex;gap:8px;align-items:flex-start;padding:7px 2px;border-bottom:1px solid var(--divider-color);font-size:13px}.susp input{width:auto;margin-top:3px}.susp small{display:block;color:var(--secondary-text-color);font-size:11px}
      .okbox{background:color-mix(in srgb,#43a047 16%,transparent);border:1px solid #43a047;border-radius:10px;padding:8px 10px;margin:8px 0;font-size:13px}
      .help{background:color-mix(in srgb,var(--primary-color) 10%,transparent);border-radius:12px;padding:9px 12px;font-size:13px;margin:0 0 8px}.hint{font-size:11px;color:var(--secondary-text-color);margin:3px 2px 0}.msg{margin:8px 2px;font-size:13px;color:var(--primary-color)}
    </style>
    <div class="wrap"><div class="ban">${this._narrow ? '<button class="menu" data-menu aria-label="Menu de Home Assistant"><svg viewBox="0 0 24 24" width="24" height="24"><path fill="currentColor" d="M3 6h18v2H3V6m0 5h18v2H3v-2m0 5h18v2H3v-2z"/></svg></button>' : ""}<div class="bt">Rotation · Réglages<small>${nr} règles · calendriers, seuils et prénoms</small></div></div>
    <div class="tabs">${tabs.map(([k, l]) => `<span class="tab ${this._tab === k ? "on" : ""}" data-tab="${k}">${l}</span>`).join("")}</div>
    <div class="help">${AIDE[this._tab]}</div>${this._msg ? `<div class="msg">${esc(this._msg)}</div>` : ""}${body}</div>
    ${this._tab === "regles" && c ? `<div class="fab" data-add>+</div>` : ""}${this._edit ? this._sheet() : ""}${this._tab === "recopie" && this._rc && this._rc.pick ? this._rcPick() : ""}${this._backup ? this._backupSheet() : ""}${this._restore ? this._restoreSheet() : ""}`;
    this._bind();
  }

  _ruleRow(code, r, nested) {
    return `
      <div class="r ${nested ? "al" : ""}" data-code="${esc(code)}">${nested ? '<span class="sub">↳</span>' : ""}<i class="dot" style="${r.couleur ? "background:" + esc(r.couleur) : ""}"></i>
      <b>${esc(r.libelle || code)}<small>${esc((MODES.find((m) => m[0] === r.mode) || [])[1] || r.mode)}${r.mode === "forfait" ? " · " + r.heures + " h" : ""}${r.role ? " · " + esc((ROLES.find((x) => x[0] === r.role) || [])[1]) : ""}${r.calendrier ? " · écrit dans " + esc(this._calName(r.calendrier)) : ""}</small></b>
      ${r.meme_que ? `<span class="pill lnk" data-goto="${esc(r.meme_que)}">= ${esc(r.meme_que)}</span>` : ""}${r.masque ? '<span class="pill">masqué</span>' : ""}${r.prenom ? '<span class="pill o">prénom</span>' : ""}${r.cumulable ? '<span class="pill">cumulable</span>' : ""}${r.journee ? '<span class="pill">journée</span>' : r.debut && r.fin ? `<span class="pill">${esc(r.debut)}–${esc(r.fin)}</span>` : ""}</div>`;
  }

  _rules() {
    const rules = this._cfg.regles, groups = {}, enfants = {}, alias = new Set();
    // un code « identique à » un autre s'affiche juste sous celui-ci (sauf référence introuvable ou circulaire)
    Object.entries(rules).forEach(([code, r]) => {
      const ref = r.meme_que;
      if (!ref || ref === code || !rules[ref]) return;
      let x = ref, n = 0;
      while (x && rules[x] && rules[x].meme_que && n++ < 20) { x = rules[x].meme_que; if (x === code) break; }
      if (x === code) return;
      alias.add(code); (enfants[ref] = enfants[ref] || []).push(code);
    });
    Object.entries(rules).forEach(([code, r]) => { if (!alias.has(code)) (groups[r.groupe || r.famille || "Autres"] = groups[r.groupe || r.famille || "Autres"] || []).push([code, r]); });
    const tree = (code, r, seen) => this._ruleRow(code, r, seen.size > 0) + (enfants[code] || []).filter((c) => !seen.has(c)).sort().map((c) => tree(c, rules[c], new Set([...seen, code, c]))).join("");
    return Object.keys(groups).sort().map((g) => `<div class="grp">${esc(g)}</div>` + groups[g].sort((a, b) => a[0].localeCompare(b[0])).map(([code, r]) => tree(code, r, new Set())).join("")).join("") || '<p class="sub">Aucune règle.</p>';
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
      <label>Identique à un autre code</label><select id="f-meme"><option value="">— Non —</option>${Object.keys(this._cfg.regles).filter((k) => k !== code).sort().map((k) => `<option ${k === r.meme_que ? "selected" : ""}>${esc(k)}</option>`).join("")}</select>${hint("meme")}
      ${sw("f-journee", "Toute la journée (sans heures)", r.journee, "journee")}
      ${sw("f-prime", "Compte pour les primes", r.prime, "prime")}${sw("f-prenom", "Prénom de la collègue obligatoire", r.prenom, "prenom")}${sw("f-cumulable", "Cumulable avec un autre code le même jour", r.cumulable, "cumulable")}${sw("f-masque", "Masquer de la saisie rapide", r.masque, "masque")}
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


  // ------------------------------------------------------------ onglet Recopie
  _rcs() {
    if (!this._rc) this._rc = { step: 1, src: "", dst: "", periode: "annee", d1: "", d2: "", quoi: "tout", codes: [], mode: "copier", ctrl: [], details: true, journee: true, rapport: null, busy: "", err: "", forces: new Set(), confirm: false, fait: null, liste: false };
    return this._rc;
  }
  _rcDates(r) {
    const iso = (d) => d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0");
    const t = new Date(), y = t.getFullYear();
    if (r.periode === "annee") return [`${y}-01-01`, `${y}-12-31`];
    if (r.periode === "12m") { const a = new Date(t); a.setDate(a.getDate() - 365); return [iso(a), iso(t)]; }
    if (r.periode === "passee") return [`${y - 1}-01-01`, `${y - 1}-12-31`];
    if (r.periode === "tout") return ["2015-01-01", `${y + 1}-12-31`];
    return [r.d1, r.d2];
  }
  _rc_view() {
    if (!this._cfg) return "";
    const r = this._rcs(), st = (n) => (r.step > n ? "ok" : r.step === n ? "on" : "");
    const stepper = `<div class="stp"><i class="${st(1)}">${r.step > 1 ? "✓" : 1}</i>Calendriers<s></s><i class="${st(2)}">${r.step > 2 ? "✓" : 2}</i>Période<s></s><i class="${st(3)}">3</i>Rapport</div>`;
    return stepper + (r.step === 1 ? this._rc1(r) : r.step === 2 ? this._rc2(r) : this._rc3(r));
  }
  _rcCals(key) {
    const ecr = (e) => ((this._hass.states[e].attributes.supported_features || 0) & 1) === 1;
    return Object.keys(this._hass.states).filter((e) => e.startsWith("calendar.") && (key === "src" || ecr(e))).sort((a, b) => this._calName(a).localeCompare(this._calName(b)));
  }
  _rcLine(id, key, r) {
    const col = this._cfg.couleurs_cal || {};
    return `<div class="cal ${r[key] === id ? "on" : ""}" data-rc-cal="${key}|${id}"><i class="dot" style="${col[id] ? "background:" + esc(col[id]) : ""}"></i><b>${esc(this._calName(id))}<small>${esc(id)}</small></b><span class="rad"></span></div>`;
  }
  _rcPickList(r) {
    const q = (r.q || "").trim().toLowerCase();
    const l = this._rcCals(r.pick).filter((e) => !q || (this._calName(e) + " " + e).toLowerCase().includes(q));
    return l.map((e) => this._rcLine(e, r.pick, r)).join("") || '<p class="sub">Aucun calendrier ne correspond.</p>';
  }
  _rcPick() {
    const r = this._rc;
    return `<div class="dim" data-rc-closepick></div><div class="sheet"><h3>${r.pick === "src" ? "Copier depuis" : "Vers"}</h3>
      <input id="rc-q" type="search" placeholder="Rechercher un calendrier…" value="${esc(r.q || "")}" autocomplete="off">
      <div id="rc-list" style="margin-top:8px;max-height:52vh;overflow:auto">${this._rcPickList(r)}</div>
      <div class="btn2" data-rc-closepick>Fermer</div></div>`;
  }
  _rc1(r) {
    const col = this._cfg.couleurs_cal || {};
    const row = (key, titre) => { const id = r[key];
      return `<div class="grp" style="text-transform:none">${titre}</div><div class="cal on" data-rc-open="${key}"><i class="dot" style="${id && col[id] ? "background:" + esc(col[id]) : ""}"></i><b>${id ? esc(this._calName(id)) : "Choisir un calendrier…"}<small>${id ? esc(id) : this._rcCals(key).length + " disponibles"}</small></b><span class="sub">▾</span></div>`; };
    const ok = r.src && r.dst && r.src !== r.dst;
    return row("src", "Copier depuis") + row("dst", "Vers (un calendrier qui accepte l'écriture)")
      + `${r.src && r.src === r.dst ? '<div class="warnbox">La source et la cible doivent être différentes.</div>' : ""}
      <div class="btn" data-rc-go="2" style="${ok ? "" : "opacity:.45;pointer-events:none"}">Suivant</div>`;
  }
  _rc2(r) {
    const chip = (k, v, l) => `<span class="chip ${r[k] === v ? "on" : ""}" data-rc-set="${k}|${v}">${l}</span>`;
    const codes = Object.keys(this._cfg.regles).sort(), dates = this._rcDates(r);
    const pick = (attr) => `<select data-rc-addcode="${attr}"><option value="">+ code de mes règles…</option>${codes.filter((c) => !(attr === "quoi" ? r.codes : (r.ctrl[+attr.slice(1)] || {}).codes || []).includes(c)).map((c) => `<option>${esc(c)}</option>`).join("")}</select>`;
    const ctrl = r.ctrl.map((c, i) => `<div class="r" style="cursor:default;display:block"><div class="chips">${c.codes.map((x) => `<span class="chip" data-rc-rmcode="c${i}|${esc(x)}">${esc(x)} ✕</span>`).join("") || '<span class="sub">Choisis au moins un code</span>'}</div>${pick("c" + i)}
      <div class="sw">Un seul par jour<input type="checkbox" data-rc-c="${i}|un" ${c.un_par_jour ? "checked" : ""}></div>
      <div class="row"><div><label>Durée attendue (h)</label><input type="number" step="0.25" min="0" data-rc-c="${i}|duree" value="${esc(c.duree_h)}"></div>
      <div><label>Doit suivre</label><select data-rc-c="${i}|apres"><option value="">—</option><option value="nuit" ${c.apres === "nuit" ? "selected" : ""}>un événement de nuit</option>${codes.map((x) => `<option ${c.apres === x ? "selected" : ""}>${esc(x)}</option>`).join("")}</select></div></div>
      <div class="btn2 red" data-rc-rmctrl="${i}" style="padding:6px">Retirer ce contrôle</div></div>`).join("");
    return `<div class="grp" style="text-transform:none">Période</div><div class="chips">${chip("periode", "annee", "Cette année")}${chip("periode", "12m", "12 derniers mois")}${chip("periode", "passee", "Année passée")}${chip("periode", "tout", "Tout l'historique")}${chip("periode", "dates", "Dates précises…")}</div>
      ${r.periode === "dates" ? `<div class="row"><div><label>Du</label><input type="date" data-rc-d="d1" value="${esc(r.d1)}"></div><div><label>Au</label><input type="date" data-rc-d="d2" value="${esc(r.d2)}"></div></div>` : `<div class="hint">Du ${esc(dates[0])} au ${esc(dates[1])}.</div>`}
      <div class="grp" style="text-transform:none">Quoi copier</div><div class="chips">${chip("quoi", "tout", "Tout")}${chip("quoi", "inclus", "Seulement ces codes")}${chip("quoi", "exclus", "Tout sauf ces codes")}</div>
      ${r.quoi !== "tout" ? `<div class="chips">${r.codes.map((x) => `<span class="chip" data-rc-rmcode="quoi|${esc(x)}">${esc(x)} ✕</span>`).join("")}</div>${pick("quoi")}` : ""}
      <div class="grp" style="text-transform:none">Que faire des événements copiés ?</div><div class="chips">${chip("mode", "copier", "Copier")}${chip("mode", "deplacer", "Déplacer (les retirer de la source)")}</div>
      <div class="grp" style="text-transform:none">Options avancées <span class="pill">facultatif</span></div>
      <div class="sub">Contrôles : un événement qui ne passe pas son contrôle est mis de côté, à vérifier.</div>${ctrl}<div class="btn2" data-rc-addctrl>+ Ajouter un contrôle</div>
      <div class="sw">Garder description et lieu<input type="checkbox" data-rc-b="details" ${r.details ? "checked" : ""}></div>
      <div class="sw">Inclure les journées entières<input type="checkbox" data-rc-b="journee" ${r.journee ? "checked" : ""}></div>
      ${r.err ? `<div class="warnbox">${esc(r.err)}</div>` : ""}
      <div class="btn" data-rc-calc style="${r.busy || (r.quoi !== "tout" && !r.codes.length) || !dates[0] || !dates[1] ? "opacity:.45;pointer-events:none" : ""}">${r.busy ? esc(r.busy) : "Calculer le rapport"}</div><div class="btn2" data-rc-go="1">Retour</div>`;
  }
  _rc3(r) {
    const p = r.rapport;
    if (!p) return `<div class="sub">Pas de rapport.</div><div class="btn2" data-rc-go="2">Retour</div>`;
    const dep = r.mode === "deplacer", n = p.a_creer + r.forces.size, mois = Object.entries(p.par_mois || {}).sort();
    const max = Math.max(1, ...mois.map((m) => m[1]));
    return `<div class="r" style="cursor:default;display:block"><b>${esc(this._calName(r.src))} → ${esc(this._calName(r.dst))}</b><small>${dep ? "Déplacement" : "Copie"} · ${esc(p.debut)} → ${esc(p.fin)}${r.fait ? "" : " · rien n'est écrit"}</small></div>
      <div class="kpi"><div><b>${p.deja_present}</b>déjà présents</div><div><b>${p.a_creer}</b>à créer</div><div><b style="color:#e08a00">${p.suspects.length}</b>à vérifier</div></div>
      ${mois.length ? `<div class="sub">À créer par mois</div><div style="display:flex;gap:3px;align-items:flex-end;height:54px;margin:4px 0">${mois.map(([m, v]) => `<div style="flex:1;text-align:center;font-size:9px"><div style="height:${Math.max(3, Math.round((v / max) * 38))}px;background:var(--primary-color);border-radius:3px"></div>${m.slice(5)}</div>`).join("")}</div>` : ""}
      ${p.a_creer === 0 ? '<div class="okbox">✓ Tout est déjà dans la cible. Rien à copier.</div>' : ""}
      ${p.exclus ? `<div class="sub">${p.exclus} ignoré(s) par ton choix de codes ou de types.</div>` : ""}
      ${p.suspects.length ? `<div class="warnbox"><b>${p.suspects.length} mis de côté</b> : ils ne passent pas tes contrôles. <u data-rc-liste style="cursor:pointer">${r.liste ? "Masquer la liste" : "Voir la liste"}</u></div>
        ${r.liste ? p.suspects.map((e) => { const k = e.jour + "|" + e.cle; return `<label class="susp"><input type="checkbox" data-rc-f="${esc(k)}" ${r.forces.has(k) ? "checked" : ""}><span>${esc(e.jour)} · ${esc(e.titre)}<small>${esc(e.raison)}</small></span></label>`; }).join("") + `<div class="btn2" data-rc-forceoff>Tout ignorer (tout décocher)</div>` : ""}` : ""}
      ${r.err ? `<div class="warnbox">${esc(r.err)}</div>` : ""}
      ${r.fait ? `<div class="okbox">✓ ${r.fait}</div>` : (r.confirm
        ? `<div class="warnbox">${dep ? `Les événements copiés seront <b>retirés de « ${esc(this._calName(r.src))} »</b>. ` : ""}Écrire ${n} événement(s) dans « ${esc(this._calName(r.dst))} » ?</div><div class="btn red" data-rc-write>${r.busy ? esc(r.busy) : "Oui, écrire"}</div><div class="btn2" data-rc-noconfirm>Annuler</div>`
        : `<div class="btn" data-rc-confirm style="${n || (dep && p.a_supprimer) ? "" : "opacity:.45;pointer-events:none"}">${dep ? "Déplacer" : "Recopier"} (${p.a_creer}${r.forces.size ? " + " + r.forces.size + " cochés" : ""})</div>`)}
      <div class="btn2" data-rc-go="2">Changer les options</div>`;
  }
  _rcOptions(r, forcer) {
    const o = { mode: r.mode, garder_details: r.details, inclure_journee: r.journee };
    if (r.quoi === "inclus") o.codes_inclus = r.codes;
    if (r.quoi === "exclus") o.codes_exclus = r.codes;
    const ctrl = r.ctrl.filter((c) => c.codes.length).map((c) => ({ codes: c.codes, un_par_jour: !!c.un_par_jour, ...(Number(c.duree_h) > 0 ? { duree_h: Number(c.duree_h) } : {}), ...(c.apres ? { apres: c.apres } : {}) }));
    if (ctrl.length) o.controles = ctrl;
    if (forcer && forcer.length) o.forcer = forcer;
    return o;
  }
  async _rcRun(ecrire) {
    const r = this._rcs(), [d1, d2] = this._rcDates(r);
    if (d2 < d1) { r.err = "La date de fin est avant la date de début."; this._render(); return; }
    // le service travaille par tranches d'un an (réponses et délais raisonnables)
    const wins = [];
    for (let a = new Date(d1 + "T12:00:00"), end = new Date(d2 + "T12:00:00"); a <= end;) {
      const b = new Date(a); b.setDate(b.getDate() + 364); const e = b > end ? end : b;
      const f = (x) => x.getFullYear() + "-" + String(x.getMonth() + 1).padStart(2, "0") + "-" + String(x.getDate()).padStart(2, "0");
      wins.push([f(a), f(e)]); a = new Date(e); a.setDate(a.getDate() + 1);
    }
    const forcer = ecrire ? [...r.forces] : [];
    const tot = { debut: d1, fin: d2, deja_present: 0, a_creer: 0, crees: 0, exclus: 0, a_supprimer: 0, supprimes: 0, par_mois: {}, suspects: [] };
    r.err = "";
    try {
      for (let i = 0; i < wins.length; i++) {
        r.busy = (ecrire ? "Écriture " : "Calcul ") + (i + 1) + "/" + wins.length + "…"; this._render();
        const x = await this._hass.callWS({ type: "rotation/recopie", source: r.src, cible: r.dst, debut: wins[i][0], fin: wins[i][1], ecrire, options: this._rcOptions(r, forcer) });
        ["deja_present", "a_creer", "crees", "exclus", "a_supprimer", "supprimes"].forEach((k) => (tot[k] += x[k] || 0));
        Object.entries(x.a_creer_par_mois || {}).forEach(([m, v]) => (tot.par_mois[m] = (tot.par_mois[m] || 0) + v));
        (x.suspects || []).forEach((e) => tot.suspects.push({ ...e, cle: String(e.titre || "").replace(/[\[\](){}]/g, "").trim().toLowerCase() }));
      }
    } catch (e) { r.busy = ""; r.err = "Erreur : " + (e.message || e) + (ecrire ? " Relance le rapport pour voir ce qui a été écrit." : ""); this._render(); return; }
    r.busy = "";
    if (ecrire) {
      r.fait = `${tot.crees} événement(s) écrit(s)${r.mode === "deplacer" ? `, ${tot.supprimes} retiré(s) de la source` : ""}. Relance « Calculer le rapport » pour vérifier : il doit afficher 0 à créer.`;
      r.confirm = false;
    } else { r.rapport = tot; r.forces = new Set(); r.fait = null; r.confirm = false; r.liste = false; r.step = 3; }
    this._render();
  }
  _rcBind($, on) {
    const r = this._rcs(), rr = () => { r.err = ""; this._render(); };
    on("[data-rc-cal]", (e) => { const [k, id] = e.dataset.rcCal.split("|"); r[k] = id; r.pick = ""; r.q = ""; rr(); });
    on("[data-rc-open]", (e) => { r.pick = e.dataset.rcOpen; r.q = ""; rr(); });
    on("[data-rc-closepick]", () => { r.pick = ""; r.q = ""; rr(); });
    $("#rc-q").forEach((i) => { i.addEventListener("input", () => { r.q = i.value; const l = this.shadowRoot.getElementById("rc-list"); l.innerHTML = this._rcPickList(r); l.querySelectorAll("[data-rc-cal]").forEach((x) => x.addEventListener("click", () => { const [k, id] = x.dataset.rcCal.split("|"); r[k] = id; r.pick = ""; r.q = ""; rr(); })); }); });
    on("[data-rc-go]", (e) => { r.step = Number(e.dataset.rcGo); r.fait = null; rr(); });
    on("[data-rc-set]", (e) => { const [k, v] = e.dataset.rcSet.split("|"); r[k] = v; if (k === "periode" && v === "dates" && !r.d1) { const t = new Date().getFullYear(); r.d1 = t + "-01-01"; r.d2 = t + "-12-31"; } rr(); });
    $("[data-rc-d]").forEach((i) => i.addEventListener("change", () => { r[i.dataset.rcD] = i.value; this._render(); }));
    $("[data-rc-addcode]").forEach((s) => s.addEventListener("change", () => { if (!s.value) return; const k = s.dataset.rcAddcode; (k === "quoi" ? r.codes : r.ctrl[+k.slice(1)].codes).push(s.value); rr(); }));
    on("[data-rc-rmcode]", (e) => { const [k, c] = e.dataset.rcRmcode.split("|"); const a = k === "quoi" ? r.codes : r.ctrl[+k.slice(1)].codes; a.splice(a.indexOf(c), 1); rr(); });
    on("[data-rc-addctrl]", () => { r.ctrl.push({ codes: [], un_par_jour: false, duree_h: "", apres: "" }); rr(); });
    on("[data-rc-rmctrl]", (e) => { r.ctrl.splice(+e.dataset.rcRmctrl, 1); rr(); });
    $("[data-rc-c]").forEach((i) => i.addEventListener("change", () => { const [n, k] = i.dataset.rcC.split("|"), c = r.ctrl[+n]; if (k === "un") c.un_par_jour = i.checked; else if (k === "duree") c.duree_h = i.value; else c.apres = i.value; }));
    $("[data-rc-b]").forEach((i) => i.addEventListener("change", () => { r[i.dataset.rcB] = i.checked; }));
    on("[data-rc-calc]", () => this._rcRun(false));
    on("[data-rc-liste]", () => { r.liste = !r.liste; rr(); });
    $("[data-rc-f]").forEach((i) => i.addEventListener("change", () => { i.checked ? r.forces.add(i.dataset.rcF) : r.forces.delete(i.dataset.rcF); this._render(); }));
    on("[data-rc-forceoff]", () => { r.forces = new Set(); rr(); });
    on("[data-rc-confirm]", () => { r.confirm = true; rr(); });
    on("[data-rc-noconfirm]", () => { r.confirm = false; rr(); });
    on("[data-rc-write]", () => { if (!r.busy) this._rcRun(true); });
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
    this._rcBind($, on);
    on("[data-menu]", () => this.dispatchEvent(new CustomEvent("hass-toggle-menu", { bubbles: true, composed: true })));
    on("[data-tab]", (e) => { this._tab = e.dataset.tab; this._msg = ""; this._render(); });
    // un tap sur la pastille « = CODE » ouvre la règle de référence, ailleurs sur la ligne la règle elle-même
    $("[data-code]").forEach((el) => el.addEventListener("click", (ev) => {
      const g = ev.target.closest("[data-goto]"), code = g && this._cfg.regles[g.dataset.goto] ? g.dataset.goto : el.dataset.code;
      this._confirmDel = false; this._edit = { code, rule: { ...this._cfg.regles[code] }, isNew: false }; this._render();
    }));
    on("[data-add]", () => { this._edit = { code: "", rule: { mode: "duree", heures: 0, prime: true, famille: "garde", couleur: "", role: "", groupe: "", libelle: "", prenom: false, cumulable: false, calendrier: "", journee: false, debut: "", fin: "", meme_que: "", masque: false }, isNew: true }; this._render(); });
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
      journee: g("f-journee").checked, debut: g("f-debut").value, fin: g("f-fin").value, meme_que: g("f-meme").value, masque: g("f-masque").checked };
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
