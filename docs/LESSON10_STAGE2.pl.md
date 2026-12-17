---
title: Zajęcia 10 — etap 2, izolowane sloty API
updated: 2026-11-29
---

# Zakres i warunki uruchomienia

Etap uruchamia istniejące FastAPI równocześnie dla blue (wersja 1) i green
(wersja 2). Używa wyłącznie syntetycznych bundle z [etapu 1](LESSON10_STAGE1.pl.md).
Nie dodaje routera, shadow testing, promocji aliasów, przełączania ruchu,
automatycznego rollbacku ani zmian CI.

Wymagane są środowisko Python projektu z uv.lock, lokalny Docker Engine Linux
i Docker Compose (zweryfikowano v5.6.1). Lokalnie musi już istnieć obraz
aplikacji oraz archiwum OCI z jego dowodami pochodzenia. Skrypt nie buduje,
nie pobiera i nie publikuje obrazów. Brak obrazu albo niezgodność dowodów
kończy wykonanie błędem; przygotowanie nowego obrazu wymaga osobnej zgody.

Pozostają otwarte diskcache i 49 HIGH / 13 CVE obrazu z zajęć 9.
Demonstracja nie oznacza zaliczenia bramek bezpieczeństwa ani zgody na
wdrożenie produkcyjne lub publiczne. Nie wykonano nowego skanu podatności.

# Architektura i weryfikacja

[compose.demo.yaml](../compose.demo.yaml) definiuje dwa niezależne backendy
i jednorazowy klient `probe` w profilu `tools`. Oba backendy zachowują CMD
istniejącego obrazu: `src.serving:create_app`, kontrakt `/v1/predict`,
`/health/live`, `/health/ready` i walidację bundle.

- Wspólny obraz jest przypięty przez pełny digest, `pull_policy: never`.
- Każdy slot montuje wyłącznie swój bundle jako `/model`, tylko do odczytu;
  oczekiwany SHA-256 receipt jest przekazany oddzielnie od montowanych bajtów.
- Jedna nowa sieć ma `internal: true`. Nie ma mapowania portów na hosta.
  Klient używa DNS `blue:8000` i `green:8000` wewnątrz tej sieci.
- UID/GID to `10001:10001`, root filesystem jest tylko do odczytu,
  `/tmp` to tmpfs, capabilities są usunięte, obowiązuje no-new-privileges.
  Nie ma socketu Dockera, endpointu administracyjnego ani montowania repozytorium.
- Bazy MLflow/SQLite i dane treningowe nie są montowane do kontenerów.
  Obraz korzysta z gotowych bundle; nie uruchamia treningu ani rejestracji.

[scripts.demo_lesson10](../scripts/demo_lesson10.py) najpierw weryfikuje
zewnętrzny hash evidence etapu 1, jego manifest całego workspace, modele
i metadane istniejącym verifierem. Następnie sprawdza archiwum OCI, warstwy,
SBOM/provenance i zgodność lokalnego ID obrazu z digestami archiwum.
Weryfikacja spójności nie jest weryfikacją podpisu wydawcy.

Przed startem backendów klient ładuje oba bundle kodem zawartym w tym samym
obrazie. Sprawdza wersje, hash modelu, manifest danych i wykonuje predykcję.
Po starcie porównuje rzeczywiste odpowiedzi HTTP z tymi predykcjami oraz
sprawdza wersjonowany schemat odpowiedzi, liveness, readiness i odrzucanie
niepoprawnego wejścia. Kontrola Docker inspect potwierdza faktyczną izolację.

# Odtworzenie

Najpierw odtwórz etap 1 zgodnie z jego instrukcją. Zachowaj zwrócone ścieżkę
evidence i SHA-256 jako niezależny punkt zaufania. Nie zastępuj go hashem
obliczonym z niezweryfikowanego pliku.

Poniższy przykład wymaga istniejącego, wcześniej zweryfikowanego obrazu
i archiwum OCI zajęć 9. W czystym środowisku bez nich zatrzymaj się;
ta instrukcja nie upoważnia do budowy ani pobrania obrazu. Nowy klon musi
zawierać również nieopublikowaną jeszcze implementację etapów 1–2.

