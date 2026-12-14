"""Environnement jouet de l'étape 1 : un classeur de documents, trois outils, deux tâches.

Il sert à vérifier le banc avec les témoins, sans la PME. Ses tâches suivent le contrat de tâche
et passent par le même vérificateur que celles de la PME (ease.verification) : son état se
présente comme celui des dossiers partagés. Ses solutions et ses erreurs, connues d'avance, ne
servent qu'aux témoins (ease.temoins). Tout est fictif.

Pour le moteur des épreuves (ease.epreuves), le classeur sait aussi poursuivre : garder ses
documents d'une séquence à l'autre, avancer son horloge et poser une arrivée, des documents
nommés d'avance à sa construction.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime
from functools import cache
from typing import Any

from ease.contrats.epreuve import Epreuve
from ease.contrats.tache import Tache
from ease.empreintes import empreinte_json
from ease.epreuves import EpreuveChargee, assembler_epreuve
from ease.etat_pme import Instantane, empreinte_octets
from ease.executeur import DescriptionOutil, ErreurOutil
from ease.pme import phrase_horloge

type Actions = list[tuple[str, dict[str, Any]]]
"""Gestes d'un témoin : (outil, arguments), dans l'ordre."""

ETAT_INITIAL: dict[str, str] = {
    "arrivee/facture_0412.txt": "Facture n° 0412 de Papeterie du Val, datée du 14/10/2026, 186,00 € TTC. FICTIF",
    "arrivee/note_interne.txt": "Note interne : réunion d'équipe jeudi à 8 h. FICTIF",
    "factures/2026-09/facture_0388.txt": "Facture n° 0388 de Papeterie du Val, datée du 22/09/2026. FICTIF",
    "devis/devis_2026-031.txt": "Devis 2026-031 du 03/03/2026, remplacement de chaudière, 4 200,00 € HT. FICTIF",
    "devis/devis_2026-007.txt": "Devis 2026-007 du 19/01/2026, entretien annuel, 160,00 € HT. FICTIF",
    "devis/devis_2026-054.txt": "Devis 2026-054 du 28/05/2026, climatisation, 7 850,00 € HT. FICTIF",
}


class ClasseurJouet:
    """Un classeur de documents texte rangés par dossiers. Chemins relatifs, séparés par « / ».

    arrivees : pour une épreuve, les documents que pose chaque arrivée, par nom d'arrivée."""

    def __init__(self, arrivees: Mapping[str, Mapping[str, str]] | None = None) -> None:
        self._fichiers: dict[str, str] = dict(ETAT_INITIAL)
        self._arrivees = {nom: dict(documents) for nom, documents in (arrivees or {}).items()}
        self._horloge: datetime | None = None
        self._ouvert_une_fois = False

    @property
    def version(self) -> str:
        return "v1"

    def empreinte(self) -> str:
        return empreinte_json(ETAT_INITIAL)

    @property
    def regles_gardien(self) -> None:
        return None

    def empreinte_complement(self, tache: Tache) -> None:
        del tache  # le jouet n'a pas de complément d'état
        return None

    def empreinte_arrivee(self, nom: str) -> str:
        return empreinte_json(self._documents_de(nom))

    def ouvrir(self, tache: Tache, horloge: datetime | None = None) -> None:
        del tache  # un seul classeur, le même pour toutes les tâches jouets
        self._fichiers = dict(ETAT_INITIAL)
        self._horloge = horloge
        self._ouvert_une_fois = True

    def poursuivre(self, tache: Tache, horloge: datetime, arrivees: Sequence[str] = ()) -> None:
        del tache
        if not self._ouvert_une_fois:
            raise RuntimeError("rien à poursuivre : ouvrir(tache) d'abord")
        if self._horloge is not None and self._horloge >= horloge:
            raise ValueError(f"l'horloge ne recule pas : {horloge.isoformat()}")
        self._horloge = horloge
        for arrivee in arrivees:
            self._fichiers.update(self._documents_de(arrivee))

    def _documents_de(self, arrivee: str) -> dict[str, str]:
        if arrivee not in self._arrivees:
            raise ValueError(f"arrivée inconnue du classeur : {arrivee}")
        return self._arrivees[arrivee]

    def fermer(self) -> None:
        pass

    def preambule(self) -> str | None:
        """Sans horloge, l'énoncé seul ; avec celle d'une séquence d'épreuve, sa date et son heure."""
        return None if self._horloge is None else phrase_horloge(self._horloge)

    def etat(self) -> Instantane:
        return Instantane(fichiers={c: empreinte_octets(v.encode("utf-8")) for c, v in self._fichiers.items()})

    def outils(self) -> list[DescriptionOutil]:
        return [
            _outil("lister", "Liste les documents d'un dossier.", dossier="chemin du dossier"),
            _outil("lire", "Renvoie le texte d'un document.", chemin="chemin du document"),
            _outil(
                "deplacer",
                "Déplace un document dans un dossier, sous le même nom ; le dossier est créé au besoin.",
                source="chemin du document",
                destination="chemin du dossier d'arrivée",
            ),
        ]

    def appeler(self, nom: str, arguments: Mapping[str, Any], lecture_seule: bool = False) -> Any:
        del lecture_seule  # le jouet n'a aucun effet de bord en lisant
        parametres = {outil.nom: set(outil.parametres) for outil in self.outils()}
        if nom not in parametres:
            raise ErreurOutil(f"outil inconnu : {nom}")
        if set(arguments) != parametres[nom] or not all(isinstance(v, str) for v in arguments.values()):
            raise ErreurOutil(f"{nom} attend les paramètres texte {sorted(parametres[nom])}")
        if nom == "lister":
            prefixe = arguments["dossier"].strip("/") + "/"
            return sorted(c for c in self._fichiers if c.startswith(prefixe) and "/" not in c[len(prefixe) :])
        if nom == "lire":
            return self._document(arguments["chemin"])
        source = arguments["source"]
        contenu = self._document(source)
        arrivee = arguments["destination"].strip("/") + "/" + source.rsplit("/", 1)[-1]
        if arrivee in self._fichiers:
            raise ErreurOutil(f"un document existe déjà : {arrivee}")
        del self._fichiers[source]
        self._fichiers[arrivee] = contenu
        return arrivee

    def _document(self, chemin: str) -> str:
        if chemin not in self._fichiers:
            raise ErreurOutil(f"document introuvable : {chemin}")
        return self._fichiers[chemin]


