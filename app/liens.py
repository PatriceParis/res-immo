"""Un lien d'annonce mort est une promesse morte — et rien ne le voyait.

Le cas qui a tout déclenché : une maison de Saint-Bérain-sur-Dheune vendue
chez IAD, son lien redirigé, et sa fiche toujours servie chez nous. La règle
de sortie ne pouvait rien y faire : elle s'abstient sur les cibles tronquées,
et un département de six cents annonces parcouru cinquante par cinquante est
tronqué À CHAQUE passage. Un bien vendu d'un gros département ne serait donc
JAMAIS parti tout seul — l'abstention, correcte pour protéger les vivants,
immortalisait les morts.

Ce module juge un lien à partir de ce que le réseau a répondu ; il ne fait
aucun appel lui-même (scripts/verifier_liens.py s'en charge). Trois verdicts :

    vivant   la page répond, au même endroit, sans annoncer la vente
    vendu    la page répond mais dit « vendu » ou « sous compromis »
    mort     erreur HTTP, ou redirection vers une AUTRE page — le sort le
             plus courant d'une annonce retirée : renvoyer vers la liste

Une seule constatation ne suffit pas : un site peut tousser, une maintenance
peut répondre 404 une heure. C'est la philosophie d'ABSENCES_TOLEREES,
appliquée aux liens : deux constats, à deux passages distincts, avant de
retirer. Et un lien revenu vivant efface tout — le doute profite à l'annonce.
"""

from __future__ import annotations

import html
import re
from datetime import date, timedelta
from urllib.parse import urlparse

from .qualite import est_vendu

# Deux constats de mort, à deux passages distincts, avant le retrait.
CONSTATS_REQUIS = 2


def _chemin(url: str) -> str:
    morceaux = urlparse(url or "")
    return (morceaux.netloc.lower().removeprefix("www.")
            + (morceaux.path or "/").rstrip("/"))


# La page de LISTE servie à l'adresse même de l'annonce, sans redirection :
# IAD répond ainsi pour une annonce retirée — « 110 767 biens immobiliers à
# vendre - iad » sous « …/maison-vente-3-pieces-russange-68m2/r2104799 ».
# Le 14 novembre 2026, le vérificateur avait jugé vivantes 32 annonces IAD
# que le sitemap disait disparues ; deux sur trois ouvertes montraient cette
# page. Le titre suffit : aucune annonce ne s'intitule par un décompte du
# catalogue entier.
_TITRE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)
_TITRE_DE_LISTE = re.compile(
    r"^\s*\d[\d\s.\u00a0\u202f]*\s+biens?\s+immobiliers?\s+(?:à|a)\s+vendre\b", re.IGNORECASE)


def _titre(texte: str) -> str:
    trouve = _TITRE.search(texte or "")
    return html.unescape(trouve.group(1)).strip() if trouve else ""


def verdict(statut: int, url_demandee: str, url_finale: str,
            texte: str) -> tuple[str, str]:
    """(état, motif) pour une réponse observée.

    La redirection est jugée sur le CHEMIN : passer de http à https ou gagner
    une barre finale n'est pas déménager. Atterrir sur la page de recherche,
    si — c'est le sort le plus courant d'une annonce retirée.
    """
    if statut >= 400:
        return "mort", f"HTTP {statut}"
    if url_finale and _chemin(url_finale) != _chemin(url_demandee):
        return "mort", f"redirigé vers {url_finale[:90]}"
    if _TITRE_DE_LISTE.search(_titre(texte)):
        return "mort", "page de liste servie à l'adresse de l'annonce"
    if est_vendu({"texte": texte or ""}):
        return "vendu", "la page annonce la vente"
    return "vivant", ""


def noter(journal: dict, url: str, etat: str, jour: str, motif: str) -> None:
    """Reporte un constat dans le journal des liens morts.

    Un lien revenu vivant est INNOCENTÉ entièrement : garder un demi-constat
    ferait qu'une vraie panne d'un jour, des mois plus tard, achèverait une
    annonce parfaitement en ligne.
    """
    if etat == "vivant":
        journal.pop(url, None)
        return
    constat = journal.get(url) or {"constats": 0}
    # Deux passages du même jour ne font qu'un constat : la mort se confirme
    # dans la durée, pas en rappuyant sur le même bouton.
    if constat.get("dernier") == jour:
        constat["motif"] = motif
        journal[url] = constat
        return
    journal[url] = {"constats": int(constat.get("constats", 0)) + 1,
                    "dernier": jour, "motif": motif}


