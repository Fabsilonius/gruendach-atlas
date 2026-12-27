# Wilhelmsburger Gründach-Atlas

**GeoAI in der Stadtplanung. Automatisierte Gründach-Erfassung mit GeoAI: Der
Wilhelmsburger Gründach-Atlas als Werkzeug der Stadtplanung**
Masterthesis Stadtplanung, Technische Hochschule Lübeck (2026) · Fabian Schlag

[**Atlas öffnen**](https://fabsilonius.github.io/gruendach-atlas-v6/) ·
[**Zusammenfassung (PDF)**](zusammenfassung/Zusammenfassung.pdf)

![Oberfläche des Atlas mit Bestandsebene](docs/img/atlas.png)

> **Abstract:** Hamburg's solar green roof obligation takes effect on 1 January
> 2027, yet no building-level baseline of existing green roofs exists. Using the
> Elbe island of Wilhelmsburg as a case, this thesis examines whether such a
> baseline can be produced and updated with GeoAI from public aerial imagery and
> official base data, and builds the Wilhelmsburger Gründach-Atlas (WGA) from the
> result. Four combinations of roof geometry (learned or official dataset) and
> vegetation detection (learned or NDVI threshold) are compared, along with a
> foundation model (SAM 3). The best result comes from combining the official
> dataset „Dachflächen Hamburg“ with a self-trained U-Net for vegetation detection
> (object-level F1 0.883). After manual review of 596 buildings, the atlas records
> 227 (2022) and 236 (2024) verified green roofs. As an inventory the dataset is
> reliable; as monitoring it is not: 88 % of the changes reported between image
> years are method noise. The thesis draws conclusions for using GeoAI in planning
> and derives nine recommendations for Hamburg's authorities.

## Worum es geht

Ab dem **01.01.2027** gilt in Hamburg die Solargründach-Pflicht. Einen
belastbaren Ausgangswert, an dem sich ihre Wirkung messen ließe, gibt es nicht.
Die Arbeit fragt, ob sich diese Lücke mit GeoAI und öffentlich zugänglichen Daten
schließen lässt, und was ein solches Werkzeug in der Planung leisten kann.

## Ergebnis

| | 2022 | 2024 |
|---|--:|--:|
| Geprüfte Gebäude | 9.051 | 9.078 |
| Gründächer | 227 | 236 |
| Dachfläche der Gründachgebäude | 13,11 ha | 13,55 ha |
| Begrünte Fläche (2024 fortgeschrieben) | 5,90 ha | 6,19 ha |

*Kennzahlen im Stand der Thesis. Die Kartendateien unter `atlas/data/` weisen
222 (2022) und 233 (2024) Objekte der Klasse `gruendach` aus.*

**Dachvegetation:** Gründach ja oder nein, je Dach

| Verfahren | Precision | Recall | F1 |
|---|--:|--:|--:|
| **U-Net, EfficientNet-B3** (selbst trainiert) | 0,861 | 0,906 | **0,883** |
| NDVI mit Filterkaskade | 0,565 | 0,500 | 0,530 |
| NDVI-Schwellenwert 0,10 | 0,214 | 0,896 | 0,345 |

In einem separaten Test auf einem Ausschnitt mit 34 begrünten Dächern erreicht
das eigene Modell F1 0,899, SAMGeo3 mit dem Prompt „vegetation“ 0,495.

**Dachgeometrie:** Vergleich auf einer Testkachel mit 813 Referenzobjekten

| Verfahren | IoU | erkannte Objekte | Fehlalarme (Objekte) |
|---|--:|--:|--:|
| Semantisches Modell (selbst trainiert) | 0,845 | 574 | 34,8 % |
| Instanzmodell (selbst trainiert) | 0,804 | 683 | 36,6 % |
| SAMGeo3 | 0,823 | 942 | 52,4 % |

Gewählt wurde der amtliche Datensatz **Dachflächen Hamburg mit ALKIS**, weil er
die Gebäude als einzelne Objekte führt.

**Zwei Befunde, wichtiger als die Modellgüte**

1. **Die Geometrie entscheidet mit.** Die ungeclippte Modellausgabe weicht
   zwischen den Jahrgängen um 61 % ab. Die Verschneidung mit der Dachgeometrie
   senkt die Abweichung auf 16 %, die Schwelle von 20 % Begrünungsgrad auf 1,4 %.
2. **Als Monitoring taugt das Verfahren nicht.** Von 75 gemeldeten Veränderungen
   bestätigten sich neun; 88 % waren Verfahrensrauschen.

**Empfehlung:** Den Gründachnachweis der Solargründach-Pflicht im
Baugenehmigungsverfahren als Datenfeld erfassen und bei der Abnahme bestätigen.

## Verfahren

Der Kerngedanke: **Die Dachgeometrie kommt aus amtlichen Daten, gelernt wird nur
die Vegetation.** Entschieden wird je Gebäude, nach dem begrünten Anteil des Dachs.

| Schritt | Befehl | Inhalt |
|---|---|---|
| 1 Vorbereiten | `prepare` | Dachflächen auf die Bilder zuschneiden, je Gebäude zusammenfassen, Trainings-Patches erzeugen |
| 2 Trainieren | `train` | semantische oder Instanz-Segmentierung |
| 3 Anwenden | `predict` | Inferenz je Bildflug, Vektorisierung zu einer Ebene |
| 4 Vergleichen | `baseline`, `evaluate` | NDVI und SAM 3 als Alternativen; Kennzahlen nach Fläche, Objekt und Dach |
| 5 Zusammenführen | `inventory` | begrünter Anteil je Gebäude, Gründächer je Bildflug |

<img src="docs/img/pipeline.png" alt="Gesamtpipeline von den Rohdaten bis zum Atlas" width="560">

## Verwendung

```bash
pip install -r requirements.txt
cp config/config.example.yaml config/config.yaml   # Pfade anpassen

python -m greenroof prepare vegetation
python -m greenroof train vegetation
python -m greenroof predict vegetation test
python -m greenroof predict vegetation campaign_a
python -m greenroof predict vegetation campaign_b
python -m greenroof baseline ndvi test
python -m greenroof evaluate
python -m greenroof inventory
```

Benötigt werden eigene Orthophotos (GeoTIFF, 20 cm, für NDVI mit Nahinfrarot),
ein Dachflächendatensatz und von Hand geprüfte Labels. Für das Training wird eine
GPU empfohlen.

## Aufbau

```
├── greenroof/          Python-Paket mit den fünf Schritten
├── config/             Beispielkonfiguration
├── results/            Kennzahlen der Verfahren und Trainingsläufe
├── atlas/              Quelltext und Daten der Webanwendung
├── zusammenfassung/    Kurzfassung der Thesis
├── docs/               Abbildungen
└── Datenquellen.md     Quellen und Abrufdaten
```

Der Code ist eine aufgeräumte Fassung der Notebooks und Skripte, mit denen die
Thesis entstanden ist. Den Atlas lokal starten:
`python -m http.server 8000 --directory atlas`

## Nicht enthalten

Das Repository zeigt die Grundform des Verfahrens. Der veröffentlichte Atlas lässt
sich damit allein nicht reproduzieren. Es fehlen:

- Modellgewichte, Trainingsdaten und Annotationsregeln,
- die kalibrierte Auswahl der Dachflächen, die Nachkartierung und die Regeln der
  Fortschreibung,
- Rohdaten (beim jeweiligen Anbieter beziehbar) und die vollständige Thesis.

Bei Interesse an Zusammenarbeit oder Einblick: gern Kontakt aufnehmen.

## Grenzen

- Ein offener Benchmark-Datensatz fehlt; die Referenzdaten wurden selbst erstellt.
  Die Vegetationsreferenz ging aus einem überarbeiteten NDVI-Lauf hervor.
- Hochgerechnet aus einer Stichprobe fehlen rund 30 Gründächer, überwiegend
  kleine Dächer. Der Atlas erfasst etwa neun Zehntel des Bestands.
- Kein produktionsreifes Werkzeug.

## Einsatz generativer KI

Die Webanwendung ist unter Zuhilfenahme generativer KI entstanden; Funktionen,
Datengrundlage und zulässige Aussagen habe ich entschieden und geprüft. Dieses
Repository und die Zusammenfassung wurden mit KI-Unterstützung (Claude)
zusammengestellt und überarbeitet.

## Quellen und Rechte

Luftbilder und Geobasisdaten: Landesbetrieb Geoinformation und Vermessung
Hamburg und weitere in [Datenquellen.md](Datenquellen.md) genannte Anbieter; es
gelten deren Lizenzen. OpenStreetMap-Daten © OpenStreetMap-Mitwirkende (ODbL).

© 2026 Fabian Schlag. Code, Texte und Abbildungen sind zur Ansicht veröffentlicht,
eine Lizenz zur Weiterverwendung ist nicht erteilt. Das Training baut auf
[geoai](https://github.com/opengeos/geoai) (Qiusheng Wu) und
[segmentation-models-pytorch](https://github.com/qubvel-org/segmentation_models.pytorch)
auf.

## Kontakt

[GitHub @Fabsilonius](https://github.com/Fabsilonius)