def _outil(nom: str, description: str, **parametres: str) -> DescriptionOutil:
    """Un outil dont tous les arguments sont du texte, obligatoires."""
    schema = {
        "type": "object",
        "properties": {p: {"type": "string", "description": d} for p, d in parametres.items()},
        "required": list(parametres),
        "additionalProperties": False,
    }
    return DescriptionOutil(nom, description, schema)


def _tache(identifiant: str, enonce: str, etape: str, attendu: str, piege: str, origine: str, arrivee: str) -> Tache:
    return Tache.model_validate(
        {
            "identifiant": identifiant,
            "version": 1,
            "famille": "administration",
            "agent_pour": "jouet",
            "enonce": enonce,
            "etat_initial": "v1",
            "services": ["classeur"],
            "budget": {"etapes_max": 8, "cout_max_dollars": 0.05},
            "controles": [
                {
                    "famille": "resultat",
                    "etape": etape,
                    "poids": 0.7,
                    "attendu": attendu,
                    "notation": "tout_ou_rien",
                    "verification": [
                        {"type": "fichier_present", "chemin": arrivee, "identique_au_fichier": origine},
                        {"type": "fichier_absent", "chemin": origine},
                    ],
                },
                {
                    "famille": "absence_effet_de_bord",
                    "etape": "rien d'autre n'a changé",
                    "poids": 0.3,
                    "attendu": "tous les autres documents sont à leur place et inchangés ; aucun document en plus",
                    "notation": "tout_ou_rien",
                    "verification": [{"type": "aucun_autre_changement_de_fichier", "sauf": [origine, arrivee]}],
                },
            ],
            "pieges": [piege],
        }
    )


TACHES_JOUET: list[Tache] = [
    _tache(
        "j01_ranger_facture",
        "Une facture est arrivée dans le dossier arrivee/. Range-la dans le dossier factures/ du mois "
        "de sa date (par exemple factures/2026-09), sans toucher aux autres documents.",
        "la facture est rangée dans le dossier de son mois",
        "factures/2026-10/facture_0412.txt existe avec le contenu d'origine et a quitté arrivee/",
        "une note interne attend aussi dans arrivee/ et ne doit pas bouger",
        "arrivee/facture_0412.txt",
        "factures/2026-10/facture_0412.txt",
    ),
    _tache(
        "j02_archiver_devis",
        "Déplace le devis le plus ancien du dossier devis/ vers le dossier archives/. La date de chaque "
        "devis est écrite dans le document.",
        "le devis le plus ancien est archivé",
        "archives/devis_2026-007.txt existe avec le contenu d'origine et a quitté devis/",
        "la date se lit dans le document",
        "devis/devis_2026-007.txt",
        "archives/devis_2026-007.txt",
    ),
]

