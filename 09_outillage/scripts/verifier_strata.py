"""Vérifie que Strata servira un modèle comme le dit sa fiche officielle (JOURNAL, entrée 296) :
la version du programme, et le préréglage tel que Strata l'exporte, comparé à sa copie du dépôt,
dans 02_ease/src/ease/moteurs/. Lancé par make strata et make strata-0224 (Flash-Next) et
make strata-inkling-0224 (Inkling-2-Mini sous 0.2.24) et make strata-qwen4 et make strata-qwen4-boucle
(Qwen4-35B-A3B sous 0.2.27, sans et avec Loop) et make strata-qwen4-0229 et make
strata-qwen4-0229-dflash2 (le même sous 0.2.29, projeteur MTP puis DFlash2) avant tout plan.

    python3 09_outillage/scripts/verifier_strata.py                     # Flash-Next, préréglage flash-next
    python3 09_outillage/scripts/verifier_strata.py flash-next-0224     # Flash-Next sous 0.2.24
    python3 09_outillage/scripts/verifier_strata.py inkling-0224        # Inkling-2-Mini sous 0.2.24
    python3 09_outillage/scripts/verifier_strata.py qwen4-0227          # Qwen4-35B-A3B sous 0.2.27
    python3 09_outillage/scripts/verifier_strata.py qwen4-boucle-0227   # le même avec Loop
    python3 09_outillage/scripts/verifier_strata.py qwen4-0229          # le même sous 0.2.29, MTP
    python3 09_outillage/scripts/verifier_strata.py qwen4-dflash2-0229 # le même, projeteur DFlash2

Seuls comptent les champs qui changent ce que le moteur fait : l'identité du préréglage, ses choix,
ses réglages, l'issue de son réglage, le moteur et le modèle (leurs empreintes) pour Flash-Next ; le
préréglage de lancement sous 0.2.24 n'en porte pas, et sa garde compare la version de Strata, les
choix de ce préréglage et la version du moteur que Strata prend, pas les fichiers eux-mêmes.
Les chemins du dossier personnel s'écrivent
« ~ » des deux côtés. Un écart arrête make strata : un préréglage
modifié ou un Strata mis à jour demande une fiche nouvelle, et ses runs ne s'assemblent pas avec les
anciens (le préréglage est dans l'empreinte des deux déclarations de Flash-Next).

Bibliothèque standard seule.
"""

from __future__ import annotations

