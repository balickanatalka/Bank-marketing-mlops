---
title: Zajęcia 10 — etap 5, rollback po awarii zatwierdzonego GREEN
updated: 2026-12-03
---

# Wynik i granica dowodu

Dodano monitor błędów predykcji, automatyczny rollback zatwierdzonego GREEN
do BLUE, wznowienie przerwanego wycofania, model zagrożeń, rejestr ryzyk
i runbook. Test integracyjny potwierdził działanie na rzeczywistych
syntetycznych modelach i API FastAPI przez TestClient/ASGI.

To kolejny przyrost zajęć 10, nie deklaracja ukończenia projektu na 5,0.
Nie uruchamiano wycofania historycznego wydania Docker ani nowego staging CI.
Nie wykonano stagingu Git, commita, pusha, build/pull/publish obrazu,
zmian zależności, DVC, treningu na UCI ani ewaluacji chronionych holdoutów.
Testy tworzą własne syntetyczne modele i nowe rejestry.

# Implementacja i mapa dowodów

| Element | Plik / dowód |
| --- | --- |
| Próg trzech błędów, 500 ms, odstęp 1 s | [polityka](../configs/lesson10_rollback.yaml) |
| Monitoring i transakcja rollbacku | [kontroler](../scripts/rollback_lesson10.py) |
| Bounded CLI, kotwice manifestu/runtime, kontrola poprzedniego obrazu BLUE | [polecenie](../scripts/watch_lesson10.py) |
| Nowe modele, rzeczywiste SQLite i API, testy awarii | [testy](../tests/test_lesson10_rollback.py) |
| Uruchomienie, znaczenie statusów i ograniczenia | [instrukcja](../docs/LESSON10_STAGE5.pl.md) |
| Granice zaufania i scenariusze zagrożeń | [model zagrożeń](../docs/THREAT_MODEL.pl.md) |
| Właściciel, priorytet, kontrola i status ryzyka | [rejestr ryzyk](../docs/RISK_REGISTER.pl.md) |
| Wykrycie, diagnoza, resume i potwierdzenie | [runbook](../docs/RUNBOOK.pl.md) |

Sukces monitorowania nie oznacza pomiaru jakości bez etykiet. Operacyjne
progi nie zastępują dotychczasowych bramek AP/recall. Błędy, nieznane aliasy
i brak receipt nie są zamieniane na PASS. Po awarii samego rollbacku ruch
pozostaje blocked. Wznowienie korzysta z applied receipt, również gdy
proces przerwano po przywróceniu aliasu i przed zapisem kolejnego zdarzenia.

# Wykonane sprawdzenia

Python środowiska i `.python-version`: 3.12.16.
HEAD: `d55f7eb27021e176c237058914bb2c5f12ae5ce3`.
Dowody lokalne:
`artifacts/lesson10/stage5-checks-c73c0664224a49f9a99a9787972ad822/`.

| Polecenie | Wynik |
| --- | --- |
| `python -B -m pytest tests/test_lesson10_rollback.py -q -p no:cacheprovider` z unikalnym basetemp i JUnit | Końcowo 25 PASS, 0 skip, 0 fail; 43,31 s |
| `python -B -m pytest tests/test_lesson10_rollback.py tests/test_lesson10_promotion.py tests/test_shadow_router.py -q -p no:cacheprovider` z osobnym basetemp i JUnit | 84 PASS: wcześniejsze 22 testy rollbacku + 27 promocji + 35 routera; 78,77 s |
| `ruff check scripts/rollback_lesson10.py scripts/watch_lesson10.py tests/test_lesson10_rollback.py` | PASS |
| `ruff format --check` dla tych trzech plików | PASS |
| `python -B -m scripts.watch_lesson10 --help` | PASS; parametry CLI dostępne |
| `git diff --check` | PASS |
| SHA-256 przed/po: cztery notebooki, pliki danych, manifest, dvc.lock, uv.lock, pyproject.toml | PASS, 14 plików bez zmian |

JUnit: `rollback-final.xml` i `regression.xml`. Są to łącznie **87 różnych
testów**, nie suma liczebności powtórzonych przebiegów. Testy obejmują reset
licznika, wznowienie monitora, próg czasu i NaN, brak receipt, konflikt
generacji i writerów, przerwany zapis aliasu, awarie BLUE/drain/potwierdzenia,
odrzucenie zmiany polityki, uszkodzony dziennik, brak zatwierdzenia CLI,
niezgodne kotwice i kontrolę obrazu BLUE niezależnie od awarii GREEN.

