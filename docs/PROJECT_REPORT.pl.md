---
title: Projekt zaliczeniowy — raport i mapa dowodów
updated: 2026-12-15
---

# 0. Deklaracja i mapa dowodów

Cel: kumulatywny poziom 5,0 według wymagań prowadzącego i `PROJECT_PLAN.md`.
Status: **nieukończony; przejście do zajęć 13 zablokowane**. Działające
demonstratory nie zastępują zielonych skanów, dostarczenia przez CI i jakości RAG.
Repozytorium i obrona pozostają indywidualne; student musi rozumieć oraz samodzielnie
przedstawić cały przepływ. Nie deklarujemy oceny ani wykonania obrony.

| Obszar | Implementacja i dokumentacja | Dowód / ograniczenie |
| --- | --- | --- |
| Dane, problem, reprodukcja | README, DATA_CARD, manifest, pyproject, uv.lock | Pobrane ponownie UCI i walidacja SHA/schema w izolowanej kopii |
| Pipeline i eksperymenty | `src/experiments.py`, EXPERIMENT_PROTOCOL | Zapisane eksperymenty, Dummy, karta modelu; testy z rzeczywistym UCI |
| Testy i kontrakt | `tests/`, API_CONTRACT, OpenAPI v1 | 661 PASS, 23 SKIP w pełnym lokalnym przebiegu; końcowe poprawki RAG osobno 85 PASS; pominięcia nie są PASS |
| Rejestr i lineage | MODEL_REGISTRY, `src/registry.py` | Metadane, hashe, aliasy, bramki i testy odmowy |
| CI i dostarczanie | workflow CI, Dockerfile, `scripts/ci_staging.py` | Dodano obowiązkowe CT i demo opublikowanego digesta; brak zdalnego potwierdzenia |
| Shadow i rollback | instrukcje LESSON10_STAGE1–5 | Lokalny demonstrator, rzeczywiste API i odtwarzanie stanu w testach |
| Monitoring i SLO | MONITORING, `scripts/measure_slo.py` | SLO jest osobnym, pełnym pomiarem, z progiem czasu i liczby żądań |
| Dryf i CT | LESSON12, lifecycle modules | Syntetyczny CT i osobna analiza replay bez strojenia na replay |
| RAG | RAG_MODEL_CARD, `src/rag/`, frozen eval | Rzeczywiste Ollama/Qdrant; próby zachowane, końcowa akceptacja jakości otwarta |
| Ryzyka i incydenty | THREAT_MODEL, RISK_REGISTER, RUNBOOK | Udokumentowana reakcja i testy scenariuszy awarii |

Dokładne ścieżki, hashe raportów oraz statusy bieżącego przeglądu zawiera
[raport gotowości](../reports/readiness_20261203.pl.md).
Kontynuację z 2026-12-14, świeże testy i pięć decyzji cyklu CT opisuje
[raport automatyzacji](../reports/coursework_20261214.pl.md).
Duże obrazy, dane, bazy i wyniki lokalne pozostają w ignorowanym `artifacts/`.
Nie należy ich dodawać do historii Git.

Aktualny audyt wszystkich 37 wymagań oraz dodatkowych punktów PDF:
[macierz zgodności](COMPLIANCE_MATRIX.pl.md), [raport audytu](../reports/compliance_audit_20261215.pl.md).
Braki zewnętrzne i czerwone bramki nie są deklarowane jako spełnione.

## Aktualizacja statusu — 2026-12-17

Dalsze sekcje zachowują historyczne wyniki i daty audytu z 2026-12-15.
Ostatnie zachowane dowody bezpieczeństwa rozróżniają: izolowany obraz
ML API po poprawce — **45 HIGH** (2026-12-16; 47 → 45), aktywny
Qdrant 1.20.0 — **93 HIGH** oraz izolowany Qdrant 1.20.4 — **78 HIGH**
(2026-12-17; bez przełączenia RAG), Prometheus 3.13.6 — **16 HIGH**
(2026-12-16) i pełny profil dev — **6 wpisów pip-audit w diskcache/orjson**.
Skany wymienionych obrazów nie wykazały CRITICAL, ale nadal mają FAIL.
Wyników nie sumujemy między komponentami i nie zastępujemy nimi wcześniejszych
raportów. Nie wykonano teraz skanów podatności Trivy/pip-audit ani aktualizacji usług.

