---
title: Kontynuacja projektu — bramka cyklu życia i automatyczne demo
updated: 2026-12-14
---

# Zrealizowane wymagania

Kontynuacja istniejących zajęć 10–12. Nie rozpoczynano projektu od nowa i nie
deklarowano ukończenia poziomu 5,0 ani gotowości do obrony.

| Wymaganie prowadzącego | Dodana automatyzacja | Status dowodu |
| --- | --- | --- |
| 4,5: dostarczenie do demo/staging | Po dopuszczonym push runner pobiera dokładnie ten sam digest i sprawdza działające API | Kod i testy odmowy gotowe; rzeczywisty zdalny przebieg niewykonany |
| 5,0: kontrolowany trening i champion/challenger | Obowiązkowy `lifecycle_checks`: świeża kwalifikacja, nowe dane syntetyczne, trening, wspólne okno oceny | Lokalny rzeczywisty przebieg PASS |
| 5,0: blokada regresji i brakujących dowodów | Publikacja zależy od sukcesu CT obok sześciu wcześniejszych bramek | Testy brakującego/nieudanego/anulowanego/pominiętego checka PASS |
| 5,0: awaria i odtworzenie | Rzeczywista awaria aktywacji GREEN w aplikacji ASGI, przywrócenie BLUE | Lokalny scenariusz ROLLED_BACK |

# Zmiany

- `.github/workflows/ci.yml`: niezależny, obowiązkowy `lifecycle_checks` na
  istniejących triggerach. `check_lesson12` wydaje nowy receipt, a jego SHA-256
  trafia do demonstratora pięciu scenariuszy. Publikacja wymaga siedmiu sukcesów.
- `scripts/ci_staging.py`: wyłącznie referencja `ghcr.io/...@sha256:...`, zgodna
  z wynikiem publikacji oraz digestem sprawdzonego kandydata. Po pull sprawdza
  tożsamość, przygotowuje nowy model syntetyczny procedurą zajęć 10 i używa
  istniejącego kontenerowego smoke testu live/ready/predict.
- `scripts/verify_ci_policy.py` i testy: chronią nową bramkę, kolejność push →
  demo → raport oraz blokadę innego obrazu, maskowania błędu i wysyłania danych/modeli.
- README, raport projektu, instrukcje CI/CT i runbook odróżniają implementację
  automatyzacji od potwierdzonego przebiegu zdalnego.

Staging nie przebudowuje obrazu, nie przełącza historycznego championa i nie
trenuje na UCI. Fixture jest syntetycznym testem działania. Nie dowodzi jakości
modelu bankowego ani SLO. Kontener ma unikalną nazwę i ograniczenia istniejącego
smoke testu: użytkownik 10001, mount tylko do odczytu, brak capabilities,
no-new-privileges, port na loopback i sprzątanie w `finally`.

Błąd stagingu zwraca niezerowy kod i zachowuje `failure.json`. Ponieważ obraz
został już wysłany, może istnieć w GHCR mimo nieudanego dostarczenia. Artefakt
`delivery-evidence` przechowuje tylko digest i małe raporty JSON, również po
błędzie. Nie wdraża to działającej usługi produkcyjnej ani modelu CT.

# Świeża walidacja lokalna

Środowisko: Windows, Python 3.12.16 z istniejącego `.venv`, MLflow 3.18.0.
Nie instalowano zależności i nie zmieniano locka. Ustawiono
`MLFLOW_DISABLE_TELEMETRY=true`, `MLFLOW_DISABLE_AGENT_HINT=1` oraz
`PYTHONDONTWRITEBYTECODE=1`.

