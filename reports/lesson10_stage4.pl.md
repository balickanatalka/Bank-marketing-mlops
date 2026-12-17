---
title: Zajęcia 10 — dowody kontrolowanej promocji BLUE do GREEN
updated: 2026-11-29
---

# Wynik i zakres

PASS funkcjonalny: wykonano jedną potwierdzoną promocję BLUE v1 → GREEN v2
w nowym lokalnym wydaniu syntetycznym. Nowy release-router i champion
w rejestrze wydania wskazują wersję 2; BLUE v1 pozostaje dostępny.
Inicjalizacja champion=1 była stanem początkowym nowego rejestru.
Przejścia w izolowanych rejestrach testowych nie zmieniają tego demonstratora.

FAIL istniejących bramek bezpieczeństwa pozostaje: diskcache oraz
49 HIGH / 13 CVE. Nie wykonano nowego skanu, nie zaakceptowano podatności
i nie opublikowano obrazu. Brak monitorowania i automatycznego rollbacku
zatwierdzonego GREEN — to kolejny, osobno zatwierdzany etap.

[Kontroler, ograniczenia i odtworzenie](../docs/LESSON10_STAGE4.pl.md).

# Wydanie i lineage

- Release ID: `demo-fd139f6620e740f8a723a531c1791c00`.
- Projekt Compose: `bank-l10s4-e2774a54e82f`.
- Router container: `8a4855df27d2b12b5ea1f96a446b7e3cda96b163a997c2f12a2684b06c360b0c`.
- Dowody: `artifacts/lesson10/stage4-live-d15a21e5d18b40b9a4e00616e0535daf/`.
- Dowody implementacji: `artifacts/lesson10/stage4-implementation-20261129T020040Z-e6666d28/`.
- Manifest wydania: `control/release.json`, SHA-256
  `c1af96d7329a282dede208d65ce40d25e8fbf92afa4a7f8846e61475d2297260`.
- Obraz/index: `sha256:0124eddc154c5ab2ca43e7bc137db738c144da26989054a9fc8d1dab7752d23c`.
- Manifest platformy: `sha256:2732ebf8f143dea17f30bdb1475e2be432c771b948b922c7b81dec1be1e7ea31`.
- Konfiguracja obrazu: `sha256:192de2a65dd159ae4a601f4926bdaf09e86e652b994b2e9f4d636e3ff2036d55`.
- Plan etapu 3 SHA-256: `f46ed0d8cdaedfe18db91e6222a24b46c615347f0a406acac308cd2968343586`.
- HEAD: `d55f7eb27021e176c237058914bb2c5f12ae5ce3`, bez commita tej implementacji.

| Identyfikator | BLUE | GREEN |
| --- | --- | --- |
| Wersja | 1 | 2 |
| Hash modelu | `ceda11d625e8c442124c0b8bc612f7791fbb7f370fb27e55309f266fa9a80533` | `2bdd501cebad1bec4b31afdea01ca28026a160d0c007961a464de43b026e5c95` |
| Source run ID | `2ee1d7ad66bb47a1a48a651903c49b56` | `8cde59e96e904bf3a56dc814d2846a17` |
| Oryginalny packaging run ID | `5777c7ae19ed40d28fd165e5bcf21fde` | `d4b8a70d280c4248bcca652b2f393ef1` |
| Packaging run ID nowego wydania | `d5c21a2ff3824bfca936cfc357568779` | `d0501828370d407093aabf48e63d9f43` |
| Experiment ID nowego rejestru | 1 | 1 |

Manifest wiąże konfigurację, policy, kopie kodu, rejestr, dane syntetyczne,
modele i dostępne dowody pochodzenia obrazu. Nowy kod RO ma własne hashe;
nie jest objęty SBOM/provenance historycznego obrazu. Nie deklarujemy
weryfikacji podpisu wydawcy ani produkcyjnego wdrożenia.

# Bramki przed jedyną promocją

| Bramka | Rzeczywisty wynik |
| --- | --- |
| Bundle, receipt, manifest pakietu i kod/konfiguracja wydania | PASS |
| Wersje 1/2, nazwa, hash modelu, lineage i rejestr | PASS |
| BLUE/GREEN liveness i readiness oraz HTTP v1 | PASS |
| Obraz, nie-root, RO, sieć internal, brak portów hosta | PASS |
| AP większe od dummy 0,5 | 1,0 dla obu — PASS |
| Recall nie mniejsze od istniejącego floor 1,0 | 1,0 dla obu — PASS |
| GREEN bez regresji AP/recall względem BLUE | PASS |
| Unikalne ukończone obserwacje shadow | 200/200 — PASS |
| Błędy i pominięcia w próbie oraz całej sesji wydania | 0 — PASS |
| Opróżnienie kolejki / zadań przed aliasem | PASS |
| Limit każdej obserwacji BLUE 2000 ms / GREEN 500 ms | PASS |
| Oczekiwana generacja 0 i champion=1 / challenger=2 | PASS |

Nie obniżono progów. Metryki dotyczą syntetycznego validation z etapu 1,
nie jakości na nowych klientach UCI. Final_test i replay pozostają poza
wyborem modelu. Shadow nie ma etykiet i nie zastępuje tej bramki jakości.

# Shadow i pomiary

Dziesięć plików shadow-batch-00…09.json i połączony shadow.json zawierają
200 różnych hashów wektorów oraz 200 różnych ID korelacji. Liczniki próby:
blue_completed=200, shadow_enqueued=200, shadow_completed=200, błędy=0,
pominięcia=0. Licznik całej sesji w chwili zakończenia próby ma 201 poprawnych
kopii, ponieważ obejmuje również wcześniejszą kontrolną predykcję.

