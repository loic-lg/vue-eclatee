# Extraire le modèle des sources

Le statut d'une donnée dépend de l'endroit où on l'a trouvée :

| Source | Statut |
|---|---|
| Lue dans le code ou la configuration déployée, mesurée, testée | `verifie` |
| Déduite (nom d'une variable d'environnement, description de l'utilisateur) | `propose` |
| Reprise d'une maquette, d'une visionneuse ou d'une CAO existante | `propose`, ou `hypothese` si la source la marque ainsi |
| Valeur courante du commerce, ordre de grandeur | `hypothese` |

Note chaque source dans `sources`.

## Logiciel

| Source | Ce qu'on en tire |
|---|---|
| `docker-compose.yml` | une pièce par service ; `depends_on` et URLs d'environnement → liens ; `networks` → zones ; `ports` publiés → exposition à Internet ; volumes → stockage |
| Manifestes Kubernetes, Helm | `Deployment.replicas` → `repliques` ; `Service`/`Ingress` → points d'entrée ; `NetworkPolicy`, namespaces → zones |
| Terraform, CloudFormation | VPC, sous-réseaux publics et privés, groupes de sécurité → zones et `confiance` ; bases et files managées → pièces |
| Code | clients HTTP ou gRPC et leurs URLs, pilotes de base de données, clients de file, SDK de tiers → liens et protocoles ; middleware d'authentification → `auth` |
| `.env.example`, configuration | noms d'hôtes et ports des dépendances ; `https://`, `sslmode=require` → `chiffre` |
| `package.json`, `requirements.txt`, `go.mod` | indices : `pg`, `redis`, `amqplib`, `stripe` signalent une dépendance |
| README, schémas, CI de déploiement | hébergement, environnements, ce que le code ne dit pas |

Pour un grand dépôt, cherche d'abord les points d'assemblage (`docker-compose`, manifestes,
`main`, routes) plutôt que de tout lire. Les liens vont de **celui qui initie la connexion** vers
celui qui la reçoit. Un consommateur de file initie donc un lien vers la file, comme le
producteur.

## Physique

| Source | Ce qu'on en tire |
|---|---|
| Nomenclature | la liste des pièces, leurs références |
| Fiches techniques | dimensions hors tout, brochage, tensions d'alimentation et tensions maximales des entrées |
| Schéma électrique, netlist (KiCad `.net`, export CSV) | les liens broche à broche, sans retranscription manuelle |
| Modèle 3D, STL, paramètres de CAO | dimensions intérieures du boîtier, épaisseur de paroi, colonnes et entretoises (→ une pièce `habillage` qui se dessine ; une `regles.zones_interdites` seulement pour un volume sans matière) |
| Visionneuse ou maquette déjà écrite | positions, rotations, câblage : à reprendre, en convertissant les rotations en coordonnées (il n'y a pas de rotation dans le format) et en disant dans `sources` laquelle fait foi |
| Photos, mesures de l'utilisateur | ce qui manque ; à demander quand c'est décisif |

Repères utiles :
- **Barrettes** : pas de 2,54 mm. Broche *n* d'une rangée : `départ + (n − 1) × 2,54` le long de la
  rangée. Sommet d'une broche : environ 8,5 mm au-dessus du circuit.
- **Cellule 18650** : Ø 18,5 × 65 mm, en cylindre couché (`axe` x ou z).
- **Encombrements** : les connecteurs et les câbles en dépassent ; prévois l'espace au-dessus des
  broches.
- **Origine** : au centre du fond intérieur du boîtier, la coque à `pos` = `[0, h/2, 0]`.

## Système

Une pièce par équipement ou par logiciel déployé : capteurs, passerelle, serveur, services sur
le serveur, cloud. Les liaisons radio et les réseaux sont des types de liens (LoRa, Wi-Fi, MQTT,
HTTPS). Les lieux sont des zones : terrain, local technique, hébergeur. L'unité est `u`, avec le
placement automatique.
