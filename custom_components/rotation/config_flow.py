"""Réglages : calendriers, réglages chiffrés et règles de comptage par code."""
from __future__ import annotations

from dataclasses import asdict

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.helpers import selector

from . import engine
from .const import CONF_ANNEXE, CONF_FERIES, CONF_GARDES, CONF_REUNIONS, DOMAIN


def _cal_schema(d: dict) -> vol.Schema:
    sel = selector.EntitySelector(selector.EntitySelectorConfig(domain="calendar", multiple=True))
    return vol.Schema({
        vol.Required(CONF_GARDES, default=d.get(CONF_GARDES, [])): sel,
        vol.Optional(CONF_REUNIONS, default=d.get(CONF_REUNIONS, [])): sel,
        vol.Optional(CONF_ANNEXE, default=d.get(CONF_ANNEXE, [])): sel,
        vol.Optional(CONF_FERIES, default=d.get(CONF_FERIES, [])): sel,
    })


def _num(minv: float, maxv: float, step: float = 0.25, unit: str = "h") -> selector.NumberSelector:
    return selector.NumberSelector(selector.NumberSelectorConfig(
        min=minv, max=maxv, step=step, unit_of_measurement=unit, mode=selector.NumberSelectorMode.BOX))


def _rules_of(conf: dict) -> dict[str, dict]:
    """Règles en cours (celles enregistrées, sinon les règles par défaut)."""
    saved = conf.get("regles")
    if saved is not None:
        return {k: dict(v) for k, v in saved.items()}
    return {k: asdict(v) for k, v in engine.DEFAULT_RULES.items()}


def _rule_schema(d: dict, with_code: bool = False) -> vol.Schema:
    fields: dict = {}
    if with_code:
        fields[vol.Required("code")] = selector.TextSelector()
    fields[vol.Required("mode", default=d.get("mode", "duree"))] = selector.SelectSelector(
        selector.SelectSelectorConfig(options=list(engine.MODES), translation_key="mode",
                                      mode=selector.SelectSelectorMode.LIST))
    fields[vol.Required("heures", default=d.get("heures", 0))] = _num(0, 24)
    fields[vol.Required("prime", default=d.get("prime", True))] = selector.BooleanSelector()
    fields[vol.Required("famille", default=d.get("famille", "garde"))] = selector.SelectSelector(
        selector.SelectSelectorConfig(options=list(engine.FAMILLES), translation_key="famille",
                                      mode=selector.SelectSelectorMode.LIST))
    fields[vol.Optional("couleur", description={"suggested_value": d.get("couleur", "")})] = str
    fields[vol.Required("role", default=d.get("role") or "aucun")] = selector.SelectSelector(
        selector.SelectSelectorConfig(options=["aucun", "court", "conge", "arret", "accole"], translation_key="role",
                                      mode=selector.SelectSelectorMode.LIST))
    fields[vol.Optional("groupe", description={"suggested_value": d.get("groupe", "")})] = str
    fields[vol.Optional("libelle", description={"suggested_value": d.get("libelle", "")})] = str
    fields[vol.Required("prenom", default=bool(d.get("prenom", False)))] = selector.BooleanSelector()
    fields[vol.Required("cumulable", default=bool(d.get("cumulable", False)))] = selector.BooleanSelector()
    fields[vol.Optional("calendrier", description={"suggested_value": d.get("calendrier", "")})] = selector.EntitySelector(
        selector.EntitySelectorConfig(domain="calendar"))
    fields[vol.Required("journee", default=bool(d.get("journee", False)))] = selector.BooleanSelector()
    fields[vol.Optional("debut", description={"suggested_value": d.get("debut", "")})] = str
    fields[vol.Optional("fin", description={"suggested_value": d.get("fin", "")})] = str
    fields[vol.Required("masque", default=bool(d.get("masque", False)))] = selector.BooleanSelector()
    fields[vol.Optional("meme_que", description={"suggested_value": d.get("meme_que", "")})] = str
    return vol.Schema(fields)


