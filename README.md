# Wilhelmsburger Gründach-Atlas

**GeoAI in der Stadtplanung. Automatisierte Gründach-Erfassung mit GeoAI: Der
Wilhelmsburger Gründach-Atlas als Werkzeug der Stadtplanung**
Masterthesis Stadtplanung, Technische Hochschule Lübeck (2026) · Fabian Schlag

[**Atlas öffnen**](https://fabsilonius.github.io/gruendach-atlas-v6/) ·
[**Zusammenfassung (PDF)**](zusammenfassung/Zusammenfassung.pdf) ·
[Vorgängerfassung v5.5](https://fabsilonius.github.io/gruendach-atlas-v5/)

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

<img src="docs/img/pipeline.png" alt="Gesamtpipeline von den Rohdaten bis zum Atlas" width="640">

- **Modelle:** trainiert mit [geoai](https://github.com/opengeos/geoai)
  (Qiusheng Wu), aufbauend auf
  [segmentation-models-pytorch](https://github.com/qubvel-org/segmentation_models.pytorch).
  Die Trainings-Notebooks gehen auf die Beispiele von geoai zurück.
- **Daten:** digitale Orthophotos, ALKIS, Dachflächen Hamburg; EPSG:25832. Siehe
  [Datenquellen.md](Datenquellen.md).
- **Werkzeuge:** Python, PyTorch, GeoPandas, rasterio, QGIS, Leaflet.

## Aufbau des Repositorys

| Ordner | Inhalt |
|---|---|
| `zusammenfassung/` | Kurzfassung der Arbeit |
| `code/1_vorbereitung/` | Zuschnitt und Aufbereitung der Dachflächen |
| `code/2_training/` | Training der Dach- und Vegetationsmodelle |
| `code/3_inferenz/` | Inferenz über Wilhelmsburg, mehrere Jahrgänge |
| `code/4_vergleich/` | Regelbasierte Verfahren, Kanalvergleich, SAM3 |
| `code/5_datensatz/` | Datensatz, Nachkartierung, Fortschreibung |
| `code/6_verschneidung/` | Verschneidung mit Hitze-, Starkregen- und Sozialdaten |
| `training/` | Trainingsprotokolle der Modellläufe |
| `daten/` | Kennzahlen und Auswertungstabellen |
| `atlas/` | Quelltext und Daten der Webanwendung |

Der Code dokumentiert den Forschungsweg, er ist **kein lauffähiges Paket**.
Notebooks stammen aus Google Colab, Ausgaben sind entfernt, und `DATA_ROOT` bzw.
`DRIVE` stehen für lokale Datenpfade. Ordnernamen in den Pfaden entsprechen dem
Stand während der Bearbeitung.

Den Atlas lokal starten:

```bash
python3 -m http.server 8000 --directory atlas
```

## Nicht enthalten

- **Rohdaten** (Orthophotos, Geobasisdaten): beim jeweiligen Anbieter beziehbar.
- **Modellgewichte und Trainingsdaten:** auf Anfrage.
- **Vollständige Thesis:** auf Anfrage.
- **Korrespondenz mit Behörden:** enthält Personenangaben.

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
zusammengestellt.

## Quellen und Rechte

Luftbilder und Geobasisdaten: Landesbetrieb Geoinformation und Vermessung
Hamburg und weitere in [Datenquellen.md](Datenquellen.md) genannte Anbieter; es
gelten deren Lizenzen. OpenStreetMap-Daten © OpenStreetMap-Mitwirkende (ODbL).
Für Code, Texte und Abbildungen dieses Repositorys ist noch keine Lizenz
vergeben.

## Kontakt

[GitHub @Fabsilonius](https://github.com/Fabsilonius)
