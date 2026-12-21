"""
Wilhelmsburger Gründach-Atlas v5 — Datenaufbereitung

Eine durchgehende Bezugsgeometrie für Bestand und Potenzial:

  Dachflächen Hamburg   -> Dachteilflächen, über `gebaeude_id` an ALKIS gebunden.
                           Liefert Neigung, Ausrichtung und die um Aufbauten
                           bereinigte Nettofläche.
  ALKIS-Fallback        -> für Gebäude, die im ALKIS-Stand des Jahrgangs geführt
                           werden, im Dachflächendatensatz aber fehlen
                           (Neubauten nach dessen Stichtag, Erfassungslücken).
  ALKIS-Zeitschicht     -> legt je Jahrgang fest, welche Gebäude überhaupt
                           existieren; der stabile Objektidentifikator erlaubt
                           die exakte Zuordnung über die Jahrgänge.

Der Bestand wird auf Gebäudeebene entschieden (Teilflächen zuvor
zusammengefasst), weil ein Gründach sonst über mehrere Teilflächen zerfällt und
einzelne davon unter die 25-%-Schwelle rutschen — auf Teilflächenebene fällt der
F1-Wert von 0,883 auf 0,817. Das Potenzial wird dagegen je Teilfläche
ausgewiesen, weil Neigung und Ausrichtung dort ihre Bedeutung haben.

Aufruf aus dem Projektwurzelverzeichnis:
    python3 WGA_v5/build/build_wga_v5.py
"""

import json
import warnings
from pathlib import Path

import geopandas as gpd
import pandas as pd
import pyogrio
import shapely

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parents[2]
BUILD = ROOT / "WGA_v5" / "build"
OUT = ROOT / "WGA_v5" / "data"
ALKIS = ROOT / "lonius/vegetations_model/NDVI-ML/Roof"
VEG = ROOT / "lonius/vegetations_model/whb_alle/inferenz_whb_alle"
DACHFL = ROOT / "dachflaechen/dachflaechen_hh_mitte.geojson"

VERSION = "5.5"

# Welche Teilflächenkategorien des Dachflächendatensatzes als Dachfläche zählen.
# Der Datensatz zerlegt jedes Dach in bis zu über hundert Teilflächen und
# kennzeichnet sie im Feld `layer`. Schornsteine, Gauben, Attiken und
# Lichtkuppeln sind Aufbauten und bleiben draußen — sie sind nicht begrünbar.
#
# `detail-terrace_Roof` ist dagegen keine Aufbaute, sondern eine flache,
# begehbare Dachterrasse, also gerade die Flächenart, die begrünt wird. Bis v5.3
# fiel sie mit heraus; gebietsweit lagen dadurch 1,29 ha erkannte Dachvegetation
# außerhalb jeder Bezugsfläche (2022, gegenüber 4,39 ha ausgewiesen). Bei
# einzelnen Hallen macht das die halbe Dachfläche aus.
DACH_LAYER = ("Roof", "detail-terrace_Roof")

# `detail_Roof` ist der Sammelbegriff des Datensatzes für Kleinteile und besteht
# zu vier Fünfteln aus Splittern unter 20 m². Die Attributierung ist aber nicht
# verlässlich: Vereinzelt liegt dort die Hauptdachfläche eines Gebäudes. Drei
# Wohnhäuser am Vogelhüttendeich führen ihre gesamte begrünte Fläche unter
# diesem Layer und waren dadurch unsichtbar (Begrünungsanteil 1,8 bis 3,9 %
# statt 42,6 bis 53,2 %).
#
# Ungefiltert aufgenommen schadet die Kategorie: Sie bringt 27 ha Fläche für
# 0,2 ha Vegetation in den Nenner und kostet drei Gebäude ihren Gründachstatus.
# Übernommen werden deshalb nur Teilflächen, die die ohnehin geltenden Kriterien
# für eine Dachfläche erfüllen — Mindestgröße und Formfilter. Damit kommt kein
# neuer Schwellenwert hinzu; gemessen: keine Verluste, vier Gründächer mehr.
DACH_LAYER_GEFILTERT = ("detail_Roof",)