def morts_confirmes(journal: dict, seuil: int = CONSTATS_REQUIS) -> set:
    return {url for url, constat in (journal or {}).items()
            if int(constat.get("constats", 0)) >= seuil}


def sans_liens_morts(annonces: list[dict], journal: dict,
                     seuil: int = CONSTATS_REQUIS) -> tuple[list[dict], int]:
    """Écarte les annonces au lien mort confirmé. (gardées, retirées)."""
    morts = morts_confirmes(journal, seuil)
    if not morts:
        return annonces, 0
    gardees = [a for a in annonces if a.get("url") not in morts]
    return gardees, len(annonces) - len(gardees)


def _domaine(url: str) -> str:
    return urlparse(url or "").netloc.lower().removeprefix("www.")


# Une mention de vente qui se lit sur TOUTES les pages d'un site n'est plus
# une nouvelle du marché : c'est le site qui a changé. Le 30 novembre 2026,
# d'un passage à l'autre, plus aucune page Safti n'a été jugée vivante —
# 70 vivantes sur 132 le 29, aucune sur 131 le 30, aucune sur 201 le
# 2 décembre — et 127 annonces sont sorties au deuxième constat. Ouvertes le
# 2 décembre, elles étaient en ligne, à vendre, sans compromis : le code de
# la page Safti avait changé, et la règle lit le HTML brut. IAD, au même
# passage, gardait ses proportions (32 vivantes pour 58 « vendues ») : ce
# n'était pas le vérificateur qui déraillait, c'était un site.
#
# Même philosophie que PART_MAX_ABSENTES pour les sitemaps : un réseau ne
# vend pas tout en un jour. Sur un tel site, pour ce passage, la mention ne
# compte plus ; la page a répondu à sa propre adresse, elle est vivante.
# Le garde-fou ne fait que retenir des retraits — il n'en provoque aucun.
VENTE_PAGES_MIN = 20
VENTE_PART_MAX = 0.9


def domaines_ou_la_vente_ne_se_lit_plus(verdicts) -> set:
    """Domaines où la mention de vente n'est plus un signal, d'après les
    verdicts d'un passage — des couples (url, état).

    Ne comptent que les pages servies à leur propre adresse (vivantes ou
    « vendues ») : une redirection ou une erreur ne dit rien de la lecture
    du texte. Il en faut au moins VENTE_PAGES_MIN pour juger un site, et
    qu'au moins VENTE_PART_MAX d'entre elles se disent vendues.
    """
    servies: dict[str, int] = {}
    vendues: dict[str, int] = {}
    for url, etat in verdicts:
        if etat not in ("vivant", "vendu"):
            continue
        domaine = _domaine(url)
        servies[domaine] = servies.get(domaine, 0) + 1
        if etat == "vendu":
            vendues[domaine] = vendues.get(domaine, 0) + 1
    return {domaine for domaine, total in servies.items()
            if total >= VENTE_PAGES_MIN
            and vendues.get(domaine, 0) >= VENTE_PART_MAX * total}


# Le sitemap d'un réseau de mandataires, lu en entier, est la liste de ses
# annonces en ligne. Signalé le 12 novembre 2026 : une maison IAD de Charny,
# servie chez nous, renvoyait vers la liste de toutes les annonces IAD. Ni
# la collecte (revue le 17 octobre, son département étant tronqué à chaque
# passage) ni le vérificateur (9 408 liens servis jamais regardés, ~170 par
# jour) ne l'avaient revue. Or le collecteur lit déjà ce sitemap à chaque
# passage, en entier, pour choisir quoi visiter — il savait que la maison
# n'y était plus, et ne s'en servait pas.
MOTIF_SITEMAP = "absente du sitemap complet du réseau"
# Un sitemap qui perdrait d'un coup plus d'un cinquième des annonces connues
# du réseau est un sitemap malade, pas un réseau qui vend tout en un jour :
# on ne note rien.
PART_MAX_ABSENTES = 0.2
# Une annonce de réseau se reconnaît à son NUMÉRO, pas à son adresse. Safti
# range la même maison sous la commune de son choix, et en change :
# « …/belhomert-guehouville-28240/1559934 » devient « …/la-loupe-28240/
# 1559934 ». Comparer les chemins faisait de chaque déménagement une
# disparition. Mesuré le 13 novembre 2026 au premier passage de la règle :
# 834 annonces Safti notées absentes, dont 133 figuraient déjà au fichier sous
# une autre commune avec le même numéro ; sur un échantillon de quatre
# absentes, deux étaient en ligne. Le second constat les aurait retirées.
_NUMERO_D_ANNONCE = re.compile(r"/(r?\d{5,})/?$", re.IGNORECASE)


