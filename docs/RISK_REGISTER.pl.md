---
title: Rejestr ryzyk projektu i lokalnego demonstratora
updated: 2026-12-15
---

# Skala i odpowiedzialność

Prawdopodobieństwo i wpływ: N — niski, S — średni, W — wysoki.
Właścicielem każdego ryzyka jest autor projektu. Status otwarty oznacza
brak pełnego dowodu redukcji; sama dokumentacja nie jest akceptacją ryzyka.

| ID | Ryzyko | P/W | Kontrola i następny krok | Status |
| --- | --- | --- | --- | --- |
| R01 | Podatności zależności i obrazu | S/W | Zachować blokujące skany; aktualny audyt całego locka, bez ignorowania zgłoszeń | Otwarte; audyt 2026-12-15 wykrył diskcache, filelock i orjson; filelock poprawiono do 4.3.0. Wynik końcowy i skan obrazu są w aktualnej macierzy dowodów |
| R02 | Świeży klon bez lokalnych dowodów i obrazu demo | W/W | Istnieją syntetyczne przygotowanie, obowiązkowy CT i automatyczny staging tego samego digesta | Otwarte: wymagany zielony zdalny przebieg oraz odtworzenie przez niezależną osobę |
| R03 | Awaria GREEN po promocji | S/W | Monitor kolejnych błędów, weryfikacja BLUE, rollback i test API | Ograniczone testem aplikacji; Docker wymaga osobnego przebiegu |
| R04 | Alias i routing zmienione tylko częściowo | S/W | Blokada, CAS, intent/receipt, resume; nieznany stan pozostaje blocked | Ograniczone; brak transakcji rozproszonej |
| R05 | Awaria BLUE/routera/rejestru/hosta | S/W | Blokada i diagnoza, zaufana kopia; nie deklarować skutecznego rollbacku | Otwarte; brak pełnego odtwarzania hosta |
| R06 | Zatrzymanie procesu monitora | S/W | Bounded CLI kończy pracę po limicie; operator utrzymuje nadzór | Otwarte; brak instalacji watchdog jako usługi |
| R07 | Zbyt czuły próg lub wolna detekcja | S/S | Trzy kolejne błędy, reset po sukcesie, czasy prób; skalibrować na obciążeniu | Otwarte; 500 ms to próg roboczy |
| R08 | Wyniki syntetyczne uznane za jakość UCI | S/W | Raportować źródło i liczebność; nigdy nie traktować demo jako pomiaru AP bankowego modelu | Ciągła kontrola |
| R09 | Przeciek informacji lub dryf historycznych danych | S/W | Bez duration, podział chronologiczny, replay tylko do oceny monitora; CT na innych kohortach | Otwarte; ocenę i syntetyczny CT dodano w zajęciach 12, nowe rzeczywiste dane wymagają osobnego procesu |
| R10 | Ujawnienie PII/sekretów/dużych artefaktów | S/W | Syntetyczne demo, ignorowane artefakty, bez payloadów w dzienniku, skan historii | Ciągła kontrola; brak nowego skanu historii w etapie 5 |
| R11 | Publiczne API bez auth i limitów hosta | S/W | Izolowana sieć demo; nie wystawiać na Internet | Poza zakresem demonstratora; wymagane zabezpieczenia przed publikacją |
| R12 | Nierzetelna deklaracja poziomu 5,0 | S/W | Mapa dowodów, rozróżnienie implementacji/testu/CI i braków | Otwarte: bezpieczeństwo, staging CI i jakość RAG; SLO ma osobny pomiar 30 min, CT odrębny demonstrator |
| R13 | Brak etykiet lub nieaktualny agregat | S/S | Nie publikować fikcyjnej jakości; report_valid=0 dla starego/obcego raportu, minimum 50 etykiet i obie klasy | Ograniczone testami; brak powiadomień zewnętrznych |
| R14 | Niepełne metryki przy wielu workerach API | S/S | Jeden worker; osobny rejestr procesu i kontrola kardynalności | Otwarte przed skalowaniem multiprocess |
| R15 | Błędne uznanie krótkiego testu za spełnienie SLO | S/W | Bramka minimum 1800 s / 1500 żądań, mianowniki i profil | Ograniczone pomiarem 1800/1800, p95 klienta 47 ms; dotyczy konkretnego obrazu i syntetycznego obciążenia |
| R16 | Zawodne oszacowanie jakości bez etykiet | W/W | Zamrożona kalibracja i porównanie z etykietami; brak promocji z proxy | Otwarte; MAE AP około 0,199 w replay |
| R17 | Ponowne użycie oceny lub niepełne zdarzenie CT | S/W | Role, unikalne ID, kolejność czasowa, checksums i consumed.json; brak powtórnego treningu eventu/okna | Ograniczone testami; twarda awaria wymaga diagnozy |
| R18 | Pomylenie wersji 1/2 między rejestrami cykli | S/W | Identyfikować cykl, run ID i receipt SHA; zachować parent receipt i kopie źródeł | Otwarte przed zewnętrznym rolloutem; sam numer wersji nie wystarcza |
| R19 | Nieistotna odpowiedź RAG lub niewłaściwa odmowa | W/S | Publiczny allowlist, filtr w retrieverze, sprawdzane cytaty, brak narzędzi, recenzja związana z pełnymi hashami źródeł/kodu/runtime | Otwarte; historyczny v8: 35 pytań, terminy 83,33%; późniejszy zestaw 20 pytań to regresja po poprawkach, nie niezależny holdout. Bez akceptacji semantycznej |
| R20 | Latencja RAG uznana za SLO klasycznego ML | S/S | Osobny próg p95 RAG 30 s i raport tokenów; bramka nie zastępuje SLO predykcji 0,5 s | Otwarte przed końcową ewaluacją bieżącego indeksu |
| R21 | Powtarzanie doboru na final_test | S/W | Osobny freeze i ledger zużycia; brak fit/promocji, blokada ponownej próby po przerwaniu | Ograniczone testami syntetycznymi; rzeczywisty final_test czeka na zamrożone końcowe wydanie |

Historyczny [raport łańcucha dostaw](CI_SUPPLY_CHAIN.pl.md) opisuje 2026-11-29.
Aktualny stan z 2026-12-03, nowe zależności i dowody opisuje
[raport gotowości](../reports/readiness_20261203.pl.md).
