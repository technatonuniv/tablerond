# Tablerond – podręcznik użytkownika

## Pierwsza dyskusja

1. Wybierz **Dodaj projekt** i wskaż folder, w którym Tablerond może zapisać dyskusję. Na pierwszą próbę wybierz pusty folder.
2. Wybierz **Nowy czat** i zadaj pytanie. Spróbuj np. „Zaproponuj dwa sposoby uporządkowania moich notatek. Podaj po jednej zalecie każdego z nich”.
3. Wybierz uczestników. W trybie **Zapytaj wszystkich** wystarczy jeden model. Do dyskusji wybierz co najmniej dwa miejsca.
4. Sprawdź odbiorców i kliknij **Rozpocznij**. W każdej chwili możesz wstrzymać dyskusję, dodać informacje lub ją zatrzymać.

Uruchom `python run.py --demo --open`, aby wypróbować symulowane odpowiedzi bez zużywania limitu modeli. Nawet w wersji demo operacje na plikach i pobieranie dołączanych stron odbywają się naprawdę.

## Podłączanie modelu

CLI to program zainstalowany na komputerze. API pozwala aplikacji Tablerond kontaktować się bezpośrednio z modelem. Oba rozwiązania mogą działać w jednym czacie.

- W przypadku Claude Code lub Codex CLI otwórz ustawienia uczestnika i w razie potrzeby zaloguj się.
- Wybierz **Dodaj API**. Wskaż usługę i region, z których pochodzi klucz. Wpisz dokładny identyfikator modelu i sprawdź, dokąd trafią dane. Wklej klucz wyłącznie w polu klucza.
- W przypadku Ollama lub LM Studio uruchom zaufany serwer lokalny i wpisz identyfikator lokalnego modelu. Sprawdź, czy serwer nie przesyła danych do chmury.

Opcja **Zapamiętaj klucz na tym komputerze** korzysta z zabezpieczeń systemu operacyjnego. Używaj jej tylko na zaufanym koncie. W przeciwnym razie klucz działa do zatrzymania serwera. **Usuń klucz** usuwa również zapisaną kopię. Samo zamknięcie przeglądarki nie zatrzymuje serwera.

Zapis profilu nie wysyła żądania. Użycie opcji **Testuj** może być płatne. Abonament na aplikację do czatu nie zawsze obejmuje dostęp do API.

Tablerond automatycznie wykrywa zainstalowane CLI. Jeśli któregoś brakuje, kliknij ikonę folderu obok uczestnika i wybierz program lub wklej pełną ścieżkę. Aby przywrócić wyszukiwanie, wybierz **Znajdź automatycznie**.

## Wybór udostępnianych danych

Wybierz **Dostęp do projektu** dla uczestnika API. Sprawdź folder i model. Ustawienia dotyczą tego profilu w tym projekcie.

- **Przy każdym żądaniu** możesz przeczytać dokładną treść przed wysłaniem. Odmowa oznacza, że nic nie zostanie wysłane.
- **Raz na czat** to ustawienie domyślne. Potwierdź zgodę ponownie po zatrzymaniu, rozgałęzieniu lub ponownym uruchomieniu.
- **Swobodna dyskusja** pozwala wybranemu profilowi odpowiadać bez kolejnych pytań o zgodę. Limity wydatków nadal obowiązują.

Domyślnie udostępniasz tylko tekst czatu. Osobno włącz udostępnianie plików i stron lub zmian Git. Odpowiedzi i cytaty mogą zawierać informacje nawet z wykluczonych plików. Zmiana uprawnień nie cofnie wysłanych danych.

## Prowadzenie rozmowy

W trybie **Dyskusja** uczestnicy odpowiadają sobie nawzajem. **Runda w ciemno** najpierw zbiera niezależne opinie, a potem otwiera dyskusję. W trybie **Zapytaj wszystkich** odpowiedzi pozostają niezależne.

