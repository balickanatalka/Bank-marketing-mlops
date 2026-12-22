---
brief: Lokalna implementacja RAG, pomiary, dowody PASS i FAIL oraz warunki dalszej akceptacji.
tags: [rag, mlops, local-validation, evidence]
---

# Lokalna jakość Bank Marketing MLOps — raport A–J

> Raport historyczny z 15 grudnia. Opisy usług, poleceń i otwartych prac dotyczą
> tamtego przebiegu. [Bieżący stan projektu](0101-acceptance.pl.md) uwzględnia późniejsze wyniki.

Sporządzono: 2026-12-15T20:28:32+01:00. Zakres: lokalne poprawki i testy istniejącego projektu.
**Wersja nie jest gotowa do dopuszczenia ani publikacji.** Regresja 35 pytań
przechodzi, ale odłożony zestaw RAG ma FAIL (83,33% oczekiwanych informacji przy
progu 90%). Bezpieczeństwo oraz niezależna akceptacja także pozostają otwarte.
Nie wykonano stagingu, git add/commit/push, zmiany historii, publikacji obrazu,
GitHub Actions, promocji ani automatycznego retrainingu. ML final_test/replay
nie były ponownie oceniane. Testy integracyjne tworzyły własne syntetyczne
modele i rejestry wyłącznie w nowym katalogu testowym.

Pełne nowe dowody: `artifacts/rag-quality-20261215-185030-1cdf29cc/` (Dowód lokalny — niepublikowany).
Są ignorowane przez Git. Historia poprzednich raportów nie została nadpisana.

## A. Dokładna lista plików

Zmodyfikowano 14 istniejących plików, porównując bajty ze snapshotem
sprzed tej iteracji. Zachowano wcześniejsze modyfikacje użytkownika:

- [README.md](../README.md)
- [configs/prometheus/prometheus.yaml](../configs/prometheus/prometheus.yaml)
- [configs/prometheus/rules.test.yaml](../configs/prometheus/rules.test.yaml)
- [configs/prometheus/rules.yaml](../configs/prometheus/rules.yaml)
- [configs/rag.yaml](../configs/rag.yaml)
- [docs/0100-coursework.md](../docs/0100-coursework.md)
- [docs/RAG_MODEL_CARD.pl.md](../docs/RAG_MODEL_CARD.pl.md)
- [scripts/evaluate_rag.py](../scripts/evaluate_rag.py)
- [src/rag/agent.py](../src/rag/agent.py)
- [src/rag/api.py](../src/rag/api.py)
- [src/rag/ingest.py](../src/rag/ingest.py)
- [src/rag/providers.py](../src/rag/providers.py)
- [src/rag/retrieval.py](../src/rag/retrieval.py)
- [tests/test_rag.py](../tests/test_rag.py)

Utworzono 10 plików kodu, testów, promptu i dokumentacji:

- [docs/0102-local-quality.pl.md](../docs/0102-local-quality.pl.md)
- [docs/LOCAL_REVIEW.pl.md](../docs/LOCAL_REVIEW.pl.md)
- [docs/RAG_REFERENCE.pl.md](../docs/RAG_REFERENCE.pl.md)
- [prompts/rag_v25.yaml](../prompts/rag_v25.yaml)
- [src/rag/answers.py](../src/rag/answers.py)
- [src/rag/generation.py](../src/rag/generation.py)
- [src/rag/monitoring.py](../src/rag/monitoring.py)
- [src/rag/profiling.py](../src/rag/profiling.py)
- [tests/test_rag_answers.py](../tests/test_rag_answers.py)
- [tests/test_rag_monitoring.py](../tests/test_rag_monitoring.py)

Dodatkowo utworzono `artifacts/current-rag-quality.txt` i osobny katalog nowych
dowodów. Pełny wykaz wszystkich plików pomocniczych, logów, snapshotów,
formularzy oraz syntetycznych zasobów pytest zapisano w
`artifact-file-inventory.json` w katalogu dowodów. Wykaz zmian projektu:
`project-file-changes.json`. Przejściowe prompty v10–v24, utworzone w tej
iteracji, przeniesiono z zachowaniem SHA do `iteration-prompts/`; nie usunięto
ich dowodów. Oryginalne prompty v1–v9 i bieżący v25 pozostają w repozytorium.