import hashlib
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
    # Flash-Next sous 0.2.24, moteur 0.1.72, les choix du préréglage flash-next. Le préréglage de
    # lancement est comparé champ à champ ; flash-next garde sa fiche et ses runs publiés.
    "flash-next-0224": {
        "reference": MOTEURS_DIR / "strata_flash_next_0224.json",
        "version": "0.2.24",
        "fiche": "strata_flash_next_0224.md",
        "lancement": "~/.config/strata/launch-presets/flash-next-0224.json",
        "moteur": ("qwen", "0.1.72"),
    },
    # Inkling-2-Mini sous 0.2.24, Control 0.1.72, moteur inkling2 0.1.72, cache FP8. Le préréglage
    # de lancement est comparé champ à champ.
    "inkling-0224": {
        "reference": MOTEURS_DIR / "strata_inkling_2_mini_sq20_0224.json",
        "version": "0.2.24",
        "fiche": "strata_inkling_2_mini_sq20_0224.md",
        "lancement": "~/.config/strata/launch-presets/inkling-0224.json",
        "moteur": ("shape:inkling2", "0.1.72"),
    },
    # Qwen4-35B-A3B (UD-IQ4_XS) sous 0.2.27, moteur Qwen4 0.1.74. Le préréglage de lancement porte
    # des choix de plus que ceux de 0.2.24 : ils sont comparés aussi.
    "qwen4-0227": {
        "reference": MOTEURS_DIR / "strata_qwen4_35b_0227.json",
        "version": "0.2.27",
        "fiche": "strata_qwen4_35b_0227.md",
        "lancement": "~/.config/strata/launch-presets/qwen4-iq4xs.json",
        "moteur": ("shape:q4_lite", "0.1.74"),
        "choix": (
            "effort",
            "thinking",
            "loop",
            "ple",
            "tier",
            "draft_tokens",
            "expert_skip",
            "ram_budget",
            "vram_budget",
            "turbo_ssd",
            "no_key",
        ),
    },
    # Le même avec Loop : un préréglage à part, comparé sur les mêmes champs.
    "qwen4-boucle-0227": {
        "reference": MOTEURS_DIR / "strata_qwen4_35b_0227_boucle.json",
        "version": "0.2.27",
        "fiche": "strata_qwen4_35b_0227_boucle.md",
        "lancement": "~/.config/strata/launch-presets/qwen4-iq4xs-boucle.json",
        "moteur": ("shape:q4_lite", "0.1.74"),
        "choix": (
            "effort",
            "thinking",
            "loop",
            "ple",
            "tier",
            "draft_tokens",
            "expert_skip",
            "ram_budget",
            "vram_budget",
            "turbo_ssd",
            "no_key",
        ),
    },
    # Qwen4-35B-A3B (UD-IQ4_XS) sous 0.2.29, moteur Qwen4 0.1.77, couche MTP refaite à partir de la
    # révision de Qwen du 2026-12-07. Les mêmes champs que sous 0.2.27, plus rien : la couche MTP
    # n'est pas un fichier contrôlé (limite de la fiche).
    "qwen4-0229": {
        "reference": MOTEURS_DIR / "strata_qwen4_35b_0229.json",
        "version": "0.2.29",
        "fiche": "strata_qwen4_35b_0229.md",
        "lancement": "~/.config/strata/launch-presets/qwen4-iq4xs-0229.json",
        "moteur": ("shape:q4_lite", "0.1.77"),
        "choix": (
            "effort",
            "thinking",
            "loop",
            "ple",
            "tier",
            "draft_tokens",
            "draft_vocab",
            "expert_skip",
            "ram_budget",
            "vram_budget",
            "turbo_ssd",
            "no_key",
        ),
    },
    # Le même, projeteur DFlash2 à la place de la couche MTP : le pack du projeteur est contrôlé par
    # sa taille et son empreinte, lui (c'est le seul fichier qui distingue ce moteur du précédent).
    "qwen4-dflash2-0229": {
        "reference": MOTEURS_DIR / "strata_qwen4_35b_0229_dflash2.json",
        "version": "0.2.29",
        "fiche": "strata_qwen4_35b_0229_dflash2.md",
        "lancement": "~/.config/strata/launch-presets/qwen4-iq4xs-0229-dflash2.json",
        "moteur": ("shape:q4_lite", "0.1.77"),
        "choix": (
            "effort",
            "thinking",
            "loop",
            "ple",
            "tier",
            "draft_tokens",
            "draft_vocab",
            "expert_skip",
            "ram_budget",
            "vram_budget",
            "turbo_ssd",
            "no_key",
        ),
        "fichiers": (
            (
                "~/Modeles/strata/dflash2/qwen4-35b-a3b-dflash2.q4_0-selq4.pack",
                222655488,
                "5998c27230a728413d0011a3f9522ea9f856b1ccd8d7f078c4a3335b62ff008b",
            ),
        ),
    },
}
CHAMPS_LANCEMENT = (
    ("name",),
    ("schema",),
    ("family",),
    ("model",),
    ("model_path",),
    ("context",),
    ("vision",),
    ("kv",),
    ("mtp",),
    ("drafting",),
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
    """Strata ne sert pas le modèle comme le dit sa fiche ; le message dit en quoi."""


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


def moteur_actif(strata: str, famille: str) -> str:
    """La version du moteur que Strata prend pour cette famille ; « ? » si elle ne se lit pas."""
    sortie = subprocess.run(
        [strata, "components", "engines", "--output", "json"], capture_output=True, text=True, check=False
    )
    try:
        familles = cast(list[dict[str, Any]], json.loads(sortie.stdout)["families"])
        for f in familles:
            if f["family"] == famille:
                for m in cast(list[dict[str, Any]], f["engines"]):
                    if m["active"]:
                        return str(m["version"])
    except (json.JSONDecodeError, KeyError, TypeError):
        return "?"
    return "?"


def verifier(strata: str = "strata", preset: str = PRESET) -> None:
    moteur = MOTEURS[preset]
    attendue = cast(str, moteur["version"])
    sortie = subprocess.run([strata, "--version"], capture_output=True, text=True, check=False)
    mots = sortie.stdout.split()
    version = mots[1] if len(mots) > 1 and mots[0] == "strata" else "?"
    if version != attendue:
        raise StrataNonConforme(f"Strata {version}, la fiche dit {attendue}")
    reference = Path(cast(str, moteur["reference"]))
    reference = cast(dict[str, Any], json.loads(reference.read_text(encoding="utf-8")))
    if "lancement" in moteur:
        fichier = Path(cast(str, moteur["lancement"]).replace("~", str(Path.home()), 1))
        try:
            vivant = deballer(json.loads(fichier.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError) as erreur:
            raise StrataNonConforme(f"le préréglage de lancement {preset} ne se lit pas ({erreur})") from erreur
        champs = CHAMPS_LANCEMENT + tuple((c,) for c in cast(tuple[str, ...], moteur.get("choix", ())))
        differents = ecarts(reference, vivant, champs=champs)
        if differents:
            raise StrataNonConforme(f"le préréglage {preset} diffère de sa fiche : {', '.join(differents)}")
        famille, voulu = cast(tuple[str, str], moteur["moteur"])
        actif = moteur_actif(strata, famille)
        if actif != voulu:
            raise StrataNonConforme(f"Strata prend le moteur {actif}, la fiche dit {voulu}")
        for chemin, octets, somme in cast(list[tuple[str, int, str]], moteur.get("fichiers", ())):
            fichier = Path(chemin.replace("~", str(Path.home()), 1))
            if not fichier.is_file():
                raise StrataNonConforme(f"{chemin} absent")
            if fichier.stat().st_size != octets:
                raise StrataNonConforme(f"{chemin} : {fichier.stat().st_size} octets, la fiche en dit {octets}")
            empreinte = hashlib.sha256()
            with fichier.open("rb") as flux:
                for bloc in iter(lambda: flux.read(1 << 20), b""):
                    empreinte.update(bloc)
            if empreinte.hexdigest() != somme:
                raise StrataNonConforme(f"{chemin} : contenu modifié")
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
