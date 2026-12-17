# Przewodnik użytkownika Tablerond

## Pierwsza dyskusja

1. Wybierz **Dodaj projekt** i wskaż folder, który uczestnicy mogą czytać. Na początek dobrze sprawdzi się pusty folder.
2. Wybierz **Nowy czat** (Ctrl+N) i zadaj pytanie. Na przykład: „Zaproponuj dwa sposoby uporządkowania moich notatek. Podaj jedną zaletę każdego z nich”.
3. Wybierz uczestników. Dla jednego modelu wystarczy **Zapytaj wszystkich**. Aby uczestnicy odpowiadali sobie nawzajem, wybierz co najmniej dwóch.
4. Sprawdź, kto otrzyma wiadomość, i naciśnij **Rozpocznij**. W każdej chwili możesz uzupełnić pytanie, wstrzymać czat lub go zatrzymać.

Chcesz najpierw poćwiczyć bez kosztów? Uruchom `python run.py --demo --open`. Odpowiedzi będą pokazowe i nie zużyją limitu. Operacje na plikach i otwieranie dołączonych stron internetowych działają naprawdę, także w trybie demo.

Tablerond przechowuje każdy czat w folderze `.tablerond/` wewnątrz projektu. Dodaj ten folder do `.gitignore`.

## Okno programu

Po lewej są trzy karty: **Czaty**, **Biblioteka** i **Zespoły**. **Ustawienia** znajdziesz pod nimi oraz w prawym górnym rogu. Gdy panel jest wąski, widać tylko ikony; najedź na ikonę, aby zobaczyć jej nazwę. Pośrodku otwarte dokumenty — czaty, rozmowy z biblioteki, zespoły i ten przewodnik — są ułożone na kartach. Po prawej jest panel **Szczegóły** z dwiema kartami dla otwartego czatu: **Uczestnicy** oraz **Czat** — tryb, budżet i narzędzia. Granice między panelami można przesuwać, a sam panel ukryć lub pokazać w menu **Widok**.

- Pole wyszukiwania u góry (Ctrl+K) przeszukuje czaty Twoich projektów, a przy otwartej karcie **Biblioteka** — wszystkie połączone źródła.
- **Widok → Podziel widok** (Ctrl+\\) pokazuje dwa dokumenty obok siebie. Kliknij kartę prawym przyciskiem myszy, aby **Przenieś na drugą stronę**, **Otwórz w nowym oknie** lub **Zamknij inne karty**. Ctrl+W zamyka bieżącą kartę.
- W menu **Widok** są też **Powiększ**, **Pomniejsz** i **Rzeczywisty rozmiar** (Ctrl+0), **Motyw** oraz **Przywróć układ**.
- Menu **Pomoc** otwiera ten **Przewodnik** (F1) oraz okno **O Tablerond**, w którym widać folder danych.

**Ustawienia** (koło zębate w prawym górnym rogu) zaczynają się od najczęściej używanych i zapisują każdą zmianę od razu. W sekcji **Ogólne** ustawisz **Język** (zmieni się po ponownym uruchomieniu), **Motyw** i **Powiadomienia**. Powiadomienia są domyślnie wyłączone. **Bez treści wiadomości** tylko informuje, że czat się zatrzymał lub czeka na Ciebie; **Z treścią wiadomości** pokazuje także odpowiedź.

Jeśli przy zamykaniu okna praca jeszcze trwa, Tablerond zapyta, czy **Działaj w tle** (w zasobniku), czy **Zatrzymaj i zakończ**. Okno otworzysz ponownie z ikony w zasobniku.

Ta sama aplikacja działa też jako strona w przeglądarce. Wybierz **Plik → Otwórz wersję przeglądarkową** albo uruchom Tablerond z parametrem `--browser`. Na stronie lewy panel to pasek boczny, a panel **Szczegóły** otwiera osobny przycisk. Gdy okno nie może się uruchomić, gotowa wersja sama otworzy stronę.

## Podłączanie modelu

