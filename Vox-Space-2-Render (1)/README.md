# Vox Space 3.0 — prywatny komunikator

Aktualizacja Vox 2.0 dla jednej małej, zamkniętej grupy. Nie jest to produkcyjny Discord. Własne serwery to oddzielne przestrzenie w jednym backendzie. Nie ma publicznego katalogu, kont z hasłami ani własnych emoji. Zachowano profile GIF/MP4/WebM, wiadomości, reakcje, edycję, usuwanie i zgłoszenia.

## Aktualizacja istniejącej usługi Render

1. Rozpakuj ZIP. Na GitHub wejdź do istniejącego folderu `Vox-Space-2-Render (1)` w swoim repozytorium. Wgraj **zawartość** ZIP-a do tego folderu, nadpisując stare `server.py`, `README.md`, `render.yaml` oraz zawartość `static/`. Sprawdź, czy obok `server.py` znajduje się `requirements.txt`, a wewnątrz `static` są `app.js`, `index.html`, `style.css` i nowy `voice-worklet.js`. Nie wrzucaj ZIP-a ani dodatkowego folderu. Zatwierdź (Commit changes).
2. W Render → Settings → Build & Deploy pozostaw Root Directory puste, jeśli nazwa folderu ma spacje i nawiasy. Ustaw dokładnie:

   Build Command:
   ```sh
   cd "Vox-Space-2-Render (1)" && pip install -r requirements.txt && python -m py_compile server.py
   ```
   Start Command:
   ```sh
   cd "Vox-Space-2-Render (1)" && python server.py
   ```
   Jeżeli pliki są bezpośrednio w głównym folderze repozytorium, użyj tych samych komend bez `cd ... &&`.
3. W Environment zachowaj własne `VOX_INVITE` i `VOX_ADMIN`. Nie udostępniaj klucza admina. Opcjonalnie dodaj `PYTHON_VERSION=3.13.5` (zgodna wersja z psycopg). Health Check Path: `/health`. Pozostań przy Free.
4. Zapisz ustawienia. Wykonaj Manual Deploy → Deploy latest commit. Sprawdź, czy pojawił się status Live i czy strona się otwiera. Po wdrożeniu odśwież stronę (Ctrl+F5) i zaloguj się ponownie. Poprzedni Vox 2.0 nie zapisywał danych na stałe, więc aktualizacja zaczyna z pustą historią i nowymi profilami. Sam adres `.onrender.com` pozostaje bez zmian.

## Trwały zapis (opcjonalny, konieczny na Render Free)

