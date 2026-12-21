"""
Wilhelmsburger Gründach-Atlas — geprüfter Bestand (v5.3, fortgeführt in v5.4)

Der Modelllauf in `build_wga_v5.py` liefert Vorschläge. Dieses Skript setzt die
visuelle Nachkartierung darauf und macht daraus einen belegten Bestand. Das
Modell läuft dabei nicht erneut.

Drei Dinge unterscheiden das Ergebnis vom reinen Modellstand:

  1. Jedes Objekt trägt seine Herkunft. Ob ein Eintrag vom Modell stammt, von
     Hand bestätigt, von Hand hinzugefügt oder aus 2022 fortgeschrieben wurde,
     ist am Objekt ablesbar.

  2. 2024 wird fortgeschrieben, nicht neu erhoben. Aus dem Bestand fällt nur,
     wessen Rückbau belegt ist. Ein Dach, das 2024 unter einem Baum liegt,
     bleibt im Bestand — es ist nicht verschwunden, nur verdeckt.

  3. Gebäude, die in einem Jahrgang im Luftbild nicht vorhanden sind, fallen für
     diesen Jahrgang heraus. ALKIS führt sie, gebaut waren sie noch nicht.

Die Geometrie wird nicht aus der Prüfliste übernommen, sondern neu aus der
aktuellen Bezugsgeometrie gezogen. Sonst würde eine spätere Änderung der
Geometriedefinition (etwa die Aufnahme der Dachterrassen in v5.4) im geprüften
Bestand nicht ankommen.

Aufruf aus dem Projektwurzelverzeichnis, nach `build_wga_v5.py`:
    python3 WGA_v5/build/build_wga_v53.py
"""

import json
import re
import warnings
from pathlib import Path

import geopandas as gpd
import pandas as pd

import build_wga_v5 as B

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "WGA_v5" / "data"
NK = ROOT / "WGA_v5" / "nachkartierung"

VERSION = B.VERSION

JA = "gruendach"
NEIN = "kein_gruendach"
UNKLAR = "nicht_bewertbar"
FEHLT = "gebaeude_fehlt"

# Herkunft eines Eintrags im veröffentlichten Bestand
H_BESTAETIGT = "modell_bestaetigt"      # Modell sagte Gründach, Prüfung bestätigt
H_ERGAENZT = "haendisch_ergaenzt"       # Modell sagte nein, Prüfung sagt Gründach
H_STICHPROBE = "stichprobe_gefunden"    # in der Zufallsstichprobe entdeckt
H_FORTGESCHRIEBEN = "fortgeschrieben"   # aus 2022 übernommen, 2024 nicht beurteilbar
H_UNKLAR = "nicht_bewertbar"            # Verdacht besteht, Beurteilung unmöglich
H_UNGEPRUEFT = "modell_ungeprueft"      # erst nach der Nachkartierung dazugekommen


def fehljahre(bemerkung):
    """Liest aus der Bemerkung, in welchen Jahrgängen das Gebäude fehlt.

    Die Bemerkungen sind frei formuliert ("fehlt in beiden Jahrgängen",
    "Gebäude fehlt 2024", "Fehlt in 2022"). Ausgewertet wird deshalb auf
    Schlüsselwörter, nicht auf exakten Wortlaut.
    """
    b = (bemerkung or "").lower()
    if "beiden" in b:
        return {"2022", "2024"}
    jahre = set(re.findall(r"20(?:22|24)", b))
    return jahre or {"2022", "2024"}     # ohne Angabe konservativ: beide


def lade_pruefliste():
    p = gpd.read_file(NK / "pruefliste.gpkg", layer="pruefliste")
    p = p[~p.geometry.isna()].drop_duplicates(subset="oid", keep="first")
    for c in ["urteil_2022", "urteil_2024", "fehlerkategorie", "bemerkung"]:
        p[c] = p[c].fillna("").astype(str).str.strip()
    offen = ~(p.urteil_2022.isin([JA, NEIN, UNKLAR])
              & p.urteil_2024.isin([JA, NEIN, UNKLAR]))
    if offen.any():
        raise SystemExit(
            f"{int(offen.sum())} Objekte sind unvollständig beurteilt "
            f"(lfd {', '.join(map(str, p[offen].lfd))}). Der geprüfte Bestand "
            f"setzt eine vollständige Nachkartierung voraus.")

    # Gebäude, die im Luftbild eines Jahrgangs nicht stehen
    fehlt = {}
    for _, r in p[p.fehlerkategorie == FEHLT].iterrows():
        fehlt[r.oid] = fehljahre(r.bemerkung)
    print(f"Prüfliste: {len(p)} Objekte, vollständig beurteilt. "
          f"{len(fehlt)} Gebäude mit fehlendem Baubestand.")
    return p.set_index("oid"), fehlt


