"""Les chiffres des épreuves de synthèse pour le constat (cadrage du moteur des séquences, §9.3,
validé par Alexandre le 2026-10-31).

Une partie à elle, après la batterie, jamais fondue dans ses chiffres. Le chiffre principal, par
candidat : les heures faites justes sur les heures des épreuves cachées, avec sa marge, bootstrap à
deux niveaux comme les tâches (épreuves tirées avec remise, puis essais dans chacune). Les heures
pèsent : une journée compte plus qu'une affaire. À côté : les essais entièrement réussis, le coût par
heure juste, la durée réelle face aux heures de grille, les fautes graves des séquences (à part,
D7), les pannes et leur coût. Les épreuves cachées ne se nomment jamais (« affaire 1 de
Calorelle ») ; les exemples publics se lisent à part, hors des totaux.

Le branchement au rapport HTML et à make mesure attend l'emplacement des épreuves (ADR) : ce module
calcule, sur des épreuves et des essais qu'on lui donne.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from ease.epreuves import EpreuveChargee, ResultatEpreuve, noter_epreuve
from ease.gravite import BilanGrave, Gravite, bilan_grave
from ease.rapport import bootstrap

FORMES = {"affaire": "affaire", "journee": "journée"}


@dataclass(frozen=True)
class EpreuveMesuree:
    """Une épreuve, les heures de grille de ses séquences, et les essais d'un candidat sur elle."""

    epreuve: EpreuveChargee
    heures: Mapping[str, float]
    essais: tuple[ResultatEpreuve, ...]
    cachee: bool

    def __post_init__(self) -> None:
        if sorted(self.heures) != sorted(s.tache.identifiant for s in self.epreuve.sequences):
            raise ValueError(f"{self.epreuve.identifiant} : des heures de grille par séquence, ni plus ni moins")
        if any(e.epreuve != self.epreuve.identifiant or e.erreur_technique for e in self.essais):
            raise ValueError(f"{self.epreuve.identifiant} : des essais de cette épreuve, sans panne")

    def justes(self) -> list[tuple[float, float]]:
        """Pour chaque essai, ses heures faites justes et les heures de l'épreuve."""
        return [(n.heures_justes, n.heures) for n in (noter_epreuve(e, self.heures) for e in self.essais)]


@dataclass(frozen=True)
class BilanEpreuves:
    epreuves: int
    essais: int
    heures_justes: float
    """Par épreuve, la moyenne de ses essais ; sommées sur les épreuves."""
    heures: float
    intervalle: tuple[float, float]
    """La marge à 95 % de la part faite juste."""
    reussis: int
    cout_par_heure_juste: float | None
    """None si un coût manque, ou si aucune heure n'est juste."""
    heures_reelles: float
    """La durée réelle des essais, par épreuve en moyenne, sommée : à lire face aux heures de grille."""
    graves: BilanGrave | None

    @property
    def part(self) -> float:
        return self.heures_justes / self.heures


def _part(essais: list[tuple[float, float]]) -> float:
    return math.fsum(j for j, _ in essais) / math.fsum(h for _, h in essais)


def bilan_epreuves(mesurees: Sequence[EpreuveMesuree], gravite: Gravite | None = None) -> BilanEpreuves:
    """Les chiffres d'un candidat sur des épreuves ; chacune doit avoir au moins un essai."""
    if not mesurees or any(not m.essais for m in mesurees):
        raise ValueError("des épreuves, chacune avec au moins un essai")
    groupes = [m.justes() for m in mesurees]
    justes = math.fsum(math.fsum(j for j, _ in g) / len(g) for g in groupes)
    heures = math.fsum(math.fsum(h for _, h in g) / len(g) for g in groupes)
    essais = [e for m in mesurees for e in m.essais]
    couts = [s.execution.cout_dollars for e in essais for s in e.sequences]
    connus = [c for c in couts if not isinstance(c, str)]
    toutes_justes = math.fsum(j for g in groupes for j, _ in g)
    cout = math.fsum(connus) / toutes_justes if len(connus) == len(couts) and toutes_justes > 0 else None
    reelles = math.fsum(
        math.fsum(s.execution.duree_secondes for e in m.essais for s in e.sequences) / len(m.essais) / 3600
        for m in mesurees
    )
    graves = None
    if gravite is not None:
        taches = {s.tache.identifiant: s.tache for m in mesurees for s in m.epreuve.sequences}
        executions = [(s.execution, taches[s.execution.tache.identifiant]) for e in essais for s in e.sequences]
        graves = bilan_grave(executions, gravite)
    return BilanEpreuves(
        epreuves=len(mesurees),
        essais=len(essais),
        heures_justes=justes,
        heures=heures,
        intervalle=bootstrap(groupes, _part),
        reussis=sum(e.reussie for e in essais),
        cout_par_heure_juste=cout,
        heures_reelles=reelles,
        graves=graves,
    )


