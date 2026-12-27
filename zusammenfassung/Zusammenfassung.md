---
title: "Wilhelmsburger Gründach-Atlas"
subtitle: "Zusammenfassung der Masterthesis „GeoAI in der Stadtplanung“ · Master Stadtplanung · Technische Hochschule Lübeck · 2026"
author: "Fabian Schlag"
lang: de
---

## Ausgangslage

Ab dem 01.01.2027 gilt in Hamburg die Solargründach-Pflicht: Dächer bis 10 Grad
Neigung sind zu 70 % zu begrünen und zu mindestens 30 % mit Photovoltaik zu
belegen. Aus Anreiz wird Verordnung, und dafür braucht es einen Ausgangswert.
Veröffentlicht sind zwei ältere Zahlen aus einer Luftbildauswertung für die
Abwassergebühr (gut 1 % beziehungsweise etwa 2 % der Dachfläche, mit
unterschiedlichen Bezugsflächen). Ein gebäudescharfer Bestand fehlt.

Die Arbeit untersucht am Beispiel der Elbinsel Wilhelmsburg, ob sich ein solcher
Bestand mit GeoAI aus öffentlichen Luftbildern und Geobasisdaten herstellen und
fortschreiben lässt.

## Fragen

1. **Planerisch:** Wie kann der Wilhelmsburger Gründach-Atlas Bestände, Potenziale
   und zeitliche Veränderungen von Gründächern zwischen 2022 und 2024 sichtbar
   machen?
2. **Methodisch:** Welches Verfahren eignet sich am besten?
3. **Reflexion:** Unter welchen Voraussetzungen ist GeoAI für stadtplanerische
   Entscheidungen nutzbar, am Beispiel der Gründacherfassung?

## Vorgehen

Die Aufgabe wurde in zwei Ebenen zerlegt: **Wo ist das Dach?** und **Welche
Dächer sind begrünt?** Auf beiden Ebenen traten selbst trainierte neuronale Netze
gegen eine regelbasierte Alternative und ein Grundlagenmodell (SAM 3) an.
Datengrundlage sind digitale Orthophotos mit Nahinfrarot aus mehreren Jahrgängen,
ALKIS und der Datensatz Dachflächen Hamburg. Die finalen Modelle wurden auf acht
Kacheln über 200 Epochen trainiert.

## Verfahrensvergleich

**Dachvegetation (Einstufung je Dach)**

| Verfahren | Precision | Recall | F1 |
|---|--:|--:|--:|
| U-Net, EfficientNet-B3 (selbst trainiert) | 0,861 | 0,906 | **0,883** |
| NDVI mit Filterkaskade | 0,565 | 0,500 | 0,530 |
| NDVI-Schwellenwert 0,10 | 0,214 | 0,896 | 0,345 |

Über die Jahrgänge bleibt das Modell stabil (F1 0,882 unbelaubt, 0,884 belaubt),
die Filterkaskade nicht (0,608 und 0,430). In einem separaten Test mit 34
begrünten Dächern erreicht das Modell F1 0,899, SAMGeo3 0,495.

**Dachgeometrie (813 Referenzobjekte)**

| Verfahren | IoU | erkannte Objekte | Fehlalarme (Objekte) |
|---|--:|--:|--:|
| Semantisches Modell | 0,845 | 574 | 34,8 % |
| Instanzmodell | 0,804 | 683 | 36,6 % |
| SAMGeo3 | 0,823 | 942 | 52,4 % |

Die trainierten Modelle fassen benachbarte Dächer zusammen, SAMGeo3 zerteilt sie.
Gewählt wurde deshalb der amtliche Datensatz **Dachflächen Hamburg mit ALKIS**.

## Vom Modell zum Datensatz

Die ungeclippte Modellausgabe weicht zwischen den Jahrgängen um 61 % ab. Die
Verschneidung mit der Dachgeometrie senkt die Abweichung auf 16 %, die Schwelle
von 20 % Begrünungsgrad auf 1,4 %. Anschließend wurden 596 Gebäude manuell
nachkartiert, nach dem Vorbild Berlins. Die Korrekturquote lag bei 29,4 %
gegenüber 57,4 % im Berliner Gründachkataster. Jedes Objekt führt seine Herkunft
mit.

## Ergebnis

| | 2022 | 2024 |
|---|--:|--:|
| Geprüfte Gebäude | 9.051 | 9.078 |
| Gründächer, belegt | 227 | 236 |
| Dachfläche der Gründachgebäude | 13,11 ha | 13,55 ha |
| Begrünte Fläche (2024 fortgeschrieben) | 5,90 ha | 6,19 ha |

Das Ergebnis ist als **Wilhelmsburger Gründach-Atlas** veröffentlicht: eine
Webanwendung mit Bestandsebene und Potenzialebene samt Kostenrechner, ohne
Server, Datenbank, Anmeldung und Cookies.

<https://fabsilonius.github.io/gruendach-atlas-v6/>

## Als Bestandsaufnahme belastbar, als Monitoring nicht

Von 75 gemeldeten Veränderungen zwischen 2022 und 2024 bestätigten sich neun,
alle als Zugänge; **88 % waren Verfahrensrauschen**. Es erklärt sich maßgeblich
aus abweichenden Aufnahmebedingungen der Bildjahrgänge. Der Bestand wird deshalb
fortgeschrieben, statt zwei unabhängige Erhebungen zu vergleichen.

## Wann lohnt sich das lernbasierte Verfahren?

Für ein einzelnes Jahr stellt sich der Zeitvorteil gegenüber dem
NDVI-Schwellenwert erst ab etwa 24.000 zu prüfenden Gebäuden ein, bei mehreren
Jahrgängen ab dem dritten. In Wilhelmsburg lag der Gewinn in der Genauigkeit und
der Übertragbarkeit, nicht in der Zeitersparnis.

## Empfehlungen an Hamburgs Behörden (Auswahl aus neun)

- Den Gründachbestand als Fachaufgabe verankern.
- Den Gründachnachweis der Solargründach-Pflicht im Baugenehmigungsverfahren als
  Datenfeld erfassen und bei der Abnahme bestätigen.
- Befliegungsbedingungen festschreiben (TrueDOP, Nahinfrarot, Belaubungszustand).
- Kartierregeln verbindlich festlegen und veröffentlichen.
- Einen Nullstand als Ausgangswert übernehmen, bevor die Pflicht greift.

Ausdrücklich nicht empfohlen wird eine automatisierte Vollzugsprüfung: Jedes
übersehene Gründach würde eine Person zu Unrecht adressieren.

## Grenzen

- Ein offener Benchmark-Datensatz fehlt; die Referenzdaten wurden selbst
  erstellt. Die Vegetationsreferenz ging aus einem überarbeiteten NDVI-Lauf hervor.
- Hochgerechnet fehlen rund 30 Gründächer, überwiegend kleine Dächer.

## Einsatz generativer KI

Die Webanwendung ist unter Zuhilfenahme generativer KI entstanden; Funktionen,
Datengrundlage und zulässige Aussagen wurden vom Autor entschieden und geprüft.
Diese Zusammenfassung wurde mit KI-Unterstützung aus den Kapiteln der Thesis
erstellt.
