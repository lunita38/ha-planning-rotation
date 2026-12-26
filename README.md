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

## Réglages (Configurer)
Un seul choix par ouverture de l'écran.
- **Calendriers** : gardes, réunions, annexes (heures informatives, non payées) et jours fériés.
- **Réglages chiffrés** : heures d'un férié, heures théoriques par jour ouvré, seuil d'alerte sur 7 jours, semaine chargée, durée maximale d'un événement, plage de nuit.
- **Règles par code** : le code est le titre de l'événement. Un code qui finit par `*` vaut pour tous ceux qui commencent ainsi. Pour chaque règle :
  - **Comportement** : heures = durée de l'événement, forfait par jour, aucune heure ou ignoré ;
  - **Heures** (forfait) et **primes** de nuit et de week-end ;
  - **Famille** : garde, repos, autre ou annexe (heures informatives) ;
  - **Couleur** facultative, **nom affiché** et **groupe** de l'année facultatifs ;
  - **Rôle particulier** : forfait à part, congé, arrêt ou repos collé aux congés. Les rôles congé et arrêt dessinent les bandes de la grille et leurs totaux.

Chaque champ a une explication sous lui dans l'écran.

## Premier réglage
Après l'installation, aucune règle n'existe : ajoute-les une par une avec « Ajouter une règle de code ». Sans règle, les événements d'une heure ou moins sont traités comme de simples notes, et les événements plus longs comptent leur durée.

## État
Calculs vérifiés par comparaison avec une ancienne implémentation en JavaScript, mois et année, sur des jeux de données de test. Écran « Configurer » et commandes WebSocket : à confirmer à l'usage dans Home Assistant.