def _identite(url: str) -> str:
    """Le numéro d'annonce en fin d'adresse quand il y en a un, le chemin
    sinon : « safti.fr#1559934 », « iadfrance.fr#r2124994 »."""
    numero = _NUMERO_D_ANNONCE.search(urlparse(url or "").path)
    if numero:
        return f"{_domaine(url)}#{numero.group(1).lower()}"
    return _chemin(url)


def absentes_du_sitemap(connues, adresses, site: str, motif) -> list[str] | None:
    """Les annonces connues de ce réseau qui ne figurent plus au sitemap.

    `connues` : les URL du catalogue ; seules comptent celles du domaine du
    réseau et de la forme de ses annonces (`motif`). `adresses` : le sitemap
    ENTIÈREMENT lu — c'est à l'appelant de ne pas en passer un écourté. La
    comparaison se fait sur le chemin, comme pour une redirection : http,
    https ou une barre finale ne font pas deux annonces — et, quand l'adresse
    finit par un numéro d'annonce, sur ce numéro (voir `_identite`). None
    quand la part d'absentes dépasse PART_MAX_ABSENTES.
    """
    domaine = _domaine(site)
    presentes = {_identite(u) for u in adresses}
    du_reseau = [u for u in connues if _domaine(u) == domaine and motif.search(u)]
    absentes = [u for u in du_reseau if _identite(u) not in presentes]
    if du_reseau and len(absentes) > PART_MAX_ABSENTES * len(du_reseau):
        return None
    return absentes


# Ce que le vérificateur a OUVERT et trouvé vivant l'emporte, quelques jours,
# sur l'absence au sitemap. Sans quoi le sitemap renotait chaque jour une
# annonce que le vérificateur venait d'innocenter, et deux jours suffisaient
# à la retirer bien qu'en ligne. Le délai borne ce crédit : une annonce
# vendue depuis sort quand même, une semaine plus tard au pire.
VU_VIVANT_JOURS = 7


def sans_les_vues_vivantes(absentes: list[str], verifies: dict, journal: dict,
                           jour: str, jours: int = VU_VIVANT_JOURS) -> list[str]:
    """Les absentes, moins celles que le vérificateur a trouvées vivantes il y a
    moins de `jours` jours. Vivante veut dire vérifiée ET hors du journal des
    morts : un lien vérifié mort y figure, et ne gagne aucun crédit."""
    depuis = (date.fromisoformat(jour) - timedelta(days=jours)).isoformat()
    return [u for u in absentes
            if not ((verifies or {}).get(u, "") > depuis and u not in (journal or {}))]


def noter_sitemap(journal: dict, absentes: list[str], adresses, jour: str) -> int:
    """Reporte au journal des liens morts ce que le sitemap a montré.

    Une absence est un constat de mort comme un autre : deux, à deux jours
    distincts, et l'annonce sort (voir `noter`). Une annonce revenue au
    sitemap est innocentée — mais seulement des constats que le sitemap avait
    portés : une redirection observée par le vérificateur reste à sa charge.
    Renvoie le nombre d'annonces notées.
    """
    for url in absentes:
        noter(journal, url, "mort", jour, MOTIF_SITEMAP)
    presentes = {_identite(u) for u in adresses}
    for url in [u for u, c in journal.items()
                if c.get("motif") == MOTIF_SITEMAP and _identite(u) in presentes]:
        journal.pop(url)
    return len(absentes)


def reconstate_le(annonce: dict, verifies: dict, journal: dict | None = None) -> str:
    """La dernière fois qu'on a VU ce bien en ligne, par l'un ou l'autre œil.

    La collecte le voit en le relevant (`revue_le`). Le vérificateur le voit
    en ouvrant sa page et en la trouvant vivante — et c'est le SEUL œil qui
    reste sur les gros départements, tronqués à chaque passage, où la
    collecte n'atteint plus les mêmes annonces. Un lien au journal des morts
    n'est pas une reconstatation : il a été regardé, et c'est précisément ce
    qu'on y a vu qui est douteux.

    Une seule définition pour les deux usages — l'audit qui juge la
    fraîcheur (scripts/auditer.py) et la rotation qui choisit quoi regarder
    (ci-dessous). Écrites séparément, elles divergeraient, et l'une crierait
    à la péremption de ce que l'autre venait de regarder.
    """
    dates = [annonce.get("revue_le") or ""]
    url = annonce.get("url")
    if url and url not in (journal or {}):
        dates.append((verifies or {}).get(url, "") or "")
    return max(dates)


