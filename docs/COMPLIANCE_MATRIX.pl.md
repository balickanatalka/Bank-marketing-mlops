---
title: Audyt wymagań projektu — mapa dowodów
updated: 2026-12-15
---

# Zakres i deklaracja

## Aktualizacja statusu — 2026-12-17

Tabele poniżej zachowują daty, metryki i PASS/FAIL audytu z 2026-12-15.
Nie kwalifikują automatycznie późniejszych wariantów kodu ani obrazów.
Ostatnie zachowane skany to: ML API — izolowany obraz po poprawce
**45 HIGH** (2026-12-16), aktywny Qdrant 1.20.0 — **93 HIGH**,
izolowany Qdrant 1.20.4 — **78 HIGH** (oba 2026-12-17), Prometheus 3.13.6 —
**16 HIGH** (2026-12-16). W tych skanach nie wykryto CRITICAL.
Pełny profil dev ma nadal **6 wpisów pip-audit w 2 pakietach**; nie należy
utożsamiać go ze zweryfikowanym runtime ML API. Wszystkie te zakresy
bezpieczeństwa pozostają FAIL; nie aktualizowano aktywnych usług.

Ostatnia ograniczona próba RAG z 2026-12-16 ma **75% kompletności przy
wymaganych 90% — FAIL**. Historyczny PASS automatycznych kontroli RAG w tabeli
dodatkowych punktów nie jest akceptacją tej próby ani niezależną oceną człowieka.
Źródła dowodów, rozdzielenie komponentów i pozostałe blokery:
[bieżące warunki zamknięcia](0101-acceptance.pl.md).
Zwykły push kodu uruchamia CI; publikacja obrazu pozostaje osobnym ręcznym
opt-in, zależnym od sukcesu wszystkich bramek.

## Zachowany zakres audytu — 2026-12-15

Sprawdzono rzeczywisty, 29-stronicowy
`PLAN_BANK_MARKETING_MLOPS_MICROSOFT_RAG_OCENA_5.pdf` oraz wymagania przekazane
w czacie. Poziom docelowy: **5,0; pełna akceptacja nadal otwarta**.
Nie utożsamiamy obecności narzędzia z wykonanym dowodem.
Wymagania są kumulatywne. Niniejsza macierz zastępuje wcześniejsze zestawienia
lekcji 7/9 jako opis aktualnego przeglądu; zachowujemy ich historyczne wyniki.

**PASS lokalny** oznacza wykonaną kontrolę opisanego zakresu, **CZĘŚCIOWO** —
działającą implementację z brakującym dowodem akceptacji, **BLOKADA** —
niespełnioną bramkę, **BRAK** — niewykonaną czynność zewnętrzną.
Główne repozytorium pozostaje niezatwierdzone; audyt nie wykonuje commit/push.
Wszystkie świeże dowody lokalne mają wspólny prefiks:
`artifacts/compliance-audit-20261214-0780fd43125c45759c3a6c6e21fb90df/`
(dalej **AUDYT**). Duże artefakty i prywatny plan pozostają poza historią.

# Ocena 3,0 — 10 wymagań

