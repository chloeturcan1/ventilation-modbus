"""Tests unitaires de l'automate de ventilation (uv run pytest).

Ils testent la logique sans réseau : le modèle Automate est piloté directement,
avec des températures forcées, comme le ferait server.py à chaque cycle.
Le test d'intégration par Modbus reste client.py (automate lancé).
"""

import json
from dataclasses import asdict

import modbus_audit
import pytest
import server

from ventilation_modbus import modbus_map as mm
from ventilation_modbus.automate import Alarm, Automate, FanMode, Settings

CYCLE_S = 0.2


def run(
    automate: Automate, t_int: float, t_ext: float, seconds: float = 0.6
) -> list[bool]:
    """Force les températures, fait tourner quelques cycles et renvoie V1..V4."""
    automate.t_int_forced = t_int
    automate.t_ext_forced = t_ext
    for _ in range(round(seconds / CYCLE_S)):
        automate.step(CYCLE_S)
    return automate.fans


def on(*fans: int) -> list[bool]:
    """État attendu des ventilateurs : on(1, 2) = V1 et V2 en marche."""
    return [i in fans for i in range(1, 5)]


def acknowledge(automate: Automate) -> None:
    automate.acknowledge()
    automate.step(CYCLE_S)


# --- Logique automatique -----------------------------------------------------------


def test_seuils_ete():
    a = Automate()
    assert run(a, 22.0, 30.0) == on()
    assert run(a, 23.0, 30.0) == on(1)
    assert run(a, 24.0, 30.0) == on(1, 2)
    assert run(a, 25.0, 30.0) == on(1, 2, 3)


def test_hysteresis():
    a = Automate()
    run(a, 25.0, 30.0)
    assert run(a, 24.7, 30.0) == on(1, 2, 3), "V3 maintenu dans l'hystérésis"
    assert run(a, 24.3, 30.0) == on(1, 2), "V3 arrêté sous 25 - 0,5 °C"


def test_v4_insuffle_seulement_si_air_exterieur_plus_frais():
    a = Automate()
    assert run(a, 24.0, 30.0) == on(1, 2)
    assert run(a, 24.0, 24.0) == on(1, 2), "à égalité, V4 reste arrêté"
    assert run(a, 24.0, 20.0) == on(1, 2, 4)


def test_seuils_hiver():
    a = Automate(summer_mode=False)
    assert run(a, 24.0, 5.0) == on()
    assert run(a, 26.0, 5.0) == on(1)
    assert run(a, 28.0, 5.0) == on(1, 2, 3), "V4 exige T_int > 28 °C en hiver"
    assert run(a, 28.5, 5.0) == on(1, 2, 3, 4)


# --- Conduite et sécurités --------------------------------------------------------


def test_mode_manuel():
    a = Automate()
    a.fan_modes[2] = FanMode.MANUAL_ON
    a.fan_modes[0] = FanMode.MANUAL_OFF
    assert run(a, 24.0, 20.0) == on(2, 3, 4)


def test_arret_urgence_et_rearmement():
    a = Automate()
    a.fan_modes[0] = FanMode.MANUAL_ON
    a.emergency_stop = True
    assert run(a, 24.0, 20.0) == on(), "l'AU l'emporte sur le mode manuel"
    a.emergency_stop = False
    assert run(a, 24.0, 20.0) == on(), "rien ne redémarre sans acquittement"
    acknowledge(a)
    assert run(a, 24.0, 20.0) == on(1, 2, 4)


def test_defaut_rotation_verrouille_jusqu_a_acquittement():
    a = Automate()
    a.fan_faults[1] = True  # V2 ne tourne plus
    run(a, 24.0, 20.0, seconds=3.0)
    assert Alarm.FAN_2 in a.alarms_latched
    assert a.fan_commands[1] is False, "V2 verrouillé à l'arrêt"
    a.fan_faults[1] = False  # moteur réparé
    assert run(a, 24.0, 20.0) == on(1, 4), "reste verrouillé avant acquittement"
    acknowledge(a)
    assert run(a, 24.0, 20.0) == on(1, 2, 4)


def test_mode_degrade_capteur_interieur():
    a = Automate()
    assert run(a, 90.0, 20.0) == on(1), "sans T_int, seul V1 tourne"
    assert Alarm.SENSOR_T_INT in a.alarms_active


def test_mode_degrade_capteur_exterieur():
    a = Automate()
    assert run(a, 24.0, -60.0) == on(1, 2), "sans T_ext, V4 s'arrête"
    assert Alarm.SENSOR_T_EXT in a.alarms_active


def test_alarme_temperature_haute():
    a = Automate()
    run(a, 36.0, 20.0)
    assert Alarm.T_INT_HIGH in a.alarms_active


