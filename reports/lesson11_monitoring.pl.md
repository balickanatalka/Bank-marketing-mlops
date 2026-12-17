---
title: Zajęcia 11 — monitoring i rzeczywista demonstracja alertów
updated: 2026-12-03
---

# Wynik

Wdrożono monitoring czterech warstw: system, dane, model i wynik rankingu.
Nowy demonstrator Docker potwierdził target UP, obliczenie p95/p99 przez
PromQL, alert dryfu po dwóch oknach, pełny czasowy alert HTTP 5xx i powrót
API do gotowości oraz predykcji v1. Ślady OpenTelemetry łączą request,
wybór modelu i inferencję bez przechowywania payloadów.

To dowód lokalnego działania syntetycznego, nie nowy zielony przebieg CI,
nie zatwierdzenie publikacji obrazu i nie ukończenie poziomu 5,0.
Procedury odtworzenia: [monitoring](../docs/MONITORING.pl.md).

# Mapa implementacji

| Wymaganie planu zajęć 11 | Implementacja i dowód |
| --- | --- |
| Logi JSON i powiązany ślad | [API](../src/serving.py), [eksporter](../src/observability.py), trace-evidence.json |
| `/metrics`, histogram i liczniki | Prywatny CollectorRegistry procesu, liczniki HTTP/schematu/unknown, testy kardynalności |
| Metryki danych/modelu/biznesu | [raporty okien](../src/monitoring_report.py), [CLI](../scripts/report_monitoring.py), trzy raporty syntetyczne |
| Prometheus Compose, target UP, p95 w PromQL | [Compose](../compose.monitoring.yaml), [konfiguracja](../configs/prometheus/prometheus.yaml), promql-target_up/p95/p99.json |
| Progi, minimum próbki i dwa alerty | [reguły](../configs/prometheus/rules.yaml): BankPredictionErrors, BankDataDrift, dodatkowo BankAPIUnavailable |
| Test czasu alertu | [testy promtool](../configs/prometheus/rules.test.yaml) i live-error-alert.json |
| Reakcja na dryf | Raport po etykietach, bez automatycznego treningu/promocji; [runbook](../docs/RUNBOOK.pl.md) |
| Retencja i brak PII | Logi 5 MB ×3/kontener, TSDB 24 h/128 MB, brak surowych rekordów w raportach i spanach |

Nowe zależności: prometheus-client 0.26.0; bezpośrednio zadeklarowano
już obecne OpenTelemetry API/SDK 1.45.2. Lock wzrósł o jeden pakiet do 202;
nie zmieniono wersji dotychczasowych zależności. Licencje:
[notices](../docs/THIRD_PARTY_NOTICES.md).

# Rzeczywisty przebieg

- Projekt Compose: `bank-lesson11-69bf2fb144f7`.
- Dowody: `artifacts/lesson11/demo-7b17820746f54c6488be22e044cbcec5/`.
- Obraz API: `sha256:7ee1465c9772b84d4b4fedf5ea12f384436aa08aa34980613b2d3237b8c76e72`.
- Obraz Prometheus 3.13.6 distroless:
  `prom/prometheus@sha256:87693aa00ec4c4460b9ee0d24ae687a456c6c05a3969a6ef094e5252789fd1e7`.
- Fixture: świeżo przygotowane i zweryfikowane modele syntetyczne etapu 1,
  bez odczytu UCI/final_test/replay. Ponowne użycie kompletnego fixture
  wymagało niezależnego SHA-256 i ponownej weryfikacji.
- Platforma hosta: Windows AMD64, 16 logicznych CPU; Docker Linux,
  jeden worker API i jeden sekwencyjny klient.