CLI to program zainstalowany na Twoim komputerze. API pozwala Tablerond łączyć się z modelem bezpośrednio. Oba sposoby można łączyć w jednym czacie.

- Tablerond sam szuka Claude Code, Codex CLI i innych znanych CLI. Znajdziesz je w **Ustawienia → Uczestnicy**. Jeśli CLI wymaga logowania, naciśnij **Zaloguj się**; kod ze strony logowania wklej w pole, które pokaże Tablerond. **Testuj** sprawdza, czy CLI odpowiada.
- Jeśli nie znaleziono CLI, naciśnij **Szukaj ponownie** albo użyj **Przeglądaj…** obok pola **Ścieżka do CLI** i wskaż program. **Znajdź automatycznie** cofa ten wybór. Ścieżka obowiązuje we wszystkich miejscach, szablonach i czatach z tym CLI.
- W polu **Model** wybierz model albo wpisz jego identyfikator. Niektóre CLI mają też **Intensywność rozumowania**. Dodatkowe miejsca mogą korzystać z różnych modeli.
- **Dodaj CLI** podłącza inny program wiersza poleceń, który czyta polecenie ze standardowego wejścia. **Ustawienia Gemini** wypełniają dane dla Gemini CLI.
- Dla API wybierz **Dodaj API**. Wskaż usługę i region, w którym wystawiono klucz. Wpisz dokładny identyfikator modelu i sprawdź adres docelowy. Klucz wklejaj tylko w pole **Klucz API**. Wszystkie profile zebrano w **Ustawienia → Dostawcy API**.
- Dla Ollama lub LM Studio uruchom zaufany serwer na swoim komputerze i wybierz go w **Dodaj API**. Upewnij się, że serwer nie przekazuje danych do chmury.

Opcja **Zapamiętaj klucz na tym komputerze** korzysta z ochrony systemu operacyjnego. Używaj jej tylko na zaufanym koncie użytkownika. Bez niej klucz działa do zatrzymania Tablerond. **Usuń klucz** usuwa także zapisaną kopię.

Zapisanie profilu nie wysyła żadnych zapytań. Przycisk **Testuj** może kosztować. Subskrypcja aplikacji czatu i dostęp do API mogą być płatne osobno.

**Ustawienia → Aktualizacje CLI** porównują zainstalowane CLI z publicznymi wersjami. **Sprawdź wszystkie** czyta wyłącznie publiczne informacje o wersjach. Możesz włączyć sprawdzanie **Przy uruchomieniu i co 24 godziny**. Tablerond nigdy sam nie instaluje aktualizacji — to zostaje po Twojej stronie.

## Co komu udostępniasz

Dla uczestnika API wybierz **Dostęp do projektu**. Sprawdź folder i model. Wybór dotyczy tego profilu w tym projekcie.

- **Przy każdym żądaniu** — przed każdym wysłaniem widzisz dokładną treść i możesz odmówić. Odmowa niczego nie wysyła.
- **Raz na czat** — ustawienie domyślne. Po zatrzymaniu, rozgałęzieniu lub ponownym uruchomieniu potwierdź jeszcze raz.
- **Swobodna dyskusja** — profil odpowiada bez pytania za każdym razem, ale limity wydatków nadal obowiązują.

Domyślnie udostępniany jest tylko tekst czatu. Pliki i strony internetowe oraz zmiany z Git włączasz osobno w sekcji **Udostępniaj także**. Odpowiedzi i cytaty mogą zawierać informacje z pliku, nawet jeśli sam plik wykluczono. Zmiana dostępu nie cofnie danych, które już wysłano.

Gdy żądanie czeka na Twoją decyzję, w czacie widać **Czeka na sprawdzenie**. Otwórz **Sprawdź żądanie**, przeczytaj treść i wybierz **Wyślij raz** lub **Odrzuć**.

## Prowadzenie dyskusji

**Nowy czat** pyta o **Projekt**, **Temat** i uczestników. **Szablon** wypełnia typowe zadanie, na przykład przegląd kodu. **Role i miejsca** nadają uczestnikowi rolę, dodają drugie miejsce tego samego modelu albo je usuwają. W **Więcej opcji · język, tempo i budżet** znajdziesz:

- **Tryb**: **Dyskusja** — uczestnicy odpowiadają sobie nawzajem; **Runda w ciemno** — najpierw niezależne opinie, potem spór; **Zapytaj wszystkich** — odpowiedzi pozostają niezależne.
- **Język dyskusji** — może się różnić od języka interfejsu.
- **Wyszukiwanie w sieci** dla CLI, które je obsługują, oraz **Krótkie odpowiedzi** — do 150 słów.
- **Automatyczna pauza po** wybranej liczbie odpowiedzi z rzędu oraz **Budżet** na cały czat.

Gdy czat trwa, pisz w polu na dole i wysyłaj skrótem Ctrl+Enter. `@Codex` (lub inna nazwa) kieruje wiadomość do jednego uczestnika. **Wstrzymaj** pozwala dokończyć bieżące odpowiedzi, **Kontynuuj** wznawia dyskusję, a **Zatrzymaj** przerywa ją i zachowuje historię. **Odpowiedz teraz** na karcie uczestnika prosi go, by odpowiedział jako następny.

Każda wiadomość ma własne działania: **Cytuj**, **Przypnij**, **Odpowiedz ponownie**, **Rozgałęź od tego miejsca** i **Kopiuj**. **Przypięte** i **Decyzje** u góry zbierają to, co najważniejsze. **Podsumowanie** prosi uczestnika o zebranie decyzji i kolejnych kroków. **Werdykt** zleca uczestnikowi-**Arbiter** rozstrzygnięcie każdej spornej kwestii. Sprawdź, kto otrzyma korespondencję.

Zmiany uczestników w panelu **Szczegóły** obowiązują od następnej odpowiedzi. Karta **Czat** w tym panelu zmienia też tryb i tempo trwającego czatu, pokazuje **Folder materiałów** oraz ma **Zmień nazwę** i **Usuń czat**. Usunięty czat trafia do `.trash` w projekcie i stamtąd można go przywrócić.

## Udostępnianie materiałów

Spinacz obok pola wiadomości pozwala **Dołącz pliki**, **Dołącz plik projektu** lub **Dołącz stronę internetową**. Przy tworzeniu czatu **Omów zmiany Git…** dodaje niezatwierdzone zmiany albo różnicę między commitem lub gałęzią a inną gałęzią. Przed wysłaniem sprawdź swój wybór. Nie wpisuj w wiadomościach i załącznikach haseł ani kluczy prywatnych.

Uczestnicy połączeni bezpośrednio przez API nie widzą folderu projektu ani obrazów. Dostają dozwolony tekst: do 60 000 ostatnich znaków dyskusji i materiałów. CLI może czytać pliki projektu. Używaj tylko zaufanych poleceń.

Niewysłany tekst jest zachowywany jako szkic dla każdego czatu.

## Kontrola kosztów

Zacznij od niskiego dziennego limitu wywołań. Profil dzieli limit między wszystkie miejsca i czaty. Wywołania testowe, podsumowania i werdykty też się wliczają.

Otwórz **Nazwa, limity i ceny**, aby ustawić **Wywołania dziennie**, **Maks. liczba tokenów odpowiedzi** i obie ceny za milion tokenów. Token to niewielki fragment tekstu. **Limit dzienny w USD** wymaga podania tych cen. W **Więcej opcji · język, tempo i budżet** pole **Budżet** ogranicza cały czat. Panel **Szczegóły** pokazuje dzisiejsze wywołania, dzisiejszy szacunek i rozmiar ostatniego żądania, a dla niektórych CLI także pozostałe limity planu.

Kwoty w dolarach to szacunki. Przed wysłaniem Tablerond rezerwuje miejsce na pełną odpowiedź. Jeśli zużycie jest nieznane, zostaje szacunek. Zatrzymanie żądania nie zawsze zapobiega naliczeniu opłaty. Ustaw limit także u dostawcy.

## Plany, zadania i eksport