| ID | Wymaganie | Implementacja i dowód | Stan |
| --- | --- | --- | --- |
| 3.0-01 | Problem, użytkownik, metryka | PROJECT_REPORT §1, README; analityk kampanii, ranking przed kontaktem, AP vs Dummy | PASS lokalny |
| 3.0-02 | Publiczne dane, charakterystyka i licencja | DATA_CARD, DATA_LICENSE; UCI additional-full, CC BY 4.0, 41 188 × 21 | PASS lokalny |
| 3.0-03 | Adekwatny model i uzasadnienie | MODEL_CARD, FINAL_MODEL_CARD; regresja logistyczna z Pipeline dla danych mieszanych | PASS lokalny |
| 3.0-04 | Indywidualne repozytorium i historia | Istniejąca historia Git; autor musi samodzielnie przedstawić i rozumieć projekt. AI nie potwierdza samodzielności | CZĘŚCIOWO |
| 3.0-05 | Jedna komenda prepare/train/evaluate | `python -m src.cli all`, `dvc repro`; AUDYT/clean-linux/result.json | PASS lokalny |
| 3.0-06 | Piny, lock, Python, konfiguracja i seed | pyproject.toml, uv.lock, .python-version, configs; świeże środowisko Linux, Python 3.12.16 | PASS lokalny |
| 3.0-07 | Wersja danych / checksum | data manifest, metadata/*.dvc; świeże UCI pobrane i sprawdzone po SHA-256 | PASS lokalny |
| 3.0-08 | Baseline i poprawny podział | Dummy, chronologiczne 60/15/10/15; LEAKAGE, EXPERIMENT_PROTOCOL, testy; final/replay poza selekcją | PASS lokalny |
| 3.0-09 | Artefakty metryk i modelu | MLflow, skops, manifest, receipt; AUDYT/uci-candidate.json i final-test-result.json | PASS lokalny |
| 3.0-10 | README po świeżym klonie | Czysta lokalna kopia i kontener Linux odtworzyły dane, potok i bramkę UCI. Wymagany dodatkowo przez PDF człowiek jeszcze nie odtworzył | PASS lokalny / BRAK człowieka |

# Ocena 3,5 — 7 wymagań

| ID | Wymaganie | Implementacja i dowód | Stan |
| --- | --- | --- | --- |
| 3.5-01 | Jawne, powtarzalne etapy | dvc.yaml, dvc.lock, src.cli prepare/train/evaluate; czysty przebieg Linux | PASS lokalny |
| 3.5-02 | Parametry, metryki, artefakty eksperymentów | src/experiments.py, MLflow; zachowane run IDs i porównanie sześciu wariantów | PASS lokalny |
| 3.5-03 | Walidacja schematu i jakości | src/data/schema.py; sumy, wymiary, kategorie, null, liczby skończone, etykiety, raport | PASS lokalny |
| 3.5-04 | Testy transformacji i progu jakości | tests/test_features.py, test_uci_quality.py; AUDYT/full-tests.xml, clean-linux/quality-tests.xml | PASS lokalny |
| 3.5-05 | Wspólne cechy i test trening–predykcja | src/features/build.py, pełny fitted Pipeline; testy serving/parytetu | PASS lokalny |
| 3.5-06 | Minimum 3 kontrolowane eksperymenty | 6 wariantów, to samo validation i seed; AUDYT/source-snapshot/artifacts/lesson5/compliance-final-candidate/summary.json | PASS lokalny |
| 3.5-07 | Karta modelu | Historyczna MODEL_CARD z własnym run; nowa FINAL_MODEL_CARD z zamrożeniem, wynikiem i ograniczeniami | PASS lokalny |

# Ocena 4,0 — 6 wymagań

| ID | Wymaganie | Implementacja i dowód | Stan |
| --- | --- | --- | --- |
| 4.0-01 | CI: testy, walidacja, trening na czystym runnerze | .github/workflows/ci.yml, ci_smoke, obowiązkowa bramka UCI, verify_ci_policy; lokalny czysty Linux działa. Nowy zdalny workflow nieuruchomiony | CZĘŚCIOWO |
| 4.0-02 | API lub niezawodny batch | FastAPI src/serving.py; rzeczywisty test kontenera z modelem i bez modelu: AUDYT/container-fixed-tests.xml | PASS lokalny |
| 4.0-03 | Wersjonowany kontrakt i test | serving_contract.py, OpenAPI v1, testy; `/api/v1/predict`, `/health`, `/ready`, `/model-info` oraz dotychczasowe ścieżki | PASS lokalny |
| 4.0-04 | Automatycznie budowany przenośny artefakt | Dockerfile, akcja check-image, rzeczywisty BuildKit/SBOM/provenance; obraz z lokalnego audytu | PASS lokalny / zdalne CI otwarte |
| 4.0-05 | Wersje, metadane, alias i promocja | LocalRegistry i odrębny rejestr CT, CAS, receipt, bramki AP/recall; testy i demonstrator CT | PASS lokalny |
| 4.0-06 | Skan, SBOM, brak sekretów | SBOM i atestacje PASS, Gitleaks historii PASS. pip-audit nadal 6 wpisów w 2 pakietach; Trivy 43 HIGH w 11 unikalnych CVE bez wskazanych poprawek | BLOKADA bezpieczeństwa |

# Ocena 4,5 — 7 wymagań

| ID | Wymaganie | Implementacja i dowód | Stan |
| --- | --- | --- | --- |
| 4.5-01 | Automatyczna dostawa staging/demo | publish → ci_staging, dokładny digest, syntetyczny model, prawdziwa predykcja i retained lineage; testy. Brak nowego zielonego zdalnego dostarczenia | CZĘŚCIOWO |
| 4.5-02 | Bezpieczna zmiana wersji | BLUE/GREEN + shadow; Compose prywatny, bez root i writable bundle; 30 testów slotów z rzeczywistym Dockerem PASS | PASS lokalny |
| 4.5-03 | Automatyczny rollback / sprawdzona procedura | controller, CAS, intent/receipt, osobne recovery i rollback; CT activation_failure → ROLLED_BACK | PASS lokalny |
| 4.5-04 | Metryka systemu, danych i modelu | Prometheus HTTP/latency, schemat/unknown/dryf, AP/recall po etykietach; brak etykiet to unavailable | PASS lokalny |
| 4.5-05 | Progi alertów i dashboard/raport | configs/monitoring.yaml, alert rules, report_monitoring, raporty agregatów; MONITORING | PASS lokalny |
| 4.5-06 | Zasymulowany dryf i reakcja | PSI/TV, dwa kolejne okna; trigger_drift_ct wyzwala kontrolowany CT z oddzielnych kohort; LIFECYCLE_STATUS | PASS lokalny |
| 4.5-07 | Model zagrożeń i ryzyka | THREAT_MODEL.pl.md, RISK_REGISTER.pl.md; jawne otwarte podatności, izolacja, granice RAG i artefaktów | PASS dokumentacji; ryzyka otwarte |

# Ocena 5,0 — 7 wymagań

| ID | Wymaganie | Implementacja i dowód | Stan |
| --- | --- | --- | --- |
| 5.0-01 | Wiarygodny champion/challenger | Stałe porównanie na nowych danych i anchor, baseline, AP/recall, 200 par shadow; tie/brak danych/regresja kontrolowane testami | PASS lokalny |
| 5.0-02 | Kontrolowany retraining | Event nowych danych oraz potwierdzony dryf → bridge; labels_available_at, role i rozłączne ID, persistent controller, deduplikacja | PASS lokalny |
| 5.0-03 | Automatyczne blokujące bramki | Receipt aktualnego kodu/runtime/testów; brak etykiet/hash/metryki/regresja → BLOCKED/REJECT. Progi pozostają niezmienione | PASS lokalny |
| 5.0-04 | Lineage od wydania do kodu/danych/run | LINEAGE.md, /model-info, retained_lineage, parent receipt CT, konfiguracje/lock i hashe obrazu; snapshot reprodukowalnego treningu | PASS lokalny / zdalne wydanie otwarte |
| 5.0-05 | SLI/SLO i runbook | ≥99%, p95≤0,5 s, minimum1800s/1500żądań; RUNBOOK. Nowy pomiar obrazu461886…: 1800s, 1800/1800 sukcesów, p95 klienta47ms, serwera22,96ms; reports/slo_20261215.json | PASS lokalny, syntetyczny profil |
| 5.0-06 | Wykrycie, diagnoza i odzyskanie po awarii | Testy controllera, rollback CT, rzeczywiste awarie slotów; awaria Qdrant: RAG503 / ML200, odtworzony identyczny indeks, ponownie RAG200 / ML200; AUDYT/rag-recovery-final/report.json | PASS lokalny ML i RAG |
| 5.0-07 | Uzasadnione rozszerzenie | Analiza podgrup z support i ograniczeniami; weryfikowane SBOM/provenance, brak deklaracji podpisu; dodatkowo RAG z oceną i tracingiem | PASS lokalny rozszerzenia; RAG ma osobną akceptację |

# Dodatkowe punkty PDF i obowiązkowa dokumentacja

| Punkt | Dowód / decyzja | Stan |
| --- | --- | --- |
| Jednorazowy final_test (s.6,14) | Zgoda użytkownika, freeze i 4 118 rekordów; AP0,108787363 vs Dummy0,068237008, raport-only, trwała pieczęć zużycia | PASS lokalny |
| Dokładne ścieżki HTTP (s.16) | Dodano aliasy i model-info, spójne metryki i błędy; kontrakt testowany | PASS lokalny |
| Dryf jako wyzwalacz CT (s.25,28) | Dwa świeże oznaczone okna, minimum etykiet, oddzielny event danych; demonstracja i testy | PASS lokalny |
| Microsoft RAG | Agent Framework + Ollama/Qdrant, allowlist publicznych źródeł, wersje, brak narzędzi zmieniających ML, cytaty i tracing | Implementacja/testy PASS; akceptacja semantyczna BRAK |
| RAG: recall/odmowy/cytowania/latency | AUDYT/rag-final-evaluation: recall95,83%, pokrycie100%, terminy91,67% (literalnie87,5%), krytyczne odmowy PASS, cytowania100%, tracing PASS, p95=22,470s, zero błędów; reports/rag_20261215.json | PASS automatyczny, recenzja człowieka PENDING |
| Niezależny przegląd odpowiedzi RAG | scripts.review_rag wiąże pełny manifest; szablon PENDING, żadnych wymyślonych ocen człowieka | BRAK |
| Niezależna osoba odtwarza świeży klon | Użytkownik potwierdził brak; INDEPENDENT_REVIEW | BRAK zgodnie z decyzją użytkownika |
| PR czerwony/zielony, branch protection, ten sam opublikowany digest na staging | Mechanizmy CI są; brak nowych zdalnych dowodów i publikacji | BRAK; bezpieczeństwo blokuje wydanie |
| DVC remote (s.13,25) | Przyjęto dopuszczony na s.27 publiczny UCI+SHA; DVC lokalny, bez płatnej infrastruktury i prywatnego uploadu danych | Jawna adaptacja |
| Pandera / Evidently | Rola walidacji realizowana przez schema.py; detekcja przez stałe PSI/TV z testami. Nie deklarujemy użycia bibliotek, których nie ma | Jawna adaptacja |
| Układ plików PDF | configs zamiast config, jeden workflow z jobami, testy bez sztucznego dzielenia katalogów — zachowane role i dowody | Jawna adaptacja |
| Sekcje0–14 i nota AI | PROJECT_REPORT.pl.md, niniejsza mapa i FINAL_MODEL_CARD; źródła/licencje w kartach i THIRD_PARTY_NOTICES | Uzupełnione; autor odpowiada za obronę |

# Co rzeczywiście blokuje zamknięcie

Nie można obecnie zadeklarować spełnienia całego poziomu5,0: pozostają podatności
bez wskazanych poprawek, nowy zielony workflow/dostarczenie oraz niezależne
odtworzenie i semantyczna recenzja RAG. Końcowe wyniki pomiarów lokalnych opisuje
[raport audytu](../reports/compliance_audit_20261215.pl.md).
Sama zielona funkcjonalność nie uchyla czerwonego security ani braków dowodowych.
