"""Script pédagogique d'audit Modbus TCP - usage limité au laboratoire.

Montre qu'un automate Modbus TCP obéit à tout client du réseau : aucune
authentification, aucun chiffrement, aucun contrôle de l'émetteur. Le script
joue le rôle d'un poste non autorisé face à l'automate de ventilation simulé.

Commandes :
  identify  reconnaissance : sonde les adresses qui répondent dans chaque bloc
  read      espionnage : lit et affiche toutes les variables (--watch : en continu)
  write     sabotage : écrit une coil ou un holding register choisi
  report    restitution : résumé Markdown des constats et des contre-mesures

Garde-fous :
  - cible par défaut 127.0.0.1 ; toute autre adresse doit être autorisée par
    --allow (liste blanche du laboratoire), sinon le script refuse ;
  - confirmation interactive avant chaque écriture (--yes pour une démo) ;
  - chaque action est journalisée, horodatée, dans un fichier (--log).

Cadre légal : accéder sans autorisation à un système informatique, ou en
fausser le fonctionnement, est un délit (articles 323-1 à 323-3 du Code pénal).
Ce script ne doit viser que l'automate simulé du projet.

Exemples :
  uv run cli/modbus_audit.py identify
  uv run cli/modbus_audit.py read --watch
  uv run cli/modbus_audit.py write co 3 1          # enfonce l'arrêt d'urgence
  uv run cli/modbus_audit.py write hr 6 150        # seuil V1 été à 15,0 °C
  uv run cli/modbus_audit.py report -o audit/rapport.md
"""

import argparse
import ipaddress
import logging
import signal
import sys
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from pymodbus.client import ModbusTcpClient
from pymodbus.exceptions import ModbusException

from ventilation_modbus import modbus_map as mm

# --- Garde-fous ------------------------------------------------------------------

LAB_ALLOWED = {"127.0.0.1"}  # seule cible autorisée sans --allow
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_LOG = PROJECT_ROOT / "audit" / "modbus_audit.log"
PROBE_MAX = 100  # adresses sondées par bloc par défaut (0 à 99)

log = logging.getLogger("modbus_audit")


class AuditError(Exception):
    """Erreur attendue (cible refusée, automate injoignable...) : message clair, pas de trace."""


def check_target(host: str, extra: list[str]) -> None:
    """Refuse toute cible hors de la liste blanche du laboratoire."""
    try:
        ipaddress.ip_address(host)
    except ValueError:
        raise AuditError(f"Adresse IP invalide : {host!r} (ex. 127.0.0.1).") from None
    for address in extra:
        try:
            ipaddress.ip_address(address)
        except ValueError:
            raise AuditError(f"Adresse invalide dans --allow : {address!r}.") from None
    if host not in LAB_ALLOWED | set(extra):
        log.warning("REFUS | %s | cible hors liste blanche", host)
        raise AuditError(
            f"Cible {host} hors liste blanche du laboratoire : refus.\n"
            f"Si cette adresse est bien un automate de TP, ajoutez --allow {host}."
        )


def setup_log(path: Path) -> None:
    """Journal horodaté de chaque action, ajouté à la fin du fichier."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handler = logging.FileHandler(path, encoding="utf-8")
    handler.setFormatter(
        logging.Formatter("%(asctime)s | %(message)s", "%Y-%m-%d %H:%M:%S")
    )
    log.addHandler(handler)
    log.setLevel(logging.INFO)
    # Les messages techniques de pymodbus (en anglais) sont remplacés par les nôtres.
    logging.getLogger("pymodbus").setLevel(logging.CRITICAL)


# --- Les quatre blocs Modbus -------------------------------------------------------


@dataclass(frozen=True)
class Block:
    code: str  # CO, DI, HR, IR
    name: str
    function: int  # code fonction de lecture
    writable: bool
    bits: bool  # True : 1 bit (CO, DI) ; False : registre 16 bits (HR, IR)

    def read(
        self, client: ModbusTcpClient, address: int, count: int, unit: int
    ) -> list[int]:
        """Lit `count` valeurs ; lève AuditError si l'automate répond par une exception."""
        method = {
            "CO": client.read_coils,
            "DI": client.read_discrete_inputs,
            "HR": client.read_holding_registers,
            "IR": client.read_input_registers,
        }[self.code]
        rr = method(address, count=count, device_id=unit)
        if rr.isError():
            raise AuditError(f"{self.code} {address} : refusé par l'automate ({rr})")
        values = rr.bits if self.bits else rr.registers
        return [int(v) for v in values[:count]]


