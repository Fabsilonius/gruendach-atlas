"""
WGA v6.4 — überarbeiteter Bestand, Potenzial und Kennzahlen abgleichen.

Anlass
------
Der Bestand 2022 und 2024 wurde von Hand überarbeitet (gruendaecher_*.geojson
in WGA_v6/data). Drei Gebäude sind 2024 keine Gründächer mehr, fünf 2022.
Dieses Skript zieht daraus zwei Folgerungen:

1. Potenzial. Teilflächen eines Gebäudes, das nach der Überarbeitung kein
   Gründach mehr ist, stehen wieder als Potenzial zur Verfügung. Nur der
   Status wird geändert; Geometrie und Flächen bleiben.
2. Kennzahlen. statistik.json wird für Bestand, Flächenfortschreibung und
   Vollständigkeitsquote aus den Bestandsdateien neu gebildet. Stichproben-
   schätzung (geschätzt übersehen, Intervall) und Zugangsprotokoll bleiben
   unverändert, sie hängen nicht an den entfernten Gebäuden.

Referenzstand ist WGA_v6/alt/ (v6.3, vor der Überarbeitung).

Aufruf
------
    python3 WGA_v6/build/fortschreibung_v64.py
"""

import json
from pathlib import Path

WURZEL = Path(__file__).resolve().parents[2]
DATA = WURZEL / "WGA_v6" / "data"
ALT = WURZEL / "WGA_v6" / "alt"
VERSION = "6.4"


def lade(pfad):
    return json.loads(Path(pfad).read_text(encoding="utf-8"))


def props(jahr, ordner):
    fs = lade(ordner / f"gruendaecher_{jahr}.geojson")["features"]
    return [f["properties"] for f in fs]


def kennzahlen_bestand(ps):
    g = [p for p in ps if p["klasse"] == "gruendach"]
    gemessen = [p for p in g if p["gruen_m2"] is not None]
    herkunft = {}
    for p in g:
        herkunft[p["herkunft"]] = herkunft.get(p["herkunft"], 0) + 1
    return dict(
        g=g, gemessen=gemessen,
        gruendaecher=len(g),
        nicht_bewertbar=sum(p["klasse"] != "gruendach" for p in ps),
        dach_ha=round(sum(p["dach_m2"] or 0 for p in g) / 1e4, 2),
        veg_ha=round(sum(p["gruen_m2"] for p in gemessen) / 1e4, 2),
        herkunft=dict(sorted(herkunft.items(), key=lambda kv: -kv[1])),
    )


