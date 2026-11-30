# -*- coding: utf-8 -*-
"""Tests de l'assembleur : python3 -m unittest (depuis scripts/)."""
import contextlib
import io
import json
import os
import tempfile
import unittest

import assembler as A


def base(**kw):
    m = {"titre": "T", "domaine": "logiciel", "types_liens": {"f": {"role": "flux"}},
         "pieces": [], "liens": []}
    m.update(kw)
    return m


def piece(pid, **kw):
    p = {"id": pid, "nom": pid.upper(), "statut": "verifie"}
    p.update(kw)
    return p


def construire(m):
    return A.construire(m)


def verifs(m, niveau=None, categorie=None):
    v = construire(m)["verifications"]
    return [x for x in v if (niveau is None or x["niveau"] == niveau)
            and (categorie is None or x["categorie"] == categorie)]


def titres(m, niveau, categorie=None):
    return [x["titre"] for x in verifs(m, niveau, categorie)]


def elec(ports_a, ports_b=None, liens=(), internes=()):
    pieces = [piece("a", ports=ports_a)]
    if ports_b is not None:
        pieces.append(piece("b", ports=ports_b))
    return base(domaine="physique", types_liens={"fil": {"role": "alim"}},
                pieces=pieces, liens=[{"type": "fil", "de": d, "vers": v} for d, v in liens],
                liaisons_internes=[list(x) for x in internes])


class TestValidation(unittest.TestCase):
    def test_modele_minimal_valide(self):
        self.assertEqual(A.valider(base(pieces=[piece("a")])), [])

    def test_reference_cassee(self):
        m = base(pieces=[piece("a")], liens=[{"type": "f", "de": "a", "vers": "zzz"}])
        e = A.valider(m)
        self.assertTrue(any(x.startswith("liens[0].vers : pièce inconnue") for x in e), e)

    def test_port_inconnu(self):
        m = base(pieces=[piece("a"), piece("b")], liens=[{"type": "f", "de": "a:X", "vers": "b"}])
        self.assertTrue(any("port inconnu" in x for x in A.valider(m)))

    def test_id_duplique_et_format(self):
        e = A.valider(base(pieces=[piece("a"), piece("a"), piece("B C")]))
        self.assertTrue(any("dupliqué" in x for x in e))
        self.assertTrue(any("invalide" in x for x in e))

    def test_cycle_dans(self):
        c = {"type": "zone"}
        m = base(pieces=[piece("a", contenant=c, dans="b"), piece("b", contenant=c, dans="a")])
        self.assertTrue(any("cycle de contenance" in x for x in A.valider(m)))

    def test_dans_sans_contenant(self):
        m = base(pieces=[piece("a"), piece("b", dans="a")])
        self.assertTrue(any("n'a pas de `contenant`" in x for x in A.valider(m)))

    def test_enumeration_chemin(self):
        m = base(pieces=[piece("a", ports=[{"id": "p", "role": "alimentation"}])])
        self.assertIn("pieces[0].ports[0].role : valeur inconnue « alimentation » (attendu : signal, alim, masse)",
                      A.valider(m))

    def test_toutes_les_erreurs_et_vecteur(self):
        m = base(domaine="x", pieces=[piece("a", pos=[1, 2])], liens=[{"type": "nul", "de": "a", "vers": "a"}])
        m["pieces"][0]["statut"] = "bof"
        self.assertGreaterEqual(len(A.valider(m)), 4)

    def test_cle_requise(self):
        e = A.valider({"domaine": "logiciel", "types_liens": {}, "pieces": [], "liens": []})
        self.assertIn("titre : clé requise manquante", e)

    def test_main_code_1_sans_ecriture(self):
        with tempfile.TemporaryDirectory() as d:
            chemin = os.path.join(d, "m.json")
            with open(chemin, "w") as f:
                json.dump(base(pieces=[piece("a")], liens=[{"type": "f", "de": "a", "vers": "z"}]), f)
            moteur = os.path.join(d, "t.html")
            with open(moteur, "w") as f:
                f.write("<script>window.VUE = %s;</script>" % A.JETON)
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(A.main([chemin, "--moteur", moteur]), 1)
            self.assertFalse(os.path.exists(os.path.join(d, "m.html")))