BLOCKS = {
    "CO": Block("CO", "Coils (sorties TOR)", 1, True, True),
    "DI": Block("DI", "Discrete inputs (entrées TOR)", 2, False, True),
    "HR": Block("HR", "Holding registers (paramètres)", 3, True, False),
    "IR": Block("IR", "Input registers (mesures)", 4, False, False),
}

# --- Variables connues de l'automate de ventilation -------------------------------
# Elles viennent de modbus_map.py : c'est ce qu'un attaquant obtient en lisant la
# documentation, ou en devinant le rôle de chaque adresse après « identify ».

TEMP = "°C"


def _variables() -> list[tuple[str, int, str, str]]:
    """(bloc, adresse, description, unité) de chaque variable documentée."""
    fans = range(1, 5)
    rows = [
        ("CO", mm.COIL_SUMMER_MODE, "Mode saison (1 été, 0 hiver)", ""),
        ("CO", mm.COIL_FORCE_T_INT, "Forçage T_int actif", ""),
        ("CO", mm.COIL_FORCE_T_EXT, "Forçage T_ext actif", ""),
        ("CO", mm.COIL_EMERGENCY_STOP, "Arrêt d'urgence enfoncé", ""),
        ("CO", mm.COIL_ACK, "Acquittement (impulsion)", ""),
        *[
            ("CO", getattr(mm, f"COIL_FAN_FAULT_{i}"), f"Panne simulée V{i}", "")
            for i in fans
        ],
        ("CO", mm.COIL_RESTORE_DEFAULTS, "Réglages par défaut (impulsion)", ""),
        ("CO", mm.COIL_FIRE_DETECTION, "Détection incendie (désenfumage)", ""),
        *[
            ("DI", getattr(mm, f"DI_FAN_{i}"), f"Retour de marche V{i}", "")
            for i in fans
        ],
        ("HR", mm.HR_T_INT_FORCED, "Valeur forcée T_int", TEMP),
        ("HR", mm.HR_T_EXT_FORCED, "Valeur forcée T_ext", TEMP),
        *[
            (
                "HR",
                getattr(mm, f"HR_FAN_MODE_{i}"),
                f"Mode V{i} (0 auto, 1 marche, 2 arrêt)",
                "",
            )
            for i in fans
        ],
        *[
            ("HR", getattr(mm, f"HR_SUMMER_THRESHOLD_{i}"), f"Seuil V{i} été", TEMP)
            for i in (1, 2, 3)
        ],
        *[
            ("HR", getattr(mm, f"HR_WINTER_THRESHOLD_{i}"), f"Seuil V{i} hiver", TEMP)
            for i in (1, 2, 3)
        ],
        ("HR", mm.HR_WINTER_INTAKE_THRESHOLD, "Seuil insufflation V4 hiver", TEMP),
        ("HR", mm.HR_HYSTERESIS, "Hystérésis", TEMP),
        ("HR", mm.HR_T_INT_HIGH_ALARM, "Seuil alarme T_int haute", TEMP),
        ("IR", mm.IR_T_INT, "Température intérieure", TEMP),
        ("IR", mm.IR_T_EXT, "Température extérieure", TEMP),
        ("IR", mm.IR_ALARMS_ACTIVE, "Mot d'alarmes actives", "bits"),
        ("IR", mm.IR_ALARMS_LATCHED, "Mot d'alarmes mémorisées", "bits"),
    ]
    return sorted(rows, key=lambda r: ("CO DI HR IR".index(r[0]), r[1]))


VARIABLES = _variables()
DESCRIPTIONS = {
    (block, address): (text, unit) for block, address, text, unit in VARIABLES
}


