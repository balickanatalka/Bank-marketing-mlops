---
brief: Konkretne warunki zamknięcia projektu po zakończonych poprawkach lokalnych.
tags: [zaliczenie, dowody, akceptacja]
---

# Co pozostało do pełnego zamknięcia

## Aktualizacja statusu — 2026-12-17

Poniższe zestawienie opisuje ostatnie zachowane dowody, nie nowe wykonanie
testów aplikacji ani skanów podatności. Wyniki dotyczą konkretnych obrazów/profili i dat. Nie wolno
przenosić PASS pojedynczej poprawki na całą bramkę bezpieczeństwa.

| Obszar | Data dowodu | Ostatni wynik i ograniczenie |
| --- | --- | --- |
| ML API — izolowany obraz po poprawce login.defs/passwd | 2026-12-16 | Trivy 47 → 45 HIGH, 0 CRITICAL; 14 → 13 CVE. CVE-2026-150246 usunięta; 58 kontroli API, parytet predykcji i SBOM PASS. Bezpieczeństwo nadal FAIL; działającego demo nie podmieniono |
| Aktywny Qdrant 1.20.0 — obraz, bez aktualizacji bazy | 2026-12-17 | 93 HIGH, 0 CRITICAL, 51 CVE; FAIL. Oryginalne kontenery i dane pozostały nienaruszone |
| Qdrant 1.20.4 — wyłącznie izolowany kandydat | 2026-12-17 | 78 HIGH, 0 CRITICAL, 41 CVE; FAIL. 24/24 kolekcje, 1687/1687 punktów i 168/168 zapytań/filtrów PASS; brak zgody na przełączenie aktywnego RAG |
| Prometheus 3.13.6 | 2026-12-16 | 16 HIGH, 0 CRITICAL, 6 CVE w binariach Prometheus/promtool; FAIL. Nie aktualizowano usługi ani TSDB |
| Pełny profil developerski | 2026-12-16 | 6 wpisów pip-audit: diskcache 5.6.3 i orjson 3.13.0; FAIL. Są zależnościami dev/DVC; nie ma ich w zweryfikowanym obrazie ML API. Oddzielne zapisane audyty profili runtime i RAG nie miały zgłoszeń |

Porównania ML API 47 → 45 oraz Qdrant 93 → 78 wykonano każde na identycznej
bazie przed i po swojej zmianie. Starszego wyniku 43 HIGH z 2026-12-15 nie
porównujemy przyczynowo z późniejszymi skanami na innej bazie i innych digestach.
Wyników różnych komponentów nie sumujemy jako liczby unikalnych CVE projektu.

W Qdrant 1.20.4 baza wskazuje poprawki dla 30 zgłoszeń, a dla 48 ich nie wskazuje.
Analiza z 2026-12-17 rozróżnia 7 małych kandydatów w tej samej gałęzi wersji
i 23 wymagające szerszej decyzji dotyczącej UI/grafu zależności. Nie zastosowano
tych poprawek. Nie potwierdzono oficjalnego obrazu zamykającego wszystkie bramki.
Dostępny numer diskcache 5.6.4 nie jest potwierdzoną naprawą podatnego kodu;
nie stosujemy aktualizacji pozornych ani wyciszeń zgłoszeń.

**RAG: ostatnia ograniczona weryfikacja HTTP z 2026-12-16 dała 75% kompletności
przy progu 90% — FAIL**: kompletne 3/4 odpowiedzi na pytania pozytywne,
12/16 wymaganych faktów w odpowiedziach. 155 testów, 6/6 kontroli
HTTP, 7/7 cytowań i 2/2 wymaganych odmów przeszło, lecz nie zamyka to jakości.
Mała próba nie dowodzi pełnej akceptacji RAG ani SLO. Historyczny holdout
pozostaje przy FAIL 83,33%; nie ponawiano go, final_test ani pełnego DEV20.
Niezależna recenzja semantyczna i reprodukcja przez człowieka pozostają PENDING.

Źródła lokalne (ignorowane, bez publikacji surowych danych i raportów):

- ML API: `artifacts/shadow-image-verification-20261216-a72d9c31/completion.json`
  i `scan-comparison.json` w tym samym katalogu.
- Qdrant: `artifacts/qdrant1204-test-20261217-17c8d6a2/completion.json`
  i `security-comparison.json` w tym samym katalogu.
- Prometheus/dev: `artifacts/security-remediation-plan-20261216-6f2ac894/prometheus-scan-summary.json`
  i `dev-dependency-profiles.json` w tym samym katalogu.
- Analiza remediacji: `artifacts/security-decision-20261217-5e1b09ac/analysis-checks.json`
  oraz `prometheus-analysis.json` w tym samym katalogu; to analiza, nie nowy skan.