class TestElectrique(unittest.TestCase):
    def test_court_circuit_tensions(self):
        m = elec([{"id": "v33", "role": "alim", "tension": 3.3}], [{"id": "v5", "role": "alim", "tension": 5}],
                 [("a:v33", "b:v5")])
        self.assertIn("Court-circuit entre alimentations", titres(m, "fail"))

    def test_court_circuit_alim_masse(self):
        m = elec([{"id": "v", "role": "alim", "tension": 5}], [{"id": "g", "role": "masse"}], [("a:v", "b:g")])
        self.assertIn("Court-circuit alimentation / masse", titres(m, "fail"))

    def test_pas_de_court_circuit(self):
        m = elec([{"id": "v", "role": "alim", "tension": 5}], [{"id": "vin", "role": "alim"}], [("a:v", "b:vin")])
        self.assertIn("Aucun court-circuit", titres(m, "ok"))
        self.assertEqual(titres(m, "fail"), [])

    def test_deux_sources_meme_tension(self):
        m = elec([{"id": "v", "role": "alim", "tension": 5}], [{"id": "w", "role": "alim", "tension": 5}],
                 [("a:v", "b:w")])
        self.assertTrue(any("même tension" in t for t in titres(m, "warn")))

    def test_surtension(self):
        m = elec([{"id": "v", "role": "alim", "tension": 5}],
                 [{"id": "vcc", "role": "alim", "tension_max": 3.6}], [("a:v", "b:vcc")])
        self.assertTrue(any(t.startswith("Surtension") for t in titres(m, "fail")))

    def test_pas_de_surtension(self):
        m = elec([{"id": "v", "role": "alim", "tension": 3.3}],
                 [{"id": "vcc", "role": "alim", "tension_max": 3.6}], [("a:v", "b:vcc")])
        self.assertIn("Aucune surtension", titres(m, "ok"))

    def test_masses_non_communes(self):
        m = elec([{"id": "g1", "role": "masse"}, {"id": "g2", "role": "masse"}],
                 [{"id": "g3", "role": "masse"}, {"id": "g4", "role": "masse"}],
                 [("a:g1", "b:g3")])
        m["liens"].append({"type": "fil", "de": "a:g2", "vers": "b:g4"})
        self.assertIn("Masses non communes", titres(m, "fail"))

    def test_masse_commune_via_liaison_interne(self):
        m = elec([{"id": "g1", "role": "masse"}, {"id": "g2", "role": "masse"}],
                 [{"id": "g3", "role": "masse"}, {"id": "g4", "role": "masse"}],
                 [("a:g1", "b:g3"), ("a:g2", "b:g4")], internes=[("a:g1", "a:g2")])
        self.assertIn("Masse commune", titres(m, "ok"))
        self.assertNotIn("Masses non communes", titres(m, "fail"))

    def test_port_interdit_relie(self):
        m = elec([{"id": "io", "interdit": "broche de démarrage"}], [{"id": "x"}], [("a:io", "b:x")])
        m["pieces"][0]["ports"].append({"id": "v", "role": "alim", "tension": 3})
        f = verifs(m, "fail")
        self.assertTrue(any(x["detail"] == "broche de démarrage" for x in f))

    def test_port_interdit_libre(self):
        m = elec([{"id": "io", "interdit": "raison"}, {"id": "v", "role": "alim", "tension": 3}], [{"id": "x"}])
        self.assertEqual(titres(m, "fail"), [])
        self.assertIn("Aucun port interdit relié (1 déclaré)", titres(m, "ok"))

    def test_ports_requis_tous_relies(self):
        m = elec([{"id": "v", "role": "alim", "tension": 3, "requis": True}],
                 [{"id": "vin", "role": "alim"}], [("a:v", "b:vin")])
        self.assertIn("Tous les ports requis sont reliés (1)", titres(m, "ok"))

    def test_pas_de_ligne_ok_sans_port_declare(self):
        m = elec([{"id": "v", "role": "alim", "tension": 3}], [{"id": "vin", "role": "alim"}], [("a:v", "b:vin")])
        self.assertFalse(any("port" in t.lower() for t in titres(m, "ok")))

    def test_resume_affiche_le_detail_complet(self):
        long = "mot " * 80
        payload = {"resume": {"ok": 0, "warn": 1, "fail": 0},
                   "verifications": [{"niveau": "warn", "titre": "T", "detail": long + "FIN"}]}
        sortie = io.StringIO()
        with contextlib.redirect_stdout(sortie):
            A._afficher_resume(payload, "x.html")
        self.assertIn("FIN", sortie.getvalue())

    def test_port_requis_non_relie(self):
        m = elec([{"id": "v", "role": "alim", "tension": 3, "requis": True}, {"id": "r", "requis": True}],
                 [{"id": "x"}], [])
        self.assertTrue(any("requis non relié" in t for t in titres(m, "fail")))

    def test_non_alimente(self):
        m = elec([{"id": "v", "role": "alim", "tension": 5}], [{"id": "vin", "role": "alim"}], [])
        self.assertTrue(any("non alimenté" in t for t in titres(m, "warn")))

    def test_famille_absente_sans_alim(self):
        m = base(domaine="physique", pieces=[piece("a", ports=[{"id": "s"}])])
        self.assertEqual(verifs(m, categorie="Électrique"), [])


