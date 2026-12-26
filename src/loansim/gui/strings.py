"""Small presentation catalog; widgets use keys so English can be added later."""

import re
from decimal import Decimal

PL = {
    "app_name": "LoanSim",
    "data_menu": "Dane",
    "backup_create": "Utwórz kopię bazy…",
    "backup_restore": "Przywróć bazę z kopii…",
    "backup_filter": "Kopia LoanSim (*.sqlite3)",
    "backup_error_title": "Kopia bazy",
    "backup_extension_error": "Wybierz nazwę pliku z rozszerzeniem .sqlite3.",
    "backup_exists": "Ten plik już istnieje. Wybierz inną nazwę kopii.",
    "backup_saved": "Zapisano kopię bazy: {path}",
    "backup_error_invalid": "Wybrany plik nie jest prawidłową kopią bazy LoanSim.",
    "backup_error_changed": "Wybrana kopia zmieniła się po sprawdzeniu. Wybierz ją ponownie.",
    "backup_error_version": "Wersja schematu kopii nie jest obsługiwana przez tę aplikację.",
    "backup_error_owner": "Plik bazy musi należeć do bieżącego użytkownika Windows.",
    "backup_error_acl": "Nie można ustawić prywatnych uprawnień pliku lub katalogu.",
    "backup_error_sidecar": (
        "Baza jest używana przez SQLite. Zamknij inne połączenia i spróbuj ponownie."
    ),
    "backup_error_migration_sidecar": (
        "Poprzednia baza ma plik dziennika SQLite. Zamknij inne połączenia i "
        "sprawdź odzyskiwanie danych przed migracją."
    ),
    "backup_error_migration_ambiguous": (
        "Wykryto dwie bazy bez potwierdzonej migracji. Zachowano obie; "
        "wybór aktywnej bazy wymaga ręcznego sprawdzenia."
    ),
    "backup_error_migration_changed": (
        "Poprzednia baza zmieniła się podczas migracji. Zachowano obie kopie; "
        "sprawdź je przed ponowieniem."
    ),
    "backup_error_generic": "Nie udało się wykonać operacji na bazie: {detail}",
    "backup_unavailable_migration": (
        "Najpierw rozwiąż błąd migracji katalogu danych i uruchom aplikację ponownie."
    ),
    "restore_confirm_title": "Przywracanie bazy",
    "restore_confirm_question": (
        "Kopia została sprawdzona. Zastąpić bieżącą bazę? "
        "Przed zmianą zostanie zachowana kopia awaryjna. "
        "Niezapisane dane formularza zostaną utracone, a aplikacja zamknięta."
    ),
    "restore_done_title": "Baza przywrócona",
    "restore_done": "Przywrócono bazę. Kopia awaryjna: {path}. Uruchom aplikację ponownie.",
    "empty": "—",
    "tab_simulation": "Symulacja",
    "tab_results": "Wyniki",
    "tab_history": "Historia",
    "tab_templates": "Szablony",
    "tab_historical": "Dane historyczne",
    "historical_intro": (
        "Symulacja według założeń użytkownika. Lokalny CSV nie jest weryfikowanym "
        "źródłem; reset stopy następuje co miesiąc. Wprowadź kwotę, okres, marżę "
        "(ułamek roczny), nadpłaty i koszty na karcie Symulacja."
    ),
    "historical_series": "Wersja szeregu CSV",
    "historical_import_short": "Importuj CSV",
    "historical_start_date": "Data startu (RRRR-MM-DD)",
    "historical_import": "Importuj CSV UTF-8",
    "historical_delete": "Usuń wersję",
    "historical_run": "Uruchom backtest",
    "historical_unverified": (
        "Źródło podane przez użytkownika jest niezweryfikowane. "
        "Wynik nie odtwarza oferty ani harmonogramu banku."
    ),
    "historical_period": "Miesiąc",
    "historical_observed": "Obserwacja",
    "historical_published": "Publikacja",
    "historical_percent": "Stopa indeksu (%)",
    "historical_kind": "Klasyfikacja",
    "historical_imported": "Zaimportowano niezmienną wersję CSV: {hash}.",
    "historical_ready": (
        "Symulacja według założeń użytkownika; miesięczny reset, źródło "
        "niezweryfikowane. Okresy historyczne: {historical}; "
        "przyszłe przy stałej stopie: {future}."
    ),
    "historical_missing": "Brak stopy opublikowanej przed początkiem miesiąca: {detail}",
    "historical_stale": "Wybrana publikacja jest starsza niż 31 dni: {detail}",
    "historical_linked": "Nie można usunąć: wersja jest powiązana z zapisanym scenariuszem.",
    "historical_template_linked": "Nie można usunąć: wersja jest powiązana z szablonem.",
    "historical_deleted": "Usunięto wybraną wersję szeregu.",
    "historical_detached": (
        "Zmieniona stopa tworzy ścieżkę hipotetyczną; powiązanie wyniku z CSV usunięto."
    ),
    "historical_delete_title": "Usuwanie wersji CSV",
    "historical_delete_question": "Usunąć wersję CSV bez powiązanych scenariuszy?",
    "historical_csv_filter": "Pliki CSV (*.csv)",
    "tab_comparison": "Porównanie",
    "tab_sensitivity": "Wrażliwość",
    "tab_time_value": "Wartość pieniądza",
    "tab_risk": "Ryzyko i stres",
    "tab_optimization": "Optymalizacja",
    "tab_break_even": "Próg opłacalności",
    "nav_heading": "Nawigacja",
    "nav_menu": "Nawigacja — wybierz widok",
    "nav_menu_short": "Widoki",
    "nav_group_main": "Praca",
    "nav_group_scenarios": "Scenariusze",
    "nav_group_data": "Dane",
    "nav_group_analysis": "Analizy",
    "scenario": "Scenariusz",
    "default_scenario_name": "Nowa symulacja",
    "name": "Nazwa",
    "color": "Kolor (#RRGGBB)",
    "notes": "Notatki",
    "property": "Nieruchomość",
    "price": "Cena (PLN)",
    "down_payment": "Wkład własny (PLN)",
    "purchase_loan": "Kwota kredytu (PLN)",
    "down_fraction": "Udział wkładu (0–1)",
    "ltv": "LTV (0–1)",
    "loan": "Kredyt",
    "term_months": "Okres (miesiące)",
    "start_date": "Data rozpoczęcia (RRRR-MM-DD)",
    "installment": "Rodzaj rat",
    "rate": "Oprocentowanie",
    "rate_type": "Model stopy",
    "nominal_annual": "Stopa nominalna roczna (np. 0.07)",
    "index_annual": "Indeks początkowy",
    "margin": "Marża",
    "index_name": "Nazwa indeksu",
    "fixed_months": "Okres stały (miesiące)",
    "follow_on_nominal": "Stopa po okresie stałym (scenariusz)",
    "as_of_date": "Stan wiedzy na dzień",
    "overpayments": "Nadpłaty",
    "regular_extra": "Stała nadpłata (PLN)",
    "monthly_cap": "Limit miesięczny (PLN)",
    "response": "Efekt nadpłaty",
    "charges": "Koszty dodatkowe",
    "calculate": "Oblicz",
    "add": "Dodaj",
    "remove": "Usuń zaznaczony",
    "lock": "Zablokuj",
    "origin_missing": "Brak",
    "origin_entered": "Wprowadzone",
    "origin_derived": "Wyliczone",
    "locked_tooltip": "Wartość wprowadzona i zablokowana",
    "entered_annuity": "Rata równa wprowadzona (PLN)",
    "estimated_annuity": "Szacowana rata równa (PLN)",
    "installment_annuity": "Raty równe",
    "installment_declining": "Raty malejące",
    "rate_fixed": "Stała",
    "rate_variable": "Zmienna",
    "rate_periodic_fixed": "Okresowo stała → stała",
    "rate_periodic_variable": "Okresowo stała → zmienna",
    "manual_index": "Indeks ręczny",
    "rate_path": "Dalsza ścieżka indeksu",
    "rate_path_headers": "Okres|Indeks|Rodzaj|Źródło|Obserwacja|Publikacja",
    "add_rate": "Dodaj obserwację",
    "remove_rate": "Usuń obserwację",
    "response_shorten": "Skróć okres",
    "response_lower": "Obniż ratę",
    "one_time": "Nadpłaty jednorazowe",
    "one_time_headers": "Okres|Kwota (PLN)",
    "add_extra": "Dodaj nadpłatę",
    "remove_extra": "Usuń nadpłatę",
    "charge_headers": "Nazwa|Kwota|Kategoria|Częstość|Źródło środków|Odbiorca|Od|Do",
    "add_charge": "Dodaj koszt",
    "remove_charge": "Usuń koszt",
    "validation_error": "Błąd walidacji",
    "observation_hypothetical": "Hipotetyczna",
    "observation_historical": "Historyczna",
    "charge_mandatory": "Obowiązkowy kredytowy",
    "charge_optional": "Opcjonalny kredytowy",
    "charge_acquisition": "Zakup",
    "cadence_once": "Jednorazowy",
    "cadence_monthly": "Co miesiąc",
    "funding_own": "Środki własne",
    "funding_financed": "Finansowany",
    "payee_lender": "Kredytodawca",
    "payee_other": "Inny",
    "default_charge_name": "Koszt",
    "manual_source": "ręcznie wprowadzony",
    "follow_on_source": "scenariusz użytkownika",
    "open": "Otwórz",
    "duplicate": "Utwórz kopię",
    "template_create": "Utwórz szablon",
    "template_apply": "Otwórz jako nową symulację",
    "template_rename": "Zmień nazwę",
    "template_delete": "Usuń szablon",
    "template_intro": (
        "Szablony powstają z zapisanych scenariuszy w Historii. "
        "Otwórz szablon, edytuj dane i naciśnij Oblicz."
    ),
    "templates_empty": "Brak szablonów. Utwórz pierwszy z zapisanego scenariusza w Historii.",
    "template_tooltip": "Utworzono: {created}",
    "template_name_title": "Nazwa szablonu",
    "template_name_prompt": "Podaj nazwę szablonu:",
    "template_name_invalid": "Nazwa szablonu musi mieć 1–80 znaków.",
    "template_created": "Szablon utworzony",
    "template_applied": "Szablon otwarty jako nowa symulacja. Oblicz wynik po sprawdzeniu danych.",
    "template_result_pending": "Nowa symulacja z szablonu: sprawdź dane i naciśnij Oblicz.",
    "template_missing": "Nie znaleziono szablonu",
    "template_list_failed": "Nie można odczytać listy szablonów.",
    "template_create_failed": "Nie można utworzyć szablonu: {detail}",
    "template_open_failed": "Nie można otworzyć szablonu: {detail}",
    "template_rename_failed": "Nie można zmienić nazwy szablonu: {detail}",
    "template_delete_failed": "Nie można usunąć szablonu: {detail}",
    "template_error_integrity": "Kontrola integralności zapisanych danych nie powiodła się.",
    "template_error_changed": "Scenariusz źródłowy zmienił się podczas tworzenia szablonu.",
    "template_error_missing": "Nie znaleziono wymaganego scenariusza, szablonu lub źródła CSV.",
    "template_error_historical": "Nie można potwierdzić historycznych danych i źródła CSV.",
    "template_error_generic": "Sprawdź zapisane dane i spróbuj ponownie.",
    "template_delete_title": "Usunięcie szablonu",
    "template_delete_question": "Czy na pewno usunąć wybrany szablon?",
    "template_deleted": "Szablon usunięty",
    "delete": "Usuń",
    "compare": "Porównaj wybrane",
    "export_pdf": "Eksportuj PDF",
    "export_xlsx": "Eksportuj XLSX",
    "export_pdf_filter": "Plik PDF (*.pdf)",
    "export_xlsx_filter": "Arkusz Excel (*.xlsx)",
    "export_replace_title": "Zastąpić plik?",
    "export_replace_question": "Plik już istnieje. Czy zastąpić go nowym raportem?",
    "export_extension_error": "Wybierz nazwę pliku z rozszerzeniem {extension}.",
    "export_error_title": "Nie można wyeksportować raportu",
    "export_success": "Zapisano raport: {path}",
    "export_stale_comparison": "Porównanie zmieniło się w historii. Otwórz je ponownie.",
    "export_stale_scenario": "Zapisany scenariusz zmienił się w historii. Otwórz go ponownie.",
    "group_all": "Wszystkie grupy",
    "group_ungrouped": "Bez grupy",
    "group_placeholder": "Nazwa grupy (puste usuwa przypisanie)",
    "group_assign": "Przypisz grupę",
    "sensitivity_open": "Mapa wrażliwości",
    "time_value_open": "Wartość bieżąca",
    "time_value_choose_scenario": "Wybierz zapisany scenariusz w Historii.",
    "time_value_loading": "Wczytywanie zapisanego scenariusza do analizy.",
    "time_value_scenario": "Scenariusz: {name}; silnik zapisu: {version}.",
    "time_value_notice": (
        "Wpisz niezależne, stałe stopy roczne efektywne jako ułamki (0.20 = 20%). "
        "Dopuszczalny zakres: od -0.99 do 1.00. Ujemna inflacja oznacza deflację, "
        "a ujemne dyskonto zwiększa wartość przyszłych wypływów. Wyniki to "
        "wartości netto przepływów kredytu w PLN okresu 0, bez kosztów nabycia; "
        "nie są prognozą ani rekomendacją. Znak ≈ oznacza skrócony zapis bardzo dużej kwoty."
    ),
    "time_value_inflation_label": "Inflacja roczna efektywna (ułamek)",
    "time_value_discount_label": "Dyskonto roczne efektywne (ułamek)",
    "time_value_run": "Oblicz wartości netto",
    "time_value_invalid_rates": (
        "Podaj obie stopy jako liczby od -0.99 do 1.00 (od -99% do +100%)."
    ),
    "time_value_analysis_failed": "Nie można obliczyć analizy z zapisanego wyniku.",
    "time_value_nominal_result": "Nominalny koszt finansowania przy 0%: {amount} PLN",
    "time_value_inflation_result": "Koszt po założonej inflacji: {amount} PLN",
    "time_value_present_result": "Wartość bieżąca netto: {amount} PLN",
    "time_value_table_name": "Miesięczne przepływy kredytu i ich wartości bieżące",
    "time_value_headers": (
        "Miesiąc|Przepływ kredytu (PLN)|Po inflacji (PLN okresu 0)|Po dyskoncie (PLN okresu 0)"
    ),
    "risk_open": "Ryzyko i stres",
    "optimization_open": "Szukaj wariantów",
    "break_even_open": "Porównaj koszt przy zmianie stóp",
    "break_even_choose_pair": "Wybierz porównywalną parę: plan stały i zmienny.",
    "break_even_incomparable": "Próg opłacalności: N/D (różne warunki bazowe: {reasons}).",
    "break_even_pair": "Plan stały: {fixed}; plan zmienny: {variable}",
    "break_even_pair_outdated": (
        "Historia scenariuszy została odświeżona. Otwórz parę ponownie z porównania."
    ),
    "break_even_assumption": (
        "Hipotetyczne stopy nominalne zmieniają się skokowo w miesiącach kontrolnych. "
        "Komórki pokazują koszt zmiennego minus koszt stałego w PLN. "
        "Kolor pokazuje przewagę kosztową tylko przy podanych założeniach. "
        "Przekroje pokazują przedziały między próbkami, bez wyznaczania pozornie dokładnego progu."
    ),
    "break_even_first_control": "Pierwszy zmieniany miesiąc",
    "break_even_first_axis": "Wartości pierwszej stopy (np. 0.05;0.06)",
    "break_even_second_control": "Drugi zmieniany miesiąc",
    "break_even_second_axis": "Wartości drugiej stopy (np. 0.06;0.07)",
    "break_even_tolerance": "Próg bliskości kosztów (PLN, opcjonalnie)",
    "break_even_month": "Miesiąc {month}",
    "break_even_two_months": "Do siatki potrzeba co najmniej dwóch miesięcy stopy.",
    "break_even_count": "Liczba komórek: {count} (limit 225)",
    "break_even_count_unavailable": "Liczba komórek: N/D (sprawdź osie)",
    "break_even_run": "Oblicz siatkę kosztów",
    "break_even_input_error": "Niepoprawne parametry siatki: {detail}",
    "break_even_run_error": "Nie można obliczyć siatki: {detail}",
    "break_even_unavailable": "N/D",
    "break_even_fixed": "Stała {difference}",
    "break_even_variable": "Zmienna {difference}",
    "break_even_equal": "Równość {difference}",
    "break_even_near": "Blisko",
    "break_even_slice": "Przekrój po drugiej stopie przy pierwszej stopie:",
    "break_even_slice_row": "{value}",
    "break_even_no_grid": "Oblicz siatkę, aby zobaczyć przecięcia.",
    "break_even_no_crossing": "Brak przecięć w próbkowanym przekroju.",
    "break_even_crossings": "Przedziały przecięć w próbkach: {intervals}",
    "rate_path_axis_rate": "Stopa nominalna roczna",
    "rate_path_axis_month": "Miesiąc",
    "rate_path_header_month": "Miesiąc",
    "rate_path_header_rate": "Stopa nominalna roczna",
    "rate_path_add": "Dodaj punkt",
    "rate_path_remove": "Usuń punkt",
    "optimization_choose_scenario": "Oblicz scenariusz nieruchomości, aby uruchomić wyszukiwanie.",
    "optimization_scenario": "Scenariusz bazowy: {name}",
    "optimization_current_plan": "Bieżący plan stopy",
    "optimization_assumption": (
        "Wszystkie kombinacje są jawne; brak losowego próbkowania. Cele Pareto to koszt "
        "finansowania, gotówka na start i maksymalna obowiązkowa rata z opłatami. "
        "Koszt finansowania obejmuje odsetki i modelowane opłaty kredytowe. "
        "Znacznik najniższego kosztu dotyczy tylko tej samej grupy wkładu i kwoty kredytu. "
        "Wyniki dla "
        "różnych wkładów i przyszłych stóp są warunkowe i nie stanowią porady kredytowej. "
        "Zapisane plany stopy służą jako wejście i są przeliczane bieżącym silnikiem."
    ),
    "optimization_down_payments": "Wkłady własne (PLN, średniki)",
    "optimization_terms": "Okresy (miesiące, średniki)",
    "optimization_extras": "Miesięczne nadpłaty (PLN, średniki)",
    "optimization_installments": "Rodzaje rat",
    "optimization_rate_plans": "Plany stopy z zapisanych scenariuszy",
    "optimization_max_outflow": "Maks. miesięczny wypływ (PLN)",
    "optimization_max_mandatory": "Maks. obowiązkowa rata z opłatami (PLN)",
    "optimization_max_cash": "Maks. gotówka na start (PLN)",
    "optimization_run": "Oceń wszystkie warianty",
    "optimization_count": "Liczba kombinacji: {count} (limit 1000)",
    "optimization_count_unavailable": "Liczba kombinacji: N/D (uzupełnij osie)",
    "optimization_too_many": "Siatka przekracza limit 1000 wariantów.",
    "optimization_input_error": "Niepoprawne osie lub ograniczenia: {detail}",
    "optimization_run_error": "Nie można ocenić wariantów: {detail}",
    "optimization_unavailable": "N/D",
    "optimization_pareto": "Front Pareto",
    "optimization_feasible": "Wykonalny",
    "optimization_group_cheapest": "Najniższy koszt w tej grupie wkładu",
    "optimization_conditional": "Warunkowy dla ścieżki stopy",
    "optimization_chart_name": "Koszt finansowania i gotówka na start; trzeci cel w tabeli",
    "optimization_cost_axis": "Koszt finansowania",
    "optimization_cash_axis": "Gotówka na start",
    "optimization_headers": (
        "ID|Wkład własny|Okres|Raty|Plan stopy|Nadpłata|Koszt finansowania|"
        "Gotówka na start|Maks. rata z opłatami|Maks. wypływ|Spłata (mies.)|Status"
    ),
    "risk_choose_scenario": "Oblicz scenariusz, aby ocenić ryzyko.",
    "risk_scenario": "Scenariusz: {name}",
    "risk_assumption": (
        "Wyniki są hipotetycznymi szacunkami, nie prognozą ani poradą kredytową. "
        "Wskaźniki bezpieczeństwa są oddzielne. Stopa zmienia się skokowo "
        "w podanych miesiącach; wartości miesięczne są widoczne w tabeli. "
        "Po pełnym przeliczeniu opłata opcjonalna może pośrednio zmienić nadpłatę "
        "i późniejszą obowiązkową ratę."
    ),
    "risk_income": "Dochód netto miesięczny (PLN)",
    "risk_expenses": "Stałe wydatki poza kredytem (PLN)",
    "risk_reserves": "Dostępne środki płynne (PLN)",
    "risk_budget": "Limit miesięcznego wypływu na kredyt (PLN)",
    "risk_income_path": "Ścieżka dochodu miesiąc:PLN (opcjonalnie)",
    "risk_charge_replacements": "Nowe kwoty opłat cyklicznych numer:PLN (opcjonalnie)",
    "risk_reserve_reduction": "Zmniejszenie początkowej rezerwy (PLN)",
    "risk_charge_hint": "Opłaty cykliczne: {charges}",
    "risk_no_recurring_charges": "brak",
    "risk_suspend_extras": "Wyłącz regularne dobrowolne nadpłaty",
    "risk_change_rate": "Zastosuj hipotetyczną ścieżkę stopy",
    "risk_run": "Oblicz stres i wskaźniki",
    "risk_input_error": "Niepoprawne dane stresu: {detail}",
    "risk_run_error": "Nie można obliczyć stresu: {detail}",
    "risk_cost_difference": "Zmiana kosztu finansowania: {value} PLN",
    "risk_mandatory_difference": (
        "Zmiana maksymalnego obowiązkowego obciążenia z obowiązkowymi opłatami: {value} PLN"
    ),
    "risk_max_mandatory": "Maksymalna obowiązkowa rata z obowiązkowymi opłatami",
    "risk_max_income_ratio": "Maksymalna relacja obowiązkowego obciążenia do dochodu",
    "risk_max_budget_excess": "Maksymalne przekroczenie limitu wypływu",
    "risk_min_reserve": "Najmniejsze pokrycie rezerwą (miesiące)",
    "risk_headers": (
        "Miesiąc|Data|Obowiązkowe z opłatami|Rzeczywisty wypływ|Dochód|"
        "Obciążenie/dochód|Przekroczenie limitu|Pokrycie rezerwą"
    ),
    "risk_grid_assumption": (
        "Mapa wrażliwości przelicza dwie wybrane stopy w hipotetycznej ścieżce. "
        "Pozostałe punkty i podane testy stresowe pozostają bez zmian. "
        "Ciemniejsza komórka oznacza wyższą wartość wybranego wskaźnika, bez oceny bezpieczeństwa. "
        "N/D oznacza brak danych albo niewykonalny wariant; powód jest w podpowiedzi."
    ),
    "risk_grid_first_control": "Pierwszy zmieniany miesiąc",
    "risk_grid_first_axis": "Wartości pierwszej stopy (średniki)",
    "risk_grid_second_control": "Drugi zmieniany miesiąc",
    "risk_grid_second_axis": "Wartości drugiej stopy (średniki)",
    "risk_grid_metric": "Wskaźnik mapy",
    "risk_grid_maximum_mandatory": "Maks. obowiązkowe z opłatami (PLN)",
    "risk_grid_maximum_income_ratio": "Maks. obowiązkowe / dochód",
    "risk_grid_maximum_budget_excess": "Maks. przekroczenie limitu (PLN)",
    "risk_grid_minimum_reserve_months": "Min. pokrycie rezerwą (miesiące)",
    "risk_grid_run": "Oblicz mapę ryzyka (maks. 225 komórek)",
    "risk_grid_input_error": "Niepoprawna siatka ryzyka: {detail}",
    "risk_grid_run_error": "Nie można obliczyć mapy ryzyka: {detail}",
    "ranking_empty": "Wybierz scenariusze do oceny kosztu finansowania.",
    "ranking_missing": "Ranking kosztu: N/D (brak zapisanego scenariusza).",
    "ranking_unavailable": "Ranking kosztu: N/D (różne warunki bazowe: {reasons}).",
    "ranking_winners": "Najniższy modelowany koszt finansowania: {names} ({cost} PLN).",
    "ranking_conditional": "Ranking warunkowy dla pokazanych założeń przyszłej stopy.",
    "comparison_risk_notice": (
        "Porównaj oddzielne wskaźniki bezpieczeństwa dla zapisanych scenariuszy. "
        "Wpisz dane gospodarstwa; brakujące wartości pozostaną N/D. Najniższe obciążenie, "
        "najmniejsze przekroczenie budżetu i najwyższe pokrycie rezerwą są oznaczane "
        "osobno tylko przy porównywalnych warunkach bazowych. To nie jest ocena łączna."
    ),
    "comparison_risk_run": "Porównaj wskaźniki bezpieczeństwa",
    "comparison_risk_input_error": "Niepoprawne dane gospodarstwa: {detail}",
    "comparison_risk_run_error": "Nie można porównać ryzyka: {detail}",
    "comparison_risk_headers": (
        "Scenariusz|Maks. obowiązkowe z opłatami|Maks. obciążenie / dochód|"
        "Maks. przekroczenie limitu|Min. pokrycie rezerwą"
    ),
    "comparison_risk_cell": "{value} (m. {month})",
    "comparison_risk_incomparable": (
        "Wyróżnienie wskaźników: N/D (różne warunki bazowe: {reasons})."
    ),
    "comparison_risk_best": "{metric}: {names}",
    "comparison_risk_best_maximum_mandatory": "Najniższe maks. obowiązkowe obciążenie",
    "comparison_risk_best_maximum_income_ratio": "Najniższa maks. relacja do dochodu",
    "comparison_risk_best_maximum_budget_excess": "Najmniejsze maks. przekroczenie limitu",
    "comparison_risk_best_minimum_reserve_months": "Najwyższe minimalne pokrycie rezerwą",
    "comparison_risk_tradeoff": "Różne scenariusze wypadają najlepiej dla różnych wskaźników.",
    "history_item": "{name} — {modified_at}",
    "history_tooltip": "ID: {id}; utworzono: {created_at}",
    "copy_suffix": "{name} (kopia)",
    "balance_chart_name": "Wykres pozostałego kapitału w PLN",
    "balance_table_name": "Wartości wykresu salda",
    "balance_headers": "Okres|Pozostały kapitał (PLN)|Data",
    "comparison_chart_name": "Wykres porównania scenariuszy",
    "comparison_table_name": "Wartości porównania scenariuszy",
    "comparison_table_headers": "Scenariusz|Okres|Data|Wartość|Źródło stopy",
    "comparison_visibility_name": "Pokazywane scenariusze",
    "comparison_pattern_solid": "linia ciągła",
    "comparison_pattern_dash": "linia przerywana",
    "comparison_pattern_dot": "linia kropkowana",
    "comparison_pattern_dash_dot": "linia kreska-kropka",
    "comparison_pattern_custom": "wzór linii {number}",
    "comparison_metric_label": "Wielkość na wykresie:",
    "comparison_axis_label": "Oś pozioma:",
    "comparison_axis_period": "Miesiąc kredytu",
    "comparison_axis_date": "Data kalendarzowa",
    "comparison_axis_range": "{axis}: {start} — {end}",
    "comparison_axis_no_data": "N/D — brak punktów do wykresu",
    "comparison_rate_before_first": "N/D — przed pierwszą ratą",
    "comparison_metric_balance": "Pozostały kapitał (PLN)",
    "comparison_metric_mandatory_payment": "Rata obowiązkowa (PLN)",
    "comparison_metric_actual_cash_outflow": "Rzeczywisty wypływ (PLN)",
    "comparison_metric_cumulative_interest": "Skumulowane odsetki (PLN)",
    "comparison_metric_cumulative_financing_cost": "Skumulowany koszt finansowania (PLN)",
    "comparison_metric_nominal_annual": "Stopa nominalna roczna (%)",
    "comparison_metric_remaining_months": "Pozostałe miesiące spłaty",
    "comparison_summary_headers": (
        "Scenariusz|Odsetki (PLN)|Opłaty kredytowe (PLN)|Koszt finansowania (PLN)|"
        "Czas spłaty (mies.)|Wersja silnika|Różnica kosztu do pierwszego (PLN)"
    ),
    "comparison_no_differences": "Wybrane scenariusze mają jednakowe zapisane założenia.",
    "comparison_differences": "Różne założenia: {names}.",
    "comparison_assumptions_name": "Wartości różniących się założeń w scenariuszach",
    "comparison_assumption_header": "Założenie",
    "comparison_none": "brak",
    "comparison_no_property": "N/D — nie podano danych nieruchomości",
    "comparison_months": "{value} mies.",
    "comparison_fixed_rate": "Stała {rate} rocznie; źródło: {source}",
    "comparison_periodic_rate": "Stała {rate} przez {months} mies.; dalej {follow_on}",
    "comparison_variable_rate": (
        "Zmienna: {index}; marża {margin}; stan wiedzy na {as_of}; wartości indeksu: {observations}"
    ),
    "comparison_rate_observation": "mies. {period}: {rate} ({kind}; {source}{dates})",
    "comparison_rate_observation_dates": "; obserwacja {observed}; publikacja {published}",
    "comparison_one_time_extra": "mies. {period}: {amount} PLN",
    "comparison_overpayment_plan": (
        "{response}; regularnie {regular} PLN; jednorazowo {one_time}; limit {cap}"
    ),
    "comparison_charge": (
        "{name}: {amount} PLN; {category}; {cadence}; {funding}; {payee}; od mies. {due}{last}"
    ),
    "comparison_charge_until": "; do mies. {period}",
    "comparison_missing_warning": "Zestaw zawiera usunięty lub niedostępny scenariusz.",
    "comparison_rate_paths": "Ścieżki oprocentowania i pochodzenie: {paths}",
    "comparison_missing_value": "N/D — brak zapisanego scenariusza",
    "comparison_missing_reference": "N/D — brak scenariusza odniesienia",
    "comparison_unavailable_delta": "N/D — niezgodne: {reasons}",
    "comparison_set_name": "Nazwa zestawu porównawczego",
    "comparison_save_set": "Zapisz zestaw",
    "comparison_open_set": "Otwórz zestaw",
    "comparison_delete_set": "Usuń zestaw",
    "comparison_set_saved": "Zestaw porównawczy zapisany",
    "comparison_set_missing": "Nie znaleziono zestawu porównawczego",
    "comparison_delete_title": "Usunięcie zestawu",
    "comparison_delete_question": "Czy na pewno usunąć zestaw porównawczy?",
    "waterfall_chart_name": "Wykres kolejnych składników kosztu finansowania",
    "waterfall_heading_empty": "Składniki kosztu finansowania",
    "waterfall_heading": "Składniki kosztu finansowania: {name}",
    "waterfall_table_headers": "Składnik|Kwota (PLN)",
    "waterfall_interest": "Odsetki",
    "waterfall_mandatory": "Obowiązkowe opłaty kredytowe",
    "waterfall_optional": "Opcjonalne opłaty kredytowe",
    "waterfall_total": "Koszt finansowania: {value} PLN",
    "waterfall_principal": "Kapitał na zakup: {value} PLN",
    "waterfall_initial_debt": "Zadłużenie początkowe (z finansowanymi opłatami): {value} PLN",
    "waterfall_acquisition": "Koszty nabycia: {value} PLN",
    "waterfall_note": (
        "Łączny koszt finansowania powstaje z odsetek i opłat kredytowych. "
        "Kapitał oraz koszty nabycia są pokazane osobno."
    ),
    "sensitivity_choose_scenario": "Wybierz zapisany scenariusz w historii.",
    "sensitivity_scenario": (
        "Scenariusz: {name}. Zapisana wersja silnika: {version}. "
        "Mapa jest liczona na nowo bieżącym silnikiem {current}."
    ),
    "sensitivity_assumption": (
        "Każda komórka jest nową hipotetyczną symulacją ze stałą roczną stopą nominalną "
        "i wskazaną regularną miesięczną nadpłatą. Pozostałe założenia scenariusza są zachowane. "
        "Wynik nie jest prognozą."
    ),
    "sensitivity_rates_label": "Stopy roczne jako ułamki (oddziel średnikiem):",
    "sensitivity_rate_exact": "Roczna stopa nominalna jako ułamek: {rate}",
    "sensitivity_reloading": "Wczytywanie aktualnej wersji scenariusza…",
    "label_all": "Wszystkie etykiety",
    "labels_placeholder": "Etykiety oddzielone przecinkami",
    "labels_assign": "Przypisz etykiety",
    "sensitivity_extras_label": "Miesięczne nadpłaty w PLN (oddziel średnikiem):",
    "sensitivity_metric_label": "Wartość w komórce:",
    "sensitivity_metric_interest": "Łączne odsetki (PLN)",
    "sensitivity_metric_financing_cost": "Koszt finansowania (PLN)",
    "sensitivity_metric_months": "Czas spłaty (miesiące)",
    "sensitivity_run": "Oblicz mapę",
    "sensitivity_heatmap_name": "Mapa wrażliwości z tabelą liczb i powodami braków",
    "sensitivity_input_error": "Nieprawidłowa siatka: {detail}",
    "sensitivity_run_error": "Nie można obliczyć mapy: {detail}",
    "sensitivity_nd": "N/D",
    "sensitivity_cell_reason": "N/D — {reason}",
    "sensitivity_numeric_range": "Wynik przekracza obsługiwany zakres liczbowy",
    "sensitivity_cell_details": (
        "Odsetki: {interest} PLN; koszt finansowania: {cost} PLN; czas spłaty: {months} miesięcy"
    ),
    "comparison_field_purchase_loan": "kwota kredytu",
    "comparison_field_start_date": "data uruchomienia",
    "comparison_field_term_months": "okres umowny",
    "comparison_field_installment_type": "rodzaj rat",
    "comparison_field_currency": "waluta",
    "comparison_field_property_price": "cena nieruchomości",
    "comparison_field_down_payment": "wkład własny",
    "comparison_field_rate_plan": "ścieżka stopy",
    "comparison_field_overpayments": "nadpłaty",
    "comparison_field_charges": "opłaty",
    "comparison_field_convention_id": "konwencja obliczeń",
    "comparison_field_engine_version": "wersja silnika",
    "summary_interest": "Łączne odsetki:",
    "result_heading": "Wynik symulacji",
    "result_empty": "Oblicz symulację, aby zobaczyć wynik.",
    "result_stale": "Wynik nieaktualny po zmianie danych. Oblicz ponownie.",
    "first_payment_heading": "Rata obowiązkowa w 1. miesiącu",
    "overview_financing_cost": "Modelowany koszt finansowania",
    "initial_rate_heading": "Początkowa stopa nominalna",
    "payment_context": (
        "To rata z pierwszego miesiąca. Późniejsze raty mogą się zmienić zgodnie "
        "z wprowadzoną ścieżką stóp, nadpłatami i kosztami."
    ),
    "balance_chart_heading": "Pozostały kapitał (PLN) według miesiąca",
    "balance_chart_tab": "Wykres",
    "balance_data_tab": "Dane wykresu",
    "result_details": "Szczegóły wyniku i harmonogram",
    "history_empty": "Brak zapisanych scenariuszy. Oblicz i zapisz pierwszy wynik.",
    "history_no_matches": "Brak scenariuszy dla wybranych filtrów.",
    "summary_charges": "Opłaty kredytowe:",
    "summary_financing_cost": "Koszt finansowania:",
    "summary_lender": "Spłaty kredytodawcy:",
    "summary_cash": "Wypływ rat i kosztów (bez wkładu):",
    "summary_lifetime": "Łączny wypływ nabywcy:",
    "summary_duration": "Czas spłaty / okres umowny:",
    "summary_ltv": "LTV:",
    "summary_acquisition": "Koszt nabycia nieruchomości:",
    "summary_savings": "Oszczędność odsetkowa względem rat bez nadpłat:",
    "summary_nominal_cost": "Całkowity nominalny koszt kredytu:",
    "rate_heading": "Początkowa stopa nominalna / uproszczona efektywna (nie RRSO):",
    "engine_old": (
        "Wynik zapisany przez silnik {version}; otwarto bez ponownego przeliczenia. "
        "Konwencja: {convention}."
    ),
    "engine_current": "Wersja silnika: {version}. Konwencja: {convention}.",
    "save": "Zapisz w historii",
    "schedule_headers": (
        "Okres|Data raty|Stopa nominalna|Odsetki|Kapitał raty|Rata obowiązkowa|"
        "Nadpłata żądana|Nadpłata zastosowana|Koszty|Wypływ|Pozostały kapitał|"
        "Źródło stopy|Pochodzenie stopy"
    ),
    "duration_value": "{effective} / {contractual} miesięcy",
    "calculation_ready": "Obliczenia gotowe",
    "scenario_saved": "Scenariusz zapisany",
    "unsaved_title": "Niezapisane zmiany",
    "open_discard_question": "Odrzucić niezapisane zmiany i otworzyć scenariusz?",
    "open_cancelled": "Otwieranie anulowano, ponieważ formularz zmienił się w międzyczasie",
    "open_failed": "Nie można otworzyć scenariusza: {detail}",
    "scenario_missing": "Nie znaleziono scenariusza",
    "scenario_opened": "Scenariusz otwarty",
    "delete_title": "Usunięcie scenariusza",
    "delete_question": "Czy na pewno usunąć wybrany scenariusz?",
    "scenario_deleted": "Scenariusz usunięty",
    "wait_operation": "Poczekaj na zakończenie bieżącej operacji",
    "close_discard_question": "Zamknąć i porzucić niezapisane zmiany?",
    "monthly_cap_error": "Limit miesięczny jest niższy od wymaganej raty.",
    "extra_period_error": "Okres nadpłaty przekracza okres kredytu.",
    "charge_period_error": "Okres kosztu przekracza okres kredytu.",
    "interest_shortfall_error": "Rata obowiązkowa nie pokrywa odsetek.",
    "cannot_calculate": "Nie można obliczyć scenariusza: {detail}",
    "required_number": "Brak wartości: {name}",
    "invalid_number": "Nieprawidłowa liczba: {name}",
    "invalid_integer": "Nieprawidłowa liczba całkowita: {name}",
    "positive_integer": "{name} musi być dodatni",
    "nonnegative_integer": "{name} nie może być ujemny",
    "invalid_date": "{name}: nieprawidłowa data (RRRR-MM-DD)",
    "rate_requires_user": "wymaga wartości użytkownika",
    "term_not_determinable": "Nie można wyznaczyć okresu",
    "term_formula": "rata równa, stopa i kwota kredytu",
    "payment_conflict": "Wprowadzona rata jest sprzeczna z kwotą, stopą i okresem",
    "payment_requires_fixed": "wymaga stałej stopy i rat równych",
    "invalid_observation_kind": "Rodzaj obserwacji musi być historyczny lub hipotetyczny",
    "missing_first_index": "Brak początkowej wartości indeksu",
    "first_index_conflict": "Indeks początkowy jest sprzeczny z pierwszą obserwacją",
    "name_required": "Nazwa: podaj nazwę scenariusza",
    "color_format": "Kolor (#RRGGBB): wpisz kolor w formacie #RRGGBB",
    "nominal_missing": "Brak stopy nominalnej",
    "periodic_nominal_missing": "Brak początkowej stopy nominalnej",
    "margin_missing": "Brak marży",
    "extra_after_term": "Nadpłaty jednorazowe: okres nadpłaty przekracza okres kredytu",
    "charge_after_term": "Koszty dodatkowe: okres kosztu przekracza okres kredytu",
    "unknown_saved_choice": "Nieznana wartość pola wyboru w zapisanym scenariuszu",
    "invalid_saved_derived": "Nieprawidłowa zapisana wartość wyliczona",
    "invalid_saved_origin": "Nieprawidłowe zapisane pochodzenie wartości",
    "invalid_saved_provenance": "Nieprawidłowe zapisane wyjaśnienie wartości",
    "invalid_saved_state": "Nieprawidłowy zapisany stan formularza",
    "core_conflict": "Sprzeczne wartości: {name}",
    "core_not_cent": "Nie można jednoznacznie wyznaczyć {name} z dokładnością do grosza",
    "core_positive": "Wymagana jest dodatnia wartość pola: {name}",
    "core_nonnegative": "Wartość pola {name} nie może być ujemna",
    "core_outside_range": "Wartość pola {name} jest poza dopuszczalnym zakresem",
    "core_rate_gap": "Brakuje obserwacji stopy dla części okresów",
    "core_historical_missing": "Brakuje historycznej obserwacji stopy",
    "core_negative_rate": "Łączna stopa nominalna nie może być ujemna",
    "core_charge_funding": "Koszt cykliczny musi być opłacany ze środków własnych",
    "core_charge_invalid": "Nieprawidłowa klasyfikacja lub okres kosztu",
    "core_rate_invalid": "Nieprawidłowa konfiguracja stopy procentowej",
    "core_historical_dates": "Obserwacja historyczna wymaga prawidłowych dat",
    "core_historical_late": "Obserwacja stopy nie była dostępna w wymaganym dniu",
    "core_payment_invalid": "Rata nie pokrywa wymaganych zobowiązań",
    "core_term_invalid": "Nieprawidłowy okres kredytu",
    "core_rate_missing": "Brak wymaganej wartości indeksu lub marży",
    "formula_prefix": "Wzór: {formula}",
    "reason_missing": "Za mało niezależnych danych do wyliczenia wartości",
    "formula_annuity": "Rata wyliczona ze wzoru na ratę równą, zaokrąglona do grosza",
    "field_price": "cena",
    "field_down_payment": "wkład własny",
    "field_purchase_loan": "kwota kredytu",
    "field_down_fraction": "udział wkładu",
    "field_ltv": "LTV",
    "field_initial_debt": "początkowe zadłużenie",
    "field_financed_charges": "finansowane koszty",
    "field_nominal_annual": "stopa nominalna",
    "field_index_annual": "wartość indeksu",
    "field_margin": "marża",
    "field_term_months": "okres kredytu",
    "estimate_notice": (
        "LoanSim pokazuje szacunek do porównywania scenariuszy; "
        "rzeczywisty harmonogram banku może się różnić."
    ),
    "rate_source_fixed": "Stała",
    "rate_source_historical": "Historyczna",
    "rate_source_hypothetical": "Hipotetyczna",
    "rate_source_constant_future": "Stała przyszła (założenie)",
}