MIN_FLAECHE = 20.0     # m², Förderrichtlinie IFB Hamburg
SCHWELLE = 0.20        # Modellanteil, ab dem ein Dach als Gründach gilt (v5.2, zuvor 0,25)
SCHWELLE_TEIL = 0.10   # darunter: eigene Klasse "teilbegrünt" (v5.2 neu)
MAX_NEIGUNG = 35.0     # Grad, oberhalb dessen Begrünung praktisch ausscheidet
FLACH_BIS = 5.0        # Grad, Abgrenzung Flachdach
GARTENHAUS = 1313      # ALKIS-Gebäudefunktion Gartenhaus/Wochenendhaus
MIN_HALBBREITE = 1.5   # m; Radius des negativen Puffers für den Formfilter (v5.2 neu)
MIN_KERNANTEIL = 0.05  # Anteil der Fläche, der nach dem negativen Puffer übrig
                       # bleiben muss. Trifft Laubengänge, Vordächer, Traufstreifen
                       # und Ringe um Innenhöfe, auf denen randständiger Bewuchs
                       # sonst ein Gründach vortäuscht. Gegen die Referenz geprüft:
                       # gegenüber der bloßen Bedingung „Kern nicht leer" identische
                       # Kennzahlen (F1 0,926) bei doppelt so vielen bereinigten
                       # Objekten; ab 0,10 gehen echte Treffer verloren.

OUT.mkdir(parents=True, exist_ok=True)


def lade_umring():
    um = gpd.read_file(ROOT / "lonius/vegetations_model/WHB_Umring.geojson")
    return um.set_crs(25832, allow_override=True)


def lade_teilflaechen(bbox):
    """Dachteilflächen im Umring. Wird zwischengespeichert, das Rohfile ist 1,1 GB."""
    # Eigener Cache je Layerauswahl, damit ein Wechsel der Auswahl nicht
    # stillschweigend den alten Stand weiterverwendet.
    alle = DACH_LAYER + DACH_LAYER_GEFILTERT
    cache = BUILD / f"dachflaechen_whb_{len(alle)}layer.parquet"
    if cache.exists():
        g = gpd.read_parquet(cache)
        if g.total_bounds[1] <= bbox[1] + 1:      # deckt den Süden mit ab
            print(f"Dachteilflächen aus Cache: {len(g)}")
            return g
        print("Cache zu eng geclippt, wird neu erzeugt.")
    where = " OR ".join(f"layer = '{l}'" for l in alle)
    g = pyogrio.read_dataframe(
        DACHFL, bbox=tuple(bbox), where=where,
        columns=["gebaeude_id", "layer", "dachfl_2d", "dachfl_3d", "dachneig", "ausrichtung"],
    ).set_crs(25832, allow_override=True)
    g["geometry"] = g.geometry.buffer(0)

    # Die nur bedingt übernommenen Kategorien müssen dieselben Kriterien
    # erfüllen wie jede andere Dachfläche: Mindestgröße und Formfilter.
    bedingt = g.layer.isin(DACH_LAYER_GEFILTERT)
    if bedingt.any():
        vorher = int(bedingt.sum())
        raus = bedingt & ~((g.area >= MIN_FLAECHE) & kompakt(g.geometry))
        g = g[~raus].reset_index(drop=True)
        print(f"  {', '.join(DACH_LAYER_GEFILTERT)}: {vorher - int(raus.sum())} von "
              f"{vorher} Teilflächen erfüllen Mindestgröße und Formfilter")

    g.to_parquet(cache)
    print(f"Dachteilflächen geladen und zwischengespeichert: {len(g)}")
    return g


def kompakt(geometrien):
    """True, wo nach dem negativen Puffer genug Kernfläche übrig bleibt.

    Trennt echte Dachflächen von Streifen und Ringen. Wird an zwei Stellen
    gebraucht: hier für einzelne Teilflächen, in `bezugsgeometrie` für das
    zusammengefasste Gebäude.
    """
    kern = geometrien.buffer(-MIN_HALBBREITE)
    anteil = [0.0 if k.is_empty else k.area / a
              for k, a in zip(kern, geometrien.area)]
    return pd.Series(anteil, index=geometrien.index) >= MIN_KERNANTEIL


def lade_alkis(jahr, umring):
    g = gpd.read_file(ALKIS / f"ALKIS_{jahr}_wilhelmsburg.geojson").set_crs(25832, allow_override=True)
    g = g[g.geometry.centroid.within(umring)].copy()
    g["oid"] = g["identifier"].str.replace("urn:adv:oid:", "", regex=False)
    g["geometry"] = g.geometry.buffer(0)
    return g


def lade_vegetation(jahrgang):
    v = gpd.read_file(VEG / f"Dachvegetation_{jahrgang}.geojson").to_crs(25832)
    v["geometry"] = v.geometry.buffer(0)
    return v[v.geometry.notna() & ~v.geometry.is_empty].reset_index(drop=True)


