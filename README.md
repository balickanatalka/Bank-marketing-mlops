# Bank Marketing MLOps · FastAPI i asystent RAG

System szereguje kontakty kampanii bankowej według prawdopodobieństwa otwarcia
lokaty **przed rozmową**. Analityk może porównać jakość rankingu z prostym
modelem bazowym oraz prześledzić drogę od danych do wersji obsługującej żądanie.
Osobna usługa RAG odpowiada na pytania o dokumentację i wskazuje źródła.

**Stan na 22 grudnia 2026 r.** Potwierdzono działanie lokalnego demonstratora.
Trzy bramki bezpieczeństwa mają wynik **FAIL**. Wydanie pozostaje zablokowane.
Brak potwierdzenia gotowości produkcyjnej.

[Wyniki i ograniczenia](docs/PROJECT_REPORT.pl.md) ·
[Mapa 37 wymagań](docs/COMPLIANCE_MATRIX.pl.md) ·
[Warunki akceptacji](docs/0101-acceptance.pl.md) ·
[Runbook](docs/RUNBOOK.pl.md)

## Jak uruchomić projekt po pobraniu z GitHuba

1. **[QUICKSTART — pierwsza predykcja i MLflow](docs/QUICKSTART.pl.md)** prowadzi od pobrania kodu przez trening na danych UCI do FastAPI i porównania sześciu modeli. Wystarczy CPU.
2. **[FULL_SETUP — instalacja i moduły dodatkowe](docs/FULL_SETUP.pl.md)** opisuje też DVC, testy, indeks RAG, monitoring, BLUE/GREEN, SHADOW i zatrzymanie usług.

Wybierz jedną ścieżkę startową. Jeśli korzystasz z instrukcji powyżej, pomiń
ponowne klonowanie i trening z sekcji „Odtworzenie po świeżym klonie”.
Oznaczenia statusu odnoszą się do bloków w obu instrukcjach. Wyniki `TESTED`
dotyczą Windows 11 i wskazanego w nich commitu z próby 27.12.2026.
Linux i późniejsze rewizje mają status `NOT TESTED`. Start kontenerów
i sieciowy SHADOW pozostają `BLOCKED`. Trzy bramki Security mają wynik `FAIL`.

## Co pokazały pomiary