| Pomiar | Wynik |
| --- | --- |
| Target `up{job="bank-api"}` | 1 |
| P95 z histogramu przez PromQL | 0,023125 s = 23,125 ms |
| P99 z histogramu przez PromQL | 0,024625 s = 24,625 ms |
| Próbka metryk jakości | 100 oznaczonych, poprawnych predykcji syntetycznych, obie klasy |
| AP / recall | 1,0 / 1,0, wyłącznie w tej syntetycznej próbie |
| Top 10% yield / lift | 1,0 / 2,0 |
| Udział dryfujących cech / seria | 0,75 / 2 okna |
| Brak etykiet w dwóch wcześniejszych raportach | AP/recall/lift unavailable, bez zera zastępującego wynik |
| Alert BankDataDrift | firing, potwierdzony przez PromQL |
| Wstrzyknięta awaria | Błędny receipt wyłącznie własnego API; poprawne żądania zwracały 503 |
| Alert BankPredictionErrors | firing; activeAt `2026-12-03T19:43:28.288432643Z` |
| Czas do odczytu firing od rozpoczęcia serii błędów | 347,922 s; min. 50 żądań i pełne 5 min warunku nie zostały skrócone |
| Cały przebieg pomiarowy | 370,797 s |
| Liczniki żądań klienta | 76 sukcesów, 340 błędów serwera, 416 razem |
| Dostępność w celowo uszkodzonym teście | 76/416 = 18,269%; nie jest to normalny profil usługi |
| Odtworzenie | Oryginalny poprawny receipt, ten sam obraz i model; ready=200, predykcja v1 |
| Końcowe sprawdzenie po przebiegu | API healthy, HTTP ready=200, Prometheus target UP=1 |

P95/p99 pochodzą z krótkiej zdrowej fazy przed wstrzyknięciem awarii.
Są przybliżeniami koszyków histogramu w oknie 5 min, nie percentylami
surowych czasów klienta ani dowodem SLO. Próbki treningowe/reference
i bieżące okna to demonstracja generatora, nie niezależny test jakości UCI.

Drift alert nie uruchomił treningu ani zmiany aliasów. Etykiety syntetyczne
ujawniono w trzecim raporcie; mimo zmiany kategorii jakość w tej próbie
pozostała poprawna. To pokazuje, dlaczego sam dryf nie wystarcza do
stwierdzenia pogorszenia jakości. Pełna analiza proxy quality i CT są
następnymi zadaniami z zajęć 12.

**SLO 99%/30 min: NOT_ASSESSED.** Test celowo zawiera awarię i trwa krócej
niż 30 min. Nie deklarujemy osiągnięcia docelowej dostępności ani SLO p95.

# Ślady i pochodzenie

Odczyt logów rzeczywistego kontenera potwierdził jedną wspólną trace ID
`275d27d075e16eec95cfb2d24d2186d9` dla http.request, model.select
i model.predict oraz poprawne relacje parent/child. Atrybuty ograniczono
do request_id, route, model_version, http_status. `trace-evidence.json`
potwierdza tę relację i zgodność 13 zamrożonych plików źródeł z checkoutem.
Kod, reguły i Compose użyte w demonstracji są skopiowane do `source/`
i powiązane hashami w session.json. Nie przedstawiamy hashów jako podpisów.

Obraz zbudowano lokalnie z istniejącego Dockerfile i nowego lockfile.
Poprawiono zmienną wyłączającą telemetrię MLflow:
`MLFLOW_DISABLE_TELEMETRY=true`. Zabezpieczenie sieci dla treningu
syntetycznego pozostało włączone i nowe fixture przeszło jego kontrolę.
W razie naruszenia guard zapisuje obecnie bezpieczną diagnostykę i FAIL.

# Wykonane sprawdzenia

Dowody testów:
`artifacts/lesson11/checks-9831c18160fe493abf5d03006f5abc7e/`.

| Polecenie / sprawdzenie | Wynik |
| --- | --- |
| pytest: test_observability, test_serving, test_prediction_properties, test_lesson10_preparation, test_lesson10_rollback | 146 PASS, 1 opcjonalny SKIP; 138,44 s; regression.xml |
| pytest: test_monitoring_demo | 6 PASS; 3,28 s; demo-tests.xml |
| pytest: test_serving::test_container_http z jawnym finalnym obrazem | 1 PASS, bez skip; 19,11 s; container-test.xml |
| Suma różnych wykonanych scenariuszy | 153 PASS; wcześniejszy skip wykonano oddzielnie |
| promtool check config / check rules | PASS, poprawna konfiguracja i pięć reguł |
| promtool test rules | PASS: pełny czas, mała próbka, dwa okna dryfu, brak targetu |
| Ruff check i format --check zmienionych ośmiu plików Python | PASS |
| `uv lock --check --offline` | PASS, 202 pakiety |
| `git diff --check` | PASS |
| Chronione pliki: SHA-256 przed/po | 12 bez zmian; tylko pyproject.toml i uv.lock zmienione celowo dla zależności; 0 nieoczekiwanych różnic |