| Czas dla 200 obserwacji | Średnia | p95 | Maksimum |
| --- | --- | --- | --- |
| BLUE | 8,28 ms | 9,32 ms | 16,90 ms |
| GREEN | 11,56 ms | 13,25 ms | 15,59 ms |
| Klient routera | 15,38 ms | 17,41 ms | 29,07 ms |

Klasy zgodne w 200/200 przypadkach; największa różnica prawdopodobieństwa
0,05644604257324527. To lokalny test działania, nie benchmark ani SLO.
W dowodach nie zapisujemy surowych rekordów wejściowych.

# Dowód przełączenia i testy odrzucenia

Journal ma kolejno intent, registry_green i committed, z łańcuchem hashów.
Promotion-result.json potwierdza champion=2, challenger=2, active GREEN v2,
generację 3 oraz zaliczone bramki. Zmiana nastąpiła bez restartowania modeli
lub routera wydania. Weryfikacja HTTP po aliasie i po active potwierdziła
rzeczywistą predykcję GREEN oraz zgodność X-Request-ID.
Końcowy final-confirmation.json ponownie potwierdza HTTP v2, healthy,
brak portów hosta i zachowanie identyfikatorów oryginalnych slotów.

Testy bramek i transakcji korzystają z rzeczywistych, nowych rejestrów
SQLite/MLflow oraz syntetycznego transportu HTTP. Obejmują poprawną promocję,
uszkodzony bundle, niewystarczającą jakość, błędną wersję, niedostępny GREEN,
niezaliczony lub niepełny shadow, konflikt generacji, równoległą blokadę,
przerwanie po aliasie, błędny rzeczywisty wynik transportu, wygaśnięcie
weryfikacji i brak wygaszenia ruchu. Odrzucenie przed intent zachowuje BLUE;
przerwanie po aliasie blokuje ruch i jawne recover odtwarza BLUE. Błąd
aktywacji jest kompensowany. Recover odrzuca zakończone committed.

Faktycznie wykonane końcowe zestawy: **27 PASS** w unit-final.xml,
**35 PASS** regresji dotychczasowego routera w router-regression.xml
i **4 PASS** rzeczywistego HTTP w http-after.xml. Łącznie 66 różnych
scenariuszy, bez skipów w tych przebiegach. Wcześniejsze przebiegi 25 PASS,
2 PASS i 13 PASS stanowią zachowane dowody etapowe, nie dodatkowe testy
w tej sumie. Ruff check, format --check i git diff --check: PASS.
MLflow/SQLAlchemy zgłasza ostrzeżenie deprecacji noload.
Końcowy pytest odnotował anomalny czas całkowity 39044,10 s; nie używamy
tej wartości do oceny wydajności. Pomiary 200 obserwacji pochodzą z osobnego,
zapisanego przebiegu demonstratora i mają wyłącznie charakter ilustracyjny.

Pierwsza próba demonstracji została zachowana jako FAIL:
`artifacts/lesson10/stage4-live-b04d66801ff14d8283015557512dd100/`.
Zbieranie 200 obserwacji jednym poleceniem przekroczyło limit procesu;
sesja miała też jeden timeout shadow. Nie promowano GREEN, champion i routing
pozostały BLUE. Usunięto tylko jej własny router, aby nie pozostawić kolizji
DNS release-router; rejestr i dowody zachowano. Następna próba ma nowy katalog.
Poprawiono zapis kolektora na partie i kontrolę błędów całej sesji.
Nie podniesiono timeoutów modeli ani progów jakości i nie zaliczono
nieudanej próby jako sukcesu.

# Zachowanie stanu i dalszy etap

Kontrola integralności obejmuje 28323 pliki zastanego stanu. Jedyną
autoryzowaną zmianą wcześniejszego kodu jest scripts/shadow_router.py.
Pozostałe 28322 pliki są bajtowo niezmienione, w tym notebooki, dane UCI,
modele, dvc.lock, istniejące bazy i dowody etapów 1–3. Wynik PASS zapisano
w integrity-after.json. SHA-256 notebooka 01:
`bde4cafc0f78de987ff3aff2edd20e8b5002fc80781574b56292b57ba7f0bbc9`.
HEAD i indeks są niezmienione; indeks pusty. Prywatne dokumenty pozostają
lokalne, ignorowane i nieśledzone. Wcześniejsze zmiany użytkownika zachowano.
Source-validation.json potwierdza zgodność uruchomionych kopii kodu z
bieżącymi źródłami, poprawność odnośników i brak znalezisk w ograniczonym
skanie wzorców sekretów, prywatnych ścieżek i binariów nowych plików.
Dokładny spis nowych plików, w tym lokalnych dowodów z hashami, zawiera
stage4-file-inventory.json w katalogu dowodów implementacji. Artefakty
z bazami/modelami i lokalnymi ścieżkami pozostają ignorowane przez Git.

Nie wykonano stagingu, commita, pusha, build/pull/publish obrazu, zmian CI
ani operacji DVC. Stary router BLUE i oba modele zachowano. Nowy rejestr
wydania zawiera jedyne aliasy zmienione przez demonstrację.

Etap 4 zapewnia manifest poprzedniej i aktywnej wersji, CAS, blokadę,
dziennik oraz rozpoznawanie nieukończonej operacji dla etapu 5. Nie zawiera
automatycznego wykrywania awarii zatwierdzonego GREEN ani jego rollbacku.
Uszkodzenie dziennika/receipt, przerwanie wewnątrz zapisu aliasu lub ręczne
obejście wrappera MLflow może wymagać diagnozy operatora; nieznany stan
jest blokowany, a nie automatycznie akceptowany.
