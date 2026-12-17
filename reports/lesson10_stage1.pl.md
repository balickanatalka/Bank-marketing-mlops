---
title: Zajęcia 10 — etap 1, dwa izolowane modele syntetyczne
updated: 2026-11-29
---

# Wynik i granice

Etap 1 wykonano lokalnie: **PASS** dla przygotowania i weryfikacji modeli.
Nie wdrażano usług, nie przełączano ruchu ani aliasów. Nie wykonano operacji
DVC, stagingu, commita, pusha, publikacji obrazu ani uruchomienia GitHub Actions.
To nie jest deklaracja ukończenia zajęć 10 ani poziomu 4,5/5,0.

Stan bazowy kodu: `d55f7eb27021e176c237058914bb2c5f12ae5ce3`.
Nowa implementacja pozostaje niezatwierdzona w Git; źródła raportują
working_tree_dirty=true i zachowują hashe rzeczywistych kopii kodu.

# Implementacja

Nowy skrypt przygotowania kopiuje wyłącznie kod, konfigurację i lockfile do
świeżego workspace. Istniejący generator scripts.ci_smoke.synthetic_fixture
tworzy 320 syntetycznych rekordów, bez użycia danych UCI lub historycznych modeli.
Istniejący protokół oblicza sześć małych eksperymentów, następnie dwa pipeline'y
są pakowane i rejestrowane w nowym MLflow/SQLite.

| Model | Kandydat | C | Wersja | AP validation | Recall validation |
| --- | --- | --- | --- | --- | --- |
| blue | logistic | 1.0 | 1 | 1.0 | 1.0 |
| green | logistic_balanced | 0.25 | 2 | 1.0 | 1.0 |

SHA-256 źródłowego pipeline'u blue:
`ceda11d625e8c442124c0b8bc612f7791fbb7f370fb27e55309f266fa9a80533`.
SHA-256 źródłowego pipeline'u green:
`2bdd501cebad1bec4b31afdea01ca28026a160d0c007961a464de43b026e5c95`.
Hash danych syntetycznych:
`36173c5b647d929f60a59a780e166a1d9f8ceb5f0abcbead3fc3dbd98771f29e`.

Drugi niezależny workspace odtworzył dokładnie te same hashe danych,
źródłowych modeli oraz predykcji. Runy MLflow, bazy i hashe metadanych pakowania
są osobne. Obie istniejące bramki rejestru mają eligible=true; aliasy są puste.
Nie przedstawiamy wersji green jako lepszego modelu UCI.

Podział: 192 train, 48 validation, 32 final_test, 48 replay. Trening i metryki
używają wyłącznie train/validation. Final test i replay nie są oceniane.

Jedyna adaptacja loadera treningowego: liczba wierszy walidacji pochodzi
z manifestu, z zachowaniem domyślnego 41 188 dla wcześniejszych manifestów.
Hash CSV, schemat, wspólny preprocessing i bramki jakości pozostają aktywne.
Test istniejącego loadera sprawdza również zachowanie tej wartości domyślnej.

# Testy i zapis wykonania

| Kontrola | Wynik |
| --- | --- |
| tests/test_lesson10_preparation.py | **33 PASS**, 0 SKIP; 53,48 s |
| tests/test_experiments.py, test_registry.py, test_ci_smoke.py | **46 PASS**, 0 SKIP; 118,42 s |
| Dwa niezależne przygotowania | PASS danych, modeli i predykcji |
| Dummy przez istniejącą bramkę rejestru | Oczekiwane odrzucenie |
| Uszkodzenie danych, modelu skops, MLmodel, receipt, bazy i metadanych | Oczekiwane odrzucenie przed ładowaniem modelu |
| Nieprawidłowa kotwica/manifest/konfiguracja/ścieżka | Oczekiwane odrzucenie |
| Próba dopisania wyników do istniejącego przygotowanego runu | Oczekiwane odrzucenie |
| Próba połączenia sieciowego i odczytu historycznej ścieżki przez worker | Oczekiwane odrzucenie |

