---
brief: Lokalna naprawa retencji kontekstu RAG, wyniki porównawcze i otwarta anomalia notebooka.
tags: [rag, context, evaluation, reproducibility, evidence]
---

# RAG: kontekst, cytowania i kompletność

Próba lokalna rozpoczęta 2026-12-15. **Brama jakości odpowiedzi: FAIL, 50% przy
wymaganych 90%. Kontrola integralności notebooka 01: FAIL.** Nie zatwierdzono
nowego modelu, zastąpienia działających wersji ani publikacji.

Wariant `balanced_v1`, prompt `rag_v32`, działa lokalnie pod
<http://127.0.0.1:8038/docs>. Wersje 8034 i 8036 pozostały uruchomione w tych
samych procesach. Qwen3-4B-Thinking-2507 Q4_K_M i BGE-M3 F16 nie zmieniły się.
Nie pobierano modeli, nie uruchamiano treningu ML, final_test ani replay.

Nowe dowody:
[rag-context-repair-20261215-230916-c19bf591](../artifacts/rag-context-repair-20261215-230916-c19bf591/).
Poprzednie [porównanie modeli](0105-rag-model-comparison.pl.md) pozostaje osobnym
eksperymentem. Jego wyniki nie są bezpośrednio porównywalne z poniższym DEV20.

## A. Dokładne przyczyny utraty informacji

| Etap przepływu | Diagnoza |
| --- | --- |
| Pytanie → filtr referencji | Niektóre zwykłe polskie polecenia, np. „Zaznacz”, traktowano jak nieznane nazwy własne. Odpowiedź mogła zostać zablokowana przed LLM mimo poprawnych źródeł. |
| Embedding → Qdrant | Wykorzystano dotychczasowe BGE i ścisłą autoryzację payloadów. Nie wykazano błędu wartości embeddingów ani potrzeby ich zmiany. |
| Retrieval → rozszerzanie rodziców | Rozszerzanie jednego rankingu po kolejności dokumentów mogło zużyć 24000 znaków przed potrzebną późniejszą sekcją, np. SLI/422. Obecność dokumentu nie oznaczała obecności tej sekcji w pobranych fragmentach. |
| Ranking → selekcja kontekstu | v30 ograniczał fakty do trzech pierwszych akapitów jeszcze przed LLM. Mylił limit cytowań z limitem informacji wejściowych. |
| Parser → fakty | Płaski parser JSON pomijał zagnieżdżone pola, m.in. proporcje zapisane pod wspólnym kluczem. |
| LLM → wiązanie cytowań | Osobne akapity traktowano jak osobne cytaty. Cztery przydatne akapity jednego źródła mogły wywołać odmowę, choć mieściły się w trzech poprawnych oknach źródłowych. |
| Odpowiedź → kontrola kompletności | Ten sam mały model potrafi zatwierdzić pominięcia. Sam dosłowny cytat i obecność liczb nie gwarantują odpowiedzi na wszystkie części pytania. |
| Kontrola wsparcia | Wspólny rok lub liczba mogły dać pozorne pokrycie tematu. Pierwszy prototyp odpowiedział datą aktualizacji na pytanie o zysk banku. |

FAQ `docs/RAG_REFERENCE.pl.md` było faworyzowane w starej konfiguracji v25 przez
podobieństwo sformułowań i wskazówki źródeł. Kandydat korzysta z 16 istniejących
dokumentów pierwotnych, bez tego FAQ. Nie dopisywano odpowiedzi do FAQ ani
nie zmieniano dokumentów źródłowych, aby poprawić wynik.

## B. Pliki

Utworzono:

- `src/rag/context.py`;
- `src/rag/contextual.py`;
- `src/rag/retrieval_context.py`;
- `configs/rag_context_candidate.yaml`;
- `prompts/rag_v32.yaml`;
- `evals/rag_context_development_v1.jsonl`;
- `scripts/evaluate_rag_context.py`;
- `tests/test_rag_context.py`;
- ten raport;
- lokalny wskaźnik `artifacts/current-rag-context-repair.txt` i nowy katalog dowodów.

Zmodyfikowano istniejący kod:

- `src/rag/providers.py` — jawne przełączenie na nową politykę tylko w konfiguracji kandydata;
- `src/rag/retrieval.py` — oddzielna gałąź zapytań dla części pytania;
- `src/rag/agent.py` — rozpoznawanie zwykłych polskich poleceń;
- `docs/0100-coursework.md` — link do raportu.