def coque_modele(formes_p, **piece_kw):
    return base(domaine="physique", pieces=[
        piece("boite", contenant={"type": "coque", "interieur": [100, 50, 80], "paroi": 2, "ouvert": ["haut"]},
              pos=[0, 25, 0]),
        piece("p", dans="boite", pos=[0, 0, 0], formes=formes_p, **piece_kw)])


class TestMecanique(unittest.TestCase):
    def test_tient_dedans(self):
        m = coque_modele([{"type": "boite", "taille": [20, 5, 20], "pos": [0, 5, 0]}])
        self.assertIn("Tout tient dans son contenant", titres(m, "ok"))
        self.assertEqual(titres(m, "fail"), [])

    def test_hors_du_contenant(self):
        m = coque_modele([{"type": "boite", "taille": [200, 5, 20], "pos": [0, 5, 0]}])
        self.assertTrue(any(t.startswith("Hors du contenant") for t in titres(m, "fail")))

    def test_face_ouverte_non_bloquante(self):
        m = coque_modele([{"type": "boite", "taille": [20, 5, 20], "pos": [0, 60, 0]}])
        self.assertEqual(titres(m, "fail"), [])

    def test_traversee_en_warn(self):
        m = coque_modele([{"type": "cylindre", "rayon": 5, "hauteur": 200, "axe": "x", "pos": [0, 5, 0]}],
                         traverse="câble USB sortant par la paroi")
        self.assertEqual(titres(m, "fail"), [])
        t = [x for x in verifs(m, "warn") if x["titre"].startswith("Traversée de paroi")]
        self.assertEqual(len(t), 1)
        self.assertIn("câble USB", t[0]["detail"])

    def test_tolerance_contact_ok(self):
        m = base(domaine="physique", pieces=[
            piece("a", pos=[0, 0, 0], taille=[10, 10, 10]), piece("b", pos=[10, 0, 0], taille=[10, 10, 10])])
        self.assertIn("Aucune collision", titres(m, "ok"))

    def test_collision(self):
        m = base(domaine="physique", pieces=[
            piece("a", pos=[0, 0, 0], taille=[10, 10, 10]), piece("b", pos=[5, 0, 0], taille=[10, 10, 10])])
        f = [x for x in verifs(m, "fail") if x["titre"].startswith("Collision")]
        self.assertEqual(len(f), 1)
        self.assertIn("mm³", f[0]["detail"])

    def test_collision_ignoree(self):
        m = base(domaine="physique", regles={"ignorer_collisions": [["a", "b"]]}, pieces=[
            piece("a", pos=[0, 0, 0], taille=[10, 10, 10]), piece("b", pos=[5, 0, 0], taille=[10, 10, 10])])
        self.assertEqual(titres(m, "fail"), [])

    def test_zone_interdite(self):
        z = {"nom": "Vis", "min": [-3, -3, -3], "max": [3, 3, 3]}
        m = base(domaine="physique", regles={"zones_interdites": [z]},
                 pieces=[piece("a", pos=[0, 0, 0], taille=[10, 10, 10])])
        self.assertIn("Zone interdite touchée : Vis", titres(m, "fail"))
        m["regles"]["zones_interdites"][0]["min"] = [50, 50, 50]
        m["regles"]["zones_interdites"][0]["max"] = [60, 60, 60]
        self.assertIn("Aucune zone interdite touchée", titres(m, "ok"))

    def test_pas_de_mecanique_en_unites(self):
        m = base(pieces=[piece("a", pos=[0, 0, 0]), piece("b", pos=[0, 0, 0])])
        self.assertEqual(verifs(m, categorie="Mécanique"), [])


