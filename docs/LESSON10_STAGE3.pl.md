---
title: Zajęcia 10 — router BLUE i ograniczony shadow GREEN
updated: 2026-11-29
---

# Zakres

Etap 3 rozszerza [dwa izolowane sloty](LESSON10_STAGE2.pl.md) o router
FastAPI. Aktywny backend jest stałą BLUE v1. GREEN v2 obsługuje wyłącznie
kopię żądania. Brak endpointu administracyjnego, konfiguracji aktywnego slotu,
promocji aliasów, przełączania ruchu i automatycznego rollbacku.
Porównania dotyczą syntetycznego przykładu kontraktu, nie klientów UCI.

[compose.demo.shadow.yaml](../compose.demo.shadow.yaml) jest osobnym plikiem
dołączającym router i jednorazowy klient do istniejącej sieci etapu 2.
Nie zmienia historycznego pliku Compose ani zaakceptowanych kontenerów API.
Nowy projekt nie zarządza cyklem życia zaakceptowanych BLUE/GREEN.

# Przepływ i limity

[Router](../scripts/shadow_router.py) korzysta z istniejących PredictRequest,
PredictResponse, ErrorResponse i HealthResponse. Walidacja odbywa się przed
wywołaniem backendu. Dozwolone są wyłącznie stałe `blue:8000` i `green:8000`,
z przypiętą nazwą modelu oraz wersjami 1 i 2. Klient nie może ustawić URL,
slotu ani ścieżki backendu; dodatkowe pola i query są odrzucane.

1. Router ogranicza rzeczywiste bajty ASGI i liczbę przyjętych żądań.
2. Wysyła zwalidowane dane do BLUE, z całkowitym timeoutem.
3. Sprawdza kontrakt, nazwę, wersję, liczbę predykcji i spójność ID odpowiedzi.
4. Po sukcesie BLUE próbuje nieblokująco dodać kopię danych do kolejki.
5. Natychmiast zwraca wynik BLUE z ID korelacyjnym routera.
6. Stałe workery wywołują GREEN i zapisują wyłącznie porównanie lub błąd.

Shadow nie ma referencji do odpowiedzi HTTP klienta. Nie ma fallbacku do
GREEN po błędzie BLUE. Błąd BLUE pomija shadow, zamiast maskować awarię.

| Limit domyślny | Wartość |
| --- | --- |
| Przyjęte żądania predykcji | 8, nadmiar od razu 429 |
| Workery shadow | 2, bez tworzenia taska na każde żądanie |
| Kolejka shadow | 8, pełna kolejka oznacza pominięcie kopii |
| Żądanie / odpowiedź backendu | po 65536 bajtów |
| Odczyt żądania | 2 s, przekroczenie 408 |
| BLUE / GREEN | całkowite timeouty 2 s / 0,5 s |
| Historia porównań | 64 wpisy, starsze są zastępowane |
| Uvicorn | 32 połączenia/zadania, keep-alive 2 s |

Kontrakt zachowuje maksymalnie 100 rekordów. Nadmiar bajtów zwraca 413,
błędne wejście 422, niedostępny BLUE 503, timeout BLUE 504, niewiarygodny
kontrakt lub wersja BLUE 502. Błędy używają istniejącej koperty v1.
Poprawny X-Request-ID (1–64 znaków alfanumerycznych, `.`, `_`, `-`) jest
zachowany; niepoprawny jest zastępowany UUID. Ten sam ID trafia do obu
wywołań. Istniejące API backendów generuje własne ID; router sprawdza ich
spójność i zwraca klientowi własny ID korelacji.

Transport korzysta wyłącznie z biblioteki standardowej i asyncio.
Całkowity timeout obejmuje połączenie, nagłówki i treść. Akceptuje tylko
odpowiedzi JSON ze znanego API, z ograniczonym Content-Length i nagłówkami.
Odrzuca przekierowania, transfer chunked i niejednoznaczne nagłówki.
Nie jest ogólnym proxy HTTP. Nie korzysta z proxy środowiskowych ani retry.

# Obraz, izolacja i dowody

Obraz jest ten sam co w etapie 2, przypięty pełnym ID, z pull_policy never.
Nie ma w nim httpx. Kod routera i konfiguracja limitów są osobnymi montażami
RO; nie montujemy zależności Windows ani całego repozytorium. Hash tych
nowych plików jest zapisany w planie: provenance obrazu nie obejmuje kodu
dołączonego przez bind mount. Nie deklarujemy podpisu tego kodu.

