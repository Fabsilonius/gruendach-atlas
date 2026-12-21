"""
Auswertung der visuellen Nachkartierung (Kapitel 5.5).

Liest die bearbeitete Prüfliste und ermittelt die vier Kennzahlen, die das
Kapitel trägt:

  1. Korrekturquote        — Anteil der Objekte, deren Modellurteil geändert
                             wurde. Vergleichsmaßstab: Berlin 2020 korrigierte
                             14.615 von 25.480 geprüften Dachflächen (57,4 %).
  2. Fehlerverteilung      — welche Fehlerbilder wie oft auftraten.
  3. Untererfassung        — aus der Zufallsstichprobe hochgerechnet, wie viele
                             Gründächer das Verfahren übersehen hat.
  4. Nachweisgrenze        — Abweichung zwischen den Jahrgängen vor und nach
                             der Nachkartierung. Das ist das eigentliche
                             Ergebnis: Es beziffert, wie viel der gemessenen
                             Veränderung Verfahrensrauschen war.

Aufruf aus dem Projektwurzelverzeichnis:
    python3 WGA_v5/build/auswertung_nachkartierung.py
"""

import json
import warnings
from pathlib import Path

import geopandas as gpd
import pandas as pd

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parents[2]
NK = ROOT / "WGA_v5" / "nachkartierung"
GPKG = NK / "pruefliste.gpkg"

JA = "gruendach"
NEIN = "kein_gruendach"
UNKLAR = "nicht_bewertbar"


TEXTFELDER = ["urteil_2022", "urteil_2024", "fehlerkategorie", "bemerkung"]


def lade():
    """Liest die Prüfliste und bereinigt Bearbeitungsartefakte aus QGIS.

    Beim Editieren entstehen leicht Geisterzeilen (Objekt ohne Geometrie,
    versehentlich doppelt angelegte Datensätze). Sie werden hier verworfen und
    protokolliert, damit sie die Kennzahlen nicht verfälschen.
    """
    p = gpd.read_file(GPKG, layer="pruefliste")
    roh = len(p)

    ohne_geom = int(p.geometry.isna().sum())
    if ohne_geom:
        print(f"Verworfen: {ohne_geom} Zeile(n) ohne Geometrie.")
        p = p[~p.geometry.isna()]

    doppelt = int(p.oid.duplicated().sum())
    if doppelt:
        print(f"Verworfen: {doppelt} doppelte oid (erster Treffer behalten).")
        p = p.drop_duplicates(subset="oid", keep="first")

    p = p.reset_index(drop=True)
    for c in TEXTFELDER:
        p[c] = p[c].fillna("").astype(str).str.strip()

    # Maßgeblich ist das eingetragene Urteil, nicht das Häkchen: beim Bearbeiten
    # bleibt 'geprueft' schon einmal ungesetzt, obwohl beide Jahre beurteilt
    # sind. Umgekehrt gibt es gesetzte Häkchen mit fehlendem Urteil.
    gueltig = [JA, NEIN, UNKLAR]
    bewertet = p.urteil_2022.isin(gueltig) | p.urteil_2024.isin(gueltig)

    ohne_haken = p[bewertet & (p.geprueft != 1)]
    if len(ohne_haken):
        print(f"Hinweis: {len(ohne_haken)} Objekte haben ein Urteil, aber kein "
              f"Häkchen 'geprueft' (lfd {', '.join(map(str, ohne_haken.lfd))}). "
              f"Sie werden mitgewertet.")

    luecke = p[bewertet & ~(p.urteil_2022.isin(gueltig) & p.urteil_2024.isin(gueltig))]
    if len(luecke):
        print(f"Achtung: {len(luecke)} Objekte sind nur für einen Jahrgang "
              f"beurteilt (lfd {', '.join(map(str, luecke.lfd))}). Sie zählen "
              f"für das fehlende Jahr nicht mit.")

    offen = int((~bewertet).sum())
    if offen:
        print(f"Hinweis: {offen} von {len(p)} Objekten ohne jedes Urteil.")
    print(f"Gelesen: {roh} Zeilen, ausgewertet: {int(bewertet.sum())} von {len(p)}.\n")
    return p[bewertet].copy(), len(p)