def tr(key: str, **values: object) -> str:
    """Return current Polish copy from a centralized localization boundary."""
    return PL[key].format(**values)


def tr_list(key: str) -> list[str]:
    """Return a table heading list without hard-coded widget copy."""
    return tr(key).split("|")


def percent_text(value: Decimal) -> str:
    """Show a fractional rate as a percentage without hiding input precision."""
    whole, _separator, fraction = format(value * 100, "f").partition(".")
    return f"{whole}.{fraction.rstrip('0').ljust(2, '0')}%"


_FORMULA_NAMES = {
    key.removeprefix("field_"): value for key, value in PL.items() if key.startswith("field_")
}
_CORE_ERROR_KEYS: dict[str, tuple[str, str | None]] = {
    "numeric range exceeded": ("sensitivity_numeric_range", None),
    "monthly cap is below the mandatory payment": ("monthly_cap_error", "monthly_cap"),
    "extra-payment period exceeds contractual term": ("extra_period_error", "one_time"),
    "charge period exceeds contractual term": ("charge_period_error", "charges"),
    "mandatory payment does not cover interest": (
        "interest_shortfall_error",
        "mandatory_installment",
    ),
    "monthly rate path has a missing or duplicate interior observation": (
        "core_rate_gap",
        "rate_path",
    ),
    "missing historical monthly rate": ("core_historical_missing", "rate_path"),
    "negative total nominal rate is unsupported": ("core_negative_rate", "nominal_annual"),
    "total nominal annual rate cannot be negative": ("core_negative_rate", "nominal_annual"),
    (
        "Recurring charges in Phase 1 must be paid from own funds; "
        "financing them with the loan is unsupported"
    ): (
        "core_charge_funding",
        "charges",
    ),
    "historical observation dates are required": ("core_historical_dates", "rate_path"),
    "historical observation postdates publication": ("core_historical_dates", "rate_path"),
    "historical rate was not published by the period start": ("core_historical_late", "rate_path"),
    "historical rate was unavailable at the as-of date": ("core_historical_late", "rate_path"),
    "schedule did not discharge the balance": ("core_payment_invalid", "monthly_cap"),
    "term_months must be a positive integer": ("core_term_invalid", "term_months"),
    "at least one monthly observation is required": ("core_rate_missing", "rate_path"),
}


