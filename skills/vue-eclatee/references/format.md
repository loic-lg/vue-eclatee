# Format du modèle — `modele.json`

Un seul fichier JSON décrit tout le système. `scripts/assembler.py` le valide, complète ce qui
manque (positions, vue éclatée, ports), calcule les vérifications et produit un fichier HTML
autonome à partir de `assets/modele.html`.

Sommaire : [Repère](#repère) · [Racine](#racine) · [types_liens](#types_liens) ·
[couches](#couches) · [pieces](#pieces) · [formes](#formes) · [préréglages](#préréglages-forme) ·
[contenant](#contenant) · [ports](#ports) · [liens](#liens) · [compléments](#compléments) ·
[contrat assembleur → moteur](#contrat-assembleur--moteur)

## Repère

- **y vers le haut**, **z vers l'observateur** (l'avant), **x vers la droite**.
- `unite` : `"mm"` pour un objet physique (les vérifications mécaniques s'activent), `"u"` pour une
  architecture (unité arbitraire, pas de mécanique).
- Le `pos` d'une pièce est son **origine**, à l'état assemblé. Les `pos` de ses formes et de ses
  ports sont **relatifs** à cette origine. Une pièce d'une seule forme centrée a donc `pos` = son
  centre.
- Le `pos` d'un contenant `coque` est le **centre de son volume intérieur**.
- **Rotation** : `rot` = `[rx, ry, rz]` en degrés, **multiples de 90** seulement. La pièce
  tourne autour de son origine, d'abord autour de x, puis de y, puis de z, dans le sens direct
  (règle de la main droite : `[0, 90, 0]` envoie l'avant `+z` vers la droite `+x`). Décris les
  formes et les ports comme sur la fiche technique, à plat, et laisse `rot` orienter le tout :
  `[180, 0, 0]` retourne une carte face vers le bas, `[0, 90, 0]` la tourne d'un quart de tour.
  `pos` et `eclate` restent dans le repère du monde. Un contenant ne se tourne pas.

## Racine

| Clé | Type | Requis | Rôle |
|---|---|---|---|
| `titre` | texte | oui | titre de la vue |
| `sous_titre` | texte | non | une phrase sous le titre |
| `domaine` | `"physique"` \| `"logiciel"` \| `"systeme"` | oui | `physique` : objet à assembler ; `logiciel` : architecture informatique ; `systeme` : matériel et logiciel vus de haut |
| `unite` | `"mm"` \| `"u"` | non | défaut `mm` si `physique`, sinon `u` |
| `types_liens` | objet | oui | les familles de liens (réseaux, protocoles) |
| `couches` | liste | non | étages, de haut en bas |
| `pieces` | liste | oui | tout ce qui se dessine |
| `liens` | liste | oui | peut être vide |
| `liaisons_internes` | liste de paires | non | continuités internes à une pièce |
| `decisions` | liste | non | choix encore ouverts |
| `verifications_declarees` | liste | non | constats faits hors calcul |
| `regles` | objet | non | réglages des vérifications |
| `sources` | liste de textes | non | d'où viennent les données (fichiers lus, fiches techniques, mesures) |

## `types_liens`

Objet `id → définition`.

```json
"spi": { "nom": "SPI lecteur", "couleur": "#2f6fd6", "role": "signal" },
"v5":  { "nom": "Rail 5 V", "couleur": "#d93a32", "role": "alim", "tension": 5 },
"https": { "nom": "HTTPS", "couleur": "#2563eb", "role": "flux", "style": "tirets" }
```

| Clé | Défaut | Rôle |
|---|---|---|
| `nom` | l'id | libellé de la légende |
| `couleur` | palette | hexadécimal |
| `role` | `"signal"` | `signal`, `alim`, `masse`, `flux` (appel ou échange logiciel), `meca` (liaison mécanique, câble, tube) |
| `tension` | — | volts, informatif pour un type `alim` (la vérification lit les ports) |
| `sens` | `true` si `role` = `flux`, sinon `false` | dessine une flèche de `de` vers `vers` |
| `style` | `"plein"` | `plein` ou `tirets` |

## `couches`

```json
"couches": [
  { "id": "presentation", "nom": "Présentation" },
  { "id": "services", "nom": "Services" },
  { "id": "donnees", "nom": "Données" }
]
```

Ordre = **de haut en bas**. Pour les liens de rôle `flux` : une pièce peut initier un lien vers
sa propre couche ou une couche plus basse ; vers une couche plus haute, c'est une **dépendance
remontante** (bloquant). Sauter une couche (0 → 2) est signalé si `regles.couches_strictes`.
En physique, les couches servent seulement d'étages (placement, vue éclatée).

## `pieces`

| Clé | Type | Requis | Rôle |
|---|---|---|---|
| `id` | texte `[a-z0-9_-]+`, unique | oui | référence |
| `nom` | texte | oui | |
| `categorie` | texte | non | groupe dans la liste (défaut `"Pièces"`) |
| `statut` | `verifie` \| `propose` \| `hypothese` \| `decision` | oui | voir plus bas |
| `statut_note` | texte | non | ce qui reste à confirmer, et comment |
| `desc` | texte | non | fiche de la pièce |
| `fiche` | objet texte → texte | non | caractéristiques (référence, tension, version…) |
| `pos` | `[x,y,z]` | non | origine ; absente → placement automatique |
| `eclate` | `[dx,dy,dz]` | non | décalage en vue éclatée ; absent → calculé |
| `rot` | `[rx,ry,rz]`, degrés, multiples de 90 | non | oriente formes et ports autour de l'origine (voir [Repère](#repère)) ; interdit sur un contenant |
| `couche` | id de couche | non | |
| `dans` | id d'une pièce `contenant` | non | la pièce doit tenir dedans. Sans `dans`, ou avec `habillage`, elle n'est contrôlée qu'en collision (voir `regles.md`) |
| `forme` | préréglage | non | voir [préréglages](#préréglages-forme) |
| `formes` | liste | non | géométrie détaillée |
| `taille` | `[w,h,d]` | non | raccourci : une seule boîte centrée |
| `couleur` | hex | non | couleur par défaut des formes |
| `ports` | liste | non | points de connexion |
| `contenant` | objet | non | fait de la pièce un boîtier ou une zone |
| `habillage` | booléen | non | pièce d'enveloppe (couvercle, capot, joint, colonnes moulées dans le fond) : suit l'affichage du boîtier (plein, transparent, masqué) et sort du contrôle de contenance |
| `traverse` | texte | non | la pièce traverse volontairement la paroi de son contenant ; décrit la traversée |
| `repliques` | entier | non | logiciel : nombre d'instances (défaut 1) |

Géométrie, par ordre de priorité : `contenant` (dessiné par le moteur) > `formes` > `taille` >
`forme` (préréglage) > boîte par défaut `[2,2,2]` en `u`, `[10,10,10]` en `mm`.

**Statuts** — c'est ce qui rend la vue honnête :

| Statut | Sens | Exemple |
|---|---|---|
| `verifie` | mesuré, testé, lu sur la pièce ou dans le code | brochage vérifié au banc |
| `propose` | choix raisonné, pas encore éprouvé | affectation des broches proposée |
| `hypothese` | valeur de remplacement, faute de mieux | dimensions « courantes du commerce » |
| `decision` | dépend d'un choix pas encore fait | interrupteur à levier ou à bascule |

Une pièce n'a qu'un statut. Quand ses aspects n'ont pas le même degré de certitude (brochage
vérifié, cotes supposées), donne-lui **le plus faible**, et détaille le reste dans `statut_note`.

## `formes`

```json
{ "type": "boite", "taille": [51, 1.6, 25.5], "pos": [0, 0.8, 0], "couleur": "#1f6f43" }
{ "type": "cylindre", "rayon": 9, "hauteur": 65, "axe": "x", "pos": [0, 9, 0], "couleur": "#3b6ea5" }
```

| Clé | Défaut | Rôle |
|---|---|---|
| `type` | — | `boite` ou `cylindre` |
| `taille` | — | boîte : `[w,h,d]` le long de x, y, z |
| `rayon`, `hauteur`, `axe` | `axe` = `"y"` | cylindre |
| `pos` | `[0,0,0]` | centre de la forme, relatif à la pièce |
| `couleur` | couleur de la pièce | |
| `opacite` | 1 | 0 à 1 |
| `nom` | — | libellé au survol (« cellule 1 », « LED 3 ») |

Les vérifications mécaniques utilisent la boîte englobante **de chaque forme**, pas de la pièce
entière : un ruban en L le long de deux parois ne bloque pas tout le coin.

## Préréglages `forme`

Pour l'unité `u`. L'assembleur les remplace par une forme.

| `forme` | Géométrie | Couleur |
|---|---|---|
| `service` | boîte `[4, 2.4, 4]` | `#4f7cac` |
| `passerelle` | boîte `[5, 1.6, 4]` | `#7a5cad` |
| `base` | cylindre r 1.8, h 2.6 | `#3d8b6e` |
| `cache` | cylindre r 1.4, h 1.6 | `#c2553d` |
| `file` | boîte `[5, 1, 1.8]` | `#b9730a` |
| `stockage` | boîte `[3.2, 3.2, 3.2]` | `#6b7a8f` |
| `client` | boîte `[4, 2.6, 0.5]` | `#2f3b4c` |
| `externe` | boîte `[4, 2.4, 4]`, opacité 0.75 | `#9aa3ad` |
| `capteur` | boîte `[1.6, 1, 1.6]` | `#3b9bb5` |
| `carte` | boîte `[3.4, 0.4, 2.4]` | `#1f6f43` |

## `contenant`

```json
{ "type": "coque", "interieur": [146, 56, 94], "paroi": 2, "ouvert": ["haut"] }
{ "type": "zone", "confiance": 2 }
```

| Clé | Rôle |
|---|---|
| `type` | `coque` : boîtier physique creux ; `zone` : périmètre logique (réseau, cluster, compte cloud) |
| `interieur` | coque : volume intérieur `[x,y,z]`, centré sur `pos` |
| `paroi` | coque : épaisseur des parois et du fond (défaut 2) |
| `ouvert` | coque : faces sans paroi parmi `haut`, `bas`, `avant`, `arriere`, `gauche`, `droite` |
| `taille` | zone : `[x,y,z]` ; absente → ajustée automatiquement autour de ses pièces |
| `confiance` | zone : niveau de confiance, 0 (Internet) à 3 (cœur privé) ; sert aux frontières de confiance. Ne la donne qu'aux vraies frontières réseau ; une sous-zone d'une même machine se dessine sans `confiance` |

**Placement automatique** (logiciel, système) : les couches forment des étages (couche 0 en
haut), les zones des colonnes côte à côte ; deux zones de premier niveau qui n'ont aucune couche
en commun s'empilent dans la même colonne. Au-delà de 4 pièces d'une même zone dans une couche,
la rangée passe sur plusieurs lignes. En physique, une pièce sans `pos` est posée à plat sur le
fond de son contenant et signalée : donne des positions réelles.

Une zone sans `taille` est **ajustable** : le moteur la recalcule autour de ses pièces à chaque
image, pour qu'elle les suive en vue éclatée. Les zones peuvent s'emboîter (`dans`).

## `ports`

```json
{ "id": "J3-18", "nom": "GPIO 47", "pos": [-12.7, 9.5, -6.3], "role": "signal" }
{ "id": "3V3", "pos": [..], "role": "alim", "tension": 3.3 }
{ "id": "VCC", "pos": [..], "role": "alim", "tension_max": 3.6 }
{ "id": "GPIO0", "pos": [..], "interdit": "broche de démarrage" }
```

| Clé | Rôle |
|---|---|
| `id` | unique dans la pièce ; texte libre, contrairement aux ids de pièce (`+`, `3.3V`, `J3-18` sont valides). Dans `de` et `vers`, tout ce qui suit le premier `:` est l'id du port |
| `nom` | libellé affiché (défaut : `id`) |
| `pos` | relatif à la pièce ; absent → réparti sur le dessus de la pièce |
| `role` | `signal` (défaut), `alim`, `masse` |
| `tension` | port `alim` qui **fournit** cette tension (sortie de régulateur, batterie) |
| `tension_max` | tension maximale **acceptée** par ce port |
| `interdit` | raison pour laquelle ce port ne doit pas être relié |
| `requis` | `true` : ce port doit être relié |

Un lien qui vise une pièce sans préciser de port s'accroche à un port implicite `@`, au centre du
dessus de la pièce. C'est la règle en logiciel.

**Alimentations.** Un port `alim` avec `tension` est une **source**. Sans `tension`, c'est un
**consommateur** (entrée d'un module) ou un **passage** (borne d'interrupteur, de connecteur) :
il doit être relié à une source, sinon il est signalé « non alimenté ».

- **Interrupteur** : ses deux bornes sont des passages. Relie-les par `liaisons_internes`
  (interrupteur supposé fermé), sinon le rail en aval paraît non alimenté.
- **Plusieurs broches d'un même rail** (deux broches 3V3 sur une carte) : mets `tension` sur une
  seule, et relie les autres par `liaisons_internes`. Avec `tension` sur chacune, elles
  apparaissent comme des « sources en parallèle ».
- **Régulateur, élévateur** : `VIN` est un consommateur (avec `tension_max`), `VOUT` une
  source ; les masses d'entrée et de sortie se relient par `liaisons_internes`.

## `liens`

```json
{ "type": "spi", "de": "carte:J3-17", "vers": "lecteur:MOSI", "arc": 10, "nom": "MOSI" }
{ "type": "https", "de": "front", "vers": "api", "protocole": "HTTPS", "chiffre": true, "auth": true }
```

| Clé | Rôle |
|---|---|
| `type` | id de `types_liens` |
| `de`, `vers` | `"piece:port"` ou `"piece"` ; en logiciel, `de` **initie** la connexion (appelant, producteur, consommateur qui lit une file) |
| `arc` | hauteur de l'arc du fil (défaut : 10 % de la distance) |
| `nom` | libellé |
| `statut` | comme les pièces (défaut `propose`) |
| `chiffre`, `auth` | logiciel : lien chiffré, authentifié ; absent = inconnu |
| `acces` | logiciel, vers une base : `lecture`, `ecriture` ou `lecture-ecriture` ; un lien en `lecture` ne compte pas pour la base partagée |
| `protocole`, `desc` | informatifs |

## Compléments

```json
"liaisons_internes": [["carte:GND", "carte:GND_2"], ["regulateur:VIN-", "regulateur:VOUT-"]],
"decisions": [
  { "id": "D1", "titre": "Interrupteur à levier ou à bascule", "pieces": ["inter"],
    "recommandation": "levier : se manœuvre avec des gants" }
],
"verifications_declarees": [
  { "categorie": "Mécanique", "niveau": "ok", "titre": "Antenne NFC sous le hublot",
    "detail": "Centre de l'antenne à 3 mm du centre du hublot.", "pieces": ["lecteur"],
    "source": "calcul sur les positions du modèle" }
],
"regles": {
  "tolerance": 0.2,
  "couches_strictes": false,
  "zones_interdites": [ { "nom": "Colonne de vis avant gauche", "min": [-73, 0, 36], "max": [-50.5, 56, 47] } ],
  "ignorer_collisions": [["ruban", "support"]]
}
```

- `liaisons_internes` : continuité électrique **dans** une pièce (rail, piste). Comptée par les
  vérifications, pas dessinée.
- `verifications_declarees` : ce que Claude ou l'utilisateur a constaté sans que l'assembleur
  sache le calculer. Affichées avec la mention « déclarée » et leur source.
- `regles.tolerance` : marge (unité du modèle) retirée des boîtes avant les tests de collision,
  pour que deux pièces qui se touchent ne soient pas en collision.
- `regles.zones_interdites` : volumes **invisibles** où rien ne doit entrer, en coordonnées du
  repère. Pour un obstacle qu'on veut voir (colonnes de vis, entretoises), préfère une pièce
  avec ses formes : elle se dessine et le contrôle de collision la protège déjà. Garde la zone
  pour ce qui n'a pas de matière : passage d'un câble, débattement d'un bouton, dégagement
  devant une antenne.

## Contrat assembleur → moteur

`assets/modele.html` contient une seule fois le jeton `/*__VUE__*/null`, dans
`<script>window.VUE = /*__VUE__*/null;</script>`. L'assembleur le remplace par :

```json
{
  "version": 1,
  "genere_le": "2026-11-30T14:05:00",
  "modele": { "...": "modèle normalisé" },
  "verifications": [
    { "categorie": "Électrique", "niveau": "fail", "titre": "Court-circuit entre alimentations",
      "detail": "...", "pieces": ["regulateur", "carte"], "origine": "calculee" }
  ],
  "resume": { "ok": 12, "warn": 4, "fail": 1 }
}
```

Le modèle normalisé garantit :

- racine : `titre`, `sous_titre` (éventuellement `""`), `domaine`, `unite`, `types_liens`,
  `couches` (liste, éventuellement vide), `pieces`, `liens`, `decisions`, `sources` ;
- chaque type de lien : `nom`, `couleur`, `role`, `sens` (booléen), `style` ;
- chaque pièce : `id`, `nom`, `categorie`, `statut`, `statut_note`, `desc`, `fiche` (objet),
  `pos`, `eclate`, `rot` (informatif : déjà appliquée), `couleur`, `formes` (liste ; vide pour
  un contenant ; déjà tournées), `ports` (avec `pos` relatif rempli et déjà tourné, et le port implicite `@` marqué `"implicite": true` s'il sert), `couche` (id
  ou `null`), `dans` (id ou `null`), `habillage` (booléen), `traverse` (texte ou `null`), et
  `contenant` (`null`, ou normalisé : coque avec `interieur`, `paroi`, `ouvert` ; zone avec
  `taille`, `confiance`, `ajustable`) ;
- chaque lien : `type`, `de` et `vers` sous la forme `{ "piece": id, "port": id }`, `arc`
  (nombre), `nom`, `statut`, et les attributs logiciels s'ils existent ;
- chaque vérification : `categorie`, `niveau` (`ok`, `warn`, `fail`), `titre`, `detail`,
  `pieces` (ids), `origine` (`calculee` ou `declaree`), `source` (déclarées seulement).

Le JSON est inséré avec `</` échappé en `<\/`, pour ne jamais fermer la balise `<script>`.