def bezugsgeometrie_je_jahr():
    """Aktuelle Bezugsgeometrie, damit Geometrieänderungen hier ankommen."""
    umring_gdf = B.lade_umring()
    umring = umring_gdf.geometry.union_all()
    alle_teil = B.lade_teilflaechen(umring_gdf.total_bounds)
    geb = alle_teil.dissolve(by="gebaeude_id").reset_index()[["gebaeude_id", "geometry"]]
    lookup = dict(zip(geb.gebaeude_id, geb.geometry))
    out = {}
    for jahr in ["2022", "2024"]:
        G = B.bezugsgeometrie(B.lade_alkis(jahr, umring), lookup)
        G["dach_m2"] = G.area.round(1)
        out[jahr] = G.set_index("oid")
        print(f"  Bezugsgeometrie {jahr}: {len(G)} Gebäude")
    return out


def modellstand(jahr):
    """Modellwerte des Jahrgangs, indiziert über die Gebäudekennung."""
    g = gpd.read_file(OUT / f"gruendaecher_{jahr}.geojson")
    return g.set_index("oid")[["gruen_m2", "anteil", "klasse"]]


def herkunft_von(oid, jahr, p, im_bestand22=None):
    if oid not in p.index:
        return H_UNGEPRUEFT
    zeile = p.loc[oid]
    if im_bestand22 and zeile[f"urteil_{jahr}"] == UNKLAR:
        return H_FORTGESCHRIEBEN
    if zeile.gruppe == "stichprobe":
        return H_STICHPROBE
    # Der Modellbefund kommt aus der Prüfliste, nicht aus `modellstand()`.
    # Dieses Skript überschreibt `gruendaecher_{jahr}.geojson`; danach trägt
    # dort jedes veröffentlichte Objekt klasse="gruendach". Ein zweiter Lauf
    # hielte sonst jedes handkartierte Dach für modellbestätigt.
    return H_BESTAETIGT if zeile[f"modell_{jahr}"] == "gruendach" else H_ERGAENZT