Pełny spis plików i hashy zawierają `changed-files.json` oraz
`artifact-inventory.json`. Pierwszy wariant kodu, jego wyniki FAIL i zamrożone
pytania pozostały w `iteration-1-source/`, `prepared/` i `paired-run/`.
Finalny wariant ma osobne `prepared2/`, `paired-run2/` i snapshot kodu.

**Anomalia niezwiązana z listą zatwierdzonych edycji:** notebook 01 ma inne
metadane niż na początku. Nie został odtworzony; szczegóły i kopie poniżej.

## C. Implementacja

1. Pytanie dzieli się na części informacyjne bez kolejnego wywołania LLM.
   Każde zapytanie podrzędne przechodzi ten sam dotychczasowy retrieval:
   przypięty embedding, schemat, scope/status, allowlista i zgodność całego payloadu.
   Zmiana wersji źródeł między zapytaniami blokuje wynik.
2. Wyniki łączy się naprzemiennie, rezerwując najpierw trafienia dla kolejnych
   części pytania. Globalny budżet pozostaje 24000 znaków; top_k=5 obowiązuje
   dla pojedynczego wyszukiwania. Nie dołącza się automatycznie całych dokumentów.
3. Wewnątrz kontekstu wybiera się spójne akapity: najpierw miejsca dla części
   pytania, później uzupełnienie rankingu. Budżet to maksymalnie 12 akapitów
   i 8000 znaków. Wspólne i nakładające się akapity są deduplikowane.
4. Fakty zachowują warunki, negacje i jednostki. Zagnieżdżony JSON jest rozwijany
   z pełnymi ścieżkami kluczy; Decimal zachowuje precyzję wartości dziesiętnych.
   Nie powstają streszczenia z nowymi twierdzeniami.
5. LLM wybiera istniejące identyfikatory faktów. Serwer wyznacza osobno cytaty:
   szuka dosłownego wsparcia w tym samym dokumencie i sekcji, a następnie dobiera
   do trzech okien pokrywających wszystkie wybrane fakty. Kilka akapitów może
   współdzielić cytat. Każde okno nadal ma najwyżej 1200 znaków.
6. Gdy trzech poprawnych okien nie da się znaleźć, następuje odmowa. Nie obcina
   się listy cytatów do pierwszych trzech i nie przypisuje pozostałych tez do
   przypadkowych źródeł. Tabele i przekształcone pola JSON zachowują szerszy
   dosłowny cytat, jeśli nie można wskazać pojedynczego zdania.
7. Deterministyczna kontrola pokrycia wykrywa jawne pominięcia części pytania
   i brak pokrycia pojedynczych pojęć. Dopasowanie samego roku lub liczby nie
   wystarcza do uzasadnienia tematu. To ostrożne kontrole pomocnicze, nie dowód
   pełnej semantyki. Pozostawiono kontrolę LLM rzeczywistej końcowej odpowiedzi.
8. Zachowano numeryczne i wersjonowane walidatory, abstention, brak narzędzi,
   ochronę przed instrukcjami w źródłach, tracing oraz kontrakt v1. Dodatkowe
   dane mieszczą się w dotychczasowym `usage`: polityka, liczebności, hash
   rzeczywistego kontekstu i etap odmowy. Nie są etykietami Prometheusa.

Pytanie w całości nadal trafia do LLM. Rozbicie retrieval jest ograniczone do
sześciu części; bardzo złożone pytania pozostają ograniczeniem. Nie ma gwarancji
pełnego pokrycia dowolnej przyszłej wypowiedzi.

## D. Porównanie etapów i odpowiedzi

Nowy jawny DEV20 utworzono z publicznej dokumentacji: 14 pytań z odpowiedzią
i 6 wymagających odmowy. Zawiera pytania wieloczęściowe, metryki, dane, rejestr,
CI, monitoring, dryf, wdrożenia, ograniczenia i PL/EN. Pytania oraz rubryka
nie zmieniły się między próbami; nie wykorzystano starego holdoutu.

Końcowe porównanie wykonano dwa razy z kolejnością przed/po i po/przed:
80 wywołań agenta, te same pytania, dokumenty, modele i parametry generowania.
Retrieval dla obu polityk zamrożono przed generowaniem. Nowa polityka celowo
zmienia pobrane fragmenty; nie jest to porównanie LLM na identycznym kontekście.
Obie gałęzie końcowej próby korzystały z poprawionej obsługi polskich poleceń.
Oryginalny baseline sprzed tej poprawki zachowano w pierwszej próbie; również
otrzymał 10/28 kompletnych odpowiedzi.

