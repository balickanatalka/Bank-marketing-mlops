---
title: Zajęcia 10 — etap 1, izolowane modele syntetyczne
updated: 2026-11-29
---

# Zakres

Etap przygotowuje dwie wersje modelu do późniejszego demonstratora blue-green.
Nie uruchamia API, kontenerów, routera, wdrożenia ani promocji aliasów.
Nie zmienia istniejących rejestrów, danych UCI, notebooków ani dvc.lock.
Otwarte problemy diskcache i 49 HIGH obrazu pozostają niezaakceptowane.

Wejście to istniejący deterministyczny generator
`scripts.ci_smoke.synthetic_fixture`: 320 rekordów zgodnych z surowym schematem
21 kolumn. To dane stworzone przez kod projektu, nie rekordy UCI; podlegają
warunkom kodu projektu, nie są oznaczane licencją danych UCI.

`configs/lesson10.yaml` określa seed oraz różne C: blue 1.0, green 0.25.
Seed dotyczy estymatorów; sam generator danych jest deterministyczny i nie losuje.
Blue używa istniejącego kandydata logistic, green — logistic_balanced.
Istniejący protokół wymaga sześciu kandydatów, dlatego mały batch syntetyczny
oblicza sześć eksperymentów, ale rejestruje tylko dwa wybrane pipeline'y.
Nie zmieniamy historycznego protokołu ani reguł wyboru na UCI.

# Odtworzenie w nowym środowisku

Wymagany jest checkout zawierający implementację tego etapu, Git, Python
z `.python-version` i uv zgodny z instrukcją projektu (w CI 0.13.9).
Dopóki nowe pliki nie zostaną osobno opublikowane, świeży klon GitHuba
nie zawiera tej implementacji. Poniższe polecenia nie publikują kodu.

Instalacja korzysta wyłącznie z pyproject.toml i uv.lock. Pliki środowiska
wygenerowane przez MLflow wewnątrz pakietów nie zastępują tego lockfile.

```powershell
uv sync --locked
$env:MLFLOW_ENABLE_TELEMETRY = 'false'
$env:MLFLOW_DISABLE_AGENT_HINT = '1'
$env:PYTHONDONTWRITEBYTECODE = '1'
$run = uv run --locked python -B -m scripts.prepare_lesson10 | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw 'Przygotowanie etapu 1 nie powiodło się' }
$run.evidence
$run.evidence_sha256
uv run --locked python -B -m scripts.prepare_lesson10 --verify $run.evidence --expected-sha256 $run.evidence_sha256
```

Domyślnie każde uruchomienie tworzy nowy katalog z czasem UTC i losowym ID
w artifacts/lesson10/. Można przekazać `--output artifacts/lesson10/<nowy-id>`.
Istniejący katalog jest odrzucany, a nie czyszczony. Niedozwolone są wyjścia
poza artifacts/lesson10. Opcjonalny `--config` wskazuje konfigurację etapu 1.
Nie wykonujemy operacji DVC ani odtwarzania historycznych modeli.

# Izolacja i wykorzystanie istniejącego kodu

Nowy katalog zawiera workspace z kopią src, dwóch skryptów, potrzebnej
konfiguracji oraz lockfile. Nie kopiuje danych, modeli, baz, .git ani prywatnych
dokumentów. Wywołanie w osobnym procesie powoduje, że istniejący ROOT wskazuje
na workspace; nie podmieniamy globalnego ROOT w kodzie działającego projektu.

Proces roboczy ma blokadę połączeń/DNS przez Python audit hook oraz blokadę
otwierania historycznych data/, artifacts/, docs/ i notebooks/ poza własnym
workspace. Próba takiego dostępu oznacza FAIL. Nie jest to systemowy sandbox
dla dowolnego niezaufanego kodu; uruchamiany kod i operator pozostają zaufani.
Telemetria jest wyłączona, URI MLflow tworzone jawnie jako lokalne SQLite.

Nowy syntetyczny CSV jest tworzony i walidowany przed treningiem. Brak albo
uszkodzenie pliku nie daje zgody na użycie UCI; sieciowy fallback jest blokowany.
Jedyna adaptacja wspólnego loadera w src/experiments.py to pobieranie liczby
wierszy z manifestu. Dla UCI nadal jest to 41 188, również jako domyślna wartość
dla historycznych manifestów bez pola rows. Kontrole hasha i schematu pozostają.

Wykorzystane funkcje: istniejący preprocessing, chronological_split,
run_experiments, package_existing, LocalRegistry.check i export_bundle.
Nie zapisujemy aliasów champion/challenger ani nie promujemy modelu.

# Artefakty i łańcuch integralności

```text
<run>/
  worker.log
  workspace-manifest.json
  evidence.json
  verification.json
  workspace/
    data/synthetic.csv
    metadata/synthetic_manifest.json
    configs/
    artifacts/lesson5/synthetic/       # nowe eksperymenty i własne tracking/mlflow.db
    registry/registry.db              # wyłącznie wersje 1 i 2 tego przebiegu
    packages/blue/, packages/green/
    bundles/blue/, bundles/green/
    blue.evidence.json, green.evidence.json
    source-state.json, result.json
```

Zewnętrzny SHA-256 evidence.json kotwiczy hash workspace-manifest.json.
Manifest obejmuje dokładny zestaw plików workspace, w tym nowe bazy SQLite.
Wszystkie te bajty są sprawdzane przed deserializacją modeli. Następnie
weryfikowane są istniejące manifesty pakietów, metadane MLflow, wersje
zależności, receipt bundle, konfiguracje i odtworzenie metryk validation.

Hash evidence.json trzeba zachować osobno, np. w wyniku polecenia lub
zatwierdzonym raporcie. Sam hash nie jest podpisem i nie chroni przed operatorem
mogącym podmienić zarówno dane, jak i zewnętrzną kotwicę zaufania.

Wersje blue i green muszą mieć różne parametry C, numery rejestru i hashe
źródłowych pipeline'ów. Losowe ID runów, bazy i manifesty pakowania mogą różnić
się między poprawnymi przebiegami. Test odtwarzalności porównuje dane,
źródłowe modele i predykcje w tym samym przypiętym środowisku.

Zapisane pochodzenie obejmuje rzeczywisty Git SHA, znacznik brudnego checkoutu
i hashe kodu. Lokalna implementacja przed commitem ma working_tree_dirty=true;
nie przypisujemy jej fikcyjnego czystego commita. Kopia dvc.lock jest wyłącznie
fingerprintem stanu projektu, nie deklaracją wersjonowania syntetyki przez DVC.

# Testy i granice wyników

```powershell
uv run --locked python -B -m pytest tests/test_lesson10_preparation.py -q
```

Testy przygotowują własne nowe workspace. Obejmują zgodność dwóch niezależnych
przebiegów, kontrolę tożsamości wersji, brak aliasów, integralność przed
ładowaniem, uszkodzenie danych/modelu/bazy/metadanych, błędną kotwicę,
niedozwolone ścieżki i konfigurację oraz blokadę sieci/historycznych zasobów.
Osobny Dummy jest odrzucany przez istniejącą bramkę jakości rejestru.

Podział wynosi 192 train, 48 validation, 32 final_test i 48 replay.
Fit korzysta z train; metryki wyłącznie z validation. Final test i replay
nie są oceniane. Dobre metryki na tym prostym fixture nie potwierdzają jakości,
fairness ani przydatności biznesowej modelu UCI.

Etap 1 nie jest dowodem wdrożenia, rollbacku ruchu ani ukończenia poziomu 4,5.
Nie omija blokujących bramek Trivy, pip-audit i Gitleaks.
