---
title: Zajęcia 10 — wykrywanie awarii i rollback zatwierdzonego GREEN
updated: 2026-12-03
---

# Zakres

Etap uzupełnia [promocję etapu 4](LESSON10_STAGE4.pl.md). Watchdog działa
na hoście, używa tego samego rejestru wydania, blokady OS i dokumentu routingu.
Nie wywołuje `Controller.recover()`: tamta metoda dotyczy niedokończonej
promocji, a ten etap wycofuje już zatwierdzone GREEN.

Wersje 1/2 pozostają wcześniej uruchomionymi, niemutowalnymi slotami.
Powrót do BLUE wybiera poprzedni model i kontener; nie przebudowuje obrazu.
Oba sloty korzystają z jednego digesta obrazu, więc nie jest to dowód
wycofania zmiany samego kodu obrazu. Uszkodzenie wspólnego obrazu lub routera
może uniemożliwić odzyskanie. Lista zagrożeń: [model zagrożeń](THREAT_MODEL.pl.md)
i [rejestr ryzyk](RISK_REGISTER.pl.md).

# Sygnał i decyzja

[Polityka YAML](../configs/lesson10_rollback.yaml) ustala trzy kolejne błędy,
limit 500 ms dla pojedynczej predykcji i sekundową przerwę między próbami.
To progi demonstracyjne, nie zmierzone SLO. Próbą jest poprawna syntetyczna
predykcja przez aktywny router, wraz ze sprawdzeniem kontraktu v1,
tożsamości GREEN v2 i zgodności wyniku z bezpośrednim slotem.
Nie mierzymy AP ani recall na żądaniach bez etykiet.

Niedostępność, niepoprawna odpowiedź lub przekroczenie limitu to błąd próby.
Poprawna próba zeruje licznik kolejnych błędów. Licznik jest odtwarzany
z dziennika po restarcie monitora. Zmiana polityki w rozpoczętej sesji jest
odrzucana; nowa polityka wymaga nowego wydania. Nie zmieniono bramek jakości
z etapu 4. Błędy integralności rejestru/routingu wymagają diagnozy operatora.

Zapisywane są czas UTC, przyczyna z zamkniętego zestawu, czas odpowiedzi
i licznik błędów. Nie zapisujemy wejściowych rekordów, predykcji ani
treści wyjątków transportu w dzienniku monitora.

# Przebieg wycofania

1. Sprawdź zatwierdzone GREEN, generację, aliasy, politykę i pakiet BLUE.
2. Po przekroczeniu progu zapisz `rollback_intent`, blokując nowych writerów.
3. Zablokuj routing; odczekaj zakończenie rozpoczętych żądań i zadań shadow.
4. Potwierdź gotowość BLUE oraz oryginalny receipt promocji 1→2.
5. Wywołaj istniejące `LocalRegistry.rollback(expected="2", approved=True)`.
6. Potwierdź champion=1/challenger=2 i gotowość BLUE, następnie aktywuj BLUE.
7. Potwierdź rzeczywistą predykcję v1 przez router i ponownie odczytaj aliasy.
8. Zapisz `rollback_committed`, routing i czas od wykrycia do potwierdzenia.

Błąd w punktach 3–7 pozostawia routing `blocked` (503), zapisuje
`rollback_failed` i kończy polecenie błędem. Nieznany alias lub brak applied
receipt nie jest naprawiany ręcznie. `--resume` ponawia wyłącznie przerwany
rollback z wiarygodnym intent/receipt. Nie ponawia promocji.
Po wznowieniu `attempt_seconds` obejmuje tylko próbę wznowienia; całkowity
czas incydentu wynika z `detected_at` w intent oraz `restored_at`.

Opróżnienie ruchu nie wymaga zerowych historycznych błędów: były przyczyną
rollbacku. Po powrocie BLUE istniejący router może nadal próbować shadow
do uszkodzonego GREEN; błąd kopii nie zastępuje odpowiedzi BLUE.
Ponowne zakwalifikowanie GREEN wymaga osobnego, nowego wydania.

# Uruchomienie dla wybranego demonstratora

Wymagane: istniejące wydanie etapu 4, działające sloty i router, lokalny obraz
oraz niezależnie zachowane SHA-256 manifestu i runtime-plan. Hash obliczony
z podejrzanego pliku w chwili awarii nie jest niezależnym potwierdzeniem.
Plan runtime jest wykonywalną konfiguracją Compose i wymaga własnej kotwicy.
Nie używaj komendy do historycznego wydania, które chcesz zachować bez zmian.

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:MLFLOW_ENABLE_TELEMETRY = 'false'
$env:MLFLOW_DISABLE_AGENT_HINT = '1'
# $release, $manifestSha256 i $runtimeSha256 pochodzą z zatwierdzenia wydania.
.\.venv\Scripts\python.exe -B -m scripts.watch_lesson10 `
  --release $release --manifest-sha256 $manifestSha256 `
  --runtime-sha256 $runtimeSha256 --max-probes 30 --execute
```

Wznowienie przerwanego wycofania: to samo polecenie z `--resume`.
Brak `--execute` odrzuca operację. Kod 0 oznacza zdrową ostatnią próbę lub
potwierdzony rollback; kod 2 oznacza niezaliczone próby poniżej progu,
a inny niezerowy kod — błąd wymagający diagnozy. `healthy` po 30 próbach
nie dowodzi dostępności po zakończeniu polecenia. To ograniczony proces,
nie zainstalowana usługa nadzorująca. Operator musi utrzymywać jego działanie.

Transport Compose ma limit procesu 120 s, a wewnętrzne HTTP własne timeouty.
Czas wykrycia obejmuje ich koszt i odstępy; sam próg 500 ms nie oznacza
rollbacku w 500 ms. `elapsed_ms` dotyczy predykcji HTTP, nie startu kontenera
probe ani całej sesji. Zapis `watchdog-*.json` wiąże wynik z hashami
implementacji i polityki; dziennik zawiera również nieudane próby.

# Weryfikacja bez historycznych zasobów

```powershell
$checks = 'artifacts/lesson10/stage5-checks-' + [guid]::NewGuid().ToString('N')
.\.venv\Scripts\python.exe -B -m pytest tests/test_lesson10_rollback.py `
  -q -p no:cacheprovider --basetemp "$checks/pytest" --junitxml "$checks/tests.xml"
```

Testy tworzą nowy syntetyczny etap 1, nowe rejestry i nowe promocje.
Test API używa rzeczywistych modeli z bundle i aplikacji FastAPI przez
TestClient/ASGI. Awaria polega na odebraniu modelu GREEN z pamięci nowej
instancji testowej. Sprawdzane są 503, trzy błędy, automatyczny rollback,
gotowość 200 i rzeczywista predykcja v1. Nie zatrzymuje to istniejących usług.
To test integracyjny aplikacji, nie demonstracja Docker ani nowy przebieg CI.

Wyniki i pozostałe wymagania: [raport etapu 5](../reports/lesson10_stage5.pl.md).
