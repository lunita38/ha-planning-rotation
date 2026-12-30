# Rotation

Intégration Home Assistant qui calcule les heures d'un planning de gardes à partir de tes calendriers : heures sur 7 jours glissants, primes de nuit et de week-end, forfaits, congés, arrêts, totaux du mois et de l'année. Rien n'est écrit en dur : tous les codes de ton calendrier se déclarent dans « Configurer ».

## Entités
- **Heures sur 7 jours glissants** (`sensor`) : total des 7 derniers jours, avec le pic des 14 prochains jours.
- **Alerte heures sur 7 jours** (`binary_sensor`) : actif si une fenêtre de 7 jours des 14 prochains jours dépasse le seuil (60 h par défaut).
- **Prochaine garde** (`sensor`, horodatage).
- **Capteurs du mois en cours** : heures, primes (nuit, week-end), heures annexes, heures théoriques, écart, jours travaillés selon les règles, week-ends complets et incomplets (la liste des jours est en attribut).

## Commandes WebSocket (pour les cartes du tableau)
- `rotation/month` (`month: AAAA-MM`) : détail du mois, jour par jour, avec totaux et types.
- `rotation/year` (`year: AAAA`) : totaux par mois et par type pour l'année.
- `rotation/grid` (`start`, `end`) : événements de la période, pour une grille de semaines.

## Panneau Rotation (menu latéral)
Réservé aux administrateurs. Tous les réglages sur un seul écran, avec une explication sous chaque champ :
- **Règles** : liste par groupe, avec couleur et pastilles ; un tap ouvre la fiche de la règle (feuille du bas), « + » en ajoute une. « Sauvegarder les règles » affiche et télécharge tous les réglages ; « Restaurer une sauvegarde » les recharge après confirmation.
- **Calendriers** : calendriers lus, par rôle (gardes, réunions, annexes, jours fériés). Le premier calendrier de gardes reçoit la saisie par défaut.
- **Seuils** : alerte sur 7 jours, semaine chargée, heures théoriques, plage de nuit.
- **Prénoms** : prénoms proposés en un tap lors de la saisie.
Le panneau lit et écrit les mêmes réglages que « Configurer ».

## Carte de saisie
Ajoute la carte `custom:rotation-saisie-card` à un tableau de bord (réinitialiser le cache du frontend après une mise à jour). Option `semaines` (3 à 9, 5 par défaut).
- **Toucher un jour** : feuille du jour avec ses événements (✎ corriger, 🗑 supprimer), le prénom de la personne associée et l'ajout d'un code.
- **Mode rapide** : toucher un code de la barre, puis les jours à remplir. La **gomme** vide un jour. Un second appui sur un jour dans les 2 secondes remplace le code qui vient d'y être posé. Après chaque action, un bouton **Annuler** (12 secondes) rétablit les événements. L'outil **Déplacer** déplace (ou échange) les codes de deux jours. Les **semaines types** enregistrent une semaine et l'appliquent à une autre. « Terminer » quitte le mode.
- **« + »** : autre événement (réunion, annexe…) dans le calendrier choisi.
- Pastille orange **?** : un code qui exige un prénom n'en a pas encore (la saisie reste possible).
- Les jours fériés et vacances sont affichés mais jamais modifiés ; on peut y ajouter des codes.
- Les écritures sont réservées aux administrateurs.

## Saisie dans les calendriers
Les services écrivent dans les calendriers (ils doivent accepter l'écriture, par exemple Google Agenda) :
- `rotation.saisir` (`jour`, `code`, `prenom`, `debut`, `fin`) : ajoute un code sur un jour. Les horaires, s'ils manquent, sont ceux de la règle du code (début et fin, ou toute la journée), sinon déduits de l'historique du calendrier. Un seul code par jour, sauf codes déclarés « cumulables ». Si la règle exige un prénom et qu'il manque, la réponse l'indique (la garde est quand même enregistrée).
- `rotation.vider_jour` (`jour`) : supprime tous les événements du jour dans les calendriers de gardes.
- `rotation.definir_prenom` (`jour`, `prenom`) : ajoute ou remplace le prénom du jour (une journée entière portant ce prénom ; vide = l'enlever).
Chaque règle peut avoir un **calendrier d'écriture** propre ; sinon c'est le premier calendrier de gardes.

## Recopie entre calendriers
- `rotation.recopier_calendrier` (`source`, `cible`, `debut`, `fin`, `ecrire`, `codes_exclus`, `code_apres_nuit`, `duree_h`) : crée dans la cible les événements absents (sans doublon, rejouable). Sans `ecrire`, ne fait qu'un rapport. Appelle-le par périodes d'un an : sur de longues périodes la réponse peut arriver trop tard, mais le travail continue.
- `rotation.deplacer_codes` (`source`, `cible`, `codes`, `debut`, `fin`, `ecrire`) : supprime de la source les événements portant ces codes et les recrée dans la cible s'il n'y a aucun événement ce jour-là.

## Réglages (Configurer)
Un seul choix par ouverture de l'écran.
- **Calendriers** : gardes, réunions, annexes (heures informatives, non payées) et jours fériés.
- **Réglages chiffrés** : heures d'un férié, heures théoriques par jour ouvré, seuil d'alerte sur 7 jours, semaine chargée, durée maximale d'un événement, plage de nuit.
- **Règles par code** : le code est le titre de l'événement. Un code qui finit par `*` vaut pour tous ceux qui commencent ainsi. Pour chaque règle :
  - **Comportement** : heures = durée de l'événement, forfait par jour, aucune heure ou ignoré ;
  - **Heures** (forfait) et **primes** de nuit et de week-end ;
  - **Famille** : garde, repos, autre ou annexe (heures informatives) ;
  - **Couleur** facultative, **nom affiché** et **groupe** de l'année facultatifs ;
  - **Rôle particulier** : forfait à part, congé, arrêt ou repos collé aux congés. Les rôles congé et arrêt dessinent les bandes de la grille et leurs totaux ;
  - **Prénom obligatoire**, **cumulable** avec un autre code le même jour, **calendrier d'écriture**, et **horaires de saisie** (heure de début et de fin, ou « toute la journée »), pour la saisie.

Chaque champ a une explication sous lui dans l'écran.

## Premier réglage
Après l'installation, aucune règle n'existe : ajoute-les une par une avec « Ajouter une règle de code ». Sans règle, les événements d'une heure ou moins sont traités comme de simples notes, et les événements plus longs comptent leur durée.

## État
Calculs vérifiés par comparaison avec une ancienne implémentation en JavaScript, mois et année, sur des jeux de données de test. Panneau, saisie et recopie : testés en conditions réelles pendant la préversion.
