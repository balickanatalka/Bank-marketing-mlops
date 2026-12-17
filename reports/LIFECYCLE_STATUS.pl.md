---
title: Zweryfikowany stan demonstratora CT i sygnału dryfu
updated: 2026-12-15
---

# Zakres wyniku

To zapis lokalnego przebiegu na nowych kohortach syntetycznych. Nie opisuje
wdrożenia produkcyjnego ani zmiany historycznego championa UCI.

Kwalifikacja bieżącego kodu: `artifacts/lesson12/compliance-checks-release-20261215-0780fd43/checks.json`,
SHA-256 `1e6a3e2cd3c08a233150b5024aa9418f725fdf224b42b4412eaf018530614ebc`.
Wiąże kod, runtime, konfigurację i rzeczywiste niepominięte testy.

| Scenariusz | Zaobserwowana decyzja |
| --- | --- |
| Poprawny challenger i pełne etykiety | PROMOTED |
| Regresja kandydata | REJECT |
| Awaria aktywacji | ROLLED_BACK |
| Brak etykiet | BLOCKED |
| Błędna suma kontrolna danych | BLOCKED |

Raport źródłowy: `artifacts/lesson12/compliance-demo-release-20261215-0780fd43/summary.json`.
Powtórne zdarzenie nie rozpoczyna drugiego treningu.

# Ostatni sygnał dryfu

Osobny przebieg `artifacts/lesson12/compliance-drift-release-20261215-0780fd43/decision.json`
wykrył dwa kolejne oznaczone okna dryfu i uruchomił CT: wynik PROMOTED,
końcowe HTTP 200, wersja 2, 200 ukończonych par shadow.
SHA-256 sygnału: `dbe35d6506fe2928aab3792caae2f9ece98dab06f17eb0eb19e0ff2a0ca5fcc9`.
Okna monitoringu były wyłącznie sygnałem. Trening i ocena użyły innych,
zwalidowanych kohort; final_test i replay nie weszły do CT.

Promocję ograniczały dotychczasowe bramki: minimum 200 rekordów treningowych,
100 ocenianych, po 10 każdej klasy, AP powyżej Dummy, brak spadku AP i recall
na nowym oknie i anchor validation, shadow bez błędów oraz p95 ≤500 ms.
Nie obniżono progów. `security_accepted=false`, `production_deployed=false`.
Pełne raporty pozostają lokalne; publiczny dokument zawiera tylko agregaty.
