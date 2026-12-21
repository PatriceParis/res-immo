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


# --- les logos des réseaux partenaires ---------------------------------------
#
# Le 16 décembre 2026, une maison de Maison Ancienne du Bessin, servie sous
# deux adresses, s'affichait avec le logo Interkab (`…/images/modules/
# partners/interkab.png`) : ses vraies photos, partagées par les deux fiches,
# étaient prises pour du mobilier, et le logo du réseau restait seul. Le
# dossier `partners/` ne contient que des logos — FNAIM, SNPI, Interkab —
# près de deux mille occurrences dans les galeries, jamais une maison.

PARTENAIRE = ("https://www.maisonsanciennes.fr/vente/14-calvados/11-tour-en-bessin/"
              "1-maison/t6/788-maison/images/modules/partners/interkab.png")


@pytest.mark.parametrize("url", [
    PARTENAIRE,
    "https://www.agence.fr/vente/x/images/modules/partners/fnaim.png",
    "https://www.agence.fr/images/partenaires/snpi.jpg",
])
def test_un_logo_de_partenaire_est_de_l_habillage(url):
    assert RE_IMG_HABILLAGE.search(url)


@pytest.mark.parametrize("url", [
    "https://agence.fr/biens/1234/partner-house-facade.jpg",
    "https://agence.fr/photos/les-partenaires-du-village.jpg",
])
def test_partenaire_dans_un_nom_de_photo_n_est_pas_un_logo(url):
    """Seul le DOSSIER des partenaires est visé, pas le mot dans un nom."""
    assert not RE_IMG_HABILLAGE.search(url)


def test_le_chargement_ne_montre_pas_un_logo_de_partenaire():
    annonce = {"id": "bessin", "photo": None, "photos": [PARTENAIRE]}
    assert photo_retenue(annonce, set()) is None


# --- les badges servis à la racine de la fiche -------------------------------
#
# Chez Lacomblez, la galerie d'une maison sans photo réduite à
# `…/vente/-/maison/images/avis.png` (le badge « avis clients ») et
# `interkab.png`, logés HORS du dossier `partners/`. La répétition les
# écarte au chargement, mais pas toujours au passage de la collecte, qui ne
# voit que les annonces du jour : la fiche alternait d'un passage à l'autre
# entre « photo publiée » et « aucune », et l'audit le signalait à chaque
# fois. Le NOM du fichier suffit — mais lui seul : un domaine
# `avis-immobilier.fr` ou `fnaim-quelquechose.fr` ne doit rien perdre.

@pytest.mark.parametrize("url", [
    "https://www.lacomblezimmobilier.com/vente/-/maison/images/avis.png",
    "https://www.lacomblezimmobilier.com/vente/-/maison/images/interkab.png",
    "https://www.agence.fr/vente/x/images/fnaim.webp",
    "https://www.agence.fr/vente/x/images/snpi.png?v=3",
])
def test_un_badge_d_avis_ou_de_syndicat_est_de_l_habillage(url):
    assert RE_IMG_HABILLAGE.search(url)


@pytest.mark.parametrize("url", [
    "https://www.avis-immobilier.fr/biens/12/salon.jpg",
    "https://fnaim-normandie.fr/photos/maison-12.jpg",
    "https://agence.fr/biens/12/avis-de-valeur-facade.jpg",
])
def test_le_mot_dans_un_domaine_ou_un_nom_de_photo_ne_suffit_pas(url):
    assert not RE_IMG_HABILLAGE.search(url)