def archi(liens, pieces=None, **kw):
    pieces = pieces or [piece("web", couche="haut"), piece("api", couche="milieu"), piece("db", couche="bas")]
    return base(couches=[{"id": "haut"}, {"id": "milieu"}, {"id": "bas"}], pieces=pieces,
                liens=[dict({"type": "f"}, de=d, vers=v, **e) for d, v, e in liens], **kw)


class TestArchitecture(unittest.TestCase):
    def test_remontante(self):
        self.assertTrue(any(t.startswith("Dépendance remontante") for t in titres(archi([("db", "web", {})]), "fail")))

    def test_descendante_ok(self):
        m = archi([("web", "api", {}), ("api", "db", {})])
        self.assertEqual(titres(m, "fail"), [])
        self.assertIn("Aucune dépendance remontante", titres(m, "ok"))

    def test_saut_de_couche_strict(self):
        m = archi([("web", "db", {})], regles={"couches_strictes": True})
        self.assertTrue(any(t.startswith("Saut de couche") for t in titres(m, "warn")))
        self.assertFalse(any(t.startswith("Saut de couche") for t in titres(archi([("web", "db", {})]), "warn")))

    def test_cycle(self):
        m = archi([("api", "db", {}), ("db", "api", {})], pieces=[piece("api"), piece("db")])
        self.assertTrue(any(t.startswith("Cycle") for t in titres(m, "fail")))

    def test_spof(self):
        m = archi([("web", "db", {}), ("api", "db", {})])
        self.assertTrue(any(t.startswith("Points de défaillance") for t in titres(m, "warn")))

    def test_spof_replique(self):
        ps = [piece("web", couche="haut"), piece("api", couche="milieu"), piece("db", couche="bas", repliques=2)]
        m = archi([("web", "db", {}), ("api", "db", {})], pieces=ps)
        self.assertFalse(any(t.startswith("Points de défaillance") for t in titres(m, "warn")))

    def _zones(self, extra):
        ps = [piece("net", contenant={"type": "zone", "confiance": 0}),
              piece("prive", contenant={"type": "zone", "confiance": 3}),
              piece("front", dans="net"), piece("api", dans="prive")]
        return base(pieces=ps, liens=[dict({"type": "f", "de": "front", "vers": "api"}, **extra)])

    def test_frontiere_fail(self):
        self.assertTrue(any(t.startswith("Frontière") for t in titres(self._zones({"chiffre": False, "auth": True}), "fail")))

    def test_frontiere_warn(self):
        m = self._zones({"chiffre": True})
        self.assertTrue(any(t.startswith("Frontière") for t in titres(m, "warn")))
        self.assertEqual([t for t in titres(m, "fail")], [])

    def test_frontiere_ok(self):
        m = self._zones({"chiffre": True, "auth": True})
        self.assertIn("Frontières de confiance protégées", titres(m, "ok"))

    def test_base_partagee(self):
        ps = [piece("a"), piece("b"), piece("bdd", forme="base")]
        m = base(pieces=ps, liens=[{"type": "f", "de": "a", "vers": "bdd"}, {"type": "f", "de": "b", "vers": "bdd"}])
        self.assertTrue(any(t.startswith("Base partagée") for t in titres(m, "warn")))
        m["liens"].pop()
        self.assertFalse(any(t.startswith("Base partagée") for t in titres(m, "warn")))

    def test_base_lue_seulement_pas_partagee(self):
        ps = [piece("a"), piece("tdb"), piece("bdd", forme="base")]
        m = base(pieces=ps, liens=[{"type": "f", "de": "a", "vers": "bdd"},
                                   {"type": "f", "de": "tdb", "vers": "bdd", "acces": "lecture"}])
        self.assertFalse(any(t.startswith("Base partagée") for t in titres(m, "warn")))

    def test_acces_invalide(self):
        m = base(pieces=[piece("a"), piece("b")], liens=[{"type": "f", "de": "a", "vers": "b", "acces": "lire"}])
        self.assertTrue(any("liens[0].acces" in x for x in A.valider(m)))

    def test_orpheline(self):
        m = base(pieces=[piece("a"), piece("b"), piece("seule")], liens=[{"type": "f", "de": "a", "vers": "b"}])
        w = [x for x in verifs(m, "warn") if x["titre"].startswith("Pièces orphelines")]
        self.assertEqual(w[0]["pieces"], ["seule"])


