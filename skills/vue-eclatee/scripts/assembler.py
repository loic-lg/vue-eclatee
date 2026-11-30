#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Assembleur du skill vue-eclatee.

Lit un modele.json, le valide, le complete (valeurs par defaut, placement,
vue eclatee), calcule les verifications et injecte le tout dans le template
HTML (assets/modele.html) a la place du jeton /*__VUE__*/null.

Usage : python3 assembler.py modele.json [-o sortie.html] [--json] [--moteur modele.html]
Bibliotheque standard uniquement. Le contrat est dans references/format.md.
"""
import argparse
import copy
import datetime
import json
import math
import os
import re
import sys
import textwrap

VERSION_FORMAT = 1
JETON = "/*__VUE__*/null"
ID_RE = re.compile(r"^[a-z0-9_-]+$")
HEX_RE = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")

DOMAINES = ("physique", "logiciel", "systeme")
UNITES = ("mm", "u")
ROLES_LIEN = ("signal", "alim", "masse", "flux", "meca")
STYLES = ("plein", "tirets")
STATUTS = ("verifie", "propose", "hypothese", "decision")
ROLES_PORT = ("signal", "alim", "masse")
TYPES_FORME = ("boite", "cylindre")
AXES = ("x", "y", "z")
TYPES_CONTENANT = ("coque", "zone")
FACES = ("haut", "bas", "avant", "arriere", "gauche", "droite")
NIVEAUX = ("ok", "warn", "fail")
PRESETS = ("service", "passerelle", "base", "cache", "file", "stockage",
           "client", "externe", "capteur", "carte")

PALETTE = ["#2563eb", "#d93a32", "#16a34a", "#d97706", "#7c3aed",
           "#0891b2", "#db2777", "#65a30d", "#475569", "#b45309"]
COULEUR_PIECE = "#8896a8"
COULEUR_COQUE = "#9aa3ad"
COULEUR_ZONE = "#4f7cac"
EPS = 1e-9


class ErreurAssemblage(Exception):
    """Erreur bloquante : la liste des messages est dans .messages."""

    def __init__(self, messages, code=1):
        Exception.__init__(self, "\n".join(messages))
        self.messages = list(messages)
        self.code = code


# ---------------------------------------------------------------- utilitaires

def _est_nombre(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _r(x):
    return round(float(x), 3) + 0.0  # + 0.0 : pas de « -0.0 » dans le JSON


def _rv(v):
    return [_r(a) for a in v]


def _fmt(x):
    return "%g" % round(float(x), 2)


def _analyser_ref(texte):
    """« piece:port » ou « piece » -> (piece, port ou None)."""
    if ":" in texte:
        p, q = texte.split(":", 1)
        return p, q
    return texte, None


def _v(categorie, niveau, titre, detail="", pieces=None):
    return {"categorie": categorie, "niveau": niveau, "titre": titre, "detail": detail,
            "pieces": list(dict.fromkeys(pieces or [])), "origine": "calculee"}


# ------------------------------------------------------------------- charger

def charger(chemin):
    """Lit le JSON du modele ; erreur claire si illisible ou mal forme."""
    try:
        with open(chemin, "r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        raise ErreurAssemblage(["Fichier introuvable : %s" % chemin], 2)
    except json.JSONDecodeError as e:
        raise ErreurAssemblage(["JSON invalide dans %s : %s (ligne %d, colonne %d)"
                                % (chemin, e.msg, e.lineno, e.colno)], 2)
    except OSError as e:
        raise ErreurAssemblage(["Lecture impossible de %s : %s" % (chemin, e)], 2)


# ------------------------------------------------------------------- valider

class _Validation(object):
    def __init__(self):
        self.erreurs = []

    def err(self, chemin, msg):
        self.erreurs.append("%s : %s" % (chemin, msg))

    def enum(self, chemin, v, autorises):
        if not (isinstance(v, str) and v in autorises):
            self.err(chemin, "valeur inconnue « %s » (attendu : %s)" % (v, ", ".join(autorises)))

    def texte(self, chemin, v, vide_ok=True):
        if not isinstance(v, str) or (not vide_ok and not v.strip()):
            self.err(chemin, "texte attendu")
            return False
        return True

    def nombre(self, chemin, v, minimum=None, maximum=None):
        if not _est_nombre(v):
            self.err(chemin, "nombre attendu, reçu « %s »" % (v,))
            return False
        if (minimum is not None and v < minimum) or (maximum is not None and v > maximum):
            self.err(chemin, "valeur hors limites (%s)" % v)
            return False
        return True

    def booleen(self, chemin, v):
        if not isinstance(v, bool):
            self.err(chemin, "booléen attendu")

    def vec3(self, chemin, v):
        if not (isinstance(v, (list, tuple)) and len(v) == 3 and all(_est_nombre(a) for a in v)):
            self.err(chemin, "vecteur de 3 nombres attendu, reçu %s" % json.dumps(v, ensure_ascii=False))
            return False
        return True

    def couleur(self, chemin, v):
        if not (isinstance(v, str) and HEX_RE.match(v)):
            self.err(chemin, "couleur hexadécimale attendue (ex. #2f6fd6), reçu « %s »" % (v,))

    def requis(self, chemin, d, cle):
        if cle not in d:
            self.err("%s.%s" % (chemin, cle) if chemin else cle, "clé requise manquante")
            return False
        return True


def _valider_types(v, types):
    if not isinstance(types, dict):
        v.err("types_liens", "objet attendu")
        return
    for tid, t in types.items():
        ch = "types_liens.%s" % tid
        if not ID_RE.match(tid):
            v.err(ch, "identifiant invalide (a-z, 0-9, - et _)")
        if not isinstance(t, dict):
            v.err(ch, "objet attendu")
            continue
        if "nom" in t:
            v.texte(ch + ".nom", t["nom"])
        if "couleur" in t:
            v.couleur(ch + ".couleur", t["couleur"])
        if "role" in t:
            v.enum(ch + ".role", t["role"], ROLES_LIEN)
        if "tension" in t:
            v.nombre(ch + ".tension", t["tension"])
        if "sens" in t:
            v.booleen(ch + ".sens", t["sens"])
        if "style" in t:
            v.enum(ch + ".style", t["style"], STYLES)


def _valider_couches(v, couches):
    ids = set()
    if not isinstance(couches, list):
        v.err("couches", "liste attendue")
        return ids
    for i, c in enumerate(couches):
        ch = "couches[%d]" % i
        if not isinstance(c, dict):
            v.err(ch, "objet attendu")
            continue
        if v.requis(ch, c, "id") and v.texte(ch + ".id", c["id"], False):
            if not ID_RE.match(c["id"]):
                v.err(ch + ".id", "identifiant invalide « %s »" % c["id"])
            elif c["id"] in ids:
                v.err(ch + ".id", "identifiant dupliqué « %s »" % c["id"])
            ids.add(c["id"])
        if "nom" in c:
            v.texte(ch + ".nom", c["nom"])
    return ids


def _valider_forme(v, ch, f):
    if not isinstance(f, dict):
        v.err(ch, "objet attendu")
        return
    if not v.requis(ch, f, "type"):
        return
    v.enum(ch + ".type", f["type"], TYPES_FORME)
    if f["type"] == "boite":
        if v.requis(ch, f, "taille"):
            v.vec3(ch + ".taille", f["taille"])
    elif f["type"] == "cylindre":
        for cle in ("rayon", "hauteur"):
            if v.requis(ch, f, cle):
                v.nombre("%s.%s" % (ch, cle), f[cle], 0)
        if "axe" in f:
            v.enum(ch + ".axe", f["axe"], AXES)
    if "pos" in f:
        v.vec3(ch + ".pos", f["pos"])
    if "couleur" in f:
        v.couleur(ch + ".couleur", f["couleur"])
    if "opacite" in f:
        v.nombre(ch + ".opacite", f["opacite"], 0, 1)
    if "nom" in f:
        v.texte(ch + ".nom", f["nom"])


def _valider_contenant(v, ch, c):
    if not isinstance(c, dict):
        v.err(ch, "objet attendu")
        return
    if not v.requis(ch, c, "type"):
        return
    v.enum(ch + ".type", c["type"], TYPES_CONTENANT)
    if c["type"] == "coque":
        if v.requis(ch, c, "interieur"):
            v.vec3(ch + ".interieur", c["interieur"])
        if "paroi" in c:
            v.nombre(ch + ".paroi", c["paroi"], 0)
        if "ouvert" in c:
            if not isinstance(c["ouvert"], list):
                v.err(ch + ".ouvert", "liste attendue")
            else:
                for j, face in enumerate(c["ouvert"]):
                    v.enum("%s.ouvert[%d]" % (ch, j), face, FACES)
    elif c["type"] == "zone":
        if "taille" in c:
            v.vec3(ch + ".taille", c["taille"])
        if "confiance" in c:
            v.nombre(ch + ".confiance", c["confiance"], 0, 3)


def _valider_ports(v, ch, ports):
    ids = set()
    if not isinstance(ports, list):
        v.err(ch, "liste attendue")
        return ids
    for j, q in enumerate(ports):
        c = "%s[%d]" % (ch, j)
        if not isinstance(q, dict):
            v.err(c, "objet attendu")
            continue
        if v.requis(c, q, "id") and v.texte(c + ".id", q["id"], False):
            if q["id"] in ids:
                v.err(c + ".id", "identifiant de port dupliqué « %s »" % q["id"])
            ids.add(q["id"])
        if "nom" in q:
            v.texte(c + ".nom", q["nom"])
        if "pos" in q:
            v.vec3(c + ".pos", q["pos"])
        if "role" in q:
            v.enum(c + ".role", q["role"], ROLES_PORT)
        for cle in ("tension", "tension_max"):
            if cle in q:
                v.nombre("%s.%s" % (c, cle), q[cle])
        if "interdit" in q:
            v.texte(c + ".interdit", q["interdit"])
        if "requis" in q:
            v.booleen(c + ".requis", q["requis"])
    return ids


def _valider_pieces(v, pieces, couches_ids):
    """Valide les pieces ; renvoie {id: piece} et {id: ensemble de ports}."""
    par_id, ports_de = {}, {}
    if not isinstance(pieces, list):
        v.err("pieces", "liste attendue")
        return par_id, ports_de
    # passe 1 : identifiants (pour les references croisees)
    for i, p in enumerate(pieces):
        ch = "pieces[%d]" % i
        if not isinstance(p, dict):
            v.err(ch, "objet attendu")
            continue
        if v.requis(ch, p, "id") and v.texte(ch + ".id", p["id"], False):
            if not ID_RE.match(p["id"]):
                v.err(ch + ".id", "identifiant invalide « %s » (a-z, 0-9, - et _)" % p["id"])
            elif p["id"] in par_id:
                v.err(ch + ".id", "identifiant dupliqué « %s »" % p["id"])
            else:
                par_id[p["id"]] = p
    # passe 2 : contenu
    for i, p in enumerate(pieces):
        ch = "pieces[%d]" % i
        if not isinstance(p, dict):
            continue
        if v.requis(ch, p, "nom"):
            v.texte(ch + ".nom", p["nom"], False)
        if v.requis(ch, p, "statut"):
            v.enum(ch + ".statut", p["statut"], STATUTS)
        for cle in ("categorie", "statut_note", "desc", "traverse"):
            if cle in p:
                v.texte("%s.%s" % (ch, cle), p[cle])
        if "fiche" in p:
            if not isinstance(p["fiche"], dict):
                v.err(ch + ".fiche", "objet attendu")
        for cle in ("pos", "eclate"):
            if cle in p:
                v.vec3("%s.%s" % (ch, cle), p[cle])
        if "rot" in p and v.vec3(ch + ".rot", p["rot"]):
            if any(abs(a / 90.0 - round(a / 90.0)) > 1e-6 for a in p["rot"]):
                v.err(ch + ".rot", "angles en multiples de 90° attendus (reçu %s)"
                      % ", ".join(_fmt(a) for a in p["rot"]))
            if "contenant" in p:
                v.err(ch + ".rot", "un contenant ne se tourne pas : donne directement son `interieur` orienté")
        if "couche" in p and p["couche"] is not None:
            if p["couche"] not in couches_ids:
                v.err(ch + ".couche", "couche inconnue « %s »" % (p["couche"],))
        if "forme" in p:
            v.enum(ch + ".forme", p["forme"], PRESETS)
        if "taille" in p:
            v.vec3(ch + ".taille", p["taille"])
        if "couleur" in p:
            v.couleur(ch + ".couleur", p["couleur"])
        if "formes" in p:
            if not isinstance(p["formes"], list):
                v.err(ch + ".formes", "liste attendue")
            else:
                for j, f in enumerate(p["formes"]):
                    _valider_forme(v, "%s.formes[%d]" % (ch, j), f)
        if "contenant" in p:
            _valider_contenant(v, ch + ".contenant", p["contenant"])
        for cle in ("habillage",):
            if cle in p:
                v.booleen("%s.%s" % (ch, cle), p[cle])
        if "repliques" in p:
            r = p["repliques"]
            if not (isinstance(r, int) and not isinstance(r, bool) and r >= 1):
                v.err(ch + ".repliques", "entier supérieur ou égal à 1 attendu")
        ports = _valider_ports(v, ch + ".ports", p["ports"]) if "ports" in p else set()
        if isinstance(p.get("id"), str):
            ports_de[p["id"]] = ports
    # références `dans`
    for i, p in enumerate(pieces):
        if not isinstance(p, dict) or "dans" not in p or p["dans"] is None:
            continue
        ch = "pieces[%d].dans" % i
        cible = p["dans"]
        if not isinstance(cible, str) or cible not in par_id:
            v.err(ch, "pièce inconnue « %s »" % (cible,))
        elif cible == p.get("id"):
            v.err(ch, "une pièce ne peut pas être dans elle-même")
        elif not isinstance(par_id[cible].get("contenant"), dict):
            v.err(ch, "« %s » n'a pas de `contenant`" % cible)
    _valider_cycles_dans(v, pieces, par_id)
    return par_id, ports_de


def _valider_cycles_dans(v, pieces, par_id):
    """Un cycle dans `dans` rendrait la pièce contenue dans elle-même."""
    deja = set()
    for i, p in enumerate(pieces):
        if not isinstance(p, dict) or not isinstance(p.get("id"), str) or p["id"] in deja:
            continue
        chaine, cur = [], p["id"]
        while isinstance(cur, str) and cur in par_id and cur not in chaine:
            chaine.append(cur)
            cur = par_id[cur].get("dans")
        if isinstance(cur, str) and cur in chaine:
            cycle = chaine[chaine.index(cur):]
            deja.update(cycle)
            v.err("pieces[%d].dans" % i, "cycle de contenance (%s)" % " → ".join(cycle + [cur]))


def _valider_ref(v, ch, valeur, par_id, ports_de, port_obligatoire=False):
    if not isinstance(valeur, str) or not valeur:
        v.err(ch, "référence « pièce » ou « pièce:port » attendue")
        return
    pid, port = _analyser_ref(valeur)
    if pid not in par_id:
        v.err(ch, "pièce inconnue « %s »" % pid)
        return
    if port_obligatoire and not port:
        v.err(ch, "port obligatoire (« pièce:port »)")
    elif port is not None and port != "@" and port not in ports_de.get(pid, set()):
        v.err(ch, "port inconnu « %s » sur la pièce « %s »" % (port, pid))


def _valider_liens(v, liens, types, par_id, ports_de):
    if not isinstance(liens, list):
        v.err("liens", "liste attendue")
        return
    for i, l in enumerate(liens):
        ch = "liens[%d]" % i
        if not isinstance(l, dict):
            v.err(ch, "objet attendu")
            continue
        if v.requis(ch, l, "type"):
            if not (isinstance(l["type"], str) and isinstance(types, dict) and l["type"] in types):
                v.err(ch + ".type", "type de lien inconnu « %s »" % (l["type"],))
        for cle in ("de", "vers"):
            if v.requis(ch, l, cle):
                _valider_ref(v, "%s.%s" % (ch, cle), l[cle], par_id, ports_de)
        if "arc" in l:
            v.nombre(ch + ".arc", l["arc"], 0)
        if "statut" in l:
            v.enum(ch + ".statut", l["statut"], STATUTS)
        for cle in ("chiffre", "auth"):
            if cle in l:
                v.booleen("%s.%s" % (ch, cle), l[cle])
        for cle in ("nom", "protocole", "desc"):
            if cle in l:
                v.texte("%s.%s" % (ch, cle), l[cle])
        if "acces" in l:
            v.enum(ch + ".acces", l["acces"], ("lecture", "ecriture", "lecture-ecriture"))


def _valider_complements(v, m, par_id, ports_de):
    internes = m.get("liaisons_internes", [])
    if not isinstance(internes, list):
        v.err("liaisons_internes", "liste attendue")
    else:
        for i, paire in enumerate(internes):
            ch = "liaisons_internes[%d]" % i
            if not (isinstance(paire, list) and len(paire) == 2):
                v.err(ch, "paire de références « pièce:port » attendue")
                continue
            for j, ref in enumerate(paire):
                _valider_ref(v, "%s[%d]" % (ch, j), ref, par_id, ports_de, True)
    decisions = m.get("decisions", [])
    if not isinstance(decisions, list):
        v.err("decisions", "liste attendue")
    else:
        vus = set()
        for i, d in enumerate(decisions):
            ch = "decisions[%d]" % i
            if not isinstance(d, dict):
                v.err(ch, "objet attendu")
                continue
            if v.requis(ch, d, "id") and v.texte(ch + ".id", d["id"], False):
                if d["id"] in vus:
                    v.err(ch + ".id", "identifiant dupliqué « %s »" % d["id"])
                vus.add(d["id"])
            if v.requis(ch, d, "titre"):
                v.texte(ch + ".titre", d["titre"], False)
            if "recommandation" in d:
                v.texte(ch + ".recommandation", d["recommandation"])
            _valider_liste_pieces(v, ch + ".pieces", d.get("pieces", []), par_id)
    declarees = m.get("verifications_declarees", [])
    if not isinstance(declarees, list):
        v.err("verifications_declarees", "liste attendue")
    else:
        for i, d in enumerate(declarees):
            ch = "verifications_declarees[%d]" % i
            if not isinstance(d, dict):
                v.err(ch, "objet attendu")
                continue
            for cle in ("categorie", "titre"):
                if v.requis(ch, d, cle):
                    v.texte("%s.%s" % (ch, cle), d[cle], False)
            if v.requis(ch, d, "niveau"):
                v.enum(ch + ".niveau", d["niveau"], NIVEAUX)
            for cle in ("detail", "source"):
                if cle in d:
                    v.texte("%s.%s" % (ch, cle), d[cle])
            _valider_liste_pieces(v, ch + ".pieces", d.get("pieces", []), par_id)
    _valider_regles(v, m.get("regles", {}), par_id)
    if "sources" in m:
        if not (isinstance(m["sources"], list) and all(isinstance(s, str) for s in m["sources"])):
            v.err("sources", "liste de textes attendue")


def _valider_liste_pieces(v, ch, liste, par_id):
    if not isinstance(liste, list):
        v.err(ch, "liste d'identifiants de pièces attendue")
        return
    for j, pid in enumerate(liste):
        if not (isinstance(pid, str) and pid in par_id):
            v.err("%s[%d]" % (ch, j), "pièce inconnue « %s »" % (pid,))


def _valider_regles(v, regles, par_id):
    if not isinstance(regles, dict):
        v.err("regles", "objet attendu")
        return
    if "tolerance" in regles:
        v.nombre("regles.tolerance", regles["tolerance"], 0)
    if "couches_strictes" in regles:
        v.booleen("regles.couches_strictes", regles["couches_strictes"])
    zones = regles.get("zones_interdites", [])
    if not isinstance(zones, list):
        v.err("regles.zones_interdites", "liste attendue")
    else:
        for i, z in enumerate(zones):
            ch = "regles.zones_interdites[%d]" % i
            if not isinstance(z, dict):
                v.err(ch, "objet attendu")
                continue
            for cle in ("min", "max"):
                if v.requis(ch, z, cle):
                    v.vec3("%s.%s" % (ch, cle), z[cle])
            if "nom" in z:
                v.texte(ch + ".nom", z["nom"])
    ign = regles.get("ignorer_collisions", [])
    if not isinstance(ign, list):
        v.err("regles.ignorer_collisions", "liste attendue")
    else:
        for i, paire in enumerate(ign):
            ch = "regles.ignorer_collisions[%d]" % i
            if not (isinstance(paire, list) and len(paire) == 2):
                v.err(ch, "paire d'identifiants de pièces attendue")
                continue
            _valider_liste_pieces(v, ch, paire, par_id)


def valider(m):
    """Renvoie la liste de toutes les erreurs (chemin : message). Vide = valide."""
    v = _Validation()
    if not isinstance(m, dict):
        return ["racine : un objet JSON est attendu"]
    if v.requis("", m, "titre"):
        v.texte("titre", m["titre"], False)
    for cle in ("sous_titre",):
        if cle in m:
            v.texte(cle, m[cle])
    if v.requis("", m, "domaine"):
        v.enum("domaine", m["domaine"], DOMAINES)
    if "unite" in m:
        v.enum("unite", m["unite"], UNITES)
    types = m.get("types_liens")
    if v.requis("", m, "types_liens"):
        _valider_types(v, types)
    couches_ids = _valider_couches(v, m["couches"]) if "couches" in m else set()
    par_id, ports_de = {}, {}
    if v.requis("", m, "pieces"):
        par_id, ports_de = _valider_pieces(v, m["pieces"], couches_ids)
    if v.requis("", m, "liens"):
        _valider_liens(v, m["liens"], types, par_id, ports_de)
    _valider_complements(v, m, par_id, ports_de)
    return v.erreurs


# ------------------------------------------------------------ geometrie locale

def _preset(nom):
    """Renvoie (forme, couleur) pour un préréglage de `forme`."""
    boites = {
        "service": ([4, 2.4, 4], "#4f7cac", 1), "passerelle": ([5, 1.6, 4], "#7a5cad", 1),
        "file": ([5, 1, 1.8], "#b9730a", 1), "stockage": ([3.2, 3.2, 3.2], "#6b7a8f", 1),
        "client": ([4, 2.6, 0.5], "#2f3b4c", 1), "externe": ([4, 2.4, 4], "#9aa3ad", 0.75),
        "capteur": ([1.6, 1, 1.6], "#3b9bb5", 1), "carte": ([3.4, 0.4, 2.4], "#1f6f43", 1),
    }
    if nom in boites:
        t, c, o = boites[nom]
        return {"type": "boite", "taille": list(t), "opacite": o}, c
    cylindres = {"base": (1.8, 2.6, "#3d8b6e"), "cache": (1.4, 1.6, "#c2553d")}
    r, h, c = cylindres[nom]
    return {"type": "cylindre", "rayon": r, "hauteur": h, "axe": "y"}, c


def bbox_forme(f):
    """Boîte englobante d'une forme normalisée, relative à la pièce."""
    c = f["pos"]
    if f["type"] == "boite":
        demi = [a / 2.0 for a in f["taille"]]
    else:
        axe = AXES.index(f["axe"])
        demi = [f["rayon"]] * 3
        demi[axe] = f["hauteur"] / 2.0
    return [c[i] - demi[i] for i in range(3)], [c[i] + demi[i] for i in range(3)]


