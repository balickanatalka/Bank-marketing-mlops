---
title: Zajęcia 11 — monitoring, raporty i alerty
updated: 2026-12-03
---

# Zakres i sygnały

API udostępnia `GET /metrics` w formacie Prometheus, poza schematem OpenAPI
predykcji v1. Kontrakt predykcji, preprocessing i bramki rejestru pozostają
zgodne z dotychczasowymi testami. Każda instancja aplikacji ma osobny
rejestr metryk i provider OpenTelemetry, bez globalnego przełączania MLflow.
W kontenerze należy uruchamiać **jeden worker Uvicorn**: liczniki są lokalne
dla procesu; nie skonfigurowano agregacji multiprocess.

| Warstwa | Sygnały | Znaczenie |
| --- | --- | --- |
| System | `bank_http_requests_total`, `bank_http_request_duration_seconds_*`, `up` | Liczba/status żądań, histogram czasu odpowiedzi (kwantyle p95/p99), osiągalność targetu |
| Dane online | `bank_input_records_total`, `bank_input_cells_total`, `bank_input_unknown_cells_total`, `bank_schema_rejections_total`, `bank_input_missing_fields_total` | Poprawne rekordy, jawne unknown, odrzucenia i brakujące/null pola |
| Dane w oknie | `bank_window_records`, `bank_window_unknown_ratio`, `bank_window_missing_ratio`, `bank_window_invalid_ratio`, `bank_window_drift_fraction`, `bank_window_drift_streak` | Raport zamkniętego okna; odsetki mają jawny mianownik |
| Model | `bank_window_labels`, `bank_model_average_precision`, `bank_model_recall` | Rzeczywista jakość dopiero po otrzymaniu wystarczających etykiet |
| Biznes | `bank_business_top10_yield`, `bank_business_top10_lift` | Udział yes w najwyższych 10% rankingu i stosunek do udziału yes w oknie |
| Wiarygodność raportu | `bank_window_report_valid`, `bank_window_age_seconds` | Zgodność modelu i świeżość agregatu; brak danych nie jest zerową jakością |

`unknown` to dozwolona, jawna kategoria UCI. Nieznana wartość spoza słownika
jest odrzucana przez kontrakt, podobnie jak null/brak pola.
Licznik unknown obejmuje poprawne rekordy, nawet gdy model jest niedostępny;
nie oznacza liczby udanych predykcji. `nonexistent` nie jest liczone jako unknown.
Etykiety metryk HTTP to wyłącznie stała trasa, GET/POST/OTHER i kod statusu.
Ścieżki spoza znanych tras trafiają do `other`; request ID ani cechy nie są
etykietami. Scrape `/metrics` nie zasila liczników/histogramu żądań.

# Ślady i prywatność

Ślad OpenTelemetry łączy `http.request` z odczytem przypiętego modelu
z pamięci (`model.select`) i obliczeniem (`model.predict`). Osobny span
`model.load` opisuje ładowanie przy starcie. `trace_id` występuje także
w dotychczasowym logu JSON HTTP, razem z generowanym przez API request ID.
Nie przeładowujemy modelu z dysku przy każdym żądaniu.

Eksporter loguje wyłącznie nazwę operacji, czasy, identyfikatory,
wersję modelu i status. Nie eksportuje body, prawdopodobieństw, etykiet,
wartości cech, wyjątków ani stacktrace. Nie używa eksportu sieciowego
ani nie zapisuje śladów do historycznej bazy MLflow. Spany błędnych
predykcji i żądań mają status ERROR.