Po **Podsumowanie** karta **Zadania** w zakładce **Czat** pokazuje uzgodnione kroki. **Zapisz PLAN.md** zapisuje je w projekcie; istniejący plik Tablerond nadpisze dopiero po pytaniu. **Utwórz zgłoszenia na GitHubie** używa GitHub CLI (`gh`) i także pyta przed utworzeniem czegokolwiek.

**Eksportuj** na karcie **Czat** zapisuje rozmowę jako **Zapis rozmowy (.md)**, **Strona (.html)** lub **Dane (.json)**, a ostatnie podsumowanie albo werdykt — osobno. Przed udostępnieniem sprawdź wyeksportowany tekst.

## Sprawdzanie zmian

Tryb pracy jest domyślnie wyłączony. Włącz go w **Ustawienia → Tryb pracy**. Wtedy Claude Code i Codex CLI mogą edytować osobną gałąź Git: wybierz **Wprowadź zmiany**, wskaż **Wykonawca** i w razie potrzeby dodaj **Instrukcje (opcjonalne)**. Odpowiednie profile API mogą prosić o narzędzia Tablerond w osobnej kopii — z Git lub bez.

Gdy wykonawca pracuje i po zakończeniu, sekcja **Zmiany** na karcie **Czat** pokazuje gałąź. **Sprawdź zmiany** otwiera pełne porównanie. **Pobierz pełne porównanie** zapisuje je do pliku.

- **Zachowaj gałąź** — commit zostaje w osobnej gałęzi.
- **Zastosuj w folderze roboczym** — zmiany trafiają do Twojego folderu roboczego bez commita.
- **Odrzuć** — osobne zmiany zostają usunięte.

**Kopie robocze** otwierasz w czacie lub na karcie członka zespołu. Wypisz ścieżki względne istniejących i nowych plików w UTF-8. Ścieżki do zapisu i narzędzia wybiera się osobno. Kopia Git powstaje z ostatniego commita, bez lokalnych zmian. Sprawdź odbiorcę, żądanie i proponowaną operację. Kontrole używają stałego tekstu lub reguł JSON. Kompilacja tworzy ZIP ze źródłami. Zanim zastosujesz lub wyeksportujesz zmiany, przejrzyj wszystkie strony porównania.

Jeśli Git zgłasza problem, najpierw obejrzyj kopię roboczą, a dopiero potem spróbuj ponownie.

## Zespoły

Otwórz **Zespoły → Nowy zespół**. Wybierz **Architekt**, opisz **Cel** i wypisz **Kryteria akceptacji · po jednym w wierszu**. Dodaj wykonawców z zadaniami albo audytorów do **Niezależny przegląd**. Zespół można zacząć **Z dyskusji**: wybierz pliki UTF-8, decyzje i załączniki tekstowe z jednego zapisanego czatu i sprawdź skopiowany materiał.

W sekcji **Zasady obsady** wybierz **Właściciel zatwierdza obsadę** lub **Architekt może rekrutować**. Zacznij od przebiegu pod nadzorem. W **Zaawansowane uprawnienia, limity i przegląd** wypisz dozwolone ścieżki i osoby z prawem zapisu, na przykład S1. Uprawnienia do edycji, testów i budowania ZIP ustawia się osobno. Zadaniom równoległym daj osobne kopie. Ustaw wspólny limit wywołań.

**Sprawdź gotowość** nie wywołuje modeli. **Podgląd żądania** pokazuje dokładną treść i odbiorcę. **Wyślij to żądanie jednokrotnie** zezwala na jedno wywołanie. **Uruchom partię** zezwala na kilka żądań z ograniczeniem czasu, równoległości i liczby wywołań. Lokalne i chmurowe profile API dzielą dzienne limity z czatami. Połączenia przez CLI nie działają w zespole, dopóki ich wbudowanych działań nie da się odizolować. Przed testem protokołu upewnij się, kto jest odbiorcą: **Sprawdź protokół narzędzi** używa jednorazowych danych i może kosztować trzy wywołania.

