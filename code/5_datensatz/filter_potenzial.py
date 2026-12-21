"""
Breitenfilter für die Potenzialflächen (WGA v6.1).

Warum
-----
Die Zerlegung der Dächer in Teilflächen erzeugt neben den eigentlichen
Dachflächen auch schmale Randstreifen: Traufkanten, Grate, lange dünne
Reste zwischen zwei Neigungswechseln. Sie erfüllen die Mindestgröße von
20 m², sind aber trotzdem nicht begrünbar — auf einem Streifen von einem
Meter Breite lässt sich kein Aufbau herstellen, der Randanschlüsse,
Wartungsweg und Vegetationsfläche unterbringt.

Verfahren
---------
Eine Fläche gilt als begrünbar, wenn sie an mindestens einer Stelle
MINDESTBREITE Meter breit ist. Der exakte Test dafür ist ein negativer
Puffer: Schrumpft man das Polygon um die halbe Mindestbreite und bleibt
etwas übrig, dann passt irgendwo ein Kreis mit diesem Radius hinein —
die Fläche ist dort also mindestens MINDESTBREITE breit. Bleibt nichts
übrig, ist sie überall schmaler.

Das ist strenger als ein Schlankheitsmaß über Fläche und Umfang und
kommt ohne Schwellenwert aus, den man begründen müsste.

Gefiltert wird die ganze Fläche, nicht der schmale Fortsatz einer sonst
breiten Fläche: Ein Dach mit einem dünnen Anbau bleibt vollständig
erhalten. Sonst müssten die Flächenangaben neu berechnet werden, und der
Datensatz wiche von dem ab, auf dem die Kennzahlen der Arbeit beruhen.

Aufruf
------
    python3 WGA_v6/build/filter_potenzial.py
"""

import json
from pathlib import Path

import geopandas as gpd

# --- Einstellung ---------------------------------------------------------
# Mindestbreite in Metern. Flächen, die nirgends so breit sind, fallen weg.
MINDESTBREITE = 2.0

# Höchste Dachneigung in Grad (v6.5: 30 statt 35, entspricht der IFB-Förderung).
# Teilflächen ohne Neigungsangabe (ALKIS-Fallback) bleiben erhalten.
MAX_NEIGUNG = 30.0

# Metrisches Bezugssystem für den Puffer. UTM 32N ist das amtliche System
# für Hamburg; in Grad zu puffern wäre sinnlos.
METRISCH = "EPSG:25832"

WURZEL = Path(__file__).resolve().parents[2]
QUELLE = WURZEL / "WGA_v5" / "data" / "potenzialflaechen.geojson"
ZIEL = WURZEL / "WGA_v6" / "data" / "potenzialflaechen.geojson"
STATISTIK = WURZEL / "WGA_v6" / "data" / "statistik.json"


def main():
    print(f"lese  {QUELLE.relative_to(WURZEL)}")
    gdf = gpd.read_file(QUELLE)
    roh = len(gdf)
    print(f"      {roh:,} Teilflächen".replace(",", "."))

    # Neigungsfilter. Fehlende Neigung (ALKIS-Fallback) gilt nicht als zu steil.
    neigung = gdf["neigung"].astype(float)
    gdf = gdf.loc[neigung.isna() | (neigung <= MAX_NEIGUNG)].copy()
    vorher = len(gdf)
    print(f"Neigungsfilter <= {MAX_NEIGUNG:.0f} Grad: {roh - vorher:,} entfernt, "
          f"{vorher:,} verbleiben".replace(",", "."))

    # Breitentest im metrischen System.
    metrisch = gdf.to_crs(METRISCH)
    kern = metrisch.geometry.buffer(-MINDESTBREITE / 2)
    breit_genug = ~kern.is_empty & kern.is_valid

    raus = gdf.loc[~breit_genug]
    gdf = gdf.loc[breit_genug].copy()
    nachher = len(gdf)

    print(f"\nBreitenfilter ≥ {MINDESTBREITE:.1f} m")
    print(f"      entfernt : {vorher - nachher:,}".replace(",", ".")
          + f"  ({(vorher - nachher) / vorher * 100:.1f} %)")
    print(f"      verbleibt: {nachher:,}".replace(",", "."))
    if len(raus):
        print(f"      entfernte Fläche: {raus['netto_m2'].sum() / 10000:.1f} ha"
              f"  (Median {raus['netto_m2'].median():.1f} m² je Fläche)")

    # --- Kennzahlen neu bilden -------------------------------------------
    # Die Sidebar liest diese Werte aus statistik.json. Würden sie stehen
    # bleiben, zeigte die Anwendung Zahlen zu Flächen, die sie nicht mehr
    # darstellt.
    p = gdf
    frei = p[p["status"] != "begruent"]
    kennzahlen = {
        "teilflaechen": int(len(p)),
        "gebaeude": int(p["gebaeude_id"].nunique()),
        "flach": int((p["typ"] == "flach").sum()),
        "geneigt": int((p["typ"] == "geneigt").sum()),
        "bereits_begruent": int((p["status"] == "begruent").sum()),
        "netto_ha": round(float(p["netto_m2"].sum()) / 10000, 1),
        "freie_netto_ha": round(float(frei["netto_m2"].sum()) / 10000, 1),
        "neigungsfilter_grad": MAX_NEIGUNG,
        "neigungsfilter_entfernt": int(roh - vorher),
        "breitenfilter_m": MINDESTBREITE,
        "breitenfilter_entfernt": int(vorher - nachher),
        "breitenfilter_verfahren": (
            f"Negativer Puffer um {MINDESTBREITE / 2:.1f} m in {METRISCH}; "
            f"Flächen, die nirgends {MINDESTBREITE:.0f} m breit sind, "
            f"entfallen als nicht begrünbar."
        ),
        "vor_breitenfilter": {
            "teilflaechen": int(vorher),
        },
        "vor_neigungsfilter": {
            "teilflaechen": int(roh),
        },
    }

    print("\nneue Kennzahlen")
    for k, v in kennzahlen.items():
        if not isinstance(v, (dict, str)):
            print(f"      {k:24s} {v}")

    ZIEL.parent.mkdir(parents=True, exist_ok=True)
    gdf.to_file(ZIEL, driver="GeoJSON")
    print(f"\nschrieb {ZIEL.relative_to(WURZEL)}"
          f"  ({ZIEL.stat().st_size / 1e6:.1f} MB)")

    stat = json.loads(STATISTIK.read_text(encoding="utf-8"))
    stat.setdefault("potenzial", {}).update(kennzahlen)
    STATISTIK.write_text(
        json.dumps(stat, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"schrieb {STATISTIK.relative_to(WURZEL)}")


if __name__ == "__main__":
    main()