Przygotowania modeli zgłosiły 0 prób sieciowych i 0 prób dostępu do
historycznych zasobów. Blokadę dodatkowo sprawdzono osobnym testem negatywnym.
Audit hook chroni proces Python używający zaufanego kodu; nie jest pełnym
systemowym sandboxem dla niezaufanych programów.

Wybrane testy regresji rejestru wykonują kopie notebooka w nowych katalogach
testowych. Nie nadpisują notebooków źródłowych. Ostrzeżenia bibliotek dotyczą
SQLAlchemy/MLflow, schematu int oraz selektora asyncio/zmq na Windows.
Środowisko tworzone przez uv nie zawiera dystrybucji pip; MLflow ostrzega też
o wygenerowanym conda.yaml. Do odtwarzania służy uv.lock, nie instalacja z tego
pomocniczego pliku.

Lokalny katalog dowodów:
`artifacts/lesson10/implementation-20261129T004510Z-637d2b14/`.
Zawiera before.json, result-index.json, stage1-final.xml/log,
regression-final.xml/log oraz wynik weryfikacji CLI i kontrolę integralności.

Próby attempt1–attempt3 zachowano. Kończyły się FAIL przez błędne założenia
testów: położenie tmp_path, zaokrąglanie splitu i starą sygnaturę mocka walidatora.
Końcowe zestawy opisane powyżej przeszły po poprawieniu testów; nie usunięto
wcześniejszych nieudanych wyników ani katalogów przygotowania.

# Handoff do późniejszego etapu

Pierwszy nowy rejestr i bundle znajdują się pod:
`artifacts/lesson10/test-10c4f9b12cfa469d803435b4ad202ad5/first/workspace/`.
Główny plik evidence.json jest w katalogu first, a jego zewnętrzny SHA-256 to:
`59a642de690af3120d11f6399b09b825bebd35c9cefce9d050733f92278dc2ca`.

Drugi, niezależny przebieg jest w równoległym katalogu second; SHA-256 jego
evidence.json:
`0e9569ede01d70f374d91ab12602db26742baf6888aa7fc842c8b35e37c73dbd`.
Katalogi są lokalne i ignorowane; nie wymagamy ich kopiowania po świeżym klonie.
Odtworzenie tworzy własne nowe artefakty.

Weryfikator najpierw sprawdza zewnętrzny hash handoffu i cały manifest workspace,
a następnie istniejące kontrole pakietów/rejestru/bundle i odtwarza metryki.
Zmiana modelu, metadanych albo SQLite wymaga świadomego utworzenia nowego
przebiegu. Hash nie zastępuje podpisu ani zaufania do lokalnego operatora.

Instrukcja przygotowania na checkoutcie zawierającym implementację:
[odtworzenie etapu 1](../docs/LESSON10_STAGE1.pl.md).
Próba odtwarzalności używała dwóch nowych workspace w istniejącym środowisku
zależności. Nie jest dowodem wykonania instalacji od zera ani zdalnego klonu
nieopublikowanej jeszcze implementacji.

# Ochrona projektu i status bezpieczeństwa

Notebooki 01–04, dane, wcześniejsze modele i bazy, dvc.lock, prywatne dokumenty
oraz historyczne dowody są objęte porównaniem SHA-256 sprzed i po wykonaniu.
Szczegółowy wynik zapisano lokalnie w integrity.json. Planowana aktualizacja
README jest osobno oznaczona; nie zaliczamy jej jako nienaruszonego pliku.
Zastana modyfikacja notebooka 01 pozostaje poza indeksem.

Oczekiwany SHA-256 notebooka 01:
`bde4cafc0f78de987ff3aff2edd20e8b5002fc80781574b56292b57ba7f0bbc9`.

Nie zmieniano prywatnych dokumentów AI_USAGE.pl.md, MOODLE_COMPLIANCE.pl.md
ani ASSESSMENT_EVIDENCE.pl.md. Pozostają lokalne, ignorowane i nieśledzone.

**Bezpieczeństwo nadal FAIL:** diskcache oraz 49 HIGH / 13 CVE obrazu.
Nie wykonywano nowego skanu bezpieczeństwa, nie dodano wyjątków i nie zmieniono
bramek. PASS etapu 1 dotyczy wyłącznie syntetycznego przygotowania modeli.
