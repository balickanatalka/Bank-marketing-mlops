---
title: Zajęcia 12 — wyniki dryfu, proxy quality i kontrolowanego CT
updated: 2026-12-03
---

# Wynik i granice

Wykonano ocenę 6180 rekordów replay UCI na jednym zamrożonym modelu,
porównanie estymowanego AP z później odczytanymi etykietami oraz analizę
wieku/wykształcenia z support i przedziałami niepewności.
Średni błąd proxy AP wyniósł **0,199052**; wynik nie służy promocji.

Osobny cykl CT na nowych kohortach syntetycznych zaliczył pięć scenariuszy:
promocję, odrzucenie gorszego modelu, rollback aktywacji, blokadę braku etykiet
i blokadę złej sumy kontrolnej. Watcher rzeczywiście obsłużył event nowych
danych; powtórzenie nie uruchomiło fit. Następny cykl używa zatwierdzonego
championa bez ponownego trenowania go.

API i modele w stagingu są rzeczywiste, przez FastAPI/TestClient/ASGI;
routing i przełączenie są lokalnym symulatorem. Nie wdrożono nowego obrazu
Docker ani nie zmieniono istniejących aliasów/rejestrów/UCI/notebooków.
Nie uznajemy przez to projektu za ukończony na poziomie 5,0.

# Mapa wymagań zajęć 12

| Wymaganie planu | Implementacja i dowód |
| --- | --- |
| Chronologiczne okna replay, predykcja przed y | [replay_lesson12](../scripts/replay_lesson12.py), unlabelled-*.json zapisane przed wczytaniem y |
| Miara dryfu, efekt, próg i minimum | Dotychczasowy PSI/TV z zajęć 11, stała referencja train, raport każdego okna i dwóch symulacji |
| Oszacowanie jakości i błąd wobec etykiet | [APProxy](../src/quality_estimation.py), 7 porównań i MAE; bez strojenia po replay |
| Kontrolowany trigger retrainingu | [watcher](../scripts/watch_lesson12.py), event new_data, manifest/cohorts SHA, labels_available_at i blokada duplikatów |
| Rozdzielenie treningu i nowej oceny | [walidacja kohort](../src/continuous_training.py): role, ID, chronologia, minimum klas |
| Wiarygodny champion/challenger | Stały wcześniejszy bootstrap, potem model z active.json; wspólne nowe okno i stały anchor |
| Bramki jakości i odrzucenia | Brak regresji AP/recall, Dummy na obu oknach, testy bez skip, kontrakt, lineage, 200 par shadow i opóźnienie |
| Rejestr i lineage | [osobny MLflow CT](../scripts/lifecycle_registry.py), runy, wersje, aliasy, skops, receipt, context i kopie źródeł/danych |
| Staging, smoke i awaria | [staging](../scripts/lifecycle_staging.py), 503 GREEN, request ID, potwierdzony BLUE v1/200 |
| Podgrupy i niepewność | 3 grupy wieku i 3 wykształcenia, Wilson precision/recall, bootstrap AP i jawne ograniczenia |

Pełna instrukcja, wzory i odtworzenie: [LESSON12.pl.md](../docs/LESSON12.pl.md).

# Ocena replay UCI

Dowód lokalny:
`artifacts/lesson12/replay-0c11983993354192941695e0d6e9a691/`.
Model referencyjny to historyczna, wcześniej ustalona regresja logistyczna
z artifacts/models, zgodna z hashem w training_metadata.json. Nie wybierano
jej ani nie trenowano na podstawie tych wyników.
Train służy referencji cech, validation kalibracji, replay wyłącznie ocenie.
Final_test nie był wczytywany przez program tej lekcji.

| Okno | n | Estymowany AP | AP po etykietach | Błąd bezwzględny | Udział cech z dryfem |
| --- | --- | --- | --- | --- | --- |
| 0 | 1000 | 0,177277 | 0,119370 | 0,057907 | 0,125 |
| 1 | 1000 | 0,178334 | 0,386530 | 0,208197 | 0,625 |
| 2 | 1000 | 0,247121 | 0,428761 | 0,181640 | 0,500 |
| 3 | 1000 | 0,281518 | 0,507321 | 0,225803 | 0,500 |
| 4 | 1000 | 0,352070 | 0,625047 | 0,272977 | 0,500 |
| 5 | 1000 | 0,355470 | 0,605614 | 0,250144 | 0,500 |
| 6 | 180 | 0,389974 | 0,586670 | 0,196696 | 0,625 |