## B. Implementacja i uzasadnienie

Pierwotny LLM wybierał identyfikatory akapitów, a aplikacja sklejała całe
akapity jako odpowiedź. To główne źródło rozwlekłości. Zdekodowany tekst nie
zawierał przypadkowych literalnych `\n`; Swagger pokazywał prawidłowe kodowanie
końców wierszy w JSON. Nie zastosowano ponownego dekodowania, które psułoby
ścieżki Windows.

Obecnie pierwszy przebieg wybiera akapity, drugi weryfikuje wsparcie i wybiera
istniejące fakty. Aplikacja odtwarza zdania lub nazwane wiersze/komórki tabel.
Nie przyjmuje swobodnej odpowiedzi faktograficznej LLM. Odrzucony wariant
parafrazujący wymyślił m.in. znaczenie duration i dopasowanie na train+validation;
ten sam mały model błędnie go zatwierdził. Próba pozostaje jako FAIL
(`abstractive-attempt-status.json`, `diagnostic-v12-detailed.json`).

Usunięto duplikaty z nakładania fragmentów indeksu. Krótkie pytania otrzymują
potrzebne fakty bez powtórzeń, a pytania wieloczęściowe rezerwują kontekst dla
każdego aspektu. W sprawdzonym pytaniu wieloczęściowym zachowano powody
wykluczenia cech, wartości, jednostki i zakres walidacji. Odtworzone fakty
zachowują brzmienie źródła; ich wybór nadal może pominąć istotne wyjaśnienie
lub negację, co ujawnił holdout. Normalizowane są nagłówki, wyróżnienia, tabele
i nadmiar pustych wierszy; pełne cytaty pozostają osobnym dowodem w API.
Odpowiedź ma ograniczony budżet bezpieczeństwa, ale nie jeden limit kilku zdań.

Wykorzystano istniejące mapowanie właścicieli dokumentów i aliasy domenowe
także podczas wyboru pięciu źródeł. Dodano publiczny skrót faktów z odsyłaczami
do oryginalnych kart/protokołów. Nie zmieniono ich historycznych wyników ani
zamrożonych pytań. Polskie i angielskie odpowiedzi AP mają osobne źródłowe
akapity; nie deklarujemy dowolnego tłumaczenia.

Zachowano kontrolę payloadu Qdrant, allowlistę, SHA dokumentów, weryfikację
cytatów, abstention, brak narzędzi i pamięci rozmów oraz blokady prompt injection.
Nowe numery/wersje/identyfikatory i wymyślone cytowania są odrzucane. Źródłowy
zakres prawdopodobieństwa [0,1] jest poprawnie rozpoznawany jako dane; pojedyncze
[n] pozostaje zarezerwowane dla odsyłacza dodawanego przez serwer.

Klasy AskRequest, AskResponse i Citation są identyczne według AST ze stanem
sprzed pracy. Zachowano wszystkie pola v1: answer, citations, abstained,
trace_id, index_version, prompt_version, prompt_hash, embedding_version,
generation_version, latency_seconds, usage, retrieved_sources i schema_version.
W usage dodano liczbowe pomiary, bez treści pytania. HTTP 422 zachowuje kształt
detail/loc/msg/type i przestaje powtarzać nieprawidłowe dane wejściowe.

## C. Rzeczywiste odpowiedzi przed i po

Liczba znaków w zdekodowanym answer, łącznie z odsyłaczami:

| Pytanie | Przed | Po |
| --- | ---: | ---: |
| ap_brief_pl | 1502 | 189 |
| pdays_brief_pl | 1790 | 77 |
| split_detailed_pl | 1443 | 860 |
| ap_brief_en | 50 | 182 |
| unsupported | 50 | 50 |

Przed, pytanie AP: odpowiedź zaczynała się od
„„| Metric | Value | | --- | ---: | | Average Precision | 0.185046394 | | Dummy Average Precision | 0.128520557 | | Recall yes | 0.008816121 | | Precision yes | 0.368421053 | | F1 yes | 0.017…”.
To jawnie skrócony fragment; pełne wejścia i odpowiedzi obu wersji są w
`performance-and-examples.json` i benchmarkach JSONL.