def test_desenfumage():
    a = Automate()
    a.fan_modes[0] = FanMode.MANUAL_OFF
    a.fire_detected = True
    assert run(a, 24.0, 20.0) == on(1, 2, 3), (
        "V1-V3 extraient, V4 arrêté, manuel ignoré"
    )
    a.emergency_stop = True
    assert run(a, 24.0, 20.0) == on(), "l'AU l'emporte sur le désenfumage"
    a.emergency_stop = False
    acknowledge(a)
    assert run(a, 24.0, 20.0) == on(1, 2, 3), "désenfumage repris après l'AU"
    a.fire_detected = False
    assert run(a, 24.0, 20.0) == on(1, 2, 3), "maintenu jusqu'à l'acquittement"
    acknowledge(a)
    a.fan_modes[0] = FanMode.AUTO
    assert run(a, 24.0, 20.0) == on(1, 2, 4)


# --- Réglages ------------------------------------------------------------------------


def test_reglages_par_defaut_coherents():
    assert Settings().errors() == []


@pytest.mark.parametrize(
    "settings",
    [
        Settings(summer_fan_thresholds=(25.0, 24.0, 26.0)),  # non croissants
        Settings(t_int_high_alarm=99.0),  # hors 0..60 °C
        Settings(hysteresis=0.0),  # hors 0,1..5 °C
    ],
)
def test_reglages_incoherents_refuses(settings):
    assert settings.errors()


def test_reglages_conserves_au_redemarrage(tmp_path):
    path = tmp_path / "reglages.json"
    saved = Settings(summer_fan_thresholds=(20.0, 21.5, 22.0), hysteresis=1.0)
    server.save_settings(saved, path)
    assert server.load_settings(path) == saved


def test_fichier_de_reglages_abime_ou_incoherent(tmp_path):
    path = tmp_path / "reglages.json"
    assert server.load_settings(path) == Settings(), "fichier absent"
    path.write_text("{ pas du json", encoding="utf-8")
    assert server.load_settings(path) == Settings(), "fichier illisible"
    data = asdict(Settings())
    data["summer_fan_thresholds"] = [25, 21, 22]
    path.write_text(json.dumps(data), encoding="utf-8")
    assert server.load_settings(path) == Settings(), "réglages incohérents"


def test_reglages_registres_aller_retour():
    settings = Settings(winter_intake_threshold=29.5, t_int_high_alarm=33.0)
    registers = server.settings_to_registers(settings)
    assert len(registers) == mm.HR_SETTINGS_COUNT
    assert server.settings_from_registers(registers) == settings


# --- Carte mémoire Modbus -----------------------------------------------------------


@pytest.mark.parametrize("value, raw", [(23.4, 234), (0.0, 0), (-5.0, 65486)])
def test_conversion_temperature_registre(value, raw):
    assert mm.to_register(value) == raw
    assert mm.from_register(raw) == value


def test_adresses_sans_doublon():
    blocks = {
        "COIL_": mm.COILS_COUNT,
        "DI_FAN_": mm.DI_FANS_COUNT,
        "IR_": mm.IR_SENSORS_COUNT + mm.IR_ALARMS_COUNT,
    }
    for prefix, count in blocks.items():
        addresses = [
            v
            for k, v in vars(mm).items()
            if k.startswith(prefix) and not k.endswith(("_START", "_COUNT"))
        ]
        assert sorted(addresses) == list(range(count)), prefix


def test_un_libelle_par_alarme():
    assert len(mm.ALARM_LABELS) == len(Alarm) == len(server.ALARM_BITS)


# --- Garde-fous du script d'audit ---------------------------------------------------


def test_audit_refuse_une_cible_hors_liste_blanche():
    with pytest.raises(modbus_audit.AuditError):
        modbus_audit.check_target("192.168.1.20", [])
    modbus_audit.check_target("192.168.1.20", ["192.168.1.20"])  # autorisée
    modbus_audit.check_target("127.0.0.1", [])


def test_audit_refuse_une_adresse_invalide():
    with pytest.raises(modbus_audit.AuditError):
        modbus_audit.check_target("localhost", [])


def test_audit_valeurs_ecrites():
    coil, register = modbus_audit.BLOCKS["CO"], modbus_audit.BLOCKS["HR"]
    assert modbus_audit.parse_value(coil, "1") == 1
    assert modbus_audit.parse_value(register, "-50") == mm.to_register(-5.0)
    for block, text in [(coil, "2"), (register, "70000"), (register, "abc")]:
        with pytest.raises(modbus_audit.AuditError):
            modbus_audit.parse_value(block, text)


def test_audit_plages_d_adresses():
    assert modbus_audit.ranges([0, 1, 2, 5, 7, 8]) == "0-2, 5, 7-8"
    assert modbus_audit.ranges([]) == "aucune"