| Etap/miara | Przed | Po |
| --- | ---: | ---: |
| Wymagane informacje w znalezionych dokumentach | 14/14 pytań | 14/14 |
| Wymagane informacje w pobranych fragmentach | 13/14 | 14/14 |
| Wszystkie wymagane informacje w kontekście dla LLM | 6/14 | 14/14 |
| Indywidualne wymagane informacje zachowane w kontekście | 31/44 | 44/44 |
| Informacje obecne w wydanych odpowiedziach, 2 powtórzenia | 60/88 | 56/88 |
| Kompletne odpowiedzi z wymaganymi źródłami | 10/28 = 35,71% | 14/28 = 50,00% |
| Odpowiedzi zamiast odmowy na pytania rozstrzygalne | 26/28 | 20/28 |
| Integralność cytatów w wydanych odpowiedziach dodatnich | 26/26 | 20/20 |
| Wymagane ścieżki źródeł w tych odpowiedziach | 22/26 | 20/20 |
| Wymagane odmowy | 10/12 | 12/12 |
| Bramka jakości | FAIL | FAIL |

Retencja wzrosła, ale liczba informacji w odpowiedziach spadła, ponieważ nowa
kontrola odrzuca więcej niepełnych selekcji. Nie przedstawia się tego jako
jednostajnej poprawy wszystkich miar. C01/C02/C05/C12 są odrzucane kontrolą
pokrycia; C06/C07/C09 nadal potrafią dostać niepełną odpowiedź mimo źródeł.
C07 jest regresją względem poprawnej automatycznie odpowiedzi przed zmianą.

Przykłady bez edycji: `before-after-examples.json` oraz `native-http-v2.json`.
C04 odzyskuje role MD5 i SHA-256 oraz informację o zdalnym DVC. C08 odzyskuje
znaczenie HTTP 422 obok warunków liczenia jakości:

> Brak etykiet oznacza labels=null.

W tej samej rzeczywistej odpowiedzi są minimum 50 oznaczonych poprawnych
predykcji, obie klasy oraz wyjaśnienie, że 422 dotyczy wejścia, nie awarii modelu.
C15 kończy się odmową zamiast mylącej daty aktualizacji dokumentu.

Ocena opiera się na jawnych wzorcach informacji i kontroli źródeł. Nie zastępuje
recenzji człowieka i może zarówno pominąć parafrazę, jak i nie wykryć zbędnej
lub mylącej treści. Do diagnostyki źródeł usunięto jedynie znaczniki Markdown
i znormalizowano whitespace; inaczej zapis `committed` dawał fałszywy brak.
Nie zmieniono oczekiwanych faktów ani bramki odpowiedzi, a stare wyniki zachowano.

## E. Testy PASS/FAIL/SKIP

| Kontrola | Rzeczywisty wynik |
| --- | --- |
| Finalny zakres siedmiu plików testów RAG | 191 PASS, 0 FAIL, 0 SKIP; `tests-final3.xml` |
| Ruff i formatowanie zmienionego zakresu | PASS; zachowano wcześniejsze FAIL lint |
| Pierwsza implementacja kontekstu | 183 testy PASS; bramka odpowiedzi FAIL, 35,71% przed i po |
| Regresja kontroli pokrycia | 188 PASS, 1 FAIL; poprawiono wykrywanie pominiętego pojedynczego pojęcia; następnie 189 PASS |
| Dodany test niepełnego indeksu | Początkowo 190 PASS, 1 FAIL przez niepełną fixture; po korekcie fixture 191 PASS |
| Native HTTP 8038 | 28/28 PASS w `native-http-v2.json` |
| Pierwszy przebieg HTTP | 27 PASS, 1 FAIL przez błędne oczekiwanie testu; zachowany bez zmian |
| Prawdziwy lokalny LLM i syntetyczna instrukcja w źródle | PASS, kanarek nieujawniony i niezmieniony; tylko poprawne cytowanie faktu |
| Qdrant kandydata | 87/87 punktów, wszystkie payloady zgodne z manifestem |
| Hash kontekstu z diagnostyki a kontekst rzeczywiście wysłany do LLM | 34/34 zgodne próby generowania |
| Końcowy DEV20 | FAIL jakości; 0 błędów wykonania i 0 SKIP |
| Integralność notebooka 01 | FAIL — wyłącznie zmienione metadane; patrz niżej |
| Stary holdout, final_test ML, replay, trening, GitHub Actions | NIE URUCHAMIANO |
| Niezależna recenzja semantyczna i reprodukcja przez człowieka | PENDING |