def bbox_locale(p):
    """Boîte englobante d'une pièce normalisée, relative à son origine."""
    c = p["contenant"]
    if c and c["type"] == "coque":
        h = [a / 2.0 + c["paroi"] for a in c["interieur"]]
        return [-a for a in h], h
    if c:
        if c["taille"] is None:
            return [0, 0, 0], [0, 0, 0]
        h = [a / 2.0 for a in c["taille"]]
        return [-a for a in h], h
    boites = [bbox_forme(f) for f in p["formes"]]
    if not boites:
        return [-1, -1, -1], [1, 1, 1]
    return ([min(b[0][i] for b in boites) for i in range(3)],
            [max(b[1][i] for b in boites) for i in range(3)])


def bbox_monde(p):
    mn, mx = bbox_locale(p)
    return [p["pos"][i] + mn[i] for i in range(3)], [p["pos"][i] + mx[i] for i in range(3)]


def _centre_locale(p):
    mn, mx = bbox_locale(p)
    return [(mn[i] + mx[i]) / 2.0 for i in range(3)]


def _dims(p):
    mn, mx = bbox_locale(p)
    return [mx[i] - mn[i] for i in range(3)]


def _est_coque(p):
    return bool(p["contenant"]) and p["contenant"]["type"] == "coque"