def main():
    # --- Bestand vorher / nachher ---------------------------------------
    alt = {j: props(j, ALT_BESTAND) for j in ("2022", "2024")}
    neu = {j: props(j, DATA) for j in ("2022", "2024")}
    ids = lambda ps: {p["oid"] for p in ps if p["klasse"] == "gruendach"}
    entfernt24 = ids(alt["2024"]) - ids(neu["2024"])
    entfernt22 = ids(alt["2022"]) - ids(neu["2022"])
    print(f"Gründächer entfernt  2022: {len(entfernt22)}   2024: {len(entfernt24)}")

    # --- Potenzial ------------------------------------------------------
    pfad = DATA / "potenzialflaechen.geojson"
    pot = lade(ALT / "potenzialflaechen_v6.3.geojson")
    geaendert = 0
    for f in pot["features"]:
        p = f["properties"]
        if p["gebaeude_id"] in entfernt24 and p["status"] == "begruent":
            p["status"] = "potenzial"
            geaendert += 1
    pfad.write_text(json.dumps(pot, ensure_ascii=False), encoding="utf-8")
    print(f"Potenzial: {geaendert} Teilfläche(n) von begruent auf potenzial")

    ps = [f["properties"] for f in pot["features"]]
    frei = [p for p in ps if p["status"] != "begruent"]

    # --- Kennzahlen -----------------------------------------------------
    stat = lade(ALT / "statistik_v6.3.json")
    stat["version"] = VERSION
    k = {j: kennzahlen_bestand(neu[j]) for j in neu}
    for j in k:
        b = stat["bestand"][j]
        b["gruendaecher"] = k[j]["gruendaecher"]
        b["nicht_bewertbar"] = k[j]["nicht_bewertbar"]
        b["gruendach_dachflaeche_ha"] = k[j]["dach_ha"]
        b["vegetation_ha"] = k[j]["veg_ha"]
        b["vegetation_ha_bezug"]["objekte"] = len(k[j]["gemessen"])
        b["herkunft"] = k[j]["herkunft"]

    ff = stat["flaechenfortschreibung"]
    v = stat["veraenderung"]
    zugang = ff["zugang_ha"]
    abgang = ff["abgang_ha"]
    ff["bestand_2022_ha"] = k["2022"]["veg_ha"]
    ff["fortgeschrieben_2024_ha"] = round(k["2022"]["veg_ha"] + zugang - abgang, 2)
    ff["direktmessung_2024_ha"] = k["2024"]["veg_ha"]
    gesamt = ff["gesamtdachflaeche_ha"]
    ff["anteil_gesamtdach_2022_prozent"] = round(ff["bestand_2022_ha"] / gesamt * 100, 2)
    ff["anteil_gesamtdach_2024_fortgeschrieben_prozent"] = round(
        ff["fortgeschrieben_2024_ha"] / gesamt * 100, 2)

    m22 = {p["oid"]: p for p in k["2022"]["gemessen"]}
    m24 = {p["oid"]: p for p in k["2024"]["gemessen"]}
    gleich = sorted(set(m22) & set(m24))
    f22 = sum(m22[o]["gruen_m2"] for o in gleich) / 1e4
    f24 = sum(m24[o]["gruen_m2"] for o in gleich) / 1e4
    ff["belaubungsdrift"].update(
        identische_objekte=len(gleich),
        flaeche_2022_ha=round(f22, 2), flaeche_2024_ha=round(f24, 2),
        abweichung_prozent=round((f24 - f22) / f22 * 100, 1))

    n22, n24 = len(k["2022"]["gemessen"]), len(k["2024"]["gemessen"])
    ff["einschraenkungen"][0] = (
        f"Flaechenmessung liegt nur fuer modellbestaetigte Objekte vor: "
        f"{n22} von {k['2022']['gruendaecher']} (2022), "
        f"{n24} von {k['2024']['gruendaecher']} (2024). "
        f"Die Werte sind Untergrenzen.")

    for j in ("2022", "2024"):
        vs = stat["vollstaendigkeit"][j]
        vs["im_atlas"] = k[j]["gruendaecher"]
        vs["quote_prozent"] = round(
            vs["im_atlas"] / (vs["im_atlas"] + vs["geschaetzt_uebersehen"]) * 100, 1)

    pz = stat["potenzial"]
    pz["bereits_begruent"] = sum(p["status"] == "begruent" for p in ps)
    pz["freie_netto_ha"] = round(sum(p["netto_m2"] for p in frei) / 1e4, 1)

    (DATA / "statistik.json").write_text(
        json.dumps(stat, ensure_ascii=False, indent=2), encoding="utf-8")

    print("\nKennzahlen vorher -> nachher")
    for j in ("2022", "2024"):
        a, n = kennzahlen_bestand(alt[j]), k[j]
        print(f"  {j}: Gründächer {a['gruendaecher']} -> {n['gruendaecher']}, "
              f"Dachfläche {a['dach_ha']} -> {n['dach_ha']} ha, "
              f"Vegetation {a['veg_ha']} -> {n['veg_ha']} ha")
    print(f"  Potenzial begrünt {310} -> {pz['bereits_begruent']}, "
          f"frei {344.2} -> {pz['freie_netto_ha']} ha")
    print(f"  Quote 2022/2024: {stat['vollstaendigkeit']['2022']['quote_prozent']} / "
          f"{stat['vollstaendigkeit']['2024']['quote_prozent']} %")
    print(f"  fortgeschrieben 2024: {ff['fortgeschrieben_2024_ha']} ha "
          f"({ff['anteil_gesamtdach_2024_fortgeschrieben_prozent']} %)")


# Bestandsstand vor der Überarbeitung (v6.3).
ALT_BESTAND = ALT / "bestand_v6.3"

if __name__ == "__main__":
    main()
