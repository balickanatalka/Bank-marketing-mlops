---
brief: Lokalna naprawa potwierdzonych błędów coverage i cytowań; otwarte ograniczenia semantyczne.
tags: [rag, validation, citations, coursework]
---

# Coverage i cytowania — stan 2026-12-16

Naprawiono potwierdzone błędy implementacyjne i wykonano ograniczone testy
bez inferencji LLM. **Nie potwierdzono kompletności RAG na poziomie 90%.**
Pilota 9B nie ponawiano, jego wynik pozostaje niejednoznaczny. Nie podmieniono
modelu, promptu, konfiguracji działających usług ani indeksu Qdrant.

Nowe dowody są w osobnym katalogu
[rag-validator-repair-20261216-8f7adbed](../artifacts/rag-validator-repair-20261216-8f7adbed/).
Szczegóły: `REPORT.pl.md`, `saved-pilot-diagnosis.json`, testy JUnit,
snapshot kodu sprzed zmian oraz kontrola integralności.

## Przyczyny czterech nieudanych przypadków 9B

| Przypadek | Przyczyna potwierdzona zapisanymi śladami | Klasyfikacja |
| --- | --- | --- |
| C01 — AP | Wybrano wartości 0.185046394 i 0.128520557, próg i validation. Odrzucenie nastąpiło w coverage, a nie w walidacji liczb. Przecinki wydzieliły fragmenty „Zaznacz zbiór” i „na którym podano wyniki”; ich słowa nie występowały w wybranych faktach. | Fałszywy sygnał braku informacji z heurystyki językowej. Pozostaje nierozwiązany bezpiecznie w pełnym zakresie. |
| C03 — podział danych | Wybrano dziesięć faktów z czterech dokumentów: LEAKAGE, EXPERIMENT_PROTOCOL, MODEL_CARD i RUNBOOK. Wszystkie wymagane informacje były wybrane, lecz wraz z dodatkowymi faktami nie mieściły się w trzech oknach źródłowych. | Prawidłowa odmowa przy obowiązującym limicie. Nie wolno po cichu usuwać faktów lub cytować czwartego źródła jako trzeciego. |
| C10 — shadow | Etap llm_generation przekroczył 120 s; timeout wystąpił przed oceną coverage/cytowań. | Błąd wykonania, nie odmowa jakościowa ani dowód błędnego JSON. |
| C08 — monitoring | Etap llm_generation zgłosił TimeoutError po wielogodzinnej przerwie w wykonaniu/rejestrowaniu. Następnie zadziałał limit czasu pilota. | Pomiar niewiarygodny. Fizyczna przyczyna przerwy nieustalona; brak dowodu OOM lub awarii coverage. |

W selekcji C01 model 9B także wybrał fakty z czterech dokumentów, więc po
usunięciu samego coverage nadal nie byłoby poprawnego wyniku w limicie cytowań.
Dlatego wyłączenie coverage nie rozwiązuje problemu. Dwa negatywne pytania 9B
pozostały SKIP, a nie zaliczone jako poprawne odmowy.

Thinking w C03 pominął fit wyłącznie na train i oddał angielski fragment;
dotychczasowe coverage oraz self-verifier mimo tego zaakceptowały wynik.
To dowód ograniczeń semantycznych, a nie poprawności całej odpowiedzi.

## Minimalne poprawki ogólne

1. Coverage uwzględnia bezpośrednie dopasowanie tematu w całej autoryzowanej
   selekcji, zamiast zawężać je do dwóch akapitów wskazanych przez ranking.
   Wspólny rok lub sama liczba nie stanowią takiego dopasowania.
2. Wiązanie cytowań sprawdza kolejne dosłowne wystąpienia fragmentu w tym samym
   źródle i sekcji. Pierwsze wystąpienie nie musi tworzyć najkrótszego okna.
   Poprzedni algorytm potrafił odmówić mimo istnienia poprawnego późniejszego okna.
3. Pokrycie faktów liczone jest przez bitowe OR. Powtórzenie jednego faktu nie
   może ustawić bitu innego, nieobecnego faktu. To zabezpiecza rozszerzone
   wyszukiwanie wystąpień przed fałszywym przypisaniem źródeł.
4. Generator respektuje skonfigurowane maximum_citations, także gdy jest mniejsze
   niż trzy; wcześniej korzystał zawsze z domyślnych trzech. Wartość bool jest
   odrzucana jako nieprawidłowy budżet.

Pozostają limity trzech cytowań, 1200 znaków na cytat i dwunastu wybranych faktów.
Zachowano dokładne źródła, sekcje, weryfikację cytatów/liczb/wersji, abstention,
kontrolę injection, końcowego weryfikatora LLM oraz kontrakt i metadane API v1.
Nie dodano odpowiedzi ani aliasów dla pytań pilota.

## Weryfikacja i jej granice

- Nowe niezależne przypadki dotyczą syntetycznej telemetrii turbiny: 14 testów.
  Przed poprawką: **5 FAIL, 9 PASS**. Po poprawce wszystkie są częścią zielonej regresji.
