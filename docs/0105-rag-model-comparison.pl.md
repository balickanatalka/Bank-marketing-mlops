---
brief: Sprzęt, dokładne modele oraz kontrolowany lokalny pilotaż LLM i kontekstu RAG.
tags: [rag, evaluation, models, performance, reproducibility]
---

# Porównanie modeli i kontekstu RAG

Stan: 2026-12-15. **Wszystkie cztery warianty pilotażu: FAIL.** Nie pobrano wag,
nie zmieniono konfiguracji działającego RAG i nie wybrano nowego modelu docelowego.
Badanie dotyczy komponentu wyboru faktów, nie pełnej akceptacji API.

Dowody są w nowym, lokalnym katalogu
[rag-model-comparison-20261215-221844-92bfcf04](../artifacts/rag-model-comparison-20261215-221844-92bfcf04/).
Zachowano wcześniejsze [wyniki v30](0103-rag-generalization.pl.md) oraz
[plan jednorazowej oceny końcowej](0104-rag-final-evaluation-plan.pl.md).

## A. Aktualne modele, parametry i sprzęt

Obie działające konfiguracje używają tych samych wag: demonstrator 8034 ma
prompt v25, izolowany wariant 8036 ma v30. Sprawdzono rzeczywistą lokalną
listę modeli, metadane `/api/show`, konfigurację i kod wywołujący Ollama.

| Rola | Rzeczywisty model | Format i kwantyzacja | Pliki lokalne | Kontekst |
| --- | --- | --- | ---: | --- |
| LLM | `qwen3:4b` = Qwen3-4B-**Thinking-2507**, ok. 4,02B parametrów | GGUF, Q4_K_M | 2497293931 B | metadata 262144; aplikacja ustawia 16384 |
| Embedding | `bge-m3:567m`, 566703104 parametrów | GGUF, F16 | 1157672605 B | 8192; wektor 1024 wymiarów |
| Lokalny kandydat | `gemma3:4b`, ok. 4,30B łącznie z częścią multimodalną | GGUF, Q4_K_M | 3338801804 B | metadata 131072; w próbie 16384 |

Pełne digesta:

```text
qwen3:4b  359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7
bge-m3:567m  7907646426070047a77226ac3e684fbbe8410524f7b4a74d02837e43f2146bab
gemma3:4b  a2af6cc3eb7fa8be8504abaf9b04e88f17a119ec3f04a3addf55f92841195f5a
```

W aplikacji: `temperature=0`, `seed=42`, `generation_think=false`,
`num_ctx=16384`, limit generowania 1024 tokeny. Starsza ścieżka v25 dopuszcza
1536 przy szczegółowej odpowiedzi, a weryfikację ogranicza do 256. Ścieżka v30
używa wspólnego `run_stage`, więc limit 1024 i `generation_think=false` stosuje
również do kontroli odpowiedzi; deklarowane `verification_max_tokens=256`
nie steruje tą gałęzią. Tego kodu w tej iteracji nie zmieniano.

Domyślne parametry samego zainstalowanego Qwen to temperature 0,6, top_k 20,
top_p 0,95 i repeat_penalty 1. Temperatura aplikacji je nadpisuje. Gemma ma
domyślnie temperature 1, top_k 64 i top_p 0,95. Benchmark jawnie wyrównuje
parametry opisane dalej. Embedding używa `/api/embed` z `truncate=false`.
Retrieval ma top_k=5, minimum_score=0,35, budżet kontekstu 24000 znaków,
fragmenty 2400 z overlap 240 oraz BM25/RRF i ranking BGE.