class TestATrancher(unittest.TestCase):
    def test_decision_et_piece_non_couverte(self):
        m = base(pieces=[piece("a", statut="decision", statut_note="levier ou bascule"),
                         piece("b", statut="decision"), piece("c", statut="hypothese")],
                 decisions=[{"id": "D1", "titre": "Choix", "pieces": ["a"], "recommandation": "levier"}])
        t = titres(m, "warn", "À trancher")
        self.assertIn("Décision ouverte D1 : Choix", t)
        self.assertIn("Pièce à décider : B", t)
        self.assertNotIn("Pièce à décider : A", t)
        self.assertIn("1 pièce(s) et 0 lien(s) en hypothèse", t)
        d = [x for x in verifs(m, "warn") if x["titre"].startswith("Décision")][0]
        self.assertIn("levier", d["detail"])

    def test_declarees_recopiees(self):
        m = base(pieces=[piece("a")], verifications_declarees=[
            {"categorie": "Mécanique", "niveau": "ok", "titre": "Antenne", "detail": "3 mm", "source": "calcul"}])
        d = [x for x in verifs(m) if x["origine"] == "declaree"]
        self.assertEqual(len(d), 1)
        self.assertEqual(d[0]["source"], "calcul")


class TestPlacement(unittest.TestCase):
    def _modele_logiciel(self):
        ps = [piece("z1", contenant={"type": "zone", "confiance": 1}),
              piece("z2", contenant={"type": "zone", "confiance": 3}, dans="z1"),
              piece("web", couche="haut", forme="client", dans="z1"),
              piece("api", couche="milieu", forme="service", dans="z1"),
              piece("api2", couche="milieu", forme="service", dans="z1"),
              piece("db", couche="bas", forme="base", dans="z2"),
              piece("cache", couche="bas", forme="cache", dans="z2"),
              piece("ext", forme="externe"), piece("libre")]
        return base(couches=[{"id": "haut"}, {"id": "milieu"}, {"id": "bas"}], pieces=ps)

    def test_aucun_chevauchement_logiciel(self):
        mod = construire(self._modele_logiciel())["modele"]
        feuilles = [p for p in mod["pieces"] if not p["contenant"]]
        for i, p in enumerate(feuilles):
            for q in feuilles[i + 1:]:
                b1, b2 = A.bbox_monde(p), A.bbox_monde(q)
                self.assertEqual(A._recouvrement(b1, b2), 0.0, (p["id"], q["id"]))

    def test_zones_sur_couches_distinctes_empilees(self):
        # Deux zones sans couche commune partagent la même bande en x au lieu de s'étaler.
        m = base(couches=[{"id": "c0"}, {"id": "c1"}],
                 pieces=[piece("z1", contenant={"type": "zone"}), piece("z2", contenant={"type": "zone"}),
                         piece("haut", couche="c0", dans="z1", forme="service"),
                         piece("bas", couche="c1", dans="z2", forme="service")],
                 liens=[{"type": "f", "de": "haut", "vers": "bas"}])
        mod = construire(m)["modele"]
        par = dict((p["id"], p) for p in mod["pieces"])
        self.assertAlmostEqual(par["haut"]["pos"][0], par["bas"]["pos"][0], places=3)
        bz1, bz2 = A.bbox_monde(par["z1"]), A.bbox_monde(par["z2"])
        self.assertEqual(A._recouvrement(bz1, bz2), 0.0)

    def test_rangees_par_couche(self):
        mod = construire(self._modele_logiciel())["modele"]
        y = dict((p["id"], p["pos"][1]) for p in mod["pieces"])
        self.assertGreater(y["web"], y["api"])
        self.assertGreater(y["api"], y["db"])
        self.assertGreater(y["db"], y["libre"])

    def test_zone_ajustee_englobe(self):
        mod = construire(self._modele_logiciel())["modele"]
        par = dict((p["id"], p) for p in mod["pieces"])
        for zid in ("z1", "z2"):
            z = par[zid]
            self.assertTrue(z["contenant"]["ajustable"])
            zmn, zmx = A.bbox_monde(z)
            for p in mod["pieces"]:
                if p["dans"] == zid:
                    mn, mx = A.bbox_monde(p)
                    for i in range(3):
                        self.assertLessEqual(zmn[i], mn[i] + 1e-6)
                        self.assertGreaterEqual(zmx[i], mx[i] - 1e-6)
        zmn, zmx = A.bbox_monde(par["z1"])
        mn, mx = A.bbox_monde(par["z2"])
        self.assertTrue(all(zmn[i] <= mn[i] and zmx[i] >= mx[i] for i in range(3)))

    def test_zone_avec_taille_non_ajustable(self):
        ps = [piece("z", contenant={"type": "zone", "taille": [10, 10, 10]}, pos=[0, 0, 0]), piece("a", dans="z")]
        mod = construire(base(pieces=ps))["modele"]
        self.assertFalse(mod["pieces"][0]["contenant"]["ajustable"])
        self.assertEqual(mod["pieces"][0]["contenant"]["taille"], [10, 10, 10])

    def test_physique_place_a_plat_et_avertit(self):
        m = base(domaine="physique", pieces=[
            piece("boite", contenant={"type": "coque", "interieur": [100, 50, 80], "paroi": 2}, pos=[0, 25, 0]),
            piece("a", dans="boite", taille=[20, 5, 20]), piece("b", dans="boite", taille=[20, 8, 20])])
        r = construire(m)
        mod = {p["id"]: p for p in r["modele"]["pieces"]}
        for pid in ("a", "b"):
            self.assertAlmostEqual(A.bbox_monde(mod[pid])[0][1], 0.0)
        w = [x for x in r["verifications"] if "placées automatiquement" in x["titre"]]
        self.assertEqual(len(w), 1)
        self.assertEqual(w[0]["niveau"], "warn")
        self.assertTrue(w[0]["titre"].startswith("2 pièces"))
        self.assertEqual(titres(m, "fail"), [])

    def test_physique_sans_auto_pas_d_avertissement(self):
        m = base(domaine="physique", pieces=[piece("a", pos=[0, 0, 0], taille=[1, 1, 1])])
        self.assertFalse([x for x in verifs(m) if "automatiquement" in x["titre"]])