Router ma UID/GID 10001:10001, root filesystem RO, tmpfs, cap_drop ALL
i no-new-privileges. Nie ma portów hosta ani socketu Dockera. Dołączana
sieć etapu 2 musi być internal i należeć do zweryfikowanego projektu.
Przed startem sprawdzane są evidence i bundle etapu 1, hash zamrożonego
planu etapu 2, lokalny obraz oraz stan/izolacja obu kontenerów.
Nie uruchamiamy treningu ani zapisów do MLflow.

Read-only `/demo/shadow-report` działa wyłącznie w izolowanej sieci.
Zawiera liczniki wykonanych, błędnych i pominiętych kopii, rozmiar kolejki,
liczbę workerów, sumaryczne czasy oraz ograniczoną historię porównań.
Nie zawiera rekordów, surowych treści żądań ani komunikatów wyjątków.
To dowód demonstracji etapu 3, nie system monitoringu z zajęć 11.

# Odtworzenie

Najpierw przygotuj modele etapu 1 i uruchom etap 2. Zachowaj niezależnie
zweryfikowany hash jego planu. Wymagane są istniejący lokalny obraz, Docker
Linux/Compose i środowisko z uv.lock. Brak obrazu jest błędem; skrypt nie
buduje ani nie pobiera obrazu. Wymaga to osobnej zgody.

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:MLFLOW_ENABLE_TELEMETRY = 'false'
$env:MLFLOW_DISABLE_AGENT_HINT = '1'
# $stage2Plan i $stage2Sha256: zatwierdzone wyjścia etapu 2.
$output = 'artifacts/lesson10/stage3-' + [guid]::NewGuid().ToString('N')
.\.venv\Scripts\python.exe -B -m scripts.run_shadow_demo `
  --stage2-plan $stage2Plan --stage2-sha256 $stage2Sha256 --output $output
if ($LASTEXITCODE -ne 0) { throw 'Sprawdź nowe dowody etapu 3; bez build/pull' }
```

Każdy start wymaga nowego katalogu. Zapisuje zamrożone kopie kodu i Compose,
limity, plan/hash wejść, konfigurację rozwiązaną, wyniki HTTP i logi poleceń.
Pozostawia router oraz zaakceptowane backendy uruchomione. Pomiar `positive`
jest jednorazową próbą świeżej sesji; liczniki żyją przez cały czas procesu.
Nie nadpisuj pliku http-result.json ani wcześniejszych planów.

Testy lokalne bez Dockera:

```powershell
.\.venv\Scripts\python.exe -B -m pytest tests/test_shadow_router.py -q -p no:cacheprovider
```

Pełne testy tworzą nowy router oraz odrębne projekty awarii:

```powershell
$env:BANK_SHADOW_DOCKER_TESTS = '1'
$env:BANK_SHADOW_STAGE2_PLAN = $stage2Plan
$env:BANK_SHADOW_STAGE2_SHA256 = $stage2Sha256
.\.venv\Scripts\python.exe -B -m pytest tests/test_shadow_router.py tests/test_shadow_http.py -q -p no:cacheprovider
```

Projekty awarii używają RO bundle i kontrolowanych fixture HTTP. Nie
zatrzymują oryginalnych slotów. Są usuwane po każdej próbie, ich dowody
zostają. Pozytywny router pozostaje do przeglądu. Zatrzymanie takiego
routera, jeśli operator tego potrzebuje, nie usuwa zewnętrznej sieci:

```python
from pathlib import Path
import json
from scripts.run_shadow_demo import Demo

directory = Path("artifacts/lesson10/<wlasna-sesja>").resolve()
plan = json.loads((directory / "plan.json").read_text())
Demo(
    directory, plan["project"], plan["environment"], directory / "compose.demo.shadow.yaml"
).close()
```

Sprawdź wskazany plan przed wykonaniem. Metoda dodatkowo sprawdza etykiety
zasobów. Nie używaj globalnego prune ani down projektu zaakceptowanych API.

Dane i wyniki modelu są powtarzalne. Czasy oraz liczba pominięć pod
przeciążeniem zależą od harmonogramu i obciążenia hosta; nie są deterministyczną
metryką jakości modelu. Wyniki: [raport etapu 3](../reports/lesson10_stage3.pl.md).
Diskcache i 49 HIGH / 13 CVE pozostają otwarte i niezaakceptowane.