Domyślnie działa lokalna baza SQLite, której plik na Render Free zniknie po restarcie/usypianiu/redeployu. Ustaw zewnętrzną bazę **przed rozpoczęciem korzystania z wersji 3**, jeśli zależy Ci na historii. Przykład: Neon Free (https://neon.com/), z pomocą rodzica/opiekuna, jeżeli wymaga tego regulamin. Utwórz bazę, skopiuj jej connection string PostgreSQL z panelu Connect (preferuj `sslmode=require` lub mocniejsze ustawienie TLS dostawcy). W Render → Environment dodaj `DATABASE_URL` = pełny connection string. Nie dodawaj go do GitHuba, nie udostępniaj na screenach ani znajomym. Nie wybieraj płatnego planu. Sprawdź aktualne limity i warunki dostawcy. Zapisz i wdroż ponownie. Vox sam tworzy tabelę `vox3_state`. W menu Vox pojawi się „Zapis: baza zewnętrzna”. Przełączenie bazy z lokalnej na zewnętrzną nie migruje starych danych.

Zachowywane są: wiadomości, profile, sesje, załączniki, role, blokady, zgłoszenia, zaproszenia prywatnych serwerów i kanały. Historia jest ograniczona do 150 najnowszych wiadomości na kanał, plików do 1,5 MB, łącznie 8 MB plików/profilowych. Dane są zapisywane jako skompresowany snapshot przy każdej zmianie (mała grupa, jeden proces). W dużej grupie może to wyczerpać limity transferu bazy i powodować opóźnienia. Nie jest to kopia zapasowa; korzystaj z narzędzi backupu dostawcy. Dane nie są szyfrowane end-to-end. W razie braku bazy na starcie aplikacja nie uruchomi się; nie czyści danych automatycznie.

## Głos — nowa ścieżka

Głos nie korzysta już z połączenia P2P WebRTC. AudioWorklet tworzy ramki PCM mono 16 kHz, wysyłane do serwera przez HTTPS, a rozmówcy odbierają je na bieżąco. Dzięki temu głos nie potrzebuje TURN. Ramki nie trafiają do bazy; są przechowywane krótkotrwale w pamięci, do około 2 sekund w aktywnej kolejce (nieużywane kolejki czyszczone okresowo). To nie jest połączenie end-to-end; host serwera technicznie może uzyskać dostęp do głosu. Limit 6 osób na kanał. Spodziewaj się większego opóźnienia i większego zużycia transferu niż w Discordzie. Darmowy serwer może nie wystarczyć przy wielu równoległych rozmowach.

Wejdźcie w ten sam kanał głosowy, zezwólcie na mikrofon. Kliknijcie 🔊 w panelu głosowym, jeśli przeglądarka nie odtwarza dźwięku; sprawdźcie głośność suwaka, głośność karty w przeglądarce, ustawienia dźwięku Windows i czy przycisk mikrofonu nie jest czerwony/wyciszony. Użyjcie aktualnego Chrome/Edge/Firefox, słuchawek i adresu HTTPS. Sprawdźcie, czy panel pokazuje „Głos: połączono”. Nie trzeba wyłączać zabezpieczeń komputera. Jeśli dalej nie słychać, sprawdźcie logi i konsolę przeglądarki; nie przesyłajcie sekretów ani tokenów.

## Ekran

Na głosowym kliknij „Udostępnij ekran”, wybierz konkretne okno lub kartę (nie cały pulpit z prywatnymi danymi). Nie udostępniaj haseł, danych osobowych ani prywatnych rozmów. Zakończ przyciskiem „Zakończ ekran” lub w przeglądarce. Tylko osoby w tym samym kanale widzą obraz. Dźwięk udostępnianej aplikacji nie jest wysyłany. Obraz korzysta z WebRTC i może nie przejść między niektórymi sieciami. W razie potrzeby administrator może skonfigurować własną usługę TURN, ustawiając w Render `TURN_URL` (np. lista adresów od dostawcy oddzielona przecinkiem), `TURN_USERNAME`, `TURN_CREDENTIAL`. Dane połączenia TURN są dostępne zalogowanym uczestnikom; użyj dedykowanych, ograniczonych poświadczeń, nie głównego klucza dostawcy. Sprawdź koszty, limity i zasady dostawcy; TURN nie jest niezbędny dla głosu. Bez rzeczywistego testu nie ma gwarancji udostępniania ekranu przez internet.

## Serwery, rangi, pliki, dźwięki

- „＋ Nowy” tworzy zamknięty serwer. Jako właściciel skopiuj prywatny kod zaproszenia strzałką u góry. Znajomy najpierw dołącza do Voxa przez główny kod, następnie klika „Dołącz” przy serwerach i wprowadza osobny kod. Możesz zmienić kod zaproszenia. Maksymalnie 8 serwerów, 12 kanałów danego typu na serwer.
- Kliknij ⋯ przy osobie → wpisz nazwę i wybierz kolor rangi. Pusta nazwa usuwa rangę. Rangi są wizualne, nie dają dodatkowych uprawnień. Tylko właściciel danego serwera (lub główny administrator na głównym serwerze) nadaje rangi i tworzy kanały. Administrator może usunąć dostęp konkretnej sesji; nie jest to niezawodny ban osoby bez kont z hasłami.
- ＋ obok pola wiadomości dodaje zdjęcie PNG/JPEG/GIF/WebP, PDF lub TXT (maks. 1,5 MB). Nie wysyłaj prywatnych zdjęć ani danych. Nie pobieraj plików z nieznanego źródła. Załącznik ma kontrolę dostępu na serwerze. Usunięcie wiadomości usuwa nieużywany plik.
- 🔔 w lewym pasku włącza dźwięki nowych wiadomości na aktualnym kanale. Działa przy otwartej stronie, nie są to systemowe push. Powiadomienia na ukrytej karcie oznaczane są w tytule.
- Sesja jest zapamiętana w tej przeglądarce. Bez kont z hasłami nie ma możliwości odzyskania sesji po usunięciu danych strony lub wylogowaniu; może to oznaczać utratę dostępu do posiadanych prywatnych serwerów. Nie wylogowuj się bez potrzeby. Nie kopiuj tokenów sesji. Używaj wyłącznie z zaufanymi znajomymi; nie publikuj zaproszeń.

## Lokalnie

Python 3.10+; bez zewnętrznej bazy nie są potrzebne biblioteki dodatkowe. `python server.py` uruchamia serwer pod http://127.0.0.1:8765. W terminalu są losowe kody, chyba że podasz własne zmienne środowiskowe. Nie udostępniaj terminala z kluczami. Lokalny test SQLite nie oznacza trwałości na Render Free. Na publicznym hostingu HTTPS jest wymagane dla mikrofonu i przechwytywania ekranu. Nie otwieraj portów routera ani nie wyłączaj zabezpieczeń.

## Testy i ograniczenia

Sprawdzono składnię Python i JavaScript, wymianę wiadomości i ramek audio przez API, uprawnienia do ról i oddzielnych przestrzeni, załącznik, sygnalizację WebRTC oraz odczyt danych z SQLite po restarcie. Próba testu Chromium została zablokowana przez politykę środowiska (ERR_BLOCKED_BY_ADMINISTRATOR). Nie przetestowano rzeczywistego mikrofonu, odtwarzania w przeglądarce, obrazu udostępnianego ekranu, zewnętrznego PostgreSQL ani wdrożenia na Render. Prototyp do małej grupy, bez audytu bezpieczeństwa.