class TestEclate(unittest.TestCase):
    def test_logiciel_couches_s_ecartent(self):
        ps = [piece("web", couche="haut"), piece("api", couche="milieu"), piece("db", couche="bas")]
        mod = construire(base(couches=[{"id": "haut"}, {"id": "milieu"}, {"id": "bas"}], pieces=ps))["modele"]
        e = dict((p["id"], p["eclate"]) for p in mod["pieces"])
        self.assertGreater(e["web"][1], 0)
        self.assertEqual(e["api"][1], 0)
        self.assertLess(e["db"][1], 0)

    def test_eclate_explicite_conserve(self):
        mod = construire(base(pieces=[piece("a", eclate=[1, 2, 3])]))["modele"]
        self.assertEqual(mod["pieces"][0]["eclate"], [1, 2, 3])

    def test_physique_habillage_monte_et_coque_fixe(self):
        m = base(domaine="physique", pieces=[
            piece("boite", contenant={"type": "coque", "interieur": [100, 40, 80]}, pos=[0, 20, 0]),
            piece("capot", habillage=True, dans="boite", pos=[0, 42, 0], taille=[100, 2, 80]),
            piece("carte", dans="boite", pos=[30, 3, 0], taille=[20, 2, 20])])
        e = dict((p["id"], p["eclate"]) for p in construire(m)["modele"]["pieces"])
        self.assertEqual(e["boite"], [0, 0, 0])
        self.assertAlmostEqual(e["capot"][1], 60)
        self.assertGreater(e["carte"][0], 0)
        self.assertGreater(e["carte"][1], 0)