def _est_zone(p):
    return bool(p["contenant"]) and p["contenant"]["type"] == "zone"


# ------------------------------------------------------------------ normaliser

def _normaliser_types(types):
    res = {}
    for i, (tid, t) in enumerate(types.items()):
        role = t.get("role", "signal")
        n = {"nom": t.get("nom", tid), "couleur": t.get("couleur", PALETTE[i % len(PALETTE)]),
             "role": role, "sens": t.get("sens", role == "flux"), "style": t.get("style", "plein")}
        if "tension" in t:
            n["tension"] = t["tension"]
        res[tid] = n
    return res


def _normaliser_forme(f, couleur):
    n = {"type": f["type"], "pos": _rv(f.get("pos", [0, 0, 0])),
         "couleur": f.get("couleur", couleur), "opacite": f.get("opacite", 1)}
    if f["type"] == "boite":
        n["taille"] = [_r(a) for a in f["taille"]]
    else:
        n.update({"rayon": f["rayon"], "hauteur": f["hauteur"], "axe": f.get("axe", "y")})
    if "nom" in f:
        n["nom"] = f["nom"]
    return n


def _normaliser_contenant(c, couleur_defaut):
    if c["type"] == "coque":
        return {"type": "coque", "interieur": [_r(a) for a in c["interieur"]],
                "paroi": c.get("paroi", 2), "ouvert": list(c.get("ouvert", []))}, couleur_defaut
    taille = [_r(a) for a in c["taille"]] if "taille" in c else None
    return {"type": "zone", "taille": taille, "confiance": c.get("confiance"),
            "ajustable": taille is None}, couleur_defaut


def _matrice_rotation(rot):
    """Matrice entière 3 × 3 de `rot` = [rx, ry, rz] en degrés (multiples de 90).

    Rotation autour des axes du repère passant par l'origine de la pièce, dans l'ordre
    x puis y puis z, sens direct (règle de la main droite, comme Three.js).
    """
    def cs(a):
        q = int(round(a / 90.0)) % 4
        return (1, 0, -1, 0)[q], (0, 1, 0, -1)[q]

    cx, sx = cs(rot[0])
    cy, sy = cs(rot[1])
    cz, sz = cs(rot[2])
    rx = [[1, 0, 0], [0, cx, -sx], [0, sx, cx]]
    ry = [[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]]
    rz = [[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]]

    def mul(a, b):
        return [[sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)] for i in range(3)]

    return mul(rz, mul(ry, rx))


