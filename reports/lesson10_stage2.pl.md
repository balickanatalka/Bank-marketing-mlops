---
title: Zajęcia 10 — dowody etapu 2
updated: 2026-11-29
---

# Wynik

PASS funkcjonalny: dwa równoczesne sloty istniejącego FastAPI na danych
syntetycznych, bez publikowanych portów. Zakres kończy się na etapie 2.
WARN bezpieczeństwa: nadal otwarte diskcache i 49 HIGH / 13 CVE obrazu.
Nie zaakceptowano podatności, nie zmieniono bramek i nie opublikowano obrazu.
To demonstracja lokalna, nie produkcyjne wdrożenie ani zaliczenie całego 4,5.

Instrukcja: [LESSON10_STAGE2](../docs/LESSON10_STAGE2.pl.md).

# Punkty zaufania i modele

- HEAD: `d55f7eb27021e176c237058914bb2c5f12ae5ce3`.
- Evidence etapu 1: `artifacts/lesson10/test-10c4f9b12cfa469d803435b4ad202ad5/first/evidence.json`.
- SHA-256 evidence: `59a642de690af3120d11f6399b09b825bebd35c9cefce9d050733f92278dc2ca`.
- Lokalny obraz/index OCI: `sha256:0124eddc154c5ab2ca43e7bc137db738c144da26989054a9fc8d1dab7752d23c`.
- Manifest platformy: `sha256:2732ebf8f143dea17f30bdb1475e2be432c771b948b922c7b81dec1be1e7ea31`.
- Konfiguracja obrazu: `sha256:192de2a65dd159ae4a601f4926bdaf09e86e652b994b2e9f4d636e3ff2036d55`.

Nie zbudowano ani nie pobrano obrazu. Archiwum zajęć 9 zweryfikowano przed
startem: 11 warstw, 218 pakietów SPDX i spójne provenance. Wstępna osobna
kontrola wykazała również spójność CycloneDX (3059 komponentów).
Podpis wydawcy nie był weryfikowany. Nie wykonano nowego skanu CVE.
Obraz poprzedza treningową zmianę loadera etapu 1; zgodność runtime
potwierdzono rzeczywistym ładowaniem obu bundle i predykcjami w tym obrazie.

| Dowód | Blue | Green |
| --- | --- | --- |
| model_version | 1 | 2 |
| Kandydat / C | logistic / 1.0 | logistic_balanced / 0.25 |
| SHA-256 modelu | `ceda11d625e8c442124c0b8bc612f7791fbb7f370fb27e55309f266fa9a80533` | `2bdd501cebad1bec4b31afdea01ca28026a160d0c007961a464de43b026e5c95` |
| SHA-256 receipt | `ba705efd6cf158973c6c5f44542595bb2b792b537aaee5a140684c6aa540af5b` | `66c06d51570353051a6b3414ea6e2db0d10c2013405eb48a8b79e84ff821bdfe` |
| probability_yes dla tego samego przykładu syntetycznego | 0.008408997639794335 | 0.02443149102098415 |

HTTP potwierdziło właściwe wersje i zgodność wyniku z bezpośrednim
wykonaniem zweryfikowanego bundle. Predykcje i hashe obu modeli są różne.

# Faktycznie wykonane sprawdzenia

Katalog dowodów implementacji:
`artifacts/lesson10/stage2-implementation-20261129T011715Z-a3de2400/`.

- `offline-compatibility.json` i log: PASS, oba bundle ładowane w istniejącym
  obrazie z UID 10001, bez sieci, budowy i pobierania.
- `unit-attempt1.xml` / log: 22 PASS, 8 deselected.
- `integration-attempt1.xml` / log: 22 PASS, 1 ERROR. Compose bez jawnego
  profilu pominął klienta w renderowanej konfiguracji. Błąd wystąpił przed
  startem backendów; zachowano dowód. Poprawiono aktywację profilu `tools`.
- `integration-attempt2.xml` / log: **30 PASS w 66,45 s**, bez pominięć;
  22 testy polityki i 8 rzeczywistych testów Docker/HTTP. Jedno ostrzeżenie
  MLflow/SQLAlchemy o deprecacji `noload`, bez błędu wykonania.

