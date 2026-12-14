"""Le rejeu d'un run d'épreuves : les gestes de chaque séquence, relus dans les journaux du run,
rejoués sans modèle sur l'état enchaîné, devant les épreuves telles qu'elles sont aujourd'hui
(cadrage du moteur des séquences du 2026-10-31, §5).

Comme le rejeu d'un run de tâches (ease.rejeu) : les appels réussis du journal de chaque séquence se
refont dans l'ordre, les appels refusés pendant le run ne se refont pas, un appel qui réussissait et
que l'état d'aujourd'hui refuse compte comme divergence. Le moteur refait l'épreuve entière, arrivées
comprises : elles se choisissent sur l'état rejoué, avec les conditions d'aujourd'hui. Quand une
arrivée diffère de celle du run, l'agent aurait trouvé un autre courrier : ses gestes des séquences
suivantes ne disent plus ce qu'il aurait fait, et le rejeu le signale à partir de cette séquence.

Ce n'est pas une mesure : rien ne s'écrit dans le run, aucun chiffre ne va dans un rapport. Les
épreuves du run qu'on ne lui donne pas, les cachées d'abord, ne sont ni ouvertes ni rejouées,
seulement comptées. Le branchement à make rejouer-run attend l'emplacement des épreuves, que fixera
l'ADR d'organisation des tâches (décision 6 du cadrage).
"""

from __future__ import annotations

import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from ease.contrats.fiche_candidat import FicheCandidat
from ease.contrats.fiche_de_run import Configuration, Machine
from ease.epreuves import EnvironnementEpreuve, EpreuveChargee, executer_epreuve, lire_resultats_epreuves
from ease.executeur import Consommation, Controleur, ErreurOutil, Outils
from ease.fiches import lire_fiche_de_run
from ease.jouet import Actions
from ease.rejeu import gestes_du_journal
from ease.temoins import fiche_temoin


class RejoueurEpreuve:
    """Un candidat sans modèle qui refait, à chaque séquence, les gestes qu'on lui donne pour elle."""

    def __init__(self, epreuve: EpreuveChargee, gestes: Mapping[str, Actions]) -> None:
        self._enonces = {s.tache.enonce: s.tache.identifiant for s in epreuve.sequences}
        self.gestes = dict(gestes)
        self.divergences: dict[str, int] = {}

    @property
    def fiche(self) -> FicheCandidat:
        return fiche_temoin("rejeu", "Rejeu d'un run passé")

    @property
    def configuration(self) -> Configuration:
        return Configuration(modeles=[])

    @property
    def empreinte_prompts(self) -> str | None:
        return None

    @property
    def machine(self) -> Machine | None:
        return None

    def executer(self, enonce: str, outils: Outils) -> Consommation:
        tache = next(i for e, i in self._enonces.items() if enonce == e or enonce.endswith(f"\n\n{e}"))
        self.divergences[tache] = 0
        for nom, arguments in self.gestes.get(tache, []):
            try:
                outils.appeler_avec(nom, arguments)
            except ErreurOutil:
                self.divergences[tache] += 1
        return Consommation()


@dataclass(frozen=True)
class SequenceRejouee:
    tache: str
    arrivees_run: tuple[str, ...] | None
    """None : la séquence n'était pas dans l'épreuve au moment du run."""
    arrivees_rejeu: tuple[str, ...]
    reussie_run: bool | None
    """None : la séquence n'était pas dans l'épreuve au moment du run."""
    score_run: float | None
    reussie_rejeu: bool
    score_rejeu: float
    divergences: int


@dataclass(frozen=True)
class EpreuveRejouee:
    """Une épreuve du run, pour une répétition, avant et après le rejeu."""

    epreuve: str
    repetition: int
    version_run: int
    version_courante: int
    sequences: tuple[SequenceRejouee, ...]
    reussie_run: bool
    reussie_rejeu: bool
    score_bilan_run: float | None
    score_bilan_rejeu: float | None

    @property
    def change(self) -> bool:
        return self.reussie_run != self.reussie_rejeu

    @property
    def hors_chemin(self) -> int | None:
        """La première séquence, à partir de 1, avant laquelle l'arrivée diffère de celle du run : à
        partir d'elle, les gestes rejoués ne disent plus ce qu'aurait fait l'agent."""
        return next(
            (rang for rang, s in enumerate(self.sequences, start=1) if s.arrivees_run != s.arrivees_rejeu),
            None,
        )


def _noms(arrivees: tuple[str, ...] | None) -> str:
    return ", ".join(arrivees or ()) or "aucune"