Jako właściciel możesz **Wstrzymaj**, **Zamroź** członka lub gałąź, **Zwołaj spotkanie**, **Zwróć do poprawy** albo **Akceptuj raport**. Pytanie lub sugestia nie unieważniają oddanej pracy. Wskazówka kierunkowa ponownie otwiera dotknięte zadania. **Zmień mandat** zmienia zasady działającego zespołu. Porównuj kandydatów, wyjaśniaj zmiany w testach i weryfikuj wybraną wersję. Zapisuj potwierdzone błędy — dzięki temu kolejne porównania będą dokładniejsze.

**Obserwator** pokazuje zadania i historię decyzji. **Prognoza i zużycie** oddziela szacunki od zarejestrowanego zużycia; prognoza nigdy nie podnosi limitu. **Skrzynka** zbiera to, co wymaga Twojej uwagi. Zaakceptowanie raportu nie zmienia Twojego projektu. Przeniesienie plików potwierdzasz osobno.

## Zapisy zespołu i symulacja

Akceptacja tworzy lokalny punkt kontrolny. Duży punkt może składać się z kilku części. Po ponownym uruchomieniu przejrzyj przerwane próby i naciśnij **Przejmij kontrolę**, zanim wznowisz pracę. **Nowy przebieg** uruchamia zespół od nowa po akceptacji lub zatrzymaniu; **Kopiuj skład** tworzy osobny zespół z tymi samymi członkami.

**Pamięć zespołu** przechowuje decyzje i umiejętności na kolejne przebiegi. W **Punkty kontrolne i kopie zapasowe** wybierz, co zachować. Lokalne punkty kontrolne nie są szyfrowane. **Pobierz zaszyfrowaną kopię zapasową** prosi o hasło co najmniej 12-znakowe — przechowuj je osobno. Kopie z okna i ze strony są wymienne. **Importuj do osobnego archiwum** otwiera kopię bez zmiany aktywnego zespołu.

W trybie demo **Symulacja zespołu** na karcie **Zespoły** prowadzi przez cały przebieg z uczestnikami zastępczymi i bez wywołań modeli.

## Biblioteka czatów

Karta **Biblioteka** zbiera czaty z Tablerond, Codex, Claude Code, Gemini CLI, Gemini Apps (eksport Takeout) i Antigravity. Tablerond tylko czyta te źródła.

**Połącz źródło** najpierw pokazuje podgląd. Nic nie jest dodawane, dopóki nie wybierzesz projektów i nie potwierdzisz. Dla każdego źródła wybierz sposób przechowywania: **Tylko indeks (źródło czytane na żądanie)**, **Kopia (stały zapis)** lub **Lustro (odświeżane, z wersjami)**. **Rozłącz** najpierw pyta; **Połącz ponownie** przywraca połączenie.

Przeglądaj **Wg projektów** lub **Wg źródeł**. Twórz foldery przyciskiem **Nowy folder…** i używaj **Przenieś do…**, **Przypnij**, **Archiwizuj** oraz **Przenieś do kosza**. W koszu są **Przywróć**, **Przywróć wszystko** i **Opróżnij kosz…**. **Szczegóły** pokazują projekt, źródło, daty, **Wersje** i **Powiązane czaty**. **Propozycje projektów** i **Proponowane powiązania do przeglądu** czekają na Twoją decyzję.

**Przeszukaj bibliotekę** w trybie **Dokładnie** szuka słów. **Znaczenie** znajduje powiązane rozmowy, nawet gdy słowa są inne; wymaga lokalnego modelu (zobacz „Komponenty opcjonalne”). **Oba** łączy oba tryby. **Zaktualizuj indeks wyszukiwania** odbudowuje indeks.

**Eksportuj…** zapisuje czat, folder, projekt, źródło, wyniki wyszukiwania lub całą bibliotekę jako **Strona internetowa (HTML)**, **Markdown**, **JSON** albo **Archiwum przenośne**. Pole **Dla** określa zakres: **Mnie (wszystko)**, **Udostępniania (tylko widoczny tekst)** lub **Przekazania (tekst, decyzje, następny krok)**. Archiwum przenośne można zabezpieczyć hasłem. **Przywróć archiwum…** najpierw sprawdza archiwum, a potem przywraca je do nowych lub istniejących projektów. Dla zmienionych kopii wybierz **Zachowaj moje**, **Zachowaj obie** albo **Dodaj jako nową wersję**. **Cofnij to przywrócenie** wycofuje całą operację.

