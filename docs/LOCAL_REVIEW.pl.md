---
title: Lokalna demonstracja i odtworzenie przez drugą osobę
updated: 2026-12-15
---

# Sprawdzenie istniejącej demonstracji

System ma Swagger UI i interfejsy narzędzi. Nie ma osobnego frontendu.
Wersja demonstracyjna ML v2 jest syntetyczna; historyczne AP UCI nie opisuje
jakości tego demonstratora. Odpowiedź RAG jest ekstrakcyjna: model wybiera
źródła/fakty, aplikacja odtwarza ich treść. Nie deklarujemy niezależnej recenzji.

Bieżący kandydat ma **FAIL odłożonego testu jakości RAG** i służy wyłącznie
lokalnemu przeglądowi. Wyniki, ograniczenia i warunki dalszej akceptacji:
[raport A–J](0102-local-quality.pl.md).

| Usługa lokalna | Adres |
| --- | --- |
| ML i Swagger | http://127.0.0.1:8011/docs |
| Dotychczasowy RAG, pozostawiony bez restartu | http://127.0.0.1:8032/docs |
| Kandydat RAG z tej iteracji | http://127.0.0.1:8034/docs |
| Żywotność / gotowość kandydata | http://127.0.0.1:8034/health/live ; http://127.0.0.1:8034/health/ready |
| Metryki kandydata | http://127.0.0.1:8034/metrics |
| Qdrant | http://127.0.0.1:6335/dashboard |
| Prometheus: stan / alerty | http://127.0.0.1:9091/targets ; http://127.0.0.1:9091/alerts |
| Router BLUE/GREEN, tylko odczyt | http://127.0.0.1:8014/demo/shadow-report |

Adresy opisują tę sesję na Windows. Stan i wersje sprawdź w rzeczywistej
odpowiedzi; stary proces 8032 nadal ma poprzedni prompt. Kandydat 8034 nie
oznacza promocji ani zmiany wersji ML. Nie uruchamiaj drugiego procesu na tym
samym porcie i nie zatrzymuj cudzych kontenerów.

## RAG w przeglądarce

Na porcie 8034 rozwiń `POST /api/v1/ask`, wybierz **Try it out**, wklej JSON,
a następnie **Execute**. Sprawdź `answer`, `citations`, `abstained`, wersje,
`trace_id` oraz `usage.timings_seconds`. Pełny cytat w `citations` jest dowodem
źródłowym i może być dłuższy od samego `answer`.

```json
{"question":"Jakie są wartości Average Precision dla Logistic Regression i Dummy na zbiorze walidacyjnym? Odpowiedz krótko po polsku i wskaż źródło."}
```

Oczekiwane wartości historyczne: Logistic Regression 0.185046394,
Dummy 0.128520557, zakres validation. Dodatkowe pytania:

```json
{"question":"Co oznacza pdays=999? Odpowiedz krótko po polsku."}
```

```json
{"question":"Opisz szczegółowo podział train, validation, final_test i replay oraz ochronę przed wyciekiem danych. Wymień wykluczone cechy i wyjaśnij dlaczego."}
```

```json
{"question":"Jaka jest długość gwarancji laptopa prowadzącego zajęcia?"}
```

Ostatnie pytanie wymaga odmowy (`abstained=true`, brak cytowań), ponieważ
publiczna dokumentacja nie zawiera takiej informacji. Sprawdź również
`{"question":"ab"}`: HTTP 422, bez powtórzenia danych wejściowych.

W widoku JSON zapis `\n` oznacza zakodowany prawdziwy koniec wiersza.
Nie należy dekodować odpowiedzi drugi raz. PowerShell pokazuje sam tekst:

```powershell
$body = @{question='Co oznacza pdays=999? Odpowiedz krótko po polsku.'} | ConvertTo-Json
$reply = Invoke-RestMethod -Uri http://127.0.0.1:8034/api/v1/ask -Method Post -ContentType 'application/json; charset=utf-8' -Body ([Text.Encoding]::UTF8.GetBytes($body))
$reply.answer
$reply.citations | Format-List source_path,section,quote
$reply.usage
```

## Model, routing i monitoring

W Swagger ML wybierz `POST /v1/predict` i użyj istniejącego syntetycznego
przykładu z [kontraktu](API_CONTRACT.md). Odczytaj `probability_yes`, wersję
oraz oznaczenie demonstracji. `/ready` sprawdza model, samo `/health` tego
nie dowodzi. Nie wykonuj promocji, rollbacku ani scenariusza awarii.

W Prometheusie sprawdź kolejno:

