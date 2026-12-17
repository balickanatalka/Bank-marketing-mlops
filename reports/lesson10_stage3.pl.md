---
title: Zajęcia 10 — dowody routera i shadow testing
updated: 2026-11-29
---

# Status i zakres

PASS funkcjonalny etapu 3. BLUE v1 jest jedynym aktywnym backendem;
GREEN v2 dostaje ograniczone kopie shadow. Nie wykonano promocji,
przełączania, rollbacku, zmian CI ani operacji Git zmieniających stan.
FAIL istniejących bramek bezpieczeństwa pozostaje: diskcache oraz
49 HIGH / 13 CVE obrazu. Nie wykonano nowego skanu ani akceptacji ryzyka.

[Instrukcja i architektura](../docs/LESSON10_STAGE3.pl.md).

# Wejścia i rzeczywista sesja

- HEAD: `d55f7eb27021e176c237058914bb2c5f12ae5ce3`.
- SHA-256 planu zaakceptowanego etapu 2:
  `b58fa8187d258ed22dd1989e5a2c26121c7c94cdb5fbed643f97e81c2d1b2f92`.
- Obraz: `sha256:0124eddc154c5ab2ca43e7bc137db738c144da26989054a9fc8d1dab7752d23c`.
- BLUE model SHA-256: `ceda11d625e8c442124c0b8bc612f7791fbb7f370fb27e55309f266fa9a80533`.
- GREEN model SHA-256: `2bdd501cebad1bec4b31afdea01ca28026a160d0c007961a464de43b026e5c95`.
- Dowody implementacji: `artifacts/lesson10/stage3-implementation-20261129T013857Z-8b994b8e/`.
- Udana sesja: `artifacts/lesson10/stage3-live-2be4733b5674406485f63011f74bb76c/`.
- Projekt routera: `bank-l10s3-4f248f855485`.
- Router container: `f8d197d4f894d96d6c703a9074fea34bf7911489e6fbb71f26b2240cc1d2ca56`.
- Sieć: `bank-l10s2-403a7c2c9656_demo`, internal, bez portów hosta.

Runtime-after.json potwierdza healthy, ten sam obraz, UID/GID 10001:10001,
root filesystem RO i dwa bind mounty RO: kod routera oraz limity.
Zaakceptowane BLUE/GREEN zachowały oryginalne ID i stan healthy.
Rejestry MLflow, dane i modele nie są zapisywane ani montowane do routera.

# Faktycznie wykonane testy

- Wstępna kontrola obrazu: httpx niedostępny. Nie dobudowano ani nie
  pobrano obrazu; router używa asyncio i biblioteki standardowej.
- Unit-attempt1 / unit-attempt2: po 28 PASS. Native transport: 35 PASS
  po dodaniu testów framingu, limitów i odrzucania niepoprawnych odpowiedzi.
- Integration-attempt1: 37 PASS, 1 FAIL i 1 ERROR. Test przeciążenia shadow
  miał zbyt krótki testowy timeout BLUE 0,4 s; zapisy końcowego dowodu
  próbowały użyć istniejącej nazwy. Oba problemy poprawiono, dowody zachowano.
- Integration-attempt2: **45 PASS w 68,81 s**, bez skipów: 35 testów lokalnych
  oraz 10 rzeczywistych testów Docker/HTTP. Jedno ostrzeżenie deprecacji
  MLflow/SQLAlchemy noload. Nie jest błędem testu.

Kod routera uruchomiony w udanej sesji jest zamrożoną kopią testowanej
implementacji. Odtwarzanie nie wymaga pobierania nowych zależności runtime.

# Porównanie i pomiary HTTP

Normalna próba: 6 żądań klienta, 6 odpowiedzi 200 z wersją 1, 6 kopii
GREEN zakończonych poprawnie z wersją 2, zero błędów i pominięć shadow.
Wszystkie odpowiedzi klienta miały predykcje identyczne z bezpośrednim BLUE;
różniły się od GREEN. X-Request-ID klienta został zachowany.

