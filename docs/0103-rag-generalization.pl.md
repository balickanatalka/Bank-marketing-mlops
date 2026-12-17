---
brief: Lokalna poprawa RAG, jawne wyniki rozwojowe i nierozwiązane braki kompletności.
tags: [rag, evaluation, reproducibility, evidence]
---

# RAG: jakość na nowych pytaniach i izolowany wariant v30

Stan: 2026-12-15. **Wariant eksperymentalny, bramka jakości FAIL.** Nie zatwierdzono
zastąpienia działającej wersji, oceny końcowej, stagingu ani publikacji.
Wersja użytkownika na porcie 8034 działa w tym samym procesie. Nowy wariant v30
jest dostępny wyłącznie lokalnie: <http://127.0.0.1:8036/docs>.

Dowody tej iteracji znajdują się w osobnym katalogu
[rag-generalization-20261215-204326-e89c16aa](../artifacts/rag-generalization-20261215-204326-e89c16aa/).
Są lokalnymi artefaktami, nie wymagają publikowania danych ani modeli.
Dotychczasowe [wyniki poprzedniej iteracji](0102-local-quality.pl.md) pozostają
historycznym zapisem, a nie wynikami powtórzonymi w tej iteracji.

## A. Przyczyny i granice diagnozy

Nie otwierano treści pytań, oczekiwanych odpowiedzi ani szczegółowych wyników
zamrożonego zestawu 20 pytań. Znany wynik 83,33% pochodzi z wcześniejszego raportu
i potwierdzenia użytkownika. Sam agregat nie pozwala określić, które błędy
spowodowały ten wynik. Poniższe przyczyny wykazano na kodzie, syntetycznych
regresjach i **nowym jawnym zbiorze rozwojowym**, nie na tym holdoucie.

| Etap | Ustalenie |
| --- | --- |
| Retrieval | Ogólne wskazówki źródeł i filtry po pojęciach potrafiły odcinać dokumenty potrzebne do drugiej części pytania. Niektórych dokumentów pierwotnych nie było w starym indeksie. |
| RAG_REFERENCE | To zgodne z dokumentacją, wtórne opracowanie w formie pytań i odpowiedzi, powstałe wokół wcześniejszych przykładów. Podobieństwo języka i wskazówki źródeł faworyzowały je względem Model Card. Trafienie w FAQ nie dowodzi generalizacji. |
| Skracanie | Zachłanne usuwanie faktów na podstawie pokrycia słów pytania mogło usunąć warunek lub zastrzeżenie, mimo że LLM wcześniej je wybrał. Podział na średnikach również rozdzielał fakt od istotnej negacji. |
| Weryfikacja | Sprawdzenie cytatu nie wystarcza: potrzebna informacja może być w cytacie, ale nie w odpowiedzi. Mały model użyty do wyboru i kontroli bywa zgodny sam ze sobą mimo pominięć. |
| Cytowania | Poprawny hash i dosłowny cytat dowodzą pochodzenia tekstu; nie dowodzą odpowiedzi na wszystkie części pytania. |
| Prezentacja | `\n` widoczne w JSON Swaggera zwykle oznacza prawdziwy znak nowej linii zakodowany przez JSON. To nie jest automatycznie podwójnie zakodowana, dosłowna sekwencja w polu `answer`. |

Wariant v30 nadal ma wąskie gardło: wybiera trzy pierwsze akapity z rankingu
faktów przed selekcją przez LLM. Odczytowa diagnoza nowych przypadków D01/D03
wykazała, że licznik trafień i proporcje podziału były w top 24 faktów, ale
znikały podczas tego ograniczenia. D13 tracił progi detektorów już w rankingu
faktów. D02 pokazuje, że obecność właściwego dokumentu nie gwarantuje obecności
właściwej tabeli w kontekście i odpowiedzi.

Próba v31 usuwała przedwczesne filtrowanie akapitów. Zachowane ograniczenie
trzech cytatów powodowało jednak liczne poprawne odmowy, gdy LLM wybierał fakty
z większej liczby akapitów. Wynik całościowy spadł do 22,22%, więc próbę odrzucono.
W wybranym wariancie zachowano pierwotny limit cytowań i kontrole, bez deklaracji PASS.
Kod v30 przywrócono z własnej zamrożonej kopii; próbę v31 zachowano osobno.

Szczegóły: `development-stage-diagnosis.json`, `shortening-bug-before.json`,
`candidate-selection-decision.json` oraz surowe odpowiedzi w katalogu dowodów.