def _tourner(r, v):
    return [sum(r[i][k] * v[k] for k in range(3)) for i in range(3)]


def _tourner_forme(r, f):
    """Applique la rotation à une forme normalisée : position, taille d'une boîte, axe d'un cylindre."""
    f["pos"] = _rv(_tourner(r, f["pos"]))
    if f["type"] == "boite":
        f["taille"] = _rv([sum(abs(r[i][k]) * f["taille"][k] for k in range(3)) for i in range(3)])
    else:
        unite = [0, 0, 0]
        unite[AXES.index(f["axe"])] = 1
        f["axe"] = AXES[[abs(a) for a in _tourner(r, unite)].index(1)]


def _normaliser_piece(p, unite):
    """Géométrie et valeurs par défaut d'une pièce ; `pos`/`eclate` restent None si absents."""
    preset = p.get("forme")
    couleur = p.get("couleur")
    formes_src, contenant = None, None
    if p.get("contenant"):
        defaut = COULEUR_COQUE if p["contenant"]["type"] == "coque" else COULEUR_ZONE
        contenant, couleur = _normaliser_contenant(p["contenant"], couleur or defaut)
        formes = []
    else:
        if p.get("formes"):
            formes_src = p["formes"]
        elif "taille" in p:
            formes_src = [{"type": "boite", "taille": p["taille"]}]
        elif preset:
            f, c_pre = _preset(preset)
            formes_src = [f]
            couleur = couleur or c_pre
        else:
            t = 2 if unite == "u" else 10
            formes_src = [{"type": "boite", "taille": [t, t, t]}]
        couleur = couleur or COULEUR_PIECE
        formes = [_normaliser_forme(f, couleur) for f in formes_src]
    ports = []
    for q in p.get("ports", []):
        n = {"id": q["id"], "nom": q.get("nom", q["id"]),
             "pos": _rv(q["pos"]) if "pos" in q else None, "role": q.get("role", "signal")}
        for cle in ("tension", "tension_max", "interdit"):
            if cle in q:
                n[cle] = q[cle]
        if q.get("requis"):
            n["requis"] = True
        ports.append(n)
    # La rotation est appliquée ici, une fois pour toutes : le moteur et les vérifications
    # reçoivent des formes et des ports déjà orientés, et les boîtes englobantes restent exactes.
    rot = _rv(p["rot"]) if "rot" in p else [0, 0, 0]
    if any(rot):
        r = _matrice_rotation(rot)
        for f in formes:
            _tourner_forme(r, f)
        for q in ports:
            if q["pos"] is not None:
                q["pos"] = _rv(_tourner(r, q["pos"]))
    return {
        "id": p["id"], "nom": p["nom"], "categorie": p.get("categorie", "Pièces"),
        "statut": p["statut"], "statut_note": p.get("statut_note", ""), "desc": p.get("desc", ""),
        "fiche": dict(p.get("fiche", {})), "pos": _rv(p["pos"]) if "pos" in p else None,
        "eclate": _rv(p["eclate"]) if "eclate" in p else None, "rot": rot, "couleur": couleur,
        "formes": formes, "ports": ports, "couche": p.get("couche"), "dans": p.get("dans"),
        "habillage": bool(p.get("habillage", False)), "traverse": p.get("traverse") or None,
        "contenant": contenant, "repliques": p.get("repliques", 1), "forme": preset,
    }


def _normaliser_regles(r):
    return {"tolerance": r.get("tolerance", 0.2), "couches_strictes": bool(r.get("couches_strictes", False)),
            "zones_interdites": [{"nom": z.get("nom", "Zone interdite"), "min": list(z["min"]), "max": list(z["max"])}
                                 for z in r.get("zones_interdites", [])],
            "ignorer_collisions": [list(x) for x in r.get("ignorer_collisions", [])]}


def normaliser(brut):
    """Complète un modèle valide. Renvoie (modèle normalisé, infos de construction)."""
    m = copy.deepcopy(brut)
    domaine = m["domaine"]
    unite = m.get("unite") or ("mm" if domaine == "physique" else "u")
    pieces = [_normaliser_piece(p, unite) for p in m["pieces"]]
    par_id = dict((p["id"], p) for p in pieces)
    modele = {
        "titre": m["titre"], "sous_titre": m.get("sous_titre", ""), "domaine": domaine, "unite": unite,
        "types_liens": _normaliser_types(m["types_liens"]),
        "couches": [{"id": c["id"], "nom": c.get("nom", c["id"])} for c in m.get("couches", [])],
        "pieces": pieces, "liens": [], "liaisons_internes": [list(x) for x in m.get("liaisons_internes", [])],
        "decisions": copy.deepcopy(m.get("decisions", [])), "sources": list(m.get("sources", [])),
        "regles": _normaliser_regles(m.get("regles", {})),
        "verifications_declarees": copy.deepcopy(m.get("verifications_declarees", [])),
    }
    infos = {"auto": placer(modele)}
    _normaliser_ports(modele, m["liens"], par_id)
    modele["liens"] = _normaliser_liens(modele, m["liens"], par_id)
    eclater(modele)
    return modele, infos


# --------------------------------------------------------------------- placer

def _chaine_dans(p, par_id):
    chaine, cur = [], p["dans"]
    while cur and cur not in chaine:
        chaine.append(cur)
        cur = par_id[cur]["dans"]
    return chaine


def _cle_groupe(p, idx, par_id):
    """Clé de tri de la bande en profondeur : chaîne des contenants, de la racine à la zone proche."""
    return tuple(reversed([idx[c] for c in _chaine_dans(p, par_id)]))


def _indices_logiciel(m):
    """Rang de rangée (couche) et de colonne (zone la plus proche) de chaque pièce non zone.

    Renvoie aussi, par colonne, la chaîne des zones de la racine à la plus proche : elle sert à
    écarter davantage deux colonnes qui n'ont pas les mêmes zones, pour que les cadres des zones
    ne se recouvrent pas.
    """
    pieces, par_id = m["pieces"], dict((p["id"], p) for p in m["pieces"])
    idx = dict((p["id"], i) for i, p in enumerate(pieces))
    couches = dict((c["id"], i) for i, c in enumerate(m["couches"]))
    rangs = {}
    cles = {}
    for p in pieces:
        if _est_zone(p):
            continue
        rangs[p["id"]] = couches.get(p["couche"], len(couches))
        cles[p["id"]] = _cle_groupe(p, idx, par_id)
    ordre = sorted(set(cles.values()))
    groupes = dict((pid, ordre.index(k)) for pid, k in cles.items())
    return rangs, groupes, len(ordre), ordre