class TestNormalisation(unittest.TestCase):
    def test_port_implicite_et_arc(self):
        ps = [piece("a", pos=[0, 0, 0], taille=[2, 2, 2]), piece("b", pos=[100, 0, 0], taille=[2, 2, 2])]
        mod = construire(base(pieces=ps, liens=[{"type": "f", "de": "a", "vers": "b"}]))["modele"]
        a = mod["pieces"][0]
        self.assertEqual(a["ports"][0]["id"], "@")
        self.assertTrue(a["ports"][0]["implicite"])
        self.assertEqual(a["ports"][0]["pos"], [0, 1, 0])
        l = mod["liens"][0]
        self.assertEqual(l["de"], {"piece": "a", "port": "@"})
        self.assertAlmostEqual(l["arc"], 10.0, places=1)
        self.assertEqual(l["statut"], "propose")
        self.assertTrue(mod["types_liens"]["f"]["sens"])

    def test_ports_repartis_sur_le_dessus(self):
        p = piece("a", pos=[0, 0, 0], taille=[10, 2, 4], ports=[{"id": "p1"}, {"id": "p2"}, {"id": "p3", "pos": [0, 0, 0]}])
        mod = construire(base(domaine="physique", pieces=[p]))["modele"]
        ports = dict((q["id"], q) for q in mod["pieces"][0]["ports"])
        self.assertEqual(ports["p1"]["pos"][1], 1)
        self.assertLess(ports["p1"]["pos"][0], ports["p2"]["pos"][0])
        self.assertEqual(ports["p3"]["pos"], [0, 0, 0])

    def test_defauts_et_palette(self):
        mod = construire(base(types_liens={"a": {}, "b": {}}, pieces=[piece("x", forme="base")]))["modele"]
        self.assertEqual(mod["unite"], "u")
        self.assertNotEqual(mod["types_liens"]["a"]["couleur"], mod["types_liens"]["b"]["couleur"])
        f = mod["pieces"][0]["formes"][0]
        self.assertEqual((f["type"], f["rayon"], f["hauteur"]), ("cylindre", 1.8, 2.6))
        self.assertEqual(mod["pieces"][0]["couleur"], "#3d8b6e")
        self.assertEqual(mod["sous_titre"], "")

    def test_taille_et_unite_physique(self):
        m = base(domaine="physique", pieces=[piece("x", pos=[0, 0, 0], taille=[4, 5, 6]), piece("y", pos=[50, 0, 0])])
        mod = construire(m)["modele"]
        self.assertEqual(mod["unite"], "mm")
        self.assertEqual(mod["pieces"][0]["formes"][0]["taille"], [4, 5, 6])
        self.assertEqual(mod["pieces"][1]["formes"][0]["taille"], [10, 10, 10])

    def test_resume(self):
        r = construire(base(pieces=[piece("a")]))
        self.assertEqual(r["version"], 1)
        self.assertEqual(sum(r["resume"].values()), len(r["verifications"]))