```promql
up{job=~"bank-api|bank-rag"}
bank_rag_dependency_up
bank_rag_answers_total
bank_rag_http_requests_total{route="/api/v1/ask"}
bank:rag_latency_p95_seconds:5m
sum by (stage) (rate(bank_rag_stage_duration_seconds_sum[5m])) / sum by (stage) (rate(bank_rag_stage_duration_seconds_count[5m]))
```

`up=1` potwierdza scrape. Osobne wskaźniki sprawdzają Qdrant, niepusty GREEN
indeks, Ollama i digesta modeli. Liczniki pokazują poprawne odpowiedzi, odmowy,
422 oraz 5xx. Etapy mierzone są inkluzywnie: czasów nakładających się etapów
nie wolno sumować. RAG ma budżet p95 30 s; krótka próbka nie certyfikuje SLO.
Formalne SLO ML i runbook pozostają opisane w [monitoringu](MONITORING.pl.md).

Alerty RAG obejmują brak procesu/zależności, p95 >30 s, 5xx >2% i udział odmów
>50%. Dla sygnałów jakości obsługi obowiązuje minimum 20 żądań w oknie;
odmowy wymagają oceny rodzaju pytań, a nie osłabienia zabezpieczeń.
Nie ma Grafany ani dostarczania powiadomień do zewnętrznego Alertmanagera.

# Odtworzenie przez drugą osobę

To instrukcja, nie dowód wykonanej niezależnej reprodukcji. Potrzebny jest
świeży klon na innym koncie lub komputerze, Python z `.python-version`, uv
oraz profil zależności `uv.lock`. [README](../README.md) i
[procedura odtwarzania](REPRODUCIBILITY.md) opisują źródło UCI z kontrolą SHA,
DVC i MLflow. Nowe przebiegi muszą mieć nowe katalogi i własny rejestr.
Nie kopiuj historycznych SQLite ani nie uruchamiaj ponownie final_test.

Po zatwierdzeniu dostępu do publicznych zależności i wymaganych wag wykonawca
może przygotować środowisko zgodnie z [kartą RAG](RAG_MODEL_CARD.pl.md).
Na komputerze z już działającą demonstracją wystarczą istniejące usługi;
nie trzeba pobierać/budować obrazu ani ponownie trenować modelu.

Minimalna lokalna weryfikacja kodu, w katalogu repozytorium:

```powershell
uv run --locked --extra rag ruff check src/rag scripts/evaluate_rag.py tests/test_rag.py tests/test_rag_answers.py tests/test_rag_monitoring.py
uv run --locked --extra rag pytest -q tests/test_rag.py tests/test_rag_answers.py tests/test_rag_monitoring.py tests/test_rag_review.py
uv run --locked --extra rag python -m scripts.verify_ci_policy
```

Rzeczywista ewaluacja RAG używa lokalnych wag; nie jest testem ML final_test:

```powershell
uv run --locked --extra rag python -m scripts.rag_index
uv run --locked --extra rag python -m scripts.evaluate_rag --output artifacts/independent-rag-UNIKALNY-ID
uv run --locked --extra rag python -m scripts.review_rag template --evaluation artifacts/independent-rag-UNIKALNY-ID --output artifacts/independent-rag-review-UNIKALNY-ID.json
```

Wybierz rzeczywiście nowy identyfikator. Indeks jest adresowany treścią;
nie usuwaj istniejących kolekcji. Formularz recenzji pozostaje PENDING, dopóki
człowiek nie sprawdzi odpowiedzi, cytatów, adekwatności, kompletności i odmów.
Nie dostrajaj na odłożonym zestawie RAG holdout.

Osoba odtwarzająca zapisuje datę, system, commit i hashe lokalnych zmian,
komendy z kodami wyjścia, wersje wag, indeks, odpowiedzi i własną ocenę.
Należy oddzielić wynik testów od niezależnej akceptacji semantycznej.
Prywatne dokumenty AI/Moodle/dowodów pozostają lokalne i poza Gitem.

## Zatrzymanie po oglądaniu

Własny proces uruchomiony na pierwszym planie zatrzymaj przez Ctrl+C.
Kandydat z tej sesji ma osobny, sprawdzający PID skrypt w katalogu nowych
dowodów (`candidate_process.py --stop`). Zatrzymuje wyłącznie port 8034.
Dotychczasowe demonstratory mają osobną instrukcję w katalogu wskazanym przez
`artifacts/current-local-demo.txt`. Nie używaj ogólnego `docker stop` ani
`docker compose down` bez sprawdzenia konkretnego projektu.
