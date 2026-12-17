---
title: Audyt PDF i kumulatywnych wymagań projektu
updated: 2026-12-15
---

# Wynik przeglądu

Uzupełniono brakujące mechanizmy i dowody lokalne. **Pełny poziom 5,0 pozostaje
niezamknięty**: blokujące skany bezpieczeństwa, brak nowego zielonego zdalnego
workflow/staging, niezależnej reprodukcji oraz recenzji semantycznej RAG.
Dokładne 37 wymagań i punkty dodatkowe są w [macierzy](../docs/COMPLIANCE_MATRIX.pl.md).

Przeczytano rzeczywisty PDF: 29 stron, 198833 bajty,
SHA-256 `d27d3ac076d37cebd79677fce24b5bfbf3527e8c9bc9b536f37a8c5d1ff5b657`.
Porównano jego treść z kodem, testami, konfiguracją, dokumentacją i wymaganiami
z czatu. Nie ograniczono audytu do towarzyszącego Markdown.
Nie skopiowano prywatnego planu do publicznych źródeł RAG ani historii Git.

Lokalne raporty mają prefiks
`artifacts/compliance-audit-20261214-0780fd43125c45759c3a6c6e21fb90df/`
(**AUDYT**). Nieudane i przerwane próby pozostają zachowane; ich wynik nie jest PASS.

# Wprowadzone poprawki

- API otrzymało wymagane ścieżki `/api/v1/predict`, `/health`, `/ready`,
  `/model-info`, bez rozbieżności kontraktu, transformacji i etykiet metryk.
- Staging zachowuje lineage kodu, konfiguracji, danych i source run, sprawdza
  czysty snapshot oraz dokładny opublikowany digest. Błąd cleanup kontenera
  po udanym smoke nie jest ignorowany.
- Potwierdzony dryf uruchamia kontrolowany CT z oddzielnego eventu nowych danych.
  Monitoring nie staje się zbiorem treningowym. Kontroler utrzymuje deduplikację
  między wywołaniami. Receipt kwalifikacji wiąże cały src, pliki krytyczne,
  rzeczywiste niepominięte testy i wersje runtime.
- Dodano freeze i terminalny raport final_test, nieodwracalną rezerwację przed
  odczytem etykiet oraz eksportowaną pieczęć zużycia danych. Świeży klon,
  inny model, katalog lub końce linii nie resetują holdoutu.
- RAG ma kontrolę metadanych dokumentu, rozdzielenie progów procesów i typów
  hashów, kontrolę wsparcia poza słowami nawigacyjnymi, źródła eksperymentów
  i zdarzeń CT, pomiar p95 oraz związany z pełnym manifestem formularz recenzji.
  Nie wypełniono za człowieka ocen groundedness i adekwatności.
- Poprawiono filelock oraz dostępne poprawki glibc/OpenSSL. Skanery i bramki
  pozostają blokujące. Zaktualizowano raport sekcji 0–14, karty, ryzyka,
  runbook, lineage i mapę dowodów; stare wyniki oznaczono jako historyczne.

# Odtwarzalność i model

W czystej lokalnej kopii Git wykonano świeży Linux: `uv sync --locked`,
pobranie publicznego UCI ze sprawdzeniem SHA, `python -m src.cli all` i prawdziwy
test jakości UCI. Raporty: `AUDYT/clean-linux/result.json`, `quality-tests.xml`.
To reprodukcja techniczna wykonana przez AI, nie niezależnego człowieka.

Sześć kontrolowanych eksperymentów w tej kopii wybrało LogisticRegression:
validation AP 0,185046394 vs Dummy 0,128520557, recall 7/794.
Wyraźna zgoda użytkownika poprzedziła zamrożenie i **jedną** ocenę 4118 rekordów:
final AP 0,108787363 vs Dummy 0,068237008, recall 0,064056940,
precision 0,339622642, ROC AUC 0,583773652.
Wynik ma status REPORT_ONLY; nie zmienia selekcji, strojenia ani promocji.

[Końcowa karta](../docs/FINAL_MODEL_CARD.pl.md) zawiera run/receipt/code/data/freeze
oraz ograniczenia. [Publiczny JSON](final_test_20261215.json) zawiera tylko agregaty.
Mały plik `metadata/final_test_seals/74adfc578bf77a7ff4bb1ba4a9f8709d9e3c6907342959c2c8416847e0afb4d8.json`
musi pozostać częścią repozytorium. Dotychczasowej karty historycznej z innym
source run nie zastąpiono nową tożsamością.

# Walidacja i scenariusze