**Kontynuuj w Tablerond…** zamienia wybrane czaty w nowy, wstrzymany czat z Twoim następnym pytaniem. Stare wiadomości są oznaczone jako historia i nic nie jest wysyłane, dopóki nie napiszesz. **Otwórz w…** otwiera oryginał, gałąź lub nową rozmowę z kontekstem w Codex, Claude Code, Antigravity, Gemini CLI albo Gemini Apps — zależnie od możliwości klienta. Domyślnie otwiera się niewysłany szkic z kontekstem gotowym do wklejenia; **Wyślij jako pierwsze zapytanie…** wymaga Twojej zgody.

## Komponenty opcjonalne

Niektóre funkcje wymagają dodatkowego oprogramowania. Tablerond pobiera je sam, gdy wybierzesz **Zainstaluj** w **Ustawienia → Komponenty opcjonalne** lub tam, gdzie funkcja o to poprosi:

- archiwa chronione hasłem (około 4 MB);
- wyszukiwanie według znaczenia, tylko na Twoim komputerze (około 500 MB);
- okno pulpitu (Qt) przy uruchamianiu ze źródeł (około 80 MB); gotowe wersje już je zawierają.

Pliki pochodzą wyłącznie z przypiętych źródeł i są sprawdzane przed użyciem. Przerwane pobieranie jest kontynuowane od miejsca przerwania i możesz je zatrzymać. **Zainstaluj z folderu…** działa bez internetu: polecenie `python run.py --components` pokazuje, które pliki skopiować. **Poprzednia wersja** wraca do wcześniejszej wersji, a **Usuń** usuwa komponent.

## Gdzie są Twoje dane

Czaty znajdują się w `.tablerond/` wewnątrz projektu. Wyłącz ten folder z Git. Usunięcie czatu przenosi jego folder do `.trash` w tym samym miejscu. Szkice, klucze, ustawienia i zespoły są przechowywane w folderze danych aplikacji; gdzie on jest, pokaże **O Tablerond**. Zachowaj ten folder w tajemnicy.

Usunięcie projektu z listy zatrzymuje jego czaty i zostawia pliki. Jeśli Tablerond nie może lokalnie zweryfikować zapisanego czatu, nadal możesz czytać historię. Uczestnicy CLI zaczynają nowe sesje, a wyszukiwanie w sieci jest wyłączone.

Przed przeniesieniem kopii przenośnej na inny komputer zamknij Tablerond. Zapisane klucze mogą wymagać ponownego wpisania. Foldery projektów i modele przenosi się osobno.

## Gdy coś nie działa

- **Brak odpowiedzi** — sprawdź, czy nie czeka żądanie, czy nie ma pauzy, niedokończonego logowania lub wyczerpanego limitu.
- **Nie znaleziono CLI** — naciśnij **Szukaj ponownie** albo wskaż program przyciskiem **Przeglądaj…**.
- **Klucz niedostępny** — odblokuj systemowy magazyn kluczy i wyszukaj ponownie. W razie potrzeby wpisz klucz jeszcze raz.
- **HTTP 401 lub 403** — sprawdź dostawcę, region i dane uwierzytelniające.
- **HTTP 429** — zanim spróbujesz ponownie, sprawdź limity dostawcy dotyczące częstotliwości i wydatków.
- **Okno się nie uruchamia** — gotowa wersja otworzy zamiast niego wersję przeglądarkową. Przy uruchamianiu ze źródeł zainstaluj okno pulpitu w **Komponenty opcjonalne** albo użyj `--browser`.
- **Strona zablokowana** — otwórz Tablerond ponownie z jego programu uruchamiającego. Nie udostępniaj nikomu prywatnego linku uruchomienia.