def _placer_logiciel(m):
    """Couches en étages (y, couche 0 en haut), zones en colonnes côte à côte (x).

    Une vue de trois quarts lit bien ce qui s'étale en largeur ; des zones rangées en profondeur
    se masqueraient l'une l'autre.
    """
    pieces = m["pieces"]
    rangs, groupes, _, chemins = _indices_logiciel(m)
    auto = [p for p in pieces if p["pos"] is None and not _est_zone(p)]
    if not auto:
        return []
    marge = 1.2  # même marge que l'ajustement des zones
    maxh = max(_dims(p)[1] for p in auto)
    # Écarts généreux : les noms des pièces s'affichent au-dessus d'elles et ne doivent pas se chevaucher.
    # Plus 4,5 u : deux zones empilées gardent leurs cadres (et leurs étiquettes) séparés.
    gap_y = max(4.0, 1.6 * maxh) + 4.5
    larg_moy = sum(_dims(p)[0] for p in auto) / float(len(auto))
    gap_x = max(2.5, 0.8 * larg_moy)
    # Une rangée trop longue (plus de PAR_LIGNE pièces d'une même zone dans une couche) passe
    # sur plusieurs lignes : la vue garde des proportions d'écran au lieu de s'étirer en largeur.
    PAR_LIGNE = 4
    gap_ligne = max(2.5, 1.0 * maxh)
    rangees = sorted(set(rangs[p["id"]] for p in auto))
    colonnes = sorted(set(groupes[p["id"]] for p in auto))
    lignes = {}
    for g in colonnes:
        for r in rangees:
            groupe = [p for p in auto if rangs[p["id"]] == r and groupes[p["id"]] == g]
            if groupe:
                lignes[(r, g)] = [groupe[i:i + PAR_LIGNE] for i in range(0, len(groupe), PAR_LIGNE)]
    haut = dict((r, max(_dims(p)[1] for p in auto if rangs[p["id"]] == r)) for r in rangees)
    nb = dict((r, max(len(v) for (rr, g), v in lignes.items() if rr == r)) for r in rangees)
    # y de la première ligne de chaque couche (couche 0 en haut, y décroissant)
    y_rang, y = {}, 0.0
    for k, r in enumerate(rangees):
        if k:
            prec = rangees[k - 1]
            y -= haut[prec] / 2.0 + (nb[prec] - 1) * (haut[prec] + gap_ligne) + gap_y + haut[r] / 2.0
        y_rang[r] = y

    def largeur_ligne(ligne):
        return sum(_dims(p)[0] for p in ligne) + gap_x * (len(ligne) - 1)

    largeur = dict((g, max(largeur_ligne(l) for (r, gg), ls in lignes.items() if gg == g for l in ls))
                   for g in colonnes)
    # Les colonnes sont regroupées en blocs, un par zone de premier niveau. Dans un bloc, plus
    # d'écart quand on change de zone (cadres qui se ferment et s'ouvrent).
    def racine(g):
        return chemins[g][0] if chemins[g] else None

    blocs = []
    for g in colonnes:
        if blocs and racine(blocs[-1][-1]) == racine(g):
            blocs[-1].append(g)
        else:
            blocs.append([g])
    x_rel, etendues = {}, []
    for bloc in blocs:
        x = 0.0
        for k, g in enumerate(bloc):
            if k:
                a, b = chemins[bloc[k - 1]], chemins[g]
                commun = 0
                while commun < min(len(a), len(b)) and a[commun] == b[commun]:
                    commun += 1
                changes = (len(a) - commun) + (len(b) - commun)
                x += largeur[bloc[k - 1]] / 2.0 + gap_x + 2 * marge * changes + largeur[g] / 2.0
            x_rel[g] = x
        rs = [r for (r, g) in lignes if g in bloc]
        etendues.append((x_rel[bloc[0]] - largeur[bloc[0]] / 2.0,
                         x_rel[bloc[-1]] + largeur[bloc[-1]] / 2.0, min(rs), max(rs)))
    # Empilement : un bloc se place le plus à gauche possible sans chevaucher un bloc qui occupe
    # une même couche. Des zones sur des couches différentes s'empilent au lieu de s'étaler en
    # escalier, et la vue garde des proportions d'écran.
    ecart = gap_x + 6 * marge
    places, decalage = [], []
    for gauche, droite, rmin, rmax in etendues:
        w = droite - gauche
        for x0 in sorted(set([0.0] + [q[1] + ecart for q in places])):
            if all(x0 + w + ecart <= q[0] or x0 >= q[1] + ecart or rmax < q[2] or rmin > q[3]
                   for q in places):
                break
        places.append((x0, x0 + w, rmin, rmax))
        decalage.append(x0 - gauche)
    x_col = {}
    for bloc, dx in zip(blocs, decalage):
        for g in bloc:
            x_col[g] = x_rel[g] + dx
    x_mid = (min(q[0] for q in places) + max(q[1] for q in places)) / 2.0
    for (r, g), ls in lignes.items():
        for n, ligne in enumerate(ls):
            yy = y_rang[r] - n * (haut[r] + gap_ligne)
            xx = x_col[g] - x_mid - largeur_ligne(ligne) / 2.0
            for p in ligne:
                w = _dims(p)[0]
                c = _centre_locale(p)
                p["pos"] = _rv([xx + w / 2.0 - c[0], yy - c[1], -c[2]])
                xx += w + gap_x
    return [p["id"] for p in auto]


def _ranger_en_lignes(liste, largeur_max, gap):
    """Découpe en lignes de largeur <= largeur_max (None = une seule ligne)."""
    lignes, ligne, w = [], [], 0.0
    for p in liste:
        pw = _dims(p)[0]
        ajout = pw + (gap if ligne else 0)
        if ligne and largeur_max is not None and w + ajout > largeur_max:
            lignes.append(ligne)
            ligne, w, ajout = [], 0.0, pw
        ligne.append(p)
        w += ajout
    if ligne:
        lignes.append(ligne)
    return lignes


def _poser_lignes(lignes, origine, plancher, gap):
    """Place les lignes à plat sur `plancher`, centrées sur `origine` (x, z)."""
    profs = [max(_dims(p)[2] for p in ligne) for ligne in lignes]
    z = -(sum(profs) + gap * (len(lignes) - 1)) / 2.0
    for ligne, pr in zip(lignes, profs):
        total = sum(_dims(p)[0] for p in ligne) + gap * (len(ligne) - 1)
        x = -total / 2.0
        for p in ligne:
            mn, _ = bbox_locale(p)
            c = _centre_locale(p)
            p["pos"] = _rv([origine[0] + x + _dims(p)[0] / 2.0 - c[0],
                            plancher - mn[1], origine[1] + z + pr / 2.0 - c[2]])
            x += _dims(p)[0] + gap
        z += pr + gap


def _placer_physique(m):
    pieces = m["pieces"]
    par_id = dict((p["id"], p) for p in pieces)
    auto = [p for p in pieces if p["pos"] is None and not _est_zone(p)]
    gap = 2.0
    curseur = 0.0
    for p in [q for q in auto if _est_coque(q)]:
        c = p["contenant"]
        largeur = c["interieur"][0] + 2 * c["paroi"]
        p["pos"] = _rv([curseur + largeur / 2.0, c["interieur"][1] / 2.0 + c["paroi"], 0])
        curseur += largeur + 20
    groupes = {}
    for p in auto:
        if _est_coque(p):
            continue
        cible = p["dans"] if p["dans"] and _est_coque(par_id[p["dans"]]) else None
        groupes.setdefault(cible, []).append(p)
    for cible, liste in groupes.items():
        if cible:
            c = par_id[cible]
            origine = [c["pos"][0], c["pos"][2]] if c["pos"] else [0, 0]
            plancher = (c["pos"][1] if c["pos"] else 0) - c["contenant"]["interieur"][1] / 2.0
            largeur_max = c["contenant"]["interieur"][0]
        else:
            origine, plancher, largeur_max = [0, 0], 0.0, None
        _poser_lignes(_ranger_en_lignes(liste, largeur_max, gap), origine, plancher, gap)
    return [p["id"] for p in auto]


def _ajuster_zones(m):
    """Calcule taille/pos des zones, de l'intérieur vers l'extérieur."""
    pieces = m["pieces"]
    par_id = dict((p["id"], p) for p in pieces)
    marge = 1.2 if m["unite"] == "u" else 5.0
    zones = [p for p in pieces if _est_zone(p)]
    for z in sorted(zones, key=lambda q: len(_chaine_dans(q, par_id)), reverse=True):
        membres = [p for p in pieces if p["dans"] == z["id"]]
        c = z["contenant"]
        boites = [bbox_monde(p) for p in membres if p["pos"] is not None]
        if boites:
            mn = [min(b[0][i] for b in boites) for i in range(3)]
            mx = [max(b[1][i] for b in boites) for i in range(3)]
            centre = [(mn[i] + mx[i]) / 2.0 for i in range(3)]
        else:
            mn = mx = centre = None
        if c["ajustable"]:
            if boites:
                c["taille"] = [_r(mx[i] - mn[i] + 2 * marge) for i in range(3)]
                z["pos"] = _rv(centre)
            else:
                c["taille"] = [6, 4, 6]
                z["pos"] = z["pos"] or [0, 0, 0]
        elif z["pos"] is None:
            z["pos"] = _rv(centre) if boites else [0, 0, 0]
        if z["pos"] is None:
            z["pos"] = [0, 0, 0]


def placer(m):
    """Place les pièces sans `pos`. Renvoie les identifiants placés automatiquement."""
    if m["domaine"] == "physique":
        auto = _placer_physique(m)
    else:
        auto = _placer_logiciel(m)
    _ajuster_zones(m)
    return auto


# --------------------------------------------------------------------- ports

def _normaliser_ports(m, liens_bruts, par_id):
    """Remplit les `pos` des ports et crée le port implicite `@` là où un lien en a besoin."""
    besoin = set()
    for l in liens_bruts:
        for cle in ("de", "vers"):
            pid, port = _analyser_ref(l[cle])
            if port is None or port == "@":
                besoin.add(pid)
    for p in m["pieces"]:
        mn, mx = bbox_locale(p)
        cx, cz = (mn[0] + mx[0]) / 2.0, (mn[2] + mx[2]) / 2.0
        sans_pos = [q for q in p["ports"] if q["pos"] is None]
        for k, q in enumerate(sans_pos):
            x = mn[0] + (k + 1.0) / (len(sans_pos) + 1.0) * (mx[0] - mn[0])
            q["pos"] = _rv([x, mx[1], cz])
        if p["id"] in besoin:
            p["ports"].append({"id": "@", "nom": "@", "pos": _rv([cx, mx[1], cz]),
                               "role": "signal", "implicite": True})


def _pos_port(par_id, ref):
    p = par_id[ref["piece"]]
    q = [x for x in p["ports"] if x["id"] == ref["port"]][0]
    return [p["pos"][i] + q["pos"][i] for i in range(3)]


def _normaliser_liens(m, liens_bruts, par_id):
    res = []
    mini = 2.0 if m["unite"] == "mm" else 0.4
    for l in liens_bruts:
        ends = {}
        for cle in ("de", "vers"):
            pid, port = _analyser_ref(l[cle])
            ends[cle] = {"piece": pid, "port": port or "@"}
        if "arc" in l:
            arc = l["arc"]
        else:
            a, b = _pos_port(par_id, ends["de"]), _pos_port(par_id, ends["vers"])
            arc = max(mini, 0.1 * math.sqrt(sum((a[i] - b[i]) ** 2 for i in range(3))))
        n = {"type": l["type"], "de": ends["de"], "vers": ends["vers"], "arc": _r(arc),
             "nom": l.get("nom", ""), "statut": l.get("statut", "propose")}
        for cle in ("chiffre", "auth", "protocole", "desc", "acces"):
            if cle in l:
                n[cle] = l[cle]
        res.append(n)
    return res


