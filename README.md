# Bank Marketing MLOps & Microsoft RAG Assistant

Projekt rozwijający odtwarzalny proces uczenia maszynowego dla danych
UCI Bank Marketing. Jego celem jest oszacowanie prawdopodobieństwa założenia lokaty
przez klienta oraz analiza rankingu kontaktów na potrzeby kampanii marketingowej.

Obecna implementacja obejmuje przygotowanie środowiska i danych,
analizę eksploracyjną, dwa modele klasyfikacyjne oraz powtarzalny eksperyment
uruchamiany z wiersza poleceń. System ma charakter eksperymentalny.
Nie jest przeznaczony do podejmowania rzeczywistych decyzji finansowych.

Audyt PDF i wszystkich wymagań z czatu (2026-12-15):
[mapa 37 wymagań](docs/COMPLIANCE_MATRIX.pl.md),
[raport dowodów i braków](reports/compliance_audit_20261215.pl.md).
Nawigacja dokumentacji: [przegląd](docs/0000-overview.md);
[konkretne warunki pozostałe do zamknięcia](docs/0101-acceptance.pl.md).
Zamrożony model ma [jeden raport final_test](docs/FINAL_MODEL_CARD.pl.md).
Nie używamy tego wyniku do dalszego doboru ani promocji. Pieczęć zużycia danych
w `metadata/final_test_seals/` musi pozostać w repozytorium po świeżym klonie.
Pełna akceptacja poziomu 5,0 pozostaje otwarta.

**Aktualizacja dokumentacji: 2026-12-17.** Poniżej podano ostatnie zachowane
dowody; nie ponawiano skanów podatności Trivy/pip-audit, treningu ani ewaluacji RAG.

| Zakres | Data ostatniego skanu | Wynik bezpieczeństwa |
| --- | --- | --- |
| ML API — lokalny obraz po poprawce, bez podmiany działającego demo | 2026-12-16 | 47 → 45 HIGH, 0 CRITICAL; CVE-2026-150246 usunięta, cała bramka nadal FAIL |
| Aktywny Qdrant 1.20.0 — skan jego obrazu | 2026-12-17 | 93 HIGH, 0 CRITICAL; FAIL, usługa nie była aktualizowana |
| Izolowany kandydat Qdrant 1.20.4 | 2026-12-17 | 78 HIGH, 0 CRITICAL; FAIL mimo zgodności danych i klienta |
| Prometheus 3.13.6 | 2026-12-16 | 16 HIGH, 0 CRITICAL; FAIL, bez aktualizacji usługi |
| Pełny profil developerski | 2026-12-16 | 6 wpisów pip-audit w diskcache/orjson; FAIL, oddzielnie od runtime |

Ostatnia ograniczona próba RAG z 2026-12-16: **75% kompletności przy wymaganych
90% — FAIL**. Poprawne HTTP, cytowania i odmowy nie zastępują kompletności.
Historyczne wyniki wcześniejszych wariantów zachowano. Szczegóły, źródła dowodów
i brak niezależnej akceptacji: [bieżące warunki zamknięcia](docs/0101-acceptance.pl.md).

Lokalne dopracowanie RAG i monitoringu:
[demonstracja oraz odtworzenie przez drugą osobę](docs/LOCAL_REVIEW.pl.md).
Oryginalny demonstrator pozostaje na porcie 8032; kandydat jest odrębnym
procesem na 8034. Wyniki historyczne i nowe pomiary należy oceniać oddzielnie.

## Zakres projektu