def main():
    p, fehlt = lade_pruefliste()
    geo = bezugsgeometrie_je_jahr()
    modell = {j: modellstand(j) for j in ["2022", "2024"]}

    def existiert(oid, jahr):
        return oid in geo[jahr].index and jahr not in fehlt.get(oid, set())

    def urteil(oid, jahr):
        return p.loc[oid, f"urteil_{jahr}"] if oid in p.index else None

    # --- Bestand 2022: geprüfter Ausgangsbestand --------------------------
    kandidaten = set(p.index) | set(modell["2022"].index) | set(modell["2024"].index)
    ist22 = {o for o in kandidaten if existiert(o, "2022")
             and (urteil(o, "2022") == JA
                  or (o not in p.index and modell["2022"].klasse.get(o) == "gruendach"))}
    unklar22 = {o for o in kandidaten if existiert(o, "2022")
                and urteil(o, "2022") == UNKLAR and o not in ist22}

    # --- Bestand 2024: Fortschreibung ------------------------------------
    rueckbau = {o for o in ist22 if urteil(o, "2024") == NEIN}
    weg24 = {o for o in ist22 if not existiert(o, "2024")}
    zugang = {o for o in kandidaten if o not in ist22 and existiert(o, "2024")
              and urteil(o, "2022") == NEIN and urteil(o, "2024") == JA}
    nachtrag = {o for o in kandidaten if o not in ist22 and existiert(o, "2024")
                and urteil(o, "2022") not in (JA, NEIN) and urteil(o, "2024") == JA}
    neu_ungeprueft = {o for o in modell["2024"].index if o not in p.index
                      and o not in ist22 and existiert(o, "2024")
                      and modell["2024"].klasse.get(o) == "gruendach"}
    ist24 = (ist22 - rueckbau - weg24) | zugang | nachtrag | neu_ungeprueft
    unklar24 = {o for o in kandidaten if existiert(o, "2024")
                and urteil(o, "2024") == UNKLAR and o not in ist24}

    print(f"\nFortschreibung: {len(ist22)} (2022) − {len(rueckbau)} Rückbau "
          f"− {len(weg24)} Gebäude weg + {len(zugang)} Zugang "
          f"+ {len(nachtrag)} Nachtrag + {len(neu_ungeprueft)} ungeprüft "
          f"= {len(ist24)} (2024)")

    statistik = {"version": VERSION,
                 "grundlage": "Modelllauf build_wga_v5.py + visuelle Nachkartierung"}
    ausgabe = {}
    for jahr, ist, unklar in [("2022", ist22, unklar22), ("2024", ist24, unklar24)]:
        zeilen = []
        for oid, klasse in [(o, "gruendach") for o in sorted(ist)] + \
                           [(o, "unklar") for o in sorted(unklar)]:
            g = geo[jahr].loc[oid]
            m = modell[jahr].loc[oid] if oid in modell[jahr].index else None
            h = (H_UNKLAR if klasse == "unklar"
                 else herkunft_von(oid, jahr, p,
                                   im_bestand22=(jahr == "2024" and oid in ist22)))
            # Messwerte nur, wo das Modell das Dach selbst erkannt hat — sonst
            # stünde bei einem bestätigten Gründach "0 % begrünt". Für noch
            # ungeprüfte Objekte liegt die Messung dagegen vor; dort fehlt der
            # visuelle Beleg, nicht der Wert.
            gemessen = h in (H_BESTAETIGT, H_UNGEPRUEFT) and m is not None
            fk = p.loc[oid, "fehlerkategorie"] if oid in p.index else ""
            zeilen.append(dict(
                oid=oid, gebaeudefunktion=g.gebaeudefunktion, dachform=g.dachform,
                dach_m2=g.dach_m2,
                gruen_m2=round(float(m.gruen_m2), 1) if gemessen else None,
                anteil=round(float(m.anteil), 1) if gemessen else None,
                jahrgang=jahr, quelle=g.quelle, klasse=klasse, herkunft=h,
                fehlerkategorie=fk or None, geometry=g.geometry))
        gdf = gpd.GeoDataFrame(zeilen, geometry="geometry", crs=25832)
        n, mb = B.exportiere(gdf, OUT / f"gruendaecher_{jahr}.geojson")

        gd = gdf[gdf.klasse == "gruendach"]
        mess = gd[gd.gruen_m2.notna()]
        ausgabe[jahr] = dict(
            gruendaecher=int(len(gd)),
            gepruefte_gebaeude=int(len(geo[jahr])),
            nicht_bewertbar=int((gdf.klasse == "unklar").sum()),
            gruendach_dachflaeche_ha=round(float(gd.dach_m2.sum() / 1e4), 2),
            vegetation_ha=round(float(mess.gruen_m2.sum() / 1e4), 2),
            vegetation_ha_bezug=dict(
                objekte=int(len(mess)),
                hinweis="nur modellbestätigte Objekte; für handkartierte "
                        "Ergänzungen liegt keine Flächenmessung vor"),
            herkunft={k: int(v) for k, v in gd.herkunft.value_counts().items()},
        )
        print(f"Bestand {jahr}: {len(gd)} Gründächer, "
              f"{(gdf.klasse == 'unklar').sum()} nicht bewertbar, "
              f"{gd.dach_m2.sum()/1e4:.2f} ha Dachfläche, {n} Objekte, {mb:.2f} MB")

    statistik["bestand"] = ausgabe
    # Ein Gebäude, das 2022 noch nicht stand, ist ein Neubau mit Gründach und
    # keine Nachrüstung. Für die Frage, ob im Bestand begrünt wird, sind das
    # verschiedene Dinge — deshalb getrennt ausgewiesen.
    neubau = {o for o in zugang if "2022" in fehlt.get(o, set())}
    statistik["veraenderung"] = dict(
        belegter_zugang=len(zugang),
        davon_nachruestung=len(zugang) - len(neubau),
        davon_neubau=len(neubau),
        belegter_rueckbau=len(rueckbau),
        netto=len(zugang) - len(rueckbau),
        nachtrag_ohne_beleg=len(nachtrag),
        gebaeude_2024_nicht_vorhanden=len(weg24),
        ungeprueft_neu=len(neu_ungeprueft),
        verfahren="Fortschreibung: Abgang und Zugang nur mit Beleg",
    )

    kz = json.loads((NK / "kennzahlen_nachkartierung.json").read_text())
    statistik["vollstaendigkeit"] = {
        j: dict(im_atlas=ausgabe[j]["gruendaecher"],
                geschaetzt_uebersehen=kz["untererfassung"][j]["hochgerechnet"],
                intervall_95=kz["untererfassung"][j]["intervall_95"],
                quote_prozent=round(100 * ausgabe[j]["gruendaecher"]
                                    / (ausgabe[j]["gruendaecher"]
                                       + kz["untererfassung"][j]["hochgerechnet"]), 1))
        for j in ["2022", "2024"]}
    statistik["parameter"] = dict(
        mindestflaeche_m2=B.MIN_FLAECHE,
        gruendach_schwelle_prozent=B.SCHWELLE * 100,
        min_halbbreite_m=B.MIN_HALBBREITE, min_kernanteil=B.MIN_KERNANTEIL,
        dach_layer=list(B.DACH_LAYER),
        dach_layer_gefiltert=list(B.DACH_LAYER_GEFILTERT),
        gartenlauben_ausgeschlossen=True,
        bezugsgeometrie="Dachflaechen Hamburg, Gebaeudeebene, mit ALKIS-Fallback",
        bestandsermittlung="visuell geprüft, 2024 fortgeschrieben",
        kartierregeln="WGA_v5/nachkartierung/KARTIERREGELN.md",
    )
    alt = json.loads((OUT / "statistik.json").read_text())
    statistik["potenzial"] = alt["potenzial"]
    statistik["potenzial"]["hinweis"] = "Modellstand, nicht nachkartiert"

    (OUT / "statistik.json").write_text(json.dumps(statistik, indent=2, ensure_ascii=False))
    schreibe_kennzahlen(statistik)
    print("\n" + json.dumps({k: statistik[k] for k in
                             ["bestand", "veraenderung", "vollstaendigkeit"]},
                            indent=2, ensure_ascii=False))


