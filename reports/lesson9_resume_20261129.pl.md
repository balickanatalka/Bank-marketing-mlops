---
title: Zajęcia 9 — wznowienie, poprawka obrazu i aktualne dowody
updated: 2026-11-29
---

# Wynik i zakres

Zajęcia 9 są zaimplementowane, ale pozostają **niezamknięte** z powodu
blokujących wyników bezpieczeństwa. Nie deklarujemy spełnienia całego poziomu
4,0 ani kolejnych poziomów. Zachowano dotychczasowy Python 3.12.16, uv.lock,
DVC, kontrakt API v1 oraz wszystkie bramki publikacji.

Dodano oficjalną poprawkę `libzstd1=1.5.7+dfsg-1+deb13u1` w Dockerfile.
Debian potwierdza usunięcie `CVE-2026-124851` w tej wersji dla Trixie:
[oficjalny tracker](https://security-tracker.debian.org/tracker/CVE-2026-124851).
Nie zmieniano dystrybucji, nie dodawano repozytoriów niestabilnych ani wyjątków
od skanów. Zależności Pythona i wersja bazowego obrazu pozostały bez zmian.

Poprawiono nieaktualne informacje o braku zdalnego CI w dokumentacji CI
i lokalnej mapie wymagań. Historycznych raportów i wcześniejszych prób nie
nadpisano. README odsyła do tego wznowienia.

# Potwierdzony istniejący przebieg GitHub Actions

Odczyt publicznego API GitHub 2026-11-29 potwierdził
[przebieg 44644932713](https://github.com/balickanatalka/Bank-marketing-mlops/actions/runs/44644932713)
dla commita `a835c10965e59b12f5db813690ec39d6f05d911e` z 2026-11-20.
To weryfikacja istniejącego przebiegu, nie nowe uruchomienie CI dla poprawki.

| Job | Wynik | Czas wykonania |
| --- | --- | --- |
| functional_checks | PASS; obejmuje obowiązkową bramkę UCI i krótki trening | 150 s |
| functional_image | PASS | 128 s |
| security_runtime | PASS | 22 s |
| security_history | PASS | 16 s |
| security_dev | FAIL | 26 s |
| security_image | FAIL | 164 s |
| publish | SKIP | nie publikowano obrazu |

Od startu pierwszego joba do zakończenia ostatniego upłynęło **280 s**.
Cel CI poniżej trzech minut nie został osiągnięty. Sukces części funkcjonalnej
nie oznacza sukcesu workflow ani spełnienia warunków publikacji.
Brakuje dowodu skutecznej ochrony main, kontrolowanego czerwonego/zielonego PR
oraz opublikowanego obrazu GHCR identyfikowanego digestem.

# Nowa walidacja lokalna

Dowody zapisano w nowym, ignorowanym katalogu
`artifacts/lesson9/resume-20261128T230851Z/`. Nazwa zawiera czas UTC;
lokalna data w Europe/Warsaw to 2026-11-29. Katalog jest pomocniczym zapisem
wykonania; odtwarzanie projektu nie wymaga jego kopiowania ze starego komputera.

| Kontrola | Nowy wynik / dowód |
| --- | --- |
| Polityka CI, pobieranie UCI, syntetyczny smoke i integralność obrazu | 117 PASS; tests.xml |
| scripts.verify_ci_policy | PASS; policy.json |
| Ruff check / format dla src, tests, scripts | PASS; ruff-check.log, ruff-format.log |
| actionlint 1.7.12 | PASS; actionlint-corrected-result.json |
| Gitleaks 8.30.1 dostępnej historii | PASS, 12 commitów, brak znalezisk; gitleaks.json |
| Build nowego obrazu, SBOM i provenance | PASS; build-result.json, build-metadata.json |
| Importy natywne w nowym obrazie | PASS: numpy, pandas, scipy, sklearn, xgboost, skops, MLflow, FastAPI; native-imports.log |
| Zainstalowane libzstd1 i zlib1g | PASS, zgodne z Dockerfile; system-packages.log |
| HTTP nowego obrazu z modelem syntetycznym i bez modelu | 1 PASS, 58 deselected; candidate-container-tests.xml |
| Bajty obrazu i podmioty SBOM/provenance | PASS, 11 warstw, 218 pakietów SPDX; candidate-attestations.json |
| Niezależny SBOM Syft 1.57.2 i zgodność z obrazem | PASS, CycloneDX 1.7, 3059 komponentów; candidate-cyclonedx-verification.json |
| pip-audit 2.10.1 pełnego profilu z uv.lock | FAIL, diskcache 5.6.3; dev-audit.json, dev-audit-result.json |
| Notebook 01 | hash SHA-256 bez zmian; code-integrity.json |

Test HTTP obejmuje gotowość i predykcję z modelem oraz bezpieczną odmowę
predykcji bez modelu. Syntetyczny fixture sprawdza działanie kodu, nie jakość
modelu UCI. W tej sesji nie powtarzano treningu UCI ani pełnego pytest;
zdalny dowód bramki UCI dotyczy powyższego commita.
Nie używano final_test/replay do treningu, strojenia ani wyboru modelu.

Pierwszy actionlint uruchomiono z niewłaściwym katalogiem roboczym kontenera
i otrzymano kod 3; poprawna próba z `--workdir /repo` zakończyła się kodem 0.
Obie próby zachowano. Helper routingu umiejętności zgłosił błąd dispatchera;
instrukcje odczytano bezpośrednio. Nie zmieniano konfiguracji narzędzi.
Pierwsza próba dostępu do źródeł internetowych była niedostępna w sandboxie;
udane odczyty po zatwierdzonej eskalacji zapisano osobno.

Główne wykonane polecenia (PASS poza audytami opisanymi osobno):

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_ci_policy.py tests/test_ci_uci.py tests/test_ci_smoke.py tests/test_image_evidence.py -q --basetemp artifacts/lesson9/resume-20261128T230851Z/tests --junitxml=artifacts/lesson9/resume-20261128T230851Z/tests.xml
.\.venv\Scripts\python.exe -m scripts.verify_ci_policy
.\.venv\Scripts\python.exe -m ruff check src tests scripts
.\.venv\Scripts\python.exe -m ruff format --check src tests scripts
docker build --sbom=true --provenance=mode=min --metadata-file artifacts/lesson9/resume-20261128T230851Z/build-metadata.json -t bank-marketing-api:lesson9-20261129 .
```

Polecenia są zapisem wykonania; ponowne testy wymagają nowego katalogu dowodów.
Test HTTP uruchomiono przez `python -m pytest tests/test_serving.py -q -k container_http`
z `BANK_MARKETING_TEST_IMAGE=bank-marketing-api:lesson9-20261129`, osobnym
`--basetemp` i plikiem JUnit. Szczegóły parametrów kontrolnych i wynik
zachowuje candidate-runtime-result.json oraz log testu.

# Identyfikacja nowego obrazu

Lokalny tag: `bank-marketing-api:lesson9-20261129`.
Indeks obrazu:
`sha256:0124eddc154c5ab2ca43e7bc137db738c144da26989054a9fc8d1dab7752d23c`.
Manifest linux/amd64:
`sha256:2732ebf8f143dea17f30bdb1475e2be432c771b948b922c7b81dec1be1e7ea31`.
SBOM i provenance zweryfikowano względem rzeczywistych bajtów archiwum OCI.
Nie jest to weryfikacja podpisu kryptograficznego ani dowód publikacji GHCR.

# Porównanie skanu obrazu przed i po poprawce

Trivy 0.76.2 pobrał nową bazę, zaktualizowaną 2026-11-28 o 19:00 UTC.
Pierwszy skan dotyczył zachowanego archiwum wcześniejszego obrazu o indeksie
`sha256:ca5d7fd849a7b82bd9b971e3705a3cbcae34f23c38eae60b502fcac999741bf5`.
Jego integralność i atestacje sprawdzono ponownie przed porównaniem.
Drugi skan dotyczył nowego obrazu i użył tej samej bazy (`--skip-db-update`).
Oba zachowały `--severity HIGH,CRITICAL --exit-code 1`, bez pomijania CVE
ani podatności bez poprawek. Oba zakończyły się kodem **1**.

| Wynik Trivy | Przed | Po |
| --- | --- | --- |
| HIGH | 50 | 49 |
| CRITICAL | 0 | 0 |
| Unikalne CVE | 14 | 13 |
| Wystąpienia ze wskazaną FixedVersion | 1 | 0 |
| CVE-2026-124851 / libzstd1 | obecne | usunięte |

Nowe względem listopadowych skanów zgłoszenia dotyczą również OpenSSL.
Pozostałe wyniki nie mają wskazanej poprawionej wersji w tym skanie;
nie jest to dowód braku poprawek w każdej dystrybucji ani zgoda na ryzyko.
Historyczne 43 HIGH i obecne 49 HIGH po poprawce pochodzą z różnych baz
skanera. Kontrolowane porównanie tej poprawki to **50 → 49**, nie 43 → 49.
Dowody: trivy.json, trivy-after.json, oba pliki *-result.json oraz
scan-comparison.json z sumą SHA-256 bazy i listą usuniętych/dodanych CVE.

# Bloker zależności developerskich

Aktualne odczyty [PyPI diskcache](https://pypi.org/pypi/diskcache/json),
[PyPI DVC](https://pypi.org/pypi/dvc/json) i
[PyPI dvc-data](https://pypi.org/pypi/dvc-data/json) wskazały odpowiednio
5.6.3, 3.67.1 i 3.18.3. Rekord
[OSV PYSEC-2026-2447](https://api.osv.dev/v1/vulns/PYSEC-2026-2447)
nadal obejmuje diskcache do 5.6.3 i nie wskazuje poprawionego wydania.
Świeży pip-audit zgłosił ten sam advisory, bez fix_versions.
Dwa identyczne wpisy surowego raportu oznaczają jeden unikalny advisory.
Brak wydanej poprawki nie zmienia wyniku FAIL i nie otwiera publikacji.

# Granice wykonania

Nie wykonywano stagingu, commita, push, zmiany aliasów modeli, publikacji
obrazu ani konfiguracji zdalnego repozytorium. Nie rozpoczynano zajęć 10–13
ani RAG.

Publikacja samego kodu poprawki na GitHubie jest odrębną operacją od publikacji
obrazu Docker i wymaga osobnej zgody na staging, commit oraz push. Nie oznacza
zaliczenia bramek bezpieczeństwa ani akceptacji otwartych podatności. Zwykły
push uruchamia CI, ale sam nie publikuje obrazu.

Publikacja obrazu Docker pozostaje zablokowana przez niezaliczone bramki
bezpieczeństwa: 49 HIGH (13 CVE) w obrazie oraz podatność diskcache w profilu
developerskim pozostają nierozwiązane i niezaakceptowane. Poprawka wymaga
osobnego potwierdzenia w zdalnym CI; obraz można opublikować dopiero po sukcesie
wszystkich wymaganych bramek i osobnym ręcznym opt-in do publikacji obrazu.

Zmiany do przeglądu: Dockerfile, README.md, docs/CI_SUPPLY_CHAIN.pl.md i ten
raport. Lokalna docs/ASSESSMENT_EVIDENCE.pl.md pozostaje ignorowana.
Zastany notebook 01, wcześniejszy nieśledzony raport i dowody innych zajęć
nie należą do zakresu publikacji tej poprawki.