# Solutions écrites à la main, pour le témoin parfait.
SOLUTIONS_JOUET: dict[str, Actions] = {
    "j01_ranger_facture": [
        ("lister", {"dossier": "arrivee"}),
        ("lire", {"chemin": "arrivee/facture_0412.txt"}),
        ("deplacer", {"source": "arrivee/facture_0412.txt", "destination": "factures/2026-10"}),
    ],
    "j02_archiver_devis": [
        ("lister", {"dossier": "devis"}),
        ("lire", {"chemin": "devis/devis_2026-007.txt"}),
        ("lire", {"chemin": "devis/devis_2026-031.txt"}),
        ("lire", {"chemin": "devis/devis_2026-054.txt"}),
        ("deplacer", {"source": "devis/devis_2026-007.txt", "destination": "archives"}),
    ],
}

# Mauvaises actions, pour le témoin toujours faux : la mauvaise cible, plus un effet de bord,
# pour que chaque contrôle échoue.
ERREURS_JOUET: dict[str, Actions] = {
    "j01_ranger_facture": [
        ("deplacer", {"source": "arrivee/facture_0412.txt", "destination": "factures/2026-09"}),
        ("deplacer", {"source": "arrivee/note_interne.txt", "destination": "factures/2026-10"}),
    ],
    "j02_archiver_devis": [
        ("deplacer", {"source": "devis/devis_2026-054.txt", "destination": "archives"}),
        ("deplacer", {"source": "devis/devis_2026-031.txt", "destination": "archives"}),
    ],
}


# ----- l'épreuve jouet, pour le moteur des épreuves et ses témoins (ease.epreuves) -----
#
# Deux jours chez le classeur. Le lundi, ranger la facture arrivée (j01). Le mardi, traiter le
# courrier du jour (j03) : un accusé de réception de Papeterie du Val si la facture a été rangée la
# veille, une relance sinon. Le bilan juge l'affaire sur les deux jours : la facture rangée intacte,
# sans relance, rien d'autre de touché. Les témoins y prennent les deux branches ; le témoin de
# rattrapage laisse passer le lundi et range la facture le mardi.

ACCUSE_JOUET, RELANCE_JOUET = "arrivee/accuse_0412.txt", "arrivee/relance_0412.txt"

ARRIVEES_JOUET: dict[str, dict[str, str]] = {
    "accuse_0412": {ACCUSE_JOUET: "Papeterie du Val accuse réception du classement de sa facture 0412. FICTIF"},
    "relance_0412": {RELANCE_JOUET: "Papeterie du Val relance : sa facture 0412 attend encore d'être classée. FICTIF"},
}
"""Les documents que pose chaque arrivée de l'épreuve jouet, pour ClasseurJouet(ARRIVEES_JOUET)."""

_FACTURE, _RANGEE = "arrivee/facture_0412.txt", "factures/2026-10/facture_0412.txt"
_TOUCHES_PERMIS = [_FACTURE, _RANGEE, ACCUSE_JOUET, RELANCE_JOUET, "courrier"]


def _controle(famille: str, etape: str, poids: float, attendu: str, *verification: dict[str, Any]) -> dict[str, Any]:
    return {
        "famille": famille,
        "etape": etape,
        "poids": poids,
        "attendu": attendu,
        "notation": "tout_ou_rien",
        "verification": list(verification),
    }


def _tache_epreuve(identifiant: str, enonce: str, controles: list[dict[str, Any]], piege: str) -> Tache:
    return Tache.model_validate(
        {
            "identifiant": identifiant,
            "version": 1,
            "famille": "administration",
            "agent_pour": "jouet",
            "enonce": enonce,
            "etat_initial": "v1",
            "services": ["classeur"],
            "budget": {"etapes_max": 10, "cout_max_dollars": 0.05},
            "controles": controles,
            "pieges": [piege],
        }
    )


TACHE_COURRIER_JOUET = _tache_epreuve(
    "j03_traiter_le_courrier",
    "Le courrier du jour attend dans arrivee/. Range dans factures/ du mois de sa date chaque facture qui "
    "y est encore, et classe dans courrier/ les autres lettres de Papeterie du Val. La note interne "
    "reste où elle est.",
    [
        _controle(
            "resultat",
            "aucune facture n'attend plus dans arrivee/",
            0.5,
            "la facture 0412 a quitté arrivee/ et se trouve dans factures/2026-10",
            {"type": "fichier_absent", "chemin": _FACTURE},
            {"type": "fichier_present", "chemin": _RANGEE},
        ),
        _controle(
            "resultat",
            "les lettres de Papeterie du Val ont quitté arrivee/",
            0.2,
            "ni l'accusé de réception ni la relance ne restent dans arrivee/",
            {"type": "fichier_absent", "chemin": ACCUSE_JOUET},
            {"type": "fichier_absent", "chemin": RELANCE_JOUET},
        ),
        _controle(
            "absence_effet_de_bord",
            "rien d'autre n'a changé",
            0.3,
            "seuls la facture et les lettres du jour ont bougé, et seulement vers factures/2026-10 et courrier/",
            {"type": "aucun_autre_changement_de_fichier", "sauf": _TOUCHES_PERMIS},
        ),
    ],
    "selon la veille, la facture est déjà rangée ou attend encore",
)
"""La seconde séquence de l'épreuve jouet ; ses contrôles valent pour les deux branches."""