def kennzahlen(p):
    erg = {}
    v = p[p.gruppe == "verdacht"]
    s = p[p.gruppe == "stichprobe"]

    # --- 1. Korrekturquote -------------------------------------------------
    def geaendert(row, jahr):
        urteil = row[f"urteil_{jahr}"]
        if urteil not in (JA, NEIN):      # leer oder nicht bewertbar
            return None
        return (row[f"modell_{jahr}"] == "gruendach") != (urteil == JA)

    for jahr in ["2022", "2024"]:
        v[f"korr_{jahr}"] = v.apply(lambda r: geaendert(r, jahr), axis=1)
    korr = v[["korr_2022", "korr_2024"]].any(axis=1)
    erg["korrekturquote"] = dict(
        geprueft=int(len(v)),
        korrigiert=int(korr.sum()),
        quote_prozent=round(100 * korr.mean(), 1) if len(v) else None,
        vergleich_berlin_2020_prozent=57.4,
    )

    # --- 2. Fehlerverteilung ----------------------------------------------
    fk = p.fehlerkategorie.replace("", "(leer)").value_counts()
    erg["fehlerkategorien"] = {k: int(x) for k, x in fk.items()}

    # --- 3. Untererfassung aus der Stichprobe ------------------------------
    # Die Stichprobe ist aus den nie erkannten Gebäuden gezogen. Jedes dort
    # gefundene Gründach steht für rund 29 weitere im Gebiet, deshalb wird das
    # Konfidenzintervall mitgeführt: bei so kleinen Fallzahlen ist der
    # Punktschätzer allein irreführend.
    if len(s):
        stat = json.loads((ROOT / "WGA_v5" / "data" / "statistik.json").read_text())
        # Die Verdachtsmenge steht in der Prüfliste selbst. Sie aus statistik.json
        # abzuleiten wäre von der Aufrufreihenfolge abhängig: Nach dem Lauf von
        # build_wga_v53.py enthält die Datei den geprüften Stand, nicht den
        # Modellstand, und führt die Klasse "teilbegruent" nicht mehr.
        erkannt = int(len(v))
        u = {}
        for j in ["2022", "2024"]:
            bew = s[s[f"urteil_{j}"].isin([JA, NEIN])]
            x, n = int((bew[f"urteil_{j}"] == JA).sum()), int(len(bew))
            grund = int(stat["bestand"][j]["gepruefte_gebaeude"]) - erkannt
            lo, hi = clopper_pearson(x, n)
            u[j] = dict(
                stichprobe=n, gefunden=x, rate_prozent=round(100 * x / n, 2),
                nicht_erkannte_gebaeude=grund,
                hochgerechnet=int(round(grund * x / n)),
                intervall_95=[int(round(grund * lo)), int(round(grund * hi))],
                nicht_bewertbar=int((s[f"urteil_{j}"] == UNKLAR).sum()),
            )
        u["hinweis"] = ("Hochrechnung auf die nie erkannten Gebäude. Das "
                        "Intervall ist weit, weil die Trefferzahl klein ist.")
        erg["untererfassung"] = u

    # --- 3b. Trefferquote im sicheren Bereich (Priorität 3) ----------------
    p3 = v[v.prio == 3]
    if len(p3):
        t = {}
        for j in ["2022", "2024"]:
            bew = p3[p3[f"urteil_{j}"].isin([JA, NEIN])]
            ja = int((bew[f"urteil_{j}"] == JA).sum())
            t[j] = dict(geprueft=int(len(bew)), bestaetigt=ja,
                        widerlegt=int(len(bew)) - ja,
                        precision=round(ja / len(bew), 3) if len(bew) else None,
                        nicht_bewertbar=int((p3[f"urteil_{j}"] == UNKLAR).sum()))
        t["hinweis"] = ("Gebäude, die das Modell in beiden Jahrgängen für "
                        "Gründächer hält. Maß für die Verlässlichkeit des "
                        "veröffentlichten Bestands.")
        erg["sicherer_bereich"] = t

    # --- 4. Nachweisgrenze vor und nach der Nachkartierung -----------------
    def zaehle(jahr, korrigiert):
        if not korrigiert:
            return int((p[f"modell_{jahr}"] == "gruendach").sum())
        u = p[f"urteil_{jahr}"]
        return int((u == JA).sum())

    vor = {j: zaehle(j, False) for j in ["2022", "2024"]}
    nach = {j: zaehle(j, True) for j in ["2022", "2024"]}
    unklar = {j: int((p[f"urteil_{j}"] == UNKLAR).sum()) for j in ["2022", "2024"]}

    def abw(d):
        return round(100 * (d["2024"] / d["2022"] - 1), 1) if d["2022"] else None

    erg["nachweisgrenze"] = dict(
        vor_nachkartierung=dict(**vor, abweichung_prozent=abw(vor)),
        nach_nachkartierung=dict(**nach, abweichung_prozent=abw(nach)),
        nicht_bewertbar=unklar,
        hinweis="Bezogen auf die geprüfte Menge, nicht auf das gesamte Gebiet.",
    )

    # --- 5. Wechselbilanz --------------------------------------------------
    # Die tragende Kennzahl des Kapitels: Wie viele der vom Modell gemeldeten
    # Jahrgangswechsel hält die visuelle Prüfung für echte Veränderungen?
    b = p[p.urteil_2022.isin([JA, NEIN]) & p.urteil_2024.isin([JA, NEIN])]
    w = b[b.prio == 1]
    if len(w):
        mv = (w.modell_2022 == "gruendach") & (w.modell_2024 != "gruendach")
        mz = (w.modell_2022 != "gruendach") & (w.modell_2024 == "gruendach")
        hv = (w.urteil_2022 == JA) & (w.urteil_2024 == NEIN)
        hz = (w.urteil_2022 == NEIN) & (w.urteil_2024 == JA)
        gemeldet, echt = int((mv | mz).sum()), int((hv | hz).sum())
        erg["wechselbilanz"] = dict(
            grundmenge=int(len(w)),
            gemeldete_wechsel=gemeldet,
            davon_verlust=int(mv.sum()),
            davon_zugang=int(mz.sum()),
            bestaetigte_wechsel=echt,
            bestaetigter_verlust=int(hv.sum()),
            bestaetigter_zugang=int(hz.sum()),
            scheinwechsel=gemeldet - echt,
            scheinanteil_prozent=round(100 * (1 - echt / gemeldet), 1) if gemeldet else None,
            haeufigste_ursache_scheinverlust=(
                w[mv & ~hv].fehlerkategorie.replace("", "(leer)").value_counts()
                .head(3).to_dict()),
            hinweis="Nur Priorität 1 (vom Modell gemeldete Wechsel), beide "
                    "Jahrgänge bewertbar.",
        )

    # --- 6. Modellgüte je Jahrgang ----------------------------------------
    guete = {}
    for jahr in ["2022", "2024"]:
        s = p[p[f"urteil_{jahr}"].isin([JA, NEIN])]
        if not len(s):
            continue
        m = s[f"modell_{jahr}"] == "gruendach"
        h = s[f"urteil_{jahr}"] == JA
        tp, fp = int((m & h).sum()), int((m & ~h).sum())
        fn, tn = int((~m & h).sum()), int((~m & ~h).sum())
        prec = tp / (tp + fp) if tp + fp else 0.0
        rec = tp / (tp + fn) if tp + fn else 0.0
        guete[jahr] = dict(
            n=int(len(s)), tp=tp, fp=fp, fn=fn, tn=tn,
            precision=round(prec, 3), recall=round(rec, 3),
            f1=round(2 * prec * rec / (prec + rec), 3) if prec + rec else 0.0)
    guete["hinweis"] = ("Auf der gezielt ausgewählten Prüfmenge, nicht auf einer "
                        "Zufallsstichprobe. Nicht mit den Werten aus 5.4.4 "
                        "vergleichbar.")
    erg["modellguete_je_jahrgang"] = guete

    # --- 7. Bestandsbilanz: zwei Aufnahmen gegen Fortschreibung -----------
    # Beide Wege sind vertretbar. Sie werden nebeneinandergestellt, weil ihr
    # Abstand die eigentliche Unsicherheit sichtbar macht.
    b22 = v.urteil_2022 == JA
    b24_unabh = v.urteil_2024 == JA
    # Beleg heißt: im Ausgangsjahr ausdrücklich das Gegenteil festgestellt.
    # "nicht bewertbar" oder ein leeres Feld sind kein Beleg — sonst zählt jedes
    # 2022 verdeckte Dach als Neuanlage und die Bilanz kippt nach oben.
    rueckbau = (v.urteil_2022 == JA) & (v.urteil_2024 == NEIN)
    zugang = (v.urteil_2022 == NEIN) & (v.urteil_2024 == JA)
    # Bestandszugang ohne Beleg: 2022 nicht beurteilbar, 2024 eindeutig grün.
    # Kommt in den Bestand, ist aber keine belegte Veränderung.
    nachtrag = (~v.urteil_2022.isin([JA, NEIN])) & (v.urteil_2024 == JA)
    b24_fort = (b22 & ~rueckbau) | zugang | nachtrag
    verdeckt = int((b22 & (v.urteil_2024 == UNKLAR)).sum())

    def quote(n22, n24):
        return round(100 * (n24 / n22 - 1), 1) if n22 else None

    erg["bestandsbilanz"] = dict(
        zwei_aufnahmen=dict(
            bestand_2022=int(b22.sum()), bestand_2024=int(b24_unabh.sum()),
            veraenderung_prozent=quote(int(b22.sum()), int(b24_unabh.sum()))),
        fortschreibung=dict(
            bestand_2022=int(b22.sum()),
            belegter_rueckbau=int(rueckbau.sum()),
            belegter_zugang=int(zugang.sum()),
            nachtrag_ohne_beleg=int(nachtrag.sum()),
            bestand_2024=int(b24_fort.sum()),
            veraenderung_prozent=quote(int(b22.sum()), int(b24_fort.sum()))),
        belegte_veraenderung=dict(
            zugang=int(zugang.sum()), rueckbau=int(rueckbau.sum()),
            netto=int(zugang.sum()) - int(rueckbau.sum()),
            vorzeichentest_p=round(vorzeichentest(int(zugang.sum()),
                                                  int(rueckbau.sum())), 4)),
        differenz_der_methoden=int(b24_fort.sum()) - int(b24_unabh.sum()),
        davon_2024_verdeckt=verdeckt,
        hinweis="Nur die vom Modell erkannten Gebäude. Die Untererfassung aus "
                "der Stichprobe ist hier nicht eingerechnet.",
    )
    return erg