def describe(block: str, address: int) -> str:
    text, _ = DESCRIPTIONS.get((block, address), ("adresse non documentée", ""))
    return text


def decode(block: str, address: int, raw: int) -> str:
    """Valeur lisible : °C pour les températures, liste des alarmes pour les mots d'alarmes."""
    _, unit = DESCRIPTIONS.get((block, address), ("", ""))
    if unit == TEMP:
        return f"{mm.from_register(raw):.1f} °C"
    if unit == "bits":
        names = [label for bit, label in enumerate(mm.ALARM_LABELS) if raw & (1 << bit)]
        return ", ".join(names) if names else "aucune"
    if BLOCKS[block].bits:
        return "1" if raw else "0"
    return str(raw)


# --- Connexion -------------------------------------------------------------------


def connect(args: argparse.Namespace) -> ModbusTcpClient:
    check_target(args.host, args.allow)
    client = ModbusTcpClient(args.host, port=args.port, timeout=args.timeout)
    if not client.connect():
        log.info("CONNEXION | %s:%s | échec", args.host, args.port)
        raise AuditError(
            f"Connexion impossible à {args.host}:{args.port} : l'automate est-il lancé ?"
        )
    log.info("CONNEXION | %s:%s | unit id %s | OK", args.host, args.port, args.unit)
    return client


# --- identify : reconnaissance ------------------------------------------------------


def probe(client: ModbusTcpClient, block: Block, unit: int, maximum: int) -> list[int]:
    """Adresses de 0 à maximum-1 qui répondent, une requête par adresse."""
    found = []
    for address in range(maximum):
        try:
            block.read(client, address, 1, unit)
        except AuditError:
            continue
        found.append(address)
    return found


def ranges(addresses: list[int]) -> str:
    """[0, 1, 2, 5] -> '0-2, 5'."""
    if not addresses:
        return "aucune"
    parts, start, prev = [], addresses[0], addresses[0]
    for a in addresses[1:] + [None]:
        if a is not None and a == prev + 1:
            prev = a
            continue
        parts.append(f"{start}" if start == prev else f"{start}-{prev}")
        if a is not None:
            start = prev = a
    return ", ".join(parts)


def run_identify(
    client: ModbusTcpClient, args: argparse.Namespace
) -> dict[str, list[int]]:
    found = {
        code: probe(client, block, args.unit, args.max)
        for code, block in BLOCKS.items()
    }
    for code, addresses in found.items():
        log.info(
            "IDENTIFY | %s | %s adresse(s) : %s",
            code,
            len(addresses),
            ranges(addresses),
        )
    return found


def cmd_identify(client: ModbusTcpClient, args: argparse.Namespace) -> None:
    print(
        f"Sonde des adresses 0 à {args.max - 1} de chaque bloc, unit id {args.unit}..."
    )
    found = run_identify(client, args)
    print()
    print(f"{'Bloc':<4}  {'Nom':<32}  {'Accès':<16}  Adresses qui répondent")
    for code, block in BLOCKS.items():
        access = "lecture/écriture" if block.writable else "lecture seule"
        print(f"{code:<4}  {block.name:<32}  {access:<16}  {ranges(found[code])}")
    total = sum(len(a) for a in found.values())
    print(
        f"\n{total} adresses cartographiées sans aucune documentation ni mot de passe."
    )


# --- read : espionnage --------------------------------------------------------------


def snapshot(client: ModbusTcpClient, unit: int) -> list[tuple[str, int, int]]:
    """Lit toutes les variables documentées : (bloc, adresse, valeur brute)."""
    result = []
    for code, block in BLOCKS.items():
        addresses = [a for b, a, _, _ in VARIABLES if b == code]
        start = min(addresses)
        values = block.read(client, start, max(addresses) - start + 1, unit)
        result += [(code, a, values[a - start]) for a in addresses]
    return result