- Pierwszy test po poprawce: **37 PASS** (nowe testy i istniejące testy kontekstu).
- Ograniczona regresja: **155 PASS, 3 celowo wyłączone**, bez SKIP.
  Wyłączone testy czytają zamrożony zbiór lub uruchamiają jego evaluator;
  ich treści pytań nie odczytano. Trzy moduły testów odpowiedzi, kontekstu
  i generalizacji oraz wybrane testy API obejmują liczby, źródła, odmowy,
  injection i zachowanie kontraktu.
- Ruff check oraz format check zmienionych plików: **PASS**.
  Początkowy FAIL formatowania i nieudane próby routingu narzędzi zachowano.
- Ostrzeżenie istniejącej zależności: FastAPI/Starlette deprecjonuje obecny
  adapter httpx w TestClient. Nie zmieniano zależności w tym zadaniu.
- Po zamrożeniu poprawki wykonano wyłącznie analizę deterministycznych funkcji
  na zapisanych selekcjach pilota. To nie jest nowa ocena modeli.
  Thinking C01: liczba sygnałów coverage spadła z trzech do dwóch; 9B C01 nadal
  ma dwa sygnały. Oba warianty nadal odmawiają z powodu rozbicia zdania i słownictwa.
  Kod nie był dalej zmieniany na podstawie tych wyników.
- Nie uruchomiono LLM, retrievalu, embeddingów, DEV20, holdoutu, final_test ani replay.
  Nie ma nowego pomiaru jakości, p95 ani kosztu tokenowego modeli.

Coverage pozostaje heurystyką leksykalną. Nie rozpoznaje niezawodnie parafraz,
zależnych członów zdań i wszystkich relacji między faktami. Zielone unit tests
potwierdzają naprawę wskazanych usterek, nie pełną poprawność semantyczną RAG.
W tym zakresie nie można bezpiecznie usunąć pozostałej blokady AP: brak podstaw
do osłabienia bramki lub obejścia jej specjalną regułą. Dalsza zmiana wymaga
oddzielnego projektu mapowania części pytania na dowody i niezależnej walidacji.

## Pozostałe blokery i priorytety oceny 5,0

Poniższa lista łączy aktualne ustalenia RAG z istniejącą
[macierzą Moodle/PDF](COMPLIANCE_MATRIX.pl.md). Nie zastępuje nowego pełnego audytu.

| Priorytet | Rzeczywista luka | Warunek zamknięcia / miejsce wykonania |
| --- | --- | --- |
| P0, plan RAG | Fałszywe odmowy coverage oraz pominięcia akceptowane przez self-verifier; zbyt szeroka selekcja przekracza budżet cytowań. Brak dowodu >=90%. | Osobny rozwój na niezależnych jawnych przypadkach: mapowanie aspekt–fakt, minimalny kompletny zestaw dowodów, język i poprawne odmowy; później zatwierdzona ocena. Bez reguł dedykowanych pilotowi. |
| P0, bezpieczeństwo | Zachowane skany pip-audit: 6 zgłoszeń w diskcache 5.6.3 i orjson 3.13.0; Trivy: 43 HIGH / 11 CVE. W tych raportach brak wersji naprawczych. | Odświeżyć blokujące skany dla finalnego locka/obrazu i rozwiązać wyniki. To odczyt historycznych dowodów, nie deklaracja aktualnego stanu advisory. Nie wyciszać podatności. |
| P1, lokalna kwalifikacja | Receipt CT wiąże cały src, więc historyczny PASS nie kwalifikuje obecnego zmienionego kodu. Nie wykonano teraz kwalifikacji CT ani pełnej regresji projektu. | Po zamrożeniu finalnego kodu osobno wykonać wymagane kontrole, zachować wynik i powiązanie ze źródłami/runtime. Nie wymaga ponownego final_test. |
| P1, CI i dostarczanie | Brak nowego zielonego CI i dowodu dostarczenia finalnej wersji; publish w workflow wymaga sukcesu wszystkich bramek. | Dopiero po osobnej zgodzie na Git/CI/publikację: czysty runner, blokujące security, obraz/SBOM/provenance, demo tego samego digestu i lineage. Nie zmieniono zasad promocji. |
| P1, człowiek | Niezależna reprodukcja ze świeżego klonu oraz semantyczna recenzja finalnego RAG nadal PENDING. | Rzeczywiste raporty niezależnej osoby. Nowy ukryty zestaw po zamrożeniu i zgodzie; nie iterować na starym holdoucie 83,33%. |
| P2, obrona | Spójne końcowe dowody, ograniczenia i indywidualne zrozumienie przepływu. | Przejść demonstrację i instrukcję odtworzenia; aktualizować deklaracje zgodnie z rzeczywistymi wynikami, bez przypisywania AI roli recenzenta człowieka. |

Monitoring, drift, champion/challenger, rollback i game day mają dowody historyczne
opisane w macierzy. Nie uruchamiano ich ponownie i nie nadano im nowego PASS.
Klasyczny frontend nie jest warunkiem Moodle; obecne Swagger UI wystarcza do
technicznej demonstracji. Bez zgody nie rozpoczęto jego implementacji.

Po zmianie plików na dysku działające procesy zachowały poprzednio załadowany kod.
Nie deklarujemy, że poprawka działa już pod adresami 8034/8036/8038.
Praca kończy się lokalnymi plikami, testami i raportem, bez restartu lub publikacji.