def bedeckungsgrad(flaechen, vegetation):
    """Von Vegetation bedeckter Anteil je Fläche.

    Über einen räumlichen Join statt eines Overlay gegen die vereinigte
    Vegetationsschicht — bei über hunderttausend Teilflächen ist das um
    Größenordnungen schneller. Setzt voraus, dass sich die Vegetationspolygone
    nicht überlappen; sie stammen aus einer Rasterpolygonisierung und sind
    daher disjunkt.
    """
    links = flaechen.reset_index()[["index", "geometry"]]
    paare = gpd.sjoin(links, vegetation[["geometry"]], predicate="intersects", how="inner")
    if len(paare) == 0:
        null = pd.Series(0.0, index=flaechen.index)
        return null, null
    schnitt = shapely.intersection(
        paare.geometry.to_numpy(),
        vegetation.geometry.loc[paare.index_right].to_numpy(),
    )
    summe = pd.Series(shapely.area(schnitt)).groupby(paare["index"].to_numpy()).sum()
    veg_m2 = summe.reindex(flaechen.index).fillna(0.0)
    return veg_m2, veg_m2 / flaechen.area


def exportiere(gdf, pfad, dezimalstellen=6, toleranz=0.3):
    g = gdf.copy()
    g["geometry"] = g.geometry.simplify(toleranz).buffer(0)
    g = g[~g.geometry.is_empty & g.geometry.notna()]
    g = g.to_crs(4326)
    if pfad.exists():
        pfad.unlink()
    g.to_file(pfad, driver="GeoJSON", coordinate_precision=dezimalstellen)
    return len(g), pfad.stat().st_size / 1e6


def bezugsgeometrie(alkis, dach_nach_gebaeude):
    """Dachflächen-Geometrie je Gebäude, sonst der ALKIS-Umriss.

    Gartenlauben werden ausgeschlossen: Sie sind auf Eigenlast ausgelegt und
    tragen den Aufbau einer Begrünung nicht, und der Dachflächendatensatz führt
    sie ohnehin nicht. Ohne expliziten Ausschluss wären sie allein deshalb
    draußen, weil die Datenquelle sie nicht kennt — das wäre ein stillschweigend
    wirksames Kriterium.
    """
    a = alkis[alkis.gebaeudefunktion != GARTENHAUS].copy()
    geo, quelle = [], []
    for oid, g in zip(a.oid, a.geometry):
        treffer = dach_nach_gebaeude.get(oid)
        if treffer is None:
            geo.append(g)
            quelle.append("alkis")
        else:
            geo.append(treffer)
            quelle.append("dachflaechen")
    G = gpd.GeoDataFrame(
        a[["oid", "gebaeudefunktion", "dachform"]].copy(), geometry=geo, crs=25832
    )
    G["quelle"] = quelle
    G = G[G.area >= MIN_FLAECHE]
    # Formfilter: Was nach dem negativen Puffer übrig bleibt, ist der Kern der
    # Fläche. Bleibt davon fast nichts, handelt es sich um einen Streifen oder
    # einen Ring und nicht um eine begrünbare Dachfläche.
    G = G[kompakt(G.geometry)].reset_index(drop=True)
    return G


