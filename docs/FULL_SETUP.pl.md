---
brief: Instalacja i weryfikacja projektu od klonu po RAG, monitoring i demonstracje wdrożenia.
tags: [reproducibility, mlops, rag, monitoring, docker]
---

# FULL_SETUP • Bank Marketing MLOps

[Szybka demonstracja](QUICKSTART.pl.md) · [Wyniki według modułów](#10-wyniki) · [Źródła z próby 27.12.2026](https://github.com/balickanatalka/Bank-marketing-mlops/tree/72e4aed8c58ee3dd502710a5e7259984f65fb5f3)

**Na pokaz wybierz uruchomienie lokalne bez Dockera.** Na Windows 11 potwierdzono klasyfikator UCI, MLflow, rejestr, FastAPI, RAG z Qdrant i Ollamą, Prometheusa oraz dwa syntetyczne modele. [CI dla badanego SHA](https://github.com/balickanatalka/Bank-marketing-mlops/actions/runs/51180540955) ma trzy wyniki **FAIL** w zadaniach `security_dev`, `security_runtime` i `security_image`. Uruchomienie kontenerów i sieciowego SHADOW pozostaje **BLOCKED**. Pomiń polecenia X podczas pokazu.

**Jak korzystać z instrukcji.** Wybierz jeden sposób pobrania kodu w sekcji 1. Dalej korzystaj z potrzebnych modułów. Długie bloki kopiuj w całości, bez ręcznego łamania wierszy. Wykonuj je w kolejności podanej w tekście. Litery i numery identyfikują kroki, więc nie musisz szukać brakujących numerów.

| Cel | Kolejność na Windows po instalacji |
|---|---|
| Model UCI, rejestr i predykcja | B02 → C01 → C04 → F01 w osobnym oknie → F02, F07, F05, F06 |
| Testy i DVC | B01 → B03. DVC uruchom osobno przez B06. |
| Eksperymenty i rejestr w przeglądarce | Po C01 uruchom M01 w osobnym oknie, potem M02 i M03 w oknie sterującym. |
| RAG z nowym indeksem | R01–R03 → Q01–Q03 → R04–R11. Własne okna serwerów mają R01, Q02 i R07. |
| Monitoring obu API | Po F01 i R07 wykonaj P01–P04, potem P07 i P06. Zostaw P04 w osobnym oknie. |
| BLUE/GREEN i test logiki SHADOW | G01 → G02 i G03 w dwóch oknach → G04, G05. L01 pokazuje historyczne wycofanie. |

Wyniki dotyczą [wersji z pomiaru](#wersja-z-pomiaru) na Windows 11. Dla każdej późniejszej rewizji wykonanie ma status **NOT TESTED**, nawet jeśli polecenie się nie zmieniło. Blokady bezpieczeństwa pozostają w mocy.

| Oznaczenie | Jak je czytać |
|---|---|
| TESTED | Wykonano dokładnie ten blok w próbie z 27.12.2026 na Windows 11. Serwery sprawdzono klientem HTTP. |
| NOT TESTED | Wariant nieuruchomiony, instalator lub inna platforma. **Linux pozostaje niezweryfikowany** także dla wspólnych poleceń PowerShell. |
| BLOCKED | Etap zależy od izolacji, dopuszczonego obrazu lub nieprzeprowadzonej operacji wymagającej zgody. |
| FAIL | Próba zakończona błędem. Pomocnicza próba F03 przerwała się przed wysłaniem HTTP przez kolizję nazwy parametru. Poprawiona predykcja F05 działała. |

W każdym module część o zatrzymywaniu stosuj dopiero po demonstracji. Jeżeli planujesz monitoring, zostaw F01 i R07 włączone do końca sekcji 6.

Oznaczenie przed blokiem dotyczy każdej zawartej w nim komendy. Identyfikatory są wspólne z QUICKSTART. Pomiń kroki już wykonane w tej samej kopii. Użyj świeżego katalogu bez pliku `.env`, obcych baz SQLite, modeli, sekretów i danych klientów. Wystarczą publiczne źródła i artefakty utworzone poniżej.

**Spis treści**
[1. Przygotowanie](#1-przygotowanie) · [2. UCI i DVC](#2-dane-i-dvc) · [3. MLflow i rejestr](#3-mlflow-i-rejestr) · [4. FastAPI](#4-fastapi) · [5. RAG](#5-rag) · [6. Monitoring](#6-monitoring) · [7. BLUE/GREEN](#7-blue-green-i-shadow) · [8. Docker](#8-docker) · [9. Zatrzymanie](#9-zatrzymanie) · [10. Wyniki](#10-wyniki)

## 1. Przygotowanie

**Co to jest i do czego służy?** Git pobiera źródła. uv instaluje interpreter oraz pakiety z `uv.lock` w lokalnym środowisku. Pracuj w PowerShell 7 także na Linuksie. Tylko bloki oznaczone `bash` wykonuj w powłoce linuksowej.

**Windows** wymaga A01 i A02 po instalacji narzędzi. **Ubuntu 24.04** wymaga U03 i U04 zamiast A01 i A02. Dla RAG na Ubuntu użyj U05, a następnie U06 zamiast Q01 i Q02. Dla Prometheusa użyj U07 zamiast P01–P04. Bloki instalujące narzędzia systemowe pomiń tam, gdzie są już dostępne. Zatrzymaj się przy pierwszym błędzie.

### Sprzęt, wersje i adresy

| Obszar | Wymagania lub ustawienia próby |
|---|---|
| System | Windows 11 x64 był testowany. Dla Linux x86_64 opisano Ubuntu 24.04 z PowerShell 7. Brak próby na osobnym laptopie lub Linuksie. |
| ML na CPU | Planistycznie 4 rdzenie, 8 GB RAM i 10 GB miejsca. Przy wielu środowiskach zapewnij zapas. Nie zmierzono minimalnej konfiguracji. |
| RAG | Zaplanuj 16 GB RAM lub więcej i 10 GB dodatkowego miejsca. Dwie wagi zajmują około 3,65 GB. Zalecany GPU z zapasem pamięci, orientacyjnie 8 GB VRAM. W tej próbie Ollama raportowała 100% GPU, około 5,1 GB dla Qwen i 664 MB dla BGE. Czas na CPU nie został zmierzony. |
| Narzędzia | PowerShell ≥7.3 dla obsługi błędów poleceń. Testowano 7.7.1, Git 2.56.0, startowy Python 3.12.10 z pip. Projekt przypina Python 3.12.16 i uv 0.13.9 zgodnie z CI. |
| Biblioteki z uv.lock | MLflow 3.18.0, DVC 3.67.1, FastAPI 0.162.0, Agent Framework Core 1.26.0 i qdrant-client 1.20.0. Nie instaluj ich ręcznie. |
| Osobne narzędzia | Natywnie sprawdzono Ollama 0.40.25, Qdrant 1.21.0 i Prometheus 3.17.0. Wersje klientów Docker 29.9.2, Compose 5.6.1 i Buildx 0.38.1 potwierdzono bez uruchamiania kontenerów. To wersje próby, nie ustalone minima. |
| Sieć | Do pierwszej instalacji potrzebne są GitHub, PyPI, dystrybucje Pythona, UCI, a dla RAG także rejestr Ollama. Przy pracy lokalnej nie używaj publicznych interfejsów. |

**127.0.0.1 oznacza komputer prowadzącego** podczas pracy na jego laptopie. W VM adres ten wskazuje samą VM. W kontenerze wskazuje dany kontener.

| Usługa | Adres na laptopie |
|---|---|
| FastAPI UCI | [Swagger](http://127.0.0.1:8000/docs), [gotowość](http://127.0.0.1:8000/ready), [metryki](http://127.0.0.1:8000/metrics) |
| MLflow | [Eksperymenty i rejestr](http://127.0.0.1:5005) |
| RAG | [Swagger](http://127.0.0.1:8032/docs), [gotowość](http://127.0.0.1:8032/health/ready) |
| Qdrant | [REST 6335](http://127.0.0.1:6335/healthz), gRPC 16334 dla wariantu natywnego |
| Ollama | [Testowy serwer 21434](http://127.0.0.1:21434/api/tags), domyślnie 11434 |
| Prometheus | [Targets](http://127.0.0.1:9091/targets), [Alerts](http://127.0.0.1:9091/alerts), [Query](http://127.0.0.1:9091/query) |
| Pozostałe | BLUE 18021, GREEN 18022 w wariancie natywnym. API wariantu compose.monitoring.yaml używa 8011. |

### Jak zainstalować narzędzia?

**Windows 11.** Można skorzystać z instalatorów [PowerShell](https://learn.microsoft.com/en-us/powershell/scripting/install/install-powershell-on-windows), [Git](https://git-scm.com/downloads/win) i [Python](https://www.python.org/downloads/windows/). Przy instalacji Pythona włącz pip i dodanie do PATH. Na nowym laptopie z WinGet możesz użyć U02.

**U02 · NOT TESTED** — Windows, tylko brakujące programy

```powershell
winget install --exact --id Microsoft.PowerShell
winget install --exact --id Git.Git
winget install --exact --id Python.Python.3.12
```

Po instalacji otwórz **PowerShell 7**, nie Windows PowerShell 5.1.

**A01 · TESTED**

```powershell
$PSVersionTable.PSVersion
git --version
python --version
```

**Ubuntu 24.04.** Przykład dla nowej maszyny z uprawnieniami administratora do instalacji pakietów. Jeżeli repozytorium Microsoft jest skonfigurowane, pomiń dodawanie go. [Instrukcja Microsoft](https://learn.microsoft.com/en-us/powershell/scripting/install/install-ubuntu).

**U03 · NOT TESTED** — bash, uruchamia PowerShell na końcu

```bash
sudo apt-get update
sudo apt-get install -y git curl ca-certificates python3 python3-pip python3-venv
curl -fL https://packages.microsoft.com/config/ubuntu/24.04/packages-microsoft-prod.deb -o packages-microsoft-prod.deb
sudo dpkg -i packages-microsoft-prod.deb
sudo apt-get update
sudo apt-get install -y powershell
pwsh -NoProfile
```

**Katalog roboczy.** Pierwszy terminal otwórz w pustym katalogu. Możesz go utworzyć poleceniami U00 w PowerShell. Docelowo obok siebie znajdą się `uv-local` i `bank` oraz opcjonalne katalogi narzędzi. Wszystkie ścieżki względne po pobraniu kodu dotyczą katalogu `bank`, chyba że podano inaczej.

**U00 · NOT TESTED**

```powershell
$work = Join-Path $HOME 'bm-demo'
New-Item -ItemType Directory -Path $work -ErrorAction Stop | Out-Null
Set-Location -LiteralPath $work
```

**Windows** — lokalna instalacja [uv](https://docs.astral.sh/uv/getting-started/installation/). Próba używała nowego katalogu cache i profilu procesu. Nie trzeba zmieniać ustawień systemowych.

**A02 · TESTED**

```powershell
python -m pip --isolated install --disable-pip-version-check --no-cache-dir --only-binary=:all: --target ./uv-local uv==0.13.9
$env:PATH = (Resolve-Path ./uv-local/bin).Path + [IO.Path]::PathSeparator + $env:PATH
uv --version
```

**Ubuntu** — w PowerShell zamiast A02 użyj poniższego bloku.

**U04 · NOT TESTED**

```powershell
git --version
python3 --version
python3 -m pip --isolated install --disable-pip-version-check --no-cache-dir --only-binary=:all: --target ./uv-local uv==0.13.9
$env:PATH = (Resolve-Path ./uv-local/bin).Path + [IO.Path]::PathSeparator + $env:PATH
uv --version
```

### Wybór wersji projektu

Wybierz **jeden** wiersz. Oba warianty prowadzą do A05. Jeżeli pobrałeś już czystą kopię o nazwie `bank`, zainstaluj uv obok niej, wejdź do niej dwiema ostatnimi liniami A03 i użyj A07. Ten skrót dla istniejącej kopii ma status `NOT TESTED`.

| Wersja | Kroki | Kiedy użyć |
|---|---|---|
| [Bieżąca gałąź](#bieżąca-gałąź) | A03 → A07 | Do uruchomienia projektu po pobraniu aktualnej dokumentacji. Zachowaj SHA wyświetlony w A03. |
| [Wersja z pomiaru](#wersja-z-pomiaru) | A06 → A04 | Do odtworzenia wersji z 27.12.2026. Potrzebny Git obsługujący `clone --revision`, np. 2.56.0. Pozostaw instrukcję otwartą w przeglądarce, bo ten commit jej jeszcze nie zawiera. |

### Bieżąca gałąź

**A03 · TESTED** — gałąź domyślna

```powershell
git -c core.autocrlf=false clone --depth 1 --no-tags https://github.com/balickanatalka/Bank-marketing-mlops.git bank
Set-Location -LiteralPath ./bank
git rev-parse HEAD
```

A03 pobrał w dniu próby commit `72e4aed8`. A07 zachowuje polecenia instalacyjne A04 bez warunku równości z historycznym SHA. Sprawdź uzyskane wersje względem `.python-version` i `uv.lock` bieżącej kopii. Pomiń A06 i A04, przejdź do [kontroli portów](#kontrola-portów).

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

### Wersja z pomiaru

**A06 · TESTED** — zamiast A03, Git z opcją --revision, sprawdzony 2.56.0

```powershell
git -c core.autocrlf=false clone --revision=72e4aed8c58ee3dd502710a5e7259984f65fb5f3 --depth 1 --no-tags https://github.com/balickanatalka/Bank-marketing-mlops.git bank
Set-Location -LiteralPath ./bank
git rev-parse HEAD
```

W A06 odłączony `HEAD` jest oczekiwany. Wykonaj A04 wyłącznie po A06. Przy różnicy SHA zakończ tę próbę i sprawdź pobraną wersję.

**A04 · TESTED** — synchronizacja z lockiem

```powershell
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
if ((git rev-parse HEAD) -ne '72e4aed8c58ee3dd502710a5e7259984f65fb5f3') { throw 'Inna wersja projektu' }
$env:MLFLOW_ENABLE_TELEMETRY = 'false'
$env:MLFLOW_DISABLE_AGENT_HINT = '1'
$env:UV_PYTHON = '3.12.16'
uv sync --locked --extra rag
uv run --locked --extra rag python --version
uv run --locked --extra rag python -c "from importlib.metadata import version; print({k:version(k) for k in ['mlflow','fastapi','dvc','qdrant-client','agent-framework-core']})"
```

### Kontrola portów

Po A04 albo A07 w katalogu `bank` powstanie `.venv` z Pythonem 3.12.16 dla opisanej wersji projektu. Opcja `--extra rag` jest potrzebna również części testów. Nie pobiera wag. Sprawdź porty przed uruchomieniem serwerów.

**A05 · TESTED** — kontrola zajętych portów przed startem

```powershell
[Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners() | Where-Object Port -in 5005,8000,8011,8032,8034,9091,6335,11434,18021,18022 | Select-Object Address,Port
```

Pusta lista oznacza brak zajętych portów z tej listy. Przed RAG wykonaj także [Z01](#9-zatrzymanie), aby sprawdzić `16334` i `21434`. Port `11434` może być zajęty przez wcześniejszą Ollamę. Wariant `21434` pozwala pozostawić ją w spokoju. Gdy wymagany port jest zajęty, zidentyfikuj usługę i nie zatrzymuj cudzych procesów.

### Każde następne okno PowerShell

Otwórz je w **katalogu nadrzędnym** zawierającym bank i uv-local. Jeśli korzystasz z przykładu U00, najpierw wykonaj U01.

**U01 · NOT TESTED**

```powershell
Set-Location -LiteralPath (Join-Path $HOME 'bm-demo')
```

**T01 · TESTED** — wykonaj raz w każdym nowym terminalu, z katalogu nadrzędnego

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

Od teraz polecenia wykonuj w **bank**. Terminal sterujący zachowaj na kontrole. Dla każdego polecenia serwera otwórz oddzielne okno z T01. Procesy działają do zatrzymania. Do zwykłych komend jednorazowych nie potrzeba zatrzymania.

**Przy błędzie.** Jeśli uv nie jest rozpoznawane, sprawdź, czy instalator umieścił plik wykonywalny w uv-local/bin. Przy innej lokalizacji ustaw w PATH rzeczywisty katalog. Gdy numer SHA się różni, nie przenoś wyników próby na nowszą wersję. Gdy uv nie pobiera interpretera, sprawdź dostęp do internetu i certyfikaty. Nie wyłączaj weryfikacji TLS. Zatrzymaj dalsze kroki przy niezerowym kodzie zakończenia.

## 2. Dane i DVC

### UCI i klasyfikator

**Co to jest i po co?** Model szereguje kontakty przed rozmową. Źródłem jest [UCI Bank Marketing](https://archive.ics.uci.edu/dataset/222/bank+marketing) na CC BY 4.0. Z archiwum pobierany jest bank-additional-full.csv. Czas rozmowy duration występuje w surowym pliku, lecz nie należy do dziesięciu wejść predykcji.

**Jak uruchomić i sprawdzić?** B01 korzysta z mechanizmu CI, kontroluje hash, nagłówki, domeny i wymiary. Nie wymaga ręcznego rozpakowania. Katalog artifacts/ci/uci musi być nowy.

**B01 · TESTED**

```powershell
uv run --locked python -m scripts.ci_uci prepare --directory artifacts/ci/uci
$env:BANK_MARKETING_QUALITY_CSV = (Resolve-Path ./artifacts/ci/uci/bank-additional-full.csv).Path
$hash = (Get-FileHash -LiteralPath $env:BANK_MARKETING_QUALITY_CSV -Algorithm SHA256).Hash
if ($hash -ne '74adfc578bf77a7ff4bb1ba4a9f8709d9e3c6907342959c2c8416847e0afb4d8') { throw 'Błędny SHA-256 UCI' }
Get-Content -LiteralPath ./artifacts/ci/uci/validation.json
```

**Oczekiwany wynik.** 5 834 924 bajty, 41 188 × 21, 36 548 no, 4640 yes, 12 duplikatów. W validation.json pole quality_test_executed jest jeszcze false. Zmienia się zakres kontroli dopiero w B03. Źródła reguł to metadata/data_manifest.json i src/data/validation.py.

**B02 · TESTED** — przygotowanie, trening Dummy i regresji, ewaluacja

```powershell
uv run --locked python -m src.cli all
(Get-Content ./artifacts/reports/metrics.json -Raw | ConvertFrom-Json).models | ConvertTo-Json -Depth 5
```

B02 sam pobiera zweryfikowany plik do data/raw. Kopia CI jest osobna. W data/processed powstają cztery okna czasowe o liczebnościach 24 712, 6178, 4118 i 6180. Tylko train i validation służą do treningu i wyboru. Nie wybieraj ponownie modelu na final_test ani replay. W artifacts/models sprawdź dummy.joblib i model.joblib. Wyniki oraz wykresy znajdziesz w artifacts/reports.

**Testy.** Wykonaj po B01 w tym samym oknie. Gdy okno zostało zamknięte, po T01 odtwórz zmienną.

**U13 · NOT TESTED** — tylko po zmianie terminala

```powershell
$env:BANK_MARKETING_QUALITY_CSV = (Resolve-Path ./artifacts/ci/uci/bank-additional-full.csv).Path
```

**B03 · TESTED** — testy wybranych modułów i obowiązkowa bramka UCI

```powershell
uv run --locked --extra rag pytest -q tests/test_data.py tests/test_features.py tests/test_uci_quality.py tests/test_serving.py tests/test_shadow_router.py tests/test_observability.py tests/test_rag_structure.py --junitxml=artifacts/ci/demo.xml
uv run --locked python -m scripts.ci_uci verify-tests --junit artifacts/ci/demo.xml
```

Otrzymano 172 PASS, 1 SKIP, 4 ostrzeżenia i `quality_test_executed=true` w wyniku kontroli JUnit. Pominięto test obrazu. To zawężony zestaw dla pokazu. Wcześniejszy wynik 826 testów pochodzi z innej próby. Do tej demonstracji wystarczy B03.

**Zatrzymanie i błędy.** Kroki kończą się same. Przy innym SHA przerwij, sprawdź źródło i użyj nowej kopii. Nie przeliczaj manifestu pod wadliwy plik. Jeśli JUnit odrzuca test, sprawdź zmienną CSV oraz ścieżkę XML. Nie obniżaj progów.

### DVC

**Co to jest i po co?** Potok śledzi zależności oraz wyniki pięciu etapów. Druga kopia chroni pliki CLI przed nadpisaniem i dowodzi startu z pustym cache projektu.

W próbie z 27.12.2026 drugi klon gałęzi domyślnej miał ten sam SHA co pierwszy. Wykonanie `uv sync --locked`, dwóch przebiegów `dvc repro` i `dvc status` w tamtym kroku B04 ma wynik **TESTED**. Poniższe B06 pobiera dokładnie SHA pierwszej kopii, także po zmianie gałęzi na GitHubie. Wymaga Git z obsługą `clone --revision`, np. 2.56.0. Cały zmieniony blok ma status **NOT TESTED**.

**B06 · NOT TESTED** — drugi klon przypięty do wersji pierwszego, uruchom raz z `bank`

```powershell
$sourceSha = (git rev-parse HEAD).Trim()
if ($sourceSha -notmatch '^[0-9a-f]{40}$') { throw 'Brak SHA pierwszego klonu' }
if (Test-Path ../bank-dvc) { throw 'Katalog bank-dvc już istnieje' }
git -c core.autocrlf=false clone --revision=$sourceSha --depth 1 --no-tags https://github.com/balickanatalka/Bank-marketing-mlops.git ../bank-dvc
Push-Location ../bank-dvc
try {
    if ((git rev-parse HEAD) -ne $sourceSha) { throw 'Inna wersja niż w bank' }
    uv sync --locked
    uv run --locked dvc repro
    uv run --locked dvc repro
    uv run --locked dvc status
    (Get-Content ./artifacts/lesson4/reports/metrics.json -Raw | ConvertFrom-Json).models.model
} finally { Pop-Location }
```

**Kontrola.** Pierwszy przebieg wykonuje download → validate → prepare → train → evaluate. Drugi pomija pięć etapów. Oczekuj „Data and pipelines are up to date.” i AP 0,185046394. Pierwsze uruchomienie może zmienić dvc.lock w bank-dvc. Nie zatwierdzaj tych zmian przy demonstracji. Bez zdalnego magazynu DVC nie trzeba wykonywać pull.

**Opcjonalny pokaz etapów CLI osobno** po B06, w wydzielonej kopii. Wywołania odpowiadają trzem etapom B02.

**B05 · TESTED**

```powershell
Push-Location ../bank-dvc
try {
    uv run --locked python -m src.cli prepare
    uv run --locked python -m src.cli train
    uv run --locked python -m src.cli evaluate
} finally { Pop-Location }
```

**Zatrzymanie i błędy.** Oba bloki wracają do `bank`. Jeśli serwer nie udostępnia wybranego SHA albo obie kopie się różnią, przerwij próbę. Przy nierozpoznanej opcji `--revision` sprawdź wersję Git. Nie usuwaj istniejących danych. Po demonstracji wróć do pracy w pierwszym klonie.

## 3. MLflow i rejestr

### Sześć modeli

**Co to jest i po co?** MLflow przechowuje przebiegi, parametry, metryki i pliki. Model Registry osobno zapisuje wersję dopuszczoną przez regułę jakości. Jedna baza SQLite przechowuje eksperymenty, druga przechowuje rejestr. Wskazanie obu baz jest istotne.

**Jak uruchomić?** Po B02 wykonaj ten blok tylko raz w bank. Zmienna run pobiera dokładny katalog zwrócony przez proces. Nie trzeba wyszukiwać najnowszej serii. Bez ponownego trenowania skrypt verify_lesson7 pakuje zwycięzcę tej samej serii. Parametr --output wymaga nowej ścieżki.

**C01 · TESTED**

```powershell
$run = uv run --locked python -m src.experiments | ConvertFrom-Json
$run
if ($run.runs -ne 6 -or $run.winner -ne 'logistic') { throw 'Sprawdź podsumowanie serii' }
uv run --locked python -m scripts.verify_lesson7 --batch $run.output --output artifacts/lesson7/demo
Get-Content -LiteralPath ./artifacts/lesson7/demo/evidence.json
```

**Jak sprawdzić?**

**C04 · TESTED** — czytelna tabela

```powershell
$proof = Get-Content ./artifacts/lesson7/demo/evidence.json -Raw | ConvertFrom-Json
$summary = Get-Content "$($proof.source_batch_directory)/summary.json" -Raw | ConvertFrom-Json
foreach ($p in $summary.results.PSObject.Properties) {
    '{0,-24} AP={1:F9} recall={2:F9}' -f $p.Name,$p.Value.metrics.average_precision,$p.Value.metrics.recall_yes
}
$proof.aliases
$proof.quality_decision | ConvertTo-Json
```

**C02 · TESTED** — porównanie każdej metryki z publiczną serią oraz sprawdzenie run ID

```powershell
$proof = Get-Content ./artifacts/lesson7/demo/evidence.json -Raw | ConvertFrom-Json
$summary = Get-Content "$($proof.source_batch_directory)/summary.json" -Raw | ConvertFrom-Json
$ref = Get-Content ./reports/lesson5_experiments.json -Raw | ConvertFrom-Json
foreach ($p in $summary.results.PSObject.Properties) {
    $m = $p.Value.metrics
    foreach ($v in $m.PSObject.Properties) {
        if ($v.Value -ne $ref.results.($p.Name).metrics.($v.Name)) { throw "Różnica $($p.Name) $($v.Name)" }
    }
    [pscustomobject]@{Model=$p.Name; AP=$m.average_precision; Recall=$m.recall_yes; Run=$p.Value.run_id}
}
if ($summary.results.logistic.run_id -ne $proof.source_run_id) { throw 'Inny run w rejestrze' }
```

**C05 · TESTED** — odczyt SQLite w trybie tylko do odczytu

```powershell
uv run --locked python -c "import json; from pathlib import Path; import sqlite3; e=json.loads(Path('artifacts/lesson7/demo/evidence.json').read_text()); d=Path(e['source_batch_directory'])/'tracking/mlflow.db'; db=sqlite3.connect(d.resolve().as_uri()+'?mode=ro', uri=True); print(db.execute('select status,count(*) from runs group by status').fetchall()); db.close()"
```

**Co zobaczysz?** Sześć FINISHED i brak różnic metryk. Domyślna tabela PowerShell może zaokrąglać liczby do dwóch miejsc. Do prezentacji użyj C04.

| Model | AP na walidacji | Recall yes przy progu 0,5 |
|---|---:|---:|
| Dummy | 0,128520557 | 0 |
| Logistic | **0,185046394** | 0,008816121 |
| Logistic balanced | 0,182707488 | 0,598236776 |
| Random forest | 0,182201148 | 0,702770781 |
| Hist gradient boosting | 0,165383082 | 0,589420655 |
| XGBoost | 0,172217994 | 0,613350126 |

Zwycięzca ma największe AP wśród kandydatów lepszych od Dummy przy recall co najmniej równym zwykłej regresji. Logistic rozpoznał 7 z 794 pozytywnych obserwacji, dokładnie na granicy progu. Historyczne AP 0,108787 z README dotyczy innego okna i nie było ponownie mierzone. Ziarno 42 i progi pozostały bez zmian. Przy różnicy w C02 porównaj SHA kodu, SHA-256 danych i wersje pakietów. Nie zmieniaj reguły wyboru, nie powtarzaj wyboru na `final_test` ani `replay`.

### Model Registry oraz UI

**Jak uruchomić i sprawdzić?** Po C01 przekazanie modelu jest w artifacts/lesson7/demo/evidence.json. Registry ma alias challenger=1, champion pozostaje pusty. Wersja lokalna nie oznacza produkcyjnego wdrożenia.

**C03 · TESTED** — wersja, lineage oraz metadane zbioru i treningu

```powershell
uv run --locked python -m scripts.lineage --registry artifacts/lesson7/demo/registry --alias challenger
```

W nowym oknie po T01 pozostaw działający serwer. Adres bazy bierze się z evidence. Chroni to przed przypadkowym otwarciem nowej, pustej bazy.

**M01 · TESTED**

```powershell
$proof = Get-Content ./artifacts/lesson7/demo/evidence.json -Raw | ConvertFrom-Json
$db = "$($proof.source_batch_directory)/tracking/mlflow.db"
$registry = 'artifacts/lesson7/demo/registry/registry.db'
if (!(Test-Path $db) -or !(Test-Path $registry)) { throw 'Brak bazy eksperymentów lub rejestru' }
uv run --locked mlflow server --backend-store-uri "sqlite:///$db" --registry-store-uri "sqlite:///$registry" --host 127.0.0.1 --port 5005 --workers 1 --no-serve-artifacts
```

W terminalu sterującym wykonaj kontrole.

**M02 · TESTED** — HTTP i sześć właściwych identyfikatorów

```powershell
$ml = 'http://127.0.0.1:5005'
(Invoke-WebRequest "$ml/").StatusCode
$proof = Get-Content ./artifacts/lesson7/demo/evidence.json -Raw | ConvertFrom-Json
$summary = Get-Content "$($proof.source_batch_directory)/summary.json" -Raw | ConvertFrom-Json
$filter = @{experiment_ids=@([string]$summary.experiment_id)} | ConvertTo-Json
$runs = (Invoke-RestMethod -Method Post -Uri "$ml/api/2.0/mlflow/runs/search" -Body $filter -ContentType application/json).runs
$runs.info | Select-Object run_id,status
if ($runs.Count -ne 6 -or $proof.source_run_id -notin $runs.info.run_id) { throw 'Nie ta seria' }
$version = (Invoke-RestMethod "$ml/api/2.0/mlflow/model-versions/get?name=bank-marketing-validation&version=1").model_version
$version | Select-Object name,version,status,run_id
if ($version.run_id -ne $proof.packaging_run_id) { throw 'Inny rejestr' }
```

**M03 · TESTED** — wersja modelu i pliki eksperymentu

```powershell
$proof = Get-Content ./artifacts/lesson7/demo/evidence.json -Raw | ConvertFrom-Json
$v = (Invoke-RestMethod 'http://127.0.0.1:5005/api/2.0/mlflow/model-versions/get?name=bank-marketing-validation&version=1').model_version
$v | Select-Object name,version,status,run_id | Format-List
if ($v.run_id -ne $proof.packaging_run_id -or $v.status -ne 'READY') { throw 'Nieprawidłowa wersja' }
$uri = 'http://127.0.0.1:5005/api/2.0/mlflow/artifacts/list?run_id=' + $proof.source_run_id
(Invoke-RestMethod $uri).files.path
```

**Co zobaczysz?** Otwórz [MLflow](http://127.0.0.1:5005). W widoku Experiments wybierz eksperyment z sześcioma ukończonymi przebiegami. Porównaj average_precision i recall_yes. W wybranym runie otwórz parametry i Artifacts, w tym pipeline.joblib, metrics.json i summary.json. W Models znajdź bank-marketing-validation v1 o stanie READY. Sześć kandydatów widnieje w eksperymentach. Do rejestru trafił jeden zwycięzca. Porównuj source_run_id z ID treningu, a packaging_run_id z ID pakowania w rejestrze. Kliki w interfejsie są NOT TESTED. Odczyty przez API i strona główna mają potwierdzenie.

**Zatrzymanie i błędy.** Ctrl+C w oknie M01. Pusty eksperyment zwykle oznacza inną ścieżkę bazy albo inny katalog startowy. Wróć do bank i sprawdź C05. Jeśli istnieje już katalog demo, wykorzystaj jego poprawny dowód albo zacznij w nowym katalogu. Nie zmieniaj aliasów w UI. Ostrzeżenie o braku obsługi zadań MLflow na Windows wystąpiło również przy udanym odczycie eksperymentów i rejestru.

## 4. FastAPI

**Co to jest i po co?** Usługa ładuje model z transformacjami i zwraca prawdopodobieństwo dla danych sprzed rozmowy. Odróżnia żywotność procesu od gotowości do predykcji.

**Uruchomienie.** Użyj nowego okna po T01 bez ustawionych `BANK_MARKETING_SERVING_BUNDLE`, `BANK_MARKETING_SERVING_RECEIPT_SHA256` i `BANK_MARKETING_SERVING_ALIAS`. Polecenie wskazuje wersję 1 dokładnie z rejestru C01. Zostaw okno otwarte.

**F01 · TESTED**

```powershell
$env:BANK_MARKETING_SERVING_EVIDENCE = (Resolve-Path ./artifacts/lesson7/demo/evidence.json).Path
$env:BANK_MARKETING_SERVING_VERSION = '1'
uv run --locked uvicorn src.serving:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log --log-config configs/serving-logging.json
```

**Kontrola z terminala sterującego.**

**F02 · TESTED**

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

**F07 · TESTED**

```powershell
$api = 'http://127.0.0.1:8000'
(Invoke-WebRequest "$api/docs").StatusCode
(Invoke-WebRequest "$api/openapi.json").StatusCode
Invoke-RestMethod "$api/health/live"
Invoke-RestMethod "$api/health/ready"
```

Wynik powinien zawierać alive, ready, model bank-marketing-validation i wersję 1. Sprawdź [Swagger](http://127.0.0.1:8000/docs) oraz [OpenAPI](http://127.0.0.1:8000/openapi.json). Oczekuj HTTP 200.

**F05 · TESTED** — pierwsza predykcja, wszystkie 10 pól syntetycznych

```powershell
$payload = '{"records":[{"age_years":30,"job":"admin.","marital_status":"single","education":"university.degree","credit_default":"no","housing_loan":"no","personal_loan":"no","days_since_previous_contact":999,"previous_contacts":0,"previous_campaign_outcome":"nonexistent"}]}'
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/predict -ContentType application/json -Body $payload | ConvertTo-Json -Depth 6
```

**F06 · TESTED** — liczniki żądań po predykcji

```powershell
(Invoke-WebRequest http://127.0.0.1:8000/metrics).Content -split "\n" | Select-String '^bank_http_requests_total|^bank_http_request_duration_seconds_count'
```

**Co zobaczysz?** Odpowiedź v1 z decision_threshold=0.5, class_label=no i probability_yes około 0,05671436. Identyfikator żądania zmienia się. W metrics alias /api/v1/predict jest rejestrowany jako /v1/predict.

**Zatrzymanie i błędy.** Ctrl+C w oknie serwera. HTTP 503 na /ready pomimo /health=200 oznacza niedostępny model. Sprawdź C03 i usuń konflikt selektorów przez otwarcie nowego terminala z T01. Przy 422 wyślij dokładnie F05. Wiek i odległość od ostatniego kontaktu są liczbami całkowitymi. Nie dodawaj duration, y ani target.

## 5. RAG

**Co to jest i po co?** Asystent przeszukuje publiczne dokumenty i odpowiada z cytowaniami. Ollama obsługuje Qwen3 4B i BGE-M3. Qdrant przechowuje wektory. API projektu łączy wyszukiwanie i generowanie przez Microsoft Agent Framework. Ta ścieżka nie korzysta z modeli kampanii i nie wymaga ich rejestru.

Jeżeli pokazujesz również monitoring, pozostaw wszystkie procesy RAG włączone do zakończenia sekcji 6. Polecenia zatrzymania i alternatywne warianty pomiń przy pierwszym przejściu.

Wariant sprawdzony używa portów 21434, 6335, 16334 i 8032. W każdym nowym oknie PowerShell najpierw wykonaj T01. Pierwsze uruchomienie zaczyna się od pustego folderu wag i pustej bazy. Nie uruchamiaj dwóch wariantów naraz.

### 5.1. Ollama i pobieranie wag

**Instalacja.** Windows — pobierz [oficjalny instalator Ollama](https://docs.ollama.com/windows) i zainstaluj aplikację dla użytkownika. Instalacja systemowa ma status NOT TESTED. Na Windows po instalacji program może już działać na 11434. Pozostaw tę usługę bez zmian. Na Ubuntu można pobrać i sprawdzić [skrypt producenta](https://docs.ollama.com/linux). Wykonuj tylko w uprawnionym środowisku, gdy program nie jest zainstalowany.

**U05 · NOT TESTED** — bash na Ubuntu, wymaga programu `less`. Przejrzyj skrypt przed uruchomieniem z sudo

```bash
curl -fsSL https://ollama.com/install.sh -o install-ollama.sh
less install-ollama.sh
sudo sh install-ollama.sh
```

**Uruchomienie na oddzielnym porcie.** W nowym oknie po T01 uruchom własny serwer. Katalog ../ollama-lab musi być nowy. Istniejąca usługa na 11434 nie będzie używana.

**R01 · TESTED**

```powershell
$env:OLLAMA_HOST = '127.0.0.1:21434'
$env:OLLAMA_MODELS = (New-Item -ItemType Directory -Path ../ollama-lab).FullName
$env:OLLAMA_NO_CLOUD = '1'
ollama serve
```

**Sprawdzenie i pobranie z terminala sterującego.**

**R02 · TESTED**

```powershell
$env:OLLAMA_HOST = '127.0.0.1:21434'
ollama --version
Invoke-RestMethod http://127.0.0.1:21434/api/version
ollama list
```

**R03 · TESTED**

```powershell
$env:OLLAMA_HOST = '127.0.0.1:21434'
ollama pull bge-m3:567m
ollama pull qwen3:4b
(Invoke-RestMethod http://127.0.0.1:21434/api/tags).models | Select-Object name,digest,size | Format-List
```

**Oczekiwany wynik.** Na nowym serwerze lista początkowa jest pusta. Po pobraniu widać dwie pozycje. Porównaj pełne wartości z configs/rag.yaml.

| Model | Rola | SHA-256 manifestu |
|---|---|---|
| bge-m3:567m | Wektory, 1 157 672 605 B | `7907646426070047a77226ac3e684fbbe8410524f7b4a74d02837e43f2146bab` |
| qwen3:4b | Generowanie, 2 497 293 931 B | `359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7` |

**Błędy i zatrzymanie.** Inny digest kończy próbę. Nie zastępuj pinów wartościami lokalnymi. Jeśli polecenie wskazuje starą listę modeli, sprawdź OLLAMA_HOST w tym konkretnym oknie. Najpierw zatrzymaj API RAG, potem użyj R12 i Ctrl+C we własnym oknie R01. Przy następnym starcie użyj istniejącego katalogu zamiast tworzyć nowy.

**U12 · NOT TESTED** — kolejny start po zatrzymaniu, zamiast R01

```powershell
$env:OLLAMA_HOST = '127.0.0.1:21434'
$env:OLLAMA_MODELS = (Resolve-Path ../ollama-lab).Path
$env:OLLAMA_NO_CLOUD = '1'
ollama serve
```

### 5.2. Qdrant bez Dockera

**Co uruchamiamy?** Pełny serwer [Qdrant 1.21.0](https://github.com/qdrant/qdrant/releases/tag/v1.21.0) z oficjalnego archiwum. Natywna wersja różni się od obrazu Compose. Sprawdzenie SHA-256 dotyczy pliku wydania i nie zastępuje skanu podatności. Sam pakiet qdrant-client lub tryb Qdrant Local w pamięci nie spełnia kontraktu projektu. Kod używa QdrantClient(url=…), /healthz i wywołań REST kolekcji.

**Windows x64.** Pobierz i sprawdź archiwum w terminalu sterującym.

**Q01 · TESTED**

```powershell
$qUrl = 'https://github.com/qdrant/qdrant/releases/download/v1.21.0/qdrant-x86_64-pc-windows-msvc.zip'
if ((Test-Path ../qdrant.zip) -or (Test-Path ../qdrant-win)) { throw 'Wybierz pusty katalog nadrzędny' }
Invoke-WebRequest $qUrl -OutFile ../qdrant.zip
if ((Get-FileHash ../qdrant.zip -Algorithm SHA256).Hash -ne '204f52da70a6dc6b2efb8e28566a622c5cc5dad8b869578543d6c03c3677446a') { throw 'Nieprawidłowy SHA-256 Qdrant' }
Expand-Archive -LiteralPath ../qdrant.zip -DestinationPath ../qdrant-win
Get-ChildItem ../qdrant-win -Filter qdrant.exe -Recurse | Select-Object Name,Length
```

W nowym oknie po T01 pozostaw uruchomiony serwer. Sprawdź, czy 6335 i 16334 są wolne. Dane trafią do osobnego katalogu rozpakowanego serwera.

**Q02 · TESTED**

```powershell
Push-Location ../qdrant-win
try {
    $env:QDRANT__SERVICE__HOST = '127.0.0.1'
    $env:QDRANT__SERVICE__HTTP_PORT = '6335'
    $env:QDRANT__SERVICE__GRPC_PORT = '16334'
    $env:QDRANT__TELEMETRY_DISABLED = 'true'
    ./qdrant.exe
} finally { Pop-Location }
```

**Ubuntu x64.** Zamiast Q01 i Q02 skorzystaj z poniższego bloku w nowym PowerShell po T01. Sumę archiwum sprawdzono w metadanych wydania. Nie uruchamiano binariów linuksowych.

**U06 · NOT TESTED**

```powershell
$qUrl = 'https://github.com/qdrant/qdrant/releases/download/v1.21.0/qdrant-x86_64-unknown-linux-gnu.tar.gz'
if ((Test-Path ../qdrant.tar.gz) -or (Test-Path ../qdrant-linux)) { throw 'Katalog już istnieje' }
Invoke-WebRequest $qUrl -OutFile ../qdrant.tar.gz
if ((Get-FileHash ../qdrant.tar.gz -Algorithm SHA256).Hash -ne '77c84ab3fea38257456df2da6a3d5e0579d4d710310df3fbd2137ff671ec7438') { throw 'Błędny hash Qdrant' }
New-Item -ItemType Directory -Path ../qdrant-linux | Out-Null
tar -xzf ../qdrant.tar.gz -C ../qdrant-linux
Push-Location ../qdrant-linux
try {
    $env:QDRANT__SERVICE__HOST = '127.0.0.1'
    $env:QDRANT__SERVICE__HTTP_PORT = '6335'
    $env:QDRANT__SERVICE__GRPC_PORT = '16334'
    $env:QDRANT__TELEMETRY_DISABLED = 'true'
    ./qdrant
} finally { Pop-Location }
```

**Kontrola z terminala sterującego.**

**Q03 · TESTED**

```powershell
Invoke-RestMethod http://127.0.0.1:6335/healthz
Invoke-RestMethod http://127.0.0.1:6335/
```

**Wynik i problemy.** Healthz odpowiada, a korzeń podaje wersję 1.21.0. Brak plików statycznego panelu w archiwum Windows wywołał ostrzeżenie, ale REST działał. Gdy port jest zajęty, nie zatrzymuj cudzej bazy. Użyj innego odizolowanego środowiska. Zatrzymanie przez Ctrl+C po zamknięciu API RAG.

### 5.3. Dokumenty i indeks od zera

**Źródła.** Sekcja `documents` w [configs/rag.yaml](../configs/rag.yaml) wskazuje 14 publicznych plików Markdown w `docs` i `reports`. Nie musisz dodawać własnych dokumentów. W terminalu sterującym wykonaj R04. Utworzy w klonie plik roboczy `configs/rag_demo_21434.yaml` z innym adresem Ollamy. Skrypty dopuszczają konfiguracje z katalogu `configs`. Nowe instrukcje i README nie należą do listy źródeł indeksu. Oryginał pozostaje bez zmian. Nie publikuj pliku roboczego. Przy kolejnym starcie z tym samym plikiem pomiń R04.

**R04 · TESTED** — sprawdzenie obu pinów, liczby dokumentów, fragmentów i realnego embeddingu

```powershell
$cfg = './configs/rag_demo_21434.yaml'
if (Test-Path $cfg) { throw 'Plik istnieje. Nie nadpisuj go.' }
$yaml = Get-Content ./configs/rag.yaml -Raw -Encoding utf8
$yaml.Replace('http://127.0.0.1:11434','http://127.0.0.1:21434') | Set-Content -LiteralPath $cfg -Encoding utf8 -NoNewline
uv run --locked --extra rag python -c "from pathlib import Path; from src.rag.ingest import load_config,verify_models,snapshot,embed; c=load_config(Path('configs/rag_demo_21434.yaml')); assert c['ollama_url']=='http://127.0.0.1:21434'; verify_models(c); v,parts=snapshot(c); print('documents',len(c['documents']),'chunks',len(parts),'dimension',len(embed(c,['Kontrola wymiaru'])[0]),'collection','bank_rag_'+v)"
```

**R05 tworzy indeks.** Skrypt czyta źródła, dzieli je na fragmenty, oblicza embeddingi, tworzy kolekcję o nazwie zależnej od treści i konfiguracji, zapisuje punkty i sprawdza ich liczbę.

**R05 · TESTED**

```powershell
uv run --locked --extra rag python -m scripts.rag_index --config configs/rag_demo_21434.yaml
```

**R06 · TESTED** — kontrola kolekcji bez ponownego generowania wektorów

```powershell
$collection = uv run --locked --extra rag python -c "from pathlib import Path; from src.rag.ingest import load_config,snapshot; print('bank_rag_'+snapshot(load_config(Path('configs/rag_demo_21434.yaml')))[0])"
$indexUrl = "http://127.0.0.1:6335/collections/$collection"
$index = (Invoke-RestMethod $indexUrl).result
$count = (Invoke-RestMethod -Method Post -Uri "$indexUrl/points/count" -ContentType application/json -Body '{"exact":true}').result.count
$index.status
$index.config.params.vectors.size
$count
if ($count -ne 73 -or $index.config.params.vectors.size -ne 1024 -or $index.status -ne 'green') { throw 'Sprawdź wersję i stan indeksu' }
```

**Co zobaczysz?** W badanej wersji otrzymano 14 dokumentów, 73 fragmenty, 1024 wymiary, status `green` i 73 punkty. R06 wylicza nazwę kolekcji z konfiguracji i treści. Po zmianie źródeł liczba fragmentów może się zmienić. Przy rozbieżności z R06 porównaj R04, wynik R05 i wersję plików. Nie uznawaj niezgodnego indeksu za poprawny.

**Kiedy powtarzać?** Raz dla danej wersji dokumentów, ustawień i pustego magazynu. Po zwykłym restarcie z zachowanym storage najpierw wykonaj R06. Po zmianie dokumentu, modelu embeddingów, konfiguracji lub sposobu dzielenia, po utracie storage albo błędzie liczby punktów sprawdź przyczynę i odbuduj przez R05. Obraz z compose.rag.yaml używa tmpfs, więc po zatrzymaniu kontenera potrzebna jest odbudowa. Nie kasuj wcześniej istniejących kolekcji. Indeksowanie kończy się samo.

### 5.4. Serwer odpowiedzi i cytowania

W nowym oknie po T01 uruchom usługę z **tą samą konfiguracją** co indeks. Skrypt serve_rag_candidate obsługuje jawny plik. W tym pokazie prompt pozostaje rag_v25.

**R07 · TESTED**

```powershell
uv run --locked --extra rag python -m scripts.serve_rag_candidate --config configs/rag_demo_21434.yaml --port 8032
```

W terminalu kontrolnym wykonaj poniższe kroki.

**R08 · TESTED**

```powershell
$rag = 'http://127.0.0.1:8032'
Invoke-RestMethod "$rag/health/live"
Invoke-RestMethod "$rag/health/ready" | ConvertTo-Json -Depth 5
```

Oczekuj statusu ready i czterech wartości true dla qdrant, ollama, index i models. Samo live nie potwierdza dostępności wyszukiwania.

**R09 · TESTED** — rzeczywiste pytanie przez API, limit oczekiwania 300 s

```powershell
$q = @{question='W demonstracji kampanii co oznacza wartość pdays=999 i jak ją interpretować?'} | ConvertTo-Json
$a = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8032/api/v1/ask -Body $q -ContentType 'application/json; charset=utf-8' -TimeoutSec 300
$a | Select-Object answer,abstained,index_version,prompt_version,embedding_version,generation_version,latency_seconds | Format-List
$a.citations | Select-Object source_path,section,quote,document_hash | Format-List
if ($a.abstained -or !$a.citations) { throw 'Brak odpowiedzi z cytowaniem' }
```

**R10 · TESTED** — sprawdzenie źródeł i liczników odpowiedzi

```powershell
Get-FileHash -LiteralPath ./docs/DATA_CARD.md,./docs/LEAKAGE.md,./docs/API_CONTRACT.md -Algorithm SHA256 | Format-List Path,Hash
(Invoke-WebRequest http://127.0.0.1:8032/docs).StatusCode
(Invoke-WebRequest http://127.0.0.1:8032/metrics).Content -split "\n" | Select-String '^bank_rag_answers_total|^bank_rag_dependency_up'
```

**R11 · TESTED** — bieżące wykorzystanie modeli po pytaniu

```powershell
$env:OLLAMA_HOST = '127.0.0.1:21434'
ollama ps
```

**Co zobaczysz?** Odpowiedź z próby prawidłowo wyjaśniła, że pdays=999 oznacza brak poprzedniego kontaktu. Zawierała też zbędne szczegóły. Pole abstained miało wartość false. Trzy cytowania wskazały docs/DATA_CARD.md, docs/LEAKAGE.md i docs/API_CONTRACT.md. Sumy dokumentów z R10 zgadzały się z document_hash. Zestaw cytowań może się zmieniać. Porównaj również samą treść quote ze wskazaną sekcją dokumentu.

**Ograniczenie.** Jedno pytanie zajęło **81,4 s** po uruchomieniu z nowymi wagami. To więcej niż 30 s przewidziane w konfiguracji dla p95. Jedna obserwacja nie wyznacza p95 ani ogólnej jakości RAG. Dotyczy konfiguracji `rag_v25`. Historyczny wynik DEV20 dla `rag_v32` pochodzi z osobnej próby.

**Błędy.** Przy 503 na /health/ready sprawdź R02, Q03, sumy SHA-256 z R03 oraz R06. Przy odmowie sprawdź abstained, cytowania i źródła. Nie obniżaj wymagań. Przy długim oczekiwaniu sprawdź R11 i pamięć GPU. Nie powtarzaj zapytań w pętli. Jeśli chcesz przejść do monitoringu, pozostaw R07, Q02 i R01 włączone.

**Po demonstracji** wróć do tych czynności. Zatrzymaj R07 przez Ctrl+C, następnie wykonaj R12 w terminalu kontrolnym.

**R12 · TESTED** — zwalnia tylko modele własnej instancji na 21434

```powershell
$env:OLLAMA_HOST = '127.0.0.1:21434'
ollama stop qwen3:4b
ollama stop bge-m3:567m
ollama ps
```

Na końcu zamknij własne R01 i Q02 przez Ctrl+C.

### 5.5. Alternatywa z domyślną konfiguracją repozytorium

To osobny wariant dla nowego, własnego serwera na 11434 bez wcześniejszych danych. Nie łącz go z konfiguracją 21434. Qdrant wciąż działa na 6335. W tej próbie port 11434 należał do zastanej usługi, dlatego tej ścieżki nie wykonano.

**U16 · NOT TESTED** — tylko na wolnym porcie i czystym koncie, pomiń jeśli własna Ollama już działa

```powershell
$env:OLLAMA_HOST = '127.0.0.1:11434'
ollama serve
```

**U11 · NOT TESTED** — w kolejnym terminalu po T01

```powershell
$env:OLLAMA_HOST = '127.0.0.1:11434'
ollama pull bge-m3:567m
ollama pull qwen3:4b
uv run --locked --extra rag python -c "from src.rag.ingest import verify_models,load_config; verify_models(load_config())"
```

**U10 · NOT TESTED** — indeks domyślny i serwer domyślny zamiast R04–R07

```powershell
uv run --locked --extra rag python -m scripts.rag_index
uv run --locked --extra rag python -m uvicorn src.rag.api:create_app --factory --host 127.0.0.1 --port 8032 --no-access-log --log-config configs/serving-logging.json
```

Sprawdź gotowość i odpowiedź jak w R08–R09. Po demonstracji zakończ wyłącznie własne procesy. R12 jest przeznaczone tylko dla portu 21434.

## 6. Monitoring

**Co to jest i po co?** Endpointy /metrics zwracają liczniki aplikacji. Prometheus cyklicznie je odczytuje i ocenia reguły. Do demonstracji obu celów pozostaw uruchomione F01 oraz R07. Jeżeli je zatrzymałeś, najpierw uruchom je ponownie wraz z ich zależnościami.

**Różnica adresów ma znaczenie.** Plik configs/prometheus/prometheus.yaml zakłada kontenerowe api:8000, plik /etc/prometheus/rules.yaml i host.docker.internal:8034 dla RAG. Serwer RAG tej instrukcji słucha na 8032. Nazwa host.docker.internal nie jest gwarantowana na samodzielnym Engine Linux. P03 zapisuje oddzielny plik ../prom-native.yml z adresami 127.0.0.1:8000 i 127.0.0.1:8032. Wskazuje ten sam plik reguł. Nie zmienia progów, interwałów ani źródeł.

### Windows • pierwsze uruchomienie

Użyj oficjalnego [wydania Prometheusa 3.17.0](https://github.com/prometheus/prometheus/releases/tag/v3.17.0). Archiwum zawiera również promtool. W terminalu kontrolnym wykonaj P01–P03.

**P01 · TESTED**

```powershell
$pUrl = 'https://github.com/prometheus/prometheus/releases/download/v3.17.0/prometheus-3.17.0.windows-amd64.zip'
if ((Test-Path ../prom.zip) -or (Test-Path ../prom-win)) { throw 'Wybierz pusty katalog nadrzędny' }
Invoke-WebRequest $pUrl -OutFile ../prom.zip
if ((Get-FileHash ../prom.zip -Algorithm SHA256).Hash -ne '855e5b8faef5b332da9ee49dd18cb14eaa8e215cdccf0a7e54c3f24cec39f3d9') { throw 'Nieprawidłowy SHA-256 Prometheusa' }
Expand-Archive -LiteralPath ../prom.zip -DestinationPath ../prom-win
Get-ChildItem ../prom-win -Filter *.exe -Recurse | Select-Object Name,Length
```

**P02 · TESTED** — sprawdzenie reguł i ich testów na danych testowych

```powershell
$prom = (Resolve-Path ../prom-win/prometheus-3.17.0.windows-amd64).Path
& "$prom/promtool.exe" --version
& "$prom/promtool.exe" check rules ./configs/prometheus/rules.yaml
& "$prom/promtool.exe" test rules ./configs/prometheus/rules.test.yaml
```

**P03 · TESTED** — osobna konfiguracja do natywnych procesów

```powershell
uv run --locked python -c "from pathlib import Path; import yaml; p=Path('configs/prometheus'); c=yaml.safe_load((p/'prometheus.yaml').read_text(encoding='utf8')); c['rule_files']=[(p/'rules.yaml').resolve().as_posix()]; jobs={j['job_name']:j for j in c['scrape_configs']}; jobs['bank-api']['static_configs'][0]['targets']=['127.0.0.1:8000']; jobs['bank-rag']['static_configs'][0]['targets']=['127.0.0.1:8032']; f=Path('../prom-native.yml').open('x',encoding='utf8'); yaml.safe_dump(c,f); f.close()"
$prom = (Resolve-Path ../prom-win/prometheus-3.17.0.windows-amd64).Path
& "$prom/promtool.exe" check config ../prom-native.yml
```

W osobnym terminalu po T01 pozostaw włączony serwer. Dane pomiarowe pozostają obok klonu. Przy kolejnym starcie wystarczy P04, o ile położenie reguł i adresy są bez zmian.

**P04 · TESTED**

```powershell
$prom = (Resolve-Path ../prom-win/prometheus-3.17.0.windows-amd64).Path
& "$prom/prometheus.exe" --config.file=../prom-native.yml --storage.tsdb.path=../prom-data --web.listen-address=127.0.0.1:9091 --storage.tsdb.retention.time=24h
```

### Ubuntu x64

Zamiast P01–P04 użyj poniższego bloku w nowym PowerShell po T01. Wykonaj go raz. Po ponownym otwarciu okna użyj T01 i dwóch ostatnich linii U07, jeśli konfiguracja i położenie plików nie zmieniły się.

**U07 · NOT TESTED**

```powershell
$pUrl = 'https://github.com/prometheus/prometheus/releases/download/v3.17.0/prometheus-3.17.0.linux-amd64.tar.gz'
if ((Test-Path ../prom.tar.gz) -or (Test-Path ../prom-linux)) { throw 'Katalog już istnieje' }
Invoke-WebRequest $pUrl -OutFile ../prom.tar.gz
if ((Get-FileHash ../prom.tar.gz -Algorithm SHA256).Hash -ne '9a73a05033c76ccec9dba2285eabdd897d347186908fa79417356f915fdb9427') { throw 'Błędny hash Prometheusa' }
New-Item -ItemType Directory -Path ../prom-linux | Out-Null
tar -xzf ../prom.tar.gz -C ../prom-linux
$prom = (Resolve-Path ../prom-linux/prometheus-3.17.0.linux-amd64).Path
& "$prom/promtool" --version
& "$prom/promtool" check rules ./configs/prometheus/rules.yaml
& "$prom/promtool" test rules ./configs/prometheus/rules.test.yaml
uv run --locked python -c "from pathlib import Path; import yaml; p=Path('configs/prometheus'); c=yaml.safe_load((p/'prometheus.yaml').read_text(encoding='utf8')); c['rule_files']=[(p/'rules.yaml').resolve().as_posix()]; jobs={j['job_name']:j for j in c['scrape_configs']}; jobs['bank-api']['static_configs'][0]['targets']=['127.0.0.1:8000']; jobs['bank-rag']['static_configs'][0]['targets']=['127.0.0.1:8032']; f=Path('../prom-native.yml').open('x',encoding='utf8'); yaml.safe_dump(c,f); f.close()"
$prom = (Resolve-Path ../prom-linux/prometheus-3.17.0.linux-amd64).Path
& "$prom/promtool" check config ../prom-native.yml
$prom = (Resolve-Path ../prom-linux/prometheus-3.17.0.linux-amd64).Path
& "$prom/prometheus" --config.file=../prom-native.yml --storage.tsdb.path=../prom-data --web.listen-address=127.0.0.1:9091 --storage.tsdb.retention.time=24h
```

### Sprawdzenie i odczyt

Odczekaj co najmniej dwa odczyty po 5 s. W terminalu sterującym wykonaj P07, następnie P06. Aby zobaczyć przyrost liczników, możesz wysłać predykcję F05 i pytanie R09.

**P07 · TESTED**

```powershell
$promUrl = 'http://127.0.0.1:9091'
$targets = (Invoke-RestMethod "$promUrl/api/v1/targets").data.activeTargets
$targets | Select-Object scrapeUrl,health,lastError | Format-Table
$rules = (Invoke-RestMethod "$promUrl/api/v1/rules").data.groups.rules
$rules | Select-Object name,state,health | Format-Table
$alerts = (Invoke-RestMethod "$promUrl/api/v1/alerts").data.alerts
"Aktywne alerty: $(@($alerts).Count)"
if ($targets.Count -ne 2 -or $targets.health -contains 'down' -or $rules.Count -ne 11) { throw 'Sprawdź targets i rules' }
```

**P06 · TESTED**

```powershell
$p = 'http://127.0.0.1:9091'
foreach ($page in '/targets','/alerts','/rules','/query') {
    "$page $((Invoke-WebRequest "$p$page").StatusCode)"
}
$expression = [uri]::EscapeDataString('sum by (job,route,status) (bank_http_requests_total)')
(Invoke-RestMethod "$p/api/v1/query?query=$expression").data.result | ConvertTo-Json -Depth 6
```

**Wynik próby.** Statusy HTTP dla /targets, /alerts, /rules i /query wynosiły 200. Oba cele UP. Promtool potwierdził 11 reguł i pozytywny wynik pliku rules.test.yaml. Osiem reguł alertowych było nieaktywnych, trzy reguły zapisujące wyliczały szeregi. Zero aktywnych alertów w chwili odczytu. Bez wymuszania awarii. To nie jest pomiar SLO.

| Widok | Co pokazać |
|---|---|
| [Targets](http://127.0.0.1:9091/targets) | bank-api i bank-rag, ostatni odczyt i błędy |
| [Query](http://127.0.0.1:9091/query) | Wpisz `up` i wybierz wykres. W API weryfikacji oba wyniki wyniosły 1. |
| [Query](http://127.0.0.1:9091/query) | `sum by (job,route,status) (bank_http_requests_total)` zwraca liczbę wywołań. Kwerenda sprawdzona przez HTTP. |
| [Rules](http://127.0.0.1:9091/rules) i [Alerts](http://127.0.0.1:9091/alerts) | Sprawdź stan reguł np. BankPredictionErrors, BankDataDrift i BankRAGSlow. |
| [Raport historyczny](https://github.com/balickanatalka/Bank-marketing-mlops/blob/72e4aed8c58ee3dd502710a5e7259984f65fb5f3/reports/lesson11_monitoring.pl.md) | Zapis wcześniejszej demonstracji z incydentem, bez powtarzania jej w tym pokazie |

Brak usługi Grafana w dostarczonych plikach Compose. Do pokazu użyj interfejsu Prometheusa. Klikanie w przeglądarce ma status NOT TESTED. Samo odpytywanie API nie generuje etykiet kampanii, raportów dryfu ani potwierdzonego p95. Dane opisujące przebieg bez awarii są dostępne po stronie Prometheusa.

**Zatrzymanie i błędy.** Ctrl+C w oknie P04. Jeżeli cel jest DOWN, sprawdź adres i odpowiedź F06 lub R10. Nie uruchamiaj wersji kontenerowej równocześnie na 9091. Przy braku danych sprawdź kolejność startu i czas ostatniego odczytu. Nie usuwaj istniejącej bazy TSDB.

## 7. Blue Green i SHADOW

### Dwa natywne procesy

**Co to jest i po co?** Dwa lokalne modele demonstrują porównanie wersji. BLUE v1 to logistic z C=1, GREEN v2 to logistic_balanced z C=0,25. Oba powstały z generatora 320 rekordów. Ich AP nie służy do porównania z UCI.

**Przygotowanie.** Wykonaj raz w terminalu sterującym i zachowaj zwrócony oryginalny evidence_sha256 poza pakietem. Nazwa katalogu ma być nowa. Przygotowanie i weryfikacja nie promują modelu.

**G01 · TESTED**

```powershell
$slots = uv run --locked python -B -m scripts.prepare_lesson10 --output artifacts/lesson10/demo | ConvertFrom-Json
$slots | ConvertTo-Json -Depth 6
uv run --locked python -B -m scripts.prepare_lesson10 --verify $slots.evidence --expected-sha256 $slots.evidence_sha256
```

Oczekuj statusu PASS, wersji 1 i 2, pustych aliasów oraz deployed=false. Oba modele w tej próbie miały AP i recall 1,0 na 48 syntetycznych rekordach walidacyjnych. To cecha tej próbki. Gdy utracisz zmienną slots, skorzystaj z zapisanej wartości, bez wyprowadzania nowej kotwicy z niesprawdzonego pliku.

**U18 · NOT TESTED** — tylko przy powrocie do wcześniej przygotowanej własnej sesji

```powershell
$slots = [pscustomobject]@{
  evidence = 'artifacts/lesson10/demo/evidence.json'
  evidence_sha256 = Read-Host 'Oryginalny SHA-256 z G01'
}
uv run --locked python -B -m scripts.prepare_lesson10 --verify $slots.evidence --expected-sha256 $slots.evidence_sha256
```

**Uruchomienie.** Otwórz dwa nowe okna i w każdym wykonaj T01. Zmienne `BANK_MARKETING_SERVING_EVIDENCE`, `BANK_MARKETING_SERVING_ALIAS` i `BANK_MARKETING_SERVING_VERSION` muszą być w nich nieustawione. Każde uruchamia własny pakiet zweryfikowany w G01. Porty 18021 i 18022 są dobrane do tej próby, nie są portami slotów Compose.

**G02 · TESTED** — okno BLUE

```powershell
$slot = 'blue'
$demo = Get-Content ./artifacts/lesson10/demo/evidence.json -Raw | ConvertFrom-Json
$env:BANK_MARKETING_SERVING_BUNDLE = (Resolve-Path "./artifacts/lesson10/demo/workspace/$($demo.models.$slot.bundle)").Path
$env:BANK_MARKETING_SERVING_RECEIPT_SHA256 = $demo.models.$slot.receipt_sha256
uv run --locked uvicorn src.serving:create_app --factory --host 127.0.0.1 --port 18021 --no-access-log --log-config configs/serving-logging.json
```

**G03 · TESTED** — okno GREEN

```powershell
$slot = 'green'
$demo = Get-Content ./artifacts/lesson10/demo/evidence.json -Raw | ConvertFrom-Json
$env:BANK_MARKETING_SERVING_BUNDLE = (Resolve-Path "./artifacts/lesson10/demo/workspace/$($demo.models.$slot.bundle)").Path
$env:BANK_MARKETING_SERVING_RECEIPT_SHA256 = $demo.models.$slot.receipt_sha256
uv run --locked uvicorn src.serving:create_app --factory --host 127.0.0.1 --port 18022 --no-access-log --log-config configs/serving-logging.json
```

**Kontrola.** W terminalu sterującym wyślij to samo syntetyczne wejście do obu procesów.

**G04 · TESTED**

```powershell
$payload = '{"records":[{"age_years":30,"job":"admin.","marital_status":"single","education":"university.degree","credit_default":"no","housing_loan":"no","personal_loan":"no","days_since_previous_contact":999,"previous_contacts":0,"previous_campaign_outcome":"nonexistent"}]}'
foreach ($port in 18021,18022) {
    $baseUrl = "http://127.0.0.1:$port"
    Invoke-RestMethod "$baseUrl/ready"
    $r = Invoke-RestMethod -Method Post -Uri "$baseUrl/v1/predict" -ContentType application/json -Body $payload
    $r | ConvertTo-Json -Depth 5
}
$demo = Get-Content ./artifacts/lesson10/demo/evidence.json -Raw | ConvertFrom-Json
$demo.models.blue.candidate
$demo.models.green.candidate
uv run --locked python -c "from pathlib import Path; from src.registry import LocalRegistry; print('aliases',LocalRegistry(Path('artifacts/lesson10/demo/workspace/registry'),name='bank-marketing-lesson10-demo').aliases())"
```

| Usługa | model_name | Wersja | probability_yes | Decyzja |
|---|---|---:|---:|---|
| UCI na 8000 | bank-marketing-validation | 1 | 0,05671436 | no |
| BLUE na 18021 | bank-marketing-lesson10-demo | 1 | 0,00840900 | no |
| GREEN na 18022 | bank-marketing-lesson10-demo | 2 | 0,02443149 | no |

Sama liczba 1 nie identyfikuje modelu. Różnią się nazwy, pochodzenie i pakiety. W świeżym rejestrze syntetycznym G04 zwraca aliases {}. W rejestrze UCI C04 pokazuje challenger=1. Żaden z tych wyników nie potwierdza czynnej promocji.

**Zatrzymanie i błędy.** Ctrl+C osobno w G02 i G03. Przy 503 sprawdź receipt i czy do okna nie przeniesiono zmiennych rejestru FastAPI UCI. Przy zajętym porcie wybierz wolny w nowej sesji i stosuj go konsekwentnie też w G04. Zmiana numeru portu byłaby nowym, niesprawdzonym wariantem.

### SHADOW i wcześniejsze wycofanie

**Jak działa?** Router wysyła żądanie do BLUE i ograniczoną kopię do GREEN. Klient dostaje odpowiedź BLUE. W scripts/shadow_router.py transport łączy się z nazwami blue i green na porcie 8000 wewnątrz sieci Compose. Wysłanie dwóch zapytań G04 nie uruchamia tego routera.

**Jak sprawdzić bez kontenerów?** Ten test wykonuje logikę routera w izolacji, z kontrolowanym transportem testowym. Weryfikuje zachowanie odpowiedzi i identyfikatora żądania BLUE. Nie zmienia aktywnej wersji. Kończy się sam.

**G05 · TESTED**

```powershell
uv run --locked --extra rag pytest -q tests/test_shadow_router.py::test_blue_response_and_request_id_survive_blocked_green_with_same_input
```

**Co zobaczysz?** Jeden zaliczony test. Rzeczywisty router i jego zatrzymanie opisuje kolejność X08 → X09 → X13 → X10 w sekcji 8. Przy niedostępnym archiwum OCI nie próbuj podstawiać dwóch natywnych adresów za sieć Compose.

**Historyczny rollback.** Pokaż [sekcję 8 raportu](PROJECT_REPORT.pl.md#8-wdrożenie-i-wycofanie) i [politykę wycofania](../configs/lesson10_rollback.yaml). Wynik L01 potwierdza jedynie odczyt raportu.

**L01 · TESTED**

```powershell
Select-String -LiteralPath ./docs/PROJECT_REPORT.pl.md -Pattern '200/200','2,609','zamiast 6','zamiast sześciu','generację 5' -Encoding utf8
```

Kwalifikacja objęła 200/200 par. Trzy HTTP 503 doprowadziły do powrotu do BLUE v1 w 2,609 s. Odnotowano champion=1 i challenger=2 w tamtej sesji. Mechanizm zadziałał, procedura zakończyła się FAIL, ponieważ wykonano 7 bezpośrednich predykcji zamiast 6. Ten pokaz nie wywołuje promocji, rollbacku ani awarii. Nie uruchamiaj kontrolera na podstawie historycznych plików stanu.

## 8. Docker

**Co faktycznie robi Compose?** Domyślny plik uruchamia tylko **FastAPI**. Nie uruchamia MLflow, rejestru, treningu, Ollamy, indeksowania, API RAG ani monitoringu. Służy do wczytania wyeksportowanego, sprawdzonego pakietu UCI.

| Konfiguracja | Usługi i wejścia |
|---|---|
| compose.yaml | api na 127.0.0.1:8000. Wymaga katalogu bundle i zaufanego SHA-256 receipt. |
| compose.rag.yaml | Tylko qdrant, 6335 na hoście do 6333 w kontenerze. Indeks jest w tmpfs. |
| compose.monitoring.yaml | Syntetyczne api na 8011 i prometheus na 9091. Potrzebne obrazy, pakiet, receipt i katalog raportów. |
| compose.demo.yaml | Wewnętrzne usługi blue i green oraz probe w profilu tools. |
| compose.demo.shadow.yaml | Router i probe korzystają z odrębnej, zweryfikowanej sieci slotów. |
| compose.demo.promotion.yaml | Osobny release-router i probe. Wymaga stanu wydania, nie należy do tej demonstracji. |

**Granica bezpieczeństwa.** Wyniki security_dev, security_runtime i security_image badanego SHA są FAIL. Nie wykonuj poleceń X na współdzielonym Docker Engine. Do późniejszego testu potrzebna jest dedykowana odizolowana VM bez sekretów oraz poprawione i dopuszczone zależności i obrazy. Dla nowej wersji ponownie sprawdź źródła, pełne CI i skany z zachowaniem progów. Nie wyłączaj skanerów. Polecenia X dokumentują procedurę warunkową na przyszły test, nie stanowią dowodu sukcesu. Do bieżącej obrony wybierz sekcje 2–7. Nie trzeba instalować Dockera, jeśli rezygnujesz z tej sekcji.

### 8.1. Instalacja narzędzi i przygotowanie pakietu

**Windows 11.** Na przeznaczonej do testów maszynie z wirtualizacją skorzystaj z [Docker Desktop](https://docs.docker.com/desktop/setup/install/windows-install/) z backendem WSL 2 i kontenerami Linux. Instalacja może wymagać restartu. Pomiń ją na komputerze z już skonfigurowanym Engine.

**U09 · NOT TESTED** — instalacja na nowym Windows

```powershell
winget install --exact --id Docker.DockerDesktop
```

**Ubuntu 24.04 amd64.** Przykład wyłącznie dla nowej VM, bez istniejącego repozytorium i instalacji Docker. Zastosuj [instrukcję producenta](https://docs.docker.com/engine/install/ubuntu/) oraz lokalne zasady dostępu do Engine. Nie otwieraj gniazda publicznie i nie zmieniaj jego praw. Po instalacji wróć do PowerShell 7.

**U08 · NOT TESTED** — bash, instalacja zmienia system maszyny testowej

```bash
sudo apt-get update
sudo apt-get install -y ca-certificates curl
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
printf '%s\n' 'Types: deb' 'URIs: https://download.docker.com/linux/ubuntu' 'Suites: noble' 'Components: stable' 'Architectures: amd64' 'Signed-By: /etc/apt/keyrings/docker.asc' | sudo tee /etc/apt/sources.list.d/docker.sources
sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
```

**Co sprawdzono bez Engine?** W terminalu kontrolnym po C01 i w katalogu bank sprawdź klientów oraz wyeksportuj pakiet do nowego folderu. Te komendy nie uruchamiają kontenerów.

**D01 · TESTED**

```powershell
docker --version
docker compose version
docker buildx version
```

**D02 · TESTED**

```powershell
$receipt = (uv run --locked python -m src.serving_bundle --evidence artifacts/lesson7/demo/evidence.json --version 1 --output artifacts/uci-bundle).Trim()
if ($receipt -notmatch '^[0-9a-f]{64}$') { throw 'Brak SHA-256 receipt' }
$env:BANK_MARKETING_SERVING_RECEIPT_SHA256 = $receipt
$env:BANK_MARKETING_BUNDLE_DIR = (Resolve-Path ./artifacts/uci-bundle).Path
docker compose -f compose.yaml config --services
docker compose -f compose.rag.yaml config --services
```

Wynikiem są dwie osobne listy usług, odpowiednio api i qdrant. W artifacts/uci-bundle pojawiają się receipt.json, ml-bom.json i pakiet modelu. Zmienna receipt zawiera oryginalną kotwicę. Zachowaj jej wartość osobno.

**U17 · NOT TESTED** — wypisanie zmiennej po D02

```powershell
$receipt
```

**U14 · NOT TESTED** — tylko przy powrocie do własnego eksportu w innym terminalu

```powershell
$env:BANK_MARKETING_SERVING_RECEIPT_SHA256 = Read-Host 'Zaufany SHA-256 z eksportu D02'
$env:BANK_MARKETING_BUNDLE_DIR = (Resolve-Path ./artifacts/uci-bundle).Path
if ((Get-FileHash ./artifacts/uci-bundle/receipt.json -Algorithm SHA256).Hash -ne $env:BANK_MARKETING_SERVING_RECEIPT_SHA256) { throw 'Nieprawidłowy receipt' }
```

**Błędy.** Brak wartości BANK_MARKETING_BUNDLE_DIR lub BANK_MARKETING_SERVING_RECEIPT_SHA256 spowoduje odrzucenie Compose już podczas renderowania. Nie twórz pustego pliku i nie zastępuj nieznanego hasha sumą z podejrzanego pakietu. Jeśli eksport już istnieje, wybierz nową kopię lub przywróć zmienne z zachowanego dowodu.

### 8.2. Jak uzyskać własny image.oci.tar

**Po co?** Skrypt slotów sprawdza bajty obrazu, digest indeksu, platformę, SBOM SPDX oraz pochodzenie SLSA. Historyczna ścieżka z docs/LESSON10_STAGE2.pl.md nie istnieje w świeżym klonie. Akcja CI przekazuje pliki JSON, XML i TXT, a nie lokalny tar. Nie trzeba pobierać archiwum z komputera autorki.

**Warunki przed budową.** Dopiero po przygotowaniu bezpiecznego środowiska użyj świeżej VM z Engine Linux na amd64, lokalnym połączeniem unix lub npipe, magazynem obrazów containerd i Buildx obsługującym atestacje. [Wymagania Docker](https://docs.docker.com/build/metadata/attestations/) oraz [schemat SLSA v1](https://docs.docker.com/build/metadata/attestations/slsa-provenance/) wyjaśniają potrzebę zachowania indeksu. Nie nadpisuj istniejącego tagu. W terminalu sterującym po T01, C01, D02 i G01 sprawdź kontekst.

**X01 · BLOCKED**

```powershell
docker version
docker context show
docker info --format '{{.OSType}} {{.Architecture}} {{json .DriverStatus}}'
docker buildx ls
docker image ls --quiet bank-marketing-api:dev
```

**Oczekuj** właściwej dedykowanej maszyny i wolnego tagu. Przy braku potwierdzenia zakończ procedurę.

**Budowa lokalna bez publikacji.** Polecenia opierają się na .github/actions/check-image/action.yml. Używają tagu dev wymaganego przez compose.yaml. Archiwum powstaje przez docker image save. Zachowaj metadane Buildx i digest. Nie używaj docker export, który zapisuje system plików kontenera.

**X02 · BLOCKED**

```powershell
$oci = 'artifacts/oci-demo'
New-Item -ItemType Directory -Path $oci -ErrorAction Stop | Out-Null
if (docker image ls -q bank-marketing-api:dev) { throw 'Tag zajęty. Użyj świeżej VM' }
docker buildx build --platform linux/amd64 --sbom=true --provenance=mode=min,version=v1 --load --metadata-file "$oci/build.json" --tag bank-marketing-api:dev .
$imageIndex = (Get-Content "$oci/build.json" -Raw | ConvertFrom-Json).'containerimage.digest'
if ($imageIndex -notmatch '^sha256:[0-9a-f]{64}$') { throw 'Brak digestu indeksu' }
if ((docker image inspect bank-marketing-api:dev --format '{{.Descriptor.digest}}') -ne $imageIndex) { throw 'Inny digest w magazynie obrazu' }
$apiId = docker image inspect bank-marketing-api:dev --format '{{.Id}}'
$archive = "$oci/image.oci.tar"
docker image save bank-marketing-api:dev --output $archive
uv run --locked python -m scripts.verify_image_evidence --archive $archive --digest $imageIndex
Get-FileHash $archive -Algorithm SHA256
$imageIndex
```

**Kontrola przed uruchomieniem.** W środowisku Linux amd64 użyj [Syft 1.57.2](https://github.com/anchore/syft/releases/tag/v1.57.2) i [Trivy 0.76.2](https://github.com/aquasecurity/trivy/releases/tag/v0.76.2) zgodnych z akcją. Weryfikator wymaga konkretnej wersji Syft. Zapewnij aktualną bazę skanera. Kontrola archiwum nie zastępuje pozostałych bramek CI.

**X03 · BLOCKED**

```powershell
syft "oci-archive:$archive" -o "cyclonedx-json=$oci/sbom.cdx.json"
uv run --locked python -m scripts.verify_image_evidence --archive $archive --digest $imageIndex --cyclonedx "$oci/sbom.cdx.json"
trivy image --input $archive --scanners vuln --severity HIGH,CRITICAL --exit-code 1 --format json --output "$oci/trivy.json"
```

**Co zobaczysz?** W artifacts/oci-demo powinny powstać build.json, image.oci.tar, sbom.cdx.json i trivy.json. Digest indeksu Buildx musi odpowiadać Descriptor.digest i zweryfikowanemu indeksowi. Lokalne image ID, SHA-256 całego tar, digest platformy oraz digest indeksu są odrębnymi identyfikatorami. Nie stosuj ich zamiennie.

**Przy błędzie zatrzymaj procedurę.** Przy utracie atestacji sprawdź magazyn containerd i Buildx w dedykowanej VM. Przy błędach apt w Dockerfile sprawdź dostępność przypiętych wersji pakietów bazowych. Zmiana Dockerfile wymaga osobnego przeglądu i powtórzenia kontroli. Jeżeli raport Trivy zawiera HIGH lub CRITICAL, któraś bramka nie przeszła, brak skanu albo jego zakres nie obejmuje tego obrazu, **nie przechodź do startu**.

### 8.3. API UCI w Compose

**Wymagania.** Wolny port 8000, zakończ F01. W tej samej sesji potrzebujesz zmiennych D02, X02 i pozytywnej weryfikacji dokładnie tego obrazu. Usługa używa pakietu w trybie tylko do odczytu. Do działania wystarczy pakiet z D02.

**X04 · BLOCKED** — start bez budowania i pobierania w tle, healthcheck oraz logi

```powershell
if ((docker image inspect bank-marketing-api:dev --format '{{.Descriptor.digest}}') -ne $imageIndex) { throw 'Inny obraz niż sprawdzony' }
$project = 'bm-api-' + [guid]::NewGuid().ToString('N').Substring(0,8)
docker compose -p $project -f compose.yaml config --quiet
docker compose -p $project -f compose.yaml up -d --no-build --pull never --wait --wait-timeout 180
docker compose -p $project -f compose.yaml ps
$cid = docker compose -p $project -f compose.yaml ps -q api
docker inspect --format '{{.State.Health.Status}}' $cid
docker compose -p $project -f compose.yaml logs --tail 40 api
Invoke-RestMethod http://127.0.0.1:8000/health/ready
Invoke-RestMethod http://127.0.0.1:8000/model-info
```

**Kontrola.** Oczekuj healthy, /health/ready HTTP 200 oraz modelu bank-marketing-validation v1. Wykonaj F05 pod tym samym adresem. Wynik F05 dla kontenera pozostaje BLOCKED. Przy 503 sprawdź logi, dostęp do katalogu i zgodność receipt. Po rozpoznaniu błędu nie kontynuuj testów kolejnych usług na niedopuszczonym obrazie.

**X05 · BLOCKED** — zatrzymanie wyłącznie własnego projektu

```powershell
docker compose -p $project -f compose.yaml stop
```

### 8.4. Qdrant w Compose

To alternatywa dla Q02. Obraz w compose.rag.yaml wymaga osobnego skanu i dopuszczenia. Nie używaj równocześnie Qdrant natywnego i kontenerowego na 6335.

**X06 · BLOCKED**

```powershell
$ragProject = 'bm-rag-' + [guid]::NewGuid().ToString('N').Substring(0,8)
docker compose -p $ragProject -f compose.rag.yaml pull qdrant
docker compose -p $ragProject -f compose.rag.yaml up -d --pull never
docker compose -p $ragProject -f compose.rag.yaml ps
docker compose -p $ragProject -f compose.rag.yaml logs --tail 30 qdrant
Invoke-RestMethod http://127.0.0.1:6335/healthz
```

Jeżeli usługa jeszcze startuje, poczekaj i powtórz tylko odczyt `/healthz`. Po potwierdzeniu gotowości wybierz jeden wariant Ollamy z sekcji 5 i wykonaj indeksowanie oraz uruchomienie RAG dla właściwej konfiguracji. Te kroki z kontenerowym Qdrant pozostają BLOCKED. Samo up nie tworzy indeksu. Po zakończeniu RAG zatrzymaj wyłącznie własną usługę. **Zatrzymanie usuwa nietrwałą zawartość tmpfs**, dlatego używaj wyłącznie świeżej sesji pokazowej.

**X07 · BLOCKED**

```powershell
docker compose -p $ragProject -f compose.rag.yaml stop
```

### 8.5. Rzeczywiste sloty BLUE/GREEN i SHADOW

Użyj wyników G01 i X02 z tej samej maszyny oraz zaakceptowanych kontroli obrazu. Skrypt nie pobiera ani nie buduje brakującego obrazu. Nie modyfikuj planu po jego utworzeniu.

**X08 · BLOCKED** — uruchomienie dwóch wewnętrznych usług i wewnętrzna kontrola HTTP

```powershell
$dir2 = 'artifacts/lesson10/slots-' + [guid]::NewGuid().ToString('N')
$s = uv run --locked python -B -m scripts.demo_lesson10 --evidence $slots.evidence --expected-sha256 $slots.evidence_sha256 --image-archive $archive --image-index $imageIndex --output $dir2 | ConvertFrom-Json
$s | Format-List
uv run --locked python -B -m scripts.demo_lesson10 --check-session $s.plan --session-sha256 $s.plan_sha256
docker ps --filter "label=com.docker.compose.project=$($s.project)"
```

**Kontrola.** Oczekuj PASS, project, plan i plan_sha256 oraz zgodnych wersji. Brak publicznego portu slotów jest celowy. Sprawdza je wewnętrzny klient probe. Dopiero po pozytywnej weryfikacji uruchom osobny router.

**X09 · BLOCKED** — tylko dodatni scenariusz SHADOW

```powershell
$dir3 = 'artifacts/lesson10/shadow-' + [guid]::NewGuid().ToString('N')
$shadow = uv run --locked python -B -m scripts.run_shadow_demo --stage2-plan $s.plan --stage2-sha256 $s.plan_sha256 --output $dir3 | ConvertFrom-Json
$shadow | Format-List
docker ps --filter "label=com.docker.compose.project=$($shadow.project)"
Get-ChildItem -LiteralPath $dir3
```

**X13 · BLOCKED** — wynik wewnętrznego klienta i logi routera

```powershell
Get-Content -LiteralPath "$dir3/http-result.json"
$router = docker ps -q --filter "label=com.docker.compose.project=$($shadow.project)" --filter "label=com.docker.compose.service=router"
if (!$router) { throw 'Brak własnego routera' }
docker logs --tail 40 $router
```

**Co zobaczysz?** Klient dostaje BLUE v1, a GREEN v2 przetwarza kopię. Weryfikuj wygenerowany `http-result.json`. Wynik 200/200 dotyczy wcześniejszego testu. Jeśli brakuje planu, sieci, digestu lub zgodności obrazu, zatrzymaj się na tym etapie. Nie uruchamiaj Compose ręcznie z przypadkowymi wartościami zmiennych.

**Zatrzymanie** po sprawdzeniu identyfikatorów. X10 zamyka i usuwa tylko własne tymczasowe projekty zgodnie z kontrolą etykiet w skryptach. Nie stosuj go do innych uruchomień. Jeśli router nie powstał, nie wywołuj pierwszej linii. Nie używaj globalnego prune.

**X10 · BLOCKED**

```powershell
uv run --locked python -B -c "import json,sys; from pathlib import Path; from scripts.run_shadow_demo import Demo; d=Path(sys.argv[1]).resolve(); p=json.loads((d/'plan.json').read_text()); assert p['project']==sys.argv[2]; Demo(d,p['project'],p['environment'],d/'compose.demo.shadow.yaml').close()" $dir3 $shadow.project
uv run --locked python -B -m scripts.demo_lesson10 --stop-session $s.plan --session-sha256 $s.plan_sha256
```

### 8.6. Monitoring kontenerowy

**Co to jest?** Osobne API syntetyczne BLUE na 8011 i Prometheus na 9091. Nie jest to monitoring modelu UCI na 8000. Zamknij własny P04 przed użyciem 9091. Wymagane są G01, dopuszczony lokalny identyfikator API z X02 oraz osobny, sprawdzony i zaakceptowany pełny digest oficjalnego Prometheusa. Nie korzystaj bez weryfikacji ze starego digestu w docs/MONITORING.pl.md. Jeśli go nie masz, nie kontynuuj.

Skrypt obsługuje lokalny Engine. Przykład zakłada Docker Desktop Linux na Windows lub standardowe gniazdo Linux. Potwierdź zgodność z kontekstem X01. Ustawienie `--failure-seconds 0` wyklucza wstrzykiwanie awarii. Nie wykorzystuj wariantu z 420 sekundami.

**X11 · BLOCKED**

```powershell
$engine = if ($IsWindows) { 'npipe:////./pipe/dockerDesktopLinuxEngine' } else { 'unix:///var/run/docker.sock' }
$promImage = Read-Host 'Dopuszczony prom/prometheus@sha256 z pełnym digestem'
if ($promImage -notmatch '^prom/prometheus@sha256:[0-9a-f]{64}$') { throw 'Wymagany digest' }
docker --host $engine pull $promImage
docker --host $engine image inspect $apiId --format '{{.Id}}'
$out = 'artifacts/lesson11/native-free-' + [guid]::NewGuid().ToString('N')
uv run --locked python -B -m scripts.demo_lesson11 --api-image $apiId --prometheus-image $promImage --docker-host $engine --stage1-evidence $slots.evidence --stage1-sha256 $slots.evidence_sha256 --output $out --failure-seconds 0 --execute
Get-Content "$out/result.json"
Invoke-RestMethod http://127.0.0.1:8011/ready
```

**Kontrola.** Oczekuj zdrowego API, result.json, raportów okien i plików promql-*.json. Otwórz [cele](http://127.0.0.1:9091/targets). Jeśli job RAG jest DOWN, sprawdź host.docker.internal:8034 w konfiguracji. P03 dotyczy tylko ścieżki natywnej. Nie wystawiaj lokalnego RAG na publicznym interfejsie w celu obejścia problemu. Przy błędzie zachowaj session.json i logi.

**X12 · BLOCKED** — kontrola etykiety, logi i zatrzymanie wyłącznie własnej sesji

```powershell
$session = Get-Content "$out/session.json" -Raw | ConvertFrom-Json
docker --host $engine ps --filter "label=com.docker.compose.project=$($session.project)"
docker --host $engine logs --tail 30 "$($session.project)-prometheus-1"
docker --host $engine stop "$($session.project)-api-1" "$($session.project)-prometheus-1"
```

## 9. Zatrzymanie

1. Zakończ wysyłanie żądań. Przy demonstracji natywnej użyj Ctrl+C w oknie Prometheusa, potem w oknach RAG, BLUE, GREEN, UCI i MLflow.
2. Dla własnego serwera na 21434 wykonaj R12, następnie Ctrl+C w oknach Qdrant i Ollamy. Nie kończ zastanych procesów systemowych. Dla wariantu Docker stosuj wyłącznie polecenia zamknięcia własnego projektu w sekcji 8.
3. Nie kasuj katalogu klonu, wyników, wag, magazynu Qdrant ani baz. Po zatrzymaniu sprawdź porty.

**Z01 · TESTED**

```powershell
[Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners() | Where-Object Port -in 5005,8000,8032,9091,6335,16334,21434,18021,18022 | Select-Object Address,Port
```

**Oczekiwany wynik.** Brak wpisów na portach zwolnionych przez pokaz. Przy zajętym porcie sprawdź, czy to rzeczywiście Twój proces. Nie zamykaj nieznanych usług. W próbie zamknięto osiem procesów serwerowych po sprawdzeniu ich powiązań i portów. Zamknięcie ręczne Ctrl+C ma status NOT TESTED. Istniejąca usługa na 11434 nie należała do pokazu.

## 10. Wyniki

| Moduł | Czy prowadzący może odtworzyć? | Dokładne polecenie lub blok | Dodatkowe wymagania | Wynik weryfikacji Windows |
|---|---|---|---|---|
| Klon | Tak | A03 albo A06 | Git i sieć | TESTED dla SHA z próby |
| Python | Tak | A02, potem A07 dla A03 lub A04 dla A06 | Python z pip | A02 i A04 TESTED, A07 NOT TESTED |
| Dane i klasyfikator | Tak | B01, B02 | Dostęp do UCI | TESTED |
| DVC | Tak, po przygotowaniu osobnej kopii | B06, opcjonalnie B05 | Git z `--revision` | Potok TESTED, B06 NOT TESTED |
| Testy i bramka UCI | Tak | B03 | B01, dodatek rag | TESTED, jeden SKIP |
| 6 modeli i rejestr | Tak | C01–C05 | Nowe katalogi | TESTED |
| MLflow | Tak | M01–M03 | Obie bazy SQLite | TESTED |
| FastAPI | Tak | F01, F02, F05–F07 | evidence i wersja | TESTED |
| RAG | Tak, wariant natywny | R01–R03, Q01–Q03, R04–R11 | Wagi, serwer, indeks | TESTED dla pytania i cytowań |
| Prometheus | Tak, natywnie | P01–P04, P06, P07 | Oba API, osobny plik celów | TESTED |
| BLUE/GREEN | Tak, dwa procesy | G01–G04 | Nowe pakiety syntetyczne | TESTED |
| SHADOW | Logika tak, integracja otwarta | G05 oraz X08 → X09 → X13 → X10 | Dla sieci wymagany OCI | TESTED test logiki, BLOCKED sieć |
| Rollback | Dostępny opis historyczny | L01 | Wyłącznie odczyt | TESTED odczyt, wykonanie NOT TESTED |
| Docker i Compose | Po spełnieniu warunków | D01, D02 oraz X01–X13 | Bezpieczna VM, obrazy, skany | TESTED konfiguracja dwóch plików, BLOCKED start |
| Linux | Dostępna ścieżka poleceń | U03–U07 i wspólne kroki | Ubuntu 24.04 amd64, PowerShell | NOT TESTED |

**Zakres potwierdzenia.** Próba obejmowała nowy klon na tym samym komputerze. Weryfikacja na innym laptopie i na Linuksie pozostaje otwarta. Dane, lokalne bazy, modele i indeks powstają z publicznych źródeł w opisanych krokach. Do demonstracji nie potrzeba kopii prywatnych plików.

**Co pozostaje zablokowane?** Przed dopuszczeniem obrazu trzeba usunąć przyczyny trzech wyników Security FAIL i sprawdzić pełne CI dla poprawionej wersji. Uruchomienie Compose i sieciowego SHADOW wymaga odizolowanego środowiska oraz weryfikacji dokładnie tego obrazu. Dla monitoringu kontenerowego trzeba też potwierdzić dostęp do usługi RAG. Lokalna demonstracja nie potwierdza gotowości produkcyjnej.