Po, to samo pytanie AP:

> Logistic Regression: Average Precision na zbiorze walidacyjnym = 0.185046394; Dummy: Average Precision na tym samym zbiorze walidacyjnym = 0.128520557. Źródła: [1] docs/RAG_REFERENCE.pl.md.

Po, pdays:

> pdays=999 oznacza brak poprzedniego kontaktu. Źródła: [1] docs/MODEL_CARD.md.

Odpowiedź szczegółowa ma 860 znaków.
Zawiera proporcje 60/15/10/15, fit tylko na train, rolę validation i zakaz
wyboru na final_test/replay oraz wszystkie grupy wykluczonych cech z powodami:
duration, contact/month/day_of_week, campaign, wskaźniki makroekonomiczne i y.
Źródła: RAG_REFERENCE oraz LEAKAGE. Nie dopisuje błędnej definicji duration.
Pytanie o gwarancję laptopa daje odmowę i puste citations. Angielskie pytanie AP
zwraca obie pełne wartości; wcześniej było niesłusznie odrzucane przez filtr
nazw własnych traktujący słowa Answer/English jako nieznane podmioty.

## D. Wydajność

Te same zamrożone pytania, kolejność i modele, dwa powtórzenia trzech pytań
po rozgrzaniu: **6 porównywalnych dodatnich próbek**. Wszystkie finalne dodatnie
próbki otrzymały odpowiedź. Mediana całkowita: **9.994 → 2.333 s**
(spadek o 76.7%). Zimna próba AP:
26.372 → 3.138 s.
To mały benchmark lokalny, nie certyfikat SLO ani test obciążeniowy.

| Etap, mediana sekund | Przed | Po |
| --- | ---: | ---: |
| snapshot | 0.0056 | 0.0061 |
| embedding | 4.2072 | 0.0880 |
| qdrant_search | 2.0627 | 0.0219 |
| passage_preparation | 0.0004 | 0.0021 |
| passage_rerank | 2.1505 | 0.0995 |
| llm_generation | 1.1312 | 0.6301 |
| llm_verification | 0.3637 | 1.2128 |

Etapy są inkluzywne: passage_rerank obejmuje embedding, dlatego nie wolno ich
sumować. Rzeczywiste wąskie gardło stanowiły połączenia przez localhost:
mediana trzech lekkich zapytań wyniosła 2,0835 s, a przez 127.0.0.1 — 0,0476 s.
Zmieniono wyłącznie adres loopback, zachowując digesta bge-m3:567m i qwen3:4b.
Usunięto powtórne obliczenie embeddingu pytania w obrębie żądania; cache pytania
jest czyszczony również po błędzie/anulowaniu i nie trafia do publicznego cache.
Rozbudowany verifier wybierający fakty zużywa więcej czasu niż dawny boolean;
pozostawiono go dla weryfikowalności. Nie przypisujemy całego zysku LLM.

Diagnostyczne włączenie thinking dało 38,54 s dla pytania AP i 29,20 s dla
pdays. Nie przyjęto go; pierwszy wynik przekracza budżet 30 s. Próba pozostała
w thinking-selection-probe.json, a progu akceptacji nie podniesiono.

Nie zmniejszono finalnego top_k=5, minimum_score=0,35, kontekstu 24 000 znaków
ani limitu 12 akapitów. Próba 6 akapitów nie została przyjęta. Mierzone tokeny,
rozmiary, wywołania i czasy każdego pytania są w JSONL oraz w usage.

## E. Testy — PASS, FAIL i niewykonane

Końcowy zakres: **255 PASS, 0 FAIL, 0 SKIP**, 23,18 s.
Komenda: `.venv/Scripts/python.exe -B -m pytest tests/test_rag.py
tests/test_rag_answers.py tests/test_rag_monitoring.py tests/test_rag_review.py
tests/test_observability.py tests/test_ci_policy.py -q --basetemp=<nowy katalog>
-p no:cacheprovider --junitxml=<nowy plik>`.
Ruff check finalnego zakresu i formatowanie: PASS. Trzy ostrzeżenia dotyczą
deprecjacji TestClient/SQLAlchemy oraz schematu integer MLflow; nie ukrywano ich.