- RAG: `artifacts/rag-final-local-check-20261216-56732f7d/verification-summary.json`
  i `final-status.json` w tym samym katalogu.

Publikacja kodu na GitHubie nie oznacza dopuszczenia obrazu. Zwykły `git push`
uruchamia CI; publikacja Docker wymaga ręcznego `workflow_dispatch`,
`publish=true`, gałęzi `main` i sukcesu wszystkich siedmiu bramek. Dopiero
job `publish` wysyła obraz i wykonuje demo z tym samym digestem. Otwarte
podatności nadal blokują wydanie; opis mechanizmu nie jest zgodą na jego użycie.

## Historyczny wykaz warunków — audyt 2026-12-15

Zakończono opisane w tym audycie lokalne poprawki i pomiary, lecz nie pełną
akceptację projektu. Poniższe kryteria i wyniki zachowują kontekst tamtego
przebiegu. Dalsze aktualizacje wymagają potwierdzonej poprawki, osobnej zgody
i nowych dowodów; aktualny stan podano powyżej.

| Kolejność | Działanie | Dowód akceptacji |
| --- | --- | --- |
| 1 | Po opublikowaniu napraw zaktualizować zgodnie z kontraktem diskcache/orjson i pakiety bazy Debian. Zbudować nowy obraz z przypiętymi wersjami | Pełny pip-audit oraz wszystkie profile CI i Trivy HIGH/CRITICAL z kodem 0; nowy SBOM i atestacje związane z tym samym digestem |
| 2 | Po naprawie security i zatwierdzeniu zmian przez autora uruchomić aktualny workflow na GitHubie; udokumentować czerwony/zielony PR oraz ochronę gałęzi | Link do commita/PR/run; wymagane joby bez failure/SKIP; konfiguracja branch protection. Aktualne lokalne zmiany nie zostały opublikowane |
| 3 | Dostarczyć dopuszczony obraz automatycznie do demo/staging | Raport ci_staging PASS z tym samym zweryfikowanym opublikowanym digestem, prawdziwym HTTP i pełnym lineage. Nie przebudowywać innego obrazu pod tym samym tagiem |
| 4 | Niezależna osoba odtwarza zatwierdzony commit ze świeżego klonu | Imienny raport według INDEPENDENT_REVIEW, komendy i kody zakończenia, rzeczywista bramka UCI, predykcja i test awarii. Użytkownik potwierdził, że tego dowodu jeszcze nie ma |
| 5 | Niezależny człowiek ocenia wszystkie odpowiedzi końcowego RAG | Wypełniony formularz z oceną każdej odpowiedzi i odmowy; scripts.review_rag validate PASS; groundedness i adekwatność≥90%. Formularz pozostaje PENDING |

Historyczny skan opisany w audycie z 2026-12-15 wykazał 6 wpisów pip-audit
w 2 pakietach i 43 zgłoszenia HIGH obrazu,
bez wskazanych wersji naprawczych. Nie usunięto wymaganych komponentów ani nie
wyłączono bramek. Nowy obraz wymaga nowych pomiarów i dowodów swojej tożsamości;
wyniki poprzedniego digesta nie są automatycznie przenoszone.

# Formularz RAG do rzeczywistego przeglądu

Poniższy formularz dotyczy historycznego przebiegu audytu z 2026-12-15.
Nie jest recenzją obecnego wariantu. Nowa niezależna ocena wymaga zamrożenia
wariantu i osobnej zgody według [planu oceny](0104-rag-final-evaluation-plan.pl.md).

Katalog przebiegu:
`artifacts/compliance-audit-20261214-0780fd43125c45759c3a6c6e21fb90df/rag-final-evaluation/`.
Formularz w tym samym katalogu audytu: `rag-final-review-pending.json`.
Recenzent tworzy własny nowy plik z rzeczywistymi ocenami i tożsamością;
nie zmienia manifestu ani hashów ocenianych odpowiedzi.

```powershell
$audit = 'artifacts/compliance-audit-20261214-0780fd43125c45759c3a6c6e21fb90df'
uv run --locked --extra rag python -m scripts.review_rag validate `
  --evaluation "$audit/rag-final-evaluation" `
  --review $rzeczywistaRecenzja --output "$audit/rag-human-review-result.json"
```

AI nie może wystawić niezależnej akceptacji za człowieka. Dotychczasowy final_test
pozostaje zużyty. Nie uruchamiać go ponownie podczas przygotowania obrony.
[Macierz dowodów](COMPLIANCE_MATRIX.pl.md) i [raport audytu](../reports/compliance_audit_20261215.pl.md)
podają zakończone kontrole i zachowane ograniczenia wyników.