| Sprawdzenie | Wynik |
| --- | --- |
| Ruff check i format czterech zmienionych plików Python | PASS |
| `python -B -m scripts.verify_ci_policy` | PASS, siedem wymaganych bramek |
| `pytest tests/test_ci_policy.py tests/test_ci_staging.py -q` | 112 PASS, zero SKIP |
| `python -B -m scripts.check_lesson12 --output ...` | PASS, 44 testy, zero SKIP; nowy receipt |
| `python -B -m scripts.demo_lesson12 --checks ... --checks-sha256 ... --execute` | PASS, pięć oczekiwanych decyzji oraz blokada powtórnego treningu |
| `python -B -m scripts.prepare_lesson10 --output ...` | PASS, nowe pakiety BLUE/GREEN, brak dostępu do historycznych zasobów i sieci |
| Nowy pakiet BLUE przez `TestClient(create_app(...))` | live/ready/predict 200; odpowiedź zgodna z kontraktem v1; transport ASGI |
| `git diff --check` dla zmienionych śledzonych plików | PASS |

Decyzje rzeczywistego lokalnego cyklu CT:

| Scenariusz | Decyzja |
| --- | --- |
| Poprawny kandydat | PROMOTED |
| Zdegradowany challenger | REJECT |
| Awaria aktywacji GREEN | ROLLED_BACK |
| Brak etykiet | BLOCKED |
| Błędna suma kontrolna kohorty | BLOCKED |

Dowody lokalne, poza historią Git:

- `artifacts/coursework-20261214T232830-0d215a12ea834d55b1241457d5f94d51/`:
  `policy-tests.xml`, `staging-model-probe.json`, kontrola integralności.
- `artifacts/lesson12/coursework-checks-20261214-0d215a12/`:
  `tests.xml`, logi, receipt `checks.json` o SHA-256
  `d3b9941071d10bc9044bae6dbb0d2ea534d4b4e28d379092cd2d6607b31a869f`.
- `artifacts/lesson12/coursework-demo-20261214-0d215a12/`:
  `summary.json`, osobne decyzje, rejestry i lineage pięciu przypadków.
- `artifacts/lesson10/coursework-staging-20261214-0d215a12/`:
  izolowane pakiety i `evidence.json` o SHA-256
  `dce273875277cbd01862b548bafdece72716b6417ff3b45db8e344d7e89c6332`.

# Ochrona pracy i ograniczenia

Porównanie `protected-baseline.json` z końcowym stanem obejmuje 14 plików:
CSV raw/processed z final_test/replay, metadane, notebook, dvc.lock,
pyproject.toml i uv.lock. Pozostają poza zakresem zmian tej kontynuacji.
Końcowy audyt: **PASS, 14 plików, zero różnic**, zapisany w `protected-audit.json`.
Istniejące modyfikacje użytkownika zachowano. Nie wykonano stagingu Git,
commita, pusha, publikacji obrazu ani zmiany ustawień GitHub.

Docker CLI nie połączył się z silnikiem (`docker_engine` nie istnieje w tej
sesji); zgłosił również brak dostępu do lokalnego config.json. Nie wykonano
rzeczywistego pull/uruchomienia obrazu ani testu dostarczenia na runnerze.
Testy `ci_staging` używają kontrolowanych atrap Docker; osobny probe pakietu
wykonano z rzeczywistym modelem i aplikacją ASGI. To odrębne zakresy dowodu.

Nie powtarzano skanów bezpieczeństwa ani oceny RAG. Ostatnie zapisane wyniki
opisują raporty z 2026-12-03 i nie stanowią aktualnego zielonego dopuszczenia.
Progi, skanery i zasada blokowania publikacji pozostają wymagane. Nie wznowiono
wcześniej przerwanej walidacji Linux. Dalsza gotowość wymaga zielonego zdalnego
CI, potwierdzonego dostarczenia tego wydania oraz zakończenia akceptacji RAG.

Helper Skillpack dla PS1 nie uruchomił prawidłowo routingu. Dopuszczony fallback
Python zgłosił nieznaną nazwę `test-impact-selector`, mimo obecności jej pliku
instrukcji. Zastosowano bezpośrednio odczytane instrukcje `pipeliner` i selekcji
testów; nie przedstawiono nieudanego routingu jako sukcesu.

# Nota o AI

Codex przygotował zmiany, testy i opis dowodów na prośbę użytkownika. Student
pozostaje autorem indywidualnego projektu, odpowiada za przegląd i zrozumienie
przepływu oraz samodzielną obronę. Nie zadeklarowano akceptacji przez prowadzącego.