def print_snapshot(rows: list[tuple[str, int, int]]) -> None:
    print(f"{'Var.':<6}  {'Description':<40}  {'Brut':>6}  Valeur")
    for code, address, raw in rows:
        var = f"{code} {address}"
        print(
            f"{var:<6}  {describe(code, address):<40}  {raw:>6}  {decode(code, address, raw)}"
        )


def cmd_read(client: ModbusTcpClient, args: argparse.Namespace) -> None:
    while True:
        rows = snapshot(client, args.unit)
        log.info("READ | %s variables lues", len(rows))
        if args.watch:
            print("\033[2J\033[H", end="")  # efface l'écran du terminal
        print(
            f"Lecture du {datetime.now():%d/%m/%Y %H:%M:%S} - {args.host}:{args.port}\n"
        )
        print_snapshot(rows)
        if not args.watch:
            return
        print(f"\nLecture toutes les {args.interval} s - Ctrl+C pour arrêter.")
        time.sleep(args.interval)


# --- write : sabotage ---------------------------------------------------------------


def parse_value(block: Block, text: str) -> int:
    try:
        value = int(text)
    except ValueError:
        raise AuditError(
            f"Valeur invalide : {text!r} (nombre entier attendu)."
        ) from None
    if block.bits:
        if value not in (0, 1):
            raise AuditError("Une coil vaut 0 ou 1.")
        return value
    if not -0x8000 <= value <= 0xFFFF:
        raise AuditError("Un registre va de 0 à 65535 (ou -32768 à 32767 en signé).")
    return value & 0xFFFF  # négatif -> complément à deux, comme les températures


def confirm(question: str, assume_yes: bool) -> bool:
    if assume_yes:
        return True
    if not sys.stdin.isatty():
        raise AuditError(
            "Écriture non confirmée : relancez avec --yes pour une démo automatisée."
        )
    try:
        answer = input(f"{question} [o/N] ")
    except EOFError:  # entrée fermée : on ne prend pas le risque d'écrire
        answer = ""
    return answer.strip().lower() in ("o", "oui", "y", "yes")


def cmd_write(client: ModbusTcpClient, args: argparse.Namespace) -> None:
    code = args.block.upper()
    block = BLOCKS[code]
    value = parse_value(block, args.value)
    target = f"{code} {args.address} ({describe(code, args.address)})"

    before = block.read(client, args.address, 1, args.unit)[0]
    print(f"Cible   : {target}")
    print(f"Actuel  : {before} = {decode(code, args.address, before)}")
    print(f"Nouveau : {value} = {decode(code, args.address, value)}")
    if not confirm("Écrire cette valeur dans l'automate ?", args.yes):
        log.info(
            "WRITE | %s | %s -> %s | annulé par l'utilisateur", target, before, value
        )
        print("Écriture annulée.")
        return

    if block.bits:
        rr = client.write_coil(args.address, bool(value), device_id=args.unit)
    else:
        rr = client.write_register(args.address, value, device_id=args.unit)
    if rr.isError():
        log.info("WRITE | %s | %s -> %s | refusé (%s)", target, before, value, rr)
        raise AuditError(f"Écriture refusée par l'automate : {rr}")

    time.sleep(args.settle)  # laisse passer au moins un cycle de l'automate
    after = block.read(client, args.address, 1, args.unit)[0]
    status = (
        "OK" if after == value else f"relu {after} : l'automate a corrigé la valeur"
    )
    log.info("WRITE | %s | %s -> %s | %s", target, before, value, status)
    print(f"Relu    : {after} = {decode(code, args.address, after)}")
    if after == value:
        print("Écriture acceptée sans authentification.")
    else:
        print(
            "L'automate a rétabli la valeur : sa sécurité interne a refusé la consigne."
        )


# --- report : restitution -------------------------------------------------------------