def localize_core_error(message: str) -> tuple[str, str | None]:
    """Translate deterministic core validation errors at the presentation boundary."""
    exact = _CORE_ERROR_KEYS.get(message)
    if exact is not None:
        return tr(exact[0]), exact[1]
    for suffix, key in (
        (" conflict between supplied and derived values", "core_conflict"),
        (" is not uniquely representable to a cent", "core_not_cent"),
        (" must be positive", "core_positive"),
        (" must be nonnegative", "core_nonnegative"),
        (" is outside the supported range", "core_outside_range"),
    ):
        if message.endswith(suffix):
            field = message[: -len(suffix)]
            name = _FORMULA_NAMES.get(field, field)
            return tr(key, name=name), field
    return message, None


def localize_template_error(message: str) -> str:
    """Keep storage and worker exception text out of template controls."""
    if "integrity" in message:
        return tr("template_error_integrity")
    if message == "source scenario changed while creating template":
        return tr("template_error_changed")
    if "does not exist" in message or "is missing" in message:
        return tr("template_error_missing")
    if message.startswith("historical") or message.startswith("stored rate-series"):
        return tr("template_error_historical")
    if message == tr("invalid_saved_state"):
        return message
    return tr("template_error_generic")


def localize_backup_error(message: str) -> str:
    """Explain known copy and permission failures in the desktop language."""
    if "legacy SQLite sidecar" in message:
        return tr("backup_error_migration_sidecar")
    if "restore source is missing or is a link" in message:
        return tr("backup_error_invalid")
    if "restore source changed after validation" in message:
        return tr("backup_error_changed")
    if "ambiguous private database migration" in message:
        return tr("backup_error_migration_ambiguous")
    if "legacy database changed during private migration" in message:
        return tr("backup_error_migration_changed")
    if "schema" in message:
        return tr("backup_error_version")
    if "could not restrict" in message or "could not read file owner" in message:
        return tr("backup_error_acl")
    if "owner" in message or "belong to the current Windows user" in message:
        return tr("backup_error_owner")
    if "sidecar" in message:
        return tr("backup_error_sidecar")
    if any(
        marker in message
        for marker in (
            "integrity",
            "not a LoanSim database",
            "file is not a database",
            "database disk image is malformed",
        )
    ):
        return tr("backup_error_invalid")
    return tr("backup_error_generic", detail=message)


def explain_derived(text: str | None) -> str:
    """Translate stored core formulas only for display; preserve raw provenance."""
    if not text:
        return ""
    if text == "insufficient independent inputs":
        return tr("reason_missing")
    if text == "monthly annuity present-value formula, rounded to cents":
        return tr("formula_annuity")
    formula = re.sub(
        r"\b(?:" + "|".join(map(re.escape, _FORMULA_NAMES)) + r")\b",
        lambda match: _FORMULA_NAMES[match.group()],
        text,
    )
    return tr("formula_prefix", formula=formula)
