# Changelog

## À venir

- Règles : nouveau réglage « Identique à un autre code » (`meme_que`) : deux codes pour la même chose ne sont comptés qu'une fois le même jour (forfait commun, ou même événement aux mêmes horaires). Disponible dans le panneau et dans « Configurer ». Dans la liste des règles, un code identique s'affiche juste sous son code de référence, avec une pastille « = CODE » qui ouvre la règle de référence.
- Règles : nouveau réglage « Masquer de la saisie rapide » : le code disparaît de la barre de saisie rapide mais reste dans la fenêtre du jour.
- Carte de saisie : ‹ et › avancent d'une semaine, « et » d'une période entière (comme avant).
- Onglet Recopie : le choix du calendrier source et cible se fait dans une fenêtre avec recherche, au lieu d'une longue liste (pratique sur mobile avec beaucoup de calendriers).

## 1.3.5

**Onglet Recopie** dans le panneau de réglages : copier ou déplacer les événements d'un calendrier vers un autre, en trois étapes avec un rapport avant toute écriture.
- Période au choix (cette année, 12 derniers mois, année passée, tout l'historique, dates précises).
- Quoi copier : tout, seulement certains codes, ou tout sauf certains codes.
- Copier ou déplacer (retire de la source ce qui est dans la cible).
- Contrôles facultatifs par code : un seul par jour, durée attendue, doit suivre une nuit ou un autre code. Les événements qui ne passent pas un contrôle sont listés « à vérifier » et peuvent être cochés pour être copiés quand même.
- Options : garder description et lieu, inclure les journées entières.
- Le service `rotation.recopier_calendrier` gagne `codes_inclus`, `mode`, `controles`, `forcer`, `garder_details`, `inclure_journee` ; nouvelle commande WebSocket `rotation/recopie`. L'ancien couple `code_apres_nuit` / `duree_h` continue de fonctionner.

## 1.3.0

Saisie et édition directement dans l'agenda. Cette version regroupe les préversions 1.3.0-beta1 à beta12 (détail ci-dessous).

**Saisie**
- Carte `custom:rotation-saisie-card` : grille de semaines cliquable, mode rapide (choisir un code puis toucher les jours), gomme, déplacement ou échange de jours, semaines types, bouton Annuler, fenêtre du jour (événements, prénom, ajout de code, correction), formulaire d'ajout par catégorie puis calendrier.
- Services `rotation.saisir`, `vider_jour`, `definir_prenom`, `recopier_calendrier`, `deplacer_codes` : un code par jour sauf codes cumulables, horaires déduits du calendrier ou réglés sur la règle, écriture dans le calendrier de l'événement, prénom obligatoire repéré.
- Rendu fidèle à la grille classique : bandeaux (arrêt, congé) avec un libellé par série de codes, notes, étiquettes à la couleur du calendrier, pastille « +N » pour ce qui n'est pas affiché dans la case.

**Panneau de réglages** (menu latéral, administrateurs) : règles, calendriers (avec couleur par calendrier), seuils et prénoms ; nouveaux réglages de règle (prénom obligatoire, cumulable, calendrier d'écriture, horaires de saisie, toute la journée) ; renommage de règle, confirmation de suppression, sauvegarde et restauration.

**Autres** : recopie d'un historique vers un autre calendrier, correctifs de fuseau horaire et de lecture des identifiants d'événements.

Derniers changements :
- Carte de saisie : un événement de plus d'une heure dans un calendrier de réunions n'était plus affiché dans la case (pris pour un code) : il apparaît maintenant en étiquette. Le 1er du mois, le libellé du mois ne déborde plus de la case (l'étoile du férié est retirée ce jour-là).
- Carte de saisie : une pastille « +N » dans l'en-tête de la case signale les événements du jour qui n'y sont pas affichés ; ils sont dans le détail du jour.

## 1.3.0-beta11

- Carte de saisie : outil **Déplacer** (comme la gomme) : touche un jour puis un autre pour y déplacer ses codes et prénom ; si le second est occupé, les deux sont échangés.
- Carte de saisie : **semaines types** (bouton calendrier) : enregistrer une semaine sous un nom (option `modeles`), puis l'appliquer à une autre semaine, qui perd alors ses codes et prénoms. L'annulation reste possible.
- Carte de saisie : bouton « ↶ Annuler » pendant 12 s après chaque saisie, gomme ou correction (il rétablit les événements tels qu'ils étaient).
- Panneau, onglet Règles : « Sauvegarder les règles » affiche (à copier) et télécharge règles, seuils, calendriers et prénoms ; « Restaurer une sauvegarde » les recharge (texte collé, vérifié, puis confirmation avant de tout remplacer).
- Panneau : sur téléphone, un bouton menu dans le bandeau rouvre le menu latéral de Home Assistant.

- Panneau : la suppression d'une règle demande maintenant une confirmation (message puis bouton rouge).

- Panneau : le code d'une règle existante peut être renommé (la règle est déplacée sous son nouveau code, sans doublon possible).

- Règles : trois nouveaux réglages de saisie, **heure de début**, **heure de fin** (avant le début = le lendemain) et **toute la journée**, dans le panneau et dans « Configurer ». Sans réglage, les horaires restent déduits du calendrier.
- Carte de saisie : sur un jour déjà occupé, le message au premier appui propose de toucher à nouveau pour remplacer le code, au lieu de ressembler à un refus.

## 1.3.0-beta10

- Carte de saisie : dans un bandeau (arrêt, congé), un libellé par série de jours au même code ; un nouveau code (y compris [RC], code sans heure comptée) a son propre libellé, le bandeau restant continu.

- Carte de saisie, fenêtre du jour : les pastilles de code (événements du jour, « Ajouter un code », raccourcis) reprennent le style des cases de la grille (pleine, contour pour les repos, pointillé pour les provisoires). Le formulaire d'ajout choisit d'abord la catégorie de calendrier (gardes, réunions, annexe), puis le calendrier de cette catégorie.

- Carte de saisie : un événement avec horaires qui n'est pas un code s'affiche en petite étiquette à la couleur de son calendrier dans la case (la case reste « repos » ou celle du code), et non plus en case pleine.

- Carte de saisie : un titre inconnu en journée entière est une note (petit texte dans la case, sous le code ou sous « repos »), plus une case pleine.

- Saisie rapide : un second appui sur un jour dans les 2 secondes remplace le code qui vient d'y être posé (au lieu de l'ajouter ou de le refuser).

- Carte de saisie : les événements qui ne sont pas des codes (réunions, rendez-vous…) s'affichent avec la couleur de leur calendrier (couleur automatique par calendrier). Panneau, onglet Calendriers : un sélecteur de couleur par calendrier ; cette couleur s'applique aussi aux codes dont la règle n'a pas de couleur.
- Correctif : une règle à joker (ex. `{*`) ne s'applique plus à tous les titres inconnus (jours entiers hachurés à tort).

## 1.3.0-beta9

- **Carte de saisie** : la grille reprend exactement le rendu de la grille du planning (cases de 74 px, code plein ou encadré selon la règle, repères aujourd'hui / férié / week-end, bandes de congé et d'arrêt, prénom sous le code, mention « ? » orange si le prénom manque). Les bandes de congé et d'arrêt suivent les mêmes règles que la grille : repos collés aux congés et week-ends entre deux jours de congé inclus, bande continue sur la semaine.
- Carte de saisie, disposition compacte : 4 semaines par défaut (option `semaines`), raccourcis de saisie sous la grille, pastilles de couleur unie qui passent à la ligne, gomme distincte (bouton rond avec une gomme), le tout visible sans défiler sur un téléphone.

## 1.3.0-beta8

- **Carte de saisie** `custom:rotation-saisie-card` (chargée automatiquement par l'intégration) : grille des semaines cliquable. Un appui sur un jour ouvre une feuille avec ses événements (correction, suppression), le prénom et l'ajout d'un code. Mode rapide : choisir un code puis toucher des jours ; la gomme vide un jour. Bouton « + » pour un autre événement (calendrier au choix). Repère orange « ? » quand un code qui exige un prénom n'en a pas.
- Commandes WebSocket `rotation/saisie_data` (lecture) et `rotation/saisie_action` (écritures, administrateur).
- La gomme efface les codes du jour là où ils sont écrits (calendrier de gardes, réunions, annexe, calendrier d'une règle) et le prénom du premier calendrier de gardes ; les autres événements (anniversaires…) restent. La suppression d'un code affiché efface aussi ses copies identiques dans les autres calendriers. Les jours fériés et vacances restent en lecture seule.
- Correctif : le panneau réessaie la lecture pendant le rechargement de l'intégration qui suit un enregistrement (message « Rotation n'est pas configurée »).

## 1.3.0-beta7

- **Panneau Rotation** dans le menu latéral (administrateurs) : toutes les règles sur un écran (liste par groupe, fiche en feuille du bas avec aide sous chaque champ), calendriers par rôle, seuils et prénoms des collègues. Lit et écrit les mêmes réglages que « Configurer ». Commandes `rotation/config_get` et `rotation/config_set`.

## 1.3.0-beta6

- Règles : trois nouveaux réglages dans « Configurer » : **prénom obligatoire** (saisie), **cumulable** avec un autre code le même jour, et **calendrier d'écriture** du code (vide = calendrier de saisie par défaut).
- Services de saisie : `rotation.saisir` (jour, code, prénom et horaires facultatifs : horaires déduits du calendrier, un code par jour sauf cumulables), `rotation.vider_jour` (gomme) et `rotation.definir_prenom`. Écrit dans le calendrier de la règle ou, à défaut, le premier calendrier de gardes. Carte de saisie à venir.

## 1.3.0-beta5

- Correctif recopie : une nuit qui traverse le changement d'heure (début en heure d'hiver, fin en heure d'été) faisait échouer la création (« same timezone »).

## 1.3.0-beta4

- Correctif `rotation.deplacer_codes` : la suppression ne trouvait pas l'identifiant des événements (le service de lecture de Home Assistant ne le renvoie pas) ; lecture directe par le calendrier.

## 1.3.0-beta3

- Service `rotation.deplacer_codes` : supprime d'un calendrier les événements portant certains codes (ex. ACT-A, ACT-B) et les recrée dans un autre s'il n'y a aucun événement ce jour-là. Rapport par défaut.

## 1.3.0-beta2

- Service de recopie : nouveau champ « codes à ne pas recopier » (ex. ACT-A, ACT-B).

## 1.3.0-beta1

- Service `rotation.recopier_calendrier` : compare un calendrier source (ex. import local) à un calendrier cible (ex. Google) et crée les événements absents. Mode rapport par défaut, rejouable sans doublon, journées entières minuit-minuit reconnues. Option « code valable après une nuit » (ex. SUITE : une fois par jour, durée donnée, sinon listé comme suspect).

## 1.2.1

- Correctif : un même jour de congé écrit de deux façons (par exemple « CA » et « [CA] », dans deux calendriers) n'est plus compté deux fois. Idem pour le forfait « à part » et l'arrêt.

## 1.2

- **Plus aucun code écrit dans l'intégration** : toutes les règles par défaut disparaissent. Chaque règle se déclare dans « Configurer » avec, en plus : un **rôle particulier** (forfait à part, congé, arrêt, repos collé aux congés), un **groupe** de l'année, un **nom affiché** et une **couleur**. Le réglage « code du forfait compté à part » est remplacé par le rôle « à part ». **À refaire après mise à jour** : saisir ses règles.
- README mis à jour.
- Plusieurs codes ne sont plus dans les règles par défaut : à déclarer dans « Configurer ».
- Correctif : le menu « Configurer » s'affichait sans texte (une accolade non échappée dans l'aide « Ajouter une règle » invalidait toutes les traductions).

## 1.1

- Chaque paramètre de « Configurer » a maintenant une explication de ce sur quoi il agit.
- Les « annexes » (heures informatives, non payées) remplacent un nom trop personnel dans le code, les libellés et les commandes. **À refaire après mise à jour** : rouvrir « Configurer » et re-sélectionner les calendriers annexes ; l'ancien capteur du mois devient « Heures annexes du mois » (nouvelle entité).
- Les codes personnels (forfait court, activités annexes, gardes à étiquette propre) ne sont plus écrits dans le code : ils se déclarent dans « Configurer » (règles avec couleur facultative, famille « annexe », réglage « Code du forfait compté à part »). **À refaire après mise à jour** : voir la liste donnée dans la PR.

## 1.0

- Commandes WebSocket `rotation/month`, `rotation/year` et `rotation/grid` : détail du mois, de l'année et événements de la grille pour les cartes du tableau (mêmes résultats que l'ancien JS, vérifiés par comparaison).
- Les événements portent aussi leur lieu.

- Capteurs du mois en cours : heures, primes (nuit, week-end), annexes, heures théoriques, écart, mercredis travaillés, vendredis de nuit, week-ends complets et incomplets (liste des jours en attribut).

## 0.2.1

- Icône et logo (clair et sombre) de l'intégration.

## 0.2.0

- **Règles de comptage réglables** dans Configurer : réglages chiffrés (heures d'un férié, théoriques, seuils 60 h et 37 h 30, événement exclu au-delà de N h, début et fin de nuit) et règles par code (ajouter, modifier, supprimer) : heures sur la durée, forfait par jour, aucune heure ou ignoré ; compte ou non pour les primes ; famille. 
- Totaux de l'année et correctif des jours fériés sur une plage de plusieurs années.
- Le capteur d'alerte s'appelle « Alerte heures sur 7 jours » (le seuil est réglable).
- **Changement de comportement** : un événement de congé ou d'arrêt chronométré (pas en journée entière) compte maintenant son forfait de 7 h 30, au lieu de sa durée.

## 0.1.1

- Calcul des heures du planning (port du JavaScript de la vue gardes) et premiers capteurs : heures sur 7 jours glissants, alerte au-delà de 60 h, prochaine garde.