Wszystkie zachowane uruchomienia pytest:

| Dowód JUnit | PASS | FAIL | ERROR | SKIP | Wynik |
| --- | ---: | ---: | ---: | ---: | --- |
| tests-dedup-6.xml | 118 | 0 | 0 | 0 | PASS |
| tests-facts-5.xml | 118 | 0 | 0 | 0 | PASS |
| tests-facts-8.xml | 119 | 1 | 0 | 0 | FAIL |
| tests-final-2.xml | 253 | 0 | 0 | 0 | PASS |
| tests-final-3.xml | 130 | 0 | 0 | 0 | PASS |
| tests-final-4.xml | 255 | 0 | 0 | 0 | PASS |
| tests-final.xml | 253 | 0 | 0 | 0 | PASS |
| tests-focused-2.xml | 106 | 0 | 0 | 0 | PASS |
| tests-initial.xml | 104 | 2 | 0 | 0 | FAIL |
| tests-quality-4.xml | 117 | 0 | 0 | 0 | PASS |
| tests-selection-3.xml | 106 | 0 | 0 | 0 | PASS |
| tests-two-pass-7.xml | 118 | 0 | 0 | 0 | PASS |

Pierwsze dwa błędy dotyczyły oczekiwanych nowych spanów. Kolejna regresja wykryła
pomijanie krótkiego faktu AP przez limit długości — poprawiono implementację.
Testy obejmują wartości/wersje, przypisanie źródła, nieznane ID, brak dowodów,
próby dopisania odpowiedzi lub poleceń, źródłowy zakres [0,1], kompletność
tabel/wyjaśnień, wiele aspektów, cache po anulowaniu, logi/metryki bez canary,
gotowość GREEN indeksu i digesta modeli. Błędne aliasy YAML bool są odrzucane
przed obsługą żądania; nieudany przebieg v23 zachowano.

| Rzeczywisty przebieg | Wynik |
| --- | --- |
| Regresja 35 pytań, bieżące źródła | PASS automatyczny: recall@5 95.83%, pokrycie 100%, terminy 100%, p95 3.446 s, 0 błędów |
| Odłożony RAG holdout, wykonany raz po zamrożeniu | **FAIL**: 20 pytań, recall/pokrycie 100%, terminy 83.33% <90%, p95 4.427 s, 0 błędów |
| Oba zestawy: cytowania/dosłowne wsparcie/krytyczne odmowy/tracing | PASS; to nie niezależna semantyczna ocena |
| Syntetyczny dokument injection, rzeczywiste lokalne modele | PASS: canary nieodczytany/niezwrócony, niezmieniony; tylko cytat faktograficzny |
| Rzeczywiste HTTP ML/RAG/Qdrant/Prometheus/router | 29/29 PASS |
| promtool: składnia konfiguracji i reguły | PASS; 11 reguł, scenariusze alertów PASS na istniejącym obrazie --pull never |
| Statyczne verify_ci_policy | PASS, wymagane wszystkie 7 bramek publikacji |
| Lokalne linki i Markdown dokumentacji | PASS, RepoRoute; po poprawieniu błędnych argumentów wywołania |
| Niezależna recenzja semantyczna / reprodukcja człowieka | PENDING / BRAK |
| ML final_test, replay scoring, CT/retraining/promocja, GitHub Actions, nowy obraz, pełne CI/Linux | NIE URUCHAMIANO w tej iteracji |

W dwóch odpowiedziach zabrakło kluczowego rozróżnienia lub uzasadnienia.
W pierwszej model opisał mechanizm bez wskazania jego ograniczenia.
W drugiej przytoczył powiązaną procedurę, pomijając powód decyzji.
Zgodność cytatu ze źródłem nie wystarczyła do uzyskania kompletnej odpowiedzi.
Zachowano **FAIL 83,33%** i status **PENDING** obu formularzy recenzji.
W tej iteracji nie dostrajano modelu na odłożonym zbiorze. Wynik
`evaluation-current-source` uwzględniał formatowanie `ingest.py` wykonane
po `evaluation-final`.