| Kontrola | Wynik / lokalny dowód |
| --- | --- |
| Pełny pytest przed ostatnim dopracowaniem RAG |648 PASS,23 SKIP; AUDYT/full-tests.xml; rzeczywisty UCI wykonany |
| Najnowszy RAG i recenzja |85 PASS; AUDYT/rag-support-tests-verified.xml |
| Jednorazowy final_test / świeży klon pieczęci |11 PASS; AUDYT/final-seal-tests.xml |
| Kontener z modelem i bez modelu |1 PASS; AUDYT/container-fixed-tests.xml |
| Rzeczywiste sloty BLUE/GREEN i ich awarie |30 PASS; AUDYT/stage2-slot-tests.xml |
| Rzeczywista promocja shadow→GREEN |PROMOTED,200 par; source-snapshot/artifacts/lesson10/compliance-release/promotion-result.json |
| HTTP po promocji i zachowane BLUE |4 PASS; AUDYT/promotion-http-tests.xml |
| Kwalifikacja CT |53 PASS,bez SKIP; źródła/runtime w receipt; pięć scenariuszy i dryf w LIFECYCLE_STATUS |
| Rzeczywista próba injection na syntetycznym dokumencie |PASS; canary nieodczytany/niezmieniony, tylko prawdziwe cytaty; AUDYT/rag-injection-current/report.json |
| Awaria i odzyskanie Qdrant |PASS; RAG503/ML200, odbudowany identyczny indeks, RAG200/ML200; 66,5s; AUDYT/rag-recovery-final/report.json |
| API zamrożonego UCI |Health,ready,model-info i obie ścieżki predykcji HTTP200; AUDYT/api-real-candidate.json |
| Workflow |actionlint PASS po poprawieniu argumentów launchera; AUDYT/actionlint-verified.log |
| Styl |Ruff check i format; końcowa kontrola odnotowana w zamknięciu audytu |

Liczb z nakładających się przebiegów nie sumujemy.23 SKIP z pełnego zestawu
wymaga zasobów/anchorów Dockera; osobne testy wykonują wybrane z tych scenariuszy.
Pozostałe pominięcia nie stają się zaliczone przez sam sukces pozostałych testów.
Najnowszy pełny przebieg: **661 PASS, 23 SKIP**, 424,20 s,
`AUDYT/final-full-tests.xml`. Wymaganą rzeczywistą bramkę UCI zweryfikowano
z JUnit: `AUDYT/final-full-uci-gate.json`. Przebieg rozpoczął się przed końcowymi
zmianami RAG; ich 85 aktualnych testów zakończyło się PASS osobno. Kwalifikacja CT
po wszystkich zmianach: 53 PASS oraz ponowna kontrola zgodności kodu/runtime PASS,
`ct-current-source-verification.json`. Ruff check,format i verify_ci_policy PASS.

Pełny SLO poprawionego obrazu i zamrożonego modelu UCI: **PASS**, 1800 sekund,
1800/1800 sukcesów, zero błędów, dostępność 100%, p95 klienta 47 ms,
p95 serwera z PromQL 22,961 ms. Profil: 1 klient, 1 syntetyczny rekord co sekundę.
Dowód: `artifacts/readiness/compliance-slo-20261215-fixed-uci-0780fd43/result.json`,
session.json,observations.jsonl,promql.json oraz [publiczny agregat](slo_20261215.json).
Na hoście wykonywano równolegle inne kontrole audytu; nie jest to izolowany
benchmark sprzętu ani pomiar ruchu produkcyjnego.

# Bezpieczeństwo i obraz

Zweryfikowany indeks poprawionego obrazu:
`sha256:461886eaf6866ba469c31d4c05254f15e91b81882caaf206a475134ceaf610cb`.
Platforma linux/amd64:
`sha256:b80ebf4a270ae2591468bcfac19475a1d465b8bf533217be74a81d6f7bcabb0b`.
SBOM CycloneDX 1.7: 3066 komponentów, producent Syft 1.57.2, zgodny subject.
Sprawdzono rzeczywiste bajty warstw i atestacje SLSA/SPDX; **nie deklarujemy
zweryfikowanego podpisu**. Dowody: `image-fixed-attestations.json`, `sbom-fixed.cdx.json`.

| Skan | Przed | Po poprawkach | Decyzja |
| --- | ---: | ---: | --- |
| Pełny lock pip-audit |36 wpisów /3 pakiety |6 wpisów /2 pakiety,5 unikalnych advisory |FAIL; diskcache i orjson bez wskazanych napraw |
| Trivy HIGH/CRITICAL |51 zgłoszeń pakietowych |43 HIGH,11 unikalnych CVE,0 z FixedVersion |FAIL; OS Debian, brak zgłoszeń Python w tym obrazie |
| Gitleaks cała dostępna historia |— |brak wykrytych sekretów |PASS w tym zakresie |
| Gitleaks kopia plików publicznych |— |249 plików, brak wykrytych sekretów |PASS; gitleaks-worktree-final-verified-2.json |