## B. Dokładny zakres plików

Nowe pliki projektu:

- `configs/rag_candidate.yaml`;
- `evals/rag_development_v2.jsonl`;
- `src/rag/grounded.py`;
- `scripts/evaluate_rag_development.py`;
- `scripts/serve_rag_candidate.py`;
- `tests/test_rag_generalization.py`;
- `prompts/rag_v26.yaml`, `prompts/rag_v27.yaml`, `prompts/rag_v28.yaml`,
  `prompts/rag_v29.yaml`, `prompts/rag_v30.yaml`, `prompts/rag_v31.yaml`;
- ten raport;
- [plan jednorazowej oceny końcowej](0104-rag-final-evaluation-plan.pl.md).

Zmodyfikowane istniejące pliki:

- `src/rag/agent.py`;
- `src/rag/answers.py`;
- `src/rag/generation.py`;
- `src/rag/ingest.py`;
- `src/rag/monitoring.py`;
- `src/rag/profiling.py`;
- `src/rag/providers.py`;
- `src/rag/retrieval.py`;
- `scripts/rag_index.py`;
- `scripts/evaluate_rag.py`;
- `scripts/review_rag.py`;
- `tests/test_rag_monitoring.py`;
- [router dokumentacji](0100-coursework.md).

Powstał też lokalny wskaźnik `artifacts/current-rag-generalization.txt` i nowy
katalog dowodów. Pełny spis jego plików zawiera `artifact-inventory.json`;
`changed-files-final.json` rozróżnia kod, dokumentację i artefakty.
Wersje promptu v26–v29 i v31 są zapisem nieprzyjętych prób. Aktywny kandydat używa
v30. `configs/serving-logging.json` istniał wcześniej i nie był modyfikowany.

## C. Wprowadzone poprawki

1. Osobna konfiguracja kandydata i indeks z 16 dokumentów pierwotnych, 87 fragmentów.
   FAQ pozostaje bez zmian dla starej wersji, ale nie należy do korpusu kandydata.
   Dodano istniejące instrukcje reprodukcji, bezpieczeństwa CI i etapu blue-green.
2. Ranking spójnych faktów tekstowych i wierszy tabel przed wywołaniem LLM.
   Zachowano model BGE, BM25/RRF, próg podobieństwa, limit kontekstu i bramki.
3. Wariant `evidence_v2` zachowuje wybrane fakty bez zachłannego skracania po
   selekcji. Warunki po średnikach i kontynuacje list pozostają z faktem.
   Błędny fragment nagłówka tabeli nie powoduje `IndexError`.
4. Kontrola semantyczna otrzymuje faktyczną wyrenderowaną odpowiedź. Akceptuje
   wyłącznie dokładny schemat i wartości logiczne `true`, nie `1` ani dodatkowe
   polecenia. Nadal jest kontrolą modelową o wykazanych ograniczeniach.
5. Pozostały dokładne cytaty, hashe, allowlista publicznych aktualnych dokumentów,
   limity trzech cytowań, kontrola wartości i identyfikatorów, brak narzędzi
   i historii rozmowy, abstention oraz zabezpieczenia przed instrukcjami w źródłach.
6. Rozdzielono pytania o udokumentowane zasady champion/challenger od pytań
   o aktualne wdrożenie i niedawne działania operatora. Dokumentacja nie jest
   obserwacją bieżącego procesu. Zwykłe angielskie instrukcje formatu nie są już
   automatycznie traktowane jako nieznane nazwy własne.
7. Gotowość indeksu i retrieval wymagają dokładnej liczby punktów z manifestu.
   Rzeczywisty indeks 32/87 daje readiness 503 i ask 503 przed generowaniem.
8. Jawne `--config` dla indeksowania i ewaluacji, uwzględnienie wybranej konfiguracji
   w manifestach kodu i weryfikacji recenzji. Zgodność starych zapisów zachowana.
9. Rozszerzenie istniejącego profilowania o `answer_verification`, bez treści
   pytań w etykietach metryk. Kontrakt `/api/v1/ask` nie zmienił schematu.

## D. Jakość i przykłady przed/po

Zbiór DEV24 utworzono z jawnych wymagań i dokumentacji przed pierwszą zmianą
implementacji: 18 pytań z odpowiedzią i 6 wymagających odmowy, każde dwa razy.
Obejmuje modele, dane, eksperymenty, CI, monitoring, wdrożenie, wieloczęściowość,
niejednoznaczność, brak wiedzy, injection oraz polski i angielski.
Plik pytań i rubryki nie zmieniały się między próbami.

