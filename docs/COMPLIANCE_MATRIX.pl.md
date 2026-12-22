---
title: Bank Marketing MLOps — publiczna mapa dowodów
updated: 2026-12-22
---

# Zakres i deklaracja

Celem jest poziom **5,0**. Poniżej zestawiono **37 wymagań kumulatywnych**
z implementacją i wynikami dostępnymi 22 grudnia 2026 r. Ocena prowadzącego
i samodzielna obrona pozostają otwarte. [Raport techniczny](PROJECT_REPORT.pl.md)
zawiera sekcje 0–14 oraz notę o AI. [Warunki akceptacji](0101-acceptance.pl.md)
rozdzielają demonstrator, wydanie obrazu i ocenę RAG.

- **PASS** oznacza dowód w podanym zakresie, w tym lokalnym lub syntetycznym.
- **PARTIAL** oznacza potwierdzoną część wymagania z otwartym warunkiem.
- **FAIL** wskazuje wykonaną kontrolę z wynikiem negatywnym.
- **BLOCKED** oznacza brak możliwości wykonania lub dopuszczenia danego etapu.

Wyniki odnoszą się do wskazanych przebiegów. Kod pokazuje sposób wykonania,
a raporty podają obserwacje. Agregaty lokalne z 18–22 grudnia mają oznaczoną
wersję lub zakres. Nie udostępniamy surowych danych, modeli ani zapisów sesji.

## Ocena 3,0 — powtarzalny eksperyment