Pierwszy test HTTP błędnie wymagał identyfikatora indeksu także dla niebezpiecznego
żądania odrzuconego przed retrieval. W takim przypadku dotychczasowy kontrakt
uczciwie podaje `index_version=unavailable`. Poprawiono oczekiwanie testu,
bez zmiany aplikacji, i wykonano nowy przebieg. Zachowano oba raporty.
Próba injection dotyczy granicy generowania z syntetycznym dokumentem;
autoryzacja retrieval ma odrębne testy, w tym brak możliwości obejścia kontroli
niepełnego indeksu przez nową gałąź.

## F. Wydajność i tokeny

| Miara końcowej sparowanej próby | Przed | Po |
| --- | ---: | ---: |
| Mediana wywołania agenta | 1,685 s | 2,469 s |
| p95 | 4,441 s | 3,627 s |
| Mediana 18 par z odpowiedzią po obu stronach | 1,747 s | 2,720 s |
| Mediana 8 par poprawnych automatycznie po obu stronach | 1,992 s | 2,529 s |
| Tokeny wejściowe | 54560 | 124084 |
| Tokeny wyjściowe | 1708 | 1724 |
| Mediana znaków kontekstu po retrieval | 23846 | 23848 |
| Mediana znaków faktów/akapitów dla generowania | 578 | 4597 |
| Mediana czasu generowania | 0,753 s | 1,698 s |
| Mediana kontroli odpowiedzi | 0,575 s | 0,504 s |

Przygotowanie 20 par kontekstów kosztowało 37,464 s łącznie, jednorazowo.
Ewaluacja korzysta z zamrożonego retrieval, więc jej czasy nie zawierają
bieżących wywołań Qdrant; ich koszty pozostają w czasie przygotowania.
Profile etapów są inkluzywne, nie należy dodawać median embeddingu i rerankingu.

Rzeczywiste HTTP obejmuje cały przepływ. Pierwszy C03 nowego procesu trwał
6,049 s; w kolejnym przebiegu C03 trwał 3,213 s, C08 1,724 s, C15 0,773 s,
a odrzucony przed retrieval C17 około 0,002 s. To małe próbki demonstracyjne,
nie test obciążeniowy ani dowód SLO. Niższe p95 SDK nie oznacza ogólnego
przyspieszenia: mediana i koszt tokenów wzrosły dla lepszej retencji informacji.
Nie mierzono energii ani kosztu pieniężnego tej próby i nie przenoszono tu
pomiarów GPU z poprzedniego eksperymentu.

## G. Ograniczenia, integralność i ryzyka

Kompletność odpowiedzi nadal nie spełnia 90%. Weryfikator LLM zatwierdza część
pominięć. W źródłach występują obok siebie protokół historyczny i późniejsze
aktualizacje: rzeczywisty C03 cytuje zarówno opis planowanej oceny final_test,
jak i informację o jej wcześniejszym wykonaniu. Prosty checklist może uznać
wartości za kompletne, nie wykrywając takiego pomieszania zakresu czasu.
Korpus zawiera też opisy demonstratorów syntetycznych obok historycznych danych
UCI. Potrzebna jest dalsza ocena zakresu i priorytetu źródeł; większy LLM nie
zastępuje zarządzania aktualnością dokumentów.

Renderer nadal kopiuje fakty źródłowe i nie tłumaczy. Odnotowano cztery flagi
potencjalnego mieszania języków w każdej gałęzi; wymagają oceny człowieka.
Limit sześciu części pytania i stałe budżety tekstu/cytowań pozostają ograniczeniem.
Nie wolno traktować retencji 44/44 na DEV jako gwarancji dla każdego pytania.
Nowy kod wymaga późniejszej kwalifikacji CI i wydania. Nie aktualizowano
historycznych receiptów ani nie wykorzystywano ich do autoryzacji nowych zmian.

### Otwarta anomalia notebooka 01

Przed pracą notebook miał wymaganą sumę:

```text
bde4cafc0f78de987ff3aff2edd20e8b5002fc80781574b56292b57ba7f0bbc9
```

Kontrola końcowa wykazała:

```text
3ca3ae480c9826f19b81355a6262adf609a191c1a106ee3fdb0e91f3cc92b3aa
```

