---
title: Zajęcia 9 — rzeczywista próba naprawy podatności
updated: 2026-11-20
---

# Wynik

Wykonano rzeczywistą lokalną próbę aktualizacji oficjalnych pakietów Trixie,
budowę odrębnego obrazu, świeży pip-audit i porównawcze Trivy oraz pełne
testy z rzeczywistą bramką UCI. **Nie uzyskano obu PASS bezpieczeństwa.**
Nie wdrożono zmiany do produkcyjnego Dockerfile ani zależności, ponieważ
aktualnie dostępne zgodne pakiety nie usuwają zgłoszeń. Nie przedstawiamy
samego udanego builda jako naprawy podatności.

Punkt odniesienia: commit `26c640b9b872eb63c26415dad4f14e42b26be068`.
Wcześniejszy rzeczywisty CI potwierdził działanie API, kontenera, Syft,
CycloneDX, SPDX i provenance; audyty dev i obrazu pozostawały FAIL.
Nie ponawiano GitHub Actions, nie wykonano stagingu, commita, pusha,
publikacji obrazu ani workflow_dispatch. Nie zaakceptowano ryzyka.

Nowe lokalne dowody: `artifacts/lesson9/security-remediation-20261120-01/`.
Poprzednie raporty i obrazy pozostały zachowane. Katalog dowodów jest ignorowany
i nie jest częścią rekomendowanej publikacji.

# Kontrola stanu przed pracą

HEAD wskazywał zatwierdzony commit, indeks był pusty. Zastano wcześniejszą
modyfikację notebooka 01 i nieśledzone historyczne dowody innych zajęć;
nie zostały objęte zmianami. Odczytano aktywne procesy i kontenery. Obecność
kilku procesów Codex nie stanowiła dowodu równoległego zapisu; podczas pracy
nie wykryto dodatkowych zmian w chronionych plikach.
Pomocniczy router nie rozpoznał nazwy instrukcji Docker; instrukcje odczytano
bezpośrednio. Nie zmieniano konfiguracji zewnętrznych narzędzi.

# security_dev — brak wydanej poprawki

`uv tree --locked --invert --package diskcache` potwierdził:

```text
bank-marketing-mlops (dev)
  dvc 3.67.1
    dvc-data 3.18.3
      diskcache 5.6.3
```

Aktualnie odczytane metadane PyPI podają te same najnowsze wydania.
DVC wymaga dvc-data >=3.18.2,<3.19.0, a dvc-data bezwarunkowo wymaga
diskcache >=5.2.1. Nie jest to opcjonalny dodatek, który można wyłączyć flagą.
OSV PYSEC-2026-2447 obejmuje wersje od początku do 5.6.3 i nie wskazuje
zdarzenia fixed. Świeży pip-audit również nie wskazuje fix_versions.

Advisory dotyczy niebezpiecznej deserializacji pickle przy zapisie przez
napastnika do katalogu cache. Używanie zaufanego prywatnego cache ogranicza
ekspozycję, lecz nie usuwa podatności pakietu ani FAIL skanera.

