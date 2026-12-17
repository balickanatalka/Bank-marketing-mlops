---
title: Lokalny asystent dokumentacji — karta i odtworzenie
updated: 2026-12-15
---

# Przeznaczenie

Asystent pomaga studentowi lub analitykowi znaleźć fragment dokumentacji Bank
Marketing. Zwraca cytaty i odsyłacze, nie podejmuje decyzji o klientach ani modelach.
To osobny proces; awaria Ollama/Qdrant nie zmienia API predykcji ML.
Rozszerzenie jest eksperymentalne. Wynik ewaluacji nie oznacza gotowości na ocenę 5,0.

## Wagi i komponenty

| Rola | Przypięte wagi | Rozmiar plików w lokalnym Ollama | Licencja |
| --- | --- | ---: | --- |
| Embeddings | `bge-m3:567m` | 1 157 672 605 B | MIT |
| Generacja | `qwen3:4b` | 2 497 293 931 B | Apache-2.0 |

Pełne digesta manifestów zapisano w `configs/rag.yaml`; przy indeksowaniu i generacji
są porównywane z `/api/tags`. Podmiana lokalnego tagu powoduje odmowę działania.
Rozmiar plików nie jest zapotrzebowaniem na RAM/VRAM.

Źródła i licencje wag: [BAAI BGE-M3](https://huggingface.co/BAAI/bge-m3),
[Ollama BGE-M3](https://ollama.com/library/bge-m3),
[Qwen 3 4B](https://ollama.com/library/qwen3:4b).
Wcześniejszy Qwen2.5 1.5B (986 061 892 B, Apache-2.0) pozostaje opisany
w historycznych wynikach v1/v2; nie jest automatycznym fallbackiem bieżącej usługi.
BGE-M3 obsługuje wiele języków; ten projekt wykorzystuje jego gęste embeddings,
bez treningu wag na dokumentach projektu.

Microsoft Agent Framework Core 1.26.0 i adapter Ollama 1.0.0b261112: MIT.
Qdrant Client 1.20.0 i serwer Qdrant 1.20.0: Apache-2.0.
Wersje Pythona i zależności przechodnich określają `.python-version` i `uv.lock`.
Instalacja używa opcjonalnego profilu `rag`; podstawowy obraz ML nie instaluje
SDK RAG. Dokumentacja integracji:
[Microsoft](https://learn.microsoft.com/en-us/agent-framework/integrations/by-component/model-providers/ollama),
[wydanie Core 1.26.0](https://github.com/microsoft/agent-framework/releases/tag/python-1.26.0),
[Qdrant](https://github.com/qdrant/qdrant).

## Indeks i źródłowość

Indeks obejmuje wyłącznie czternaście jawnych plików Markdown z `configs/rag.yaml`,
w tym porównanie eksperymentów, lineage i zagregowany raport cyklu CT/dryfu.
Nie skanuje katalogu rekurencyjnie. Nie obejmuje danych klientów, `.env`, baz,
notebooków, `private_notes` ani binarnych modeli. Symlinki, wyjście poza katalog
i pliki większe niż 512 kB są odrzucane.

Fragment ma maksymalnie 2400 znaków i do 240 znaków nakładania. Granice
preferują akapity i pełne słowa. Powtarzające się nagłówki zachowują odrębne
identyfikatory przez numer linii sekcji. Sekcje krótsze
od tego limitu pozostają osobne. To przybliżenie budżetu tokenów, nie gwarancja
350–700 tokenów dla każdego fragmentu. Zachowane są ścieżka, sekcja, offset,
SHA-256 dokumentu, wersja równa hash, mtime i status. Indeks jest adresowany
hashem treści i konfiguracji. Zmiana źródeł wymaga ponownego indeksowania.
Idempotentny upsert nie usuwa cudzych kolekcji. Embeddings identycznego tekstu
wyliczane są raz w przebiegu, bez utraty osobnych odsyłaczy źródłowych.

Wyszukiwanie łączy dokładne wyszukiwanie gęstych embeddings z BM25 przez
Reciprocal Rank Fusion (stałe k=60). Wybiera do pięciu dokumentów, a kontekst
uzupełnia ich wcześniej autoryzowanymi fragmentami do 24 000 znaków.
Nie dodaje innych dokumentów i nie omija weryfikacji payloadu/źródła.
Wewnątrz kontekstu ponownie szereguje pełne akapity i grupy wierszy tabel,
używając BGE-M3 i BM25. Do modelu trafia maksymalnie 12 akapitów;
same nagłówki nie są kandydatami na odpowiedź.

Proces przechowuje do 1024 embeddings **publicznych fragmentów źródłowych**,
z kluczem obejmującym digest wag i hash tekstu. Pytań ani ich embeddings nie
zapisuje w tym cache. Cache jest w pamięci, nie na dysku ani w repozytorium.
Recall@5 dotyczy pięciu wyszukanych dokumentów; uzupełnienie kontekstu nie
dodaje nowych identyfikatorów dokumentów do tej metryki.

Qdrant stosuje filtry `scope=public`, `status=current` i listę dozwolonych ścieżek.
Retriever dodatkowo porównuje cały payload punktu z lokalnym snapshotem.
Dokument spoza listy, podmieniony tekst lub niezgodny hash nie trafi do LLM.
Ta usługa udostępnia wyłącznie publiczny zakres; nie ma trybu operatora sterowanego
parametrem klienta. Nie należy dodawać poufnych dokumentów do publicznej listy.

## Generacja i kontrakt

Historyczne prompty i nieudane próby zachowano. Bieżący prompt wskazuje
`configs/rag.yaml`; poprzedni demonstrator może nadal mieć rag_v9 w pamięci.
Pierwszy przebieg wybiera istniejące akapity, drugi sprawdza wsparcie i wybiera
fakty źródłowe. Aplikacja odtwarza ich treść. Nie przyjmuje swobodnego tekstu
faktograficznego napisanego przez LLM: próba abstrakcyjnej parafrazy dała błędne
wyjaśnienie mimo pozytywnego werdyktu tego samego małego modelu i została odrzucona.

Krótkie odpowiedzi pomijają powtórzenia faktów bez utraty różnych podmiotów.
Pytania wieloczęściowe rezerwują miejsce na każdą merytoryczną część; nie stosujemy
jednego limitu kilku zdań do wszystkich pytań. Tabele zamieniane są na nazwane
wartości i powody, z zachowaniem jednostek oraz precyzji. Cytowania zachowują
oryginalny tekst, hash i przynależność do zweryfikowanego kontekstu.
Brak jawnego wsparcia, nieznane ID lub niepoprawne cytowanie dają odmowę.
Awaria zależności daje kontrolowane 503. Kontrakt sukcesu pozostaje v1.

Agent nie ma narzędzi ani współdzielonej historii rozmów. Pytanie o aktualnego
championa pozostaje odmową: odczyt bieżącego rejestru nie jest podłączony.
Krótkie fakty w `RAG_REFERENCE.pl.md` odsyłają do oryginalnych kart i protokołu;
nie są nowym raportem jakości, treningiem ani niezależną recenzją.

`POST /api/v1/ask`: wejście `{"question":"Co oznacza pdays=999?"}`.
Pytanie ma 3–1500 znaków; dodatkowe pola, role i ścieżki są odrzucane.
Odpowiedź zawiera `schema_version`, `answer`, `citations`, `abstained`,
`trace_id`, `index_version`, `prompt_version`, `prompt_hash`, wersje obu wag,
`latency_seconds`, `usage` i `retrieved_sources`. Cytowanie zawiera ścieżkę,
hash dokumentu, sekcję, identyfikator fragmentu i dosłowny cytat.
OpenAPI dostępne jest na osobnym porcie pod `/docs`.

Tracing zachowuje dotychczasowe etapy ask/retrieval/prompt/generation/citations
oraz dodaje etapy snapshot, embedding, Qdrant, przygotowanie kontekstu,
szeregowanie akapitów i dwa przebiegi LLM. `usage` zawiera liczbowe czasy,
rozmiary i liczniki. Etapy są inkluzywne i mogą się nakładać. Nie sumuj ich.
Cache publicznych fragmentów pozostaje oddzielony od krótkotrwałego cache
embeddingu pytania, czyszczonego także po błędzie i anulowaniu.

`/health/live`, `/health/ready` i `/metrics` obejmują proces, Qdrant,
niepustą kolekcję GREEN, Ollama i przypięte digesta wag. Prometheus mierzy
liczbę/status żądań, opóźnienie całkowite i etapów, odmowy oraz zależności.
Etykiety są ograniczone; nie zawierają pytań, treści, ścieżek źródeł ani trace ID.
Walidacja HTTP 422 nie powtarza nieprawidłowego wejścia. Eksporter i logi
operacyjne nie eksportują pytań, promptów, treści wyjątków ani odpowiedzi.

Raport ewaluacyjny zawiera odpowiedzi na publiczne pytania testowe. Nie należy
wykorzystywać tego trybu do zapisywania rzeczywistych danych osobowych.
W JSON prawdziwe końce wiersza są poprawnie kodowane jako `\n`; Swagger pokazuje
kodowanie transportowe. Nie należy dekodować tekstu drugi raz ani zastępować
sekwencji w ścieżkach Windows. Instrukcja demonstracji, metryk i odtworzenia:
[LOCAL_REVIEW.pl.md](LOCAL_REVIEW.pl.md).

## Odtworzenie w PowerShell

Wymagane: lokalne Docker i Ollama. Po pobraniu wag sprawdź ich digesta względem
konfiguracji; nie aktualizuj pinów tylko po to, aby ominąć niezgodność.

```powershell
uv sync --locked --extra rag
ollama pull bge-m3:567m
ollama pull qwen3:4b
docker compose -p bank-rag -f compose.rag.yaml up -d
uv run --locked --extra rag python -m scripts.rag_index
uv run --locked --extra rag python -m uvicorn src.rag.api:create_app --factory --host 127.0.0.1 --port 8032 --no-access-log --log-config configs/serving-logging.json
```

Adres: `http://127.0.0.1:8032/docs`. Qdrant: localhost:6335, Ollama: localhost:11434.
Compose używa tmpfs: po odtworzeniu kontenera indeks trzeba zbudować ponownie.
Jeśli port 6335 zajmuje wcześniejszy demonstrator, zakończ wyłącznie własny
demonstrator przed uruchomieniem tego Compose.

```powershell
uv run --locked --extra rag pytest -q tests/test_rag.py
uv run --locked --extra rag python -m scripts.evaluate_rag
docker compose -p bank-rag -f compose.rag.yaml down
```

Ewaluator tworzy nowy katalog, zachowuje hash 35 pytań z `evals/rag_questions.jsonl`,
odpowiedzi, ślady i wynik. Nowa wersja zwraca kod 1 po niespełnieniu bramek.
Nie nadpisuje poprzednich prób ani pytań, aby poprawić wynik.

## Ograniczenia i interpretacja wyniku

Dosłowny cytat dowodzi wsparcia w źródle, ale nie wystarczającej odpowiedzi na
pytanie. Recall@5 wymaga wszystkich oczekiwanych dokumentów w pytaniu
wielodokumentowym. Osobno mierzymy pokrycie odpowiedzi i oczekiwane terminy;
ich brak nie jest naprawiany przez zaliczenie samych odmów. Semantyczna ocena
przydatności wymaga niezależnego przeglądu odpowiedzi.

Pierwsza próba osiągnęła recall@5 70,83%, pokrycie 33,33%, 5 błędów generacji
oraz poprawne krytyczne odmowy. Nie spełniała bramek. Zachowano ją jako dowód.
Wyniki v1/v2 są w [raporcie gotowości](../reports/readiness_20261203.pl.md),
a kolejne poprawki i pomiary w [raporcie napraw](../reports/remediation_20261203.pl.md).

Brak zewnętrznych płatnych wywołań nie oznacza braku kosztu: lokalne modele
zużywają pamięć, czas CPU/GPU i energię. Pomiar `/api/ps` i working set to
snapshot zasobów, nie pełny pomiar maksimum. Mały LLM może wybrać cytat
nieistotny, pominąć część pytania lub użyć angielskiego źródła. Regex odmów
nie jest kompletną ochroną przed wszystkimi wariantami injection; zasadnicze
granice to publiczna lista źródeł, weryfikacja kontekstu i brak narzędzi.

## Polityka akceptacji i recenzja

`rag_acceptance_v1` w `configs/rag.yaml` ustala przed nowym przebiegiem p95
odpowiedzi RAG najwyżej **30 s**, osobno od 0,5 s dla API ML. Jest to budżet
interaktywnego asystenta dokumentacji; historyczny pomiar około 22,68 s jest
punktem odniesienia, nie dowodem dla nowego indeksu. Przekroczenie budżetu
blokuje automatyczną bramkę; nie podnosimy progu po nieudanym pomiarze.

Automatic PASS nadal nie oznacza akceptacji semantycznej. Nowy evaluator wiąże
źródła, indeks, pytania, odpowiedzi, prompt, cały kod `src/`, skrypty oceny,
konfigurację i piny runtime. `scripts.review_rag template` tworzy wyłącznie
PENDING z pustymi ocenami człowieka. Rzeczywisty recenzent musi ocenić każdą
odpowiedź: wszystkie istotne tezy poparte źródłem, adekwatność do pytania oraz
poprawność odmów. Wymagane są groundedness i adekwatność co najmniej 90%,
poprawne odmowy, wszystkie dotychczasowe bramki i zgodność aktualnego wydania.

```powershell
uv run --locked --extra rag python -m scripts.review_rag template `
  --evaluation $ocenianyPrzebieg --output artifacts/rag-review-pending.json
# Po rzeczywistym przeglądzie przez człowieka, w nowym pliku:
uv run --locked --extra rag python -m scripts.review_rag validate `
  --evaluation $ocenianyPrzebieg --review $wypelnionaRecenzja `
  --output artifacts/rag-review-validation.json
```

Walidator odrzuca brak ocen, niezgodne hashe, niepełny manifest, inny indeks,
przekroczony p95 oraz recenzję wcześniejszą niż koniec pomiaru. Nazwa i deklaracja
niezależności recenzenta nie są technicznym dowodem jego tożsamości. Asystent AI
nie wypełnia za studenta zatwierdzenia. Historyczny zestaw 20 pytań po poprawkach
jest zestawem regresyjnym; nie stanowi już niezależnego pomiaru generalizacji.

## Kontrole dodane w audycie PDF

Frontmatter YAML i same nagłówki nie są źródłem faktów odpowiedzi. Jawnie wskazany
dokument ogranicza wybór pasaży; encja procesu nie może przywracać progów innego
procesu przez rezerwację miejsca dla dokumentu. Żądany hash danych musi mieć
etykietę danych obok rzeczywistego checksum, a nie być hashem kodu.
Przed weryfikacją semantyczną cytaty muszą zawierać wsparcie poza samymi słowami
nawigacyjnymi („projekt”, „dokument”, „zajęcia”). Kontrola jest konserwatywna:
może odmówić poprawnej parafrazy bez wspólnych terminów, szczególnie między językami.
Nie stanowi pełnego rozumowania semantycznego ani dowodu odporności na każdy atak.

Karta modelu zawiera polskie streszczenie. Cytaty zachowują język źródła;
nie deklarujemy pełnej polskiej lokalizacji wszystkich fragmentów angielskich.
Próba z rozumowaniem verifiera została zachowana jako FAIL: obcięcie limitu
tokenów powodowało zbyt wiele odmów. Aktualna konfiguracja i wyniki są powiązane
w [raporcie audytu](../reports/compliance_audit_20261215.pl.md); progu p95 nie zwiększono.

## Historyczny wynik regresji rag_v9 z 2026-12-15

35 pytań, rzeczywiste lokalne Ollama/Qdrant i Agent Framework:
recall@5 **95,83%**, pokrycie odpowiedzi **100%**, terminy **91,67%**
(dopasowanie literalne **87,5%**; metryka dopuszcza równoważne zapisy proporcji),
krytyczne odmowy PASS, poprawność cytowań i dosłowne wsparcie **100%**,
pełny tracing, zero błędów, p95 **22,470 s** przy budżecie 30 s.
Automatyczna bramka: **PASS**; akceptacja semantyczna: **PENDING**.
Nie utożsamiamy wyniku terminów z niezależnym groundedness lub adekwatnością.

Indeks `f1b6c6b60a38495c5ca3a264a6d206b2f539cee4e34f0d202479d105f070502d`,
prompt rag_v9, 63 fragmenty / 13 źródeł. Pełny przebieg:
`artifacts/compliance-audit-20261214-0780fd43125c45759c3a6c6e21fb90df/rag-final-evaluation/`.
Formularz `rag-final-review-pending.json` w katalogu audytu czeka na rzeczywistego
niezależnego recenzenta. [Publiczny agregat](../reports/rag_20261215.json) nie zawiera
prywatnych pytań, danych bankowych ani wag. Nie zmieniono zamrożonego zestawu pytań.

## Bieżąca iteracja lokalna

Odtworzenie historycznych wyników i nowe pomiary należy oceniać oddzielnie.
Nowy raport zawiera wyniki PASS i FAIL, porównanie odpowiedzi, czasy etapów,
wersje, testy, stan bezpieczeństwa oraz wymagania pozostające do zamknięcia:
[raport lokalnej jakości](0102-local-quality.pl.md).
Sam pozytywny wynik cytowań nie dowodzi kompletności ani poprawnej interpretacji.
Mały LLM nadal może wybrać nieistotny fakt, pominąć część pytania lub użyć języka
źródła. Nie deklarujemy dowolnego tłumaczenia; sprawdzane języki to polski i angielski.
Pełna niezależna ocena semantyczna i reprodukcja przez drugą osobę pozostają otwarte.
Zmiany wspomagał Codex; studentka musi samodzielnie zweryfikować i obronić przepływ.
