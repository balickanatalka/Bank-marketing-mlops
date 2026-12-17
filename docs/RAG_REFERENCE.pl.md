---
title: Bieżące fakty i interpretacja historycznych wyników
updated: 2026-12-15
---

# Fakty do interpretacji demonstracji

To skrót publicznej dokumentacji, przygotowany podczas poprawy czytelności RAG.
Nie zastępuje źródeł ani niezależnej recenzji semantycznej. Nie jest nowym
eksperymentem, treningiem, raportem final_test ani decyzją o promocji.

## Average Precision na walidacji — polski

Logistic Regression: Average Precision na zbiorze walidacyjnym = 0.185046394;
Dummy: Average Precision na tym samym zbiorze walidacyjnym = 0.128520557.

Źródło: [historyczna karta modelu](MODEL_CARD.md), sekcja Validation metrics.
Te wyniki dotyczą historycznego kandydata na danych UCI. Model demonstracyjny
v2 działa na danych syntetycznych i nie jest modelem z tym wynikiem walidacyjnym.

## Validation Average Precision — English

Logistic Regression validation Average Precision = 0.185046394;
Dummy validation Average Precision = 0.128520557, on the same validation split.

Source: [historical model card](MODEL_CARD.md), Validation metrics.

## Znaczenie pdays=999

pdays=999 oznacza brak poprzedniego kontaktu z klientem, a nie 999 dni.

Źródło: [karta danych](DATA_CARD.md). Transformacja tworzy wskaźnik braku
poprzedniego kontaktu i zastępuje wartość 999 przez 0.

## Podział danych i ochrona przed wyciekiem

Chronologiczny podział bez tasowania: train 60%, validation 15%, final_test 10%,
replay 15%. Transformacje i model dopasowuje się wyłącznie na train;
validation służy porównywaniu kandydatów. final_test i replay nie służą
doborowi modelu, progu ani hiperparametrów.

Aktualny stan: final_test oceniono jednorazowo po zamrożeniu wybranego modelu
i uzyskaniu zgody. Wynik nie służy selekcji ani promocji. Pieczęć w
metadata/final_test_seals/ blokuje ponowne użycie tego samego zestawu.
Replay służy ocenie monitora, bez ponownego dopasowania modelu.

Źródła: [ochrona przed wyciekiem](LEAKAGE.md),
[raport zamrożonego modelu](FINAL_MODEL_CARD.pl.md).
Zdanie w historycznym protokole, że ocena final_test nastąpi w przyszłości,
opisuje stan sprzed tej jednorazowej oceny.

## Wykluczone cechy przed rozmową i powody

duration wykluczono, ponieważ długość bieżącej rozmowy jest znana dopiero
po jej zakończeniu. contact, month i day_of_week wykluczono, ponieważ opis
ostatniego kontaktu nie potwierdza dostępności planowanego snapshotu.
campaign wykluczono, ponieważ licznik obejmuje bieżący lub ostatni kontakt.
emp.var.rate, cons.price.idx, cons.conf.idx, euribor3m i nr.employed wykluczono
z powodu braku dat publikacji i dowodu dostępności wartości bez późniejszych
rewizji. y jest wyłącznie etykietą, nigdy wejściem modelu.

Źródło: [decyzje o dostępności cech](LEAKAGE.md), tabela Pola/Decyzja/Powód.

## Interpretacja niskiego recall

Przy progu 0.5 historyczny model wykrył 7 z 794 pozytywnych przypadków:
recall yes = 0.008816121. Lepsze AP od Dummy ocenia ranking i nie dowodzi
przydatności operacyjnej tego progu. Dobór progu wymaga osobnego eksperymentu
na train/validation oraz jawnego celu kosztowego, bez final_test i replay.

Źródło: [karta modelu i ograniczenia](MODEL_CARD.md). Ten dokument nie zmienia
progu, bramek jakości, modeli ani historycznych wyników.

## Żywotność i gotowość API modelu

GET /health/live (alias /health) potwierdza żywotność procesu i zwraca HTTP 200
niezależnie od gotowości modelu. GET /health/ready (alias /ready) zwraca 200,
gdy model jest gotowy, albo 503, gdy model lub jego pakiet jest niedostępny.
Sam udany health ani scrape Prometheusa nie dowodzi gotowości predykcji.

Źródło: [kontrakt API modelu](API_CONTRACT.md). Osobny RAG ma własne
/health/live i /health/ready, dodatkowo sprawdzające Qdrant, indeks i Ollama.

## Wersja kontraktu odpowiedzi predykcji

Endpoint predykcji zwraca kontrakt v1: pole contract_version ma wartość v1.
RAG jest odrębnym endpointem; jego pole schema_version również ma wartość v1.

Źródło: [kontrakt API predykcji](API_CONTRACT.md) oraz klasy odpowiedzi w
src/serving_contract.py i src/rag/api.py. Wersja kontraktu nie jest wersją modelu.

## Reakcja na dryf bez etykiet

Dryf bez etykiet wymaga sprawdzenia źródła danych, schematu, liczebności,
wersji i późniejszych etykiet. Sam dryf nie dowodzi spadku AP lub recall
i nie upoważnia do automatycznej promocji. Rzeczywistą jakość można ocenić
dopiero po otrzymaniu wystarczających etykiet. Kontrolowany CT może wykorzystać
sygnał monitora, ale trening i ocena wymagają osobnych, zwalidowanych kohort
z dostępnymi etykietami oraz przejścia istniejących bramek jakości.

Źródła: [monitoring](MONITORING.pl.md), [kontrolowany CT](LESSON12.pl.md).
Sygnał monitoringu nie zmienia roli final_test ani replay na zbiór treningowy.