| Zaimplementowane | Planowane w kolejnych etapach |
|---|---|
| Python, uv, plik blokady zależności i konfiguracja YAML | Dalsza automatyzacja jakości i utrzymania |
| Automatyczne pobieranie UCI, manifest i pełny kontrakt danych | Weryfikacja operacyjna w kolejnych etapach |
| Walidacja danych i podział chronologiczny | Zielony zdalny CI i zatwierdzona publikacja obrazu |
| Notebook EDA, DummyClassifier i LogisticRegression | Zielony przebieg automatycznego stagingu po skanach |
| Wspólny preprocessing, trening i ewaluacja przez CLI | Kalibracja SLI/SLO i automatyczne dostarczanie CT |
| Testy pytest, Ruff i lokalne hooki pre-commit | Niezależna reprodukcja i semantyczna recenzja RAG |
| Pipeline DVC: download, validate, prepare, train, evaluate; cache i parametry | Feature store tylko przy uzasadnionej potrzebie |
| MLflow lokalnie: SQLite, 6 eksperymentów, parametry, metryki i artefakty | Dalsze etapy udostępniania modeli |
| FastAPI: kontrakt v1, model z registry, health/ready, testy i lokalne demo HTTP | Produkcyjne zatwierdzenie modelu i usługi |
| Docker, workflow CI, SBOM, skany i przenośna paczka modelu | Usunięcie otwartych zgłoszeń bezpieczeństwa; GHCR po zielonych bramkach |
| Lokalny BLUE/GREEN, shadow, promocja i przetestowany rollback na poziomie API | Pełny przebieg wdrożenia i rollbacku na czystym runnerze |
| Monitoring czterech warstw, OpenTelemetry, Prometheus i raporty okien | Długookresowy pomiar SLO |
| Ocena replay/proxy AP i podgrup; syntetyczny CT, MLflow, bramki i rollback | Integracja wdrożeniowa po zielonych skanach |
| Obowiązkowa bramka CT w CI i staging opublikowanego digesta | Potwierdzenie nowej ścieżki na zdalnym runnerze |
| Microsoft RAG: osobny endpoint, lokalne modele, ewaluacja, cytowania i tracing | Zamknięcie wszystkich bramek i niezależnej akceptacji |

Microsoft RAG korzysta z dokumentacji i raportów MLOps; końcowa akceptacja jakości pozostaje otwarta.
Nie zastępuje klasycznego modelu ani wymagań związanych z jego cyklem życia.