Testy rzeczywiste obejmują obie gotowe wersje, identyczny obraz, kontrakt
odpowiedzi i walidację wejścia (422), różne modele/predykcje, niedostępność
każdego slotu oraz brak/uszkodzenie bundle dla każdego slotu.
W czterech scenariuszach bundle poprawnie uzyskano 503 przy zachowaniu
liveness 200 i działaniu drugiego slotu. Oryginalne bundle nie są zmieniane.

# Działająca sesja i izolacja

Katalog sesji:
`artifacts/lesson10/stage2-live-c1cefb7e701547b096d221aeb0812191/`.

- Projekt: `bank-l10s2-403a7c2c9656`.
- Sieć: `bank-l10s2-403a7c2c9656_demo`, `internal: true`.
- Blue container: `af7d704f81339303c68286c7ceafed293b14ede2e74b96058d05cefb881a28e0`.
- Green container: `112284ef18a2c94159d0464340bb2f6660b781ac1b10b07db66b0c94aedb719f`.
- `tests-completed.json`: oba running i healthy; live/ready 200, wersje 1/2.
- Końcowa kontrola CLI: PASS, `final-cli-check.json` w katalogu dowodów
  implementacji. SHA-256 planu sesji:
  `b58fa8187d258ed22dd1989e5a2c26121c7c94cdb5fbed643f97e81c2d1b2f92`.
- `plan.json`, `compose.resolved.json`, `compatibility.json`, `positive-http.json`,
  `unavailable-blue.json`, `unavailable-green.json`, `fault-*.json` oraz logi
  poleceń zawierają konfigurację i wyniki. Katalogi fault zachowują kopie
  uszkodzeń; ich kontenery i sieci zostały usunięte.

Oba sloty mają UID/GID 10001:10001, root filesystem RO, bundle RO,
cap_drop ALL i no-new-privileges. Nie ma portów hosta, socketu Dockera,
publicznego wejścia ani nowego endpointu administracyjnego. Klient HTTP jest
jednorazowym kontenerem tego samego obrazu w sieci demo. Bazy MLflow/SQLite
etapu 1 pozostają na hoście i nie są montowane. Nie użyto danych UCI ani
historycznych modeli do przygotowania lub obsługi demonstratora.

# Integralność i ograniczenia

Porównanie do `before.json` w katalogu dowodów obejmuje 27329 istniejących
plików, w tym notebooki 01–04, dane, modele, dvc.lock, rejestry, dowody
historyczne i wszystkie wejścia etapu 1. Wynik zapisano osobno w
`integrity-after.json`: PASS, zero zmienionych lub brakujących plików;
wcześniejsze PASS/FAIL pozostają zachowane.
Notebook 01 ma wymagany SHA-256
`bde4cafc0f78de987ff3aff2edd20e8b5002fc80781574b56292b57ba7f0bbc9`.
HEAD i indeks nie są zmieniane. Prywatne dokumenty pozostają lokalne,
ignorowane i nieśledzone. Wcześniejsze lokalne zmiany użytkownika zachowano.
Ruff check i format --check nowych modułów oraz git diff --check: PASS.
Odnośniki Markdown istnieją. Ograniczona kontrola wzorców sekretów,
adresów e-mail, ścieżek użytkownika i binariów w sześciu nowych plikach
źródłowych/dokumentacyjnych nie wykazała znalezisk. Lokalne dowody zawierają
ścieżki workspace i pozostają w ignorowanym artifacts; nie są przeznaczone
do automatycznej publikacji. Pełny spis nowych plików dowodowych z hashami
zawiera `stage2-file-inventory.json` w katalogu dowodów implementacji.

Sesja pozytywna pozostaje uruchomiona na potrzeby osobno zatwierdzanego
etapu 3. Nie ma jeszcze routera, shadow testing, reguły promocji ani rollbacku.
Odtworzenie na innym komputerze wymaga dostępności wcześniej zweryfikowanego
lokalnego obrazu i dowodów OCI oraz wygenerowania nowych bundle etapu 1;
nie należy przenosić lokalnych ścieżek z plan.json jako gotowej konfiguracji.
Pełne wymagania wdrożeniowe 4,5 wymagają kolejnych etapów i osobnych dowodów.