MAE to średnia po siedmiu oknach, nie ważona liczebnością.
Każdy wynik po etykietach wskazuje hash wcześniejszego pliku z oszacowaniem;
predykcje/estymacje wszystkich okien zapisano przed materializacją y z replay.
W raporcie błędu nie zastąpiono oszacowania wynikiem z etykietami.

Własny estymator wykorzystuje zamrożoną kalibrację przedziałową i losowania
Beta/Bernoulli. Nie jest NannyML ani gwarantowanym estymatorem przy zmianie
P(y|x). Przedziały modelowe mogą być źle skalibrowane. Duży błąd i zaniżanie
AP późniejszych okien są ograniczeniem, a nie powodem do poprawiania
estymatora przy pomocy replay. Test syntetycznej zmiany etykiet dodatkowo
pokazuje, że same score nie wykrywają dowolnego concept shift.

Dwie ustalone symulacje uszkodzenia kategorii na kopiach po 1000 rekordów
dały udział dryfujących cech **0,875 i 1,0**. Reakcja: sprawdzenie źródła,
schematu i późniejszej jakości. Nie uruchomiono na tej podstawie treningu
ani promocji z replay. Oryginalne CSV pozostały niezmienione.

# Podgrupy

| Grupa | n / yes | AP [bootstrap 95%] | Recall [Wilson 95%] |
| --- | --- | --- | --- |
| Wiek <40 | 3488 / 1301 | 0,4758 [0,4578; 0,4983] | 0,0838 [0,0699; 0,1001] |
| Wiek 40–59 | 1847 / 688 | 0,4746 [0,4425; 0,5103] | 0,0640 [0,0480; 0,0848] |
| Wiek >=60 | 845 / 388 | 0,5691 [0,5247; 0,6140] | 0,0799 [0,0569; 0,1112] |
| Wykształcenie uniwersyteckie | 2432 / 938 | 0,4675 [0,4451; 0,4983] | 0,0650 [0,0510; 0,0827] |
| Inne znane wykształcenie | 3376 / 1275 | 0,4993 [0,4745; 0,5302] | 0,0839 [0,0699; 0,1004] |
| Wykształcenie unknown | 372 / 164 | 0,5108 [0,4613; 0,5804] | 0,0976 [0,0609; 0,1526] |

Raport JSON zawiera również precision, jego mianownik i Wilson 95%.
Niski recall dotyczy zamrożonego progu 0,5 — nie dostrajano go po tej ocenie.
Różne częstości klasy, niepewność, zależność czasowa i brak identyfikatorów
klientów ograniczają porównania. Nie jest to formalny audyt fairness ani
podstawa automatycznych decyzji wobec rzeczywistych klientów.

# Cykl CT i scenariusz awarii

Końcowy demonstrator:
`artifacts/lesson12/demo-383e19093fd141c8bef784e2cf9493ba/`.
Kwalifikacja źródeł/testów:
`artifacts/lesson12/qualification-120c75c152f64ed0bb27b47a9716a07c/checks.json`,
SHA-256 `e963015081a6835fc0a115d47f9b972cea61ead058958cc66d9966933624e07e`.

Pierwszy champion: 400 wcześniejszych rekordów syntetycznych.
Challenger: 800 rekordów treningowych, bez 200 rekordów anchor i bez
200 rekordów nowej oceny. ID i czasy są rozłączne, wszystkie etykiety
kwalifikacji dostępne; oba modele ocenia się na identycznych oknach.
Syntetyczna etykieta jest celowo prostą funkcją historii kontaktu.
AP=1,0 w tym fixture nie oznacza takiej jakości dla UCI lub nowych klientów.

| Scenariusz | Wynik | Końcowa odpowiedź / alias |
| --- | --- | --- |
| Nowe poprawne dane | PROMOTED | GREEN v2 / champion=2 |
| Gorszy kandydat Dummy | REJECT | BLUE v1 / champion=1 |
| Utrata modelu GREEN podczas aktywacji | ROLLED_BACK | BLUE v1 / champion=1 |
| Brak etykiety treningowej | BLOCKED przed fit | Brak nowego registry/treningu |
| Zmieniony checksum kohorty | BLOCKED przed fit | Brak nowego registry/treningu |

W pozytywnej próbie AP/recall obu modeli wyniosły 1,0 na nowej ocenie
i anchor, wobec Dummy AP=0,5. Shadow: 200 różnych, ukończonych par,
0 błędów/skip. P95 API/ASGI: champion **9,513 ms**, challenger **9,550 ms**.
Nie są to p95 z sieci Docker ani deklaracja SLO.