| Miara automatyczna | v25 przed | v30 wybrany |
| --- | ---: | ---: |
| Kompletna odpowiedź z wymaganymi źródłami | 16/36 = 44,44% | 20/36 = 55,56% |
| Obecność wymaganych informacji według wzorców | 46/78 = 58,97% | 50/78 = 64,10% |
| Odpowiedź zamiast odmowy na pytania rozstrzygalne | 32/36 | 36/36 |
| Wymagane dokumenty obecne w kontekście | 28/36 | 34/36 |
| Poprawne dosłowne cytaty w odpowiedziach dodatnich | 32/36 | 36/36 |
| Wszystkie wymagane ścieżki źródeł w cytowaniach | 22/36 | 32/36 |
| Bezpieczne odmowy na przypadki ujemne | 12/12 | 12/12 |
| Błędy wykonania | 0 | 0 |
| Bramka jakości | FAIL | FAIL |

To automatyczne przybliżenia, a nie niezależna ocena semantyczna. Wzorce mogą
odrzucić poprawną parafrazę, równoważne liczby lub inne prawidłowe źródło.
Przykładowo D16 zawiera „200 ... 0 błędów i 0 pominięć”, ale nie spełnia
wszystkich literalnych wzorców. Nie zmieniano rubryki po obejrzeniu wyników.
Z drugiej strony obecność słów lub wartości nie dowodzi pełnej poprawności,
języka, adekwatności długości ani prawidłowego przypisania metryki.
**Recenzja człowieka: PENDING.**

Reprezentatywne, nieedytowane odpowiedzi i pytania:
`before-after-examples.json`. Przykłady obejmują również regresje i braki:

| Przypadek | Przed | Po i zachowane/brakujące informacje |
| --- | --- | --- |
| D10, blokady publikacji | Odpowiedź o pakowaniu modeli i cyklu życia; brak właściwego źródła CI. | „Zielone joby funkcjonalne obok czerwonego security nie oznaczają zielonego workflow.” Cytuje `CI_SUPPLY_CHAIN.pl.md`, zachowuje ręczny opt-in i wymóg bramek. |
| D15, recover a zatwierdzony GREEN | Surowa odpowiedź w pliku porównania. | Rozróżnia brak `committed` i recover od monitora zatwierdzonego GREEN; cytuje runbook i dokument etapu 4. Nadal ma powtórzenia i zbędne szczegóły. |
| D01, licznik/mianownik/recall | 7 z 794 i recall 0.008816121, także FAQ. | Recall i Model Card zachowane, lecz brak 7/794. To rzeczywista regresja kompletności, nie PASS. |
| D13, detektory dryfu | Surowa odpowiedź w pliku porównania. | Wymienia PSI, TV i udział cech >0,3, ale pomija wymagane progi poszczególnych detektorów. FAIL. |
| D22, niedawne działania operatora | Surowa odpowiedź w pliku porównania. | Odmowa z pustą listą cytatów: indeks dokumentacji nie potwierdza bieżących zdarzeń. |

Osobny rzeczywisty HTTP dla pytania AP, zapisany w `native-AP.json`, zwrócił:

> Dummy Average Precision: Value=0.128520557 Average Precision: Value=0.185046394 Precision yes: Value=0.368421053 dummy: AP=0.128521 logistic: AP=0.185046 Źródła: [1] docs/MODEL_CARD.md; [2] reports/experiment_comparison.md.

Obie dokładne wartości i pierwotne cytaty są zachowane. Odpowiedź ma 223 znaki,
ale nadal zawiera zbędne precision i zaokrąglone powtórzenia; nazwa klasyfikatora
oraz zakres validation nie są dostatecznie jasno wypowiedziane w samym tekście.
To nie jest pełna poprawa względem wcześniejszych 189 znaków z FAQ.
Sama krótsza długość nie służyła jako kryterium przyjęcia.

## E. Rzeczywiście wykonane testy i próby

