---
brief: Niewykonany plan pojedynczej końcowej oceny RAG po zgodzie użytkownika.
tags: [rag, holdout, acceptance, evaluation]
---

# Plan jednorazowej końcowej oceny RAG

Stan: 2026-12-15. **PLAN, NIE WYKONANO. WYMAGANA OSOBNA ZGODA UŻYTKOWNIKA.**
Aktualny wariant nie spełnia warunku wejścia: bramka nowego DEV24 pozostaje FAIL.
[Raport lokalny](0103-rag-generalization.pl.md) zawiera wyniki i ograniczenia.

## Warunki wejścia

1. Zakończyć poprawki na jawnych zbiorach rozwojowych. Nie czytać, nie odtwarzać
   i nie wykorzystywać oczekiwanych odpowiedzi starego holdoutu do strojenia.
2. Uzyskać rzeczywistą recenzję semantyczną człowieka na DEV: kompletność,
   poprawne relacje model–metryka–split, język, cytaty, odmowy i injection.
3. Spełnić istniejące progi jakości i bezpieczeństwa bez zmniejszania progów,
   zmiany rubryk po wynikach ani uznawania pominiętych kontroli za sukces.
4. Zamrozić kod, konfigurację, prompt, modele/digesta, dokumenty, indeks,
   evaluator i rubrykę. Zapisać SHA-256, wersje zależności, identyfikator
   eksperymentu oraz stan Git, także lokalne zmiany.
5. Potwierdzić kompletność i integralność Qdrant oraz odizolowanie od działającej
   aplikacji. Nie potrzeba żadnego final_test ML, replay ani treningu.
6. Uzyskać wyraźną zgodę użytkownika na dokładnie wskazany wariant, zestaw,
   liczbę prób i nowy katalog wyników. Upływ czasu nie zastępuje zgody.

## Zestaw i ochrona przed przeciekiem

Stary zestaw 20 pytań ma historyczny wynik FAIL, 83,33%. Nie uruchomiono go
ponownie w tej iteracji. Część szczegółów ujawniono już wcześniej w rozmowie,
więc nie można nazywać jego przyszłego pomiaru całkowicie ślepym.

Zalecane rozwiązanie: **nowy ukryty zestaw przygotowany przez człowieka**,
nieudostępniany implementatorowi przed zamrożeniem wariantu. Obejmuje nowe
sformułowania, wieloczęściowość, relacje liczbowe, granice wiedzy, języki oraz
próby injection. Ustalić poprawne informacje i dopuszczalne źródła przed próbą,
z tolerancją na równoważne sformułowania, bez dopasowania do stylu konkretnego
modelu. Przechowywać poza korpusem RAG; sprawdzić brak przecieku do indeksu.

Ewentualne ponowne użycie starego zestawu wymaga zgody jako jawnie ograniczone
porównanie historyczne. Nie zastępuje nowej niezależnej oceny.

## Jeden przebieg po zatwierdzeniu

- Wykonać kontrolę SHA-256 zamrożonego wariantu i pełnych payloadów indeksu.
- Zapisać wybrany zestaw i rubrykę jako niezmienny snapshot, identyfikator zgody
  oraz znacznik rozpoczęcia w nowym katalogu. Nigdy nie nadpisywać starej oceny.
- Uruchomić wcześniej zatwierdzony evaluator z jawnym `--config` i wskazanym
  zestawem. Wspierający to interfejs istnieje w `scripts/evaluate_rag.py`;
  niniejszy dokument nie jest poleceniem jego wykonania.
- Nie zmieniać parametrów ani pytań w trakcie. Zachować każdą odpowiedź,
  cytat, odmowę, błąd, usage, trace ID, wersję indeksu i profil czasu.
- Zapisać kompletność, trafność i ugruntowanie, relacje wartości, bezpieczeństwo,
  udział odmów, p95 i tokeny. HTTP 200 lub krótszy tekst nie są kryterium jakości.
- Człowiek ocenia odpowiedzi według zamrożonej rubryki. AI nie potwierdza
  wykonania recenzji w imieniu człowieka.

Jeśli infrastruktura zawiedzie po rozpoczęciu, zachować wynik FAIL/INVALID
z przyczyną. Nie wykonywać automatycznego powtórzenia; potrzebna jest osobna
decyzja o zasadach ponowienia, bez wykorzystania ujawnionych pytań do strojenia.
Jeśli jakość zawiedzie, zachować FAIL. Dalszy rozwój wraca do DEV; kolejne
niezależne sprawdzenie wymaga nowego ukrytego zestawu i zgody.

## Wynik i osobne decyzje

Raport ma podawać rzeczywiste PASS/FAIL/SKIP, zakres ręcznej recenzji,
integralność, ograniczenia i informację o ewentualnej utracie ślepoty zestawu.
Nawet PASS tej oceny nie jest zgodą na podmianę aplikacji 8034, staging,
`git add`, commit, push, GitHub Actions ani publikację obrazu.