class TestInjection(unittest.TestCase):
    def test_jeton_absent(self):
        with self.assertRaises(A.ErreurAssemblage):
            A.injecter("<script></script>", {})

    def test_jeton_double(self):
        with self.assertRaises(A.ErreurAssemblage) as c:
            A.injecter(A.JETON + A.JETON, {})
        self.assertIn("2", str(c.exception))

    def test_script_echappe(self):
        m = base(pieces=[piece("a", desc="</script><b>é</b>")])
        html = A.injecter("<script>window.VUE = %s;</script>" % A.JETON, construire(m))
        self.assertEqual(html.count("</script>"), 1)
        self.assertIn("<\\/script>", html)
        self.assertIn("é", html)
        corps = html[len("<script>window.VUE = "):-len(";</script>")]
        self.assertEqual(json.loads(corps)["modele"]["pieces"][0]["desc"], "</script><b>é</b>")

    def test_main_de_bout_en_bout(self):
        with tempfile.TemporaryDirectory() as d:
            chemin = os.path.join(d, "m.json")
            with open(chemin, "w") as f:
                json.dump(base(pieces=[piece("a")]), f)
            moteur = os.path.join(d, "t.html")
            with open(moteur, "w") as f:
                f.write("<script>window.VUE = %s;</script>" % A.JETON)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(A.main([chemin, "--moteur", moteur]), 0)
            with open(os.path.join(d, "m.html"), encoding="utf-8") as f:
                self.assertNotIn(A.JETON, f.read())


class TestRotation(unittest.TestCase):
    def modele(self, **kw):
        return construire(base(domaine="physique", pieces=[piece("a", pos=[0, 0, 0], **kw)]))["modele"]["pieces"][0]

    def test_quart_de_tour_autour_de_y(self):
        p = self.modele(rot=[0, 90, 0], formes=[{"type": "boite", "taille": [10, 2, 4], "pos": [5, 0, 0]}],
                        ports=[{"id": "q", "pos": [5, 1, 0]}])
        self.assertEqual(p["formes"][0]["taille"], [4, 2, 10])
        self.assertEqual(p["formes"][0]["pos"], [0, 0, -5])
        self.assertEqual(p["ports"][0]["pos"], [0, 1, -5])
        self.assertEqual(p["rot"], [0, 90, 0])

    def test_retourne_autour_de_x(self):
        p = self.modele(rot=[180, 0, 0], formes=[{"type": "boite", "taille": [10, 2, 4], "pos": [1, 2, 3]}],
                        ports=[{"id": "q", "pos": [1, 2, 3]}])
        self.assertEqual(p["formes"][0]["taille"], [10, 2, 4])
        self.assertEqual(p["ports"][0]["pos"], [1, -2, -3])

    def test_ordre_x_puis_y(self):
        # x à 90 envoie y sur z, puis y à 90 envoie z sur x.
        p = self.modele(rot=[90, 90, 0], ports=[{"id": "q", "pos": [0, 1, 0]}])
        self.assertEqual(p["ports"][0]["pos"], [1, 0, 0])

    def test_axe_du_cylindre(self):
        p = self.modele(rot=[90, 0, 0], formes=[{"type": "cylindre", "rayon": 2, "hauteur": 10}])
        self.assertEqual(p["formes"][0]["axe"], "z")

    def test_sans_rotation_inchange(self):
        p = self.modele(formes=[{"type": "boite", "taille": [10, 2, 4], "pos": [5, 0, 0]}])
        self.assertEqual(p["formes"][0]["taille"], [10, 2, 4])
        self.assertEqual(p["rot"], [0, 0, 0])

    def test_angle_non_droit_refuse(self):
        e = A.valider(base(pieces=[piece("a", rot=[0, 45, 0])]))
        self.assertTrue(any("multiples de 90" in x for x in e), e)

    def test_contenant_tourne_refuse(self):
        e = A.valider(base(pieces=[piece("a", rot=[0, 90, 0], contenant={"type": "zone"})]))
        self.assertTrue(any("contenant ne se tourne pas" in x for x in e), e)

    def test_rotation_comptee_dans_la_contenance(self):
        # 90 mm le long de z ne tient pas dans 80 ; tourné d'un quart de tour, il tient dans 100.
        droit = coque_modele([{"type": "boite", "taille": [10, 4, 90], "pos": [0, 10, 0]}])
        tourne = coque_modele([{"type": "boite", "taille": [10, 4, 90], "pos": [0, 10, 0]}], rot=[0, 90, 0])
        self.assertTrue(any(t.startswith("Hors du contenant") for t in titres(droit, "fail")))
        self.assertIn("Tout tient dans son contenant", titres(tourne, "ok"))


if __name__ == "__main__":
    unittest.main()