def schreibe_kennzahlen(statistik):
    ziel = ROOT / "WGA_v5" / "kennzahlen.csv"
    b, pt, par, v = (statistik["bestand"], statistik["potenzial"],
                     statistik["parameter"], statistik["veraenderung"])
    zeile = {
        "version": VERSION,
        "bezugsgeometrie": par["bezugsgeometrie"],
        "dach_layer": "+".join(par["dach_layer"]),
        "dach_layer_gefiltert": "+".join(par["dach_layer_gefiltert"]),
        "schwelle_prozent": par["gruendach_schwelle_prozent"],
        "randfilter_halbbreite_m": par["min_halbbreite_m"],
        "randfilter_kernanteil": par["min_kernanteil"],
        "gartenlauben_ausgeschlossen": par["gartenlauben_ausgeschlossen"],
        "gruendaecher_2022": b["2022"]["gruendaecher"],
        "gruendaecher_2024": b["2024"]["gruendaecher"],
        # vegetation_ha bezieht sich ab dem geprüften Bestand nur noch auf die
        # modellbestätigten Objekte. Vergleichbar über alle Versionen ist
        # gruendach_dachflaeche_ha.
        "vegetation_ha_2022": b["2022"]["vegetation_ha"],
        "vegetation_ha_2024": b["2024"]["vegetation_ha"],
        "vegetation_bezug_objekte_2022": b["2022"]["vegetation_ha_bezug"]["objekte"],
        "vegetation_bezug_objekte_2024": b["2024"]["vegetation_ha_bezug"]["objekte"],
        "gruendach_dachflaeche_ha_2022": b["2022"]["gruendach_dachflaeche_ha"],
        "gruendach_dachflaeche_ha_2024": b["2024"]["gruendach_dachflaeche_ha"],
        "nicht_bewertbar_2022": b["2022"]["nicht_bewertbar"],
        "nicht_bewertbar_2024": b["2024"]["nicht_bewertbar"],
        "belegter_zugang": v["belegter_zugang"],
        "belegter_rueckbau": v["belegter_rueckbau"],
        "vollstaendigkeit_2022_prozent": statistik["vollstaendigkeit"]["2022"]["quote_prozent"],
        "potenzial_teilflaechen": pt["teilflaechen"],
        "potenzial_gebaeude": pt["gebaeude"],
        "potenzial_netto_ha": pt["netto_ha"],
    }
    if ziel.exists():
        alt = pd.read_csv(ziel, sep=";", dtype={"version": str})
        alt = alt[alt.version != VERSION]
        neu = pd.concat([alt, pd.DataFrame([zeile])], ignore_index=True)
    else:
        neu = pd.DataFrame([zeile])
    neu["_sort"] = neu.version.map(lambda v: tuple(int(x) for x in str(v).split(".")))
    neu = neu.sort_values("_sort").drop(columns="_sort")
    neu.to_csv(ziel, sep=";", index=False)
    print(f"\nKennzahlen fortgeschrieben: {ziel.name} ({len(neu)} Versionen)")


if __name__ == "__main__":
    main()