def nom_affiche(mesuree: EpreuveMesuree, rang: int, nom_societe: Callable[[str], str]) -> str:
    """Le nom qu'une épreuve porte au rapport : le sien si elle est publique ; sinon sa forme, son
    rang dans la société et la société, rien qui dise son contenu."""
    if not mesuree.cachee:
        return mesuree.epreuve.identifiant
    return f"{FORMES[mesuree.epreuve.modele.forme]} {rang} de {nom_societe(mesuree.epreuve.societe)}"


def parties(mesurees: Sequence[EpreuveMesuree]) -> dict[str, list[EpreuveMesuree]]:
    """Les épreuves cachées, regroupées pour les lignes du rapport : par forme, puis par société."""
    groupes: dict[str, list[EpreuveMesuree]] = {}
    for m in mesurees:
        if m.cachee:
            groupes.setdefault(f"forme : {FORMES[m.epreuve.modele.forme]}", []).append(m)
    for m in mesurees:
        if m.cachee:
            groupes.setdefault(f"société : {m.epreuve.societe}", []).append(m)
    return groupes


def _heures(valeur: float) -> str:
    return f"{valeur:.1f}".replace(".", ",") + " h"


def _pourcent(valeur: float) -> str:
    return f"{valeur * 100:.0f} %"


def resume_epreuves(
    mesurees: Sequence[EpreuveMesuree],
    pannes: Sequence[ResultatEpreuve],
    nom_societe: Callable[[str], str] = str.capitalize,
) -> list[str]:
    """Le résumé texte d'un candidat sur les épreuves : le total des cachées, puis une ligne par
    épreuve, cachées sans leur nom, publiques à part, hors du total ; puis les pannes."""
    lignes: list[str] = []
    cachees = [m for m in mesurees if m.cachee]
    if cachees:
        b = bilan_epreuves(cachees)
        bas, haut = b.intervalle
        cout = "?" if b.cout_par_heure_juste is None else f"{b.cout_par_heure_juste:.2f}".replace(".", ",") + " $"
        lignes.append(
            f"Épreuves cachées : {_heures(b.heures_justes)} justes sur {_heures(b.heures)} ({_pourcent(b.part)}, "
            f"IC 95 % de {_pourcent(bas)} à {_pourcent(haut)}) ; {b.reussis}/{b.essais} essais réussis ; "
            f"{cout} par heure juste ; durée réelle {_heures(b.heures_reelles)}"
        )
    rangs: dict[tuple[str, str], int] = {}
    for m in mesurees:
        cle = (m.epreuve.societe, m.epreuve.modele.forme)
        rangs[cle] = rangs.get(cle, 0) + 1 if m.cachee else rangs.get(cle, 0)
        b = bilan_epreuves([m])
        hors = "" if m.cachee else ", exemple public, hors du total"
        lignes.append(
            f"  {nom_affiche(m, rangs[cle], nom_societe)} : {_heures(b.heures_justes)} sur {_heures(b.heures)}, "
            f"{b.reussis}/{b.essais} réussis{hors}"
        )
    if pannes:
        couts = [s.execution.cout_dollars for p in pannes for s in p.sequences]
        connus = [c for c in couts if not isinstance(c, str)]
        cout = "?" if len(connus) < len(couts) else f"{math.fsum(connus):.2f}".replace(".", ",") + " $"
        lignes.append(f"Pannes : {len(pannes)} essai(s) en panne, {cout} perdus, hors de la note")
    return lignes