Ostatnia ograniczona próba RAG z 2026-12-16: **75% kompletności przy wymaganych
90% — FAIL**, pomimo poprawnych kontroli HTTP, cytowań i wymaganych odmów.
Niezależna recenzja człowieka i odtworzenie ze świeżego klonu nadal są PENDING.
Szczegóły, daty i źródła: [bieżące warunki zamknięcia](0101-acceptance.pl.md).

Publikacja kodu przez `git push` uruchamia CI, w tym testowe budowy i syntetyczne
CT. Nie uruchamia joba publikacji obrazu. Ten wymaga ręcznego
`workflow_dispatch` z `publish=true`, gałęzi `main` i sukcesu wszystkich
siedmiu bramek. Dopiero wtedy następują push obrazu do GHCR i nietrwałe demo
na runnerze. Żaden z tych etapów nie potwierdza podmiany działających usług.

# 1. Problem i kontekst

System porządkuje potencjalne kontakty kampanii bankowej według prawdopodobieństwa
subskrypcji lokaty (`y=yes`). Użytkownikiem jest analityk kampanii.
Predykcja dotyczy chwili przed kontaktem. Główna metryka to Average Precision,
porównywana z Dummy na tym samym oknie. Recall i precision przy progu 0,5 są
raportowane oddzielnie. Projekt akademicki nie podejmuje decyzji o realnych osobach.

# 2. Dane