def _clean_rule(u: dict) -> dict:
    return {"mode": u["mode"], "heures": float(u["heures"]), "prime": bool(u["prime"]), "famille": u["famille"],
            "couleur": str(u.get("couleur") or "").strip(),
            "role": "" if u.get("role") in (None, "aucun") else u["role"],
            "groupe": str(u.get("groupe") or "").strip(), "libelle": str(u.get("libelle") or "").strip(),
            "prenom": bool(u.get("prenom")), "cumulable": bool(u.get("cumulable")),
            "calendrier": str(u.get("calendrier") or "").strip(),
            "journee": bool(u.get("journee")), "debut": str(u.get("debut") or "").strip(), "fin": str(u.get("fin") or "").strip(),
            "masque": bool(u.get("masque")), "meme_que": str(u.get("meme_que") or "").strip()}


class RotationFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        if user_input is not None:
            return self.async_create_entry(title="Rotation", data=user_input)
        return self.async_show_form(step_id="user", data_schema=_cal_schema({}))

    @staticmethod
    def async_get_options_flow(entry):
        return RotationOptions()


class RotationOptions(config_entries.OptionsFlow):
    """Une action par ouverture de « Configurer » : on choisit dans le menu, on valide, c'est enregistré."""

    def _conf(self) -> dict:
        return {**self.config_entry.data, **self.config_entry.options}

    def _save(self, **changes):
        return self.async_create_entry(data={**self.config_entry.options, **changes})

    async def async_step_init(self, user_input=None):
        return self.async_show_menu(step_id="init", menu_options=[
            "calendriers", "reglages", "regle_ajouter", "regle_modifier", "regle_supprimer"])

    async def async_step_calendriers(self, user_input=None):
        if user_input is not None:
            return self._save(**user_input)
        return self.async_show_form(step_id="calendriers", data_schema=_cal_schema(self._conf()))

    async def async_step_reglages(self, user_input=None):
        cur = self._conf().get("reglages") or {}
        base = engine.Settings()
        if user_input is not None:
            return self._save(reglages=user_input)
        schema = vol.Schema({
            vol.Required("ferie_h", default=cur.get("ferie_h", base.ferie_h)): _num(0, 24),
            vol.Required("ferie_weekend", default=cur.get("ferie_weekend", base.ferie_weekend)): selector.BooleanSelector(),
            vol.Required("theo_h", default=cur.get("theo_h", base.theo_h)): _num(0, 24),
            vol.Required("roll_max_h", default=cur.get("roll_max_h", base.roll_max_h)): _num(1, 168, 1),
            vol.Required("week_max_h", default=cur.get("week_max_h", base.week_max_h)): _num(1, 168),
            vol.Required("max_h", default=cur.get("max_h", base.max_h)): _num(1, 48),
            vol.Required("night_from", default=cur.get("night_from", base.night_from)): _num(0, 23, 1, "h"),
            vol.Required("night_to", default=cur.get("night_to", base.night_to)): _num(0, 23, 1, "h"),
        })
        return self.async_show_form(step_id="reglages", data_schema=schema)

    async def async_step_regle_ajouter(self, user_input=None):
        errors = {}
        if user_input is not None:
            code = user_input["code"].strip()
            if not code:
                errors["code"] = "code_vide"
            else:
                rules = _rules_of(self._conf())
                rules[engine.canon(code) if not code.endswith("*") else code] = _clean_rule(user_input)
                return self._save(regles=rules)
        return self.async_show_form(step_id="regle_ajouter", data_schema=_rule_schema({}, with_code=True),
                                    errors=errors)

    def _code_choice(self, step_id: str):
        rules = _rules_of(self._conf())
        schema = vol.Schema({vol.Required("code"): selector.SelectSelector(
            selector.SelectSelectorConfig(options=sorted(rules), mode=selector.SelectSelectorMode.DROPDOWN))})
        return self.async_show_form(step_id=step_id, data_schema=schema)

    async def async_step_regle_modifier(self, user_input=None):
        if user_input is not None:
            self._code = user_input["code"]
            return await self.async_step_regle_modifier_form()
        return self._code_choice("regle_modifier")

    async def async_step_regle_modifier_form(self, user_input=None):
        rules = _rules_of(self._conf())
        if user_input is not None:
            rules[self._code] = _clean_rule(user_input)
            return self._save(regles=rules)
        return self.async_show_form(step_id="regle_modifier_form", data_schema=_rule_schema(rules.get(self._code, {})),
                                    description_placeholders={"code": self._code})

    async def async_step_regle_supprimer(self, user_input=None):
        if user_input is not None:
            rules = _rules_of(self._conf())
            rules.pop(user_input["code"], None)
            return self._save(regles=rules)
        return self._code_choice("regle_supprimer")
