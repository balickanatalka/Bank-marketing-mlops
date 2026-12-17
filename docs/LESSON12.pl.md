---
title: Zajęcia 12 — dryf, estymacja jakości i kontrolowany retraining
updated: 2026-12-15
---

# Dwa oddzielne przepływy

1. **Ocena monitoringu UCI:** zamrożony, wcześniej wybrany model referencyjny,
   kalibracja na validation, referencja cech z train i chronologiczne okna replay.
   Wyniki służą ocenie monitora i podgrup, bez treningu, strojenia lub promocji.
2. **Cykl CT:** nowe kohorty syntetyczne, odrębne od UCI i jego holdoutów.
   Event nowych danych uruchamia walidację, jeden ustalony trening challengera,
   wspólne okno oceny, rejestr MLflow, shadow, smoke, promocję albo blokadę/rollback.

Dotychczasowe LocalRegistry i jego warunki zgodności danych pozostają bez zmian.
Nowa kohorta nie spełniałaby jego wymagania identycznego raw/split SHA.
Dlatego CT używa **odrębnego rejestru każdego cyklu** z własną kontrolą
porównania, zamiast podszywać nowe dane pod stare metadane.
Żaden historyczny champion, notebook ani zbiór UCI nie jest przełączany.

# Jakość bez etykiet i późniejsza weryfikacja

[APProxy](../src/quality_estimation.py) jest własnym, prostym estymatorem,
inspirowanym ideą kalibracji w CBPE, a nie implementacją biblioteki NannyML.
Na validation ustala 10 stałych przedziałów score. W przedziale b zapisuje
liczby yes/no, a następnie używa rozkładu Beta(yes+1,no+1).
Dla każdego nowego okna, bez dostępu do jego etykiet, wykonuje 256 losowań:
losuje częstości klas z rozkładów Beta, hipotetyczne etykiety Bernoulliego
i AP według oryginalnego rankingu modelu. Wynik to średnia i percentyle
2,5/97,5%, przy stałym seed=42.