def main():
    umring_gdf = lade_umring()
    umring = umring_gdf.geometry.union_all()
    statistik = {}

    alle_teil = lade_teilflaechen(umring_gdf.total_bounds)
    # Der Geometrie-Lookup nutzt bewusst alle geladenen Teilflächen: Ein Gebäude,
    # dessen Schwerpunkt knapp außerhalb des Umrings liegt, dessen ALKIS-Pendant
    # aber innerhalb, soll trotzdem seine Dachgeometrie erhalten statt in den
    # Fallback zu fallen.
    geb = alle_teil.dissolve(by="gebaeude_id").reset_index()[["gebaeude_id", "geometry"]]
    dach_nach_gebaeude = dict(zip(geb.gebaeude_id, geb.geometry))
    teil = alle_teil[alle_teil.geometry.centroid.within(umring)].reset_index(drop=True)
    print(f"Dachflächen: {len(alle_teil)} Teilflächen, davon {len(teil)} im Umring, "
          f"{len(geb)} Gebäude im Lookup")

    # ------------------------------------------------------------------
    # Ebene 1 — Gründachbestand je Jahrgang
    # ------------------------------------------------------------------
    bestand = {}
    for jahr, jahrgang in [("2022", "2022_unbelaubt"), ("2024", "2024_belaubt")]:
        alkis = lade_alkis(jahr, umring)
        G = bezugsgeometrie(alkis, dach_nach_gebaeude)
        veg = lade_vegetation(jahrgang)
        veg_m2, anteil = bedeckungsgrad(G, veg)

        G["dach_m2"] = G.area.round(1)
        G["gruen_m2"] = veg_m2.round(1)
        G["anteil"] = (anteil * 100).round(1)
        G["jahrgang"] = jahrgang

        # Zwei Klassen: ab SCHWELLE gilt ein Dach als Gründach, darunter bis
        # SCHWELLE_TEIL als teilbegrünt. Die schwächer begrünten Dächer bleiben
        # dadurch sichtbar, ohne die berichtete Kennzahl zu verwässern.
        G["klasse"] = ["gruendach" if a >= SCHWELLE
                       else ("teilbegruent" if a >= SCHWELLE_TEIL else "kein")
                       for a in anteil]
        sichtbar = G[G.klasse != "kein"].copy()
        gruen = G[G.klasse == "gruendach"]
        teil_b = G[G.klasse == "teilbegruent"]

        spalten = ["oid", "gebaeudefunktion", "dachform", "dach_m2", "gruen_m2",
                   "anteil", "jahrgang", "quelle", "klasse", "geometry"]
        n, mb = exportiere(sichtbar[spalten], OUT / f"gruendaecher_{jahr}.geojson")

        bestand[jahr] = dict(
            gepruefte_gebaeude=int(len(G)),
            aus_dachflaechen=int((G.quelle == "dachflaechen").sum()),
            aus_alkis_fallback=int((G.quelle == "alkis").sum()),
            gruendaecher=int(len(gruen)),
            teilbegruent=int(len(teil_b)),
            gruendach_dachflaeche_ha=round(float(gruen.dach_m2.sum() / 1e4), 2),
            vegetation_ha=round(float(gruen.gruen_m2.sum() / 1e4), 2),
            vegetation_teilbegruent_ha=round(float(teil_b.gruen_m2.sum() / 1e4), 2),
        )
        print(f"Bestand {jahr}: {len(G)} Gebäude geprüft -> {len(gruen)} Gründächer "
              f"+ {len(teil_b)} teilbegrünt, {gruen.gruen_m2.sum()/1e4:.2f} ha Vegetation, "
              f"{n} Objekte exportiert, {mb:.2f} MB")

    statistik["bestand"] = bestand

    # ------------------------------------------------------------------
    # Ebene 2 — aktuelles Potenzial, je Dachteilfläche
    # ------------------------------------------------------------------
    alkis_akt = lade_alkis("2026", umring)
    keine_laube = set(alkis_akt[alkis_akt.gebaeudefunktion != GARTENHAUS].oid)
    bekannt = set(teil.gebaeude_id)

    roof = teil[teil.gebaeude_id.isin(keine_laube)].copy()
    roof = roof[(roof.area >= MIN_FLAECHE) & (roof.dachneig <= MAX_NEIGUNG)].reset_index(drop=True)

    veg_akt = lade_vegetation("2024_belaubt")
    veg_m2, anteil = bedeckungsgrad(roof, veg_akt)

    roof["netto_m2"] = roof.area.round(1)          # Aufbauten sind bereits ausgeschnitten
    roof["schraeg_m2"] = roof.dachfl_3d.round(1)
    roof["neigung"] = roof.dachneig.round(1)
    roof["ausrichtung"] = roof.ausrichtung.round(1)
    roof["gruen_m2"] = veg_m2.round(1)
    roof["anteil"] = (anteil * 100).round(1)
    roof["status"] = ["begruent" if a >= SCHWELLE else "potenzial" for a in anteil]
    roof["typ"] = ["flach" if n <= FLACH_BIS else "geneigt" for n in roof.dachneig]
    roof["quelle"] = "dachflaechen"

    # ALKIS-Fallback: Gebäude ohne Dachflächen-Entsprechung
    fehlend = alkis_akt[~alkis_akt.oid.isin(bekannt) & alkis_akt.oid.isin(keine_laube)].copy()
    fehlend = fehlend[(fehlend.area >= MIN_FLAECHE) & (fehlend.dachform == 1000)].reset_index(drop=True)
    if len(fehlend):
        fveg_m2, fanteil = bedeckungsgrad(fehlend, veg_akt)
        fehlend["netto_m2"] = fehlend.area.round(1)
        fehlend["schraeg_m2"] = fehlend["netto_m2"]
        fehlend["neigung"] = None
        fehlend["ausrichtung"] = None
        fehlend["gruen_m2"] = fveg_m2.round(1)
        fehlend["anteil"] = (fanteil * 100).round(1)
        fehlend["status"] = ["begruent" if a >= SCHWELLE else "potenzial" for a in fanteil]
        fehlend["typ"] = "flach"
        fehlend["quelle"] = "alkis"
        fehlend["gebaeude_id"] = fehlend["oid"]

    spalten = ["gebaeude_id", "netto_m2", "schraeg_m2", "neigung", "ausrichtung",
               "gruen_m2", "anteil", "status", "typ", "quelle", "geometry"]
    potenzial = gpd.GeoDataFrame(
        pd.concat([roof[spalten], fehlend[spalten]], ignore_index=True), crs=roof.crs
    )
    n, mb = exportiere(potenzial, OUT / "potenzialflaechen.geojson")
    print(f"Potenzial: {n} Dachteilflächen ({mb:.2f} MB)")

    frei = potenzial[potenzial.status == "potenzial"]
    statistik["potenzial"] = dict(
        teilflaechen=int(len(potenzial)),
        gebaeude=int(potenzial.gebaeude_id.nunique()),
        flach=int((potenzial.typ == "flach").sum()),
        geneigt=int((potenzial.typ == "geneigt").sum()),
        aus_alkis_fallback=int((potenzial.quelle == "alkis").sum()),
        bereits_begruent=int((potenzial.status == "begruent").sum()),
        netto_ha=round(float(potenzial.netto_m2.sum() / 1e4), 1),
        freie_netto_ha=round(float(frei.netto_m2.sum() / 1e4), 1),
        alkis_stand="2026",
    )
    statistik["version"] = VERSION
    statistik["parameter"] = dict(
        mindestflaeche_m2=MIN_FLAECHE,
        gruendach_schwelle_prozent=SCHWELLE * 100,
        teilbegruent_ab_prozent=SCHWELLE_TEIL * 100,
        max_neigung_grad=MAX_NEIGUNG,
        flach_bis_grad=FLACH_BIS,
        min_halbbreite_m=MIN_HALBBREITE,
        min_kernanteil=MIN_KERNANTEIL,
        gartenlauben_ausgeschlossen=True,
        bezugsgeometrie="Dachflaechen Hamburg, Gebaeudeebene, mit ALKIS-Fallback",
    )

    (OUT / "statistik.json").write_text(json.dumps(statistik, indent=2, ensure_ascii=False))
    schreibe_kennzahlen(statistik)
    print("\n" + json.dumps(statistik, indent=2, ensure_ascii=False))