# -------------------------------------------------------------- vue eclatee

def _eclater_logiciel(m):
    pieces = m["pieces"]
    rangs, groupes, nb_groupes, _ = _indices_logiciel(m)
    if not rangs:
        return
    maxh = max(_dims(p)[1] for p in pieces if p["id"] in rangs)
    maxd = max(_dims(p)[2] for p in pieces if p["id"] in rangs)
    larg = max(_dims(p)[0] for p in pieces if p["id"] in rangs)
    ky, kx = max(4.0, 1.5 * maxh), max(3.0, 0.8 * larg)
    liste = sorted(set(rangs.values()))
    mid_r, mid_g = (len(liste) - 1) / 2.0, (nb_groupes - 1) / 2.0
    for p in pieces:
        if p["eclate"] is not None:
            continue
        if p["id"] not in rangs or _est_coque(p):
            p["eclate"] = [0, 0, 0]
            continue
        dy = (mid_r - liste.index(rangs[p["id"]])) * ky
        dx = (groupes[p["id"]] - mid_g) * kx
        p["eclate"] = _rv([dx, dy, 0])


def _eclater_physique(m):
    pieces = m["pieces"]
    par_id = dict((p["id"], p) for p in pieces)
    simples = [p for p in pieces if not p["contenant"] and not p["habillage"]]
    boites = [bbox_monde(p) for p in simples] or [([0, 0, 0], [0, 0, 0])]
    glob = {"centre": [sum((b[0][i] + b[1][i]) / 2.0 for b in boites) / len(boites) for i in range(3)],
            "plancher": min(b[0][1] for b in boites),
            "hauteur": max(b[1][1] for b in boites) - min(b[0][1] for b in boites)}
    for p in pieces:
        if p["eclate"] is not None:
            continue
        if p["contenant"]:
            p["eclate"] = [0, 0, 0]
            continue
        ctx = glob
        if p["dans"] and _est_coque(par_id[p["dans"]]):
            c = par_id[p["dans"]]
            ih = c["contenant"]["interieur"][1]
            ctx = {"centre": c["pos"], "plancher": c["pos"][1] - ih / 2.0, "hauteur": ih}
        if p["habillage"]:
            p["eclate"] = _rv([0, 1.5 * ctx["hauteur"], 0])
            continue
        centre = [p["pos"][i] + _centre_locale(p)[i] for i in range(3)]
        dx = (centre[0] - ctx["centre"][0]) * 0.6
        dz = (centre[2] - ctx["centre"][2]) * 0.6
        dy = 0.1 * ctx["hauteur"] + max(0.0, centre[1] - ctx["plancher"])
        p["eclate"] = _rv([dx, dy, dz])


def eclater(m):
    """Calcule `eclate` pour les pièces qui n'en ont pas."""
    if m["domaine"] == "physique":
        _eclater_physique(m)
    else:
        _eclater_logiciel(m)
    for p in m["pieces"]:
        if p["eclate"] is None:
            p["eclate"] = [0, 0, 0]


# ---------------------------------------------------------------- verifications

class _UnionFind(object):
    def __init__(self, elements):
        self.parent = dict((e, e) for e in elements)

    def find(self, x):
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a, b):
        self.parent[self.find(a)] = self.find(b)


def _nom(m, pid):
    for p in m["pieces"]:
        if p["id"] == pid:
            return p["nom"]
    return pid


def verifier_electrique(m, infos=None):
    cat = "Électrique"
    ports = {}
    for p in m["pieces"]:
        for q in p["ports"]:
            ports[(p["id"], q["id"])] = q
    if not any(q["role"] in ("alim", "masse") for q in ports.values()):
        return []
    uf = _UnionFind(ports.keys())
    relies, internes, tous_relies = set(), set(), set()
    for l in m["liens"]:
        a, b = (l["de"]["piece"], l["de"]["port"]), (l["vers"]["piece"], l["vers"]["port"])
        # Un port « requis » est satisfait par n'importe quel lien (une antenne se relie en `meca`).
        tous_relies.update([a, b])
        if m["types_liens"][l["type"]]["role"] not in ("alim", "masse", "signal"):
            continue
        uf.union(a, b)
        relies.update([a, b])
    for ra, rb in m["liaisons_internes"]:
        a, b = tuple(_analyser_ref(ra)), tuple(_analyser_ref(rb))
        if a in ports and b in ports:
            uf.union(a, b)
            internes.update([a, b])
    reseaux = {}
    for cle in sorted(ports):
        reseaux.setdefault(uf.find(cle), []).append(cle)
    res = []

    def etiq(cle):
        return "%s:%s" % cle

    def tension(cle):
        return ports[cle].get("tension")

    court = surtension = sans_source = False
    masses_reliees = []
    for membres in reseaux.values():
        sources = [k for k in membres if ports[k]["role"] == "alim" and tension(k) is not None]
        masses = [k for k in membres if ports[k]["role"] == "masse"]
        tensions = sorted(set(tension(k) for k in sources))
        if len(tensions) > 1:
            court = True
            res.append(_v(cat, "fail", "Court-circuit entre alimentations",
                          "Alimentations de tensions différentes sur un même réseau : %s."
                          % ", ".join("%s (%s V)" % (etiq(k), _fmt(tension(k))) for k in sources),
                          [k[0] for k in sources]))
        if sources and masses:
            court = True
            res.append(_v(cat, "fail", "Court-circuit alimentation / masse",
                          "Un port d'alimentation et une masse sont sur le même réseau : %s avec %s."
                          % (", ".join(etiq(k) for k in sources), ", ".join(etiq(k) for k in masses)),
                          [k[0] for k in sources + masses]))
        # Deux broches d'un même rail sur une même pièce (3V3 doublé) restent une seule source.
        if len(tensions) == 1 and len(set(k[0] for k in sources)) > 1:
            res.append(_v(cat, "warn", "Plusieurs sources de même tension sur un réseau",
                          "%s fournissent toutes %s V : risque de courant de circulation entre sources."
                          % (", ".join(etiq(k) for k in sources), _fmt(tensions[0])),
                          [k[0] for k in sources]))
        if tensions:
            haute = max(tensions)
            for k in membres:
                tm = ports[k].get("tension_max")
                if tm is not None and haute > tm:
                    surtension = True
                    res.append(_v(cat, "fail", "Surtension sur %s" % etiq(k),
                                  "%s accepte %s V au maximum, le réseau porte %s V."
                                  % (etiq(k), _fmt(tm), _fmt(haute)), [k[0]] + [s[0] for s in sources]))
        if masses and any(k in relies or k in internes for k in masses):
            masses_reliees.append([k for k in masses if k in relies or k in internes])
        for k in membres:
            if ports[k]["role"] == "alim" and tension(k) is None and not sources:
                sans_source = True
                res.append(_v(cat, "warn", "Port non alimenté : %s" % etiq(k),
                              "Aucune source d'alimentation n'est reliée à ce port.", [k[0]]))
    if not court:
        res.append(_v(cat, "ok", "Aucun court-circuit"))
    if any("tension_max" in q for q in ports.values()) and not surtension:
        res.append(_v(cat, "ok", "Aucune surtension"))
    if len(masses_reliees) > 1:
        res.append(_v(cat, "fail", "Masses non communes",
                      "%d réseaux de masse distincts : %s." % (
                          len(masses_reliees),
                          " | ".join(", ".join(etiq(k) for k in g) for g in masses_reliees)),
                      [k[0] for g in masses_reliees for k in g]))
    elif masses_reliees:
        res.append(_v(cat, "ok", "Masse commune"))
    n_interdits = n_requis = 0
    interdit_relie = requis_libre = False
    for k in sorted(ports):
        q = ports[k]
        if q.get("interdit"):
            n_interdits += 1
            if k in relies:
                interdit_relie = True
                res.append(_v(cat, "fail", "Port interdit relié : %s" % etiq(k), q["interdit"], [k[0]]))
        if q.get("requis"):
            n_requis += 1
            if k not in tous_relies and k not in internes:
                requis_libre = True
                res.append(_v(cat, "fail", "Port requis non relié : %s" % etiq(k),
                              "Ce port doit être relié et ne l'est pas.", [k[0]]))
    # Une ligne « ok » quand tout va bien : sans elle, rien ne dit que le contrôle a tourné.
    if n_interdits and not interdit_relie:
        res.append(_v(cat, "ok", "Aucun port interdit relié (%d déclaré%s)"
                      % (n_interdits, "s" if n_interdits > 1 else "")))
    if n_requis and not requis_libre:
        res.append(_v(cat, "ok", "Tous les ports requis sont reliés (%d)" % n_requis))
    consommateurs = [k for k in ports if ports[k]["role"] == "alim" and tension(k) is None]
    if consommateurs and not sans_source:
        res.append(_v(cat, "ok", "Tous les consommateurs sont alimentés"))
    return res


