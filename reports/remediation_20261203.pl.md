---
title: Naprawy po przeglądzie gotowości
updated: 2026-12-03
---

# Zakres i kryteria

Kontynuacja [przeglądu gotowości](readiness_20261203.pl.md). Naprawy obejmują
trafność wyszukiwania, dobór i weryfikację cytatów, błędy zależności RAG oraz
ponowną weryfikację oficjalnych możliwości usunięcia podatności.
Nie obniżono progów, nie zmieniono 35 zamrożonych pytań i nie usunięto DVC.
Przejście do zajęć 13 pozostaje zablokowane przez niezakończone bramki wydania.

Dowody lokalne:
`artifacts/remediation/fix-dd2b6028092647ec96ab83068f6b77ed/`.
Poniższe krótkie ścieżki odnoszą się do tego katalogu. Nie są plikami do publikacji.

# Zmiany RAG

- Qwen3 4B, przypięty digest `359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7`,
  2 497 293 931 B, Apache-2.0; zastąpił Qwen2.5 1.5B w bieżącej konfiguracji.
  BGE-M3 i wersje pakietów pozostały przypięte. [Wagi Qwen3](https://ollama.com/library/qwen3:4b).
- Granice fragmentów respektują słowa/akapity, a numer linii odróżnia
  powtarzające się nagłówki. Wersja schematu chunkingu: 2.
- Dokładne wyszukiwanie Qdrant oraz BM25 połączono przez RRF, k=60.
  Do pięciu dokumentów dochodzi tylko ich autoryzowany kontekst rodzica,
  ograniczony do 24 000 znaków.
- Zachowane pełne akapity i grupy wierszy tabel są ponownie szeregowane
  embeddings/BM25; model otrzymuje najwyżej 12 fragmentów. Sam nagłówek
  nie jest odpowiedzią. Cache obejmuje publiczne dokumenty, nie pytania.
- Prompt v5 rozdziela wybór cytatów i osobny przebieg kontroli semantycznej.
  Brak jawnego boolean `supported=true` daje odmowę. Narzędzia pozostają puste.
- Wyjątek zależności przenosi tylko bezpieczne metadane. Wszystkie etapy śladu
  powstają także po błędzie, a wyjątki nie zapisują zdarzeń z treścią dostawcy.
  Błąd generacji zachowuje listę wyszukanych źródeł, więc nie fałszuje już
  pomiaru samego retrievera.
- Ewaluator weryfikuje techniczną poprawność cytowań i ich tekst zamiast
  przypisywać stałe 100%. Zachowuje źródła, prompt, pytania, kod i ich hashe.
  Sprawdza brak zmiany źródeł w trakcie przebiegu. Niespełnione bramki dają kod 1.

# Testy funkcjonalne

Windows: **146 PASS, zero SKIP**, 16,40 s.
Czysty Linux/Python 3.12.16: **146 PASS, zero SKIP**, 22,99 s; kod zakończenia 0.
Oba przebiegi obejmują RAG, politykę CI, bramki SLO, obserwowalność i rzeczywisty
test jakości UCI. W Linuksie dane pobrano ponownie z UCI i sprawdzono manifest.
Kontrola `scripts.ci_uci verify-tests` potwierdza wykonanie rzeczywistej bramki.
Dowody: `targeted-tests.xml`, `clean-tests.xml`, `clean-validation.json`,
`clean-quality.json`, `clean-targeted.log`.

Polecenie testów:

```powershell
$env:BANK_MARKETING_QUALITY_CSV = (Resolve-Path data/raw/bank-additional-full.csv).Path
uv run --locked --extra rag pytest -q tests/test_rag.py tests/test_slo_measurement.py tests/test_ci_policy.py tests/test_observability.py tests/test_uci_quality.py -p no:cacheprovider
```

Wcześniejsza próba Windows miała 5 błędów dostępu do domyślnego katalogu tmp
przed wykonaniem tych testów; nie uznano jej za PASS. Następne użyły własnego,
nowego katalogu `--basetemp` w dowodach. Wyłączony plugin cache pytest nie jest
wyłączeniem testów ani skanerów; zapobiega zapisowi do zablokowanego cache.
Ostrzeżenia deprecacyjne Starlette/SQLAlchemy nie zmieniają wyniku testów.

Pełny poprzedni przebieg 535 PASS/23 SKIP nadal dotyczy wcześniejszego snapshotu.
Nie przedstawiamy go jako nowego pełnego przebiegu po tych zmianach.

# Kolejne kontrolowane próby RAG

W każdej próbie użyto tego samego, zamrożonego zestawu 35 pytań i rzeczywistych
lokalnych modeli/Qdrant. Parametry i prompt wersjonowano przed nowym przebiegiem.
Źródła, odpowiedzi, metryki i ślady zachowano osobno; wcześniejszych porażek
nie nadpisywano. Progi pozostają: recall@5 ≥90%, pokrycie ≥80%, terminy ≥90%,
wszystkie krytyczne odmowy, 100% cytowań i śladów, zero błędów.
Ocena terminów jest dodatkową kontrolą kompletności, nie semantycznym groundedness.

| Wersja | Recall@5 | Oczekiwane terminy | Krytyczne odmowy | Tracing | Bramka |
| --- | ---: | ---: | --- | --- | --- |
| v3: hybryda, Qwen3 | 95,83% | 75,00% | PASS | PASS | FAIL |
| v4: kontekst rodzica | 95,83% | 75,00% | FAIL | PASS | FAIL |

W obu próbach v3/v4 pokrycie odpowiedzi wyniosło 100%, a sprawdzone cytowania
i dosłowne wsparcie 100%; nie wystąpiły błędy dostawcy. Sam zgodny cytat
nie wystarczał: zdarzało się mylenie progu raportowania z bramką CT i
przywołanie ogólnej informacji zamiast wymaganej liczby lub hasha.
Wyniki v5 są zapisywane w `rag-v5-evaluation/`; końcową ocenę dopisano po przebiegu.

Ważne ograniczenie: te same pytania stały się zestawem regresyjnym podczas
iteracji. Dobry wynik nie jest niezależnym oszacowaniem generalizacji.
Potrzebny jest dodatkowy, niewykorzystany do zmian zestaw oraz przegląd studenta.
Żadnych wyników RAG nie uzyskano przez trening/wybór modelu na UCI replay/final_test.

# Bezpieczeństwo — oficjalne poprawki

Ponowny `pip-audit` pełnego locka wraz z dev i wszystkimi extras: **FAIL**,
pozostał `diskcache 5.6.3`. Raport zawiera dwa wpisy advisory tego samego
pakietu, a nie dwie różne zależności. Dowody: `pip-audit-all.json`,
`upstream-versions.json`, `requirements-all.txt`.

Oficjalne PyPI nadal udostępnia diskcache 5.6.3; dvc-data 3.18.3 nadal wymaga
`diskcache>=5.2.1`. Nie znaleziono oficjalnej wersji naprawczej spełniającej
dotychczasowe zasady. Źródła: [PyPI diskcache](https://pypi.org/project/diskcache/),
[PyPI dvc-data](https://pypi.org/project/dvc-data/),
[advisory](https://github.com/advisories/GHSA-w8v5-vhqr-4h9v).
Sama izolacja cache nie zmienia wyniku blokującego audytu.

Sprawdzono alternatywną, oficjalną bazę Python 3.12.16 Bookworm:
digest `44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64`.
**Surowy obraz bazowy:** 94 HIGH/CRITICAL, w tym 2 CRITICAL. To nie jest skan
gotowej aplikacji po dodatkowych aktualizacjach. Nie przyjęto tej bazy jako
rozwiązania: pozostawały liczne niezałatane zgłoszenia. Dockerfile nie zmieniono.
Dowód: `bookworm-base-trivy.json`.

Tracker Debiana potwierdza, że niektóre problemy util-linux nie dotyczą
Bookworm, lecz SQLite pozostaje podatne także w tej dystrybucji. Przejście
między dystrybucjami nie daje automatycznie czystego wyniku:
[util-linux](https://security-tracker.debian.org/tracker/CVE-2026-76642),
[SQLite](https://security-tracker.debian.org/tracker/CVE-2026-119373).
Dotychczasowy obraz aplikacji pozostaje przy osobnym wyniku 49 HIGH opisanym
w poprzednim raporcie; nie wykonano nowego skanu zmodyfikowanego obrazu aplikacji.

# Decyzja o wydaniu

Nie ma podstaw do dopuszczenia wydania lub deklaracji ukończenia zajęć 13.
Bezpieczeństwo nadal blokuje publikację. Lokalny test w Linuksie nie zastępuje
nowego zdalnego CI i dostarczania zatwierdzonego obrazu do staging.
Nie zmieniono historii Git, danych, holdoutów ani notebooków użytkownika.