def ordre_de_verification(annonces: list[dict], verifies: dict,
                          journal: dict,
                          tentatives: dict | None = None) -> list[dict]:
    """Les suspects d'abord ; ensuite chaque domaine à proportion de sa taille.

    La priorité aux suspects ne change pas : sans elle, le second constat
    attendrait un tour complet de rotation — huit jours pour confirmer une
    mort déjà vue une fois. Avec elle, un bien vendu sort en deux passages.

    Ce qui change, c'est le départage des AUTRES. Il se faisait sur l'URL,
    faute de mieux — les jamais-vérifiés partagent tous la même date vide,
    et il fallait bien trancher. Trancher par ordre alphabétique revenait à
    servir les domaines dans l'ordre de leur nom :

        iadfrance.fr   2 549 annonces   855 vérifiées   34 %
        safti.fr       2 784 annonces     0 vérifiée     0 %

    Toute la fin de l'alphabet était à zéro, et la frontière tombait au
    milieu d'iadfrance — là où le budget s'était arrêté. Safti attendait au
    rang 2 388 sur 5 898.

    Ce n'était pas un retard, c'était une famine. Le catalogue absorbe ~170
    annonces par jour quand le passage en vérifie ~60 : la file des
    jamais-vérifiés s'allonge, et chaque nouvelle annonce d'un domaine mieux
    placé dans l'alphabet repasse devant celles qui attendaient. Safti
    n'attendait pas son tour, il ne l'aurait jamais eu — un mois après la
    mise en service, pas une de ses annonces n'avait été regardée.

    D'où le rang RELATIF : chaque annonce est placée selon sa position dans
    son domaine, divisée par la taille de ce domaine. Un domaine de 2 784
    annonces pose ses jalons tous les 1/2784, un de 20 tous les 1/20 ; le
    tri les entrelace, et un lot de 150 liens se répartit alors dans les
    mêmes proportions que le catalogue. Aucun domaine ne peut plus en
    affamer un autre, quel que soit son nom ou son poids.

    À l'intérieur d'un domaine, les plus anciennement RECONSTATÉS d'abord —
    par l'un ou l'autre œil (voir `reconstate_le`). L'ordre se faisait sur la
    seule date de vérification : « jamais vérifié » passait devant tout,
    même quand la collecte avait relevé la page la veille. Mesuré le
    14 octobre 2026 : 45 des 150 liens du lot — un tiers du budget — étaient
    des biens que la collecte avait revus dans les sept jours, pendant que
    670 biens servis n'avaient été reconstatés par personne depuis plus de
    quarante-cinq jours. Un lien dont la collecte vient de lire la page n'a
    rien à apprendre au vérificateur ; il attend son tour derrière ceux que
    personne n'a vus.

    Entre les suspects et la rotation, un palier : les biens que la COLLECTE
    a vus absents (`absences` ≥ 1) et dont le lien n'a pas été regardé
    depuis. Mesuré le 1er octobre : 336 biens servis n'avaient pas été
    reconstatés depuis le 17 août — 191 pour la seule IAD (71) —, tous
    marqués absents une fois, puis gelés là parce que leur département est
    tronqué à chaque passage et que la règle de sortie s'abstient à bon
    droit. La collecte ne pouvait plus trancher ; le vérificateur pouvait,
    mais les laissait attendre leur tour parmi deux mille cinq cents
    jamais-vérifiés du même domaine. Le palier se vide de lui-même : une
    fois le lien regardé après l'absence, le bien retombe dans la rotation.
    """
    tentatives = tentatives or {}

    def dernier_passage(annonce: dict) -> str:
        """Dernière fois qu'on a REGARDÉ ce lien, vu ou pas vu.

        `reconstate_le` dit quand on l'a vu VIVANT, et c'est ce qu'il faut à
        l'audit de fraîcheur : une tentative qui a échoué ne prouve rien sur
        le bien, et la compter comme une reconstatation ferait passer pour
        frais un lien que personne n'a réussi à ouvrir.

        La rotation, elle, a besoin de l'autre question : qui n'a pas encore
        eu son tour ? Un lien injoignable n'était inscrit nulle part, donc il
        restait « jamais regardé » et repassait en tête au passage suivant,
        et au suivant. Un site lent ou momentanément à terre pouvait ainsi
        occuper la tête de file indéfiniment, pendant que le reste du
        catalogue attendait derrière.
        """
        return max(reconstate_le(annonce, verifies, journal),
                   tentatives.get(annonce.get("url"), "") or "")

    suspects, douteux, reste = [], [], []
    for annonce in annonces:
        if not annonce.get("url"):
            continue
        if annonce["url"] in journal:
            suspects.append(annonce)
        elif vu_absent_sans_verification(annonce, verifies):
            douteux.append(annonce)
        else:
            reste.append(annonce)
    suspects.sort(key=lambda a: (max(verifies.get(a["url"], ""),
                                     tentatives.get(a["url"], "") or ""),
                                 a["url"]))
    # Les plus anciennement reconstatés d'abord : ce sont eux qui ont le plus
    # de chances d'être partis.
    douteux.sort(key=lambda a: (a.get("revue_le") or "", a["url"]))

    groupes: dict[str, list[dict]] = {}
    for annonce in reste:
        groupes.setdefault(_domaine(annonce["url"]), []).append(annonce)

    etale = []
    for groupe in groupes.values():
        groupe.sort(key=lambda a: (dernier_passage(a), a["url"]))
        taille = len(groupe)
        for rang, annonce in enumerate(groupe):
            # +0.5 : on vise le milieu de la tranche, pour qu'un domaine de
            # deux annonces ne devance pas systématiquement un domaine de
            # mille sur le seul fait que 0/2 == 0/1000.
            etale.append(((rang + 0.5) / taille, annonce["url"], annonce))
    # L'URL départage les égalités — deux domaines de même taille sinon
    # s'ordonneraient au gré du hasard, et le lot ne serait pas reproductible.
    etale.sort(key=lambda place: (place[0], place[1]))
    return suspects + douteux + [annonce for _, _, annonce in etale]


