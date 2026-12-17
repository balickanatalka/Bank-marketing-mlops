---
title: Model zagrożeń lokalnego demonstratora ML
updated: 2026-12-03
---

# Zasoby i granice zaufania

Chronimy dane i holdouty, modele, konfigurację, alias champion, dziennik
wydań, historię Git i dostępność API. Użytkownik API jest niezaufany;
operator hosta, zatwierdzone źródła i niezależnie zachowane kotwice hashów
są zaufane. Manifest i receipt sprawdzają integralność względem kotwicy;
nie są podpisem wydawcy ani zabezpieczeniem przed administratorem hosta.

Granice: klient→FastAPI/router; router→stałe sloty BLUE/GREEN;
kontener→montaże RO; kontroler hosta→route.json i lokalny MLflow/SQLite;
Git/CI→zależności, model i obraz. Demo nie ma uwierzytelniania użytkowników
i nie jest przeznaczone do publicznego wystawienia.

# Scenariusze i zabezpieczenia

| Zagrożenie | Istniejąca kontrola | Ograniczenie / wymagany dowód |
| --- | --- | --- |
| Niepoprawne lub nadmierne wejście | Kontrakt v1, walidacja, limity routera, testy API | Brak ochrony całego hosta przed dużym ruchem |
| Podmiana modelu lub konfiguracji | Hash bundle/receipt/manifest, kontrola lineage | Kotwica musi być zaufana; brak podpisów |
| Wykonanie kodu przez artefakt/cache | Weryfikacja pakietu, skops, zaufane lokalne źródła | Niezaufane modele i cache są zabronione; otwarte zgłoszenie diskcache |
| SSRF lub przekierowanie predykcji | Stałe BLUE/GREEN, brak dowolnego URL w API | Operator może zmienić Compose; runtime-plan ma osobną kotwicę |
| Konflikt aliasu i routingu | Blokada OS, CAS, intent/receipt, blocked podczas zmian | Brak jednej transakcji dla MLflow i pliku |
| Awaria zatwierdzonego GREEN | Kolejne próby, rollback do zweryfikowanego BLUE | Potrzebny działający monitor, BLUE i router |
| Ukrycie nieudanej próby | Nowe pliki dowodów, łańcuch hashów, brak skipów w bramce | Administrator może zmienić cały lokalny dziennik |
| Ujawnienie danych w logach | Brak surowych rekordów w zdarzeniach routera/monitora | Logi procesu i ścieżki artefaktów pozostają lokalne |
| Podatna zależność/obraz | Skany, SBOM, blokujące bramki publikacji | Ostatnie udokumentowane skany były czerwone |
| Wyciek holdoutu | Wybór na validation, izolacja final_test/replay | Wymaga dyscypliny operatora; nie używać holdoutów do progów |

# Czego rollback nie naprawia

Utraty danych, błędnej metodologii, wycieku holdoutu, kradzieży sekretów,
uszkodzonego SQLite, niezgodnego schematu oraz awarii hosta, routera lub
wspólnego obrazu. Brak gotowego BLUE prowadzi do blokady, nie do fikcyjnego
sukcesu. Uszkodzony rejestr wymaga odtworzenia z zaufanej kopii i kontroli
lineage; nie należy ręcznie ustawiać aliasu, aby obejść receipt.

Właściciel: autor projektu. Reakcja: [runbook](RUNBOOK.pl.md).
Szczegóły otwartych problemów: [rejestr ryzyk](RISK_REGISTER.pl.md).