Wybierz **Role i miejsca**, aby przypisać rolę lub dodać drugie miejsce. Wpisz `@Codex`, aby zwrócić się do jednego uczestnika. **Wstrzymaj** pozwala dokończyć bieżące odpowiedzi. **Zatrzymaj** przerywa dyskusję i zachowuje historię.

Wybierz **Podsumowanie**, aby zebrać decyzje i dalsze kroki. **Arbiter** może rozstrzygnąć spór. Sprawdź, kto otrzyma treść rozmowy.

## Udostępnianie materiałów

Dołącz plik tekstowy, wybierz plik projektu, dodaj stronę internetową lub wybierz zmiany Git. Sprawdź wybór przed wysłaniem. Nie umieszczaj haseł ani kluczy prywatnych w wiadomościach i załącznikach.

Uczestnicy połączeni bezpośrednio przez API nie mają dostępu do folderu projektu ani obrazów. Otrzymują dozwolony tekst obejmujący maksymalnie ostatnie 60 000 znaków dyskusji i materiałów. CLI może czytać pliki projektu. Używaj wyłącznie zaufanych poleceń.

## Kontrola kosztów

Zacznij od niskiego dziennego limitu wywołań. Wszystkie miejsca i czaty danego profilu korzystają z jednego limitu. Testy, podsumowania i werdykty też się do niego wliczają.

Otwórz **Nazwa, limity i ceny**, aby ustawić długość odpowiedzi i obie ceny za milion tokenów. Token to niewielki fragment tekstu. W sekcji **Więcej opcji** możesz ustawić limit dla całego czatu.

Kwoty w dolarach są szacunkowe. Przed wysłaniem Tablerond rezerwuje kwotę na odpowiedź maksymalnej długości. Jeśli zużycie jest nieznane, szacunek pozostaje w mocy. Przerwanie żądania nie zawsze zapobiega naliczeniu opłaty. Ustaw limit również u dostawcy.

## Sprawdzanie proponowanych zmian

Tryb pracy jest domyślnie wyłączony. Tylko Claude Code i Codex CLI mogą na twoje polecenie edytować osobną kopię roboczą Git. Przeczytaj całe porównanie przed podjęciem decyzji.

- **Zachowaj gałąź** zapisuje commit w osobnej gałęzi.
- **Zastosuj w folderze roboczym** przenosi zmiany do folderu roboczego bez zatwierdzania.
- **Odrzuć** usuwa zmiany z osobnej kopii.

Jeśli Git zgłosi problem, sprawdź kopię roboczą przed kolejną próbą.

## Znajdowanie i zapisywanie czatów

Wybierz projekt na pasku bocznym lub wyszukaj frazę. Przy wiadomości wybierz **Rozgałęź od tego miejsca**, aby poprowadzić rozmowę w innym kierunku. Możesz wyeksportować rozmowę z panelu uczestników. Sprawdź wyeksportowany tekst przed udostępnieniem.

Czaty znajdują się w folderze `.tablerond/` w projekcie. Wyklucz go z Git. Usunięcie czatu przenosi jego folder do `.trash`. Wersje robocze trafiają do folderu danych aplikacji.

## Rozwiązywanie problemów

- **Brak odpowiedzi** – sprawdź, czy żądanie czeka na zgodę, czy czat jest wstrzymany, czy trzeba się zalogować lub czy wyczerpano limit.
- **Klucz niedostępny** – odblokuj systemowy magazyn kluczy i kliknij **Szukaj ponownie**. W razie potrzeby ponownie wpisz klucz.
- **HTTP 401 lub 403** – sprawdź dostawcę, region i dane uwierzytelniające.
- **HTTP 429** – przed kolejną próbą sprawdź u dostawcy limity częstotliwości żądań i wydatków.
- **Strona zablokowana** – otwórz ponownie Tablerond za pomocą programu startowego. Zachowaj prywatny link startowy dla siebie.
