# Analyse de risques et contre-mesures — automate de ventilation

Cette analyse s'appuie sur les attaques réellement démontrées avec le script
[`cli/modbus_audit.py`](../cli/modbus_audit.py) contre l'automate simulé du
projet. Les adresses citées sont celles de la
[cartographie mémoire](cartographie-memoire.md).

> Démonstration réalisée uniquement sur l'automate simulé, sur le poste de
> l'étudiante. Hors de ce cadre, ces actions sont des délits (articles 323-1 à
> 323-3 du Code pénal).

## 1. Le système et ce qu'il faut protéger

L'automate commande la ventilation d'un bâtiment : 4 ventilateurs (V1 à V3 en
extraction, V4 en insufflation), selon la température intérieure et
extérieure, avec un mode désenfumage en cas d'incendie. Il est supervisé par
une IHM Node-RED et communique en **Modbus TCP** (port 502).

| Bien à protéger | Pourquoi |
|---|---|
| Disponibilité de la ventilation | Sans ventilation, le bâtiment surchauffe : conditions de travail dégradées, équipements menacés |
| Intégrité des réglages et des commandes | Un seuil ou un mode modifié change le comportement de l'installation sans que personne ne le voie |
| Fiabilité des alarmes et du désenfumage | Une fausse alarme désorganise l'exploitation ; une alarme masquée laisse passer un vrai danger |
| Confidentialité des données du procédé | Températures, horaires de marche et réglages renseignent sur l'activité du bâtiment |

**Point faible de départ** : Modbus TCP ne prévoit **ni authentification, ni
chiffrement, ni contrôle de l'émetteur**. L'IHM vérifie les droits de ses
utilisateurs (opérateur, administrateur), mais un poste qui parle directement
Modbus à l'automate **contourne entièrement l'IHM**.

## 2. Attaquants supposés

| Attaquant | Accès | Motivation |
|---|---|---|
| Personne interne mal intentionnée ou maladroite (stagiaire, prestataire) | Un PC branché sur le réseau du bâtiment | Nuire, « tester », erreur de manipulation |
| Poste de bureau infecté par un logiciel malveillant | Le réseau, si bureautique et automatisme ne sont pas séparés | Sabotage, rançongiciel |
| Attaquant externe | Le réseau, par un accès distant mal protégé (VPN, prise de main à distance) | Sabotage, espionnage |

## 3. Scénarios démontrés

Gravité : **1** faible · **2** moyenne · **3** grave · **4** critique.

| N° | Scénario | Commande du script | Conséquence sur le procédé | Gravité |
|---|---|---|---|---|
| S1 | Reconnaissance | `identify` | Aucune directe, mais la carte mémoire complète est déduite en quelques secondes, sans documentation : c'est la préparation de toutes les attaques suivantes | 1 |
| S2 | Espionnage du procédé | `read --watch` | Lecture en continu des températures, de l'état des ventilateurs, des réglages et des alarmes : on déduit l'occupation et l'activité du bâtiment | 1 |
| S3 | Arrêt d'urgence déclenché à distance | `write co 3 1` | Tous les ventilateurs s'arrêtent, le bâtiment surchauffe. Rien ne redémarre avant un acquittement par un opérateur. L'attaque est **visible** : alarme, klaxon et mail d'alerte | 3 |
| S4 | Désenfumage déclenché sans incendie | `write co 10 1` | Fausse alerte incendie : V1 à V3 en extraction forcée, V4 arrêté, mail d'alerte incendie. Désorganise l'exploitation et décrédibilise les vraies alertes | 2 |
| S5 | Ventilateurs forcés à l'arrêt | `write hr 2 2` (puis HR 3 à 5) | Les ventilateurs passent en « manuel arrêt » : **aucune alarme ne se déclenche**. Le bâtiment surchauffe lentement ; seule l'alarme haute (35 °C) finit par réagir | 3 |
| S6 | Seuils modifiés (valeurs plausibles) | `write hr 8 590`, puis `write hr 7 580`, puis `write hr 6 570` | Monter les seuils été de V3, V2 puis V1 (59, 58, 57 °C) garde des réglages **cohérents et dans la plage acceptée** (0 à 60 °C) : l'automate les applique, la ventilation ne démarre plus. En relevant aussi le seuil d'alarme (`write hr 14 600`, 60 °C), l'alarme haute est masquée | 4 |
| S7 | Mesure falsifiée par forçage | `write hr 0 200` puis `write co 1 1` | L'automate croit que T_int vaut 20,0 °C : aucune ventilation, aucune alarme, quelle que soit la vraie température. L'IHM affiche seulement un badge « forcée » | 4 |
| S8 | Fausses pannes | `write co 5 1` (à CO 8) | Défauts de rotation simulés : alarmes, ventilateurs verrouillés à l'arrêt jusqu'à l'acquittement | 2 |
| S9 | Acquittement à la place de l'opérateur | `write co 4 1` | Les alarmes dont la cause a disparu sont effacées sans que personne ne les ait vues ; après un arrêt d'urgence relâché, l'installation est réarmée à distance | 2 |

**Constat** : toutes ces écritures sont acceptées sans mot de passe, depuis
n'importe quel poste capable de joindre le port 502. Les plus dangereuses
sont les attaques **silencieuses** (S5, S6, S7) : elles ne déclenchent
aucune alarme immédiate.

## 4. Les trames circulent en clair (capture Wireshark)

Capture réalisée sur l'interface de bouclage (`lo0`), avec le filtre
`tcp.port == 502`, pendant la commande `write co 3 1 --yes` du script :