| Obszar | Wynik | Jak go interpretować |
| --- | --- | --- |
| [Model UCI](docs/FINAL_MODEL_CARD.pl.md) | Average Precision **0,108787** wobec **0,068237** dla Dummy | Ranking poprawił się, ale przy progu 0,5 recall wynosi tylko **6,41%**. Wynik końcowy służy wyłącznie do raportowania. |
| [GitHub Actions](https://github.com/balickanatalka/Bank-marketing-mlops/actions/runs/50948100430) | 3 zadania funkcjonalne i Gitleaks PASS, 3 bramki Security FAIL, publikacja SKIPPED | Cały przebieg **FAIL**. Brak dostawy tego obrazu przez GHCR na staging. |
| [BLUE/GREEN i SHADOW](docs/PROJECT_REPORT.pl.md#8-wdrożenie-i-wycofanie) | GREEN zakwalifikowany na 200/200 parach. Automatyczny powrót do BLUE w **2,609 s** po trzech HTTP 503 | Lokalna próba na danych syntetycznych. Funkcjonalnie PASS, proceduralnie **FAIL**. Wykonano 7 bezpośrednich predykcji zamiast 6. |
| [SLO](docs/PROJECT_REPORT.pl.md#9-monitoring) | Dwa historyczne PASS. Dla aktualnego obrazu i modelu **BLOCKED** | Niestabilne środowisko uniemożliwiło wiarygodny pomiar. |
| [RAG DEV20](docs/0101-acceptance.pl.md#jakość-rag) | **92,86%** kompletności, p95 **3,282 s**, PASS rozwojowy | Wariant z zapisanymi wynikami wyszukiwania. Niezależna kwalifikacja pozostaje otwarta. |

## Architektura i granice odpowiedzialności

| Etap | Co robi system | Gdzie sprawdzić |
| --- | --- | --- |
| Dane → cechy | Pobiera publiczny CSV, sprawdza SHA-256 i schemat, dzieli dane chronologicznie. DVC śledzi pięć etapów i ich zależności. | [Manifest](metadata/data_manifest.json), [DVC](dvc.yaml), [cechy](src/features/build.py) |
| Eksperyment → pakiet | MLflow zapisuje parametry, metryki i artefakty sześciu wariantów. Lokalny rejestr sprawdza pakiet, przypisuje wersje i kontroluje aliasy. | [Protokół](docs/EXPERIMENT_PROTOCOL.md), [rejestr](docs/MODEL_REGISTRY.pl.md), [lineage](docs/LINEAGE.md) |
| Pakiet → predykcja | FastAPI ładuje zweryfikowany Pipeline z transformacjami. Kontrakt v1 rozdziela żywotność, gotowość i predykcję. | [OpenAPI](docs/api/openapi-v1.json), [testy HTTP](tests/test_serving.py) |
| CI/CD → demo | GitHub Actions sprawdza kod, jakość UCI, obraz OCI, SBOM, pochodzenie i cykl życia. Lokalny router wysyła kopię ruchu do GREEN, a klient w trybie SHADOW otrzymuje odpowiedź BLUE. | [Workflow](.github/workflows/ci.yml), [SHADOW](docs/LESSON10_STAGE3.pl.md), [rollback](docs/LESSON10_STAGE5.pl.md) |
| Obserwacja → decyzja | Prometheus i OpenTelemetry dostarczają metryki i ślady. Potwierdzony dryf może wyzwolić kontrolowany trening na nowych, oznaczonych kohortach syntetycznych. | [Monitoring](docs/MONITORING.pl.md), [cykl życia](docs/LESSON12.pl.md) |
| Dokumentacja → odpowiedź | Microsoft Agent Framework, Qdrant i Ollama obsługują wyszukiwanie, cytowania i odmowy. RAG nie zmienia rejestru ani routingu ML. | [Karta RAG](docs/RAG_MODEL_CARD.pl.md), [konfiguracja kandydata](configs/rag_context_candidate.yaml) |

## Odtworzenie po świeżym klonie

Polecenia dla PowerShell wykonuj w nowym katalogu roboczym, bez sekretów
i prywatnych danych. Potrzebujesz Git, [uv](https://docs.astral.sh/uv/getting-started/installation/)
**0.13.9** jak w CI, [Pythona 3.12.16](.python-version) i dostępu do sieci
przy instalacji i pierwszym pobraniu UCI. Podstawowy potok działa na CPU,
bez płatnej infrastruktury, kontenerów i prywatnego magazynu DVC.

```powershell
git clone https://github.com/balickanatalka/Bank-marketing-mlops.git
Set-Location -LiteralPath .\Bank-marketing-mlops
uv sync --locked --extra rag
uv run --locked python -m src.cli all
```

[CLI](src/cli.py) wykonuje `prepare → train → evaluate`. Weryfikuje dane,
uczy Dummy i regresję logistyczną, po czym ocenia je na walidacji.
Wyniki znajdziesz w `artifacts/reports/metrics.json`, modele w `artifacts/models/`.
Konfigurację i ziarno 42 zawiera [config.yaml](configs/config.yaml).
Do samego potoku ML wystarczy `uv sync --locked`.

Dwie dodatkowe ścieżki można odtworzyć osobno w świeżej kopii.
[Instrukcja DVC i MLflow](docs/REPRODUCIBILITY.md) opisuje rolę lokalnego
cache i sposób odczytu zapisanych eksperymentów.

| Cel | Polecenie z katalogu repozytorium | Wynik |
| --- | --- | --- |
| DVC | `uv run --locked dvc repro` | `download → validate → prepare → train → evaluate`, metryki w `artifacts/lesson4/reports/metrics.json`. Zmiany zależności mogą zaktualizować `dvc.lock`. |
| MLflow | `uv run --locked python -m src.experiments` | Nowa seria sześciu eksperymentów z lokalną bazą SQLite w `artifacts/lesson5/`. [Zapisane porównanie](reports/experiment_comparison.md) pozwala obejrzeć wynik bez treningu. |

### Testy i bramka jakości na rzeczywistych danych

Zestaw testów importuje SDK z grupy [`rag`](pyproject.toml). Zachowaj
`--extra rag` również przy `uv run` z pytest. Testy jednostkowe RAG korzystają
z atrap. Nie wymagają pobrania wag ani uruchomienia Ollama i Qdrant.

```powershell
uv run --locked --extra rag pytest -q
```

Bez `BANK_MARKETING_QUALITY_CSV` test jakości UCI zostanie pominięty.
Aby wykonać go razem z pozostałymi testami, **zamiast powyższej komendy**
użyj poniższych kroków z zadania `functional_checks`. Katalogi `artifacts/ci/uci`
i `artifacts/ci/smoke` muszą być nowe. Skrypty tworzą je samodzielnie.
Zatrzymaj się przy pierwszym kodzie wyjścia różnym od zera.

```powershell
uv run --locked python -m scripts.verify_ci_policy
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked python -m scripts.ci_uci prepare --directory artifacts/ci/uci
$env:BANK_MARKETING_QUALITY_CSV = (Resolve-Path -LiteralPath 'artifacts/ci/uci/bank-additional-full.csv').Path
uv run --locked --extra rag pytest -q --junitxml=artifacts/ci/tests.xml
uv run --locked python -m scripts.ci_uci verify-tests --junit artifacts/ci/tests.xml
uv run --locked python -m scripts.ci_smoke --output artifacts/ci/smoke
```

[Walidator JUnit](scripts/ci_uci.py) wymaga dokładnie jednego udanego
[testu UCI](tests/test_uci_quality.py). Sprawdza on AP powyżej Dummy
i recall co najmniej 7/794. Ostatni krok wykonuje krótki trening syntetyczny.
Integracje wymagające Docker mają osobne warunki uruchomienia. Wynik SKIP
nie potwierdza ich działania.

### FastAPI i RAG

Świeży klon celowo nie zawiera gotowego rejestru. W osobnej kopii demonstracyjnej
`uv run --locked python -m scripts.prepare_lesson8` przygotowuje model z UCI
w nowym lokalnym rejestrze i wykonuje kontrolę HTTP. Po sukcesie użyj zwróconej
ścieżki `evidence` i [instrukcji uruchomienia API](docs/MODEL_SERVING.pl.md#uruchomienie-istniejącego-modelu).
Serwer demonstracyjny nasłuchuje na `127.0.0.1:8000`. Sprawdź `GET /ready`
przed `POST /api/v1/predict`. Samo `GET /health` nie potwierdza załadowania modelu.

RAG ma osobny endpoint `POST /api/v1/ask`. Do demonstracji z rzeczywistymi
modelami potrzeba też lokalnego indeksu Qdrant i modeli Ollama `bge-m3:567m`
oraz `qwen3:4b`. [Konfiguracja domyślna](configs/rag.yaml) używa `rag_v25`.
Wynik DEV20 dotyczy kandydata `balanced_v1 / rag_v32`.

## Dane i ograniczenia

[UCI Bank Marketing](https://archive.ics.uci.edu/dataset/222/bank+marketing)
obejmuje 41 188 wierszy i 21 kolumn z lat 2008–2010. Model korzysta z 10 cech.
Czas rozmowy `duration` byłby dostępny dopiero po kontakcie, więc pozostaje
poza wejściem. Brak pełnych dat i identyfikatorów klientów ogranicza ocenę
niezależności obserwacji. [Podział chronologiczny](docs/LEAKAGE.md) oddziela
trening (60%), walidację (15%), jednorazowy test (10%) i replay (15%).

Wynik [`final_test`](reports/final_test_20261215.json) jest zamknięty.
Test końcowy i replay są wyłączone z wyboru modelu i ponownego trenowania.
Dwa pytania z historycznej ewaluacji RAG były publiczne, co ogranicza jej
niezależność. [Raport historyczny](docs/0102-local-quality.pl.md) zachowuje
opis problemów bez treści pytań.

Dane UCI są objęte [CC BY 4.0](DATA_LICENSE.md). Własny kod projektu nie ma
licencji open source. [Licencje komponentów](docs/THIRD_PARTY_NOTICES.md)
oraz [karta danych](docs/DATA_CARD.md) opisują pochodzenie i warunki użycia.

## Wykorzystanie AI

Projekt wykonano z pomocą sztucznej inteligencji.
