"""Contenu en liste de blocs (raisonnement actif, Mistral Large 4) : le texte du bloc text est la réponse."""

from typing import Any

from orchestrations.modele import texte_du_contenu, tour_vide

PENSEE: dict[str, Any] = {"type": "thinking", "thinking": [{"type": "text", "text": "je réfléchis"}]}


def reponse(contenu: object, appels: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    message: dict[str, Any] = {"role": "assistant", "content": contenu}
    if appels:
        message["tool_calls"] = appels
    return {"choices": [{"finish_reason": "stop", "message": message}]}


def test_une_chaine_blanche_reste_un_tour_vide() -> None:
    assert tour_vide(reponse("  "))


def test_une_liste_avec_un_bloc_text_non_vide_n_est_pas_un_tour_vide() -> None:
    contenu = [PENSEE, {"type": "text", "text": "Réponse finale."}]
    assert not tour_vide(reponse(contenu))
    assert texte_du_contenu(contenu) == "Réponse finale."


def test_une_liste_sans_bloc_text_reste_un_tour_vide() -> None:
    assert tour_vide(reponse([PENSEE]))


def test_une_liste_avec_un_bloc_text_blanc_reste_un_tour_vide() -> None:
    assert tour_vide(reponse([PENSEE, {"type": "text", "text": "  "}]))


def test_un_appel_d_outil_n_est_pas_un_tour_vide() -> None:
    assert not tour_vide(reponse([PENSEE], appels=[{"id": "1", "type": "function"}]))