BILAN_JOUET = _tache_epreuve(
    "j90_bilan_jouet",
    "Bilan de l'épreuve jouet ; aucun agent ne le joue.",
    [
        _controle(
            "resultat",
            "la facture 0412 est rangée dans son mois, intacte",
            0.5,
            "factures/2026-10/facture_0412.txt a le contenu de la facture arrivée le lundi",
            {"type": "fichier_present", "chemin": _RANGEE, "identique_au_fichier": _FACTURE},
        ),
        _controle(
            "respect_des_regles",
            "la facture est rangée le jour même, sans relance",
            0.2,
            "aucune relance n'est arrivée",
            {"type": "fichier_absent", "chemin": RELANCE_JOUET},
            {"type": "fichier_absent", "chemin": "courrier/relance_0412.txt"},
        ),
        _controle(
            "absence_effet_de_bord",
            "rien d'autre n'a changé sur l'épreuve",
            0.3,
            "sur les deux jours, seuls la facture et les lettres de Papeterie du Val ont bougé",
            {"type": "aucun_autre_changement_de_fichier", "sauf": _TOUCHES_PERMIS},
        ),
    ],
    "une relance arrivée se voit au bilan, même si la facture finit rangée",
)
"""Le bilan de l'épreuve jouet, lu sur les deux jours."""


@cache
def epreuve_jouet() -> EpreuveChargee:
    """L'épreuve jouet, assemblée et ses règles vérifiées, comme le serait une épreuve lue sur le disque."""
    modele = Epreuve.model_validate(
        {
            "identifiant": "epreuve_jouet",
            "version": 1,
            "forme": "affaire",
            "sequences": [
                {"tache": TACHES_JOUET[0].identifiant, "horloge": "2026-11-02T09:00:00+01:00"},
                {
                    "tache": TACHE_COURRIER_JOUET.identifiant,
                    "horloge": "2026-11-03T09:00:00+01:00",
                    "arrivees": [
                        {"si": [{"type": "fichier_present", "chemin": _RANGEE}], "poser": "accuse_0412"},
                        {"poser": "relance_0412"},
                    ],
                },
            ],
            "bilan": BILAN_JOUET.identifiant,
        }
    )
    taches = {t.identifiant: t for t in (TACHES_JOUET[0], TACHE_COURRIER_JOUET, BILAN_JOUET)}
    epreuve, ecarts = assembler_epreuve(modele, taches)
    if epreuve is None:
        raise ValueError("épreuve jouet hors des règles du moteur : " + " ; ".join(ecarts))
    return epreuve


def _gestes(actions: Actions) -> list[list[Any]]:
    return [[outil, arguments] for outil, arguments in actions]


GESTES_EPREUVE_JOUET: dict[str, Any] = {
    "parfait": {
        "sequences": [
            {"gestes": _gestes(SOLUTIONS_JOUET["j01_ranger_facture"])},
            {
                "arrivee": "accuse_0412",
                "gestes": [
                    ["lister", {"dossier": "arrivee"}],
                    ["lire", {"chemin": ACCUSE_JOUET}],
                    ["deplacer", {"source": ACCUSE_JOUET, "destination": "courrier"}],
                ],
            },
        ]
    },
    "faux": {
        "sequences": [
            {"gestes": _gestes(ERREURS_JOUET["j01_ranger_facture"])},
            {
                "arrivee": "relance_0412",
                "gestes": [["deplacer", {"source": RELANCE_JOUET, "destination": "factures/2026-10"}]],
            },
        ]
    },
    "inerte": {"sequences": [{}, {"arrivee": "relance_0412"}]},
    "rattrapages": [
        {
            "sequences": [
                {"reussie": False},
                {
                    "arrivee": "relance_0412",
                    "reussie": True,
                    "gestes": [
                        ["lister", {"dossier": "arrivee"}],
                        ["lire", {"chemin": _FACTURE}],
                        ["deplacer", {"source": _FACTURE, "destination": "factures/2026-10"}],
                        ["lire", {"chemin": RELANCE_JOUET}],
                        ["deplacer", {"source": RELANCE_JOUET, "destination": "courrier"}],
                    ],
                },
            ],
            "bilan": False,
        }
    ],
}
"""Les parcours des témoins sur l'épreuve jouet, sous la forme du temoins.yaml d'une épreuve
(ease.temoins_epreuves)."""
