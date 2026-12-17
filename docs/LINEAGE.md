---
title: Lineage od działającego API do kodu, danych i eksperymentu
updated: 2026-12-15
---

# Początek: rzeczywiście załadowany model

`GET /model-info` zwraca nazwę, wersję, próg i bezpieczne identyfikatory modelu
załadowanego do pamięci procesu. Bez poprawnego modelu zwraca 503. Nie odczytuje
przy każdym żądaniu ruchomego aliasu. Pole null oznacza, że dany format nie
udostępnił identyfikatora; nie należy go dopowiadać na podstawie starego raportu.

| Z odpowiedzi / dowodu | Przejście do źródła |
| --- | --- |
| model_name, model_version | Wersja w LocalRegistry/MLflow wskazana przez evidence lub receipt eksportowanego bundle |
| source_run_id | Źródłowy run MLflow i wynik w summary.json kontrolowanych eksperymentów |
| git_sha | Kod wybranego eksperymentu; dirty=true wymaga również zachowanych źródeł i hashów |
| raw_sha256 | Manifest UCI z adresem źródła, licencją i oryginalnym checksum; syntetyka ma osobny jawny scope |
| data_config_sha256, protocol_sha256 | Kopie konfiguracji danych i protokołu w pakiecie oraz ich hashe |
| uv_lock_sha256 | Lock źródłowego eksperymentu, wraz z zapisanymi wersjami zależności |

API korzysta z jednej jawnej wersji albo zweryfikowanego bundle. Alias w registry
nie dowodzi sam w sobie, że proces już przeładował tę wersję: porównaj odpowiedź
API, receipt i rzeczywistą konfigurację uruchomienia. Historia przyjęcia i cofnięcia
aliasu pozostaje w receipt/dzienniku kontrolera.

# Obraz i nietrwałe demo CI

Artefakt `delivery-evidence` wiąże opublikowany `ghcr.io/...@sha256:...` z
`report.json` stagingu. Raport zachowuje wersję i parametry modelu, metryki,
source/packaging run ID, model/receipt SHA, syntetyczny manifest danych,
konfiguracje i hashe źródeł/locka oraz Git SHA. Te identyfikatory pozostają
dostępne po usunięciu runnera; dane i modele nie trafiają do uploadu.

Ten staging wymaga czystego, zatwierdzonego kodu (`working_tree_dirty=false`),
aby Git SHA pozwalał odtworzyć źródła. Nie publikuje arbitralnego dirty checkoutu.
Sam digest obrazu nie zawiera modelu: model pozostaje osobnym mountem, dlatego
raport musi wiązać **oba** artefakty. Brak lub niespójny lineage blokuje PASS.

# Kontrolowany CT

`active.json` → receipt SHA → manifest/model → registry i source run ID →
`context.json` → polityka, źródła i trzy kohorty z hashami. Kolejny champion
zachowuje parent receipt; numer 1/2 bez identyfikatora cyklu nie jest globalną
wersją. Most dryfu dodaje do zdarzenia `monitoring_signal` z hashami dwóch
okien i referencji, a raport `drift-*.json` łączy sygnał z decyzją CT.

Monitoring/replay nie stają się treningiem. CT przyjmuje wyłącznie osobne role
ct_train, ct_evaluation i anchor_validation z dostępnymi etykietami. Końcowy
final_test jest [osobnym raportem](FINAL_EVALUATION.pl.md), bez prawa promocji.

Hash jest dowodem integralności względem zaufanej kotwicy, nie podpisem autora.
Podpis kryptograficzny i niezależna weryfikacja tożsamości nie są tu deklarowane.
