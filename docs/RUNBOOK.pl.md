---
title: Runbook awarii syntetycznego wydania BLUE/GREEN
updated: 2026-12-03
---

# Wykrycie i diagnoza

Operator: autor projektu. Objaw: błędy `/v1/predict`, zła wersja modelu,
przekroczenie czasu lub `/health/ready` zwracające 503. Dziennik wydania
`journal/*.json` wskazuje release ID, kolejne próby, alert i fazę wycofania.
Porównaj manifest, route.json, aliasy oraz receipt. Posługuj się niezależnie
zachowanymi hashami; nie twórz nowej kotwicy dla podejrzanego pliku.
Logów i plików nie usuwaj ani nie nadpisuj; nie publikuj lokalnych ścieżek,
baz, danych wejściowych ani sekretów.

# Reakcja

1. Dla zatwierdzonego GREEN uruchom monitor opisany w
   [etapie 5](LESSON10_STAGE5.pl.md#uruchomienie-dla-wybranego-demonstratora).
   Przy trzech błędach wycofanie następuje automatycznie.
2. Jeżeli faza to `rollback_failed`, zachowaj 503 i ustal przyczynę:
   brak BLUE, zajęty ruch, niezgodny receipt, alias lub integralność.
3. Po przywróceniu zależności wykonaj to samo polecenie z `--resume`.
   Nie używaj `Controller.recover()` dla zatwierdzonego GREEN.
4. Brak applied receipt lub nieznany alias wymaga ręcznej diagnozy
   i zaufanej kopii stanu; nie zmieniaj ręcznie historii MLflow.
5. Jeżeli przerwano samą promocję, a dziennik nie ma `committed`, stosuj
   procedurę recover z [etapu 4](LESSON10_STAGE4.pl.md).

# Potwierdzenie odtworzenia

Wymagane jednocześnie: `rollback_committed`, champion=1/challenger=2,
active BLUE v1, gotowość BLUE i poprawna predykcja v1 przez router z właściwym
ID żądania. Sama odpowiedź liveness 200 nie oznacza odzyskania modelu.
Raportuj licznik nieudanych prób i czas `attempt_seconds`. Po wznowieniu
raportuj również czas UTC od `detected_at` do `restored_at`, z zaznaczeniem
możliwego wpływu zmiany zegara systemowego.

# Zamknięcie incydentu

Zapisz release ID, fazę awarii, czasy wykrycia i odtworzenia, przyczynę,
receipt i wyniki weryfikacji. Zachowaj nieudaną próbę. Naprawę GREEN
kwalifikuj w nowym wydaniu z kompletem pierwotnych bramek.
Nie używaj final_test ani replay do strojenia progu lub wyboru wersji.
Nie deklaruj SLO na podstawie pojedynczego testu — pomiar SLO z planu
wymaga osobnego przebiegu trwającego 30 minut.

# Alerty monitoringu — zajęcia 11

Opis metryk, okien i SLI/SLO: [monitoring](MONITORING.pl.md).
W Prometheus sprawdź `/targets`, `/alerts` i wyrażenie
`bank:prediction_latency_p95_seconds:5m`. `up=1` oznacza udany scrape;
nie gwarantuje predykcji ani gotowości modelu.

- **BankPredictionErrors:** przejdź od request_id/trace_id do model.select
  i model.predict; sprawdź gotowość, wersję i receipt. Dla zatwierdzonego
  GREEN zastosuj powyższą procedurę rollbacku, zachowując pierwotne bramki.
- **BankAPIUnavailable:** sprawdź proces, sieć i port. Sam restart monitora
  nie przywraca modelu. Po naprawie wymagaj ready i rzeczywistej predykcji.
- **BankDataDrift:** sprawdź dwa odrębne okna, minimum próbki, referencję
  i kategorię unknown. Poczekaj na etykiety i porównaj AP/recall z kontekstem.
  Dryf nie upoważnia do automatycznej promocji lub użycia holdoutu do strojenia.

Raport nieważny lub starszy niż 15 min daje bank_window_report_valid=0.
Nie interpretuj brakujących metryk jakości jako wyniku 0. Po odtworzeniu
API uwzględnij okno 5 min: alert błędów nie musi zniknąć natychmiast.
Nowy demonstrator monitoringu nie ma aliasu champion ani wdrożenia GREEN;
jego test błędnego receipt odtwarza tę samą, poprawną wersję API.

# Cykl CT — zajęcia 12

Instrukcja i wyzwalacz: [cykl życia](LESSON12.pl.md).

- **BLOCKED przed fit:** sprawdź sumy kontrolne, role, liczby klas,
  labels_available_at i rozłączność/chronologię. Nie zmieniaj roli replay
  na ct_train, aby obejść blokadę. Powtórne stare okno oceny nie jest nowym.
- **REJECT:** odczytaj gate.reasons i metryki tego samego nowego okna oraz
  anchor validation. Zachowaj championa; nie zmieniaj progu na podstawie
  wyniku odrzuconego kandydata.
- **ROLLED_BACK:** sprawdź journal, alias champion=1, active BLUE i final_http.
  Wstrzyknięta awaria GREEN daje rzeczywiste ready=503, zapis request ID
  i potwierdzony powrót predykcji BLUE v1/200.
- **BLOCKED_INCOMPLETE lub nieznany stan:** nie uruchamiaj automatycznie
  ponownie treningu ani ręcznej zmiany aliasu. Zachowaj consumed.json,
  rejestr, active.json i dziennik; porównaj receipt i kontekst cyklu.

Fabryka CT weryfikuje pełny bundle i runtime; zepsuty pakiet pozostawia
live=200, ready/predict=503. Hash nie jest podpisem wydawcy.
Sama wysoka jakość syntetyczna nie kwalifikuje modelu do prawdziwych klientów.
Proxy AP, także z przedziałem modelowym, nie może zastępować etykiet.

# Błąd automatycznego demo po publikacji

Pobierz artefakt CI `delivery-evidence`. Porównaj `registry-digest.json`,
`report.json` lub `failure.json` z digestem kandydata w logu `publish`.
Brak raportu PASS oznacza brak potwierdzenia dostarczenia, nawet jeśli tag
obrazu istnieje już w GHCR. Nie zmieniaj championa ani progów, aby obejść błąd.
Przy błędzie pobierania/tożsamości sprawdź dostępność i digest rejestru;
przy błędzie HTTP sprawdź readiness, receipt i zgodność środowiska modelu.
Demo korzysta z nowego modelu syntetycznego i unikalnego kontenera; nie
przełącza istniejącej usługi. Po poprawce wymagaj pełnego nowego przebiegu
z niezmienionymi bramkami, zamiast uznawać sam udany push za wynik końcowy.

# Dryf uruchamiający CT i końcowy test

Przy dwóch świeżych oknach dryfu użyj mostu `scripts.trigger_drift_ct` i nowych
oznaczonych kohort. Zachowaj stały `--controller`, aby nie utracić historii
championa i wykorzystanych ocen. `BLOCKED_NO_CONFIRMED_DRIFT` nie uruchamia
treningu; diagnozuj aktualność, liczebność, etykiety i zgodność referencji.
Wynik REJECT/BLOCKED nie upoważnia do obniżenia progów ani użycia replay.

Końcowy UCI final_test jest oddzielnym, jednorazowym raportem po zamrożeniu
wybranego rozwiązania. [Procedura](FINAL_EVALUATION.pl.md) nie zmienia aliasów.
Po błędzie oceny zachowaj consumed/failure; nie usuwaj ledgeru w celu ponowienia
doboru modelu na ujawnionym holdoucie.
