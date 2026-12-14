"""Le champ auteur des tâches et des épreuves (E21 ; ADR 0015, point 6 ; avancement de la v2, 2.9) :
qui a écrit, repris et relu, jamais donné à l'agent mesuré et jamais dans une empreinte."""

from __future__ import annotations

from dataclasses import replace

import pytest
from ease.contrats.epreuve import Auteur as AuteurEpreuve
from ease.contrats.tache import Auteur, Tache
from ease.epreuves import empreinte_epreuve
from ease.executeur import enonce_donne
from ease.jouet import epreuve_jouet
from ease.taches import donnees_empreinte, taches_du_jeu
from pydantic import ValidationError

AUTEUR = {"ecrite_par": "Claude (Opus 5.5)", "reprise_par": "GLM-5.3 Flash", "relue_par": ["Beam Free", "Alexandre"]}


def _tache() -> Tache:
    return taches_du_jeu("public")[0]


def test_une_tache_porte_son_auteur_et_le_contrat_refuse_le_reste() -> None:
    donnees = _tache().model_dump(mode="json", exclude_none=True)
    avec = Tache.model_validate(donnees | {"auteur": AUTEUR})
    assert avec.auteur == Auteur.model_validate(AUTEUR)
    assert Tache.model_validate(donnees | {"auteur": {"ecrite_par": "GLM-5.3 Flash"}}).auteur is not None
    for faux in ({"reprise_par": "GLM-5.3 Flash"}, AUTEUR | {"payee_par": "personne"}, {"ecrite_par": ""}):
        with pytest.raises(ValidationError):
            Tache.model_validate(donnees | {"auteur": faux})


def test_aucune_tache_d_avant_la_v2_n_a_d_auteur_et_les_empreintes_ne_changent_pas() -> None:
    tache = _tache()
    assert tache.auteur is None
    avec = tache.model_copy(update={"auteur": Auteur.model_validate(AUTEUR)})
    assert donnees_empreinte(avec) == donnees_empreinte(tache)
    assert "auteur" not in donnees_empreinte(tache)


def test_l_agent_ne_recoit_jamais_l_auteur() -> None:
    avec = _tache().model_copy(update={"auteur": Auteur.model_validate(AUTEUR)})
    donne = enonce_donne(avec.enonce, "Nous sommes le lundi 2 novembre 2026.")
    assert all(nom not in donne for nom in ("Claude", "GLM", "Beam", "auteur"))


def test_une_epreuve_porte_son_auteur_hors_de_son_empreinte() -> None:
    epreuve = epreuve_jouet()
    assert epreuve.modele.auteur is None
    modele = epreuve.modele.model_copy(update={"auteur": AuteurEpreuve.model_validate(AUTEUR)})
    assert empreinte_epreuve(replace(epreuve, modele=modele)) == empreinte_epreuve(epreuve)