Publiczny [UCI Bank Marketing](https://archive.ics.uci.edu/dataset/222/bank+marketing),
DOI 10.24432/C5K306, licencja CC BY 4.0, wariant `bank-additional-full.csv`:
41 188 wierszy × 21 kolumn. Dane mieszane, separator `;`, target `yes/no`.
Pochodzą z okresu maj 2008–listopad 2010. Manifest zapisuje źródło i SHA-256.
Szczegóły: [DATA_CARD](DATA_CARD.md), [licencja](../DATA_LICENSE.md).

Ograniczenia: historyczna domena, niezrównoważone klasy, kategorie `unknown`,
brak pełnych dat i identyfikatora klienta, 12 identycznych wierszy. Równość
wierszy nie dowodzi tożsamości osoby. `pdays=999` oznacza brak wcześniejszego
kontaktu. Nie usuwamy automatycznie tych rekordów ani nie udajemy pełnej
niezależności klientów.

# 3. Potok i środowisko

Python jest przypięty w `.python-version`, zależności w `uv.lock`, konfiguracja
w `configs/`; parametry DVC wskazuje `configs/lesson4.yaml`. Ziarna są jawne. Polecenia odtworzenia potoku
zawiera README; `dvc repro` łączy przygotowanie, trening i ewaluację.
Przed treningiem walidowane są schemat i jakość danych.

Podział chronologiczny: train 60%, validation 15%, final_test 10%, replay 15%.
Transformacje dopasowywane są na train i współdzielone z inferencją w Pipeline.
`duration` oraz target nie trafiają do cech. Historyczne final_test/replay nie
służą strojeniu, retrainingowi ani wyborowi challengera.

# 4. Model i eksperymenty

Model logistyczny z kodowaniem kategorii i skalowaniem jest prostym,
kontrolowanym rozwiązaniem tabelarycznym. Pozwala sprawdzić proces i porównać
wynik z Dummy oraz innymi kontrolowanymi wariantami, bez maksymalizowania
metryki kosztem poprawności. Parametry, metryki i artefakty zapisuje MLflow.

[Historyczna karta modelu](MODEL_CARD.md) opisuje kandydata walidacyjnego: AP 0,185046394
wobec Dummy 0,128520557. Przy progu 0,5 recall wynosi tylko 0,008816121
(7 z 794 pozytywnych przypadków). Nie uzasadnia to automatycznych decyzji.
Wersja z karty nie jest potwierdzeniem aktualnie wdrożonego championa.

Po sześciu kontrolowanych eksperymentach zamrożono model i za zgodą użytkownika
wykonano jednorazowy [raport końcowy](FINAL_MODEL_CARD.pl.md): final_test 4118 rekordów,
AP 0,108787363 vs Dummy 0,068237008, recall 0,064056940. Raport nie zmienił aliasu
i nie służy selekcji ani promocji. Pieczęć zużycia pozostaje w metadata.

# 5. Testy

Historyczny pełny przebieg audytu z 2026-12-15: **661 PASS, 23 SKIP**, z wykonaną bramką jakości
rzeczywistego UCI. Późniejsze testy obejmują nowy mechanizm jednorazowego final_test,
RAG i jego recenzję, prawdziwy HTTP kontenera oraz BLUE/GREEN. Liczb z nakładających
się przebiegów nie sumujemy. SKIP nie oznacza PASS; wymagane wejścia i zasoby Docker
włączane są osobnymi, izolowanymi przebiegami. Szczegóły i JUnit wskazuje raport audytu.
Czysty Linux odtworzył dane po SHA, pełny potok i rzeczywistą bramkę UCI.

# 6. Pakowanie i udostępnienie

ML: FastAPI, kontrakt v1, wersjonowane OpenAPI, testy wejścia/wyjścia i parytetu
Pipeline. Pakiet skops, manifest i zewnętrzny oczekiwany hash są sprawdzane przed
deserializacją. Rozróżniamy żywotność i gotowość. Rejestr ma metadane, aliasy
oraz regułę promocji. Hash integralności nie jest podpisem autora.

RAG: oddzielny endpoint `/api/v1/ask`, port 8032, publiczna lista źródeł,
cytowania i wersje indeksu/promptu/wag. Nie wpływa na endpoint ML i nie ma
narzędzi zmieniających rejestr. [Karta i instrukcja](RAG_MODEL_CARD.pl.md).

# 7. CI i łańcuch dostaw

CI obejmuje lint, testy, walidację, trening kontrolny, audyt zależności,
historię sekretów, skan obrazu oraz SBOM. Pełny audyt obejmuje też opcjonalne
SDK RAG (`--all-extras`). Publikacja wymaga sukcesu wszystkich bramek.
Wyłączenie telemetrii MLflow używa `MLFLOW_DISABLE_TELEMETRY=true`.

2026-12-15 ponowiono skany. filelock podniesiono do 4.3.0 w locku; przypięte poprawki
glibc/OpenSSL zmniejszyły Trivy z 51 do 43 zgłoszeń HIGH/CRITICAL. Pozostałe nie mają
wskazanych poprawek. Pełny pip-audit nadal wykazuje 6 wpisów w 2 pakietach
(diskcache i orjson). Obraz runtime nie ma zgłoszeń Python w tym skanie.
SBOM 3066 komponentów i powiązanie atestacji z obrazem zweryfikowano; Gitleaks historii
nie wykrył sekretów. Publikacja pozostaje zablokowana. Nie usunięto DVC,
nie obniżono severity, nie ukryto usterek bez poprawki.

# 8. Wdrożenie i wycofanie

Istnieją sloty BLUE/GREEN, shadow, kontrolowana promocja i przetestowany rollback.
Nieudane przełączenie oraz późniejsza awaria zatwierdzonego wydania mają osobne
procedury odzyskania. Demonstratory lokalne nie są dowodem nowej automatycznej
dostawy z zielonego CI. Publikacja obrazu i zdalne staging pozostają zablokowane.

Workflow zawiera już automatyczny staging po dopuszczonej publikacji: pobiera
dokładnie sprawdzony digest, ładuje nowy model syntetyczny i wymaga prawdziwej
predykcji HTTP v1. Błąd daje nieudany job i zachowany raport. Ta ścieżka nie ma
jeszcze dowodu nowego zielonego uruchomienia zdalnego. Osobne lokalne testy Docker
potwierdziły HTTP z modelem i bez modelu oraz 30 testów slotów BLUE/GREEN.
Obowiązkowy job `lifecycle_checks` poprzedza publikację i sprawdza osobny cykl CT.

# 9. Monitoring

Prometheus udostępnia metryki systemu, danych, modelu po etykietach i rankingu.
Alerty oraz raporty mają progi i status niedostępności zamiast sztucznego zera.
SLI/SLO: dostępność co najmniej 99% i p95 poniżej 0,5 s w pełnych 30 minutach.
Pomiar wymaga co najmniej 1500 żądań; skrócony przebieg nie może zwrócić PASS.
Wynik jest związany z konkretnym obrazem, modelem i syntetycznym obciążeniem.
Nie przenosimy go automatycznie na późniejszy build ani rzeczywisty ruch banku.
Świeży pełny pomiar 2026-12-15 zakończył się PASS: 1800 sekund, 1800/1800 żądań,
dostępność 100%, p95 klienta 47 ms, serwera 22,96 ms. Dotyczy poprawionego obrazu
461886… i zamrożonego modelu UCI, przy jednym syntetycznym rekordzie na sekundę.
Dowód: [agregat SLO](../reports/slo_20261215.json).

# 10. Dryf i ponowne trenowanie

Replay oceniono tylko do odczytu. Błąd proxy AP około 0,199 ujawnia jego
ograniczenia; proxy nie jest bramką promocji. Analiza wieku i wykształcenia
podaje support i niepewność, bez twierdzenia o równości wyników w populacji.

CT ma osobne kohorty syntetyczne, kontrolę etykiet, chronologii i hash,
deduplikację wyzwalaczy oraz porównanie champion/challenger na tym samym oknie
i kotwicy. Brak etykiet lub dowodów blokuje zmianę. Shadow i smoke poprzedzają
aktywację; rzeczywista awaria gotowości GREEN przywraca poprzednią wersję.
Nie wdrożono automatycznego treningu na prawdziwym ruchu ani replay.

# 11. Ryzyka i runbook

[Model zagrożeń](THREAT_MODEL.pl.md), [rejestr ryzyk](RISK_REGISTER.pl.md),
[procedura incydentowa](RUNBOOK.pl.md). Ryzyka otwarte obejmują historię danych,
niestabilność małych podgrup, opóźnione etykiety, podatności zależności,
nieuprawnioną zmianę pakietu i błędną interpretację jakości proxy.
RAG dodaje ryzyko nieistotnego cytatu, injection oraz kosztu lokalnych modeli.
Odpowiedź RAG nie uprawnia do zmiany aliasu ani obchodzenia bramek bezpieczeństwa.

# 12. Podsumowanie

Potok, kontrakt, rejestr, monitoring i lokalny cykl życia mają implementację
oraz dowody. Brakuje zakończonych bramek bezpieczeństwa, dopuszczonej dostawy
przez CI i akceptacji jakości RAG. Pełną gotowość do zajęć 13 można zadeklarować
dopiero po zamknięciu tych punktów oraz aktualizacji mapy dowodów.

# 13. Nota o AI

Codex pomagał w audycie wymagań, implementacji kodu, testach, diagnozie błędów
i redakcji dokumentacji, w tym RAG, przeglądzie gotowości z 2026-12-03
oraz automatyzacji CI i demo z 2026-12-14.
Wyniki liczbowe pochodzą z zapisanych przebiegów, nie z odpowiedzi modelu językowego.
Student odpowiada za własny przegląd, rozumienie decyzji, zgodność z zasadami
zajęć i samodzielną obronę. Nie deklarujemy, że ten przegląd lub obrona już nastąpiły.

# 14. Źródła

- [UCI Bank Marketing](https://archive.ics.uci.edu/dataset/222/bank+marketing), DOI 10.24432/C5K306.
- [scikit-learn Pipeline](https://scikit-learn.org/stable/modules/compose.html), BSD-3-Clause.
- [MLflow](https://mlflow.org/docs/latest/index.html), Apache-2.0.
- [DVC](https://dvc.org/doc), Apache-2.0.
- [FastAPI](https://fastapi.tiangolo.com/), MIT.
- [Prometheus](https://prometheus.io/docs/introduction/overview/), Apache-2.0.
- [OpenTelemetry Python](https://opentelemetry.io/docs/languages/python/), Apache-2.0.
- Źródła, licencje i wagi RAG: [RAG_MODEL_CARD](RAG_MODEL_CARD.pl.md).
- Pełniejsze informacje o komponentach: [THIRD_PARTY_NOTICES](THIRD_PARTY_NOTICES.md).
- Wymagania prowadzącego przekazane przez użytkownika i lokalny `PROJECT_PLAN.md`.
