# Les vérifications

L'assembleur calcule les vérifications ci-dessous à chaque génération. Celles qu'il ne sait pas
calculer, tu les examines toi-même et tu les ajoutes dans `verifications_declarees`, avec leur
source. Niveaux : `ok`, `warn` (à surveiller), `fail` (bloquant).

## Calculées

### Électrique

Elles s'activent dès qu'un port a le rôle `alim` ou `masse`. Les réseaux se forment à partir des
liens et des `liaisons_internes`.

| Vérification | Bloque quand | Cause habituelle |
|---|---|---|
| Court-circuit | deux sources de tensions différentes, ou une source et une masse, se retrouvent sur un même réseau | un fil de masse tiré sur un rail ; une `liaison_interne` en trop |
| Sources en parallèle | deux sources de même tension sur un réseau (`warn`) | deux régulateurs sur un même rail : souvent voulu, parfois non |
| Surtension | un port à `tension_max` est sur un réseau dont la source dépasse ce maximum | module 3,3 V branché sur le 5 V |
| Masse commune | les ports `masse` reliés forment plusieurs réseaux | masse du ruban de LED non ramenée à celle de la carte |
| Port interdit | un port marqué `interdit` est relié | broche de démarrage, broche déjà prise par la radio |
| Port requis | un port `requis` n'est relié à rien | antenne non raccordée |
| Non alimenté | un port `alim` consommateur n'est relié à aucune source (`warn`) | |

Pour qu'elles marchent : donne `tension` aux **sources** (sortie de régulateur, batterie, broche
3V3 de la carte), `tension_max` aux **entrées** sensibles (logique 3,3 V : `tension_max` 3,6),
et déclare les rails internes dans `liaisons_internes`.

### Mécanique

Elles s'activent quand `unite` = `mm`. Chaque forme est prise par sa boîte englobante à l'état
assemblé, réduite de `regles.tolerance`.

| Vérification | Bloque quand | Que faire |
|---|---|---|
| Hors du contenant | une forme dépasse le volume intérieur de son `dans` | vraie trouvaille si les dimensions sont justes ; sinon corriger la position. Une sortie voulue (connecteur, antenne) se déclare avec `traverse` et devient un point à surveiller |
| Collision | deux formes de pièces différentes se recouvrent | souvent un vrai problème de place ; `regles.ignorer_collisions` seulement pour deux pièces réellement collées l'une à l'autre |
| Zone interdite | une forme entre dans une `regles.zones_interdites` | colonnes de vis, passage d'un câble, zone de montage d'un bouton |

Ce que ces contrôles ne voient pas :

- **Une pièce sans `dans`, ou marquée `habillage`**, n'est pas contrôlée en contenance, seulement
  en collision. C'est le cas d'une pièce fixée sous le couvercle qui dépasse du volume
  intérieur : omets `dans` et déclare toi-même qu'elle loge (`verifications_declarees`).
- **Les parois d'une coque ne sont pas des obstacles** : seul le contrôle de contenance les voit.
  Une pièce qui traverse une paroi sans `dans` passe donc inaperçue.
- **Une traversée déclarée (`traverse`) reste « à surveiller »** : un boîtier muni d'une antenne
  ou d'un connecteur extérieur ne descend jamais à zéro point à surveiller, et c'est voulu.

### Architecture

Elles portent sur les liens de rôle `flux`, avec `de` = celui qui initie la connexion.

| Vérification | Niveau | Sens |
|---|---|---|
| Dépendance remontante | bloquant | une couche basse appelle une couche haute : couplage à l'envers |
| Saut de couche | à surveiller, si `couches_strictes` | un client parle directement aux données |
| Cycle | bloquant | A dépend de B qui dépend de A : on ne peut ni déployer ni tomber en panne proprement |
| Point de défaillance unique | à surveiller | au moins deux pièces en dépendent et `repliques` < 2 |
| Frontière de confiance | bloquant si `chiffre` ou `auth` vaut `false`, à surveiller si inconnu | un lien relie deux zones de `confiance` différente. Une zone est une vraie frontière réseau (Internet, DMZ, réseau privé, autre hébergeur) : ne découpe pas une même machine ou un même réseau Docker en zones de confiance différentes, sinon un reverse proxy qui parle en HTTP à son service local passe pour une faille |
| Base partagée | à surveiller | plusieurs pièces écrivent dans la même base : couplage par les données. Marque `acces: "lecture"` les liens qui ne font que lire (tableau de bord, rapport) |
| Pièce orpheline | à surveiller | une pièce sans aucun lien : oubli ou reste |

### À trancher, déclarées

- Chaque entrée de `decisions`, et chaque pièce de statut `decision`, donne un point à surveiller.
- Les pièces et les liens en `hypothese` sont comptés et nommés.
- Les `verifications_declarees` sont recopiées avec la mention « déclarée » et leur source.

## À examiner toi-même, puis déclarer

Ne déclare que ce que tu as réellement examiné. La `source` dit comment : calcul sur les
positions du modèle, fiche technique, lecture du code, mesure de l'utilisateur.

**Physique**
- **Connecteurs et câbles** : la hauteur d'un connecteur enfiché tient-elle sous le couvercle ?
  Un Dupont dépasse d'environ 12 mm au-dessus de la broche.
- **Accès** : bouton, interrupteur, port USB et vis restent-ils atteignables une fois tout
  monté ? Peut-on assembler dans cet ordre ?
- **Antennes** : sont-elles à l'écart du métal et des batteries ? L'antenne NFC est-elle sous
  la fenêtre prévue ?
- **Chaleur** : régulateur ou élévateur collé à la batterie ? Boîtier fermé ?
- **Fixation** : chaque pièce est-elle tenue (entretoises, colle, rail) ou flotte-t-elle ?

**Électrique**
- **Courant** : le courant total tient-il dans ce que fournissent le régulateur et la batterie ?
  Un ruban WS2812B tire jusqu'à 60 mA par LED.
- **Niveaux logiques** : un signal 3,3 V attaque-t-il une entrée 5 V qui attend plus de 3,5 V ?
  Il faut alors un adaptateur de niveau.
- **Bus** :
  - I2C : tirages (pull-up) présents, adresses distinctes ;
  - SPI : une ligne CS par périphérique ; éviter de partager le bus d'une radio.
- **Protection** : condensateur de découplage sur le ruban, résistance en série sur la ligne
  de données, sens de branchement de la batterie.

**Logiciel**
- **Secrets** : où vivent-ils, et qui les lit ?
- **Sauvegardes** : de quelles bases, et une restauration a-t-elle déjà été testée ?
- **Observabilité** : journaux, métriques, alertes sur les dépendances externes.
- **Résilience** :
  - délais d'attente et nouvelles tentatives sur les appels externes ;
  - consommateurs idempotents sur les files ;
  - quotas des tiers.
- **Surface exposée** : liste des points d'entrée publics, chacun authentifié et limité en débit.
