"""Vérifie que Strata servira un modèle comme le dit sa fiche officielle (JOURNAL, entrée 296) :
la version du programme, et le préréglage tel que Strata l'exporte, comparé à sa copie du dépôt,
dans 02_ease/src/ease/moteurs/. Lancé par make strata (Flash-Next) et make strata-deepseek
(DeepSeek V4.1 Flash, depuis le 2026-10-30) avant tout plan.

    python3 09_outillage/scripts/verifier_strata.py              # Flash-Next, préréglage flash-next
    python3 09_outillage/scripts/verifier_strata.py deepseek41   # DeepSeek, préréglage deepseek41

Seuls comptent les champs qui changent ce que le moteur fait : l'identité du préréglage, ses choix,
ses réglages, l'issue de son réglage, le moteur et le modèle (leurs empreintes) pour Flash-Next ; le
préréglage de DeepSeek n'en porte pas, et sa garde compare la version de Strata et les choix du
préréglage de lancement (dont le chemin du modèle et du paquet), pas les fichiers eux-mêmes. Les
chemins du dossier personnel s'écrivent « ~ » des deux côtés. Un écart arrête make strata : un préréglage
modifié ou un Strata mis à jour demande une fiche nouvelle, et ses runs ne s'assemblent pas avec les
anciens (le préréglage est dans l'empreinte des deux déclarations de Flash-Next).

Bibliothèque standard seule.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any, cast

RACINE = Path(__file__).resolve().parents[2]
MOTEURS_DIR = RACINE / "02_ease" / "src" / "ease" / "moteurs"
MOTEURS: dict[str, dict[str, Any]] = {
    # Flash-Next, mesuré sous Strata 0.2.4.2 ; Strata est passé en 0.2.8 le 2026-10-30, et ce
    # préréglage demande une fiche nouvelle avant d'être resservi (JOURNAL, même jour).
    "flash-next": {
        "reference": MOTEURS_DIR / "strata_flash_next.json",
        "version": "0.2.4.2",
        "fiche": "strata_flash_next.md",
    },
    # DeepSeek : le réglage rapide n'a rien enregistré (aucun réglage plus rapide) ; ce qui compte est
    # le préréglage de lancement, ~/.config/strata/launch-presets/deepseek41.json, comparé champ à champ.
    "deepseek41": {
        "reference": MOTEURS_DIR / "strata_deepseek41.json",
        "version": "0.2.8",
        "fiche": "strata_deepseek41.md",
        "lancement": "~/.config/strata/launch-presets/deepseek41.json",
    },
}
CHAMPS_LANCEMENT = (
    ("name",),
    ("schema",),
    ("family",),
    ("model",),
    ("model_path",),
    ("dsv41_package",),
    ("context",),
    ("vision",),
    ("kv",),
    ("mtp",),
    ("drafting",),
    ("speed",),
    ("parallel",),
    ("gpus",),
    ("gpu_roles",),
    ("extra",),
    ("access",),
    ("port",),
    ("tune",),
    ("tuned_preset",),
)
"""Pour un préréglage de lancement : ses choix ; ni la clé, ni les dates d'usage."""
REFERENCE = MOTEURS["flash-next"]["reference"]
PRESET = "flash-next"
VERSION = MOTEURS["flash-next"]["version"]
CHAMPS = (
    ("id",),
    ("name",),
    ("schema",),
    ("choices",),
    ("settings",),
    ("tuner", "mode"),
    ("tuner", "outcome"),
    ("identity", "engine", "version"),
    ("identity", "engine", "build_id"),
    ("identity", "engine", "sha256"),
    ("identity", "model", "bytes"),
    ("identity", "model", "sha256_shard1"),
)
"""Ce que la comparaison regarde ; le reste (mesures, dates de vérification, état actif) varie seul."""


class StrataNonConforme(Exception):
    """Strata ne sert pas Flash-Next comme le dit sa fiche ; le message dit en quoi."""