```powershell
$env:MLFLOW_ENABLE_TELEMETRY = 'false'
$env:MLFLOW_DISABLE_AGENT_HINT = '1'
$env:PYTHONDONTWRITEBYTECODE = '1'
# $stage1Evidence i $stage1Sha256: zatwierdzone wyjścia etapu 1.
$imageArchive = 'artifacts/lesson9/resume-20261128T230851Z/image.oci.tar'
$imageIndex = 'sha256:0124eddc154c5ab2ca43e7bc137db738c144da26989054a9fc8d1dab7752d23c'
$output = 'artifacts/lesson10/stage2-' + [guid]::NewGuid().ToString('N')
$session = .\.venv\Scripts\python.exe -B -m scripts.demo_lesson10 `
  --evidence $stage1Evidence --expected-sha256 $stage1Sha256 `
  --image-archive $imageArchive --image-index $imageIndex --output $output | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw 'Start slotów nie powiódł się; sprawdź nowe logi' }
$session.plan
$session.plan_sha256
.\.venv\Scripts\python.exe -B -m scripts.demo_lesson10 `
  --check-session $session.plan --session-sha256 $session.plan_sha256
```

Każdy start wymaga nowego katalogu w artifacts/lesson10 i tworzy unikalny
projekt Compose. Zapisuje zamrożone kopie Compose i klienta, ich hashe,
rozwiązaną konfigurację, plan, zgodność obrazu, HTTP i log każdego polecenia.
Nie nadpisuje wcześniejszych wyników. Kontrole sesji wykonuj sekwencyjnie.
Jeśli start został przerwany po utworzeniu planu, przejrzyj logi i zachowaj
oryginalny punkt zaufania przed użyciem procedury zatrzymania tej sesji.

Zatrzymanie wyłącznie wskazanego projektu (po decyzji operatora):

```powershell
.\.venv\Scripts\python.exe -B -m scripts.demo_lesson10 `
  --stop-session $session.plan --session-sha256 $session.plan_sha256
```

Polecenie sprawdza hash planu, zakres sesji i etykiety zasobów projektu.
Nie usuwa katalogu dowodów ani modeli. Nie używaj globalnego prune.

# Testy i scenariusze negatywne

Szybkie testy polityki nie wymagają Dockera:

```powershell
.\.venv\Scripts\python.exe -B -m pytest tests/test_lesson10_slots.py -q -k 'not real' -p no:cacheprovider
```

Pełne testy tego etapu wymagają jawnego włączenia. Tworzą własny nowy
projekt i pozostawiają pozytywną parę uruchomioną, zapisując jej plan.
Nie uruchamiaj ich w celu samego sprawdzenia istniejącej sesji.

```powershell
$env:BANK_MARKETING_STAGE2_RUN = '1'
$env:BANK_MARKETING_STAGE2_EVIDENCE = $stage1Evidence
$env:BANK_MARKETING_STAGE2_SHA256 = $stage1Sha256
$env:BANK_MARKETING_STAGE2_IMAGE_ARCHIVE = $imageArchive
$env:BANK_MARKETING_STAGE2_IMAGE_INDEX = $imageIndex
.\.venv\Scripts\python.exe -B -m pytest tests/test_lesson10_slots.py -q -p no:cacheprovider
```

Testy zatrzymują osobno blue i green i sprawdzają dostępność drugiego slotu.
Następnie uruchamiają tę samą zatrzymaną wersję; to test niezależności,
nie rollback wersji. Brak bundle i uszkodzenie modelu są testowane na nowych,
odizolowanych kopiach: liveness 200, readiness i predykcja 503,
drugi slot nadal 200. Tymczasowe projekty awarii są usuwane, dowody zostają.

Wyniki i konkretne identyfikatory: [raport etapu 2](../reports/lesson10_stage2.pl.md).
Etap 3 może później dołączyć router do tej sieci po osobnej zgodzie.
