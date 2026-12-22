---
brief: Stan akceptacji demonstratora, wyniki CI i ograniczenia dowodów lokalnych.
tags: [zaliczenie, dowody, akceptacja]
---

# Warunki akceptacji projektu

Stan na **22 grudnia 2026 r.** Funkcje demonstratora mają dowody lokalne.
**Wydanie jest zablokowane.** Poniżej rozdzielono kryteria projektu,
warunki publikacji obrazu i niezależną kwalifikację. Daty odnoszą się do
zachowanych przebiegów. Nie wykonano kolejnego pomiaru przy redakcji dokumentacji.

[Mapa wymagań](COMPLIANCE_MATRIX.pl.md) · [Raport techniczny](PROJECT_REPORT.pl.md) ·
[Audyt z 15 grudnia](../reports/compliance_audit_20261215.pl.md)

## GitHub Actions i bezpieczeństwo

[Przebieg 50948100430](https://github.com/balickanatalka/Bank-marketing-mlops/actions/runs/50948100430)
dla `a199f027` z 22 grudnia, zdarzenie `push`, wynik całego workflow **FAIL**.

| Zadanie | Wynik | Zakres |
| --- | --- | --- |
| `functional_checks` | PASS | Polityka CI, Ruff, walidacja UCI, pytest z dodatkiem RAG, wymuszony wynik JUnit i trening kontrolny |
| `functional_image` | PASS | Budowa i kontrola funkcjonalna obrazu |
| `lifecycle_checks` | PASS | Kontrolowany cykl życia na danych syntetycznych |
| `security_history` | PASS | Gitleaks w historii objętej skanem |
| `security_dev` | **FAIL** | pip-audit dla wszystkich grup i dodatków |
| `security_runtime` | **FAIL** | pip-audit dla zależności wykonawczych |
| `security_image` | **FAIL** | Trivy dla obrazu |
| `publish` | SKIPPED | Nie opublikowano obrazu ani nie wykonano stagingu z GHCR |

[Workflow](../.github/workflows/ci.yml) wymaga do publikacji ręcznego
`workflow_dispatch` z `publish=true` na `main` i sukcesu **wszystkich siedmiu**
zadań poprzedzających. Zwykły push nie włącza publikacji. Trzy czerwone
bramki blokują wydanie także przy ręcznym wywołaniu.

[Kontrola obrazu](../.github/actions/check-image/action.yml) wiąże SBOM
i dane o pochodzeniu z digestem. Dopuszczenie wymaga zamknięcia usterek
bez wyciszania skanerów i potwierdzenia wyników dla konkretnego artefaktu.
Dopiero udany [staging](../scripts/ci_staging.py) z tym samym digestem,
odpowiedzią HTTP i zapisem lineage potwierdzi dostawę z rejestru.
Nie potwierdzono również ochrony gałęzi ani demonstracji zmiany wyniku PR.

### Osobne skany lokalne z 16–17 grudnia

Poniższe liczby dotyczą wcześniejszych obrazów, profili i baz podatności.
Nie opisują liczby zgłoszeń w zadaniach z 22 grudnia. W szczególności dawny
czysty wynik lokalnego profilu runtime nie zamyka `security_runtime`.

| Obszar | Data dowodu | Ostatni wynik i ograniczenie |
| --- | --- | --- |
| ML API — izolowany obraz po poprawce login.defs/passwd | 2026-12-16 | Trivy 47 → 45 HIGH, 0 CRITICAL. 14 → 13 CVE. CVE-2026-150246 usunięta. 58 kontroli API, parytet predykcji i SBOM PASS. Bezpieczeństwo nadal FAIL. Działającego demo nie podmieniono |
| Aktywny Qdrant 1.20.0 — obraz, bez aktualizacji bazy | 2026-12-17 | 93 HIGH, 0 CRITICAL, 51 CVE. FAIL. Oryginalne kontenery i dane pozostały nienaruszone |
| Qdrant 1.20.4 — wyłącznie izolowany kandydat | 2026-12-17 | 78 HIGH, 0 CRITICAL, 41 CVE. FAIL. 24/24 kolekcje, 1687/1687 punktów i 168/168 zapytań/filtrów PASS. Brak zgody na przełączenie aktywnego RAG |
| Prometheus 3.13.6 | 2026-12-16 | 16 HIGH, 0 CRITICAL, 6 CVE w binariach Prometheus/promtool. FAIL. Nie aktualizowano usługi ani TSDB |
| Pełny profil developerski | 2026-12-16 | 6 wpisów pip-audit dla diskcache 5.6.3 i orjson 3.13.0. FAIL. Są zależnościami dev/DVC. Nie ma ich w zweryfikowanym obrazie ML API. Oddzielne zapisane audyty profili runtime i RAG nie miały zgłoszeń |

Porównania ML API 47 → 45 oraz Qdrant 93 → 78 wykonano każde na identycznej
bazie przed i po swojej zmianie. Starszego wyniku 43 HIGH z 2026-12-15 nie
porównujemy przyczynowo z późniejszymi skanami na innej bazie i innych digestach.
Wyników różnych komponentów nie sumujemy jako liczby unikalnych CVE projektu.

## Odtworzenie i dostarczenie do demo

- **PASS techniczny na tym samym komputerze.** W dniach 18–20 grudnia na
  świeżym klonie `3566584` sprawdzono zależności, dane, rzeczywistą bramkę UCI,
  potok DVC i dwie serie MLflow. [Raport](PROJECT_REPORT.pl.md#5-testy)
  wskazuje pominięcia. [Niezależna reprodukcja](INDEPENDENT_REVIEW.md)
  przez inną osobę pozostaje **PENDING**.
- **PASS lokalnego wdrożenia.** Operator inicjuje [skrypt demo](../scripts/demo_lesson10.py).
  Automatyzacja weryfikuje przygotowany obraz i pakiety, uruchamia sloty
  w Compose i sprawdza HTTP. Jeśli wymagane jest automatyczne dostarczenie
  od zdarzenia w CI do stagingu, ten zakres pozostaje **BLOCKED**.
- **Rollback funkcjonalny PASS, procedura FAIL.** Po kwalifikacji 200/200 par
  i promocji GREEN trzy kolejne odpowiedzi 503 uruchomiły powrót do BLUE v1
  w **2,609 s**. Wykonano siedem bezpośrednich predykcji zamiast sześciu.
  Dodatkowe sprawdzenie BLUE naruszyło plan. Zapisany wynik pozostaje FAIL
  w zakresie procedury. [Przebieg i granice dowodu](PROJECT_REPORT.pl.md#8-wdrożenie-i-wycofanie).
- **SLO aktualnego wydania BLOCKED.** Niestabilność zegara i przestoje VM
  uniemożliwiły wiarygodną próbę. Brak pomiaru dla bieżącej pary obraz–model.
  [Dwa historyczne PASS](PROJECT_REPORT.pl.md#9-monitoring) pozostają przypisane
  do swoich artefaktów. Progi to ≥1800 s, ≥1500 predykcji, dostępność ≥99%
  i p95 <500 ms osobno u klienta i w Prometheusie.

## Jakość RAG

| Próba | Wynik | Granica wniosku |
| --- | --- | --- |
| [Audyt 35 pytań z 15 grudnia](../reports/rag_20261215.json) | Recall@5 95,83%, pokrycie 100%, cytowania techniczne 100%, p95 22,470 s | Automatyczne kryteria spełnione. Stan raportu `REQUIRES_REVIEW`. |
| [Historyczny holdout](0102-local-quality.pl.md) | **FAIL**, 83,33% przy progu 90% | Dwa pytania były już obecne w publicznej historii. Ich usunięcie z bieżącego tekstu nie przywraca pełnej niezależności ewaluacji. |
| Ograniczony test HTTP z 16 grudnia | **FAIL**, 3/4 kompletnych odpowiedzi (75%), 12/16 faktów | 7/7 cytowań i 2/2 wymaganych odmów nie kompensują braku faktów. |
| DEV20 z 22 grudnia, [balanced_v1 / rag_v32](../configs/rag_context_candidate.yaml) | **PASS rozwojowy**, 13/14 = **92,86%**, p95 **3,282 s** | 20/20 obsłużonych, 6/6 wymaganych odmów. Użyto zapisanych wyników wyszukiwania. |

Historyczne porównanie AB/BA również zachowuje **FAIL**. Wykonano 45 z 80 prób,
a pozostałe 35 pominięto.

W DEV20 system udzielił 13 odpowiedzi i 7 razy odmówił, w tym raz dla
przypadku wymagającego odpowiedzi. Mianownikiem kompletności jest 14.
Wynik nie określa opóźnienia całej ścieżki HTTP ani jakości domyślnego `rag_v25`.
Nie zastępuje wcześniejszych prób na innych zestawach.

**Niezależna kwalifikacja pozostaje otwarta.** Pakiet DEV20 przygotowano
do recenzji. Człowiek musi ocenić adekwatność, oparcie odpowiedzi w źródłach,
cytaty i odmowy. [Polityka](../configs/rag_context_candidate.yaml) wymaga
co najmniej 90% odpowiedzi popartych źródłami, co najmniej 90% trafnych
odpowiedzi i poprawności wszystkich odmów. Sam formularz oraz [walidator](../scripts/review_rag.py)
nie stanowią akceptacji. [Plan końcowej oceny](0104-rag-final-evaluation-plan.pl.md)
przewiduje zamrożenie wariantu i oddzielny, nieujawniony zestaw po uzyskaniu zgody.
Historycznego holdoutu nie wolno traktować jako nowej ślepej próby.

## Granice oceny projektu

Przy ocenie rozszerzenia można wskazać [analizę podgrup](../reports/lesson12_lifecycle.pl.md)
z liczebnościami i przedziałami niepewności. Akceptacja asystenta RAG pozostaje
odrębnym kryterium projektu. Osobisty przegląd i obrona należą do autora.
Jednorazowy [wynik klasyfikatora](FINAL_MODEL_CARD.pl.md) pozostaje zamknięty.
Niski recall przy progu 0,5 ogranicza użycie modelu do demonstracji rankingu.