Testy pokrywają brak/starość/niewłaściwy model raportu, NaN, brak lub za mało
etykiet, jedną klasę, niewłaściwe score, duplikaty/nakładanie się okien,
reset serii, odmowę użycia replay jako referencji, metryki bez kardynalności
request ID i bez feedbacku ze scrape, izolację rejestrów i trace prywatności.
HTTP nowego kontenera przetestowano z modelem i bez niego; UID nie-root,
brak DVC/diskcache oraz mount/umount w runtime potwierdza istniejący smoke.
Pełnego zestawu repozytorium i nowego audytu podatności nie wykonywano.

Pozostały ostrzeżenia deprecacji httpx/Starlette i MLflow/SQLAlchemy oraz
informacja MLflow o schemacie integer. Nie wyciszano ich ani nie zmieniano
zależności w celu uzyskania zielonego wyniku.

# Zachowane nieudane próby

Wczesne próby przerwano i zachowano, bez oznaczania ich jako sukcesu:

1. Pobranie pakietu w sandboxie nie miało dostępu do PyPI; instalację
   przypiętego pakietu wykonano z wymaganym zatwierdzeniem narzędzia.
2. Docker Desktop początkowo nie działał; uruchomiono go lokalnie.
3. Standardowy tag obrazu Prometheus nie był dostępny; oficjalny wariant
   distroless potwierdzono w Docker Hub i pobrano po digescie.
4. promtool wymagał zapisywalnego /tmp; dodano tmpfs, pozostawiając RO root.
5. Strażnik odmówił próby sieci MLflow. Sprawdzono rzeczywistą zmienną
   środowiskową i naprawiono wyłączenie telemetrii, bez osłabienia guard.
6. Rozdzielone przez YAML opcje tmpfs i blokada portów hosta w sieci internal
   uniemożliwiały demonstrację. Opcje są cytowane; nowy demonstrator używa
   bridge i publikuje porty tylko na loopback.
7. Gotowość Prometheus jest tekstem, nie JSON; naprawiono parser i dodano
   test obu typów odpowiedzi. Kolejna próba ponownie wykorzystała zweryfikowany
   fixture zamiast powtarzać trening.

Katalogi nieudanych prób zachowano jako lokalne dowody;
kompletnym sukcesem jest wyłącznie katalog wskazany na początku raportu.
Zatrzymano/usunięto tylko kontenery i sieci własnych nieudanych projektów.
Historycznych wydań, danych, notebooków i rejestrów nie przełączano.

# Pozostałe warunki projektu

Otwarte bramki bezpieczeństwa z poprzednich raportów nadal blokują
publikację. Nowych obrazów nie opublikowano, nie wykonano commita/pusha,
nie zmieniano workflow CI i nie akceptowano podatności. Nie ma świeżego
SBOM/skanu tych nowych obrazów; stare liczby podatności są historyczne.

Najbliższy etap: zajęcia 12 — wiarygodna ewaluacja dryfu/proxy quality,
kontrolowany trigger retrainingu, porównanie challenger/champion na tym
samym nowym oknie i automatyczne bramki CT. Nadal potrzebne są 30-minutowe
SLI/SLO, pełny staging z czystego runnera po zielonych skanach i rozszerzenie
Microsoft RAG z ewaluacją, tracingiem i zabezpieczeniami.

# Nota o AI i źródła

Asystent AI pomógł przygotować implementację, testy i dokumentację.
Student odpowiada za samodzielne sprawdzenie, rozumienie i obronę projektu.
Podstawa zakresu: wymagania prowadzącego i
[publiczna instrukcja monitoringu i SLI/SLO](../docs/MONITORING.pl.md).
Szczegóły metody, źródła Prometheus/OpenTelemetry/MLflow i licencje znajdują
się w [instrukcji](../docs/MONITORING.pl.md) oraz
[notices](../docs/THIRD_PARTY_NOTICES.md).
