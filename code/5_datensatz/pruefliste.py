"""
Prüfliste für die visuelle Nachkartierung (Kapitel 5.5).

Erzeugt eine bearbeitbare Ebene mit allen Gebäuden, die visuell zu prüfen sind:

  Gruppe "verdacht"    -> in mindestens einem Jahrgang als Gründach oder
                          teilbegrünt erkannt. Entspricht dem Vorgehen der
                          Berliner Gründachkartierung 2020, die ebenfalls die
                          Vereinigungsmenge beider Jahrgänge prüfte.
  Gruppe "stichprobe"  -> Zufallsauswahl aus den nicht erkannten Gebäuden.
                          Dient der Schätzung der Untererfassung, die eine
                          reine Verdachtsflächenprüfung nicht leisten kann.

Beide Jahrgänge werden in einem Durchgang beurteilt: Ein Gebäude wird einmal
angesehen, zwei Urteile werden gefällt. Nur so bleibt der Zeitvergleich
zwischen 2022 und 2024 auf gleichem Bearbeitungsstand.

Aufruf aus dem Projektwurzelverzeichnis:
    python3 WGA_v5/build/pruefliste.py
"""

import warnings
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

import build_wga_v5 as B   # Parameter und Bausteine des Produktivlaufs

STICHPROBE = 300           # Gebäude ohne Fund, für die Schätzung der Untererfassung
ZUFALLSSTART = 20260811    # feste Auswahl, damit der Durchgang reproduzierbar bleibt
OUT = B.ROOT / "WGA_v5" / "nachkartierung"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    umring_gdf = B.lade_umring()
    umring = umring_gdf.geometry.union_all()

    alle_teil = B.lade_teilflaechen(umring_gdf.total_bounds)
    geb = alle_teil.dissolve(by="gebaeude_id").reset_index()[["gebaeude_id", "geometry"]]
    dach = dict(zip(geb.gebaeude_id, geb.geometry))

    stand = {}
    for jahr, jahrgang in [("2022", "2022_unbelaubt"), ("2024", "2024_belaubt")]:
        alkis = B.lade_alkis(jahr, umring)
        G = B.bezugsgeometrie(alkis, dach)
        veg = B.lade_vegetation(jahrgang)
        veg_m2, anteil = B.bedeckungsgrad(G, veg)
        G["anteil"] = (anteil * 100).round(1)
        G["gruen_m2"] = veg_m2.round(1)
        G["dach_m2"] = G.area.round(1)
        stand[jahr] = G.set_index("oid")
        print(f"{jahr}: {len(G)} Gebäude bewertet")

    a, b = stand["2022"], stand["2024"]
    alle = a.index.union(b.index)
    t = pd.DataFrame(index=alle)
    for jahr, S in [("2022", a), ("2024", b)]:
        t[f"anteil_{jahr}"] = S.anteil.reindex(alle)
        t[f"gruen_m2_{jahr}"] = S.gruen_m2.reindex(alle)
        t[f"modell_{jahr}"] = np.where(
            t[f"anteil_{jahr}"].isna(), "nicht_vorhanden",
            np.where(t[f"anteil_{jahr}"] >= B.SCHWELLE * 100, "gruendach",
                     np.where(t[f"anteil_{jahr}"] >= B.SCHWELLE_TEIL * 100,
                              "teilbegruent", "kein")))

    # Geometrie und Stammdaten aus dem jeweils verfügbaren Jahrgang
    basis = b.reindex(alle)
    fehlt = basis.geometry.isna()
    for sp in ["geometry", "quelle", "dach_m2", "gebaeudefunktion"]:
        basis[sp] = basis[sp].where(~fehlt, a[sp].reindex(alle))
    t = t.join(basis[["quelle", "dach_m2", "gebaeudefunktion"]])

    verdacht = t[(t.modell_2022.isin(["gruendach", "teilbegruent"]))
                 | (t.modell_2024.isin(["gruendach", "teilbegruent"]))].copy()
    verdacht["gruppe"] = "verdacht"

    rest = t.drop(verdacht.index)
    rng = np.random.default_rng(ZUFALLSSTART)
    wahl = rng.choice(len(rest), size=min(STICHPROBE, len(rest)), replace=False)
    probe = rest.iloc[np.sort(wahl)].copy()
    probe["gruppe"] = "stichprobe"

    p = pd.concat([verdacht, probe])

    # Priorität: zuerst die Fälle, die den Zeitvergleich bestimmen — Gebäude, die
    # zwischen den Jahrgängen die Seite wechseln, dann Grenzfälle nahe der
    # Schwelle, dann der Rest.
    wechsel = (p.modell_2022 == "gruendach") != (p.modell_2024 == "gruendach")
    nah = (p[["anteil_2022", "anteil_2024"]]
           .sub(B.SCHWELLE * 100).abs().min(axis=1) <= 10)
    p["prio"] = np.where(p.gruppe == "stichprobe", 4,
                np.where(wechsel, 1, np.where(nah, 2, 3)))
    p["prio_text"] = p.prio.map({1: "1 Jahrgangswechsel", 2: "2 nahe Schwelle",
                                 3: "3 eindeutig", 4: "4 Stichprobe"})

    # Leere Felder für die Bearbeitung
    p["urteil_2022"] = None      # gruendach | kein_gruendach | nicht_bewertbar
    p["urteil_2024"] = None
    p["fehlerkategorie"] = None  # siehe Kartierregeln
    p["bemerkung"] = None
    p["geprueft"] = 0

    p = gpd.GeoDataFrame(p, geometry=basis.geometry.reindex(p.index), crs=25832)
    p = p.reset_index().rename(columns={"index": "oid"})
    p = p.sort_values(["prio", "dach_m2"], ascending=[True, False]).reset_index(drop=True)
    p.insert(0, "lfd", range(1, len(p) + 1))

    gpkg = OUT / "pruefliste.gpkg"
    if gpkg.exists():
        gpkg.unlink()
    p.to_file(gpkg, layer="pruefliste", driver="GPKG")
    p.to_parquet(OUT / "pruefliste.parquet")

    print(f"\nPrüfliste: {len(p)} Objekte -> {gpkg.name} und pruefliste.parquet")
    print(p.groupby(["gruppe", "prio_text"]).size().to_string())
    print("\nModellstand in der Verdachtsmenge:")
    print(pd.crosstab(verdacht.modell_2022, verdacht.modell_2024).to_string())


if __name__ == "__main__":
    main()
