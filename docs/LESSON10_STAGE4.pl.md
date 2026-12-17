---
title: Zajęcia 10 — kontrolowana promocja lokalnego wydania
updated: 2026-11-29
---

# Zakres i granice

Etap rozszerza [router etapu 3](LESSON10_STAGE3.pl.md). Zmiana w
[shadow_router.py](../scripts/shadow_router.py) dodaje opcjonalny czytnik
aktywnego slotu; bez niego zachowanie BLUE/shadow GREEN pozostaje domyślne.
Nie zmieniono API modeli ani historycznych bundle.

Nowe wydanie uruchamia `release-router` w istniejącej izolowanej sieci.
Zachowuje zaakceptowany router etapu 3 i oba kontenery modeli. Nazwa DNS
jest odrębna, aby próby nie trafiły przypadkowo do starej instancji BLUE.
Odpowiedzi aktywnego demonstratora wydania pobieramy z `release-router`.
Po promocji stary router etapu 3 nadal wskazuje BLUE; nie jest przedmiotem
przełączenia nowego wydania i nie jest publicznym punktem dostępu.

Każde wydanie ma nowy rejestr MLflow/SQLite. Rejestracja kopiuje dokładnie
zweryfikowane pakiety z etapu 1, bez treningu, zmian metryk lub ponownego
pakowania modelu. Nowe packaging run ID są zapisane obok oryginalnych ID.
Żadna istniejąca baza nie jest edytowana. Inicjalizacja champion=1 tworzy
stan początkowy nowego wydania; jedyna promocja BLUE→GREEN zmienia 1 na 2.
Alias challenger=2 pozostaje kandydatem zapisanym dla tego wydania.

Otwarte diskcache i 49 HIGH / 13 CVE nadal blokują publikację obrazu.
Ta operacja kwalifikuje wyłącznie lokalny demonstrator syntetyczny.
Nie zmienia bramek bezpieczeństwa, nie akceptuje podatności, nie buduje,
nie pobiera ani nie publikuje obrazu.

# Kontroler i bramki

[promote_lesson10.Controller](../scripts/promote_lesson10.py) wykorzystuje
istniejące LocalRegistry.check(), challenger(), promote() i rollback().
Nie obniża recall_floor, AP ani wymagań porównania z championem.

Przed zmianą wymaga jednocześnie:

- zgodnego manifestu wydania oraz hashów kodu i konfiguracji;
- kompletnych, zweryfikowanych bundle i manifestów pakietów;
- zgodnych nazw, wersji, hashów modeli, source run ID i packaging run ID;
- właściwego rejestru wydania i aliasów champion=1, challenger=2;
- istniejących bramek walidacyjnych dla obu wersji i braku regresji GREEN;
- liveness, readiness i rzeczywistych predykcji obu slotów zgodnych z v1;
- zgodności obrazu, UID, montażów RO i izolowanej sieci;
- minimum 200 unikalnych, poprawnie ukończonych porównań shadow;
- zerowych błędów i pominięć w próbie oraz całej sesji wydania;
- limitu czasu BLUE 2000 ms i GREEN 500 ms dla każdej obserwacji.

Syntetyczny generator tworzy 200 różnych wektorów cech: wiek 25–74
i previous_contacts 0–3, z jawnym powiązaniem pdays/poutcome.
Nie używa rekordów UCI, etykiet ani final_test/replay. To test kontraktu
i działania; nie pomiar jakości bankowego modelu na nowych klientach.
Zgodność klas i różnice prawdopodobieństw są diagnostyką; jakość modelu
ocenia istniejąca, niezmieniona bramka validation.

Kolektor zapisuje 10 odrębnych partii po 20 rekordów. Rekordów nie
ponawia; pominięte lub błędne nie stają się sukcesami. Zapisuje hashe
wektorów, ID korelacji, wersje, statusy, czasy i agregaty porównania,
bez surowych danych wejściowych. Kontroler sprawdza dokładny zbiór hashów,
unikalność ID, liczniki enqueue/completed oraz brak oczekujących zadań.

# Przełączenie i odzyskanie niedokończonej operacji

[promotion_state.py](../scripts/promotion_state.py) zapewnia blokadę OS
nieblokującą konkurenta, oczekiwaną generację routingu i atomic replace
całego route.json. Katalog sterowania jest montowany RO, a nie pojedynczy
plik: wymiana pliku na hoście jest widoczna w kontenerze bez restartu.
Router nie posiada endpointu do zapisu konfiguracji.

Kontroler serializuje następujące fazy:

1. Sprawdza wszystkie bramki i zapisuje intent w dzienniku z łańcuchem hashów.
2. Blokuje nowe predykcje routera (503) i czeka na opróżnienie ruchu/shadow.
3. Wywołuje promote(2, expected=1, approved=True) w nowym rejestrze.
4. Potwierdza alias i zapisuje registry_green wraz z receipt MLflow.
5. Ustawia GREEN w fazie verifying z ważnością 5 s i sprawdza rzeczywisty HTTP.
6. Ponownie sprawdza integralność, aliasy i ważność fazy weryfikacji.
7. Ustawia active GREEN, ponownie potwierdza HTTP i dopiero zapisuje committed.