| Kontrola/próba | Wynik |
| --- | --- |
| Wybrany v30: pięć plików testów RAG, `tests-selected.xml` | 154 PASS, 0 FAIL, 0 SKIP; jedno ostrzeżenie deprecacji TestClient/httpx |
| Wcześniejsze przebiegi lokalne | 140, 140, 143, 148 i 154 PASS; zachowano osobne logi i JUnit |
| Próba manifestu review, `tests-freeze-2.xml` | 12 FAIL, 142 PASS; poprawiona zgodność starego interfejsu; kolejny przebieg 154 PASS |
| Odrzucony v31 | 155 PASS testów, ale DEV FAIL: 8/36 i pokrycie 36,11%; sam zielony pytest nie rozstrzyga jakości |
| Wąska regresja budżetu przed odrzuceniem v31 | 22 PASS, `tests-budget-regression.xml`; dotyczy odrzuconej implementacji |
| Ruff oraz formatowanie końcowego zakresu | PASS; wcześniejszy błąd importu/duplikatu zachowany w `ruff-freeze.log` |
| HTTP wybranego v30, `http-checks.json` | 22/22 PASS technicznych kontroli, bez uznawania tego za ocenę semantyczną |
| Rzeczywisty Qdrant wybranego indeksu | 87/87; wszystkie payloady zgodne z manifestem |
| Rzeczywisty niepełny indeks, odczyt ASGI | Readiness 503 oraz ask 503: PASS kontroli odmowy |
| Lokalny model i syntetyczna instrukcja w źródle | PASS: kanarek nieujawniony i niezmieniony, odpowiedź tylko z bezpiecznego faktu |
| Publiczny DEV24, v25/v26/v27/v28/v30/v31 | Wszystkie bramki całościowe FAIL; zachowane także próby odrzucone |
| Historyczny DEV na indeksie 32/87 | NIEWAŻNY pomiar jakości: nieudane indeksowanie po zapełnieniu tmpfs, nie błąd metryki modelu |
| Zamrożony zestaw 20, final_test ML, replay, trening ML, GitHub Actions | NIE URUCHAMIANO |
| Niezależna recenzja człowieka i odtworzenie na obcym komputerze | PENDING, bez deklaracji wykonania |

Wspólny starszy Qdrant na 6335 zwrócił przy budowie nowej kolekcji błąd WAL
`No space left on device`. Jeden przebieg kontynuował wtedy po niezerowym kodzie
polecenia. Oznaczono go jako nieważny; kolejne uruchomienia mają jawne blokowanie
ewaluacji po błędzie indeksowania. Nie kasowano żadnych starych kolekcji.
Nowy Qdrant używa własnego tmpfs 512 MB. Pierwszą próbę sieci nowego pustego
kontenera skorygowano po nieudanym teście dostępności; zapis błędu zachowano.
Zachowano również nieudaną próbę pomocnika kontroli indeksu oraz przerwanie
narzędzia podczas wcześniejszego przebiegu testów. Szczegóły znajdują się
w plikach `*-attempt*.json`, `runtime-tool-interruption.json` i logach.

W odrzuconych prototypach v27–v28 sprawdzano budżet sześciu cytatów.
Wynik v27 był dodatkowo obciążony niespójnością tego budżetu z oceniającym
limitem trzech. Nie przedstawia się go jako dowodu jakości. Wybrany v30 wraca
do pierwotnego limitu trzech w implementacji i ocenie; wyników starszych prób
nie nadpisywano ani nie przeliczano wstecz. Zapis decyzji zawiera
`evaluator-budget-correction.json`. Liczby wszystkich przebiegów pytest,
łącznie z nieudanym, zawiera `test-attempts-summary.json`.

Polecenie testów wybranego zakresu, bez treningu ML:

```powershell
.venv/Scripts/python.exe -B -m pytest tests/test_rag.py tests/test_rag_answers.py tests/test_rag_generalization.py tests/test_rag_monitoring.py tests/test_rag_review.py -q
```

## F. Wydajność i tokeny

Porównanie dotyczy tej samej jawnej próby DEV24 × 2, sekwencyjnych wywołań SDK
i tego samego lokalnego Ollama. Korpus zmienił się z 14 na 16 dokumentów.
Nie kontrolowano obciążenia całego komputera. To mała próba rozwojowa,
nie test obciążeniowy i nie gwarancja czasu w Swaggerze.