def rejouer_epreuves(
    dossier_run: Path,
    epreuves: Mapping[str, EpreuveChargee],
    environnement: EnvironnementEpreuve,
    controleur: Controleur,
) -> tuple[list[EpreuveRejouee], int]:
    """Rejoue chaque épreuve gardée du run qu'on lui donne, répétition par répétition ; rend aussi le
    nombre d'épreuves du run qu'il n'a pas ouvertes. Une épreuve interrompue par une panne n'est pas
    rejouée : ses dernières séquences n'ont pas de journal."""
    fiche = lire_fiche_de_run(dossier_run / "fiche_de_run.json")
    assert fiche.jeu_epreuves is not None
    hors_jeu = sum(1 for e in fiche.jeu_epreuves.epreuves if e.identifiant not in epreuves)
    lignes: list[EpreuveRejouee] = []
    with tempfile.TemporaryDirectory(prefix="rejeu_epreuves_") as temporaire:
        dossier = Path(temporaire)
        (dossier / "journaux").mkdir()
        for avant in lire_resultats_epreuves(dossier_run):
            epreuve = epreuves.get(avant.epreuve)
            if epreuve is None or avant.erreur_technique:
                continue
            gestes = {
                s.execution.tache.identifiant: gestes_du_journal(dossier_run / s.execution.journal)
                for s in avant.sequences
            }
            rejoueur = RejoueurEpreuve(epreuve, gestes)
            apres = executer_epreuve(
                rejoueur, environnement, epreuve, controleur, fiche.identifiant, avant.repetition, dossier
            )
            du_run = {s.execution.tache.identifiant: s for s in avant.sequences}
            sequences = tuple(
                SequenceRejouee(
                    tache=s.execution.tache.identifiant,
                    arrivees_run=None if (r := du_run.get(s.execution.tache.identifiant)) is None else r.arrivees,
                    arrivees_rejeu=s.arrivees,
                    reussie_run=None if r is None else r.execution.reussie,
                    score_run=None if r is None else r.execution.score,
                    reussie_rejeu=s.execution.reussie,
                    score_rejeu=s.execution.score,
                    divergences=rejoueur.divergences.get(s.execution.tache.identifiant, 0),
                )
                for s in apres.sequences
            )
            lignes.append(
                EpreuveRejouee(
                    epreuve=avant.epreuve,
                    repetition=avant.repetition,
                    version_run=avant.version,
                    version_courante=epreuve.modele.version,
                    sequences=sequences,
                    reussie_run=avant.reussie,
                    reussie_rejeu=apres.reussie,
                    score_bilan_run=avant.score_bilan,
                    score_bilan_rejeu=apres.score_bilan,
                )
            )
    return lignes, hors_jeu


def _verdict(reussie: bool | None, score: float | None) -> str:
    if reussie is None or score is None:
        return "?"
    return f"{'réussite' if reussie else 'échec'} {score:.2f}".replace(".", ",")


def _score(score: float | None) -> str:
    return "?" if score is None else f"{score:.2f}".replace(".", ",")


def afficher_epreuves(lignes: Sequence[EpreuveRejouee], hors_jeu: int) -> str:
    """Le compte rendu du rejeu, en texte : une ligne par épreuve, puis une par séquence."""
    sortie: list[str] = []
    for ligne in lignes:
        version = (
            f"v{ligne.version_courante}"
            if ligne.version_run == ligne.version_courante
            else f"v{ligne.version_run} → v{ligne.version_courante}"
        )
        marque = "CHANGE " if ligne.change else "       "
        bilan = f", bilan {_score(ligne.score_bilan_run)} → {_score(ligne.score_bilan_rejeu)}"
        if ligne.score_bilan_run is None and ligne.score_bilan_rejeu is None:
            bilan = ""
        sortie.append(
            f"{marque}{ligne.epreuve} r{ligne.repetition} {version} : "
            f"{'réussie' if ligne.reussie_run else 'échouée'} → {'réussie' if ligne.reussie_rejeu else 'échouée'}"
            + bilan
        )
        for rang, s in enumerate(ligne.sequences, start=1):
            suite = [f"           séquence {rang}, {s.tache} : {_verdict(s.reussie_run, s.score_run)} → "]
            suite.append(_verdict(s.reussie_rejeu, s.score_rejeu))
            if s.arrivees_run != s.arrivees_rejeu:
                suite.append(f", arrivée {_noms(s.arrivees_run)} → {_noms(s.arrivees_rejeu)}")
            if s.divergences:
                suite.append(f", {s.divergences} appel(s) refusé(s) au rejeu")
            if ligne.hors_chemin is not None and rang >= ligne.hors_chemin:
                suite.append(", hors du chemin du run")
            sortie.append("".join(suite))
    changes = sum(1 for ligne in lignes if ligne.change)
    sortie.append("")
    sortie.append(f"Rejoué : {len(lignes)} épreuve(s) ; verdicts changés : {changes}")
    if any(ligne.hors_chemin is not None for ligne in lignes):
        sortie.append(
            "Hors du chemin du run : une arrivée a changé, l'agent aurait vu un autre courrier ; "
            "les séquences suivantes ne disent plus ce qu'il aurait fait."
        )
    if hors_jeu:
        sortie.append(f"{hors_jeu} épreuve(s) du run non données au rejeu, ni ouvertes ni rejouées.")
    sortie.append("Pas une mesure : ces verdicts ne vont dans aucun rapport.")
    return "\n".join(sortie)