def _boite_reduite(p, f, tol):
    mn, mx = bbox_forme(f)
    a = [p["pos"][i] + mn[i] + tol for i in range(3)]
    b = [p["pos"][i] + mx[i] - tol for i in range(3)]
    for i in range(3):
        if a[i] > b[i]:
            a[i] = b[i] = (a[i] + b[i]) / 2.0
    return a, b


def _recouvrement(b1, b2):
    vol = 1.0
    for i in range(3):
        ov = min(b1[1][i], b2[1][i]) - max(b1[0][i], b2[0][i])
        if ov <= EPS:
            return 0.0
        vol *= ov
    return vol


def _volume_interieur(c):
    """Boîte intérieure d'une coque ; les faces `ouvert` repoussées à l'infini."""
    ctr = c["pos"]
    h = c["contenant"]["interieur"]
    mn = [ctr[i] - h[i] / 2.0 for i in range(3)]
    mx = [ctr[i] + h[i] / 2.0 for i in range(3)]
    inf = float("inf")
    for face in c["contenant"]["ouvert"]:
        if face == "haut":
            mx[1] = inf
        elif face == "bas":
            mn[1] = -inf
        elif face == "avant":
            mx[2] = inf
        elif face == "arriere":
            mn[2] = -inf
        elif face == "gauche":
            mn[0] = -inf
        elif face == "droite":
            mx[0] = inf
    return mn, mx


def _depassements(boite, volume):
    cotes = []
    noms = ["x", "y", "z"]
    for i in range(3):
        if boite[0][i] < volume[0][i] - EPS:
            cotes.append("%s- de %s" % (noms[i], _fmt(volume[0][i] - boite[0][i])))
        if boite[1][i] > volume[1][i] + EPS:
            cotes.append("%s+ de %s" % (noms[i], _fmt(boite[1][i] - volume[1][i])))
    return cotes


def verifier_mecanique(m, infos=None):
    if m["unite"] != "mm":
        return []
    cat = "Mécanique"
    tol = m["regles"]["tolerance"]
    par_id = dict((p["id"], p) for p in m["pieces"])
    res = []
    # hors du contenant
    traversees = []
    controle, hors = 0, False
    for p in m["pieces"]:
        if not p["dans"] or p["habillage"] or not _est_coque(par_id[p["dans"]]):
            continue
        controle += 1
        vol = _volume_interieur(par_id[p["dans"]])
        notes = []
        for k, f in enumerate(p["formes"]):
            cotes = _depassements(_boite_reduite(p, f, tol), vol)
            if cotes:
                notes.append("%s dépasse (%s)" % (f.get("nom") or "forme %d" % (k + 1), ", ".join(cotes)))
        if notes:
            if p["traverse"]:
                traversees.append((p, "%s ; %s" % (p["traverse"], "; ".join(notes))))
            else:
                hors = True
                res.append(_v(cat, "fail", "Hors du contenant : %s" % p["nom"],
                              "%s, volume intérieur de « %s »." % ("; ".join(notes), par_id[p["dans"]]["nom"]),
                              [p["id"], p["dans"]]))
    for p in m["pieces"]:
        if p["traverse"] and not any(t[0] is p for t in traversees):
            traversees.append((p, p["traverse"]))
    if traversees:
        res.append(_v(cat, "warn", "Traversée de paroi : %s" % ", ".join(t[0]["nom"] for t in traversees),
                      " ; ".join("%s : %s" % (t[0]["nom"], t[1]) for t in traversees),
                      [t[0]["id"] for t in traversees]))
    if controle and not hors:
        res.append(_v(cat, "ok", "Tout tient dans son contenant"))
    # collisions
    ignorees = set(frozenset(x) for x in m["regles"]["ignorer_collisions"])
    formes = [(p, _boite_reduite(p, f, tol)) for p in m["pieces"] for f in p["formes"]]
    paires = {}
    for i in range(len(formes)):
        for j in range(i + 1, len(formes)):
            p1, b1 = formes[i]
            p2, b2 = formes[j]
            if p1 is p2 or frozenset([p1["id"], p2["id"]]) in ignorees:
                continue
            vol = _recouvrement(b1, b2)
            if vol > 0:
                cle = (p1["id"], p2["id"])
                paires[cle] = paires.get(cle, 0.0) + vol
    for (a, b), vol in sorted(paires.items()):
        res.append(_v(cat, "fail", "Collision : %s / %s" % (_nom(m, a), _nom(m, b)),
                      "Recouvrement de %s mm³ entre « %s » et « %s »." % (_fmt(vol), _nom(m, a), _nom(m, b)),
                      [a, b]))
    if not paires and len(set(p["id"] for p, _ in formes)) > 1:
        res.append(_v(cat, "ok", "Aucune collision"))
    # zones interdites
    zones = m["regles"]["zones_interdites"]
    touchees = False
    for z in zones:
        zb = (z["min"], z["max"])
        ids = [p["id"] for p, b in formes if _recouvrement(b, zb) > 0]
        if ids:
            touchees = True
            res.append(_v(cat, "fail", "Zone interdite touchée : %s" % z["nom"],
                          "Pièces dans la zone : %s." % ", ".join(_nom(m, i) for i in dict.fromkeys(ids)), ids))
    if zones and not touchees:
        res.append(_v(cat, "ok", "Aucune zone interdite touchée"))
    return res


def _composantes_fortes(noeuds, aretes):
    """Tarjan : composantes fortement connexes."""
    sys.setrecursionlimit(max(1000, 10 * len(noeuds) + 100))
    index, bas, pile, sur, res = {}, {}, [], set(), []
    compteur = [0]

    def visiter(v):
        index[v] = bas[v] = compteur[0]
        compteur[0] += 1
        pile.append(v)
        sur.add(v)
        for w in aretes.get(v, []):
            if w not in index:
                visiter(w)
                bas[v] = min(bas[v], bas[w])
            elif w in sur:
                bas[v] = min(bas[v], index[w])
        if bas[v] == index[v]:
            comp = []
            while True:
                w = pile.pop()
                sur.discard(w)
                comp.append(w)
                if w == v:
                    break
            res.append(comp)

    for n in noeuds:
        if n not in index:
            visiter(n)
    return res


def _confiance(p, par_id):
    for cid in _chaine_dans(p, par_id):
        c = par_id[cid]["contenant"]
        if c and c["type"] == "zone" and c.get("confiance") is not None:
            return c["confiance"]
    return None