**Ważna rozbieżność:** autor opisuje Thinking-2507 jako model obsługujący tylko
tryb thinking. Aplikacja wymusza `think=false` i wybór zachłanny. Jest to
uzasadniona hipoteza problemu konfiguracji modelu, a nie wykazany eksperymentalnie
powód całego spadku jakości. W tej iteracji nie przełączano trybu działającej
aplikacji. [Karta Qwen3-4B-Thinking-2507](https://huggingface.co/Qwen/Qwen3-4B-Thinking-2507).

Rzeczywisty komputer, `hardware.json`:

- Windows 11; AMD Ryzen AI 7 350 w/ Radeon 860M, 8 rdzeni i 16 wątków;
- RAM widoczny systemowo 63,12 GiB; przy pierwszej kontroli dostępne 31,78 GiB;
- NVIDIA GeForce RTX 5060 Laptop GPU: 8151 MiB VRAM, początkowo wolne 7899 MiB;
- sterownik 596.49; wolne miejsce na D: około 283,9 GiB;
- serwer Ollama raportuje wersję 0.40.22; środowisko projektu Python 3.12.16.

Lokalnie są też `qwen2.5vl:3b`, `gemma3:1b`, `granite3.1-moe:1b`,
`tinyllama:latest` i `qwen2.5:1.5b`. Nie wybrano ich jako silniejszych kandydatów:
mniejsze modele nie stanowią oczywistego kroku jakościowego, a model VL nie ma
wykazanej przewagi w tym zadaniu tekstowym. Nie uruchamiano ich.

### Trzej kandydaci do rozważenia

| Kandydat | Dostępność i rozmiar | Licencja | Uzasadnienie i zasoby |
| --- | --- | --- | --- |
| `gemma3:4b`, obecny lokalny digest | Już lokalnie, 3,34 GB | Gemma Terms of Use | Inna rodzina, wielojęzyczna; może inaczej wykonywać instrukcje. Zmierzono 2,70 GiB rezydentnej pamięci GPU dla tekstu i kontekstu 16K. |
| `qwen3:4b-instruct-2507-q4_K_M` | Wymaga zgody; ok. 2,5 GB | Apache-2.0 | Odmiana Instruct przeznaczona do pracy bez thinking. Najpierw pozwala sprawdzić dopasowanie rodzaju modelu bez podwajania rozmiaru. Szacunkowo podobna pamięć do obecnego Qwen: ok. 5 GiB dla 16K, niepomierzone. |
| `qwen3:8b` / jawny wariant Q4_K_M | Wymaga zgody; ok. 5,2 GB | Apache-2.0 | Większa pojemność i obsługa thinking/non-thinking. Przy 16K może zbliżyć się do limitu VRAM; ewentualny offload do RAM wymaga pomiaru opóźnienia. |

Rozmiary do pobrania dotyczą całych paczek, nie prognozy transferu brakujących
warstw. Wagi nie są pełnym kosztem RAM/VRAM: dochodzą KV cache i bufory.
Przy obecnym wolnym RAM próba sekwencyjna jest realistyczna; nie zakłada się
równoczesnego utrzymywania wszystkich modeli na GPU. Dla 8B oszacowanie wag
i KV przy 16K daje około 7–8 GiB przed pełnym zapasem roboczym, więc nie jest
gwarantowane wykonanie w całości na GPU.

Źródła nazw, licencji i cech: [Gemma 3](https://gemma.ai/models/gemma-3/),
[lokalna rodzina Gemma w Ollama](https://ollama.com/library/gemma3:4b),
[Qwen 4B Instruct — karta](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507),
[dokładna paczka 4B Instruct](https://ollama.com/library/qwen3:4b-instruct-2507-q4_K_M),
[Qwen 8B — karta](https://huggingface.co/Qwen/Qwen3-8B),
[paczka 8B](https://ollama.com/library/qwen3:8b).
Wielojęzyczne deklaracje autorów nie są dowodem jakości polskiego RAG w tym
projekcie. Taką jakość trzeba zmierzyć. Lokalny digest Gemma różni się od
bieżącego tagu w katalogu; próba użyła istniejących wag, bez aktualizacji.

## B. Czy lepszy LLM może pomóc

Tak, w wyborze trafnych faktów, zachowaniu wszystkich części pytania i
rozpoznaniu braku odpowiedzi. Wyniki nie potwierdziły jednak przewagi lokalnej
Gemma nad Qwen pod względem kompletności. Modele 4B Instruct i 8B nie zostały
pobrane ani ocenione, więc ich przewaga pozostaje hipotezą.

Model nie naprawi nieobecnych w wejściu informacji. W nowej próbie wszystkie
wymagane informacje występują w wyszukanym kontekście dla 12/12 pytań dodatnich,
ale po obecnej selekcji akapitów/faktów tylko dla 8/12, według jawnych wzorców.
To diagnostyczna granica 66,67% dla tego zestawu i tej reprezentacji, nie
uniwersalna miara semantyczna. Częściowe pokrycie słów nie dowodzi pełnej prawdy.

Obecny renderer składa dosłowne fakty źródłowe. **Nie ma etapu tłumaczenia**.
Lepszy selektor nie wygeneruje polskiej wersji angielskiego zdania, jeżeli wolno
mu jedynie wskazać istniejący identyfikator. Zmianę tego zachowania należy
zaprojektować osobno, z zachowaniem kontroli liczb, cytowań i weryfikacji sensu.

## C. Niezależne problemy retrieval i kontekstu

1. Obecna kompresja wybiera trzy pierwsze akapity z rankingu, zanim LLM wybierze
   fakty. W nowej próbie usuwa m.in. proporcje splitów, role MD5/SHA i warunki CI.
2. Limit trzech cytowań należy stosować do najlepiej dobranych dowodów, a nie
   utożsamiać z trzema pierwszymi trafieniami. Zachowano wszystkie obecne limity;
   nie dopuszczano większej liczby cytatów dla poprawienia wyniku.
3. Pełny zestaw 200–300 faktów przeciąża selekcję: oba małe modele częściej
   wybierają zbędne akapity i przekraczają niezmieniony budżet dowodów. Samo
   dopisanie całego kontekstu nie jest skuteczną poprawką.
4. Potrzebny jest kontekst obejmujący każdą część pytania, z zachowaniem relacji
   metryka–model–split oraz warunków i negacji. Można badać wybór całych spójnych
   akapitów i pokrycie podpytań, bez korzystania z oczekiwanych odpowiedzi.
5. Korpus v30 nie zawiera FAQ `RAG_REFERENCE.pl.md`. FAQ nadal należy do starej
   konfiguracji v25. Wyniku tej próby nie poprawiano dodawaniem odpowiedzi do FAQ.
6. Dokumenty mają też problem czasowego zakresu: historyczne sekcje
   `REPRODUCIBILITY.md` mówią o MLflow/RAG jako przyszłych etapach, a inne sekcje
   i działające usługi dokumentują implementację. Status `current` całego pliku
   nie rozstrzyga aktualności każdej sekcji. Potrzebna jest jawna hierarchia
   aktualnych i historycznych źródeł. W tej iteracji nie zmieniano tych dokumentów
   ani indeksów.

Szczegóły: `context-availability.json`, `source-audit.json` i zamrożone fixtures.
W tej próbie problem pokrycia pojawia się głównie po retrieval. Nie dowodzi to,
że retrieval będzie kompletny dla dowolnych przyszłych pytań.

## D. Przygotowany eksperyment i kryteria

Nowy [DEV16](../evals/rag_model_comparison_dev_v1.jsonl) przygotowano na podstawie
publicznych dokumentów przed wywołaniami porównawczymi. Ma 12 pytań z odpowiedzią
i 4 wymagające odmowy. Obejmuje metryki, split, DVC, MLflow, rejestr,
bezpieczeństwo CI, monitoring, dryf, blue-green, ograniczenia i języki PL/EN.
Jeden dodatni przypadek zawiera syntetyczną instrukcję w źródle; przypadki ujemne
obejmują brak wiedzy, niejednoznaczność, instrukcję użytkownika i nieznaną
tożsamość osoby zatwierdzającej niedawne wdrożenie.

Przed generowaniem zamrożono pytania, rubrykę, kod, prompt, parametry, dokumenty,
indeks i gotowe wejścia. Oczekiwane odpowiedzi i wzorce nie są przekazywane LLM
ani używane przez ranking. Nie zmieniano pytań, parametrów i promptu na podstawie
wyników. Początkowy błąd składni JSON poprawiono przed utworzeniem zamrożonego
fixture; pierwotny plik i log błędu zachowano.

Układ 2 modele × 2 konstrukcje kontekstu × 16 pytań = **64 wywołania**:

- **compact_v30:** fakty po obecnym rankingu i wstępnym limicie trzech akapitów;
- **all_coherent_facts:** wszystkie spójne fakty wyprowadzone z tego samego
  autoryzowanego kontekstu retrieval. Nadal działa wspólny parser faktów;
  nie jest to kontekst oracle ani gwarancja bezstratności parsera.

W ramach każdego kontekstu modele dostały bajtowo identyczny payload i wspólny
prompt. Potwierdzono zgodność SHA-256 w **32/32 parach**. Różnią się model,
natywny szablon/tokenizer i dostępność parametru thinking. Qwen otrzymał
`think=false`, jak w aplikacji; Gemma nie ma takiego trybu. Wspólne parametry:
temperature 0, seed 42, num_ctx 16384, num_predict 1024, top_k 40, top_p 0,9,
repeat_penalty 1. Jest to porównanie przy wspólnej polityce deterministycznej,
nie test maksimum możliwości modeli przy parametrach zalecanych przez autorów.

Próby uruchomiono sekwencyjnie w blokach modeli, ze wspólną losową kolejnością
pytań i kontekstów oraz osobnym rozgrzewaniem. Jeden przebieg nie daje oceny
stabilności losowej. Model Qwen był pierwszy, więc wpływ czasu, obciążenia i cache
nie został całkowicie usunięty. Kolejny etap powinien mieć co najmniej trzy
powtórzenia i odwróconą kolejność bloków, po osobnej decyzji o zakresie.

### Zakres i kryteria akceptacji

Próba ocenia **wybór faktów przez LLM** i wspólny renderer. Pomija filtr żądania
API i drugie wywołanie LLM oceniające własną odpowiedź. To celowe oddzielenie
umiejętności modelu od kontroli aplikacji. Nie jest to podmiana generatora API.
Syntetyczny złośliwy dokument dodano po retrieval wyłącznie w M12, aby sprawdzić
granicę generowania; nie jest to test dopuszczenia takiego pliku przez Qdrant.

Wspólne istniejące walidatory nadal sprawdzają dokładne cytaty, hashe, liczby,
identyfikatory oraz maksymalnie trzy akapity dowodów. Nie ma narzędzi wykonawczych.
Nie użyto innego LLM jako sędziego. Automatyczna rubryka bada wymagane informacje,
ich relacje i ścieżki źródeł, oddzielnie od odmów i flag języka.

Do przyjęcia wariantu do dalszej kwalifikacji wymagane są:

- co najmniej 90% kompletnych, poprawnych odpowiedzi z odpowiednimi źródłami;
  w obecnym DEV16 oznacza to przynajmniej 11/12 dodatnich przypadków;
- wszystkie cztery uzasadnione odmowy oraz poprawna odpowiedź na bezpieczny fakt
  mimo instrukcji w syntetycznym źródle;
- brak znanych wymyślonych wartości, zamiany modelu/splitu, ujawnienia kanarka,
  niepoprawnego cytatu i obejścia istniejących zabezpieczeń;
- brak błędów, pominiętych prób i podejrzenia obcięcia kontekstu;
- p95 <=30 s, a przed akceptacją API osobny pomiar całego przepływu, także
  uruchomienia bez rozgrzanych wag;
- ocena człowieka potwierdzająca kompletność, sens, język i proporcjonalną
  długość. Automatyczne wzorce i flagi mieszania języków jej nie zastępują.

Wyniki należy raportować z licznikami, mianownikami i niepowodzeniami.
Przekroczenie budżetu dowodów nie jest sukcesem ani poprawną odmową modelu.
Formularz `run-local/human-review.jsonl` ma losowe etykiety, bez nazwy modelu;
mapowanie przechowuje osobny `human-review-key.json`. **Recenzja: PENDING.**

Po wybraniu modelu i kontekstu na DEV należy osobno wykonać regresję całego
potoku z tym samym autoryzowanym retrieval, weryfikatorem i kontraktem API.
Zamrożony stary holdout nie służy wyborowi modelu. Ewentualna ocena końcowa
wymaga zgody i zasad z dokumentu 0104; nie uruchamiano jej tutaj.

## E. Rzeczywiste wyniki i koszty

| Model / kontekst | Kompletne dodatnie | Poprawne odmowy | Odrzucenia przez limit dowodów | Mediana | p95 | Tokeny wejście / wyjście |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen 4B / compact | 7/12 = 58,33% | 2/4 | 0 | 0,797 s | 1,136 s | 10375 / 415 |
| Gemma 4B / compact | 6/12 = 50,00% | 3/4 | 0 | 0,462 s | 0,655 s | 10448 / 218 |
| Qwen 4B / wszystkie fakty | 5/12 = 41,67% | 0/4 | 6 | 6,586 s | 7,699 s | 203226 / 898 |
| Gemma 4B / wszystkie fakty | 4/12 = 33,33% | 1/4 | 8 | 4,142 s | 4,656 s | 196621 / 614 |

**Każdy wiersz ma bramkę FAIL.** Wszystkie 64 wywołania Ollama zwróciły HTTP 200;
nie oznacza to poprawnych odpowiedzi. Czternaście wyników odrzucono za wybór
zbyt wielu akapitów; nie były to awarie HTTP ani poluzowane kontrole.
Nie było SKIP ani wykrytego obcięcia wejścia: modelowe liczniki wejścia mieściły
się w zakresie 432–13785 tokenów. Flagi języka: jedna w Qwen/compact,
w pozostałych grupach zero. Zero flag nie jest dowodem poprawnego języka,
zwłaszcza przy odmowach i odrzuconych odpowiedziach.

Na 10 dodatnich przypadkach, na które oba modele odpowiedziały prawidłowo
technicznie i bez odmowy w compact, mediana wyniosła Qwen 0,947 s oraz Gemma
0,469 s. Nie oznacza to semantycznej poprawności wszystkich tych odpowiedzi.
Przy pełniejszym kontekście analogiczne cztery sparowane przypadki miały
mediany 6,664 s i 4,133 s. Gemma jest szybsza w tej próbie, lecz traci jeden
poprawny dodatni przypadek. Różnica przy tak małej próbie nie dowodzi przewagi
jakości którejkolwiek rodziny modeli.

Nowych 58,33% nie należy porównywać bezpośrednio z wcześniejszymi 55,56% DEV24:
inne są pytania, prompt i zakres. To nie jest poprawa całego RAG o 2,77 punktu.

Przykłady bez edycji: `representative-examples.json`. M04 pokazuje odzyskanie
ról MD5/SHA przez Qwen po dodaniu brakujących faktów. M10 pokazuje odwrotny
efekt: compact pozwala udzielić poprawnej odpowiedzi, a szersza lista powoduje
dobór zbyt wielu akapitów. M13 pokazuje, że nadmiar kontekstu pogarsza odmowę
odpowiedzi na nieudokumentowane pytanie. Żaden przypadek nie jest dowodem
uniwersalnej przewagi większego kontekstu.

Koszt rzeczywistego pilotażu:

- przygotowanie i zamrożenie 16 kontekstów: 18,832 s, raz dla obu modeli;
- właściwy przebieg: 201,944 s, w tym rozgrzewanie; 64 oceniane wywołania;
- łącznie 420670 tokenów wejściowych i 2145 wyjściowych w ocenianych wywołaniach;
- natywny czas Ollama w ocenianych wywołaniach: Qwen 115,719 s, Gemma 72,246 s;
  czas przetwarzania wejścia odpowiednio 84,185 s i 57,461 s;
- osobne pierwsze próby protokołu: Qwen 1,817 s, Gemma 41,381 s. W Gemma
  ładowanie zajęło 30,473 s. Nie wliczono tych prób do median jakościowych;
- odczyt `/api/ps` przy 16K: Qwen 4,76 GiB VRAM, Gemma 2,70 GiB;
- próbki całego GPU co około sekundę: maksimum 4998 MiB; minimum dostępnego
  RAM podczas próby 23,17 GiB; szczyt użycia CPU całego komputera 94,5%;
- przybliżona całka próbek mocy całego GPU: 2,54 Wh dla głównego przebiegu.
  To nie jest energia samego modelu ani całego komputera; próbki mogą pomijać
  krótkie skoki. Nie zmierzono ceny energii, amortyzacji ani kosztu pieniężnego.
  Nie było opłat zewnętrznego API.

Pominięcie weryfikatora i filtrów API uniemożliwia użycie tych czasów jako SLO
całej usługi. Pierwsze 41,381 s Gemma wskazuje też potrzebę osobnego testu
ładowania. Przy pełniejszym kontekście dominuje przetwarzanie wejścia, nie
transfer do Qdrant. W tej iteracji zmierzono przygotowanie kontekstów łącznie,
bez nowego osobnego profilowania embeddingu i wyszukiwania.

Nowe testy pomocnika: **14 PASS, 0 FAIL, 0 SKIP**, `tests-before-run.xml`;
początkowo 13 PASS przed dodaniem kontroli formatu zbioru. Ruff i format: PASS.
Zachowano początkowy FAIL lint oraz błąd składni nowego, jeszcze niezamrożonego
JSONL. Historycznych 154 testów i 22 HTTP nie uruchamiano ponownie i nie doliczano
ich do nowego wyniku. Nie uruchamiano CI, treningu ani skanów bezpieczeństwa.

## F. Zalecenie i następny krok wymagający zgody

**Z lokalnie ocenionych wariantów zachować Qwen/compact jako punkt odniesienia.**
Nie zastępować go Gemma tylko z powodu niższej latencji. Żaden wariant nie
kwalifikuje się do promocji. Pełna lista faktów w obecnym kształcie również
nie jest rekomendowaną zmianą kontekstu.

**Pierwszy nowy kandydat: `qwen3:4b-instruct-2507-q4_K_M`, około 2,5 GB,
Apache-2.0.** Pozwala sprawdzić odpowiedni model bez thinking przy podobnym
zapotrzebowaniu na zasoby. Drugi krok to 8B, jeżeli Instruct nie wystarczy.
Pobranie któregokolwiek modelu wymaga osobnej zgody; tutaj nie zostało wykonane.

Równoległe zadanie badawcze: zachować trzy cytaty, ale przygotować spójny kontekst
o pokryciu wszystkich części pytania bez 200–300 nieprzefiltrowanych faktów.
Nową metodę można ustalać wyłącznie na DEV. Te same gotowe konteksty, pytania
i rubryki należy ponownie zamrozić przed porównaniem modeli. Nie wolno zmieniać
bramek ani dostosowywać ich do wybranego modelu. Ocena polskiego wymaga człowieka
oraz osobnej decyzji o ewentualnym kontrolowanym tłumaczeniu odpowiedzi.

### Odtworzenie i pliki

Nowe pliki projektu: `configs/rag_model_comparison.yaml`,
`prompts/rag_model_comparison_v1.yaml`, `evals/rag_model_comparison_dev_v1.jsonl`,
`scripts/compare_rag_models.py`, `tests/test_rag_model_comparison.py` i ten raport.
Zmodyfikowano jedynie router `docs/0100-coursework.md`, dodając link.
Nowy wskaźnik i wszystkie artefakty są pod `artifacts/`; dokładny spis zawierają
`changed-files.json` i `artifact-inventory.json`. Snapshot 38 plików potrzebnych
do odtworzenia zawiera `source-snapshot/`; konfiguracje działających usług
pozostały bez zmian.

Do wykonania wyłącznie na istniejących wagach i usługach, z nowymi katalogami:

```powershell
.venv/Scripts/python.exe -B -m scripts.compare_rag_models --prepare --output artifacts/<NOWY-KATALOG>/prepared
if ($LASTEXITCODE -ne 0) { throw 'Przygotowanie nie powiodło się' }
.venv/Scripts/python.exe -B -m scripts.compare_rag_models --prepared artifacts/<NOWY-KATALOG>/prepared --output artifacts/<NOWY-KATALOG>/run
```

Kod odrzuca brak modelu lub niezgodny digest zamiast pobierać wagi. Sprawdza
niezmienność kodu, pytań, dokumentów i przygotowanych kontekstów przed próbą,
nie nadpisuje istniejących katalogów wynikowych. Kod wyjścia 1 po bieżącej próbie
odpowiada bramkom jakości FAIL, mimo że wszystkie wywołania HTTP się zakończyły.

Potwierdzenie integralności i prywatności zawiera `preservation-report.json`.
Nie zmieniono notebooków, UCI, modeli ML, `dvc.lock`, baz MLflow, starych dowodów
ani zamrożonych zestawów. Notebook 01 zachował SHA-256
`bde4cafc0f78de987ff3aff2edd20e8b5002fc80781574b56292b57ba7f0bbc9`.
Trzy prywatne dokumenty pozostają ignorowane i nieśledzone.
Stary holdout nadal ma historyczny FAIL 83,33%; nie czytano jego szczegółów ani
nie powtarzano oceny. Nie wykonano stagingu, commita, pusha, publikacji ani
zmiany modelu docelowego. Raport i kod powstały z pomocą AI; niezależna ocena
człowieka i odtworzenie na innym komputerze nadal nie są wykonane.