Awaria aktywacji odebrała model wyłącznie nowej instancji GREEN w pamięci.
Rzeczywisty `/health/ready` zwrócił **503** z request ID
`d01bd97e-2633-4220-a0ec-d7c8d96a5e65`. Kontroler zablokował przełączenie,
odtworzył alias i active BLUE, potwierdził ready oraz predykcję HTTP v1/200.
Zdarzenie, powód i relacje alias/routing są w journal/incidents/final_http.
Nie zmieniano plików modelu ani historycznych pakietów.

Rzeczywisty watcher uruchomiono oddzielnie:
`artifacts/lesson12/watch-51e5b5866ee848939ac97d8a8985035f/`.
Pierwszy odczyt: PROMOTED. Drugi: ALREADY_PROCESSED, training_started=false.
Test kolejnego nowego okna potwierdził jeden fit nowego challengera,
zachowanie wcześniejszego championa i prawidłowy parent receipt/training SHA.

Każdy cykl zapisuje context, politykę, źródła i dane syntetyczne,
model/skops/receipt, run eksperymentu oraz metryki tego samego nowego okna.
Hash training odnosi się do rzeczywiście wybranych wierszy: bootstrapu,
pełnej nowej historii albo danych wskazanych przez parent championa.
Nie podszywamy nowych kohort pod raw/split SHA starego rejestru.

# Walidacja i zachowanie stanu

Dowody kontroli:
`artifacts/lesson12/checks-bafd3c608f9849a7ba677ef448c2860c/`.

| Sprawdzenie | Wynik |
| --- | --- |
| `python -B -m scripts.check_lesson12 --output <nowy>`: Ruff i test_lifecycle_quality + test_lifecycle_execution | 44 PASS, 0 skip, 29,77 s; JUnit i source-bound receipt |
| pytest test_serving + test_observability + test_prediction_properties | 88 PASS, 1 opcjonalny SKIP, 57,35 s |
| Różne wykonane testy | 132 PASS; opcjonalnego testu nowego obrazu Docker nie uruchamiano |
| Pełny demonstrator pięciu scenariuszy i dwa odczyty watchera | PASS |
| Wiarygodność kwalifikacji | Poprawny receipt przyjęty; zły SHA i stare źródła odrzucone |
| Notebooki, CSV, manifest, dvc.lock, uv.lock, pyproject.toml: SHA-256 przed/po | PASS, 14 plików, 0 różnic |
| Replay/model podczas ewaluacji | Hashe wejść porównane przed/po, bez zmian |

Pierwsza próba integracji wykryła zwracanie numeru wersji MLflow jako int
zamiast string; poprawiono normalizację tożsamości, bez zmiany progów.
Nieudane testy i późniejsze kwalifikacje zachowano. Po każdej zmianie
sprawdzanego kodu stary receipt staje się nieważny; nie sumujemy powtórek
testów jako nowych scenariuszy.

Ostrzeżenia deprecacji httpx/Starlette i MLflow/SQLAlchemy oraz informacja
MLflow o typach integer pozostają widoczne. Nie zmieniano zależności,
nie wyciszano ostrzeżeń i nie uruchamiano pełnego zestawu repozytorium.

# Pozostałe warunki projektu

Nowa fabryka CT używa kontraktu v1 i sprawdza pakiety przy starcie.
Jej kontenera nie budowano w tej lekcji. Zdalny staging, zielone CI,
aktualne skany/SBOM, długookresowe SLI/SLO i publikacja pozostają otwarte.
Nie wykonano stagingu Git, commita, pusha, operacji DVC ani akceptacji
znanych podatności. Stan security_accepted pozostaje false.

Microsoft RAG z oceną, tracingiem i zabezpieczeniami jest osobnym
rozszerzeniem sekcji 16 planu. Nie rozpoczęto go w tym etapie.
Dokumentacja zaliczeniowa nadal wymaga końcowej deklaracji poziomu,
spójnej mapy dowodów 0–14 i samodzielnej obrony przez autora.

# Nota o AI i źródła

Asystent AI pomógł przygotować kod, testy i dokumentację. Student powinien
samodzielnie sprawdzić, rozumieć i przedstawić cały przepływ oraz ograniczenia.
Źródła wymagań: przekazany opis zaliczenia i
[publiczny opis dryfu i kontrolowanego cyklu życia](../docs/LESSON12.pl.md).
Metryka AP: [sklearn](https://scikit-learn.org/stable/modules/generated/sklearn.metrics.average_precision_score.html).
Założenia estymacji: [NannyML/CBPE](https://nannyml.readthedocs.io/en/stable/how_it_works/performance_estimation.html).
Dane/licencja: [DATA_LICENSE.md](../DATA_LICENSE.md).