def schreibe_kennzahlen(statistik):
    """Trägt die Kennzahlen dieses Laufs in kennzahlen.csv ein.

    Eine Zeile je Version, damit sich die Stände über die Versionen hinweg
    vergleichen lassen. Ein erneuter Lauf derselben Version ersetzt ihre Zeile.
    """
    ziel = ROOT / "WGA_v5" / "kennzahlen.csv"
    b, p, par = statistik["bestand"], statistik["potenzial"], statistik["parameter"]
    zeile = {
        "version": VERSION,
        "bezugsgeometrie": par["bezugsgeometrie"],
        "schwelle_prozent": par["gruendach_schwelle_prozent"],
        "randfilter_halbbreite_m": par["min_halbbreite_m"],
        "randfilter_kernanteil": par.get("min_kernanteil"),
        "gartenlauben_ausgeschlossen": par["gartenlauben_ausgeschlossen"],
        "gepruefte_gebaeude_2022": b["2022"]["gepruefte_gebaeude"],
        "gruendaecher_2022": b["2022"]["gruendaecher"],
        "teilbegruent_2022": b["2022"].get("teilbegruent"),
        "vegetation_ha_2022": b["2022"]["vegetation_ha"],
        "gruendaecher_2024": b["2024"]["gruendaecher"],
        "teilbegruent_2024": b["2024"].get("teilbegruent"),
        "vegetation_ha_2024": b["2024"]["vegetation_ha"],
        "alkis_fallback_2022": b["2022"]["aus_alkis_fallback"],
        "potenzial_teilflaechen": p["teilflaechen"],
        "potenzial_gebaeude": p["gebaeude"],
        "potenzial_netto_ha": p["netto_ha"],
    }
    if ziel.exists():
        alt = pd.read_csv(ziel, sep=";", dtype={"version": str})
        alt = alt[alt.version != VERSION]
        neu = pd.concat([alt, pd.DataFrame([zeile])], ignore_index=True)
    else:
        neu = pd.DataFrame([zeile])
    # Nach Versionsnummer sortieren, nicht lexikografisch: 5.10 kommt nach 5.2.
    neu["_sort"] = neu.version.map(lambda v: tuple(int(x) for x in str(v).split(".")))
    neu = neu.sort_values("_sort").drop(columns="_sort")
    neu.to_csv(ziel, sep=";", index=False)
    print(f"\nKennzahlen fortgeschrieben: {ziel.name} ({len(neu)} Versionen)")


if __name__ == "__main__":
    main()
