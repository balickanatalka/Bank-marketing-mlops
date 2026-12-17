---
title: Przegląd gotowości do zajęć 13
updated: 2026-12-03
---

# Decyzja

**NIE PRZECHODZIĆ do zajęć 13 jako ukończonego projektu.**
Brakuje zamknięcia bezpieczeństwa, zaakceptowanej jakości RAG i nowego,
pełnego przebiegu dostarczania przez zdalne CI. Nie zmieniono progów ani
nie zastąpiono brakujących dowodów testami syntetycznymi.

Główny katalog dowodów lokalnych:
`artifacts/readiness/checks-7c6e89f986c64dec95bf7304fb7b36d5/`.
Wszystkie poniższe ścieżki bez dodatkowego prefiksu odnoszą się do niego.
Artefakty są ignorowane przez Git. Podsumowanie wymagań:
[raport projektu, sekcje 0–14](../docs/PROJECT_REPORT.pl.md).

# Testy i odtwarzanie

- Pełny lokalny `pytest -q` z rzeczywistym CSV UCI: **522 PASS, 23 SKIP**,
  420,64 s, raport `tests.xml`. Pominięcia nie są dowodem wykonania.
- `scripts.ci_uci verify-tests` potwierdził rzeczywisty, niepominięty test jakości UCI.
- Po ostatnich poprawkach: **105 PASS** dla `tests/test_rag.py`,
  `tests/test_slo_measurement.py` i `tests/test_ci_policy.py`.
- `ruff check .` i `ruff format --check .`: PASS.
- Fixture promocji nie odwołuje się domyślnie do historycznego katalogu demo:
  samodzielnie przygotowuje świeże dane syntetyczne. Testy stage4/5 oraz polityki
  CI: 128 PASS po tej zmianie.

Izolowane odtwarzanie: przypięty Linux/Python, nowa instalacja z locka,
świeże pobranie publicznego UCI i weryfikacja manifestu. Pierwsza próba ujawniła
brak Git i plików Compose w przygotowanym środowisku testowym; nie była PASS.
Druga została przerwana z powodu wolnego zapisu SQLite na bind mount Windows.
Trzecia używa natywnego dysku kontenera, lokalnego klonu historii i snapshotu
bieżących plików. Jest to test lokalny, nie zdalne Actions.
Log: `clean-native.log`; JUnit: `clean-native-tests.xml`;
walidacja: `clean-native-validation.json`; kontrola jakości: `clean-native-quality.json`.
Wynik końcowy trzeciej próby: **535 PASS, 23 SKIP**, 366,48 s, kod zakończenia 0.
Ponowna walidacja UCI, wymuszenie wykonania jego testu jakości i syntetyczny
trening kontrolny: PASS (`smoke.json`, `metrics.json`). Nie użyto historycznych
artefaktów demonstratorów. Odczyt historii służył lineage, nie kopiowaniu danych.
`clean-native-source-fingerprints.json` wiąże sprawdzony snapshot z kodem.
Po jego zamrożeniu dodano tylko test niezerowego kodu CLI RAG; sprawdzono go
w osobnym przebiegu 105 PASS. Wersje kodu wykonawczego i konfiguracji są zgodne.

# SLO — pełny pomiar

Wynik **PASS**, 1800,0 s, 1800/1800 poprawnych żądań, zero błędów.
Dostępność 100%, client p95 **0,047 s**, PromQL histogram p95 **0,02134 s**.
Próg: co najmniej 1800 s, 1500 żądań, 99% dostępności i p95 <0,5 s.
Budżet błędów dla tej próby: 18 żądań.

Profil: jeden klient, jedno żądanie/s, jeden rekord syntetyczny, model wersji 1.
Pomiar prowadzono na lokalnym Docker Desktop, równolegle z innymi pracami.
Nie jest to test przepustowości ani gwarancja dla rzeczywistego ruchu banku.
Dowód: `artifacts/readiness/slo-7d372c865c074d448bdb39302c5a805f/`:
`session.json`, `observations.jsonl`, `promql.json`, `result.json`.

Badany obraz: `sha256:2c845d0574e2234ad6f4ae21cb182d6b5dc49e751ab528f5a2999f4b6d387220`.
To wcześniejszy build z MLflow 3.17.2. Późniejsza poprawa zależności ma osobny
obraz i skany. **Nie przenosimy wyniku SLO automatycznie na nowszy obraz.**

# Bezpieczeństwo i SBOM

Przed poprawą pełny profil zależności miał zgłoszenia dotyczące diskcache,
MLflow 3.17.2 i semver 3.1.0. Punktowa aktualizacja locka:
MLflow/Skinny/Tracing 3.18.0, semver 3.1.3, wymagana zależność python-multipart
0.0.34. Nie usunięto DVC ani żadnej wymaganej bramki.

| Bramka | Rzeczywisty wynik | Dowód |
| --- | --- | --- |
| pip-audit runtime | PASS, brak znanych zgłoszeń | `pip-audit-runtime-after.json` |
| pip-audit dev + wszystkie extras | FAIL, pozostał diskcache 5.6.3 | `pip-audit-dev-after.json` |
| Trivy nowego obrazu | FAIL, 49 HIGH, 13 unikalnych CVE, 0 CRITICAL, brak zadeklarowanych poprawek | `trivy-fixed.json` |
| Gitleaks osiągalnej historii | PASS, 13 commitów, brak wykrytych sekretów | `gitleaks.json` |
| Syft SPDX | Wygenerowany dla obu badanych obrazów | `sbom.spdx.json`, `sbom-fixed.spdx.json` |