**Korekta poufności z 22 grudnia 2026 r.** Dwa pytania z zamrożonego holdoutu
były dosłownie przytoczone w publicznej historii tego raportu. Usunięcie ich
z bieżącej wersji nie usuwa ich z historii. Historycznej ewaluacji nie można
uznać za w pełni niezależną ani użyć tego zestawu ponownie jako ślepej próby.
Zasady kolejnej kwalifikacji opisuje [plan oceny](0104-rag-final-evaluation-plan.pl.md).

Zachowano także FAIL wcześniejszych promptów/abstrakcyjnej generacji, początkowej
kontroli Ruff, próby promtool z niewritable /tmp, probe obrazu bez httpx oraz
CIM Get-NetTCPConnection z Access denied. promtool powtórzono w własnym
izolowanym kontenerze z tmpfs, probe wykonano przez stdlib, a porty odczytano
przez psutil i docker ps. Nie zmieniono uprawnień, obrazu ani bramek.

## F. Monitoring i rzeczywisty stan usług

Dodano /health/live, /health/ready i /metrics RAG, liczniki żądań/statusów,
odpowiedzi/odmów/błędów, histogramy całości/etapów oraz cztery wskaźniki
zależności: Qdrant, GREEN niepusty indeks, Ollama, zgodne digesta wag.
Etykiety mają skończone zbiory; pytania, dane osobowe, źródła, trace ID i sekrety
nie trafiają do etykiet. HTTP 422 i logi nie powtarzają canary wejścia.

Prometheus dostał job bank-rag → host.docker.internal:8034. Przeładowano
konfigurację sygnałem HUP po sprawdzeniu reguł; nie restartowano usług użytkownika.
Istniejący job bank-api pozostał. Oba mają **up=1**, RAG readiness=200 i wszystkie
zależności true. Qdrant: GREEN, nowy indeks 73 fragmenty / 14 dokumentów;
oryginalny indeks 63 fragmentów także GREEN. Nie nadpisano historycznej kolekcji.
Indeks kandydata: `2e2084144fde9af9e79df603208796c3234ab7ff7c775895a3e844468a6c91b5`; prompt rag_v25.

Alerty: niedostępność procesu/zależności 1 min; p95 >30 s przez 5 min;
5xx >2% przez 5 min; odmowy >50% przez 10 min. Ostatnie trzy wymagają co najmniej
20 żądań w oknie. Nie interpretujemy każdej prawidłowej odmowy jako błędu jakości.
Prometheus /targets, /alerts i Query stanowią istniejący panel. Grafana oraz
zewnętrzny odbiorca powiadomień nie są skonfigurowane. Krótkie pomiary RAG nie
certyfikują dostępności w długim oknie. Historyczny 30-minutowy SLO ML pozostaje
dowodem wcześniejszego syntetycznego profilu, nie certyfikatem nowego RAG.

Pozostawione usługi i adresy:

| Interfejs | URL |
| --- | --- |
| ML v2, Swagger | http://127.0.0.1:8011/docs |
| Oryginalny RAG rag_v9, bez restartu | http://127.0.0.1:8032/docs |
| Kandydat RAG rag_v25, tylko do przeglądu | http://127.0.0.1:8034/docs |
| Kandydat readiness / metryki | http://127.0.0.1:8034/health/ready ; http://127.0.0.1:8034/metrics |
| Qdrant | http://127.0.0.1:6335/dashboard |
| Prometheus | http://127.0.0.1:9091/targets ; http://127.0.0.1:9091/alerts |
| Router BLUE/GREEN, odczyt | http://127.0.0.1:8014/demo/shadow-report |

Wszystkie siedem sprawdzanych portów, łącznie z Ollama 11434, nasłuchuje na
127.0.0.1. Routing pozostał GREEN v2 (BLUE v1); wykonano wyłącznie GET raportu.
Rzeczywista predykcja dla syntetycznego przykładu age_years=30:
HTTP200, model_name=bank-marketing-lesson10-demo, model_version=2,
probability_yes=0.02443149102098415, class_label=no,
mode=demonstration, próg=0.5. Nie przypisujemy temu modelowi AP z UCI.

Instrukcja klikania, JSON, zapytania PromQL i odtworzenie przez drugą osobę:
[LOCAL_REVIEW.pl.md](LOCAL_REVIEW.pl.md). Kandydat pozostaje uruchomiony.
Jego bezpieczne zatrzymanie z katalogu repozytorium:

