---
title: Końcowy raport zamrożonego modelu UCI
updated: 2026-12-15
---

# Przeznaczenie i zakres

Akademicki ranking kontaktów przed rozmową, target `y=yes`, bez automatycznych
decyzji o osobach. Wybrany LogisticRegression używa skalowania, one-hot encoding
i wspólnej transformacji `pdays=999`; dziesięć cech przed kontaktem, bez `duration`
i `y`. Publiczne UCI Bank Marketing, CC BY 4.0, 41 188 × 21, maj 2008–listopad 2010.
Metryką wyboru była Average Precision na validation, przy niezmienionych
bramkach AP powyżej Dummy i recall co najmniej regresji referencyjnej.

# Zamrożenie i tożsamość

Wyboru dokonano z sześciu kontrolowanych eksperymentów, seed 42, bez tasowania:
train 24 712, validation 6 178, final_test 4 118, replay 6 180.
Validation: AP **0,185046394**, Dummy **0,128520557**, recall **0,008816121** (7/794).
Na zgodę użytkownika „Tak — zamroź ten model i wykonaj jeden raport końcowy”
model zamrożono i oceniono dokładnie raz. Nie przydzielono mu aliasu champion.

| Tożsamość | Wartość |
| --- | --- |
| Model / wersja | `bank-marketing-final-candidate` / `1` |
| Source MLflow run | `d49fa614fa18411d9fa547eda77cd305` |
| Kod treningu — czysta lokalna kopia audytowa | `bc27e679613430aeaa87a6c012a304b374aa7453` |
| SHA-256 raw UCI | `74adfc578bf77a7ff4bb1ba4a9f8709d9e3c6907342959c2c8416847e0afb4d8` |
| Receipt pakietu | `910220d1bbec82665d938f512f242cf4444a085bfe79a2801391f0d60e13ee03` |
| Freeze | `42e90a0e84b09508b6f00db40fbbd56edd7898a380038f4e5ccf8155f6462140` |
| SHA-256 final CSV tej kopii | `4d0531db6ebce1eaaf1445d6dbee60176df28b31ec5d0e4ae9586fae6117ea17` |

Commit kopii audytowej nie jest zatwierdzeniem zmian w głównym repozytorium.
CSV ma własny hash bajtów zapisu; raw i granice chronologicznego podziału
kotwiczą tożsamość danych niezależnie od końców linii Windows/Linux.

# Jednorazowy wynik final_test

4 118 rekordów, stały próg 0,5. Brak strojenia na tym wyniku.

| Metryka | LogisticRegression | Dummy |
| --- | ---: | ---: |
| Average Precision | 0,108787363 | 0,068237008 |
| ROC AUC | 0,583773652 | 0,500000000 |
| Recall yes | 0,064056940 | 0,000000000 |
| Precision yes | 0,339622642 | 0,000000000 |
| Accuracy | 0,927634774 | 0,931762992 |
| Macro F1 | 0,535036230 | 0,482338152 |
| Brier score | 0,067950582 | 0,068237008 |
| Lift w top 10% | 1,818479362 | nie raportowano |

Raport ma status `REPORT_ONLY`, `selection_permitted=false`,
`promotion_permitted=false`. Ponowne polecenie odtwarza zapisany raport;
przenośna pieczęć zużycia uniemożliwia wykorzystanie świeżego klonu jako resetu.
Publiczny agregat: [final_test_20261215.json](../reports/final_test_20261215.json).

# Ograniczenia i niewiarygodne zastosowania

AP spadło względem validation; częstość klasy również się zmieniła. Recall 6,41%
pomija większość pozytywnych przypadków. Wyższa accuracy Dummy ilustruje, dlaczego
sama accuracy nie wystarcza przy niezrównoważonych klasach. Historyczna domena,
nieznani powtarzający się klienci, `unknown`, brak pełnych timestampów i niepewna
dostępność cech ograniczają generalizację. Wynik nie dowodzi przyczynowej korzyści
kampanii, fairness ani bezpieczeństwa wdrożenia. Model wymaga jawnego kontraktu,
zgodnych zależności i weryfikacji pakietu przed deserializacją.

Wynik końcowy nie pozwala poprawiać obecnego modelu na tym samym holdoucie.
Nowa hipoteza wymaga nowego, niezależnego przyszłego okresu oceny.
[Historyczna karta walidacyjna](MODEL_CARD.md) dotyczy innego source run i zachowuje
swoje oryginalne metryki; nie podmieniono jej tożsamości nowym raportem.