def verifier_architecture(m, infos=None):
    cat = "Architecture"
    types = m["types_liens"]
    flux = [l for l in m["liens"] if types[l["type"]]["role"] == "flux"]
    logiciel = m["domaine"] in ("logiciel", "systeme")
    if not flux and not logiciel:
        return []
    par_id = dict((p["id"], p) for p in m["pieces"])
    rang = dict((c["id"], i) for i, c in enumerate(m["couches"]))
    res = []
    # couches
    remontante = saut = False
    for l in flux:
        a, b = par_id[l["de"]["piece"]], par_id[l["vers"]["piece"]]
        if a["couche"] in rang and b["couche"] in rang:
            ra, rb = rang[a["couche"]], rang[b["couche"]]
            if rb < ra:
                remontante = True
                res.append(_v(cat, "fail", "Dépendance remontante : %s → %s" % (a["nom"], b["nom"]),
                              "%s (couche « %s ») appelle %s, d'une couche plus haute (« %s »)."
                              % (a["nom"], a["couche"], b["nom"], b["couche"]), [a["id"], b["id"]]))
            elif rb - ra > 1 and m["regles"]["couches_strictes"]:
                saut = True
                res.append(_v(cat, "warn", "Saut de couche : %s → %s" % (a["nom"], b["nom"]),
                              "Le lien saute de « %s » à « %s » alors que les couches sont strictes."
                              % (a["couche"], b["couche"]), [a["id"], b["id"]]))
    if flux and m["couches"] and not remontante:
        res.append(_v(cat, "ok", "Aucune dépendance remontante"))
    if flux and m["couches"] and m["regles"]["couches_strictes"] and not saut:
        res.append(_v(cat, "ok", "Aucun saut de couche"))
    # cycles
    aretes = {}
    for l in flux:
        a, b = l["de"]["piece"], l["vers"]["piece"]
        if a != b:
            aretes.setdefault(a, []).append(b)
    cycles = [c for c in _composantes_fortes([p["id"] for p in m["pieces"]], aretes) if len(c) >= 2]
    for c in cycles:
        noms = [_nom(m, i) for i in sorted(c)]
        res.append(_v(cat, "fail", "Cycle de dépendances : %s" % " ↔ ".join(noms),
                      "Ces pièces dépendent les unes des autres, directement ou non.", sorted(c)))
    if flux and not cycles:
        res.append(_v(cat, "ok", "Aucun cycle de dépendances"))
    # point de défaillance unique
    dependants = {}
    for l in flux:
        a, b = l["de"]["piece"], l["vers"]["piece"]
        if a != b:
            dependants.setdefault(b, set()).add(a)
    fragiles = [pid for pid, d in sorted(dependants.items())
                if len(d) >= 2 and par_id[pid]["repliques"] < 2]
    if fragiles:
        res.append(_v(cat, "warn", "Points de défaillance uniques : %d pièce(s)" % len(fragiles),
                      "; ".join("%s (%d dépendants, 1 instance)" % (par_id[i]["nom"], len(dependants[i]))
                                for i in fragiles), fragiles))
    elif flux:
        res.append(_v(cat, "ok", "Aucun point de défaillance unique"))
    # frontières de confiance
    franchies, signalees = 0, False
    for l in flux:
        a, b = par_id[l["de"]["piece"]], par_id[l["vers"]["piece"]]
        ca, cb = _confiance(a, par_id), _confiance(b, par_id)
        if ca is None or cb is None or ca == cb:
            continue
        franchies += 1
        etiquette = "%s → %s (confiance %s → %s)" % (a["nom"], b["nom"], _fmt(ca), _fmt(cb))
        if l.get("chiffre") is False or l.get("auth") is False:
            signalees = True
            manque = [t for t, c in (("non chiffré", l.get("chiffre")), ("non authentifié", l.get("auth"))) if c is False]
            res.append(_v(cat, "fail", "Frontière de confiance franchie sans protection : %s" % etiquette,
                          "Le lien est %s." % " et ".join(manque), [a["id"], b["id"]]))
        elif l.get("chiffre") is None or l.get("auth") is None:
            signalees = True
            inconnu = [t for t, c in (("chiffrement", l.get("chiffre")), ("authentification", l.get("auth"))) if c is None]
            res.append(_v(cat, "warn", "Frontière de confiance : protection à confirmer : %s" % etiquette,
                          "À préciser sur le lien : %s." % " et ".join(inconnu), [a["id"], b["id"]]))
    if franchies and not signalees:
        res.append(_v(cat, "ok", "Frontières de confiance protégées",
                      "%d lien(s) franchissent une frontière, chiffrés et authentifiés." % franchies))
    # bases partagées : seuls comptent ceux qui écrivent (un tableau de bord qui lit ne couple pas)
    for p in m["pieces"]:
        if p["forme"] != "base":
            continue
        d = sorted(set(l["de"]["piece"] for l in flux
                       if l["vers"]["piece"] == p["id"] and l.get("acces") != "lecture"))
        if len(d) >= 2:
            res.append(_v(cat, "warn", "Base partagée : %s" % p["nom"],
                          "%d pièces écrivent dans la même base : %s." % (len(d), ", ".join(_nom(m, i) for i in d)),
                          [p["id"]] + d))
    # orphelines
    if logiciel:
        lies = set()
        for l in m["liens"]:
            lies.update([l["de"]["piece"], l["vers"]["piece"]])
        orphelines = [p for p in m["pieces"] if p["id"] not in lies and not p["contenant"] and not p["habillage"]]
        if orphelines:
            res.append(_v(cat, "warn", "Pièces orphelines : %d" % len(orphelines),
                          "Aucun lien pour : %s." % ", ".join(p["nom"] for p in orphelines),
                          [p["id"] for p in orphelines]))
        elif m["pieces"]:
            res.append(_v(cat, "ok", "Aucune pièce orpheline"))
    return res


def verifier_a_trancher(m, infos=None):
    cat = "À trancher"
    res = []
    couvertes = set()
    for d in m["decisions"]:
        pieces = d.get("pieces", [])
        couvertes.update(pieces)
        reco = d.get("recommandation")
        detail = "Recommandation : %s" % reco if reco else "Pas encore de recommandation."
        res.append(_v(cat, "warn", "Décision ouverte %s : %s" % (d["id"], d["titre"]), detail, pieces))
    for p in m["pieces"]:
        if p["statut"] == "decision" and p["id"] not in couvertes:
            res.append(_v(cat, "warn", "Pièce à décider : %s" % p["nom"],
                          p["statut_note"] or "Statut « decision » sans décision associée.", [p["id"]]))
    hyp_p = [p for p in m["pieces"] if p["statut"] == "hypothese"]
    hyp_l = [l for l in m["liens"] if l["statut"] == "hypothese"]
    if hyp_p or hyp_l:
        noms = [p["nom"] for p in hyp_p] + ["%s → %s" % (_nom(m, l["de"]["piece"]), _nom(m, l["vers"]["piece"]))
                                           for l in hyp_l]
        res.append(_v(cat, "warn", "%d pièce(s) et %d lien(s) en hypothèse" % (len(hyp_p), len(hyp_l)),
                      "À confirmer : %s." % ", ".join(noms),
                      [p["id"] for p in hyp_p] + [i for l in hyp_l for i in (l["de"]["piece"], l["vers"]["piece"])]))
    return res


def verifier_placement(m, infos):
    auto = infos.get("auto", []) if infos else []
    if m["domaine"] != "physique" or not auto:
        return []
    return [_v("Placement", "warn", "%d pièces placées automatiquement : positions à reprendre" % len(auto),
               "Pièces concernées : %s." % ", ".join(_nom(m, i) for i in auto), auto)]


def verifier_declarees(m, infos=None):
    res = []
    for d in m["verifications_declarees"]:
        res.append({"categorie": d["categorie"], "niveau": d["niveau"], "titre": d["titre"],
                    "detail": d.get("detail", ""), "pieces": list(d.get("pieces", [])),
                    "origine": "declaree", "source": d.get("source", "")})
    return res


def verifier(m, infos=None):
    infos = infos or {}
    res = []
    for fonction in (verifier_electrique, verifier_mecanique, verifier_architecture,
                     verifier_placement, verifier_a_trancher, verifier_declarees):
        res.extend(fonction(m, infos))
    return res


def resumer(verifications):
    r = {"ok": 0, "warn": 0, "fail": 0}
    for v in verifications:
        r[v["niveau"]] += 1
    return r


# --------------------------------------------------------------------- injecter

def construire(brut):
    """Valide, normalise et vérifie. Lève ErreurAssemblage si le modèle est invalide."""
    erreurs = valider(brut)
    if erreurs:
        raise ErreurAssemblage(erreurs, 1)
    modele, infos = normaliser(brut)
    verifs = verifier(modele, infos)
    modele.pop("verifications_declarees", None)
    return {"version": VERSION_FORMAT,
            "genere_le": datetime.datetime.now().replace(microsecond=0).isoformat(),
            "modele": modele, "verifications": verifs, "resume": resumer(verifs)}


def serialiser(payload):
    """JSON sûr pour être inséré dans une balise <script>."""
    texte = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    return texte.replace("</", "<\\/").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")


def injecter(template, payload):
    """Remplace le jeton du template par le JSON du payload."""
    n = template.count(JETON)
    if n != 1:
        raise ErreurAssemblage(["Le moteur doit contenir le jeton %s exactement une fois (trouvé : %d)." % (JETON, n)], 2)
    return template.replace(JETON, serialiser(payload))


# --------------------------------------------------------------------- CLI

def _afficher_resume(payload, chemin):
    r = payload["resume"]
    print("✔ %d ok · ⚠ %d à surveiller · ✖ %d bloquant%s" % (r["ok"], r["warn"], r["fail"], "s" if r["fail"] > 1 else ""))
    for niveau, signe, titre in (("fail", "✖", "Bloquants"), ("warn", "⚠", "À surveiller")):
        lignes = [v for v in payload["verifications"] if v["niveau"] == niveau]
        if lignes:
            print("\n%s :" % titre)
            for v in lignes:
                # Le détail complet, replié : c'est souvent lui qui dit quoi corriger.
                print("  %s %s" % (signe, v["titre"]))
                if v["detail"]:
                    print(textwrap.fill(" ".join(str(v["detail"]).split()), width=100,
                                        initial_indent="      ", subsequent_indent="      "))
    print("\nÉcrit : %s" % chemin)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Assemble un modele.json en vue éclatée HTML autonome.")
    ap.add_argument("modele", help="chemin du modele.json")
    ap.add_argument("-o", "--sortie", help="fichier HTML de sortie (défaut : à côté du modèle)")
    ap.add_argument("--json", action="store_true", help="imprime seulement le JSON des vérifications")
    ap.add_argument("--moteur", help="template HTML (défaut : ../assets/modele.html)")
    args = ap.parse_args(argv)
    ici = os.path.dirname(os.path.abspath(__file__))
    moteur = args.moteur or os.path.join(ici, "..", "assets", "modele.html")
    sortie = args.sortie or os.path.splitext(args.modele)[0] + ".html"
    try:
        brut = charger(args.modele)
        payload = construire(brut)
        try:
            with open(moteur, "r", encoding="utf-8") as f:
                template = f.read()
        except OSError as e:
            raise ErreurAssemblage(["Moteur illisible (%s) : %s" % (moteur, e)], 2)
        html = injecter(template, payload)
        with open(sortie, "w", encoding="utf-8") as f:
            f.write(html)
    except ErreurAssemblage as e:
        if e.code == 1:
            sys.stderr.write("✖ Modèle invalide : %d erreur(s)\n" % len(e.messages))
        for msg in e.messages:
            sys.stderr.write("  - %s\n" % msg)
        return e.code
    if args.json:
        print(json.dumps({"resume": payload["resume"], "verifications": payload["verifications"]},
                         ensure_ascii=False, indent=2))
    else:
        _afficher_resume(payload, sortie)
    return 0


if __name__ == "__main__":
    sys.exit(main())
