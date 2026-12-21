"""Vergleich SAM3 gegen das ML-Modell auf der Vegetations-Testkachel 565_5929 (2024).

Rechnet fuer jeden uebergebenen Vorhersagedatensatz die Kennzahlen der Tabelle in
5.4.2 (Flaechen- und Objektebene gegen die Referenz) sowie -- nach Verschneidung
mit der ALKIS-Dachgeometrie und der Entscheidungsschwelle von 25 % -- die
Objektbilanz im Zuschnitt von 5.4.4.

    python3 eval_sam3_vs_ml.py [pfad.geojson ...]
"""

import sys
from pathlib import Path

import geopandas as gpd
from shapely.ops import unary_union

CRS = 25832
SCHWELLE = 0.25       # Begruenungsanteil je Dachflaeche
MIN_DACHFLAECHE = 20  # m2

BASE = Path(__file__).resolve().parents[3]
GT = BASE / "lonius/vegetations_model/NDVI-ML/GT/GT_2024_belaubt_65_29.geojson"
DACH = BASE / "lonius/vegetations_model/NDVI-ML/Roof/ALKIS_2024_65_29.geojson"
STANDARD = [
    BASE / "lonius/vegetations_model/NDVI-ML/ML/inferenz_2024_65_29.geojson",
    BASE / 'lonius/vegetations_model/sam3/sam3_polygone prompt "green roof".geojson',
    BASE / "lonius/vegetations_model/sam3/sam3_polygone_prompt_vegetation.geojson",
]


def lade(pfad):
    return gpd.read_file(pfad).to_crs(CRS)


def flaechenkennzahlen(pred, gt):
    p, g = unary_union(pred.geometry), unary_union(gt.geometry)
    schnitt = p.intersection(g).area
    return {
        "IoU": schnitt / p.union(g).area,
        "% Matching Area": 100 * schnitt / g.area,
        "%FP Area": 100 * (p.area - schnitt) / p.area if p.area else float("nan"),
        "Pred Count": len(pred),
        "Pred Flaeche m2": p.area,
    }


def objektkennzahlen(pred, gt):
    """Beruehrung genuegt als Treffer -- wie in der Auswertung zu 5.4.2."""
    treffer_gt = gpd.sjoin(gt, pred, how="left", predicate="intersects")
    treffer_gt = treffer_gt.index_right.notna().groupby(level=0).any()
    treffer_pred = gpd.sjoin(pred, gt, how="left", predicate="intersects")
    treffer_pred = treffer_pred.index_right.notna().groupby(level=0).any()
    return {
        "% Matching Count": 100 * treffer_gt.mean(),
        "%FP Matching Count": 100 * (~treffer_pred).mean(),
    }


def entscheidung_je_dach(pred, dach):
    """Begruenungsanteil je Dachflaeche -> Ja/Nein bei 25 %."""
    p = unary_union(pred.geometry)
    anteil = dach.geometry.intersection(p).area / dach.geometry.area
    return set(dach.index[anteil >= SCHWELLE])


def objektbilanz(pred_ids, gt_ids):
    tp = len(pred_ids & gt_ids)
    fp, fn = len(pred_ids - gt_ids), len(gt_ids - pred_ids)
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
    return {
        "TP": tp, "FP": fp, "FN": fn,
        "Precision": prec, "Recall": rec, "F1": f1,
        "IoU": tp / (tp + fp + fn) if tp + fp + fn else 0.0,
    }


def zeile(werte):
    return "  ".join(
        f"{k}={v:.3f}" if isinstance(v, float) else f"{k}={v}"
        for k, v in werte.items()
    )


def main():
    pfade = [Path(a) for a in sys.argv[1:]] or STANDARD
    gt, dach = lade(GT), lade(DACH)
    dach = dach[dach.area >= MIN_DACHFLAECHE].reset_index(drop=True)
    gt_dach = entscheidung_je_dach(gt, dach)

    print(f"Referenz: {len(gt)} Objekte, {unary_union(gt.geometry).area:,.1f} m2")
    print(f"Dachflaechen ab {MIN_DACHFLAECHE} m2: {len(dach)}, "
          f"davon begruent nach Referenz: {len(gt_dach)}\n")

    for pfad in pfade:
        if not pfad.exists():
            print(f"[fehlt] {pfad.name}\n")
            continue
        pred = lade(pfad)
        print(pfad.name)
        print("  Flaeche  ", zeile(flaechenkennzahlen(pred, gt)))
        print("  Objekte  ", zeile(objektkennzahlen(pred, gt)))
        print("  je Dach  ", zeile(objektbilanz(entscheidung_je_dach(pred, dach), gt_dach)))
        print()


if __name__ == "__main__":
    main()