Źródła: [PyPI diskcache](https://pypi.org/pypi/diskcache/json),
[PyPI DVC](https://pypi.org/pypi/dvc/json),
[PyPI dvc-data](https://pypi.org/pypi/dvc-data/json),
[oficjalny rekord OSV](https://api.osv.dev/v1/vulns/PYSEC-2026-2447).
Odpowiedzi i daty odczytu zachowano w official-sources.json.

Rozpatrzone możliwości:

- Aktualizacja: nie ma nowszego wydanego pakietu w sprawdzonym łańcuchu.
- Downgrade: advisory obejmuje również wcześniejsze wersje; brak dowodu poprawki.
- Izolowanie DVC lub pominięcie go w eksporcie: nie usuwa podatności używanego
  narzędzia i nie dałoby uczciwego PASS pełnego audytu.
- Własny fork/backport: wymaga udokumentowanej poprawki i osobnej oceny
  bezpieczeństwa/deserializacji; sama zmiana numeru wersji byłaby fałszywą naprawą.
- Zastąpienie DVC innym potokiem: musi zachować DAG, manifesty, cache i reguły
  odtwarzania. To szersza migracja niż minimalna poprawka zależności; nie wykonano
  jej na siłę i nie usunięto działającego DVC.

Kontrola funkcjonalności DVC: --version PASS oraz dwa przebiegi małego potoku
syntetycznego w osobnym repozytorium no-SCM. Nie uruchamiano dvc repro ani push
w głównym projekcie. Pierwsza izolowana próba ujawniła odmowę dostępu do
systemowego cache; zachowano FAIL. Kolejna użyła nowego cache i konfiguracji
wyłącznie w katalogu próby i przeszła. Nie naprawiano ani nie nadpisywano
wcześniejszego cache użytkownika lub projektu.

# security_image — wszystkie 11 CVE

Wszystkie zgłoszenia są HIGH i dotyczą pakietów systemowych. Poniższe wersje
naprawione wskazuje tracker Debiana dla innych gałęzi; nie są dostępnymi
poprawkami Trixie. Nie dodawano repozytoriów sid/forky do aplikacji.

| CVE | Rodzina / wersja zainstalowana | Poprawka wskazana przez Debian poza Trixie |
| --- | --- | --- |
| CVE-2025-69720 | ncurses 6.5+20250216-2 | od 6.6+20251231-1 w unstable |
| CVE-2026-119373 | sqlite3 3.46.1-7+deb13u2 | forky/sid 3.54.1-2; upstream poprawiony przed tym wydaniem |
| CVE-2026-119374 | sqlite3 3.46.1-7+deb13u2 | forky/sid 3.54.1-2 |
| CVE-2026-119379 | sqlite3 3.46.1-7+deb13u2 | forky/sid 3.54.1-2 |
| CVE-2026-16742 | systemd 257.13-1~deb13u1 | od 261.2-1 w unstable |
| CVE-2026-54369 | acl 2.3.2-2+b1 | forky/sid 2.4.0-1 |
| CVE-2026-76642 | util-linux 2.41.5-0+deb13u1 | od 2.42.3-1 w unstable |
| CVE-2026-78408 | util-linux 2.41.5-0+deb13u1 | od 2.42.4-1 w unstable |
| CVE-2026-78409 | util-linux 2.41.5-0+deb13u1 | od 2.42.3-1 w unstable |
| CVE-2026-78410 | util-linux 2.41.5-0+deb13u1 | od 2.42.3-1 w unstable |
| CVE-2026-9538 | perl 5.40.1-6+deb13u1 | od 5.42.3-1 w unstable |

Dla każdego CVE odczytano stronę `https://security-tracker.debian.org/tracker/<CVE>`.
Dokładne statusy i źródła wszystkich jedenastu wpisów są w official-sources.json.
Określenie no-dsa/minor nie oznacza usunięcia podatności i nie zmieniło bramek.

## Rzeczywista próba aktualizacji

Nowy lokalny obraz:
`bank-marketing-api:security-upgrade-20261120-01`.
Osobny Upgrade.Dockerfile użył istniejącego zweryfikowanego obrazu aplikacji,
uruchomił apt-get update oraz apt-get upgrade --no-install-recommends
i przywrócił użytkownika 10001:10001. Nie zmienił Pythona ani dystrybucji.
Build z SBOM i provenance przeszedł. APT wykazał:

```text
0 upgraded, 0 newly installed, 0 to remove and 0 not upgraded.
```

Oficjalny tag Python 3.12.16-slim-trixie nadal wskazuje używany indeks:
`sha256:5e2bdb1b0d542d5039cffb8181c65930093949194a65c365dfb1b0fe13a4fa5b`.
Zmiana samego tagu lub ponowny build nie zapewniły więc nowej poprawki.

W dodatkowym izolowanym kontenerze odczytano również Trixie-backports.
APT nie oferował nowszych wersji wskazanych bibliotek. Nie dodano tego źródła
do głównego Dockerfile ani działającego obrazu.

## Minimalizacja i zgodność

Odczytano Essential/Protected, zależności pakietów i natywne powiązania Pythona.
ncurses-base, ncurses-bin, bsdutils, util-linux i perl-base mają Essential=yes;
login ma Protected=yes. SQLite jest używany przez Python/MLflow. Biblioteki
ACL, systemd, udev i lastlog stanowią zależności m.in. coreutils, sed, tar,
bsdutils, login lub util-linux.

Symulacja usunięcia grupy nieoznaczonych jako Essential bibliotek zakończyła
się kodem 100: resolver wykazał naruszenie zależności pakietów podstawowych.
To dowód odrzucenia niebezpiecznej próby, nie wykonane usuwanie. Nie użyto
--allow-remove-essential, force-depends, ręcznego kasowania .so ani metadanych dpkg.
Sam fakt, że biblioteka ma Priority=optional, nie oznacza, że można ją usunąć.

Nie powtarzano odrzuconego wariantu Bookworm (wcześniej 96 HIGH/2 CRITICAL).
Alpine nie jest prostym zamiennikiem: oficjalne pliki przypiętego xgboost-cpu
3.4.1 zawierają koła manylinux, bez musllinux. Migracja wymagałaby nowej
kwalifikacji bibliotek natywnych, a nie podmiany tagu. Nie zmieniano wersji
Pythona, nie mieszano stable z sid/forky i nie wdrażano własnego niezweryfikowanego
stosowania łat do bibliotek systemowych.

# Skany przed i po

| Kontrola | Przed próbą | Po próbie |
| --- | --- | --- |
| Pełny audyt dev | ostatni CI FAIL: diskcache 5.6.3 | świeży pip-audit FAIL: ten sam advisory |
| Unikalne advisory diskcache | 1; dwa identyczne wpisy surowe | 1; dwa identyczne wpisy surowe |
| Rzeczywisty Linux runtime | poprzedni CI PASS | świeży pip-audit PASS, 90 dystrybucji |
| Trivy HIGH | świeży baseline: 43 | 43 |
| Trivy CRITICAL | 0 | 0 |
| Unikalne CVE | 11 | 11 |
| Zgłoszenia z FixedVersion | 0 | 0 |
| Podatności pakietów Pythona w obrazie | 0 | 0 |

Porównano dokładne zestawy CVE/pakiet/wersja: są identyczne.
Trivy before pobrało świeżą bazę; after użyło dokładnie tej samej bazy do
kontrolowanego porównania (--skip-db-update, nie wyłączenie skanowania).
W obu skanach zachowano HIGH,CRITICAL, exit-code=1 i brak wyjątków.
SHA-256 bazy i metadane pobrania zapisano w comparison.json.
pyproject.toml i uv.lock nie zmieniły się: nie było bezpiecznego wydanego
pakietu, który można byłoby uczciwie wpisać jako naprawę.

# Walidacja nowego obrazu i bieżącego kodu

| Kontrola | Wynik / nowy dowód |
| --- | --- |
| Pełny pytest z rzeczywistą bramką UCI | PASS: 264 PASS, 1 SKIP; tests.xml |
| Realna bramka UCI | wykonana, niepominięta; train/validation, bez final_test/replay |
| Pominięty test | automatyczny Docker; zastąpiony osobnymi rzeczywistymi próbami HTTP |
| Docker HTTP/API v1 z nowym syntetycznym modelem | PASS: live 200, ready 200, predict 200, błędny kontrakt 422 |
| Docker HTTP bez modelu | PASS: live 200, ready/predict 503 |
| Python i biblioteki natywne | PASS: Python 3.12.16, numpy, scikit-learn, MLflow, FastAPI, xgboost i moduły natywne |
| Build nowego obrazu | PASS, upgrade-build.result.json |
| Syft/CycloneDX 1.7 | PASS: 3059 komponentów, candidate-syft.result.json |
| SPDX/provenance i warstwy | PASS: 12 warstw, 218 pakietów SPDX, candidate-binding.log |
| Zgodność podmiotu CycloneDX i obrazu | PASS; ponownie sprawdzone archiwum i digest |
| uv lock --check / uv pip check | PASS |
| DVC --version i izolowany potok | PASS po użyciu osobnego cache; pierwsza odmowa dostępu zachowana |
| Ruff check / format check | PASS |
| actionlint 1.7.12 | PASS |
| Integralność wcześniejszych plików | integrity.json; znany zakres porównany osobno od ograniczeń inwentaryzacji |

Indeks nowego obrazu:
`sha256:9ff11b3ae444d4d060b9d12b3e5cf34108c990e164911cf46c12ced757d3aa50`.
Manifest platformy:
`sha256:7a8b2aab1a1e244e76796401bc2659699765e561d831f334d55736da803ff18d`.
Raport CycloneDX:
`sha256:bf1efb96cff7816652a0361f82bd43588a7757bf578d7ee7f74c7e057570e987`.
Weryfikacja nie jest weryfikacją podpisu kryptograficznego.

Nowe modele i bazy potrzebne do testów są wyłącznie syntetycznymi fixture
w katalogu próby. Nie użyto historycznych modeli lub registry do strojenia.
Dwa nazwane kontenery HTTP zachowano: bank-api-security-20261120-01 oraz
bank-api-unready-security-20261120-01. Porty testowe są związane z loopback.
Nie zatrzymywano poprzednich skanów ani nie usuwano istniejących kontenerów.

# Otwarte blokery i decyzja

Nie uzyskano obu PASS. Pierwszy bloker to brak wydanej poprawki diskcache
w zachowanym łańcuchu DVC. Drugi to brak poprawek dla wszystkich jedenastu
CVE w sprawdzonych repozytoriach Trixie/Trixie-backports, przy obecności
pakietów Essential i wymaganych zależności. Zmiana polityki, wyłączenie CVE
lub pozbawienie systemu wymaganych bibliotek nie byłyby naprawą.

Dostępne dalsze opcje wymagają odrębnej oceny: wydana poprawka upstream,
utrzymywany backport z poprawnymi metadanymi i testami albo szersza migracja
narzędzi/runtime z zachowaniem wszystkich kontraktów i Python 3.12.16.
Nie przyjęto żadnej z tych zmian bez dowodu zgodności. Do tego czasu
security_dev i security_image pozostają FAIL, a publikacja obrazu zablokowana.

Realna bramka UCI przeszła lokalnie; nadal nie ma dowodu jej wykonania
na GitHubie. Nie uruchamiano nowego zdalnego CI w tej sesji.

# Pliki i rekomendowana allowlista

Nie zmieniono kodu aplikacji, workflow, Dockerfile, pyproject.toml, uv.lock
ani wcześniejszych raportów. Jedyny nowy plik proponowany do przyszłego commita:

```text
reports/lesson9_security_remediation_20261120.pl.md
```

Pozostałe nowe pliki to lokalne próby i dowody w katalogu artifacts/lesson9/
security-remediation-20261120-01/: session.py, Upgrade.Dockerfile,
apt_probe.sh, runtime_probe.py, http_probe.py, dvc_smoke.py, raporty skanów,
JUnit, SBOM, archiwum OCI, źródła advisory, cache i syntetyczne fixture.
Nie należą do allowlisty. Wykaz dostępnych dowodów zachowuje evidence-manifest.json.
Nie kopiowano prywatnych dokumentów do publicznego raportu ani obrazu.