To **oszacowanie**, nie rzeczywisty PR-AUC. Przedział jest modelowy,
warunkowy względem stabilności kalibracji i niezależności obserwacji.
Nie gwarantuje pokrycia przy zmianie P(y|x), nowej populacji ani zależnych
czasowo rekordach. Nie jest bramką automatycznej promocji.
Podstawa rozróżnienia: [założenia CBPE](https://nannyml.readthedocs.io/en/stable/how_it_works/performance_estimation.html)
i [kalibracja sklearn](https://scikit-learn.org/stable/modules/calibration.html).

Przepływ programu [replay_lesson12](../scripts/replay_lesson12.py):

1. Sprawdza historyczną sumę kontrolną modelu i sumy splitów.
2. Wczytuje z replay tylko cechy; kalibrator widzi wyłącznie validation.
3. Zapisuje niezmienne pliki `unlabelled-*.json` z oszacowaniem,
   granicami okna i hashem predykcji, zanim wczyta kolumnę y z replay.
4. Dopiero potem ujawnia etykiety, zapisuje rzeczywisty AP i błąd bezwzględny.
5. Mierzy podgrupy i dwie z góry ustalone symulacje uszkodzenia kategorii
   na kopiach cech. Nie poprawia estymatora po poznaniu wyników.

Średni błąd w zapisanym przebiegu wyniósł około **0,199 AP**.
Nie ukrywamy tego ograniczenia i nie zmieniamy binów, modelu ani progów
na podstawie replay. Kalibrator korzysta z historycznego validation,
używanego wcześniej również w procesie wyboru modelu; to dodatkowe
ograniczenie niezależności kalibracji.

```powershell
$env:MLFLOW_DISABLE_TELEMETRY = 'true'
$env:MLFLOW_DISABLE_AGENT_HINT = '1'
$output = 'artifacts/lesson12/replay-' + [guid]::NewGuid().ToString('N')
uv run --locked python -B -m scripts.replay_lesson12 --output $output --execute
```

Ten wariant wymaga modelu `artifacts/models/model.joblib`, jego
training_metadata.json oraz splitów z podstawowego pipeline README.
Nowy klon przygotowuje je przez opisany tam pipeline; nie pobiera gotowych
prywatnych modeli z poprzedniego komputera. Przy istniejących chronionych
artefaktach nie nadpisuj ich — użyj osobnego checkoutu do odtworzenia.
Opublikowane wyniki raportu dotyczą konkretnego zamrożonego modelu,
a nie dowolnego modelu odtworzonego później.

# Dryf i podgrupy

Detektor i progi są identyczne z [zajęciami 11](MONITORING.pl.md): PSI wieku
przy stałych binach, TV kategorii, minimum 50 rekordów i udział cech >0,3.
Chronologia replay to kolejność źródłowych wierszy UCI; nie dysponujemy
pełnymi timestampami kontaktów i nie deklarujemy dokładnego point-in-time.
Symulacje zmieniają sześć kategorii na unknown w kopii. To kontrolowane
uszkodzenie wejścia, nie nowa zaobserwowana populacja klientów.

Raport obejmuje wiek <40, 40–59, >=60 oraz wykształcenie uniwersyteckie,
inne znane i unknown. Zapisuje support, liczby klas, recall/precision
i przedziały Wilsona 95%. AP i stratyfikowany bootstrap 200 losowań są
dostępne przy minimum 50 rekordów i po 10 rekordów każdej klasy.
Brak mianownika oznacza unavailable, a nie fikcyjne zero.

Przedziały bootstrap są warunkowe względem udziału klas i założenia
wymienności obserwacji. Nie uwzględniają pełnej zależności czasowej,
wielokrotnych porównań ani powtarzanych klientów bez identyfikatorów.
Różnice AP/precision zależą też od częstości klasy; nie są dowodem
przyczynowej dyskryminacji ani certyfikatem fairness.

# CT: źródła, wyzwalacz i niezmienne bramki

[Polityka](../configs/lifecycle.yaml) ustala przed oceną:

- minimum 200 rekordów treningowych, 100 ocenianych i po 10 każdej klasy;
- etykiety faktycznie dostępne według labels_available_at;
- osobne role ct_train, ct_evaluation i anchor_validation, brak wspólnych ID;
- trening kończy się przed początkiem nowego okna oceny;
- jeden challenger LogisticRegression(C=0,5), seed=42, próg=0,5;
- brak spadku AP **i recall** względem championa zarówno na nowym oknie,
  jak i stałym anchor validation; AP musi przewyższać Dummy na obu oknach;
- 200 różnych, ukończonych par shadow, 0 błędów i 0 pominięć;
- p95 nowego API <=500 ms i <=max(1,25*p95 championa, p95 championa+5 ms).

Tolerancja 5 ms ogranicza wpływ szumu krótkiego testu ASGI. To porównanie
obu wersji w tym samym lokalnym profilu, nie zmierzony cel SLO usługi.
Regresję AP ustawiono na 0,0, zgodnie ze starszymi bramkami, mimo że plan
dopuszczał jako propozycję 0,01. Nie złagodzono istniejących warunków.

Event `event-<sha256>.json` ma trigger `new_data` oraz hashe dokładnie trzech
plików: training.json, evaluation.json, anchor.json. Kohorty zawierają
wewnętrzne cechy modelu, y=0/1, row_id i event_time. Nie przyjmują duration,
dodatkowych pól ani ról replay/final_test. Suma kontrolna, schemat, ID,
chronologia i etykiety są sprawdzane **przed fit**.

Watcher zapamiętuje obsłużone zdarzenia i okna oceny. Ten sam event nie
trenuje ponownie; zmiana treningu nie uprawnia do wielokrotnego strojenia
na tej samej ocenie. Stan zużytego eventu bez końcowej decyzji jest blokowany
jako niedokończony, zamiast automatycznie powtarzać trening.

Pierwszy champion pochodzi wyłącznie z wcześniejszych 400 rekordów
syntetycznego bootstrapu. Po promocji active.json wskazuje zweryfikowany
pakiet. Następny cykl ładuje ten model bez ponownego fit championa.
Stały anchor i polityka muszą pozostać zgodne.
Każdy cykl ma nowy registry SQLite/MLflow; identyfikuj wersję przez cykl,
run ID i receipt SHA, nie sam numer 1/2.

# Rejestr, staging i wycofanie

Nowe wersje zapisują skops, jawnie dozwolony typ transformacji,
hash preprocessingu, zależności i manifest. Loader sprawdza zewnętrzny
receipt SHA i pełny zestaw plików przed deserializacją. Nie akceptuje
automatycznie wszystkich typów znalezionych przez skops.

MLflow przechowuje parametry pochodzenia i metryki tego samego nowego okna
oraz anchor. Przed zmianą aliasu liczby bramki są porównywane z niezmiennym
bundle i runem rejestru. Sam tekst PASS nie zastępuje testów:
kwalifikator wymaga udanego Ruff, rzeczywiście wykonanych testów bez skip,
hasha JUnit i kompletu hashów kodu/konfiguracji.

Staging jest **symulatorem z rzeczywistymi aplikacjami FastAPI/ASGI**.
Obie wersje ładują zweryfikowane modele przez
[fabrykę CT](../src/lifecycle_serving.py), używając dotychczasowego kontraktu v1
i wspólnego score/preprocessingu. Każdy z 200 wektorów jest wysyłany do obu
aplikacji; BLUE pozostaje źródłem odpowiedzi przed aktywacją GREEN.
Nie jest to wdrożenie nowego kontenera ani zmiana działającego demo zajęć 11.

Promocja: blokada OS → intent → blocked → alias GREEN → weryfikacja HTTP →
active GREEN → committed. Błąd aktywacji uruchamia potwierdzony powrót
aliasu i routingu do BLUE. Błąd samego odzyskania pozostawia blocked.
Nieznany alias lub twarde przerwanie procesu wymaga diagnozy operatora;
nie zastosowano automatycznej naprawy nieznanej historii.
Nie należy utożsamiać tego z monitoringiem awarii już zatwierdzonego GREEN
z [etapu 5 zajęć 10](LESSON10_STAGE5.pl.md).

# Uruchomienie i odtworzenie

CT demonstrator jest samodzielny: tworzy nowe dane syntetyczne i rejestry,
bez UCI, starych modeli, Docker Engine i płatnych usług.

```powershell
$env:MLFLOW_DISABLE_TELEMETRY = 'true'
$env:MLFLOW_DISABLE_AGENT_HINT = '1'
$checks = 'artifacts/lesson12/checks-' + [guid]::NewGuid().ToString('N')
uv run --locked python -B -m scripts.check_lesson12 --output $checks
$receipt = Join-Path $checks 'checks.json'
$sha = (Get-FileHash $receipt -Algorithm SHA256).Hash.ToLowerInvariant()
$demo = 'artifacts/lesson12/demo-' + [guid]::NewGuid().ToString('N')
uv run --locked python -B -m scripts.demo_lesson12 `
  --output $demo --checks $receipt --checks-sha256 $sha --execute
```

Oczekiwane wyniki pięciu niezależnych scenariuszy: PROMOTED, REJECT,
ROLLED_BACK, BLOCKED dla braku etykiet i BLOCKED dla złego checksum.
Skrypt kończy się błędem przy innym wyniku; nie obniża wtedy progów.
Wersja zdegradowana i awaria GREEN są kontrolowanymi usterkami demonstratora,
a nie opcjami zwykłego watchera.

Zwykły watcher reaguje na pliki w zaufanej skrzynce:

```powershell
uv run --locked python -B -m scripts.watch_lesson12 `
  --inbox $inbox --output $controller `
  --checks $receipt --checks-sha256 $sha --polls 10 --execute
```

Odczytuje `*/event-*.json`, czeka 2 s między ograniczonymi odczytami i
uruchamia trening tylko dla nowych, kompletnych danych. Nie instalujemy
usługi ani harmonogramu CI; z wymaganych wyzwalaczy wdrożono nowe dane.
Kod wyjścia 0 watchera oznacza zakończenie obsługi, **nie zgodę na promocję**:
decyzja i rzeczywisty alias są w decision-*.json/active.json.

Kwalifikacja wygasa po 24 h i po dowolnej zmianie sprawdzanego kodu.
Nowy kod wymaga nowych testów; stare dowody pozostają zachowane.

# Automatyczna kwalifikacja w CI

Job `lifecycle_checks` na każdym push, PR i ręcznym uruchomieniu odtwarza
środowisko z locka, wykonuje `check_lesson12` i przekazuje hash nowego receipt
do `demo_lesson12`. Wszystkie pięć scenariuszy musi zwrócić oczekiwaną decyzję.
Job jest obowiązkową zależnością publikacji obok testów i skanów bezpieczeństwa.
Jego błąd, anulowanie, brak lub pominięcie blokuje publikację.

CI wykonuje również `trigger_drift_ct --synthetic-demo`: dwa odrębne okna
potwierdzonego dryfu uruchamiają CT na osobnych nowych kohortach. Most ponownie
liczy PSI/TV i jakość zamiast ufać fladze alertu. Wymaga dwóch kolejnych okien,
dostępnych etykiet monitoringu i świeżości sygnału do 900 s. Same rekordy
monitoringu nigdy nie trafiają do fit; CT nadal odrzuca role replay/final_test,
brak etykiet, powtórne okno oceny i regresję modelu.

```powershell
uv run --locked python -B -m scripts.trigger_drift_ct --synthetic-demo `
  --output $nowyKatalogDemo --checks $receipt --checks-sha256 $sha --execute
```

Dla własnych nowych kohort podaj `--event`, `--window`, `--previous-window`,
`--reference` i **stały `--controller`** pod `artifacts/lesson12/`.
`--output` jest nowym katalogiem raportu każdego wywołania. Stały kontroler
zachowuje championa i consumed.json między zdarzeniami; nowy katalog raportu
nie może służyć do ponownego trenowania na wykorzystanej ocenie.
Kwalifikacja obejmuje teraz pełne źródła `src/`, krytyczne skrypty przełączania,
konfigurację, lock i wersję Pythona oraz faktyczne wersje pakietów wykonawczych.
Zmiana któregokolwiek z tych elementów unieważnia receipt.

Jest to kontrolowany demonstrator syntetycznego CT, a nie harmonogram treningu
na UCI ani wdrożenie modelu CT do kontenera. Zwykły watcher nadal reaguje na nowe
dane. Raporty kwalifikacji, JUnit i podsumowanie demo są artefaktami CI;
kohorty, modele i rejestry pozostają wyłącznie na runnerze.
Osobny krok po dopuszczonej publikacji sprawdza obraz z modelem syntetycznym
zajęć 10: [dostarczanie](CI_SUPPLY_CHAIN.pl.md#publikacja-i-pozostałe-dowody).
Wyniki lokalnego powtórzenia: [raport](../reports/coursework_20261214.pl.md).

# Lineage i obsługa operatora

Od active.json przechodzimy do receipt → manifest/model → lineage/run ID →
context.json → wersji kodu, polityki i kohort. Każdy cykl zachowuje kopie
źródeł i danych syntetycznych z hashami; dirty checkout nie jest zastępowany
samym Git SHA. Oryginalny zbiór treningowy championa i jego parent receipt
pozostają zapisane przy ponownej ocenie na nowym oknie.

Uruchamiaj pakiet wskazany przez active.json, a nie dowolnego zarejestrowanego
challengera. Można to zrobić lokalnie przez Uvicorn, ustawiając jawnie
BANK_CT_BUNDLE i BANK_CT_RECEIPT_SHA256, a następnie:

```powershell
uv run --locked uvicorn src.lifecycle_serving:create_app --factory `
  --host 127.0.0.1 --port 8012 --no-access-log --log-config configs/serving-logging.json
```

Nieprawidłowy pakiet daje live=200, ready/predict=503. Nie wystawiaj fabryki
publicznie bez oddzielnego auth/TLS i zakończonych bramek bezpieczeństwa.
Modele, bazy i syntetyczne kohorty pozostają w ignorowanym artifacts.
Nie zapisuj do Git danych klienta ani binarnych wyników.

Wyniki pomiarów i mapa braków: [raport zajęć 12](../reports/lesson12_lifecycle.pl.md).
