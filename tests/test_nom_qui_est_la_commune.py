"""Le site d'une ville n'est jamais celui d'une agence.

Le 30 décembre 2026, la recherche des sites a rattaché « M.P. LA FLECHE »,
agence de La Flèche, au site de la mairie : lafleche.fr. Son seul mot
distinctif, « fleche », est aussi le nom de sa commune ; l'adresse devinée à
partir de ce nom est donc celle de la ville. La page de la mairie porte
forcément le nom et la commune, et un mot comme « vente » ou « logement » y
suffit pour le point de vocabulaire : trois points, le seuil. Même chose pour
« M.P. LAIGNE EN BELIN » et laigne-en-belin.fr.

Durcir la confirmation aurait coûté cher : 47 des 1 393 sites trouvés jusqu'ici
portent un nom fait de leur ville (honfleurimmobilier.com, dijon-immobilier.com…)
et sont de vraies agences. Ce qui distingue la mairie, c'est l'adresse elle-même :
le nom de la ville et rien d'autre. On ne la sonde plus.
"""

import importlib.util
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))

from app import domaines  # noqa: E402

_spec = importlib.util.spec_from_file_location(
    "resoudre_sites", RACINE / "scripts" / "resoudre_sites.py")
RESOLUTION = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(RESOLUTION)


def test_l_adresse_qui_n_est_que_la_ville_est_reconnue():
    assert domaines.est_le_site_de_la_commune("lafleche.fr", "La Fleche")
    assert domaines.est_le_site_de_la_commune("la-fleche.com", "La Flèche")
    assert domaines.est_le_site_de_la_commune("laigne-en-belin.fr",
                                              "Laigne-En-Belin")


def test_une_agence_qui_porte_le_nom_de_sa_ville_n_est_pas_confondue():
    assert not domaines.est_le_site_de_la_commune("honfleurimmobilier.com",
                                                  "Honfleur")
    assert not domaines.est_le_site_de_la_commune("dijon-immobilier.com", "Dijon")
    assert not domaines.est_le_site_de_la_commune("lafleche.fr", None)


def _sondees(monkeypatch, agence):
    urls = []

    def lire(url):
        urls.append(url)
        return 404, ""

    monkeypatch.setattr(RESOLUTION, "_lire_la_page", lire)
    monkeypatch.setattr(RESOLUTION.time, "sleep", lambda s: None)
    RESOLUTION.chercher_le_site(agence, 0)
    return urls


def test_la_mairie_n_est_pas_sondee(monkeypatch):
    agence = {"nom": "M.P. LA FLECHE", "commune": "La Fleche",
              "siret": "50155061000015", "departement": "72"}
    urls = _sondees(monkeypatch, agence)
    assert not any("lafleche." in u or "la-fleche." in u for u in urls)


def test_l_agence_au_nom_de_sa_ville_reste_sondee(monkeypatch):
    agence = {"nom": "HONFLEUR IMMOBILIER", "commune": "Honfleur",
              "siret": None, "departement": "14"}
    urls = _sondees(monkeypatch, agence)
    assert any("honfleurimmobilier." in u or "honfleur-immobilier." in u
               for u in urls)