| Pomiar dla syntetycznego przykładu | Wynik |
| --- | --- |
| probability_yes BLUE | 0.008408997639794335 |
| probability_yes GREEN | 0.02443149102098415 |
| Bezwzględna różnica prawdopodobieństwa | 0.016022493381189815 |
| Zgodność klas | 6/6, oba modele no |
| BLUE, średnia / maksimum czasu backendu | 12,06 / 22,82 ms |
| GREEN, średnia / maksimum czasu backendu | 10,29 / 11,77 ms |
| Klient routera, średnia / maksimum | 21,69 / 37,85 ms |

To sześć lokalnych pomiarów, nie benchmark ani SLO. Test jednostkowy
zablokowanego GREEN dowodzi, że odpowiedź BLUE wraca przed zwolnieniem
GREEN. Testy sprawdzają też identyczność zwalidowanych danych wysyłanych
do obu backendów. W logach i raportach routera nie ma surowych rekordów.

# Awarie i zabezpieczenia

Poniższe rzeczywiste scenariusze HTTP wykonano na osobnych, tymczasowych
projektach: zdrowy peer korzystał z bundle, błędy kontrolowała fixture.
Nie zatrzymywano zaakceptowanej pary etapu 2.

| Scenariusz | Odpowiedź klienta | Dowód shadow |
| --- | --- | --- |
| GREEN niedostępny | 200, BLUE v1 | 1 unavailable, 1 failed |
| GREEN zwraca błąd | 200, BLUE v1 | 1 backend_error, 1 failed |
| GREEN timeout | 200, BLUE v1 | 1 timeout, 1 failed |
| GREEN zła wersja | 200, BLUE v1 | 1 model_identity_or_contract, 1 failed |
| BLUE niedostępny | 503 | brak enqueue, bez fallbacku |
| BLUE timeout | 504 | brak enqueue, bez fallbacku |
| BLUE zła wersja | 502 | brak enqueue, bez fallbacku |
| BLUE przeciążony | 14 × 429, 2 × 504 | brak enqueue |
| Shadow przeciążony | 16 × 200, BLUE v1 | 2 enqueue, 14 skipped_full; 2 timeouty fixture |

Real HTTP potwierdził również 422 dla pustych rekordów i próby ustawienia
backendu przez query oraz 413 dla nadmiarowych bajtów. Testy lokalne
obejmują brak eskalacji do otwartego proxy, redirecty, błędny kontrakt,
niezgodne ID, uszkodzony framing, nadmiarową odpowiedź, powolne wejście,
ograniczenie historii i zachowanie stałej liczby workerów.

Projekty awarii zostały usunięte, ich wyniki i logi zachowano. Router
nieudanej próby usunięto jako nieaktualny, z osobnym dowodem uzasadnienia.
Udany router i oryginalne API pozostają uruchomione.

# Integralność, publikacja i dalszy etap

Baseline obejmuje 27669 istniejących plików, w tym zaakceptowane dowody
etapów 1–2. Osobny integrity-after.json zawiera porównanie bajtów notebooków,
danych UCI, modeli, dvc.lock, rejestrów i historycznych raportów.
Wynik: PASS, zero zmienionych lub brakujących plików. HEAD i bajty indeksu
pozostały niezmienione; indeks jest pusty. Ruff check, format --check oraz
git diff --check przeszły. Spis nowych plików z hashami i kontrolą odnośników
znajduje się w stage3-file-inventory.json w katalogu dowodów implementacji.
Wymagany hash notebooka 01:
`bde4cafc0f78de987ff3aff2edd20e8b5002fc80781574b56292b57ba7f0bbc9`.
Prywatne dokumenty pozostają lokalne, ignorowane i nieśledzone.

Nie wykonano stagingu, commita, pusha, build/pull/publish obrazu ani
operacji DVC. Bramki bezpieczeństwa i aliasy pozostają niezmienione.
Lokalne dowody zawierają ścieżki workspace i pozostają w ignorowanym
artifacts; nie są przeznaczone do automatycznej publikacji.

Etap 3 przygotowuje sprawdzony przepływ do kontrolowanej promocji w etapie 4.
Nie implementuje jej. Czasy i liczba odrzuceń pod przeciążeniem zależą od
hosta; same dane i predykcje są powtarzalne. Nowy kod RO nie jest objęty
SBOM/provenance obrazu: jego odrębne hashe znajdują się w planie sesji.
Istniejące podatności nadal blokują publikację obrazu produkcyjnego.