def vorzeichentest(zugang, rueckbau):
    """Wahrscheinlichkeit, das beobachtete Übergewicht bei reinem Zufall zu sehen."""
    from scipy import stats
    n = zugang + rueckbau
    return stats.binomtest(zugang, n, 0.5).pvalue if n else 1.0


def clopper_pearson(x, n, alpha=0.05):
    """Exaktes Konfidenzintervall für einen Anteil (Beta-Verteilung)."""
    from scipy import stats
    lo = stats.beta.ppf(alpha / 2, x, n - x + 1) if x > 0 else 0.0
    hi = stats.beta.ppf(1 - alpha / 2, x + 1, n - x) if x < n else 1.0
    return lo, hi


def main():
    if not GPKG.exists():
        raise SystemExit(f"Prüfliste nicht gefunden: {GPKG}\n"
                         f"Zuerst WGA_v5/build/pruefliste.py ausführen.")
    p, gesamt = lade()
    if p.empty:
        raise SystemExit("Noch keine Objekte als geprüft markiert (Feld 'geprueft' = 1).")

    erg = kennzahlen(p)
    erg["bearbeitungsstand"] = dict(geprueft=int(len(p)), gesamt=int(gesamt))

    (NK / "kennzahlen_nachkartierung.json").write_text(
        json.dumps(erg, indent=2, ensure_ascii=False))
    print(json.dumps(erg, indent=2, ensure_ascii=False))

    zeilen = []
    k, n = erg["korrekturquote"], erg["nachweisgrenze"]
    zeilen.append(["Korrekturquote", f"{k['korrigiert']} von {k['geprueft']}",
                   f"{k['quote_prozent']} %", "Berlin 2020: 57,4 %"])
    zeilen.append(["Gründächer 2022", n["vor_nachkartierung"]["2022"],
                   n["nach_nachkartierung"]["2022"], ""])
    zeilen.append(["Gründächer 2024", n["vor_nachkartierung"]["2024"],
                   n["nach_nachkartierung"]["2024"], ""])
    zeilen.append(["Abweichung zwischen den Jahrgängen",
                   f"{n['vor_nachkartierung']['abweichung_prozent']} %",
                   f"{n['nach_nachkartierung']['abweichung_prozent']} %",
                   "vor / nach Nachkartierung"])
    if "wechselbilanz" in erg:
        w = erg["wechselbilanz"]
        zeilen.append(["Gemeldete Jahrgangswechsel", w["gemeldete_wechsel"],
                       w["bestaetigte_wechsel"],
                       f"davon Scheinwechsel: {w['scheinwechsel']} "
                       f"({w['scheinanteil_prozent']} %)"])
        zeilen.append(["  darunter Verluste", w["davon_verlust"],
                       w["bestaetigter_verlust"], ""])
        zeilen.append(["  darunter Zugänge", w["davon_zugang"],
                       w["bestaetigter_zugang"], ""])
    for jahr, gz in erg["modellguete_je_jahrgang"].items():
        if jahr == "hinweis":
            continue
        zeilen.append([f"Modellgüte {jahr} (Prüfmenge)",
                       f"Precision {gz['precision']:.2f}",
                       f"Recall {gz['recall']:.2f}",
                       f"n = {gz['n']}, F1 {gz['f1']:.2f}"])
    df = pd.DataFrame(zeilen, columns=["Kennzahl", "vor", "nach", "Anmerkung"])
    df.to_csv(NK / "Anhang_Nachkartierung.csv", sep=";", index=False)
    print(f"\nGeschrieben: kennzahlen_nachkartierung.json und Anhang_Nachkartierung.csv")


if __name__ == "__main__":
    main()