def normaliser(valeur: object, maison: str = str(Path.home())) -> object:
    """Les chemins du dossier personnel, écrits « ~ », à toute profondeur."""
    if isinstance(valeur, str):
        return "~" + valeur[len(maison) :] if valeur.startswith(maison + "/") else valeur
    if isinstance(valeur, dict):
        return {k: normaliser(v, maison) for k, v in cast(dict[str, object], valeur).items()}
    if isinstance(valeur, list):
        return [normaliser(v, maison) for v in cast(list[object], valeur)]
    return valeur


def _champ(preset: dict[str, Any], chemin: tuple[str, ...]) -> object:
    valeur: object = preset
    for cle in chemin:
        valeur = cast(dict[str, object], valeur).get(cle) if isinstance(valeur, dict) else None
    return valeur


def ecarts(
    reference: dict[str, Any],
    vivant: dict[str, Any],
    maison: str = str(Path.home()),
    champs: tuple[tuple[str, ...], ...] = CHAMPS,
) -> list[str]:
    """Les champs qui diffèrent entre la copie du dépôt et le préréglage de Strata."""
    ref, viv = normaliser(reference, maison), normaliser(vivant, maison)
    return [
        ".".join(chemin)
        for chemin in champs
        if _champ(cast(dict[str, Any], ref), chemin) != _champ(cast(dict[str, Any], viv), chemin)
    ]


def deballer(donnees: object) -> dict[str, Any]:
    """Le préréglage, qu'il soit rendu tel quel ou enveloppé dans un seul champ."""
    if isinstance(donnees, dict):
        dico = cast(dict[str, Any], donnees)
        if "name" not in dico and len(dico) == 1:
            seul = next(iter(dico.values()))
            if isinstance(seul, dict):
                return cast(dict[str, Any], seul)
        return dico
    raise StrataNonConforme("Strata n'a pas rendu de préréglage lisible")


def verifier(strata: str = "strata", preset: str = PRESET) -> None:
    moteur = MOTEURS[preset]
    attendue = cast(str, moteur["version"])
    sortie = subprocess.run([strata, "--version"], capture_output=True, text=True, check=False)
    mots = sortie.stdout.split()
    version = mots[1] if len(mots) > 1 and mots[0] == "strata" else "?"
    if version != attendue:
        raise StrataNonConforme(f"Strata {version}, la fiche dit {attendue}")
    reference = cast(dict[str, Any], json.loads(Path(moteur["reference"]).read_text(encoding="utf-8")))
    if "lancement" in moteur:
        fichier = Path(cast(str, moteur["lancement"]).replace("~", str(Path.home()), 1))
        try:
            vivant = deballer(json.loads(fichier.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError) as erreur:
            raise StrataNonConforme(f"le préréglage de lancement {preset} ne se lit pas ({erreur})") from erreur
        differents = ecarts(reference, vivant, champs=CHAMPS_LANCEMENT)
        if differents:
            raise StrataNonConforme(f"le préréglage {preset} diffère de sa fiche : {', '.join(differents)}")
        return
    export = subprocess.run(
        [strata, "presets", "export", preset, "--output", "json"], capture_output=True, text=True, check=False
    )
    if export.returncode != 0:
        raise StrataNonConforme(f"le préréglage {preset} ne s'exporte pas : {export.stderr.strip()}")
    try:
        vivant = deballer(json.loads(export.stdout))
    except json.JSONDecodeError as erreur:
        raise StrataNonConforme(f"l'export du préréglage {preset} n'est pas du JSON ({erreur})") from erreur
    differents = ecarts(reference, vivant)
    if differents:
        raise StrataNonConforme(f"le préréglage {preset} diffère de sa fiche : {', '.join(differents)}")


def main(arguments: list[str] | None = None) -> int:
    args = sys.argv[1:] if arguments is None else arguments
    preset = args[0] if args else PRESET
    if preset not in MOTEURS:
        print(f"REFUS : moteur inconnu {preset} ; connus : {', '.join(MOTEURS)}.", file=sys.stderr)
        return 6
    fiche = MOTEURS[preset]["fiche"]
    try:
        verifier(preset=preset)
    except (StrataNonConforme, OSError) as erreur:
        print(f"REFUS : {erreur}. Fiche : 02_ease/src/ease/moteurs/{fiche}.", file=sys.stderr)
        return 6
    print(f"Strata {MOTEURS[preset]['version']} et le préréglage {preset} : conformes à la fiche.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