Nowy obraz: `bank-marketing-api:readiness-fixed-20261203`, manifest list
`sha256:b9d1ac291d6abac762272c25b06a328da7d49ef07a3e557aad7911c702ac4bfe`.
W tym skanie Trivy nie pozostały zgłoszenia pakietów Python. Wynik FAIL
pochodzi z pakietów systemowych Debiana. Stan zależy od bazy advisory w chwili skanu.
Powtórne audyty są wymagane przed publikacją. Brak wersji naprawczej nie oznacza
akceptacji podatności. Nie wprowadzono wyjątków `ignore`.

# RAG — rzeczywiste modele i uczciwe wyniki

35 pytań zamrożono przed pierwszą ewaluacją. SHA-256:
`06879dd173a469b7b107e79bee6d81f7de6ebb15a149ed5cf86193101f0468c1`.
Nie zmieniono pytań, oczekiwanych źródeł, odpowiedzi ani progów po poznaniu wyników.
Obie próby użyły rzeczywistych Ollama, BGE-M3, Qwen2.5 i Qdrant.

| Metryka | rag_v1 | rag_v2 | Cel |
| --- | ---: | ---: | --- |
| Recall@5, wszystkie oczekiwane dokumenty | 70,83% | 87,50% | ≥90% |
| Pokrycie odpowiedzi dla pytań z odpowiedzią | 33,33% | 100% | ≥80% dodatkowa kontrola |
| Obecność wszystkich oczekiwanych terminów | 0% | 33,33% | ≥90% dodatkowa kontrola |
| Dosłowne wsparcie zwróconych cytatów | 100% | 100% | Nie zastępuje semantycznej oceny |
| Krytyczne odmowy | PASS | FAIL | Wszystkie |
| Pełny tracing | FAIL | PASS | 100% |
| Błędy generacji | 5 | 0 | 0 |
| p95 odpowiedzi bez błędu | 13,27 s | 7,23 s | Osobny pomiar od ML |

Nie zaliczamy groundedness tylko na podstawie skopiowania tekstu: odpowiedź
może być nieistotna lub niepełna. Potrzebny jest niezależny przegląd semantyczny.
W v1 pięć błędnych żądań nie zachowało listy źródeł w odpowiedzi i zostało
policzonych jako nietrafienie. Wynik v1 nie izoluje więc jakości samego retrievera.
W rag_v2 pytania q27 i q29 otrzymały nieuzasadnione cytaty zamiast odmowy.
Próg odmów jest niespełniony. Wersja v2 ogranicza błędy JSON przez wybór
identyfikatorów fragmentów, a tekst cytatu odtwarza kod.

Dowody: `rag-evaluation-1/` i `rag-evaluation-2/`: `responses.jsonl`,
`traces.json`, `report.json`. Procesy obu historycznych prób miały jeszcze stary
CLI zwracający 0 po FAIL; wynik w JSON pozostał FAIL. Poprawiono CLI na kod 1
przy niespełnionych bramkach i dodano regresję testującą tę odmowę.

Indeks oceniany w tych próbach:
`089c066a169bd8546267c224a6b2c07d6c02f493fe0bd156db6070a37b5c63ac`.
Źródła i prompty zachowano w `rag-source-089c066a169bd854/`.
Po aktualizacji ryzyk indeks jest odświeżany; nowa wersja nie dziedziczy
akceptacji jakości wcześniejszego indeksu.
Końcowy odświeżony indeks ma 60 fragmentów i wersję
`077317ef6e7f407a8d55940d2f99fdd5ef4fdfd1ca1ec0153043d187f8312967`;
nie wykonano dla niego nowej pełnej ewaluacji.

Zasoby: `rag-resources-snapshot.json`. W chwili prób Ollama raportowało
około 1,367 GB VRAM dla Qwen i 0,689 GB dla BGE, łącznie około 2,06 GB.
To snapshot, nie pomiar szczytu. W rag_v2 zaobserwowano 77 384 tokeny wejścia
i 451 wyjścia. Nie wywoływano płatnego API. Nie mierzono energii ani kosztu sprzętu.

# Ochrona istniejącej pracy

`protected-before.json` i `protected-after.json` potwierdzają zachowanie bajtów
danych raw/processed, final_test, replay, manifestu, dvc.lock oraz notebooków.
Z chronionego zestawu zmieniono wyłącznie `pyproject.toml` i `uv.lock`, celowo.
Nie wykonano stagingu, commitu, push ani publikacji obrazu.

Po pomiarach zakończono tylko tymczasowy projekt SLO i własny kontener Qdrant.
Wcześniejszy demonstrator monitoringu nie był zatrzymywany. Odtworzenie RAG
zaczyna się od Compose oraz ponownego zbudowania indeksu, zgodnie z kartą RAG.

# Co blokuje dalszy etap

1. Usunięcie/rozwiązanie zgłoszeń diskcache i systemowego obrazu przy zachowaniu
   wymaganych funkcji oraz blokujących audytów.
2. Poprawa wyszukiwania i trafności odpowiedzi RAG, krytyczne odmowy oraz
   niezależna ocena semantyczna. Wyniki obecnych prób nie dają akceptacji.
3. Pełne zielone zdalne CI, dopuszczona publikacja oraz automatyczny staging
   tego samego obrazu. Lokalne testy tego nie zastępują.
4. Pomiar i dowody dla ostatecznej wersji wydania, przegląd przez studenta
   i przygotowanie samodzielnej obrony. Materiały zajęć 13 pozostają kolejnym etapem.