| ID | Wymaganie | Implementacja i dowód | Stan |
| --- | --- | --- | --- |
| 3.0-01 | Problem, użytkownik i miara sukcesu | [Kontekst](PROJECT_REPORT.pl.md#1-problem-i-kontekst). Analityk szereguje kontakty przed rozmową. AP porównujemy z Dummy. | PASS |
| 3.0-02 | Publiczny zbiór, pochodzenie i licencja | [Karta danych](DATA_CARD.md) i [CC BY 4.0](../DATA_LICENSE.md). UCI Bank Marketing, 41 188 × 21. | PASS |
| 3.0-03 | Dobór i uzasadnienie modelu | [Karta końcowa](FINAL_MODEL_CARD.pl.md). Regresja logistyczna po skalowaniu i kodowaniu kategorii, porównana z alternatywami. | PASS |
| 3.0-04 | Indywidualne repozytorium i historia | Historia Git i [nota o AI](PROJECT_REPORT.pl.md#13-nota-o-ai) dokumentują rozwój. Samodzielność i zrozumienie wymagają potwierdzenia na obronie. | PARTIAL |
| 3.0-05 | Jedna komenda | [CLI](../src/cli.py) wykonuje `prepare → train → evaluate`. [Audyt](../reports/compliance_audit_20261215.pl.md) obejmuje czyste środowisko. | PASS lokalny |
| 3.0-06 | Python, blokada zależności, konfiguracja, ziarna | [Python](../.python-version), [uv.lock](../uv.lock), [parametry](../configs/config.yaml). Lokalnie 209/209 zgodnych wersji na `3566584`. | PASS |
| 3.0-07 | Wersja danych lub manifest | [Manifest SHA-256](../metadata/data_manifest.json) i [pobranie UCI](../scripts/ci_uci.py). Potwierdzone odtworzenie i walidacja w CI. | PASS |
| 3.0-08 | Baseline i podział | [Kontrola wycieku](LEAKAGE.md), [protokół](EXPERIMENT_PROTOCOL.md). Dummy, czasowy podział 60/15/10/15, bez `duration`. | PASS |
| 3.0-09 | Artefakty modelu i metryk | [Potok](../src/pipeline.py), [wyniki eksperymentów](../reports/lesson5_experiments.json) i [rejestr](../reports/lesson7_registry.pl.md). Modele pozostają lokalne. | PASS |
| 3.0-10 | Odtworzenie po klonowaniu | [README](../README.md) i [reprodukcja 3566584](PROJECT_REPORT.pl.md#5-testy) na tym samym komputerze. Bieżące polecenia porównano z kodem i CI. | PASS techniczny dla poprzedniego klonu |

## Ocena 3,5 — kontrolowany i testowany potok

| ID | Wymaganie | Implementacja i dowód | Stan |
| --- | --- | --- | --- |
| 3.5-01 | Jawne etapy | [DVC](../dvc.yaml) definiuje pięć etapów. [Powtórzenie z 20 grudnia](PROJECT_REPORT.pl.md#3-potok-i-środowisko) potwierdziło stan potoku po wykonaniu. | PASS lokalny |
| 3.5-02 | Śledzenie eksperymentów | [MLflow](../src/experiments.py) zapisuje parametry, metryki, run ID i artefakty. [Publiczny zapis serii](../reports/lesson5_experiments.json). | PASS lokalny |
| 3.5-03 | Walidacja schematu i jakości | [Walidacja](../src/data/validation.py), [testy danych](../tests/test_data.py) oraz rzeczywista walidacja UCI w `functional_checks`. | PASS |
| 3.5-04 | Testy transformacji i progu jakości | [Cechy](../tests/test_features.py), [bramka UCI](../tests/test_uci_quality.py). JUnit wymaga wykonania testu AP i recall. | PASS |
| 3.5-05 | Wspólne cechy i zgodność predykcji | [Preprocessing](../src/features/build.py), [testy API](../tests/test_serving.py), [parytet](../reports/lesson8_serving.pl.md). | PASS |
| 3.5-06 | Co najmniej trzy kontrolowane eksperymenty | [Sześć wariantów](../reports/experiment_comparison.md) na wspólnych oknach. Dwie serie MLflow z 20 grudnia dały maksymalną różnicę metryk 0. | PASS lokalny |
| 3.5-07 | Przeznaczenie, wyniki i ograniczenia | [Karta walidacji](MODEL_CARD.md) i [karta końcowa](FINAL_MODEL_CARD.pl.md). Recall na final_test to 6,41% przy progu 0,5. | PASS dokumentacji |

## Ocena 4,0 — automatyczne budowanie i udostępnianie

[GitHub Actions 50948100430](https://github.com/balickanatalka/Bank-marketing-mlops/actions/runs/50948100430)
dla `a199f027` zakończył się **FAIL**. Poniżej podano stan poszczególnych zadań.

| ID | Wymaganie | Implementacja i dowód | Stan |
| --- | --- | --- | --- |
| 4.0-01 | CI na czystym runnerze | [Workflow](../.github/workflows/ci.yml), `functional_checks` na Ubuntu. Testy z dodatkiem RAG, walidacja, bramka UCI i [krótki trening](../scripts/ci_smoke.py). | PASS zadania |
| 4.0-02 | Usługa predykcji | [FastAPI](../src/serving.py) i [testy HTTP](PROJECT_REPORT.pl.md#5-testy). Odpowiedzi 200, 422 i 503. | PASS lokalny |
| 4.0-03 | Wersjonowany kontrakt i test | [OpenAPI v1](api/openapi-v1.json), [schematy](../src/serving_contract.py), [testy](../tests/test_serving.py). | PASS |
| 4.0-04 | Automatyczna budowa kontenera | [Dockerfile](../Dockerfile), [akcja budowy](../.github/actions/check-image/action.yml) i `functional_image`. | PASS budowy |
| 4.0-05 | Rejestr, metadane, aliasy, reguła promocji | [LocalRegistry](../src/registry.py), [raport rejestru](../reports/lesson7_registry.pl.md) i [powrót do championa v1](PROJECT_REPORT.pl.md#8-wdrożenie-i-wycofanie). | PASS lokalny |
| 4.0-06 | Skan, SBOM, kontrola sekretów w historii | [Wyniki kontroli](0101-acceptance.pl.md#github-actions-i-bezpieczeństwo). SBOM i pochodzenie sprawdzone, Gitleaks PASS. `security_dev`, `security_runtime` i `security_image` zakończone FAIL. | PARTIAL, bramki wydania FAIL |

Gitleaks sprawdza wzorce sekretów. Osobną kwestią pozostają dane osobowe,
w tym metadane autora w historii Git. Skan nie daje gwarancji poufności.
Kontrole nie potwierdzają również podpisu autora obrazu.

## Ocena 4,5 — wdrożenie obserwowalne

| ID | Wymaganie | Implementacja i dowód | Stan |
| --- | --- | --- | --- |
| 4.5-01 | Automatyczne dostarczenie do demo lub staging | [Skrypt](../scripts/demo_lesson10.py) po inicjacji przez operatora sprawdza artefakty, uruchamia Compose i testuje HTTP. [Wynik slotów](../reports/lesson10_stage2.pl.md). | PASS lokalnego demo, CI → GHCR → staging BLOCKED |
| 4.5-02 | Bezpieczna zmiana wersji | [BLUE/GREEN i SHADOW](LESSON10_STAGE3.pl.md). [Kwalifikacja](PROJECT_REPORT.pl.md#8-wdrożenie-i-wycofanie) obejmuje 200/200 par, ruch klienta w SHADOW pozostał na BLUE. | PASS lokalny |
| 4.5-03 | Automatyczny rollback lub przetestowane wycofanie | [Kontroler](../scripts/rollback_lesson10.py) i [przebieg](PROJECT_REPORT.pl.md#8-wdrożenie-i-wycofanie). Trzy HTTP 503, powrót do BLUE v1 w 2,609 s. Siedem bezpośrednich predykcji zamiast sześciu. | PASS funkcjonalny, FAIL proceduralny |
| 4.5-04 | Metryki systemu, danych i modelu | [Wyniki monitoringu](../reports/lesson11_monitoring.pl.md). HTTP i opóźnienie, udział cech z dryfem, AP i recall po etykietach. | PASS lokalny |
| 4.5-05 | Progi i raport | [Reguły](../configs/prometheus/rules.yaml), [raport okien](../scripts/report_monitoring.py). Alerty błędów i dryfu przeszły do stanu `firing`. | PASS lokalny |
| 4.5-06 | Symulacja dryfu i reakcja | [Dwa kolejne okna PSI/TV](../reports/LIFECYCLE_STATUS.pl.md) uruchomiły CT na osobnych kohortach. Końcowy wynik to `PROMOTED` i HTTP 200/v2. | PASS syntetyczny |
| 4.5-07 | Model zagrożeń i ryzyka | [Model zagrożeń](THREAT_MODEL.pl.md) oraz [rejestr ryzyk](RISK_REGISTER.pl.md) opisują zagrożenia i reakcje. | PASS dokumentacji, ryzyka otwarte |

**Granica 4.5-01.** Wykazano automatyzację wdrożenia do lokalnego środowiska
demonstracyjnego z wcześniej przygotowanych artefaktów. Jeżeli prowadzący
wymaga również automatycznego przekazania artefaktu prosto z CI, ocena tego
punktu pozostaje **PARTIAL**. Zadanie `publish` było pominięte, a sam
[kod stagingu](../scripts/ci_staging.py) nie dowodzi wykonania wdrożenia.

## Ocena 5,0 — zarządzany cykl życia

| ID | Wymaganie | Implementacja i dowód | Stan |
| --- | --- | --- | --- |
| 5.0-01 | Wybór championa i challengera | [Porównanie](../src/continuous_training.py) na nowym oknie i zbiorze odniesienia. [Wyniki](../reports/lesson12_lifecycle.pl.md) obejmują AP, recall, Dummy i 200 par SHADOW. | PASS lokalny |
| 5.0-02 | Kontrolowane ponowne trenowanie | [Wyzwalacz dryfu](../scripts/trigger_drift_ct.py) i [próba](../reports/LIFECYCLE_STATUS.pl.md). Weryfikacja etykiet i rozłączności danych, blokada ponownej obsługi zdarzenia. | PASS syntetyczny |
| 5.0-03 | Blokada promocji gorszego modelu | [Pięć scenariuszy](../reports/LIFECYCLE_STATUS.pl.md). Regresja daje `REJECT`, brak etykiet i błędna suma dają `BLOCKED`. `lifecycle_checks` zakończone PASS. | PASS bramek modelu |
| 5.0-04 | Od działającej wersji do źródeł | [Lineage](LINEAGE.md), [przegląd wdrożenia](PROJECT_REPORT.pl.md#6-pakowanie-i-udostępnienie) i [kontrola cyklu](../reports/coursework_20261214.pl.md). Wersja, receipt, run MLflow, kod, konfiguracja, lock i dane. | PASS lokalny |
| 5.0-05 | SLI/SLO i runbook | [Cele i pomiary](PROJECT_REPORT.pl.md#9-monitoring), [wynik z 15 grudnia](../reports/slo_20261215.json) i [runbook](RUNBOOK.pl.md). Dwa starsze obrazy osiągnęły cel. Niestabilna VM zablokowała pomiar bieżącej pary. | PASS historyczny, bieżące SLO BLOCKED |
| 5.0-06 | Wykrycie, diagnoza i odzyskanie | [Scenariusz incydentu](../reports/lesson11_monitoring.pl.md). HTTP 503, alert po 347,922 s, diagnoza błędnego receipt, przywrócenie właściwego pakietu, ready 200 i target UP. | PASS lokalny |
| 5.0-07 | Uzasadnione rozszerzenie | [Analiza jakości podgrup](../reports/lesson12_lifecycle.pl.md) sprawdza różnice ukryte przez średnią. Sześć grup, liczebności, bootstrap AP i przedziały Wilsona. | PASS analizy, bez deklaracji równości wyników |

## Pozostałe granice akceptacji

- [DEV20](0101-acceptance.pl.md#jakość-rag) uzyskał **92,86%**, p95 **3,282 s**,
  PASS rozwojowy. Niezależna kwalifikacja RAG pozostaje otwarta. Historyczny
  holdout ma **FAIL 83,33%** i ograniczoną niezależność po ujawnieniu dwóch pytań.
- [Niezależna reprodukcja przez człowieka](INDEPENDENT_REVIEW.md) pozostaje
  otwarta. Nie zastępuje jej automatyczne odtworzenie na tym samym sprzęcie.
- Zakresy 4.0-06, 4.5-01 i 5.0-05 wymagają rozróżnienia między dowodami
  demonstratora a kwalifikacją konkretnego wydania. Nie deklarujemy pełnej
  akceptacji poziomu 5,0 ani gotowości produkcyjnej.