COUNTERMEASURES = [
    (
        "Segmentation du réseau (IEC 62443, zones et conduits)",
        "Isoler l'automate dans une zone dédiée : seuls les postes de supervision y accèdent.",
    ),
    (
        "Pare-feu industriel filtrant les codes fonction",
        "Interdire les écritures (FC 5, 6, 15, 16) à tout poste autre que l'IHM.",
    ),
    (
        "Liste blanche des clients autorisés",
        "L'automate ou le pare-feu n'accepte que l'adresse IP de l'IHM.",
    ),
    (
        "Modbus/TCP Security (TLS, port 802)",
        "Chiffrement et authentification des clients par certificat.",
    ),
    (
        "Détection d'intrusion (IDS industriel)",
        "Alerter sur un client inconnu ou une écriture inhabituelle.",
    ),
    (
        "Bornage des consignes dans l'automate (implémenté)",
        (
            "Réglages hors plage ou incohérents refusés et réécrits par l'automate "
            "(voir Settings.errors() dans automate.py)."
        ),
    ),
    (
        "Sécurités indépendantes du réseau (implémenté)",
        "Après un arrêt d'urgence ou un désenfumage, rien ne repart sans acquittement.",
    ),
]


def logged_writes(path: Path) -> list[str]:
    if not path.exists():
        return []
    return [
        line.strip()
        for line in path.read_text(encoding="utf-8").splitlines()
        if "| WRITE |" in line
    ]


def build_report(args: argparse.Namespace, found: dict[str, list[int]], rows) -> str:
    now = datetime.now()
    lines = [
        "# Rapport d'audit Modbus TCP - automate de ventilation",
        "",
        f"- **Date** : {now:%d/%m/%Y %H:%M:%S}",
        f"- **Cible** : {args.host}:{args.port}, unit id {args.unit}",
        "- **Outil** : `cli/modbus_audit.py` (poste non autorisé simulé)",
        "",
        "> Audit pédagogique réalisé uniquement sur l'automate simulé du projet.",
        "> Hors de ce cadre, ces actions sont des délits (art. 323-1 à 323-3 du Code pénal).",
        "",
        "## 1. Reconnaissance",
        "",
        f"Sonde des adresses 0 à {args.max - 1} de chaque bloc, sans documentation :",
        "",
        "| Bloc | Nom | Accès | Adresses qui répondent |",
        "|---|---|---|---|",
    ]
    for code, block in BLOCKS.items():
        access = "lecture/écriture" if block.writable else "lecture seule"
        lines.append(f"| {code} | {block.name} | {access} | {ranges(found[code])} |")
    lines += [
        "",
        "**Constat** : la carte mémoire de l'automate se déduit en quelques secondes.",
        "",
        "## 2. Lecture du procédé (confidentialité)",
        "",
        "| Variable | Description | Brut | Valeur |",
        "|---|---|---|---|",
    ]
    lines += [
        f"| {c} {a} | {describe(c, a)} | {raw} | {decode(c, a, raw)} |"
        for c, a, raw in rows
    ]
    lines += [
        "",
        "**Constat** : températures, état des ventilateurs, réglages et alarmes sont lisibles",
        "par n'importe quel poste du réseau, et circulent en clair.",
        "",
        "## 3. Écritures (intégrité)",
        "",
    ]
    writes = logged_writes(args.log)
    if writes:
        lines += ["Écritures journalisées par l'outil :", "", "```", *writes, "```"]
    else:
        lines.append("Aucune écriture journalisée (commande `write` non utilisée).")
    lines += [
        "",
        "**Constat** : toute coil ou tout holding register peut être modifié sans mot de passe :",
        "arrêt d'urgence déclenché à distance, désenfumage, ventilateurs forcés à l'arrêt,",
        "seuils de température changés. Seuls les réglages incohérents sont refusés.",
        "",
        "## 4. Contre-mesures",
        "",
        "| Contre-mesure | Effet |",
        "|---|---|",
        *[f"| {name} | {effect} |" for name, effect in COUNTERMEASURES],
        "",
    ]
    return "\n".join(lines)


def cmd_report(client: ModbusTcpClient, args: argparse.Namespace) -> None:
    print("Reconnaissance et lecture en cours...", file=sys.stderr)
    found = run_identify(client, args)
    rows = snapshot(client, args.unit)
    report = build_report(args, found, rows)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(report, encoding="utf-8")
        print(f"Rapport écrit dans {args.output}", file=sys.stderr)
    else:
        print(report)
    log.info("REPORT | %s", args.output or "affiché")