Do wyłączenia niezależnej telemetrii produktu MLflow używamy
`MLFLOW_DISABLE_TELEMETRY=true`, zgodnie z zainstalowaną wersją 3.17.2
i [oficjalnym opisem zmiennej](https://mlflow.org/docs/latest/api_reference/python_api/mlflow.environment_variables.html#mlflow.environment_variables.MLFLOW_DISABLE_TELEMETRY).
Samo wcześniejsze `MLFLOW_ENABLE_TELEMETRY=false` nie wystarczało.
Strażnik syntetycznego przygotowania nadal blokuje sieć i historyczne zasoby;
odrzuca także próbę dostępu, którą biblioteka następnie zignorowała.

# Raporty okien i opóźnione etykiety

[Polityka](../configs/monitoring.yaml): minimum 50 poprawnych rekordów
do porównania rozkładów i minimum 50 oznaczonych, poprawnych predykcji
z obiema klasami do AP/recall. Są to progi raportowania, nie bramki promocji
ani retrainingu. Nie zastępują istniejącego recall_floor/AP z rejestru.

Operator dostarcza okno JSON zawierające `window_id`, `model_name`,
`model_version`, `start_time` i `end_time` (UTC Unix seconds),
`decision_threshold` z modelu, `records` w kontrakcie API,
`probabilities` w tej samej kolejności oraz opcjonalne `labels` (0/1/null).
Brak etykiet oznacza `labels=null`. Poprawne rekordy bez predykcji mogą mieć
score null; rekord niezgodny ze schematem musi mieć score null.
Etykiety należy wcześniej połączyć po ID rekordu w zaufanym procesie;
sam raport nie zgaduje dopasowania na podstawie kolejności innych plików.

Referencja JSON ma `source_role=train` albo `synthetic_train` i `records`.
W demonstratorze to świeżo wygenerowana referencja syntetyczna.
Nie wolno używać final_test/replay jako referencji do strojenia detektora.

```powershell
$env:MLFLOW_DISABLE_TELEMETRY = 'true'
$env:MLFLOW_DISABLE_AGENT_HINT = '1'
$output = 'artifacts/lesson11/report-' + [guid]::NewGuid().ToString('N')
uv run --locked python -B -m scripts.report_monitoring `
  --window $windowFile --reference $trainingReferenceFile `
  --policy configs/monitoring.yaml --output $output
# Dla następnego, niepokrywającego się okna dodaj --previous $previousReport.
```

Raport zawiera tylko agregaty i hash referencji, bez rekordów/predykcji.
Brak etykiet lub pojedyncza klasa daje jakość `unavailable`, bez fikcyjnego
zera. Lift = top10_yield / częstość yes; top-k = ceil(0,1*n) w ocenionych
rekordach. Remisy zachowują kolejność wejścia. To opis rankingu, nie dowód
przyczynowego wzrostu skuteczności kampanii.

Ten sam window ID, nakładające się czasy, zmiana modelu/progu/polityki
lub referencji są odrzucane przy kontynuacji. Przerwa ponad 900 s resetuje
serię dryfu. Korekta etykiet starego okna wymaga przeliczenia właściwego
łańcucha raportów; ponowne odczytanie jednego okna nie jest drugim oknem.

`BANK_MARKETING_MONITORING_REPORT` wskazuje agregat aktualnego modelu,
montowany RO. Katalog można aktualizować atomową wymianą `report.json`.
Plik większy niż 64 KiB, niespójny, starszy niż 900 s lub dotyczący innego
modelu daje `bank_window_report_valid=0`, bez metryk jakości/dryfu.
Brak bieżącego raportu wymaga uwagi operatora; nie wdrożono osobnego
powiadomienia zewnętrznego dla tego stanu.

# Dryf i reakcja

Detektor porównuje wiek i siedem cech kategorycznych kontraktu. Wiek:
stałe przedziały [0,25), [25,40), [40,60), [60,121], PSI z pseudolicznikiem
0,5 na przedział: p=(licznik+0,5)/(n+2), PSI=sum((p_cur-p_ref)*ln(p_cur/p_ref)).
Kategorie: pełny słownik kontraktu i odległość total variation
0,5*sum(abs(p_cur-p_ref)). Progi cechy: PSI >0,2 lub TV >0,2.
Dryf okna: udział dryfujących cech >0,3. Liczymy tylko poprawne rekordy.
Progi są demonstracyjne i wymagają kalibracji przed użyciem operacyjnym.

Alert po dwóch oknach oznacza: sprawdź źródło/schemat, liczebność, wersję
i późniejsze etykiety. Nie oznacza automatycznie spadku jakości.
W demonstratorze porównujemy AP/recall po ujawnieniu etykiet syntetycznych;
nie trenujemy challengera i nie zmieniamy aliasów. CT pozostaje zajęciami 12.

# Alerty i SLI/SLO

| Alert | Warunek | Oczekiwana reakcja autora projektu |
| --- | --- | --- |
| BankPredictionErrors | HTTP 5xx >2% w oknie 5 min, >=50 żądań; warunek trwa pełne 5 min | Sprawdź ready, trace/request ID, receipt i model; procedura incydentu |
| BankDataDrift | >0,3 dryfujących cech w dwóch kompletnych oknach po >=50 rekordów, raport aktualny | Diagnoza danych i jakości po etykietach, bez automatycznej promocji |
| BankAPIUnavailable | `up{job="bank-api"}=0` przez 1 min | Sprawdź proces, sieć, port i logi; liveness nie zastępuje readiness |

Stan pending/firing jest widoczny w Prometheus `/alerts` oraz API.
Nie skonfigurowano Alertmanagera ani wysyłania e-mail/Slack.
Reguły z pełnymi czasami mają testy w
[rules.test.yaml](../configs/prometheus/rules.test.yaml), wykonywane przez promtool.

SLI dostępności dla poprawnych żądań: 2xx/(2xx+5xx) na `/v1/predict`.
422 opisuje problem wejścia, nie awarię modelu. Robocze SLO z planu:
99% w 30-minutowym teście i p95 <500 ms. Budżet błędów: 1% poprawnych
żądań, np. 10 na 1000. Krótka demonstracja oraz test celowych awarii
nie dowodzą spełnienia tych SLO. Wynik zawiera licznik i mianownik oraz
`slo_30_minutes=NOT_ASSESSED`.

P95/p99 oblicza Prometheus, nie Python, na histogramie w sekundach:

```promql
histogram_quantile(0.95,
  sum by (le) (rate(bank_http_request_duration_seconds_bucket{
    route="/v1/predict",method="POST"
  }[5m]))
)
```

To przybliżenie z koszyków, nie dokładny percentyl próbek. Dostępne są
reguły recording `bank:prediction_latency_p95_seconds:5m` i p99.
Nie uśredniaj percentyli instancji — agreguj koszyki histogramu.
Podstawa: [histogramy Prometheus](https://prometheus.io/docs/practices/histograms/).

# Odtworzenie demonstracji Docker

[Compose](../compose.monitoring.yaml) uruchamia tylko nowe API i Prometheus.
Porty: `127.0.0.1:8011` i `127.0.0.1:9091`. Sieć bridge umożliwia publikację
portów hosta; nie blokuje ruchu wychodzącego. Nie montujemy sekretów,
rejestrów historycznych ani gniazda Docker do aplikacji.
Kontenery są nie-root, RO, bez capabilities. Publiczne wystawienie bez
osobnego projektu auth/TLS i zielonych skanów nie jest dopuszczone.

Zbuduj obraz z bieżącego lockfile i zapisz lokalny image ID:

```powershell
docker build --tag bank-marketing-api:lesson11 --iidfile artifacts/lesson11-image-id.txt .
$apiImageId = (Get-Content artifacts/lesson11-image-id.txt).Trim()
docker pull prom/prometheus@sha256:87693aa00ec4c4460b9ee0d24ae687a456c6c05a3969a6ef094e5252789fd1e7
$output = 'artifacts/lesson11/demo-' + [guid]::NewGuid().ToString('N')
$env:MLFLOW_DISABLE_TELEMETRY = 'true'
$env:MLFLOW_DISABLE_AGENT_HINT = '1'
uv run --locked python -B -m scripts.demo_lesson11 `
  --api-image $apiImageId `
  --prometheus-image prom/prometheus@sha256:87693aa00ec4c4460b9ee0d24ae687a456c6c05a3969a6ef094e5252789fd1e7 `
  --docker-host npipe:////./pipe/dockerDesktopLinuxEngine `
  --output $output --failure-seconds 420 --execute
```

Linux: zamiast named pipe wskaż lokalny `unix:///var/run/docker.sock`.
Opcjonalny `--docker-config` wskazuje katalog konfiguracji CLI; nie kopiuj
do repozytorium prywatnego config.json. Porty 8011/9091 muszą być wolne;
skrypt nie zatrzymuje innych projektów, nie buduje i nie pobiera obrazów.
Obraz Prometheus 3.13.6 distroless (Apache-2.0) jest przypięty digestem.
Nowy klon wymaga przygotowania środowiska z README i budowy obrazu,
ale nie wymaga modeli/danych z poprzedniego komputera.

Domyślnie sterownik przygotowuje nowy syntetyczny etap 1. Można przekazać
`--stage1-evidence` i niezależnie zachowany `--stage1-sha256`, aby ponownie
użyć zweryfikowanego fixture bez treningu. Wszystkie bramki są sprawdzane.
Wyjście musi być nowym katalogiem w artifacts/lesson11. Nie używaj ścieżek
chronionego workspace jako wyjścia.

Tryb `--failure-seconds 420` celowo odtwarza tylko własne API z błędnym
receipt, wysyła poprawne żądania około 1/s i czeka na rzeczywisty alert.
Następnie odtwarza poprawny receipt i wymaga ready=200/predykcji v1.
Nie jest to kolejna promocja ani rollback z zajęć 10. Czas pięciu minut
nie jest skracany. Po odzyskaniu API alert procentowy może jeszcze pozostać
firing, dopóki błędy nie opuszczą ruchomego okna.

# Retencja i artefakty

Prometheus: 24 h i maksymalnie 128 MB TSDB, tmpfs 256 MB; usunięcie kontenera
usuwa szeregi. Logi Docker: rotacja 5 MB ×3 na kontener. Raporty, logi testu,
odpowiedzi PromQL, kopie źródeł z hashami i dowody modeli są lokalne
w ignorowanym artifacts. Nie publikuj modeli, baz ani całych logów.
Do oddania wystarczą bezpieczne raporty tekstowe i wyniki CI.

Aby zatrzymać wyłącznie swój demonstrator, odczytaj jego nazwę z session.json:

```powershell
$session = Get-Content "$output/session.json" | ConvertFrom-Json
docker stop "$($session.project)-api-1" "$($session.project)-prometheus-1"
```

Wyniki aktualnego przebiegu: [raport zajęć 11](../reports/lesson11_monitoring.pl.md).