def vu_absent_sans_verification(annonce: dict, verifies: dict) -> bool:
    """La collecte a vu ce bien absent, et personne n'a regardé son lien depuis.

    Deux dates se comparent : `revue_le`, dernière fois que la collecte l'a vu
    en ligne — l'absence est postérieure —, et la date de vérification du
    lien. Une vérification postérieure à la dernière revue a déjà tranché, dans
    un sens ou dans l'autre : le bien n'est plus douteux, seulement à revoir à
    son tour.
    """
    if int(annonce.get("absences") or 0) < 1:
        return False
    return verifies.get(annonce.get("url"), "") <= (annonce.get("revue_le") or "")


def servis_d_abord(annonces: list[dict], servis: set) -> tuple[list[dict], list[dict]]:
    """(ce que le site montre, le reste), chacun dans l'ordre reçu.

    Le fichier exporté n'est pas le catalogue : un bien sur neuf y figure sans
    être servi — hors terroir, sans département, trop cher, écarté au
    chargement. Le vérificateur travaillait sur le fichier entier et répartissait
    son budget sans distinguer. Mesuré le 2 octobre, premier lot du palier des
    absents : 126 biens regardés, 73 que personne ne verra jamais — cinquante-huit
    pour cent du lot à vérifier des pages dont la mort ou la vie ne change rien à
    l'écran, pendant que 199 biens servis attendaient leur tour.

    Les biens servis passent donc en premier, et l'ordre promis — suspects,
    palier, rotation — vaut à l'intérieur de chaque moitié. Les autres ne sont
    pas abandonnés : ils prennent ce qu'il reste du budget, et une mort
    confirmée les sort du fichier comme avant. Avec six mille liens jamais
    vérifiés, « ce qu'il reste » est aujourd'hui zéro, et c'est le bon zéro.
    """
    montres = [a for a in annonces if a.get("id") in servis]
    autres = [a for a in annonces if a.get("id") not in servis]
    return montres, autres


def nettoyer(journal: dict, urls_du_fichier: set) -> dict:
    """Les entrées d'annonces déjà sorties du fichier n'ont plus d'objet."""
    return {url: constat for url, constat in (journal or {}).items()
            if url in urls_du_fichier}