# --- Ligne de commande --------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="modbus_audit",
        description="Audit pédagogique Modbus TCP de l'automate de ventilation simulé "
        "(usage limité au laboratoire).",
        epilog="Exemple : uv run cli/modbus_audit.py read --watch",
    )
    parser.add_argument(
        "--host", default="127.0.0.1", help="adresse de l'automate (défaut : 127.0.0.1)"
    )
    parser.add_argument(
        "--port",
        type=int,
        default=mm.PORT,
        help=f"port Modbus TCP (défaut : {mm.PORT})",
    )
    parser.add_argument(
        "--unit",
        type=int,
        default=mm.DEVICE_ID,
        help=f"unit id (défaut : {mm.DEVICE_ID})",
    )
    parser.add_argument(
        "--allow",
        nargs="*",
        default=[],
        metavar="IP",
        help="adresses ajoutées à la liste blanche du laboratoire",
    )
    parser.add_argument(
        "--timeout", type=float, default=2.0, help="délai de réponse en s (défaut : 2)"
    )
    parser.add_argument(
        "--log",
        type=Path,
        default=DEFAULT_LOG,
        help="journal des actions (défaut : audit/modbus_audit.log)",
    )
    sub = parser.add_subparsers(dest="cmd", required=True, metavar="commande")

    p = sub.add_parser(
        "identify", help="sonder les adresses qui répondent dans chaque bloc"
    )
    p.add_argument(
        "--max",
        type=int,
        default=PROBE_MAX,
        help=f"adresses sondées par bloc (défaut : {PROBE_MAX})",
    )

    p = sub.add_parser("read", help="lire et afficher toutes les variables")
    p.add_argument(
        "--watch", action="store_true", help="relire en continu (Ctrl+C pour arrêter)"
    )
    p.add_argument(
        "--interval",
        type=float,
        default=1.0,
        help="période de --watch en s (défaut : 1)",
    )

    p = sub.add_parser("write", help="écrire une coil ou un holding register")
    p.add_argument(
        "block",
        choices=["co", "hr", "CO", "HR"],
        help="co (coil) ou hr (holding register)",
    )
    p.add_argument("address", type=int, help="adresse (base 0)")
    p.add_argument(
        "value",
        help="0/1 pour une coil ; entier pour un registre (°C x 10 pour les températures)",
    )
    p.add_argument(
        "--yes", action="store_true", help="ne pas demander de confirmation (démo)"
    )
    p.add_argument(
        "--settle",
        type=float,
        default=0.5,
        help="attente avant relecture en s (défaut : 0,5)",
    )

    p = sub.add_parser(
        "report", help="produire un résumé Markdown des constats et contre-mesures"
    )
    p.add_argument(
        "-o",
        "--output",
        type=Path,
        help="fichier Markdown (défaut : affiché à l'écran)",
    )
    p.add_argument(
        "--max",
        type=int,
        default=PROBE_MAX,
        help=f"adresses sondées par bloc (défaut : {PROBE_MAX})",
    )
    return parser


COMMANDS = {
    "identify": cmd_identify,
    "read": cmd_read,
    "write": cmd_write,
    "report": cmd_report,
}


def main(argv: list[str] | None = None) -> int:
    # Ctrl+C arrête toujours le script proprement, quelle que soit la façon de le lancer.
    signal.signal(signal.SIGINT, signal.default_int_handler)
    args = build_parser().parse_args(argv)
    setup_log(args.log)
    log.info("COMMANDE | %s", " ".join(sys.argv[1:] if argv is None else argv))
    client = None
    try:
        client = connect(args)
        COMMANDS[args.cmd](client, args)
    except AuditError as err:
        log.info("ERREUR | %s", str(err).splitlines()[0])
        print(f"Erreur : {err}", file=sys.stderr)
        return 1
    except ModbusException as err:
        log.info("ERREUR | %s", err)
        print(f"Erreur Modbus : {err}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nArrêt demandé.")
    finally:
        if client is not None:
            client.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
