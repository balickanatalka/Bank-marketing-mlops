---
title: Jednorazowy raport zamrożonego final_test
updated: 2026-12-15
---

# Status i przeznaczenie

PDF, s. 6 i 14, wymaga jednej końcowej oceny wybranego rozwiązania. Polecenie
`scripts.final_evaluation` realizuje ten etap oddzielnie od treningu, selekcji
i promocji. **2026-12-15 wykonano jednorazową ocenę UCI final_test** po sześciu
kontrolowanych eksperymentach i wyraźnej zgodzie użytkownika. Wynik zamrożonego
modelu zawiera [końcowa karta](FINAL_MODEL_CARD.pl.md). Holdout jest zużyty;
nie wolno używać go do dalszego doboru, strojenia ani promocji. Testy mechanizmu
korzystają z syntetyki.

# Zamrożenie bez odczytu etykiet final_test

Operator wskazuje wybrany bundle i zewnętrzny receipt SHA oraz metadane podziału
pochodzące z tego samego raw i konfiguracji. Freeze sprawdza pakiet, integralność
metadanych, wszystkie granice chronologicznego podziału i wcześniejszy brak
wykorzystania holdoutów. Nie otwiera pliku final_test.csv i nie wykonuje fit.

```powershell
$metaSha = (Get-FileHash -LiteralPath $metadanePodzialu -Algorithm SHA256).Hash.ToLowerInvariant()
$freeze = uv run --locked python -B -m scripts.final_evaluation freeze `
  --bundle $wybranyBundle --receipt-sha256 $receiptSha `
  --partitions $metadanePodzialu --partitions-sha256 $metaSha --execute | ConvertFrom-Json
```

Wspólny ledger pod `artifacts/final_evaluation/` rezerwuje konkretny holdout
dla zamrożonego modelu. Inny katalog wynikowy lub inny model nie umożliwiają
kolejnego doboru na tym samym holdoucie.
Przed scoringiem powstaje również mała, przenośna pieczęć w
`metadata/final_test_seals/<raw_sha256>.json`. Musi pozostać częścią repozytorium:
po świeżym klonie blokuje ponowną ocenę tej samej wersji raw, także po zmianie
formatowania CSV lub podziału danych. Nie zawiera danych, etykiet ani modelu.

# Jedna ocena i odtworzenie raportu

```powershell
uv run --locked python -B -m scripts.final_evaluation evaluate `
  --freeze $freeze.freeze --freeze-sha256 $freeze.freeze_sha256 `
  --final-csv $finalTestCsv --execute
```

Sprawdzany jest checksum rzeczywistych bajtów CSV i liczba wierszy. Model
otrzymuje wyłącznie swoje cechy; etykieta służy obliczeniu metryk. Raport zawiera
wynik modelu i stałego Dummy, wersję, source run ID, SHA danych i freeze.
`selection_permitted=false` i `promotion_permitted=false`: wynik nie trafia do
bramek wyboru modelu ani nie zmienia aliasu rejestru.

Ponowne wywołanie odczytuje zapisany raport (`ALREADY_REPORTED`) bez kolejnego
scoringu. Po rozpoczęciu oceny ledger jest zużyty również w razie awarii; zachowaj
`failure-*.json` i diagnozuj incydent. Usunięcie stanu nie jest procedurą retuningu.
Rejestr jakości nadal wymaga nieużywania holdoutu podczas selekcji — nie zmieniono
tych wcześniejszych bramek. Raport końcowy jest odrębnym etapem metodologicznym.
