"""Une adresse sondée ne doit jamais pouvoir avaler le passage entier.

Les 28 et 29 décembre, la recherche des sites est morte deux fois au même
endroit — dix minutes après le début, la machine de GitHub coupée net
(« The runner has received a shutdown signal »), sans une ligne d'erreur du
script. Le lot était le même les deux jours : un passage tué ne committe pas
son journal, si bien que le suivant reprend les mêmes agences et retombe sur
la même adresse.

Or le sondage lisait chaque page en entier, sans plafond : `requests.get` sans
`stream` télécharge tout le corps, et son `timeout` ne borne que le silence
entre deux paquets, pas la durée totale. Un domaine générique deviné à partir
d'un nom (partners.com, honore.com…) qui sert un fichier énorme ou un flux sans
fin suffit à remplir la mémoire. Une page d'accueil d'agence pèse quelques
centaines de kilo-octets : au-delà, ce n'est plus elle qu'on lit.
"""

import importlib.util
import itertools
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))

_spec = importlib.util.spec_from_file_location(
    "resoudre_sites", RACINE / "scripts" / "resoudre_sites.py")
RESOLUTION = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(RESOLUTION)

MORCEAU = 64 * 1024


class PageFactice:
    """Une réponse dont on compte ce qui a été lu."""

    def __init__(self, morceaux, statut=200, encodage="utf-8"):
        self.status_code = statut
        self.encoding = encodage
        self._morceaux = morceaux
        self.lus = 0
        self.fermee = False

    def iter_content(self, taille=1):
        for morceau in self._morceaux:
            self.lus += len(morceau)
            yield morceau

    @property
    def text(self):
        raise AssertionError("la page a été lue en entier, sans plafond")

    def close(self):
        self.fermee = True


def agence(nom="CBF CONSEILS"):
    return {"nom": nom, "departement": "71", "source": "registre",
            "commune": "Chalon-Sur-Saone", "siret": None}


def _servir(monkeypatch, fabrique):
    pages = []

    def get(url, **options):
        page = fabrique()
        pages.append(page)
        return page

    monkeypatch.setattr(RESOLUTION.requests, "get", get)
    monkeypatch.setattr(RESOLUTION.time, "sleep", lambda s: None)
    return pages


def test_un_flux_sans_fin_est_coupe_au_plafond(monkeypatch):
    pages = _servir(monkeypatch,
                    lambda: PageFactice(itertools.repeat(b"x" * MORCEAU)))
    assert RESOLUTION.chercher_le_site(agence(), 0) is None
    assert pages, "aucune adresse n'a été sondée"
    for page in pages:
        assert page.lus <= RESOLUTION.OCTETS_PAR_PAGE + MORCEAU
        assert page.fermee


def test_une_page_qui_goutte_est_abandonnee(monkeypatch):
    """Le `timeout` de requests ne voit pas un serveur qui envoie un octet
    toutes les dix secondes : il faut une échéance pour la page entière."""
    horloge = itertools.count(0, 5)
    monkeypatch.setattr(RESOLUTION.time, "monotonic", lambda: next(horloge))
    pages = _servir(monkeypatch, lambda: PageFactice(itertools.repeat(b"x")))
    assert RESOLUTION.chercher_le_site(agence(), 0) is None
    for page in pages:
        assert page.lus <= RESOLUTION.SECONDES_PAR_PAGE // 5 + 2
        assert page.fermee


def test_une_vraie_page_d_agence_est_toujours_reconnue(monkeypatch):
    texte = "<html><title>CBF Conseils — Chalon</title>é</html>"
    _servir(monkeypatch, lambda: PageFactice([texte.encode("utf-8")]))
    vues = []

    def juger(agence_, page):
        vues.append(page)
        return "CBF Conseils" in page

    monkeypatch.setattr(RESOLUTION.domaines, "est_le_bon_site", juger)
    site = RESOLUTION.chercher_le_site(agence(), 0)
    assert site is not None
    assert vues[0] == texte


def test_l_encodage_annonce_par_le_serveur_est_respecte(monkeypatch):
    texte = "Agence de la Fée, Mâcon"
    _servir(monkeypatch, lambda: PageFactice([texte.encode("latin-1")],
                                             encodage="ISO-8859-1"))
    vues = []
    monkeypatch.setattr(RESOLUTION.domaines, "est_le_bon_site",
                        lambda a, page: vues.append(page) or False)
    RESOLUTION.chercher_le_site(agence(), 0)
    assert vues and vues[0] == texte


def test_une_erreur_http_ne_lit_pas_le_corps(monkeypatch):
    pages = _servir(monkeypatch, lambda: PageFactice(
        itertools.repeat(b"x" * MORCEAU), statut=404))
    assert RESOLUTION.chercher_le_site(agence(), 0) is None
    for page in pages:
        assert page.lus == 0
        assert page.fermee