Sprawdzenie integralności ma wynik w `protected-final.json`.
Pierwsze wywołanie użyło opcji ConvertFrom-Json niedostępnej w uruchomionej
powłoce; ten wynik oznaczono INVALID w `protected-after.json`.
Zaliczony wynik pochodzi z poprawionego porównania wszystkich 14 hashów.
Osobny fixture sprawdza też, że workspace nowych źródłowych modeli nie
został zmodyfikowany przez rejestrację ani test predykcji.

Ostrzeżenia: deprecacja httpx w Starlette TestClient i strategii noload
w MLflow/SQLAlchemy. Nie zmieniano zależności ani nie wyciszano ostrzeżeń.
Nie wykonywano pełnego zestawu testów, nowego skanu podatności ani
rzeczywistego transportu Docker dla nowego kontrolera.

# Przebieg awarii API

Nowa instancja z bundle BLUE v1 i GREEN v2, nowy rejestr wydania i prawidłowa
promocja GREEN. Następnie usunięto załadowany model z pamięci wyłącznie
testowej aplikacji GREEN. `/health/ready` routera zwróciło 503.
Trzy kolejne próby nie uzyskały predykcji. Trzecia próba automatycznie
przywróciła champion=1, active BLUE v1, generację 5; gotowość wróciła do 200,
a poprawna predykcja przez router wskazała wersję 1 z zachowanym request ID.

Potwierdzony czas od wykrycia do powrotu w tym przebiegu: **0,157 s**.
To pomiar pojedynczego testu ASGI bez sieci Docker i startowania probe,
nie benchmark ani osiągnięte SLO. Czas zebrania trzech błędów jest osobnym
składnikiem detekcji. Dowód:
`artifacts/lesson10/stage5-release-d18580fcf60b48b8acf02bfbe11f00e0/release/stage5-game-day.json`.

# Pozostałe wymagania prowadzącego

Stan niżej wynika z dokumentacji i inspekcji lokalnego checkoutu;
świeża walidacja w tym etapie obejmuje wyłącznie powyższe sprawdzenia.
Historyczne wyniki skanów nie opisują bieżącej bazy podatności.

| Poziom / etap | Co nadal wymaga dowodu lub implementacji |
| --- | --- |
| 3,0–3,5 | Zachować istniejące dowody danych, potoku, ≥3 eksperymentów, baseline i testów; końcowo powtórzyć odtwarzanie z czystego klonu |
| 4,0 / zajęcia 9 | Rozwiązać blokujące skany i uzyskać zielone CI; ostatni raport z 2026-11-29 wskazuje diskcache oraz 49 HIGH / 13 CVE; nie omijać bramek |
| 4,5 / dostarczanie | Automatyczny staging/demo na czystym runnerze z tym samym zatwierdzonym digestem; pełny test Docker promocja→awaria→rollback z raportem |
| 4,5 / zajęcia 11 | Metryki systemu, danych i modelu, progi z oknami i liczebnością, dashboard/raport; plan dodatkowo wymaga warstwy biznesowej |
| 4,5 / zajęcia 12 | Wykrycie zasymulowanego dryfu i udokumentowana reakcja |
| 5,0 / cykl życia | Kontrolowany retraining i trigger, porównanie challenger/champion oraz bramki CT, kompletne lineage wdrożenia, zmierzone SLI/SLO i szerszy game day |
| 5,0 / rozszerzenie z planu | Microsoft RAG z ewaluacją, tracingiem i zabezpieczeniami; nie rozpoczęto w tym etapie |
| Dokumentacja końcowa | Ułożyć sekcje 0–14 z deklaracją poziomu, mapą dowodów, podsumowaniem, notą o AI i źródłami; wymaganych pustych sekcji nie uznawać za wykonane |

Najbliższy etap implementacji to zajęcia 11: instrumentacja API, raport
warstw system/dane/model/biznes i mierzalne alerty. Równolegle pozostają
blokery bezpieczeństwa i brak pełnego automatycznego stagingu.
Ten raport nie stanowi formalnej deklaracji uzyskania oceny.

# Nota o AI i źródła

W przygotowaniu kodu, testów i dokumentacji tego etapu wykorzystano
asystenta AI. Student powinien samodzielnie zweryfikować wynik i umieć
wyjaśnić cały przepływ, progi, ograniczenia i procedurę odtworzenia.

Podstawa zakresu: przekazane przez prowadzącego wymagania projektu,
[publiczna instrukcja wdrożenia i wycofania](../docs/LESSON10_STAGE5.pl.md),
[istniejący etap 4](../docs/LESSON10_STAGE4.pl.md),
[dotychczasowe bramki CI](../docs/CI_SUPPLY_CHAIN.pl.md),
[kontrakt API](../docs/API_CONTRACT.md).
Źródła i licencje danych/komponentów pozostają w
[karcie danych](../docs/DATA_CARD.md), [licencji danych](../DATA_LICENSE.md)
i [notices](../docs/THIRD_PARTY_NOTICES.md).
