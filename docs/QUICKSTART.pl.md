---
brief: Szybkie uruchomienie klasyfikatora UCI, predykcji i MLflow na własnym komputerze.
tags: [quickstart, uci, fastapi, mlflow]
---

# QUICKSTART • od GitHuba do pierwszej predykcji

W trzech oknach PowerShell uruchomisz klasyfikator UCI, wykonasz predykcję i porównasz sześć przebiegów MLflow. Na tę część zaplanuj 4 rdzenie CPU, 8 GB RAM, 10 GB wolnego miejsca i dostęp do internetu. To wskazówki do planowania. Docker i modele językowe są opcjonalne.

**Przed startem** przygotuj Windows 11 x64, PowerShell 7.3 lub nowszy, Git i Python 3.12 z pip. Instalatory, wersje i wariant dla Ubuntu znajdziesz w [FULL_SETUP](FULL_SETUP.pl.md#1-przygotowanie). Porty `8000` i `5005` muszą być wolne. Adres `127.0.0.1` wskazuje Twój komputer.

**Zakres potwierdzenia.** `TESTED` oznacza polecenia wykonane 27.12.2026 na Windows 11 z [commitu 72e4aed8](https://github.com/balickanatalka/Bank-marketing-mlops/tree/72e4aed8c58ee3dd502710a5e7259984f65fb5f3). `NOT TESTED` oznacza wariant bez potwierdzenia, w tym Linux i wykonanie na późniejszym SHA. `BLOCKED` oznacza blokadę, a `FAIL` oznacza wynik negatywny. Po błędzie przerwij wykonywanie poleceń.

**Wybierz wersję przed klonowaniem.** Poniżej uruchomisz bieżącą gałąź. Aby odtworzyć dokładnie wersję z pomiaru, po A02 wykonaj [A06 i A04 w pełnej instrukcji](FULL_SETUP.pl.md#wersja-z-pomiaru), pomiń A03 i A07, następnie przejdź do punktu 2. Pozostaw tę stronę otwartą. Starszy commit nie zawiera obu instrukcji.

## 1. Terminal A • pobranie

Otwórz PowerShell 7 w nowym, pustym katalogu. Zamiast wybierać go ręcznie, możesz wykonać U00. Zachowaj folder nadrzędny dla kolejnych okien. Jeżeli klon już istnieje jako `bank` w tym folderze, wykonaj A01 i A02 z katalogu nadrzędnego, a następnie tylko dwie ostatnie linie A03. Ten wariant z istniejącym klonem ma status `NOT TESTED`.

**U00 · NOT TESTED** — przykładowy katalog w profilu użytkownika

```powershell
$work = Join-Path $HOME 'bm-demo'
New-Item -ItemType Directory -Path $work -ErrorAction Stop | Out-Null
Set-Location -LiteralPath $work
```

**A01 · TESTED** — wersje programów startowych

```powershell
$PSVersionTable.PSVersion
git --version
python --version
```

**A02 · TESTED** — lokalna instalacja uv 0.13.9

```powershell
python -m pip --isolated install --disable-pip-version-check --no-cache-dir --only-binary=:all: --target ./uv-local uv==0.13.9
$env:PATH = (Resolve-Path ./uv-local/bin).Path + [IO.Path]::PathSeparator + $env:PATH
uv --version
```

**A03 · TESTED** — pobranie publicznej gałęzi domyślnej

```powershell
git -c core.autocrlf=false clone --depth 1 --no-tags https://github.com/balickanatalka/Bank-marketing-mlops.git bank
Set-Location -LiteralPath ./bank
git rev-parse HEAD
```

Zachowaj wypisany SHA. A07 zawiera polecenia instalacyjne A04 bez wymagania historycznego SHA. Tego wariantu jako całości jeszcze nie uruchamiano. Po instalacji sprawdź wersje. Przy błędzie `uv` skontroluj, czy po A02 w folderze `uv-local/bin` pojawił się plik wykonywalny.

**A07 · NOT TESTED** — Python 3.12.16 i pakiety z `uv.lock` dla bieżącej gałęzi

```powershell
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$env:MLFLOW_ENABLE_TELEMETRY = 'false'
$env:MLFLOW_DISABLE_AGENT_HINT = '1'
$env:UV_PYTHON = '3.12.16'
uv sync --locked --extra rag
uv run --locked --extra rag python --version
uv run --locked --extra rag python -c "from importlib.metadata import version; print({k:version(k) for k in ['mlflow','fastapi','dvc','qdrant-client','agent-framework-core']})"
```

## 2. Terminal A • dane, modele i rejestr

Po A04 albo A07 oczekuj Pythona 3.12.16. Pozostań w `bank`. Pierwsza komenda pobierze dane UCI i uruchomi przygotowanie, trening oraz ewaluację. Oczekuj trzech wpisów OK i wyników w `artifacts/reports/metrics.json`. Jeśli chcesz dodatkowo zweryfikować schemat i SHA-256, przed B02 wykonaj [B01](FULL_SETUP.pl.md#2-dane-i-dvc).

**B02 · TESTED**

```powershell
uv run --locked python -m src.cli all
(Get-Content ./artifacts/reports/metrics.json -Raw | ConvertFrom-Json).models | ConvertTo-Json -Depth 5
```

Kolejny blok porównuje sześć modeli na walidacji i przekazuje **właśnie tę serię** do rejestru. Wykonaj go raz w świeżym katalogu.

**C01 · TESTED**

```powershell
$run = uv run --locked python -m src.experiments | ConvertFrom-Json
$run
if ($run.runs -ne 6 -or $run.winner -ne 'logistic') { throw 'Sprawdź podsumowanie serii' }
uv run --locked python -m scripts.verify_lesson7 --batch $run.output --output artifacts/lesson7/demo
Get-Content -LiteralPath ./artifacts/lesson7/demo/evidence.json
```

**C04 · TESTED** — porównanie wyników

```powershell
$proof = Get-Content ./artifacts/lesson7/demo/evidence.json -Raw | ConvertFrom-Json
$summary = Get-Content "$($proof.source_batch_directory)/summary.json" -Raw | ConvertFrom-Json
foreach ($p in $summary.results.PSObject.Properties) {
    '{0,-24} AP={1:F9} recall={2:F9}' -f $p.Name,$p.Value.metrics.average_precision,$p.Value.metrics.recall_yes
}
$proof.aliases
$proof.quality_decision | ConvertTo-Json
```

Spodziewaj się sześciu wierszy. Logistic ma AP 0,185046394, Dummy 0,128520557. Rejestr wskazuje challenger v1, bez championa. Wybór bazuje na walidacji. Nie uruchamiaj ponownego testu końcowego.

## 3. Terminal A • uruchom API i pozostaw okno otwarte

**F01 · TESTED**

```powershell
$env:BANK_MARKETING_SERVING_EVIDENCE = (Resolve-Path ./artifacts/lesson7/demo/evidence.json).Path
$env:BANK_MARKETING_SERVING_VERSION = '1'
uv run --locked uvicorn src.serving:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log --log-config configs/serving-logging.json
```

Po uruchomieniu serwera pozostaw to okno otwarte. Otwórz [Swagger](http://127.0.0.1:8000/docs) i przejdź do terminala B. Jeśli port jest zajęty, sprawdź [listę portów](FULL_SETUP.pl.md#kontrola-portów). Nie zamykaj nieznanych procesów.

## 4. Terminal B • sprawdź wersję i wykonaj predykcję

Otwórz drugie okno PowerShell **w katalogu nadrzędnym** zawierającym foldery bank i uv-local. Jeśli korzystasz z przykładowego katalogu, najpierw przejdź do niego.

**U01 · NOT TESTED** — tylko dla przykładowej ścieżki

```powershell
Set-Location -LiteralPath (Join-Path $HOME 'bm-demo')
```

**T01 · TESTED** — wejście do bank i ustawienie środowiska w nowym oknie

```powershell
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$env:PATH = (Resolve-Path ./uv-local/bin).Path + [IO.Path]::PathSeparator + $env:PATH
$env:MLFLOW_ENABLE_TELEMETRY = 'false'
$env:MLFLOW_DISABLE_AGENT_HINT = '1'
$env:UV_PYTHON = '3.12.16'
Set-Location -LiteralPath ./bank
uv --version
git rev-parse HEAD
```

**F02 · TESTED** — gotowość i zgodność identyfikatora MLflow

```powershell
$api = 'http://127.0.0.1:8000'
Invoke-RestMethod "$api/health"
Invoke-RestMethod "$api/ready"
$info = Invoke-RestMethod "$api/model-info"
$info | ConvertTo-Json -Depth 6
$proof = Get-Content ./artifacts/lesson7/demo/evidence.json -Raw | ConvertFrom-Json
if ($info.lineage.source_run_id -ne $proof.source_run_id) { throw 'Inny model' }
(Invoke-RestMethod "$api/openapi.json").paths.PSObject.Properties.Name
```

**F05 · TESTED** — syntetyczny przykład bez danych klienta

```powershell
$payload = '{"records":[{"age_years":30,"job":"admin.","marital_status":"single","education":"university.degree","credit_default":"no","housing_loan":"no","personal_loan":"no","days_since_previous_contact":999,"previous_contacts":0,"previous_campaign_outcome":"nonexistent"}]}'
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/predict -ContentType application/json -Body $payload | ConvertTo-Json -Depth 6
```

Powinny pojawić się `ready`, model `bank-marketing-validation`, wersja `1`, klasa `no` i prawdopodobieństwo około **0,05671436**. Jeśli widzisz 503, sprawdź C01 i ścieżkę w F01. Jeśli widzisz nazwę zawierającą lesson10, trafiłeś do demonstracji syntetycznej.

## 5. Terminal C • otwórz MLflow

Otwórz kolejne okno w katalogu nadrzędnym. Jeśli wybrałeś U00, przejdź do folderu przez U01. Wykonaj **T01**, potem M01. Pozostaw terminal C otwarty i wróć do B na kontrolę M03.

**M01 · TESTED**

```powershell
$proof = Get-Content ./artifacts/lesson7/demo/evidence.json -Raw | ConvertFrom-Json
$db = "$($proof.source_batch_directory)/tracking/mlflow.db"
$registry = 'artifacts/lesson7/demo/registry/registry.db'
if (!(Test-Path $db) -or !(Test-Path $registry)) { throw 'Brak bazy eksperymentów lub rejestru' }
uv run --locked mlflow server --backend-store-uri "sqlite:///$db" --registry-store-uri "sqlite:///$registry" --host 127.0.0.1 --port 5005 --workers 1 --no-serve-artifacts
```

W [MLflow](http://127.0.0.1:5005) wybierz **Experiments**, eksperyment z sześcioma ukończonymi przebiegami i porównaj average_precision oraz recall_yes. W **Models** sprawdź bank-marketing-validation v1. Jeśli lista jest pusta, sprawdź obie ścieżki SQLite z M01 i uruchom M03 w terminalu B. Odczyty HTTP zostały wykonane. Ręczna obsługa interfejsu ma status `NOT TESTED`.

**M03 · TESTED** — odczyt rejestru i listy artefaktów w terminalu B

```powershell
$proof = Get-Content ./artifacts/lesson7/demo/evidence.json -Raw | ConvertFrom-Json
$v = (Invoke-RestMethod 'http://127.0.0.1:5005/api/2.0/mlflow/model-versions/get?name=bank-marketing-validation&version=1').model_version
$v | Select-Object name,version,status,run_id | Format-List
if ($v.run_id -ne $proof.packaging_run_id -or $v.status -ne 'READY') { throw 'Nieprawidłowa wersja' }
$uri = 'http://127.0.0.1:5005/api/2.0/mlflow/artifacts/list?run_id=' + $proof.source_run_id
(Invoke-RestMethod $uri).files.path
```

## 6. Moduły dodatkowe

W terminalu B kontynuuj pracę w `bank`. W każdym nowym oknie serwera wykonaj T01 z katalogu nadrzędnego. Pomiń wykonane wcześniej kroki. Dla RAG zaplanuj 16 GB RAM i dodatkowe 10 GB dysku. W próbie z GPU jedna odpowiedź zajęła **81,4 s**. Ten pomiar nie określa p95.

| Chcesz pokazać | Wykonaj | Wynik tej próby |
|---|---|---|
| Bramkę jakości UCI | [B01, potem B03](FULL_SETUP.pl.md#2-dane-i-dvc). Jeśli B01 wykonano w innym oknie, użyj U13 w B. | TESTED dla B01 i B03, NOT TESTED dla U13 |
| DVC | [B06](FULL_SETUP.pl.md#dvc) w drugiej kopii | Potok TESTED, nowy sposób przypięcia SHA NOT TESTED |
| Odpowiedź RAG z cytowaniami | [R01–R03 → Q01–Q03 → R04–R11](FULL_SETUP.pl.md#5-rag). R05 tworzy indeks. | TESTED, około 3,65 GB wag |
| Dwa aktywne cele Prometheusa | [P01–P04 → P07 → P06](FULL_SETUP.pl.md#6-monitoring) po starcie API i RAG | TESTED |
| Dwa modele syntetyczne | [G01–G05](FULL_SETUP.pl.md#7-blue-green-i-shadow) | TESTED dla procesów i testu logiki SHADOW |
| Kontenery i sieciowy SHADOW | [Warunki Docker](FULL_SETUP.pl.md#8-docker) | BLOCKED, trzy bramki Security FAIL. Nie uruchamiaj na współdzielonym Engine. |

**Koniec pokazu.** Dla podstawowej ścieżki naciśnij Ctrl+C w oknach A i C. Przy dodatkowych usługach zastosuj [kolejność zamykania i kontrolę portów Z01](FULL_SETUP.pl.md#9-zatrzymanie). Ręczne skróty mają status `NOT TESTED`. Nie usuwaj wyników ani baz. W razie problemów sprawdź sekcję danego modułu w [FULL_SETUP](FULL_SETUP.pl.md).