Żądanie już rozpoczęte przechwytuje jeden slot i nie zmienia go w trakcie.
Faza blocked jest celową krótką przerwą demonstratora. Nie ma fallbacku
maskującego błąd BLUE/GREEN. GREEN jako aktywny slot nie generuje kopii
shadow do samego siebie. Kontrakt v1 i X-Request-ID pozostają zachowane.

Alias MLflow i plik nie są transakcją. Zwykły błąd aktywacji uruchamia
kompensację: blokada routingu, weryfikacja BLUE, istniejący rollback receipt,
champion=1, sprawdzenie BLUE, active BLUE i potwierdzenie HTTP. Przy twardym
przerwaniu między aliasem a routingiem pozostaje blocked. Jawne recover()
odtwarza BLUE na podstawie dziennika i receipt. Blokada OS zwalnia się po
śmierci procesu; sam pozostawiony plik blokady nie oznacza zajętej blokady.

Recover odrzuca już zatwierdzone GREEN. Nie jest monitoringiem ani
automatycznym rollbackiem działającego wydania z etapu 5. Nieznany alias,
uszkodzony dziennik lub brak wiarygodnego receipt pozostawia blokadę
i wymaga diagnozy operatora; nie naprawiamy ręcznie historii MLflow.
Jedno wydanie dopuszcza jedną próbę aktywacji; ponowna kwalifikacja wymaga
nowego katalogu i wydania. Hashy nie przedstawiamy jako podpisów wydawcy.

# Odtworzenie i testy

Wymagane są implementacje etapów 1–4, środowisko z uv.lock, istniejący
zweryfikowany lokalny obraz oraz działające sloty etapu 2 i dowody etapu 3.
Nowy klon bez nieopublikowanych plików/obrazu nie jest gotowym środowiskiem.
Przy braku obrazu skrypt kończy się błędem; nie wykonuj build ani pull bez zgody.

Poniższe polecenie wykonuje promocję wyłącznie nowego wydania demonstracyjnego:

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:MLFLOW_ENABLE_TELEMETRY = 'false'
$env:MLFLOW_DISABLE_AGENT_HINT = '1'
# $stage3Plan i $stage3Sha256: niezależnie zatwierdzony plan etapu 3 i jego hash.
$output = 'artifacts/lesson10/stage4-live-' + [guid]::NewGuid().ToString('N')
.\.venv\Scripts\python.exe -B -m scripts.run_promotion_demo `
  --stage3-plan $stage3Plan --stage3-sha256 $stage3Sha256 --output $output --execute
if ($LASTEXITCODE -ne 0) { throw 'Promocja nie została potwierdzona; zachowaj nowy katalog i sprawdź dziennik' }
```

Wyjście istniejące, spoza artifacts/lesson10 lub wewnątrz przygotowanego
workspace modelu jest odrzucane. Pakiety i kod runtime są kopiowane,
istniejące dowody nie są nadpisywane. Nowe SQLite i duże artefakty pozostają
w ignorowanym artifacts; nie dodawaj ich do Git.

Testy bramek i transakcji korzystają z rzeczywistego MLflow/SQLite,
syntetycznego transportu oraz nowych katalogów testowych:

```powershell
$env:BANK_PROMOTION_TEST_EVIDENCE = $stage1Evidence
.\.venv\Scripts\python.exe -B -m pytest tests/test_lesson10_promotion.py -q -p no:cacheprovider `
  --basetemp ('artifacts/lesson10/stage4-tests-' + [guid]::NewGuid().ToString('N'))
```

Stage1Evidence musi pochodzić z wcześniej zweryfikowanego etapu 1.
Bez zmiennej testy lokalne wskazują zaakceptowany katalog tej pracowni.
Testy HTTP poniżej nie wykonują kolejnej promocji. Sprawdzają istniejące wydanie:

```powershell
$env:BANK_PROMOTION_HTTP_TESTS = '1'
$env:BANK_PROMOTION_RELEASE = $output
$env:BANK_PROMOTION_MANIFEST_SHA256 = $trustedReleaseManifestSha256
.\.venv\Scripts\python.exe -B -m pytest tests/test_lesson10_promotion_http.py -q -p no:cacheprovider
```

Jawne recover wymaga zbudowania Controller dla tego samego nowego katalogu,
z zaufanym hashem release.json, LocalRegistry tego wydania i ReleaseIO
z jego runtime-plan. Wywołaj controller.recover() dopiero po odczycie
dziennika. Nie uruchamiaj go dla committed; taka operacja zostanie odrzucona.

Wyniki, pełne identyfikatory i znane ograniczenia:
[raport etapu 4](../reports/lesson10_stage4.pl.md).
