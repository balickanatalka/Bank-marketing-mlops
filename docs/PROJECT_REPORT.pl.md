---
title: Bank Marketing MLOps — raport techniczny i mapa dowodów
updated: 2026-12-22
---

# 0. Deklaracja i mapa dowodów

Projekt indywidualny, docelowy poziom **5,0**. System obejmuje ranking
kontaktów, lokalne wdrożenie API, obserwację i kontrolowany cykl życia modelu.
Asystent RAG udostępnia dokumentację. **Brak potwierdzenia gotowości produkcyjnej.**
Ocena i samodzielna obrona pozostają otwarte.

| Czego szukasz | Punkt wejścia |
| --- | --- |
| Jak odtworzyć wynik i sprawdzić testy | [README](../README.md), [protokół](EXPERIMENT_PROTOCOL.md), [karta końcowa](FINAL_MODEL_CARD.pl.md) |
| Które wymagania mają dowód | [37 kryteriów](COMPLIANCE_MATRIX.pl.md), [warunki akceptacji](0101-acceptance.pl.md) |
| Jak zmieniał się stan systemu | [3 grudnia](../reports/readiness_20261203.pl.md), [14 grudnia](../reports/coursework_20261214.pl.md), [15 grudnia](../reports/compliance_audit_20261215.pl.md) |
| Co sprawdziło zdalne CI | [GitHub Actions dla a199f027](https://github.com/balickanatalka/Bank-marketing-mlops/actions/runs/50948100430) |

Wyniki z 18–22 grudnia 2026 r. opisane jako lokalne to podsumowania zachowanych
raportów. Surowe żądania, bazy, pakiety modeli i materiały recenzenta pozostają
poza repozytorium. Publiczne odnośniki do kodu pokazują mechanizm kontroli.
Każdy wynik odnosi się do wskazanej wersji i zakresu próby.

# 1. Problem i kontekst

Analityk kampanii potrzebuje kolejności kontaktów przed rozpoczęciem rozmów.
Zmienna `y=yes` oznacza subskrypcję lokaty. Sukces rankingu mierzymy przez
Average Precision (AP) względem Dummy na tym samym oknie. Dodatkowo raportujemy
recall i precision przy stałym progu 0,5. Model nie służy do automatycznego
podejmowania decyzji o klientach.

# 2. Dane

[UCI Bank Marketing](https://archive.ics.uci.edu/dataset/222/bank+marketing),
wariant `bank-additional-full.csv`, obejmuje kampanie portugalskiego banku
od maja 2008 do listopada 2010. Zawiera 41 188 wierszy i 21 kolumn liczbowych
i kategorycznych, w tym 4 640 odpowiedzi `yes`. [Manifest](../metadata/data_manifest.json)
określa źródło i SHA-256. Obowiązuje [CC BY 4.0](../DATA_LICENSE.md).

[Karta danych](DATA_CARD.md) opisuje `unknown` i `pdays=999`, które oznacza
brak wcześniejszego kontaktu. Brak identyfikatora klienta i pełnych dat ogranicza
kontrolę powtórzeń. Dwanaście identycznych wierszy nie dowodzi tożsamości osób.
Dane historyczne mogą słabo reprezentować współczesną kampanię.

# 3. Potok i środowisko

[Python 3.12.16](../.python-version), uv 0.13.9, [blokada wersji](../uv.lock)
i [konfiguracja z ziarnem 42](../configs/config.yaml) określają środowisko.
`uv run --locked python -m src.cli all` przygotowuje dane, trenuje dwa modele
i ocenia je na walidacji. [DVC](../dvc.yaml) rozdziela pobranie, walidację,
przygotowanie, trening i ocenę. Dane można odzyskać z UCI bez prywatnego remote.

[Walidacja](../src/data/validation.py) poprzedza [podział chronologiczny](LEAKAGE.md).
Train ma 24 712 wierszy, validation 6 178, final_test 4 118 i replay 6 180.
[Transformacje](../src/features/build.py) dopasowujemy wyłącznie na train.
Dziesięć cech dostępnych przed kontaktem nie obejmuje `duration` ani `y`.
Ten sam dopasowany Pipeline obsługuje późniejszą predykcję.

Lokalne uzupełnienie reprodukcji z 20 grudnia na `3566584` potwierdziło
wykonanie i powtórzenie etapów DVC bez zaległych zmian po powtórzeniu.
W dwóch seriach MLflow po sześć modeli maksymalna różnica porównanych metryk
wyniosła 0. Każda seria miała oddzielną bazę SQLite i artefakty.

# 4. Model i eksperymenty

[Porównanie](../reports/experiment_comparison.md) obejmuje Dummy, dwie regresje
logistyczne (z wagami klas i bez), Random Forest, HistGradientBoosting i XGBoost.
[MLflow](../src/experiments.py) zapisuje konfigurację, identyfikatory przebiegów,
metryki i modele. Na wspólnej walidacji wybieramy największe AP powyżej Dummy,
pod warunkiem zachowania recall co najmniej na poziomie zwykłej regresji logistycznej.
Wybrana regresja logistyczna po skalowaniu i kodowaniu kategorii pozwala
uzyskać ranking dla mieszanych danych przy prostym sposobie predykcji.

| Okno | AP modelu | AP Dummy | Recall klasy yes przy 0,5 |
| --- | --- | --- | --- |
| [Walidacja](MODEL_CARD.md) | 0,185046394 | 0,128520557 | 0,008816121 (7/794) |
| [Jednorazowy final_test](../reports/final_test_20261215.json) | 0,108787363 | 0,068237008 | 0,064056940 |

Na końcowym oknie precision wyniosła 0,339623, ROC AUC 0,583774, a lift
w pierwszych 10% rankingu 1,8185. Accuracy 0,927635 była niższa od 0,931763
dla Dummy. Przy progu 0,5 model pomija ponad 93% przypadków pozytywnych.
[Zamrożony kandydat](FINAL_MODEL_CARD.pl.md) `bank-marketing-final-candidate` v1
ma wynik `REPORT_ONLY`. Raport nie zmienił aliasów. Nie wolno ponownie
wykorzystać final_test ani replay do strojenia lub wyboru wersji.

# 5. Testy

[Strategia](TEST_STRATEGY.md) obejmuje schemat i jakość danych, transformacje,
zgodność treningu i predykcji, rejestr, kontrakty, reakcje na błędy oraz
[rzeczywistą bramkę UCI](../tests/test_uci_quality.py).

- **15 grudnia** w lokalnym audycie zapisano 661 PASS i 23 SKIP.
- **18–19 grudnia** świeży klon `3566584` na tym samym komputerze dał
  209/209 zgodnych wersji zależności, 773 PASS, 23 SKIP i 3 testy wyłączone
  z wyboru. Dodatkowo wyłączono moduł testów `final_evaluation`. JUnit
  potwierdził wykonanie bramki UCI. Sprawdzono rzeczywiste HTTP 200/422/503.
  Część integracji wymagała kontenerów lub działającego wydania.
- **22 grudnia** zdalne zadania funkcjonalne dla `a199f027` zakończyły się
  sukcesem. Wyniki bezpieczeństwa opisano w sekcji 7.

Przebiegi częściowo się pokrywają. Nie sumujemy ich liczebności. Techniczne
odtworzenie na tym samym sprzęcie pozostawia [niezależny odbiór](INDEPENDENT_REVIEW.md)
otwarty.

# 6. Pakowanie i udostępnienie

[Lokalny rejestr](MODEL_REGISTRY.pl.md) rozdziela rejestrację, nadanie aliasu
`challenger` i promocję. Pakiet zawiera model skops z transformacjami, schemat
i manifest. Przy ładowaniu przenośnego pakietu [kod](../src/serving_bundle.py)
sprawdza zewnętrzną oczekiwaną sumę potwierdzenia (receipt) oraz integralność
plików przed deserializacją. Suma kontrolna nie potwierdza autorstwa.

[FastAPI](../src/serving.py) udostępnia [kontrakt v1](api/openapi-v1.json).
`GET /health` sprawdza proces, `GET /ready` gotowość, a `GET /model-info`
wersję załadowaną do pamięci. `POST /api/v1/predict` obsługuje predykcje.
Błędne wejście daje 422, niedostępny model 503. [Pochodzenie modelu](LINEAGE.md)
łączy wersję i receipt z przebiegiem MLflow, kodem, konfiguracją, blokadą
zależności oraz sumami danych. Gdy źródła miały lokalne zmiany, sam Git SHA
nie wystarcza do identyfikacji wersji. W lokalnym przeglądzie wdrożenia powiązano
identyfikator przebiegu, sumę modelu, manifest wydania, wyniki 200 par SHADOW,
identyfikator obrazu i dziennik promocji oraz wycofania.

## Asystent dokumentacji

Oddzielny endpoint `POST /api/v1/ask` korzysta z Microsoft Agent Framework,
Qdrant i modeli Ollama. [Karta RAG](RAG_MODEL_CARD.pl.md) opisuje dozwolone
źródła, ślady, cytowania, odmowy i ograniczenia. Asystent nie zmienia modeli.

Lokalny DEV20 z 22 grudnia dla `balanced_v1 / rag_v32` uzyskał **PASS rozwojowy**.
W 13 z 14 przypadków wymagających odpowiedzi spełniono kryterium kompletności,
poprawności i źródła (**92,86%**). Potwierdzono 6/6 wymaganych odmów.
P95 wyniósł **3,282 s** przy zapisanych wynikach wyszukiwania. [Kod oceny rozwojowej](../scripts/evaluate_rag_development.py)
opisuje kryteria automatyczne. Czas DEV20 nie obejmuje pełnego HTTP z Qdrant.

Niezależna kwalifikacja pozostaje **PENDING**. W publicznej historii znalazły się
dwa pytania z odłożonego zbioru. Ogranicza to niezależność historycznej ewaluacji
(**FAIL 83,33%**). [Zestawienie prób](0101-acceptance.pl.md#jakość-rag)
oddziela te wyniki od wcześniejszej próby HTTP oraz od DEV20.

# 7. CI i łańcuch dostaw

[GitHub Actions](../.github/workflows/ci.yml) na czystym runnerze sprawdza
kod, dane UCI, testy, krótki trening, budowę OCI i cykl życia. [Kontrola obrazu](../.github/actions/check-image/action.yml)
wiąże SBOM i atestacje pochodzenia z digestem. Nie deklarujemy podpisu autora.

W [przebiegu 50948100430](https://github.com/balickanatalka/Bank-marketing-mlops/actions/runs/50948100430)
trzy zadania funkcjonalne i Gitleaks historii uzyskały PASS.
`security_dev` oraz `security_runtime` (pip-audit) i `security_image` (Trivy)
uzyskały **FAIL**. Cały workflow ma wynik **FAIL**, `publish` ma status SKIPPED.
Skan sekretów obejmuje rozpoznawane wzorce. Nie gwarantuje braku danych osobowych
czy poufnych. [Zestawienie](0101-acceptance.pl.md#github-actions-i-bezpieczeństwo)
oddziela starsze liczniki podatności od aktualnego wyniku CI.

# 8. Wdrożenie i wycofanie

Operator uruchamia [skrypt demo](../scripts/demo_lesson10.py) dla przygotowanych
artefaktów. Skrypt weryfikuje sumy, uruchamia BLUE v1 i GREEN v2 w Compose
oraz sprawdza je przez HTTP. [Raport slotów](../reports/lesson10_stage2.pl.md)
dokumentuje lokalne automatyczne wdrożenie. Dostarczenie przez GHCR wymaga
osobnego wywołania na `main` i siedmiu zielonych bramek. Brakuje wykonanej
ścieżki CI → GHCR → [staging](../scripts/ci_staging.py) dla tego samego obrazu.

Lokalne próby z 20–21 grudnia korzystały z syntetycznych rekordów i rzeczywistych
wywołań HTTP. Pierwszy klient PROBE zakończył pracę przed wysłaniem żądań
z powodu błędu importu. Po poprawce potwierdzono 32/32 kontrole BLUE/GREEN.
W odrębnej serii SHADOW klient otrzymał 12/12 odpowiedzi BLUE z kodem 200,
także podczas trzech błędów i trzech przekroczeń czasu po stronie kopii GREEN.
Walidator offline potwierdził 61/61 kontroli.

1. W trybie SHADOW klienci otrzymali odpowiedzi BLUE. GREEN ukończył
   200/200 unikalnych par i przeszedł kwalifikację przed promocją.
   Porównanie konfiguracji kontenerów zachowało pomocniczy FAIL z powodu
   zmiany reprezentacji `OomKillDisable` z `false` na `null`.
2. Po zatwierdzeniu GREEN trzy kolejne odpowiedzi 503 wyzwoliły
   [automatyczny rollback](../scripts/rollback_lesson10.py).
   Powrót do BLUE v1 zajął **2,609 s**. Potwierdzono HTTP 200, generację 5,
   `champion=1` i `challenger=2`.
3. **Mechanizm PASS, zgodność proceduralna FAIL.** Plan uwzględnił tylko jedno
   z dwóch sprawdzeń gotowości BLUE. Wykonano 7 bezpośrednich predykcji zamiast 6.
   To oddzielna kategoria od ośmiu predykcji przez router (5 × 200 i 3 × 503).

[Wcześniejsza demonstracja](../reports/lesson10_stage5.pl.md) ma własny pomiar.
Odzyskiwanie przerwanego przełączenia i wycofanie już aktywnego GREEN
to dwa odrębne przypadki.

# 9. Monitoring

[Prometheus i OpenTelemetry](MONITORING.pl.md) obejmują opóźnienia i błędy HTTP,
jakość danych i dryf, a po otrzymaniu etykiet również AP, recall i lift.
[Raport okien](../scripts/report_monitoring.py) oznacza brak etykiet jako brak
dostępnej metryki. [Reguły](../configs/prometheus/rules.yaml) wymagają m.in.
ponad 2% odpowiedzi 5xx i co najmniej 50 żądań w oknie przez 5 minut.
Alert dryfu wymaga dwóch kolejnych okien i udziału dryfujących cech powyżej 30%.

**SLO usługi** wymaga ≥1800 s, ≥1500 predykcji, dostępności ≥99% oraz p95
**<500 ms** zarówno u klienta, jak i w histogramie Prometheusa. Historyczny
profil syntetyczny obejmował jednego klienta i jeden rekord na sekundę.

| Zakres | Czas i sukcesy | Dostępność | p95 klienta / PromQL | Stan |
| --- | --- | --- | --- | --- |
| [3 grudnia](../reports/readiness_20261203.pl.md), obraz `2c845d…` | 1800 s, 1800/1800 | 100% | 47 / 21,34 ms | PASS historyczny |
| [15 grudnia](../reports/slo_20261215.json), obraz `461886…` | 1800 s, 1800/1800 | 100% | 47 / 22,961 ms | PASS historyczny |
| Aktualna para, obraz `9e65ca…` i BLUE v1 (receipt `c04932…`) | Brak pomiaru | — | — | **BLOCKED** |

W kontroli stabilności VM oczekiwanie zaplanowane na 60 s zajęło 77,895 s.
Odnotowano przestój i soft lockup. Kontrola środowiska nie mierzyła opóźnienia
API. Żaden wcześniejszy PASS nie kwalifikuje nowej pary obraz–model.

# 10. Dryf i ponowne trenowanie

[Kontrolowany trening](LESSON12.pl.md) wykorzystuje oddzielne kohorty
syntetyczne. Dwa oznaczone okna dryfu wykryte przez PSI/TV mogą uruchomić
[wyzwalacz](../scripts/trigger_drift_ct.py). Okna stanowią sygnał.
Trening korzysta z nowych danych po weryfikacji etykiet, chronologii,
rozłączności identyfikatorów i sum kontrolnych. Zdarzenia są deduplikowane.

[Bramki](../src/continuous_training.py) porównują challengera z championem
i Dummy na nowym oknie i na stałym zbiorze odniesienia. Wymagają AP ponad
Dummy oraz braku spadku AP i recall wobec championa. Przed aktywacją
sprawdzane są także kontrakt, pochodzenie, SHADOW i gotowość.
[Zapisane scenariusze](../reports/LIFECYCLE_STATUS.pl.md) potwierdzają
`PROMOTED` dla poprawnego kandydata, `REJECT` dla regresji,
`ROLLED_BACK` przy awarii aktywacji i `BLOCKED` przy braku etykiet
lub niezgodnej sumie danych.

**Rozszerzenie** ocenia, czy metryka ogólna ukrywa różnice między grupami.
[Analiza replay](../reports/lesson12_lifecycle.pl.md) obejmuje 6 180 rekordów,
trzy grupy wieku i trzy grupy wykształcenia. Raport podaje liczebności,
przedziały Wilsona dla precision i recall oraz bootstrap dla AP.
Małe grupy zwiększają niepewność. Nie dowiedziono równego traktowania w populacji.
Średni błąd bezwzględny przybliżenia AP wyniósł 0,199052. Przybliżenie nie służy
do promocji.

# 11. Ryzyka i runbook

[Model zagrożeń](THREAT_MODEL.pl.md), [rejestr ryzyk](RISK_REGISTER.pl.md)
i [runbook](RUNBOOK.pl.md) obejmują m.in. naruszenie integralności pakietu,
brak etykiet, błędną interpretację jakości, podatności oraz ryzyka RAG.

W [teście awarii monitorowanej usługi](../reports/lesson11_monitoring.pl.md)
API zwracało 503. Alert `BankPredictionErrors` odczytano w stanie `firing`
po 347,922 s. Przyczyną było błędne potwierdzenie integralności pakietu.
Po przywróceniu właściwego receipt dla tego samego obrazu i modelu potwierdzono
gotowość HTTP 200, predykcję v1 oraz `up=1`. To osobna próba od rollbacku
i od pomiarów SLO.

# 12. Podsumowanie

Zachowane dowody obejmują reprodukcję techniczną, lokalne wdrożenie,
obserwację, wycofanie i kontrolowany cykl życia modelu. Najważniejsze ograniczenia
to niski recall, trzy niezaliczone bramki bezpieczeństwa, brak dostawy obrazu
przez CI, proceduralny FAIL demonstracji, brak bieżącego SLO i otwarta
niezależna kwalifikacja RAG. [Warunki akceptacji](0101-acceptance.pl.md)
rozdzielają te decyzje.

# 13. Nota o AI

Codex wspierał analizę wymagań, implementację, przygotowanie testów, diagnostykę,
prace nad RAG i CI oraz redakcję dokumentacji, w tym aktualizację z 22 grudnia.
Wyniki liczbowe pochodzą z zapisanych przebiegów. Autor odpowiada za własny
przegląd, wyjaśnienie decyzji, zgodność z zasadami zajęć i samodzielną obronę.
Pomoc AI nie stanowi niezależnej recenzji.

# 14. Źródła

- [UCI Bank Marketing](https://archive.ics.uci.edu/dataset/222/bank+marketing), DOI 10.24432/C5K306.
- [scikit-learn Pipeline](https://scikit-learn.org/stable/modules/compose.html), BSD-3-Clause.
- [MLflow](https://mlflow.org/docs/latest/index.html), Apache-2.0.
- [DVC](https://dvc.org/doc), Apache-2.0.
- [FastAPI](https://fastapi.tiangolo.com/), MIT.
- [Prometheus](https://prometheus.io/docs/introduction/overview/), Apache-2.0.
- [OpenTelemetry Python](https://opentelemetry.io/docs/languages/python/), Apache-2.0.
- [Karta RAG i źródła wag](RAG_MODEL_CARD.pl.md).
- [Pochodzenie i licencje komponentów](THIRD_PARTY_NOTICES.md).
- Kryteria projektu zaliczeniowego udostępnione przez prowadzącego w Moodle.
