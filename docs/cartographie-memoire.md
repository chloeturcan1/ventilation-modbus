# Cartographie mémoire Modbus — automate de ventilation

Carte de toutes les adresses Modbus de l'automate simulé : adresse, symbole,
type, unité, échelle et accès. La même carte figure, en version courte, en tête
de [`server.py`](../plc/server.py) et dans la section « Table d'échange Modbus » du
[README](../README.md#table-déchange-modbus).

| Liaison | Valeur |
|---|---|
| Protocole | Modbus TCP |
| Adresse IP | 127.0.0.1 (automate simulé sur le poste) |
| Port | 502 |
| Unit id (esclave) | 1 |
| Adressage | base 0 (CO 0 est la première coil) |

Les **symboles** sont les noms des constantes de
[`modbus_map.py`](../src/ventilation_modbus/modbus_map.py), seul endroit où les
adresses sont définies : l'automate, le client de test, le script d'audit et
l'IHM Node-RED les lisent tous.

**Échelle × 10** : la valeur est transmise en dixièmes de degré, en entier
signé 16 bits (complément à deux) pour accepter les valeurs négatives.
Exemples : 23,4 °C → 234 ; −5,0 °C → 65486.

## Coils (CO) — sorties TOR

Lecture FC 01, écriture FC 05 (une coil) ou FC 15 (plusieurs).

| Adresse | Symbole | Type | Unité | Échelle | Accès | Description |
|---|---|---|---|---|---|---|
| CO 0 | `COIL_SUMMER_MODE` | bit | — | — | lecture/écriture | Mode saison : 1 = été, 0 = hiver (été au démarrage) |
| CO 1 | `COIL_FORCE_T_INT` | bit | — | — | lecture/écriture | 1 = T_int forcée à la valeur de HR 0 |
| CO 2 | `COIL_FORCE_T_EXT` | bit | — | — | lecture/écriture | 1 = T_ext forcée à la valeur de HR 1 |
| CO 3 | `COIL_EMERGENCY_STOP` | bit | — | — | lecture/écriture | 1 = arrêt d'urgence enfoncé : tous les ventilateurs s'arrêtent |
| CO 4 | `COIL_ACK` | bit (impulsion) | — | — | lecture/écriture | Acquittement : écrire 1, l'automate le remet à 0 |
| CO 5 | `COIL_FAN_FAULT_1` | bit | — | — | lecture/écriture | Panne moteur simulée de V1 (tests) |
| CO 6 | `COIL_FAN_FAULT_2` | bit | — | — | lecture/écriture | Panne moteur simulée de V2 (tests) |
| CO 7 | `COIL_FAN_FAULT_3` | bit | — | — | lecture/écriture | Panne moteur simulée de V3 (tests) |
| CO 8 | `COIL_FAN_FAULT_4` | bit | — | — | lecture/écriture | Panne moteur simulée de V4 (tests) |
| CO 9 | `COIL_RESTORE_DEFAULTS` | bit (impulsion) | — | — | lecture/écriture | Retour aux réglages par défaut : écrire 1, l'automate le remet à 0 |
| CO 10 | `COIL_FIRE_DETECTION` | bit | — | — | lecture/écriture | 1 = incendie détecté : désenfumage (V1 à V3 en marche, V4 arrêté) |

## Discrete inputs (DI) — entrées TOR

Lecture FC 02. Pas d'écriture possible.

| Adresse | Symbole | Type | Unité | Échelle | Accès | Description |
|---|---|---|---|---|---|---|
| DI 0 | `DI_FAN_1` | bit | — | — | lecture seule | Retour de marche de V1 (extraction) |
| DI 1 | `DI_FAN_2` | bit | — | — | lecture seule | Retour de marche de V2 (extraction) |
| DI 2 | `DI_FAN_3` | bit | — | — | lecture seule | Retour de marche de V3 (extraction) |
| DI 3 | `DI_FAN_4` | bit | — | — | lecture seule | Retour de marche de V4 (insufflation) |

## Holding registers (HR) — paramètres

Lecture FC 03, écriture FC 06 (un registre) ou FC 16 (plusieurs).

| Adresse | Symbole | Type | Unité | Échelle | Accès | Description (valeur par défaut) |
|---|---|---|---|---|---|---|
| HR 0 | `HR_T_INT_FORCED` | entier signé 16 bits | °C | × 10 | lecture/écriture | Valeur forcée de T_int (utilisée si CO 1 = 1) |
| HR 1 | `HR_T_EXT_FORCED` | entier signé 16 bits | °C | × 10 | lecture/écriture | Valeur forcée de T_ext (utilisée si CO 2 = 1) |
| HR 2 | `HR_FAN_MODE_1` | entier 16 bits | — | — | lecture/écriture | Mode de V1 : 0 = auto, 1 = marche forcée, 2 = arrêt forcé |
| HR 3 | `HR_FAN_MODE_2` | entier 16 bits | — | — | lecture/écriture | Mode de V2 (mêmes valeurs) |
| HR 4 | `HR_FAN_MODE_3` | entier 16 bits | — | — | lecture/écriture | Mode de V3 (mêmes valeurs) |
| HR 5 | `HR_FAN_MODE_4` | entier 16 bits | — | — | lecture/écriture | Mode de V4 (mêmes valeurs) |
| HR 6 | `HR_SUMMER_THRESHOLD_1` | entier signé 16 bits | °C | × 10 | lecture/écriture | Seuil de démarrage V1 en été (23,0 °C) |
| HR 7 | `HR_SUMMER_THRESHOLD_2` | entier signé 16 bits | °C | × 10 | lecture/écriture | Seuil de démarrage V2 en été (24,0 °C) |
| HR 8 | `HR_SUMMER_THRESHOLD_3` | entier signé 16 bits | °C | × 10 | lecture/écriture | Seuil de démarrage V3 en été (25,0 °C) |
| HR 9 | `HR_WINTER_THRESHOLD_1` | entier signé 16 bits | °C | × 10 | lecture/écriture | Seuil de démarrage V1 en hiver (26,0 °C) |
| HR 10 | `HR_WINTER_THRESHOLD_2` | entier signé 16 bits | °C | × 10 | lecture/écriture | Seuil de démarrage V2 en hiver (27,0 °C) |
| HR 11 | `HR_WINTER_THRESHOLD_3` | entier signé 16 bits | °C | × 10 | lecture/écriture | Seuil de démarrage V3 en hiver (28,0 °C) |
| HR 12 | `HR_WINTER_INTAKE_THRESHOLD` | entier signé 16 bits | °C | × 10 | lecture/écriture | Seuil d'insufflation de V4 en hiver (28,0 °C) |
| HR 13 | `HR_HYSTERESIS` | entier signé 16 bits | °C | × 10 | lecture/écriture | Hystérésis : écart d'arrêt sous chaque seuil (0,5 °C) |
| HR 14 | `HR_T_INT_HIGH_ALARM` | entier signé 16 bits | °C | × 10 | lecture/écriture | Seuil de l'alarme température intérieure haute (35,0 °C) |

**Réglages (HR 6 à 14)** : ils s'écrivent **en une seule requête** (FC 16),
car l'automate vérifie la cohérence de l'ensemble. Il **refuse** un réglage
incohérent et réécrit alors les réglages en vigueur :

- températures entre 0 et 60 °C ;
- seuils croissants dans chaque saison (V1 ≤ V2 ≤ V3) ;
- hystérésis entre 0,1 et 5 °C.

Les réglages acceptés sont conservés au redémarrage de l'automate.

## Input registers (IR) — mesures

Lecture FC 04. Pas d'écriture possible.

| Adresse | Symbole | Type | Unité | Échelle | Accès | Description |
|---|---|---|---|---|---|---|
| IR 0 | `IR_T_INT` | entier signé 16 bits | °C | × 10 | lecture seule | Température intérieure (plage du capteur −40 à 80 °C) |
| IR 1 | `IR_T_EXT` | entier signé 16 bits | °C | × 10 | lecture seule | Température extérieure (plage du capteur −40 à 80 °C) |
| IR 2 | `IR_ALARMS_ACTIVE` | mot de 16 bits | — | bit n = alarme n | lecture seule | Alarmes actives (cause présente) |
| IR 3 | `IR_ALARMS_LATCHED` | mot de 16 bits | — | bit n = alarme n | lecture seule | Alarmes mémorisées, en attente d'acquittement |

### Bits des mots d'alarmes (IR 2 et IR 3)

| Bit | Symbole | Alarme |
|---|---|---|
| 0 | `ALARM_EMERGENCY_STOP` | Arrêt d'urgence |
| 1 | `ALARM_T_INT_HIGH` | Température intérieure haute |
| 2 | `ALARM_SENSOR_T_INT` | Défaut capteur T_int (mesure hors plage) |
| 3 | `ALARM_SENSOR_T_EXT` | Défaut capteur T_ext (mesure hors plage) |
| 4 | `ALARM_FAN_1` | Défaut rotation V1 (commandé sans retour de marche pendant 2 s) |
| 5 | `ALARM_FAN_2` | Défaut rotation V2 |
| 6 | `ALARM_FAN_3` | Défaut rotation V3 |
| 7 | `ALARM_FAN_4` | Défaut rotation V4 |
| 8 | `ALARM_SMOKE_EXTRACTION` | Incendie : désenfumage |

Exemple : un mot qui vaut `0x21` (bits 0 et 5) signale l'arrêt d'urgence et un
défaut de rotation sur V2.