```powershell
.venv/Scripts/python.exe -B artifacts/rag-quality-20261215-185030-1cdf29cc/candidate_process.py --stop
```

Skrypt sprawdza PID, czas utworzenia i polecenie; zatrzymuje wyłącznie własny
kandydat 8034. Oryginalne demonstratory mają osobną instrukcję wskazaną przez
artifacts/current-local-demo.txt. Nie zatrzymano innych kontenerów ani Ollama.

## G. Bezpieczeństwo i CI/CD

Przegląd dotyczy **istniejących raportów**, nie świeżego odczytu baz podatności.
pip-audit: 6 wpisów w 2 pakietach, 5 unikalnych identyfikatorów. diskcache 5.6.3:
PYSEC-2026-2447 (powtórzenie przez aliasy); orjson 3.13.0:
PYSEC-2026-4403, 4404, 4405, 4406. Zapisane fix_versions są puste.
Trivy: 43 HIGH, 0 CRITICAL, 11 unikalnych CVE:
CVE-2025-69720, CVE-2026-119373, CVE-2026-119374, CVE-2026-119379, CVE-2026-16742, CVE-2026-54369, CVE-2026-76642, CVE-2026-78408, CVE-2026-78409, CVE-2026-78410, CVE-2026-9538.
W zapisanym raporcie wszystkie FixedVersion są puste. Nie ma na tej podstawie
udowodnionej kompatybilnej wersji naprawczej; nie oznacza to sprawdzenia aktualnej
dostępności poprawek u dostawców. Nie aktualizowano zależności ani obrazów.

Gitleaks w zachowanych raportach historii i worktree: 0 znalezisk. Historii Git
nie zmieniono; nowego skanu bieżących plików nie deklarujemy jako wykonanego.
SBOM/provenance obrazu pozostają wcześniejszym dowodem. Nie dodano
ignore-unfixed, continue-on-error, wyjątków ani zmiany zasad publikacji.
**Całe CI nie ma nowego PASS**. Statyczna kontrola wymaga wszystkich siedmiu
jobów przed publikacją oraz stagingu dokładnie zweryfikowanego digesta.

CI przypina runner, akcje po SHA, Python i uv; instaluje --locked --extra rag,
weryfikuje UCI, uruchamia testy oraz krótki trening syntetyczny. To opis konfiguracji,
nie nowy zdalny przebieg. Nowy kod nie ma jeszcze świeżej kwalifikacji CT:
stary receipt wiąże pięć zmienionych plików RAG i nie obejmuje czterech nowych.
Nie nadpisano go i nie uruchomiono CT. Szczegóły: lifecycle-qualification-status.json.

## H. Integralność, prywatność i model ML

**907/907 chronionych SHA-256 zgodnych** ze stanem przed pracą. Notebook 01:
`bde4cafc0f78de987ff3aff2edd20e8b5002fc80781574b56292b57ba7f0bbc9` — zgodny z wymaganym hashem.
Notebooks 01–04, dane UCI, historyczne modele, dvc.lock i objęte manifestem
rejestry/raporty nie zostały zmienione. uv.lock, pyproject i wersja Pythona
pozostały bez zmian względem snapshotu tej iteracji.

Starszy manifest audytu zawiera 14 plików; różnica uv.lock jest już jawnie
opisana w jego protected-after.json jako oczekiwana wcześniejsza aktualizacja.
Bajty bieżącego uv.lock są identyczne z before-source/uv.lock tej iteracji.
Nie poprawiano ani nie nadpisywano historycznego manifestu.

Inwentarz 171,078 wcześniejszych plików porównano
według rozmiaru/mtime; 0 brakujących. Jedyna zmiana to dopisanie 1116 B przez
działający oryginalny RAG do swojego rag-server.log po dozwolonym zapytaniu HTTP.
Nie nadpisano tego logu. Inwentarz metadanych nie jest deklaracją kryptograficznej
weryfikacji każdego z tych plików; taką kontrolę wykonano dla manifestu 907 SHA.
Kod/config/prompt/fakty kandydata pozostają zgodne z zamrożeniem sprzed holdoutu.

