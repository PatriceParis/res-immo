"""L'image « pas de photo » d'une agence n'est pas la photo d'un bien.

Le 8 décembre 2026, l'audit a ouvert une famille nouvelle — « photo publiée
différente de la photo affichée » — sur une maison de Dun-sur-Auron chez La
Petite Agence. Le site montrait, en guise de photo,
`https://www.lapetite-agence.com/images/no_bien.png` : le dessin que l'agence
sert quand elle n'a rien à montrer. Une seconde fiche, chez Lacomblez
Immobilier, publiait et affichait le même genre d'image.

Le repérage par répétition (voir `chargement._photos_de_mobilier`) avait bien
écarté `no_bien.jpg`, servi à des dizaines d'annonces ; mais la variante
`.png`, logée à une autre adresse, n'apparaissait que sur une ou deux fiches —
sous le seuil. Le nom, lui, ne laisse aucun doute : c'est l'aveu qu'il n'y a
pas de photo. Mieux vaut alors l'illustration de repli du site, qui ne
prétend rien.

Ces tests tiennent les deux sens : l'image de remplacement est écartée, à la
collecte comme au chargement ; une vraie photo dont le nom contient « photo »
ou « bien » ne l'est pas.
"""

import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))

from app.chargement import _photos_de_mobilier, photo_retenue  # noqa: E402
from app.extraction import RE_IMG_HABILLAGE  # noqa: E402

REMPLACEMENT = "https://www.lapetite-agence.com/images/no_bien.png"
VRAIE = ("https://lapetite-agence.staticlbi.com/original/images/biens/58/"
         "fc18ceb1c62de3eccf24021c8e5fb7c2/photo_143854d61654c6ceb0ffe194b6592b1c.jpg")


@pytest.mark.parametrize("url", [
    REMPLACEMENT,
    "https://lapetite-agence.staticlbi.com/1200xauto/images/no_bien.jpg",
    "https://www.lacomblezimmobilier.com/images/no_bien.png",
    "https://agence.fr/img/nophoto.gif",
    "https://agence.fr/img/no-photo.jpg",
    "https://agence.fr/img/NO_IMAGE.png",
    "https://agence.fr/assets/sans-photo.jpg",
    "https://agence.fr/assets/image-non-disponible.jpg",
])
def test_l_image_de_remplacement_est_reconnue(url):
    assert RE_IMG_HABILLAGE.search(url)


@pytest.mark.parametrize("url", [
    VRAIE,
    "https://agence.fr/biens/1234/photo-facade.jpg",
    "https://agence.fr/photos/casino_photo.jpg",
    "https://agence.fr/photos/piano-bien-accorde.jpg",
    "https://agence.fr/photos/domino_image.jpg",
    "https://agence.fr/annonces/nobel-12.jpg",
])
def test_une_vraie_photo_n_est_pas_prise_pour_un_remplacement(url):
    assert not RE_IMG_HABILLAGE.search(url)


def test_le_chargement_prefere_le_repli_a_l_image_de_remplacement():
    """Le cas de Dun-sur-Auron : rien de publié, et la seule candidate qui
    ne soit pas du mobilier est le dessin « pas de photo »."""
    annonce = {"id": "dun", "photo": None, "photos": [REMPLACEMENT]}
    assert photo_retenue(annonce, set()) is None


def test_une_image_de_remplacement_publiee_cede_sa_place():
    """Le cas de Lacomblez : l'image de remplacement avait été publiée. S'il
    existe une vraie photo derrière, c'est elle qu'on montre."""
    maison = "https://www.lacomblezimmobilier.com/biens/77/maison.jpg"
    annonce = {"id": "l", "photo": REMPLACEMENT, "photos": [REMPLACEMENT, maison]}
    assert photo_retenue(annonce, set()) == maison


def test_le_mobilier_reste_ecarte_comme_avant():
    """La nouvelle règle s'ajoute à la répétition, elle ne la remplace pas."""
    bandeau = "https://lor.fr/img/bandeau.jpg"
    corpus = [{"id": c, "agence": "LOR", "photo": bandeau,
               "photos": [bandeau, f"https://lor.fr/img/maison-{c}.jpg"]}
              for c in "ab"]
    mobilier = _photos_de_mobilier(corpus)
    assert photo_retenue(corpus[0], mobilier) == "https://lor.fr/img/maison-a.jpg"