![Trame Modbus d'écriture capturée avec Wireshark](captures/wireshark-ecriture-coil.png)

On lit directement dans la trame :

- le **code fonction 5** (*Write Single Coil*) : c'est une écriture ;
- l'**adresse 3** : la coil de l'arrêt d'urgence ;
- la **valeur 0xFF00** : « mettre à 1 » ;
- l'**unit id 1** : l'automate visé.

Rien n'est chiffré ni signé : un attaquant qui écoute le réseau voit toutes
les commandes. Il peut aussi rejouer ou modifier une trame, puisque rien ne
permet à l'automate de vérifier qui l'a envoyée.

## 5. Contre-mesures

### 5.1 Déjà en place dans le projet

| Contre-mesure | Où | Scénarios limités |
|---|---|---|
| **Bornage et cohérence des réglages** : températures entre 0 et 60 °C, seuils croissants V1 ≤ V2 ≤ V3, hystérésis entre 0,1 et 5 °C ; un réglage refusé est réécrit avec les valeurs en vigueur | `Settings.errors()` dans [`automate.py`](../src/ventilation_modbus/automate.py) | S6 (valeurs absurdes uniquement) |
| **Réarmement obligatoire** : après un arrêt d'urgence, un défaut de rotation ou un désenfumage, rien ne repart sans acquittement | [`automate.py`](../src/ventilation_modbus/automate.py) | S3, S4, S8 |
| **Alarmes mémorisées, klaxon, journal horodaté et mails d'alerte** (arrêt d'urgence, incendie) avec l'origine de la commande (IHM ou extérieur) | IHM Node-RED | S3, S4 : l'attaque est détectée |
| **Mode dégradé** : un capteur hors de sa plage (−40 à 80 °C) est mis en défaut | [`automate.py`](../src/ventilation_modbus/automate.py) | Valeurs de capteur absurdes |
| **Contrôle d'accès dans l'IHM** (opérateur / administrateur) | IHM Node-RED | Utilisateurs de l'IHM seulement : ne protège pas contre un accès Modbus direct |

**Démonstration** de la première contre-mesure, avec le script d'audit
(automate avec ses réglages par défaut) :

```text
$ uv run cli/modbus_audit.py write hr 6 990 --yes
Cible   : HR 6 (Seuil V1 été)
Actuel  : 230 = 23.0 °C
Nouveau : 990 = 99.0 °C
Relu    : 230 = 23.0 °C
L'automate a rétabli la valeur : sa sécurité interne a refusé la consigne.
```

Limite : des valeurs malveillantes mais **plausibles** (S6 : seuils montés
à 57, 58 et 59 °C, dans l'ordre) restent acceptées. Le bornage protège contre les erreurs grossières, pas contre un
attaquant qui connaît les plages.

### 5.2 Proposées pour une installation réelle

| Contre-mesure | Principe | Scénarios bloqués |
|---|---|---|
| **Segmentation du réseau** (IEC 62443, zones et conduits) | L'automate est placé dans une zone « automatisme » séparée de la bureautique ; un seul conduit, contrôlé, relie la supervision à l'automate | Tous : l'attaquant ne joint plus le port 502 |
| **Pare-feu industriel filtrant les codes fonction** | Seule l'adresse IP de l'IHM peut envoyer des écritures (FC 5, 6, 15, 16) ; les autres postes n'ont au mieux que la lecture | S3 à S9 |
| **Liste blanche des clients Modbus** | L'automate ou le pare-feu refuse toute connexion qui ne vient pas de l'IHM | S1 à S9 |
| **Modbus/TCP Security** (TLS, port 802) | Échanges chiffrés, clients authentifiés par certificat | S2 (écoute), rejeu et modification de trames |
| **Détection d'intrusion** (IDS industriel) | Alerte sur un client inconnu, une écriture inhabituelle ou une commande que l'IHM n'a pas envoyée | Rend visibles S5, S6, S7 |
| **Désactiver les fonctions de test en exploitation** | Forçages des températures (CO 1-2, HR 0-1) et pannes simulées (CO 5-8) inaccessibles hors maintenance | S7, S8 |
| **Plages de réglage plus strictes** | Par exemple, seuil d'alarme haute limité à 40 °C, seuils de démarrage limités à 30 °C | S6 |

## 6. Bilan

| Scénario | Gravité | Contre-mesure en place | Contre-mesure proposée |
|---|---|---|---|
| S1 Reconnaissance | 1 | — | Segmentation, liste blanche |
| S2 Espionnage | 1 | — | Segmentation, TLS |
| S3 Arrêt d'urgence à distance | 3 | Réarmement, alarme, mail | Pare-feu, liste blanche |
| S4 Faux désenfumage | 2 | Réarmement, alarme, mail | Pare-feu, liste blanche |
| S5 Ventilateurs forcés à l'arrêt | 3 | Alarme haute (tardive) | Pare-feu, IDS |
| S6 Seuils modifiés | 4 | Bornage (partiel) | Plages plus strictes, pare-feu, IDS |
| S7 Mesure falsifiée | 4 | Badge « forcée » dans l'IHM | Désactiver les forçages, IDS |
| S8 Fausses pannes | 2 | Réarmement | Désactiver les fonctions de test |
| S9 Acquittement à distance | 2 | Journal | Pare-feu, liste blanche |

L'automate se protège lui-même contre les valeurs absurdes et ne redémarre
jamais seul après une mise en sécurité. En revanche, tant que le port 502 est
joignable par n'importe quel poste, il ne peut pas distinguer un opérateur
d'un intrus. La protection principale doit donc venir du **réseau** :
segmentation, filtrage et liste blanche.