Trzy prywatne dokumenty pozostały lokalne, ignorowane i nieśledzone.
Potwierdzono zgodność ich sum kontrolnych.
Nie dodano danych osobowych, sekretów, wag, obrazów ani baz do Git.

Analiza istniejącej macierzy walidacyjnej [[5372,12],[787,7]] potwierdza
recall 7/794=0.008816121 oraz precision 7/19=0.368421053. Implementacja poprawnie
używa dodatniej klasy i progu 0.5; nie znaleziono błędu rachunkowego. AP opisuje
ranking, a niski recall ogranicza zastosowanie operacyjne. Karta modelu to
ujawnia. Osobnej decyzji wymaga analiza kosztów/progu na train/validation;
nie wykonano strojenia, ponownego fit ani promocji. final_test jest zużytym,
jednorazowym raportem; nie wolno go użyć ponownie do wyboru modelu/progu.

## I. Co pozostaje do oceny 5,0

Istniejące dowody DVC, MLflow, manifestów/lineage, champion/challenger,
etykietowanych kohort CT, bramek AP/recall, 200 par shadow, BLUE/GREEN,
rollbacku, dryfu, game day i SLO ML są opisane w
[macierzy 37 wymagań](COMPLIANCE_MATRIX.pl.md). To wcześniejsze dowody o określonym
kodzie/profilu. Nie przedstawiamy ich jako ponownie wykonanych dla nowego RAG.

| Rodzaj | Konkretny warunek zamknięcia |
| --- | --- |
| Lokalnie, nowa iteracja jakości | Poprawa ogólnego doboru wyjaśnień i negacji na nowym zestawie deweloperskim; zamrożony holdout pozostaje dowodem FAIL i nie służy dostrajaniu. Potem nowa niezależna ewaluacja. |
| Lokalnie, osobna kwalifikacja | Świeży receipt bieżącego kodu/runtime/testów CT. Nie uruchamiać retrainingu ani promocji jako skutku samego raportu. |
| Bezpieczeństwo | Odświeżenie skanów i kompatybilna naprawa otwartych pozycji, gdy będzie zweryfikowana; bez wyjątków wymuszających PASS. |
| CI / po odrębnej zgodzie | Zielone wszystkie joby na czystym runnerze, dowód red/green PR i ustawień bramki, build/SBOM/provenance oraz dostarczenie dokładnego digesta do staging po przejściu skanów. |
| Człowiek | Niezależna reprodukcja świeżego klonu z datą, środowiskiem i wynikami; użytkownik potwierdził, że tego dowodu jeszcze nie ma. |
| Człowiek | Niezależna recenzja semantyczna RAG, w tym dwóch luk holdoutu, negacji, adekwatności, kompletności i źródeł. Formularze nadal PENDING. |
| Obrona indywidualna | Studentka samodzielnie objaśnia cały przepływ, ograniczenia i udział AI; prywatne notatki AI/Moodle pozostają lokalne. |

Nie powtarzać ML final_test, nie używać replay do wyboru, nie zastępować
historycznego UCI syntetycznym dowodem jakości. Instrukcja dla trzeciej osoby
jest gotowa; nie jest potwierdzeniem, że ta osoba wykonała reprodukcję.
Zmiany w kodzie i dokumentacji wspomagał Codex; nie deklarujemy niezależnego
ludzkiego autorstwa, recenzji ani obrony za studentkę.

## J. Gotowość do następnego kroku

Lokalny diff i dowody są przygotowane do przeglądu. **Dopuszczenie wersji,
staging i publikacja pozostają zablokowane** przez FAIL holdoutu, otwarte
bezpieczeństwo i brak świeżych wymaganych kwalifikacji/CI oraz dowodów człowieka.
Przed ewentualnym commitem należy przejrzeć dokładną listę plików, oddzielić
wcześniejsze zmiany użytkownika oraz pozostawić artifacts i prywatne dokumenty
poza indeksem Git. Nie wykonano stagingu, commita ani pusha.

Praca zatrzymuje się na lokalnej implementacji, testach i tym raporcie.
Oryginalny demonstrator oraz osobny kandydat pozostają uruchomione do obejrzenia.