Zajęcia 3: przygotowano metadane DVC i lokalny cache surowego CSV.
DagsHub i zdalny magazyn DVC nie są wymagane. Odtworzenie zapewnia oficjalne UCI
z weryfikacją SHA-256. Lokalne DVC sprawdzamy osobno; pipeline DVC jest etapem
kolejnych zajęć. Procedura lokalnej weryfikacji i odtworzenia z UCI:
[odtwarzalność](docs/REPRODUCIBILITY.md#zajęcia-3-historyczny-punkt-wyjścia).
Pipeline `dvc.yaml` i `dvc.lock` wdrożono na zajęciach 4. Bieżące rozbieżności
DVC są opisane w raportach; ich usunięcie nie jest częścią zajęć 7.

## Problem biznesowy i dane

Odbiorcą wyników jest analityk kampanii. Model rozwiązuje problem klasyfikacji
binarnej: `y=yes` oznacza założenie lokaty, a `y=no` brak jej założenia.
Prawdopodobieństwo klasy `yes` pozwala badać ranking kontaktów. Przewidywanie
odbywa się przed rozmową, na podstawie dopuszczonych informacji o kliencie
oraz poprzednich kampaniach.

Źródło: [UCI Bank Marketing](https://archive.ics.uci.edu/dataset/222/bank+marketing),
S. Moro, P. Rita, P. Cortez (2014), DOI: [10.24432/C5K306](https://doi.org/10.24432/C5K306).
Dane są udostępniane na licencji [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Atrybucję i opis przekształceń zawiera [DATA_LICENSE.md](DATA_LICENSE.md).

| Właściwość | Wartość |
|---|---|
| Wariant | `bank-additional-full.csv` |
| Rozmiar | 41 188 rekordów, 20 cech i etykieta `y` |
| Okres opisany przez UCI | Maj 2008 – listopad 2010 |
| Kolejność | Chronologiczna według dokumentacji źródła |
| Separator CSV | `;` |
| Klasy w pełnym zbiorze | `no`: 36 548; `yes`: 4 640 |

Program pobiera zagnieżdżone archiwum UCI i odczytuje wskazany CSV. Przed analizą
sprawdza rozmiar i przypiętą sumę SHA-256 z `metadata/data_manifest.json`.
Niezgodny plik zatrzymuje przetwarzanie; manifest nie aktualizuje się automatycznie.
Surowe dane pozostają poza Git. Szczegółowy opis: [karta danych](docs/DATA_CARD.md).

## Metodologia i preprocessing

### Dostępność informacji

Model korzysta z cech `age`, `job`, `marital`, `education`, `default`, `housing`,
`loan`, `pdays`, `previous` i `poutcome`. Przyjęto założenie, że informacje te są
znane przed rozmową. Publiczny zbiór nie zawiera historii zmian każdego pola.

Wykluczono:

- `duration` — długość bieżącej rozmowy jest znana dopiero po jej zakończeniu;
- `contact`, `month`, `day_of_week` i `campaign` — brak potwierdzonego obrazu danych
  sprzed bieżącego kontaktu;
- wskaźniki ekonomiczne — brak dat publikacji i informacji o późniejszych rewizjach;
- `y` — etykieta jest używana wyłącznie jako wynik uczenia.

Uzasadnienie decyzji i ograniczenia opisano w [LEAKAGE.md](docs/LEAKAGE.md).

### Podział danych

Dane są dzielone bez tasowania, z zachowaniem kolejności wierszy:

| Część | Udział nominalny | Rekordy | Zastosowanie |
|---|---:|---:|---|
| Train | 60% | 24 712 | Dopasowanie transformacji i modeli |
| Validation | 15% | 6 178 | Porównanie modeli i bieżąca ewaluacja |
| Final test | 10% | 4 118 | Odizolowana końcowa ocena po wyborze rozwiązania |
| Replay | 15% | 6 180 | Przyszła symulacja monitoringu i retrainingu |

Różnice względem dokładnych proporcji wynikają z zaokrąglania liczby wierszy.
Obecne funkcje treningu i ewaluacji nie odczytują final test ani replay.
Pełny zbiór służy do kontroli struktury i podstawowego opisu danych; jego końcowa
część nie służy do strojenia ani obliczania przedstawionych metryk modeli.

### Wspólny potok cech

`Pipeline` łączy transformacje z klasyfikatorem:

1. `pdays=999` jest zamieniane na wskaźnik braku poprzedniego kontaktu oraz wartość
   zastępczą 0; nie jest interpretowane jako 999 dni.
2. Cechy liczbowe są skalowane przez `StandardScaler`.
3. Kategorie są kodowane przez `OneHotEncoder(handle_unknown="ignore")`.
   Wartości `unknown` i `nonexistent` pozostają jawnymi kategoriami.
4. Transformacje i model są dopasowywane wyłącznie na train.

Cały potok jest zapisywany razem z modelem, aby ponowne użycie nie wymagało
ręcznego odtwarzania preprocessingu.

Fabryka znajduje się w `src/features/build.py`. Test porównuje przetwarzanie
wsadowe z pojedynczym rekordem odtworzonym z obiektu JSON oraz predykcje po
serializacji oraz predykcję API. Kontrakt odrzuca rzeczywiste null;
`unknown` jest jawną kategorią, a `nonexistent` opisuje wynik poprzedniej kampanii.
Nie stosujemy imputacji tych etykiet ani feature store — [ADR](docs/ADR/0001-feature-store.md).

## Pipeline DVC — zajęcia 4

```powershell
uv run --locked dvc repro
uv run --locked dvc repro
uv run --locked python -m scripts.verify_lesson4
```

`dvc.yaml` używa `configs/lesson4.yaml`, zapisuje nowe wyniki w `data/lesson4/`
i `artifacts/lesson4/`, a model ocenia wyłącznie na validation. Drugi niezmieniony
przebieg pomija etapy. Parametr seed zmieniaj w YAML; DVC odrzuca `PROJEKT_SEED`,
aby zmienne środowiska nie omijały śledzenia parametrów.
Weryfikator pracuje w nowym katalogu tymczasowym, pobiera CSV z UCI bez kopiowania
oryginalnych danych/cache i zapisuje unikalny raport `reports/evidence/lesson4-dvc-*.json`.
Nie uruchamia treningu w głównym workspace. Szczegóły i ograniczenia:
[odtwarzalność](docs/REPRODUCIBILITY.md).

## Local MLflow experiments

Six controlled candidates now use the shared preprocessing: Dummy, Logistic Regression,
balanced Logistic Regression, balanced Random Forest, balanced HistGradientBoosting and
CPU XGBoost. The predefined validation AP/recall rule selects ordinary Logistic Regression.
Its low recall at threshold 0.5 remains a material limitation; this is not a production model.

```powershell
uv run --locked python -m scripts.verify_lesson5
```

This creates two fresh local batches and checks reproducibility. SQLite, fitted models
and full plots remain ignored under `artifacts/lesson5/`. There is no remote tracking
or model promotion. The aggregate [comparison](reports/experiment_comparison.md),
[protocol](docs/EXPERIMENT_PROTOCOL.md), [model card](docs/MODEL_CARD.md) and executed
`notebooks/02_model_experiments.ipynb` describe actual validation results.
See [reproduction instructions](docs/REPRODUCIBILITY.md) for export and local MLflow UI.
The validation protocol reserved final test for a separately frozen final report.
That one-time report is now recorded in [the final model card](docs/FINAL_MODEL_CARD.pl.md);
its consumption seal must be preserved. Replay remains monitoring-only.
The API and local Microsoft RAG are implemented; their current evidence is listed below.

## Zajęcia 7: lokalny Model Registry

Pakowanie istniejącego Pipeline, wersje MLflow, alias challenger, jawna kontrola
promocji champion i rollback są dostępne lokalnie. Rejestracja nie promuje modelu.
[Instrukcja i lineage](docs/MODEL_REGISTRY.pl.md),
[raport wykonania](reports/lesson7_registry.pl.md) i
`notebooks/03_model_registry.ipynb` opisują zakres.
Modele i bazy pozostają poza Git; główny rejestr nie ma championa.
Promocję i rollback sprawdzamy wyłącznie w izolowanych testach/demo.

```powershell
uv run --locked python -m scripts.verify_lesson7 --rebuild --execute-notebook
```

Komenda odtwarza jeden nowy batch, jawnie przekazuje go do nowego rejestru
i wykonuje kopię notebooka z aktualnym dowodem. Wynik `EVIDENCE=...` pozwala
otworzyć ten sam rejestr ręcznie; nie wymaga historycznych ID ani baz.
[Procedura odtworzenia wersji roboczej](docs/MODEL_REGISTRY.pl.md#izolowana-próba-wersji-roboczej).

## Modele i rzeczywiste wyniki

Punktem odniesienia jest `DummyClassifier(strategy="most_frequent")`, który zawsze
przewiduje klasę większościową. Pierwszym uczonym klasyfikatorem jest
`LogisticRegression(max_iter=1000)` z domyślnym progiem decyzji 0,5.

Główną metryką jest **Average Precision (AP)**, obliczana z prawdopodobieństw przez
`average_precision_score`. Nie jest to trapezowe pole pod krzywą precision–recall.
Accuracy, macro F1, precision, recall, ROC-AUC, Brier score i lift@10% uzupełniają ocenę.

Wyniki dotyczą tej samej walidacji: **5 384 rekordy `no` i 794 rekordy `yes`**.

| Metryka | DummyClassifier | LogisticRegression |
|---|---:|---:|
| Average Precision ↑ | 0,128521 | 0,185046 |
| Accuracy ↑ | 0,871479 | 0,870670 |
| Macro F1 ↑ | 0,465663 | 0,474000 |
| Precision klasy `yes` ↑ | 0,000000 | 0,368421 |
| Recall klasy `yes` ↑ | 0,000000 | 0,008816 |
| ROC-AUC ↑ | 0,500000 | 0,572138 |
| Brier score ↓ | 0,128521 | 0,118275 |
| Lift@10% ↑ | Nie oceniano: stały wynik | 1,841175 |

Regresja logistyczna poprawia ranking względem baseline, ale przy progu 0,5
wykrywa tylko **7 z 794** pozytywnych przypadków. Accuracy jest nieco niższe niż
w baseline. Wyniki nie uzasadniają uznania modelu za gotowy do zastosowania operacyjnego.
Nie wykonywano strojenia progu ani oceny modelu na końcowym zbiorze testowym.

Dodatkowe ograniczenia to historyczny charakter danych, zmienność rozkładów,
12 identycznych wierszy oraz brak identyfikatorów klientów. Między częściami
nie znaleziono identycznych pełnych wierszy, ale nie potwierdza to niezależności
osób. Nie przeprowadzono jeszcze pełnej analizy podgrup ani oceny bezstronności.

## Uruchomienie po sklonowaniu

Wymagane są Git, [uv](https://docs.astral.sh/uv/getting-started/installation/)
oraz dostęp do internetu do instalacji zależności i pierwszego pobrania danych.
Projekt przypina Python **3.12.16**; uv może pobrać brakujący interpreter.
W bieżącym etapie używaj uv **0.13.9**, tak jak w CI i Dockerfile.
Bieżący eksperyment nie wymaga GPU, konta Azure ani płatnej infrastruktury.
Zapotrzebowanie na zasoby nie zostało zmierzone na innych komputerach.

Poniższe polecenia dla PowerShell należy wykonać na wersji repozytorium zawierającej
pliki opisane w tej dokumentacji. Nieopublikowane zmiany lokalne nie są dostępne
w zdalnym klonie.

```powershell
git clone https://github.com/balickanatalka/Bank-marketing-mlops.git
cd Bank-marketing-mlops
uv sync --locked
uv run --locked python --version
uv run --locked python -m src.cli all
uv run --locked pytest -q
```

`uv sync --locked` odtwarza zależności bez zmiany `uv.lock`. Plik `pyproject.toml`
określa zależności bezpośrednie i ich zakresy, natomiast lock zapisuje konkretne
wersje zależności bezpośrednich i przechodnich. Po przygotowaniu środowiska i danych
sam trening nie wymaga sieci.

### Poszczególne etapy i konfiguracja

Polecenia wykonuje się z katalogu głównego repozytorium:

```powershell
uv run --locked python -m src.cli prepare
uv run --locked python -m src.cli train
uv run --locked python -m src.cli evaluate
uv run --locked python -m src.cli all --config configs/config.yaml
```

| Polecenie | Działanie |
|---|---|
| `prepare` | Pobranie brakujących danych, kontrola integralności, walidacja i zapis części |
| `train` | Kontrola przygotowanych danych, trening i zapis obu potoków |
| `evaluate` | Kontrola artefaktów oraz metryki i wykresy dla validation |
| `all` | Wykonanie trzech etapów we właściwej kolejności |

`configs/config.yaml` definiuje seed, cechy, podział, parametr modelu i ścieżki.
Zmiana konfiguracji wymaga ponownego wykonania etapów zależnych; `all` wykonuje je kolejno.
Ścieżki danych i artefaktów są względne wobec katalogu projektu.

Seed można nadpisać na czas procesu:

```powershell
$env:PROJEKT_SEED = '123'
uv run --locked python -m src.cli all
Remove-Item Env:PROJEKT_SEED
```

Zmiana seed nie tasuje podziału chronologicznego. Domyślny solver `lbfgs` nie korzysta
z tego parametru w sposób zmieniający ten eksperyment; zgodność wyników nie świadczy
o niedziałającym nadpisaniu konfiguracji.

## Struktura repozytorium

```text
configs/config.yaml                   Parametry eksperymentu
src/config.py                         Odczyt i kontrola konfiguracji
src/data/download.py                  Pobieranie i kontrola SHA-256
src/data/validation.py                Podstawowy kontrakt danych
src/pipeline.py                       Podział, preprocessing, trening i ewaluacja
src/cli.py                            Interfejs wiersza poleceń
notebooks/01_bank_marketing_eda.ipynb   Analiza eksploracyjna ze wspólnym kodem
metadata/data_manifest.json           Metadane i przypięta suma CSV
tests/                                Testy konfiguracji, danych i potoku
scripts/                              Kontrole jakości i odtwarzalności
docs/                                 Architektura, metodologia i odtwarzalność
reports/evidence/                     Niewielkie raporty i dowody kontroli
data/                                 Lokalne dane surowe i przygotowane; poza Git
artifacts/                            Lokalne modele, wykresy i kopie testowe; poza Git
pyproject.toml, uv.lock                Zależności projektu
.python-version                       Wersja interpretera
.pre-commit-config.yaml               Lokalne hooki jakości
```

## Artefakty i notebook

Po wykonaniu `all` powstają:

- `artifacts/models/dummy.joblib` i `model.joblib` — preprocessing wraz z klasyfikatorem;
- `artifacts/models/training_metadata.json` — konfiguracja, wersje, hashe danych,
  kodu i modeli, Git HEAD oraz informacja o niezatwierdzonych zmianach;
- `artifacts/reports/metrics.json` — metryki walidacyjne;
- `artifacts/reports/data_validation.json`, wykres klas i macierze pomyłek;
- `data/processed/` — rozdzielone części oraz metadane ich integralności.

Deserializacja artefaktów joblib wymaga zaufanego źródła. Kontrola hasha wykrywa
zmianę względem metadanych, lecz nie zastępuje uwierzytelnienia źródła artefaktu.

Notebook korzysta z tych samych funkcji co CLI. W VS Code należy wybrać interpreter
`.venv/Scripts/python.exe` oraz kernel tego środowiska; obsługa notebooków wymaga
rozszerzenia Jupyter. Przed publikacją notebooka należy osobno sprawdzić zapisane
wyniki wykonania, osadzone podglądy danych i metadane środowiska.

## Testy i jakość kodu

```powershell
uv run --locked pytest -q
uv run --locked ruff check src tests scripts notebooks
uv run --locked ruff format --check src tests scripts notebooks
uv run --locked python scripts/verify_checks.py
```

Testy obejmują konfigurację i niedozwolone cechy, uszkodzony CSV, błędny schemat,
podział chronologiczny, dopasowanie preprocessingu tylko na train, nowe kategorie,
zapis i odczyt modelu, integralność artefaktów oraz izolację final test i replay.
Skrypt `verify_checks.py` zapisuje kody wyjścia i logi w `reports/evidence/checks.json`.

Opcjonalna instalacja lokalnych hooków:

```powershell
uv run --locked pre-commit install
uv run --locked pre-commit run --all-files
```

Hooki używają Ruff z wersji zapisanej w `uv.lock`. `--all-files` obejmuje pliki znane Git;
przed ich dodaniem skrypt `verify_checks.py` sprawdza pliki jawnie przez `--files`.
Instalacja hooka zmienia wyłącznie lokalne `.git/hooks`.

## Strategia testów — zajęcia 6

Testy obejmują preprocessing, walidację danych, zgodność train/serve, kontrakt
predykcji i bramkę Average Precision z kontrolą negatywną Dummy. Dwa testy
Hypothesis sprawdzają prawdopodobieństwa i kształty dla generowanych partii.
Testy syntetyczne działają bez UCI. Bramkę jakości na rzeczywistej walidacji
uruchom z plikiem CSV zweryfikowanym przez manifest, zgodnie ze strategią testów.

- [Strategia testów i odwzorowanie wymagań](docs/TEST_STRATEGY.md)
- [Raport wyników zajęć 6](reports/lesson6_test_results.md)

## Sprawdzenie odtwarzalności

Kontrola odtwarzalności wymaga wcześniejszego poprawnego wykonania `all`:

```powershell
uv run --locked python scripts/verify_reproduction.py
```

Skrypt tworzy lokalny klon istniejącej historii w nowym katalogu pod `artifacts/`
i nakłada bieżące pliki kodu, konfiguracji, testów i środowiska. Nie przenosi
lokalnej `.venv` ani CSV. Następnie odtwarza środowisko, pobiera dane, wykonuje
trening, ewaluację i testy oraz porównuje metryki przy ponowieniu i zmianie seed.
Nie usuwa katalogów; kolejne uruchomienia zajmują dodatkowe miejsce na dysku.

To kontrola na tym samym komputerze. Nie zastępuje testu zdalnego klonu opublikowanej
wersji ani przeglądu przez drugą osobę. Aktualne dowody i pozostałe braki:

- [wyniki eksperymentu bazowego](reports/experiments/baseline.md);
- [architektura](docs/ARCHITECTURE.md);
- [odtwarzalność](docs/REPRODUCIBILITY.md);
- [formularz niezależnej weryfikacji](docs/INDEPENDENT_REVIEW.md);
- [komponenty zewnętrzne](docs/THIRD_PARTY_NOTICES.md).

## Licencje

Licencja zbioru danych jest opisana w [DATA_LICENSE.md](DATA_LICENSE.md).
Informacje o zależnościach znajdują się w [THIRD_PARTY_NOTICES.md](docs/THIRD_PARTY_NOTICES.md).
Własny kod projektu nie jest udostępniony na licencji open source. Dane UCI i komponenty zewnętrzne podlegają odrębnym licencjom opisanym w dokumentacji.

## Zakres bieżącego etapu

Projekt realizowany indywidualnie, docelowo na ocenę **5,0**. Po zajęciach 9
API i lokalny kontener działają, a workflow CI jest przygotowany. Bramki skanów
wykrywają otwarte podatności i blokują publikację. Zdalne CI, wdrożenie,
monitoring i CT nie mają jeszcze kompletu dowodów.
[Raport zajęć 7](reports/lesson7_registry.pl.md) opisuje publiczny zakres i dowody.
Odtworzenie korzysta wyłącznie z plików repozytorium oraz publicznego źródła danych;
nie wymaga lokalnej dokumentacji organizacyjnej.

## Zajęcia 8 — lokalne API demonstracyjne

Kontrakt: `POST /v1/predict`, `GET /health/live`, `GET /health/ready`; OpenAPI w `/docs`.
Model z zajęć 7 wraz z preprocessingiem jest ładowany raz, bez zmiany registry.
Challenger pozostaje modelem demonstracyjnym; recall wynosi 7/794 przy progu 0,5.

```powershell
uv sync --locked
uv run --locked python -m scripts.prepare_lesson8
```

Przygotowanie tworzy nowy izolowany klon, środowisko i rejestr z publicznego UCI,
potem wykonuje demo HTTP i testy API. Nie wymaga modeli ani prywatnych dokumentów
z poprzedniego komputera. Instrukcja startu i wyboru wersji:
[udostępnianie modelu](docs/MODEL_SERVING.pl.md).
Kontrakt i JSON: [API v1](docs/API_CONTRACT.md).
Notebook: [04_model_serving.ipynb](notebooks/04_model_serving.ipynb).
Wyniki i ograniczenia: [raport zajęć 8](reports/lesson8_serving.pl.md).

## Zajęcia 9 — kontener i CI

Środowisko bieżącego etapu: Python **3.12.16**, uv **0.13.9**, zależności z `uv.lock`.
Instrukcje budowania, eksportu modelu, Compose, skanów i publikacji:
[CI i łańcuch dostaw](docs/CI_SUPPLY_CHAIN.pl.md).
Historyczny stan wymagań i ograniczenia z 2026-11-19:
[raport techniczny zajęć 9](reports/lesson9_technical_public.pl.md).
Wznowienie z 2026-11-29, potwierdzony przebieg GitHub Actions i poprawka obrazu:
[aktualny raport zajęć 9](reports/lesson9_resume_20261129.pl.md).
Nie uznajemy lokalnego builda za dowód udanego GitHub Actions.

Opis bramek, odtwarzania środowiska i ograniczeń bezpieczeństwa:
[dokumentacja techniczna CI](docs/CI_SUPPLY_CHAIN.pl.md).

Lokalnie wdrożono wariant 1: osobne joby funkcjonalne i audyty bezpieczeństwa,
z zachowaniem ścisłej blokady publikacji. Czerwony security nie blokuje już
testowania kandydata, ale blokuje publikację i pełny sukces workflow.
Historyczna allowlista pozostaje w raporcie technicznym z 2026-11-19.
Aktualny zakres czterech plików opisuje [raport wznowienia z 2026-11-29](reports/lesson9_resume_20261129.pl.md).
GitHub Actions nie został jeszcze uruchomiony dla tych lokalnych zmian.

## Zajęcia 10 — etap 1: modele syntetyczne

Przygotowanie dwóch wersji blue/green w nowych workspace i rejestrach SQLite:

```powershell
uv run --locked python -B -m scripts.prepare_lesson10
```

Polecenie korzysta wyłącznie z syntetycznego fixture, zachowuje historyczne
zasoby i nie uruchamia usług ani promocji. Instrukcja odtworzenia, zewnętrzna
kotwica SHA-256 i ograniczenia: [etap 1 zajęć 10](docs/LESSON10_STAGE1.pl.md).
Znane podatności nadal blokują publikację obrazu Docker.

## Zajęcia 10 — kolejne etapy i stan prac

Lokalny demonstrator obejmuje [dwa sloty](docs/LESSON10_STAGE2.pl.md),
[shadow](docs/LESSON10_STAGE3.pl.md),
[kontrolowaną promocję](docs/LESSON10_STAGE4.pl.md) oraz
[monitor awarii i automatyczny rollback](docs/LESSON10_STAGE5.pl.md).
Rollback ma test integracyjny z rzeczywistymi modelami i API w ASGI;
nie jest to nowy dowód wdrożenia Docker ani zielonego zdalnego CI.
Zagrożenia, ryzyka i reakcję opisują
[model zagrożeń](docs/THREAT_MODEL.pl.md),
[rejestr ryzyk](docs/RISK_REGISTER.pl.md) i [runbook](docs/RUNBOOK.pl.md).

Wyniki i mapa pozostałych wymagań:
[raport etapu 5](reports/lesson10_stage5.pl.md).
Monitoring i kontrolowany retraining opisano poniżej. Pomiar SLO konkretnego
obrazu opisuje raport gotowości. Dodano automatyczne dostarczanie do nietrwałego
demo po publikacji zatwierdzonego digesta; jego zdalny przebieg wymaga jeszcze potwierdzenia.
poziom 4,5/5,0 nie jest jeszcze ukończony.

## Zajęcia 11 — monitoring

API udostępnia `/metrics` i bezpieczne ślady OpenTelemetry. Raporty obejmują
system, dane, jakość po otrzymaniu etykiet i wynik rankingu top 10%.
Prometheus ma histogram p95/p99 i alerty błędów, niedostępności oraz dryfu
w dwóch kolejnych oknach. Bez etykiet jakość pozostaje niedostępna.

[Instrukcja, progi i odtworzenie](docs/MONITORING.pl.md),
[wyniki i ograniczenia](reports/lesson11_monitoring.pl.md).
Ocenę dryfu/proxy quality i CT opisano poniżej. Rzeczywisty pomiar SLO 99%/30 min
oraz wyniki rozszerzenia Microsoft RAG opisuje raport gotowości.

## Zajęcia 12 — dryf i kontrolowany cykl życia

Dodano ocenę zamrożonego replay bez treningu/wyboru modelu, porównanie
oszacowanego AP z etykietami oraz podgrupy wieku/wykształcenia z niepewnością.
Średni błąd proxy AP wyniósł około 0,199 — nie jest ono bramką promocji.

Osobny, odtwarzalny demonstrator CT reaguje na nowe dane syntetyczne,
sprawdza role/hash/etykiety/chronologię, trenuje challengera i porównuje obie
wersje na tym samym oknie. MLflow, skops, shadow 200 par, smoke API,
blokady regresji i wycofanie aktywacji są objęte testami. Istniejące dane,
holdouty i rejestry nie są nadpisywane.

[Instrukcja i bramki](docs/LESSON12.pl.md),
[wyniki i ograniczenia](reports/lesson12_lifecycle.pl.md).
Jest to lokalny staging przez rzeczywiste aplikacje ASGI; nie wykonano
publikacji ani wdrożenia nowego obrazu do działającego demo Docker.

Od 2026-12-14 `lifecycle_checks` wymaga w CI świeżej kwalifikacji i pięciu
scenariuszy CT, zanim publikacja obrazu będzie dozwolona. Zwykły `git push`
publikuje kod i uruchamia CI, w tym budowy testowe i syntetyczne scenariusze CT;
nie publikuje obrazu Docker ani nie wykonuje dostarczenia przez job `publish`.
Publikacja obrazu wymaga osobnego ręcznego `workflow_dispatch` z `publish=true`,
gałęzi `main` oraz sukcesu wszystkich siedmiu bramek. Dopiero ten job, po
wysłaniu sprawdzonego obrazu do GHCR, uruchamia nietrwałe demo API na runnerze
z tym samym digestem i nowym modelem syntetycznym. Nie jest to podmiana aktywnych
usług. Staging Git, każdy commit, push kodu, uruchomienie Actions i publikacja
obrazu wymagają odpowiednich osobnych zgód; opis workflow nie jest taką zgodą.
Lokalne testy, odtworzone decyzje oraz pozostałe warunki opisuje
[raport kontynuacji](reports/coursework_20261214.pl.md).

## Rozszerzenie RAG i przegląd gotowości

Osobny asystent dokumentacji korzysta z Microsoft Agent Framework, lokalnych
Ollama i Qdrant. Źródła mają jawną listę, hashe i kontrolę dostępu w retrieverze;
odpowiedź zawiera sprawdzone cytaty. Instrukcja i ograniczenia:
[karta RAG](docs/RAG_MODEL_CARD.pl.md).

Przejście do zajęć 13 wymaga zamknięcia bramek bezpieczeństwa, odtworzenia,
SLO i jakości RAG. [Raport projektu](docs/PROJECT_REPORT.pl.md) rozróżnia
zaimplementowane funkcje, rzeczywiste pomiary oraz pozostałe braki.