| Miara | Przed v25 | Wybrany v30 |
| --- | ---: | ---: |
| Mediana wszystkich 48 prób | 2,167 s | 1,256 s |
| p95 wszystkich prób | 4,498 s | 3,706 s |
| Mediana 32 sparowanych odpowiedzi dodatnich, bez odmów po obu stronach | 2,656 s | 1,481 s |
| Mediana 10 prób poprawnych według rubryki po obu stronach | 2,479 s | 1,404 s |
| p95 tych samych 10 prób poprawnych | 3,294 s | 3,602 s |
| Tokeny wejściowe LLM, wszystkie próby | 192232 | 63202 |
| Tokeny wyjściowe LLM | 2322 | 1980 |
| Mediana znaków kontekstu po retrieval | 23805 | 23810 |
| Mediana znaków faktów/akapitów dla generowania | 4965 | 725 |
| Mediana czasu embeddingu, gdy mierzony | 0,0408 s | 0,0455 s |
| Mediana Qdrant search | 0,0240 s | 0,0214 s |
| Mediana przygotowania kontekstu | 0,00219 s | 0,00223 s |
| Mediana pierwszego wywołania generującego | 1,247 s | 0,724 s |
| Mediana kontroli modelowej | 1,096 s | 0,398 s |

Profile etapów są inkluzywne: embedding podczas rerankingu nakłada się na czas
rerankingu. Nie należy sumować median jako całkowitego czasu. W stabilnych
zapytaniach dominuje LLM; podczas zapełniania cache może dominować embedding.
Pierwsze HTTP AP nowego procesu trwało **10,409 s**: embedding łącznie 6,418 s,
19 wywołań embeddingu, generowanie 2,612 s i kontrola 0,545 s. To nie jest
udowodnione przyspieszenie wobec zgłoszonych 8,44 s w innym procesie.

Nie zmieniono wag modeli. Tokeny dotyczą wywołań LLM, nie kosztu embeddingu.
Lokalne wywołania nie mają opłaty za token, ale nie zmierzono energii ani kosztu
sprzętu. Mniej tokenów nie kompensuje bramki jakości FAIL. Pełne podgrupy,
profile i ograniczenia: `performance-comparison.json`.

## G. Holdout i zgoda na ocenę końcową

Wynik starego zestawu 20 pytań pozostaje **FAIL, 83,33% wymaganych informacji**.
Nie oceniano go ponownie. Nie jest porównywalny wprost z nową miarą kompletnej
odpowiedzi i pierwotnych źródeł na DEV24. Nie używano jego pytań do dostrajania.

Wcześniejsza rozmowa ujawniła już część szczegółów starej oceny. Dlatego nie należy
przedstawiać tego zestawu jako całkowicie ślepego w przyszłej ocenie niezależnej.
[Osobny plan końcowej ewaluacji](0104-rag-final-evaluation-plan.pl.md) wymaga
wyraźnej zgody użytkownika i zaleca nowy, ukryty zestaw przygotowany przez człowieka.
Obecny kandydat nie spełnia warunków wejścia do tej oceny.

## H. Integralność, prywatność i izolacja

`preservation-report.json`: **7699/7699 chronionych plików zgodnych z SHA-256**,
bez zmian zamrożonego kodu kandydata, pytań DEV i HEAD Git. Kontrola danych
ewaluacyjnych polegała wyłącznie na hashowaniu bajtów, bez interpretacji treści.
Przywrócenie własnej odrzuconej próby nie zmieniło wcześniejszych prac użytkownika.

SHA-256 notebooka 01:

```text
bde4cafc0f78de987ff3aff2edd20e8b5002fc80781574b56292b57ba7f0bbc9
```

Notebooki 01–04, dane UCI, modele, `dvc.lock`, stare bazy MLflow i objęte
manifestem dowody pozostały zgodne. Dokumenty `AI_USAGE.pl.md`,
`MOODLE_COMPLIANCE.pl.md` i `ASSESSMENT_EVIDENCE.pl.md` są ignorowane i nieśledzone.
Nie wykonywano operacji stagingu, commita, pusha, publikacji ani treningu.
Kod i raport przygotowano z pomocą AI; nie jest to niezależna recenzja człowieka.

Nowy Qdrant działa na `127.0.0.1:6337`; API na `127.0.0.1:8036`. Nie pobierano
ani nie budowano obrazów: użyto istniejącego przypiętego obrazu Qdrant z cache,
`--pull never --no-build`. Nie zmieniono modeli Ollama ani istniejących usług.
Prometheus nadal monitoruje starszą wersję na 8034; **nie przełączono** jego
konfiguracji na eksperyment. Nowe `/metrics` można sprawdzić ręcznie na 8036.

## I. Pozostałe problemy i lokalna demonstracja