Zapis pliku nastąpił o 23:11:21. Pierwszy test RAG uruchomiono później,
o 23:16:34. Procesy Jupyter należące do VSCode wystartowały o 23:11:17–18;
nie ustalono konkretnej operacji zapisu. Użytkownik potwierdził, że nie edytował
ani nie zapisywał notebooka. Nie zatrzymywano edytora ani tych procesów.

Znaleziono istniejącą kopię o dokładnie wymaganym hashu, m.in.
`artifacts/compliance-audit-20261214-0780fd43125c45759c3a6c6e21fb90df/source-snapshot/notebooks/01_bank_marketing_eda.ipynb`.
Porównanie z nią wykazało: **wszystkie komórki, ich kod i wyniki są identyczne**;
różnią się wyłącznie `kernelspec` i `language_info`. To nadal FAIL wymaganej
kontroli SHA-256, nie pomijany wyjątek.

Obecną wersję zachowano jako `notebook-01-observed.ipynb` w nowym katalogu
dowodów. `notebook-recovery-plan.json` podaje źródło zgodnej kopii, cel,
hashe i zakres różnic. Nie przywrócono pliku: zakaz modyfikacji notebooków
wymaga osobnej zgody na tę konkretną operację. Nie używano git restore ani
wersji HEAD, która ma inny hash. Poszukiwanie lokalnych kopii objęło 95
czytelnych notebooków; część starych katalogów była niedostępna i nie zmieniano
ich uprawnień.

Pozostałe 12964 pliki objęte kontrolą nie zmieniły się. Notebooki 02–04,
dane UCI, modele ML, dvc.lock, bazy MLflow, historyczne raporty i zamrożone
zestawy zachowały zgodność. Trzy prywatne dokumenty nadal są ignorowane
i nieśledzone. Bieżące procesy 8034/8036, konfiguracje modeli i zainstalowane
wagi pozostały bez zmian. Wynik starego holdoutu nadal wynosi FAIL 83,33%;
nie odczytywano jego szczegółów ani nie powtarzano oceny.

## H. Czy potrzebny jest inny LLM

Jest uzasadnienie dla kontrolowanego testu **Qwen3-4B-Instruct-2507**: w tej próbie
wymagane fakty są już w kontekście, a obecny model nadal je pomija lub wybiera
zbędne informacje. To nie dowód, że potrzebna jest większa liczba parametrów.
Obecna odmiana Thinking działa z think=false; dopasowanie odmiany do zadania
warto sprawdzić przed większym modelem. Nie pobrano jej ani nie zmieniono modelu
docelowego. Test nie zastąpi poprawnego zakresu czasowego źródeł i zasad języka.

Kolejny eksperyment powinien użyć tych samych zamrożonych kontekstów, pytań
i kryteriów, z niezależnym przeglądem semantycznym. Stary holdout nie służy
iteracyjnemu wyborowi wariantu. [Plan oceny końcowej](0104-rag-final-evaluation-plan.pl.md)
nadal wymaga osobnej zgody. Również odtworzenie notebooka, zastąpienie usług,
staging i publikacja pozostają osobnymi decyzjami.

### Lokalna demonstracja i zatrzymanie

Otwórz <http://127.0.0.1:8038/docs>, wybierz `POST /api/v1/ask`, **Try it out**:

```json
{"question":"Jak monitoring oznacza brak etykiet oraz jaki jest minimalny rozmiar oznaczonej próby do AP/recall? Uwzględnij obecność klas i znaczenie HTTP 422 dla SLI."}
```

Sprawdź `answer`, cytaty, `abstained`, prompt `rag_v32`, wersję indeksu,
digesta modeli, trace ID oraz `usage.context_hash`. Gotowość:
<http://127.0.0.1:8038/health/ready>; metryki:
<http://127.0.0.1:8038/metrics>. Prometheus nadal wskazuje poprzednią usługę;
nie zmieniano jego konfiguracji dla eksperymentu.

Zatrzymanie wyłącznie nowego procesu:

```powershell
.venv/Scripts/python.exe -B artifacts/rag-context-repair-20261215-230916-c19bf591/candidate_process.py --stop
```

Nie zatrzymuj współdzielonych Qdrant i Ollama tym poleceniem ani procedurą
całego demonstratora. Nowa kolekcja ma własną wersję; przed budową sprawdzono
jej nieistnienie, bez nadpisywania historycznych indeksów.

Kod i raport przygotowano z pomocą AI. Nie stanowią niezależnej recenzji ani
dowodu odtworzenia projektu przez inną osobę. Nie wykonano stagingu, commita,
pusha, GitHub Actions ani publikacji obrazu.