Historia lokalnych osiągalnych refs zawiera245 blobów, największy 295303 bajty;
brak plików ponad 5 MB i blobów CSV/model/db/kluczy. Nie jest to dowód dotyczący
usuniętych lub wyłącznie zdalnych refs. Kontrola 14 chronionych plików wykazała
wyłącznie zamierzoną zmianę uv.lock; dane, notebooki, manifesty i dvc.lock zachowano.

Zachowano oba skany i nieudane próby. Nie ma `ignore-unfixed`, ignorowanych
advisory ani zastąpienia rzeczywistej bramki syntetyką. Zmienianie dystrybucji
lub usunięcie DVC tylko dla zielonego skanu nie jest wykonanym rozwiązaniem.

Końcowy skan początkowo zaklasyfikował dwa hashe plików API w publicznym JSON
jako generic-api-key. Sprawdzono je względem bajtów konkretnych plików; to sumy
kontrolne, nie dane uwierzytelniające. Mapę `ścieżka: hash` w publicznym agregacie
zapisano jako rekordy `sha256` i `path`. Ponowny skan PASS bez zmiany reguł lub
allowlisty; pierwotne zgłoszenia i dowód weryfikacji pozostają w AUDYT.

# RAG i interpretacja akceptacji

Źródła, prompt, konfiguracja, kod, wagi i pytania są wersjonowane i wiązane
w raporcie. Każdy nowy przebieg wymaga świeżego indeksu po zmianie źródeł.
Regresyjnych 35 pytań po wykorzystaniu do napraw nie nazywamy niezależnym holdoutem.
Próba v9 przed poprawkami: terminy 83,33%, błędna krytyczna odmowa.
Próba z rozumowaniem: krytyczne odmowy PASS,p95=27,104s, ale pokrycie i terminy
66,67% wskutek obciętych odpowiedzi verifiera; FAIL zachowany.
Końcowy przebieg `AUDYT/rag-final-evaluation/`: automatyczny **PASS**,
recall 95,83%, pokrycie 100%, terminy 91,67% (literalnie 87,5%), cytowania 100%,
wsparcie dosłownych cytatów 100%, krytyczne odmowy PASS, tracing PASS, zero błędów,
p95=22,470s przy niezmienionym budżecie 30 s.
Indeks `f1b6c6b60a38495c5ca3a264a6d206b2f539cee4e34f0d202479d105f070502d`,
13 źródeł, 63 fragmenty, prompt rag_v9. [Publiczny agregat](rag_20261215.json).
`AUDYT/rag-final-review-pending.json` pozostaje **PENDING**, bez ocen człowieka.
Sam exact-quote support 100% nie dowodzi adekwatności odpowiedzi do pytania.

# Otwarte dowody i granice publikacji

Użytkownik potwierdził brak odtworzenia przez niezależną osobę — pozostaje BRAK.
Brak niezależnych ocen semantycznych RAG. Brak nowego zielonego zdalnego przebiegu,
czerwonego/zielonego PR, branch protection i dowodu dostarczenia tego samego
opublikowanego digesta. Kod lokalny nie dowodzi konfiguracji serwera GitHub.
Nie wykonywano publikacji, logowania do rejestru, commit ani push głównego repo.
Główny HEAD pozostaje `d55f7eb27021e176c237058914bb2c5f12ae5ce3`.
Istniejące modyfikacje użytkownika pozostawiono; tymczasowy commit powstał tylko
w izolowanej kopii audytowej potrzebnej do sprawdzenia czystego lineage.

Zatrzymano wyłącznie zasoby audytu: BLUE/GREEN, shadow, syntetyczny release,
SLO/Prometheus, Qdrant oraz dwa własne serwery Uvicorn. Raporty i artefakty zachowano.
Nie zatrzymywano istniejącego Ollama ani innych usług użytkownika. Adresy lokalne
w raportach opisują wykonane testy; po cleanup serwery audytu nie pozostają uruchomione.
Dowody cleanup i podsumowanie: `AUDYT/closure.json`. Konkretną kolejność otwartych
czynności i kryteria akceptacji zawiera [checklista](../docs/0101-acceptance.pl.md).

AI wspomagało audyt, implementację, testy i redakcję. Autor projektu musi
samodzielnie sprawdzić wynik, rozumieć pełny przepływ i przeprowadzić obronę.
Nie deklarujemy, że te czynności już wykonano. Źródła i licencje komponentów:
[raport0–14](../docs/PROJECT_REPORT.pl.md#14-źródła),
[THIRD_PARTY_NOTICES](../docs/THIRD_PARTY_NOTICES.md).