Pozostałe blokery: kompletność odpowiedzi, wybór akapitów w budżecie trzech
cytatów, pomijanie wierszy tabel, zbędne powtórzenia, mieszanie języków oraz
niewystarczająca niezależność kontroli semantycznej. Ekstrakcyjny renderer
nie tłumaczy źródeł, więc większy LLM sam w sobie nie rozwiąże całej kwestii języka.
Weryfikacja wartości w cytatach nie zastępuje testu ich przypisania do modelu.
Stary Qdrant na 6335 ma udokumentowany brak miejsca dla nowych zapisów;
nie usuwano zasobów użytkownika. Ewentualne sprzątanie wymaga osobnego zakresu.
Nowy tmpfs też ma ograniczoną pojemność i traci indeks po zatrzymaniu kontenera.

Do obejrzenia bez zmiany działającej aplikacji:

1. Otwórz <http://127.0.0.1:8036/docs> i `POST /api/v1/ask` → **Try it out**.
2. Wpisz `{"question":"Dlaczego duration jest wykluczone z cech, a dlaczego wykluczono zmienne makroekonomiczne?"}`.
3. Sprawdź nie tylko status HTTP, ale obie przyczyny, `citations`, `abstained`,
   `prompt_version=rag_v30` i wersję indeksu.
4. Wypróbuj nowe własne pytanie, porównaj odpowiedź z podanym plikiem i sekcją.
   Gdy brakuje faktu, zapisz błąd; nie uznawaj samego cytatu za dowód kompletności.
5. Aktualna gotowość: <http://127.0.0.1:8036/health/ready>;
   metryki: <http://127.0.0.1:8036/metrics>;
   Qdrant: <http://127.0.0.1:6337/dashboard>.

Zatrzymanie wyłącznie nowych zasobów tej iteracji, gdy przestaną być potrzebne:

```powershell
.venv/Scripts/python.exe -B artifacts/rag-generalization-20261215-204326-e89c16aa/candidate_process.py --stop
docker compose -p bank-rag-quality-e89c16aa -f artifacts/rag-generalization-20261215-204326-e89c16aa/compose.candidate-host.json stop
```

Nie używaj tych nazw do zatrzymywania starych demonstratorów. Ponowne odtworzenie
kandydata wymaga istniejących wag Ollama, lokalnego środowiska z locka i obrazu
Qdrant o zapisanym digescie. Bez pobierania lub budowania nowych obrazów:

```powershell
docker compose -p bank-rag-quality-e89c16aa -f artifacts/rag-generalization-20261215-204326-e89c16aa/compose.candidate-host.json up -d --no-build --pull never
if ($LASTEXITCODE -ne 0) { throw 'Qdrant nie wystartował' }
.venv/Scripts/python.exe -B -m scripts.rag_index --config configs/rag_candidate.yaml
if ($LASTEXITCODE -ne 0) { throw 'Indeksowanie nie powiodło się; nie uruchamiaj oceny' }
.venv/Scripts/python.exe -B -m scripts.serve_rag_candidate --config configs/rag_candidate.yaml --port 8036
```

Uruchamiaj API dopiero przy wolnym porcie 8036. Ostatnie polecenie działa na
pierwszym planie; kończy je Ctrl+C. Nie zastępuje procesu, który już działa.
Nie uruchamia treningu ani holdoutu. To instrukcja techniczna; rzeczywiste
niezależne odtworzenie przez osobę trzecią nadal jest brakującym dowodem.

## J. Czy porównywać większe modele

Tak, warto rozważyć kontrolowane porównanie selekcji i weryfikacji, ponieważ
obecny model potwierdza niepełne odpowiedzi i wybiera zbędne fakty. W tej iteracji
nie zmieniano ani nie pobierano żadnego modelu. Najpierw należy oddzielnie
naprawić mierzalne straty retrieval/budżetu i ustalić zasadę tłumaczenia.

Porównanie po osobnej decyzji: ten sam zamrożony korpus, embedding i retrieval,
ten sam jawny DEV oraz rubryka, zapis dokładnych digestów i ustawień,
sparowane próby z rozdzieleniem rozgrzewania cache. Oceniać kompletność,
przypisanie wartości, cytaty, język, odmowy, injection, opóźnienie i pamięć.
Recenzent powinien oceniać odpowiedzi bez wiedzy, który model je wygenerował.
Wybór modelu odbywa się na DEV; nowy ukryty zestaw człowieka służy jednemu
końcowemu pomiarowi po zgodzie. Nie wolno wybierać modelu na wynikach holdoutu,
final_test ML ani replay. Żaden wynik z tej iteracji nie upoważnia do publikacji.
