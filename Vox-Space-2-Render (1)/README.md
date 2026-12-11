# Vox Space 2.0 — prywatny komunikator

Prototyp do rozmów z zaproszonymi znajomymi. Nie jest publiczną platformą ani gotowym produktem do masowego użytku. Interfejs po polsku, responsywny, dwa motywy. Nie wymaga instalacji aplikacji przez znajomych.

## Render Free — uruchomienie przez internet

1. Rozpakuj ZIP. Zawartość folderu (server.py, render.yaml, static, README.md) prześlij do nowego **prywatnego** repozytorium na GitHub. Nie umieszczaj w repozytorium żadnych sekretów. Jeśli nie możesz samodzielnie założyć konta zgodnie z regulaminem usług, skorzystaj z pomocy rodzica/opiekuna.
2. Zaloguj się na https://dashboard.render.com/ i wybierz **New → Blueprint**, połącz repozytorium i wybierz utworzenie usług z `render.yaml`. Sprawdź, czy plan usługi to **Free**. Nie wybieraj płatnych dodatków. Alternatywnie wybierz New → Web Service, połącz repozytorium i ustaw Runtime Python, Build Command `python -m py_compile server.py`, Start Command `python server.py`, Instance Type Free, Health Check Path `/health`. W Environment dodaj `VOX_INVITE` i `VOX_ADMIN` jako dwa różne, długie losowe sekrety (np. przez generator sekretów Render). Blueprint generuje je sam.
3. Po udanym wdrożeniu otwórz przydzielony adres HTTPS `*.onrender.com`. W ustawieniach usługi w Render → Environment sprawdź wartości VOX_INVITE (kod zaproszenia) i VOX_ADMIN (klucz administracyjny). Nie wysyłaj klucza administracyjnego nikomu. Podaj na stronie Vox nick i kod zaproszenia; jeśli jesteś właścicielem, rozwiń pole administratora i podaj też jego klucz.
4. W Vox kliknij ↗ przy nazwie serwera, aby skopiować prywatny link zaproszenia. Wyślij go wyłącznie znajomemu, którego znasz. Znajomy wpisuje swój nick i dołącza. Obaj korzystacie z tego samego adresu HTTPS.

## Lokalnie

W folderze z `server.py` uruchom `python server.py` (Windows: `py server.py`). Konsola poda adres http://localhost:8765, kod i klucz administratora. Nie wyłączaj zabezpieczeń Windows. Nie wystawiaj portów routera do Internetu. Do komunikacji poza domem użyj hostingu HTTPS.

## Funkcje

- Prywatny dostęp z kodem, tymczasowe sesje z losowym tokenem, wznowienie po odświeżeniu tej samej karty.
- Kanały tekstowe i głosowe, status, nick i profilowe PNG/JPEG/GIF/WebP/MP4/WebM do 1,5 MB. Film profilowy zapętlony i wyciszony. Możliwość wyłączenia wyświetlania profilowych.
- Wysyłanie, edycja, usuwanie własnych wiadomości; odpowiedzi, emoji, reakcje, wyszukiwanie w bieżącym kanale.
- Administrator może dodawać kanały tekstowe, usuwać dowolne wiadomości i obsługiwać zgłoszenia. Użytkownik może blokować innych, co ukrywa ich wiadomości i uniemożliwia połączenia głosowe z nimi. Zgłoszenia widzi właściciel, nie są wysyłane do zewnętrznej służby moderacji.
- Kanały głosowe WebRTC, mikrofon, wyciszenie i rozłączenie. STUN pomaga w połączeniach między sieciami; bez serwera TURN niektóre połączenia nie zadziałają. Nie nagrywa dźwięku. Połączenia P2P mogą ujawniać adres sieciowy rozmówcom. Nie zapraszaj obcych.

## Ograniczenia i prywatność

Render Free usypia usługę po około 15 minutach bez ruchu, wybudzenie może zająć około minuty. Limit planu darmowego jest opisany na https://render.com/docs/free. Wszystkie dane (wiadomości, profile, sesje, kanały i zgłoszenia) są przechowywane **tylko w RAM** i znikają po restarcie/uśpieniu. Sekrety ustawione w środowisku Render pozostają. Maksymalnie 30 sesji na uruchomienie, 150 wiadomości na kanał, 8 osób na kanał głosowy; brak trwałych kont, wiadomości prywatnych i szyfrowania end-to-end tekstu. Administrator może zobaczyć zgłoszoną treść; właściciel hostingu może mieć dostęp do danych. Media są dostępne przez trudne do odgadnięcia adresy, nie są zasobami z osobnym logowaniem — nie wysyłaj prywatnych danych ani zdjęć. Wideo profilowe nie jest wideorozmową. Kody udostępniaj tylko prywatnie, zmień je w Render, jeśli wyciekną (restart usunie aktualne sesje). Nie stosuj prototypu do publicznych serwerów lub wrażliwych rozmów.

Źródła: https://render.com/docs/free, https://render.com/docs/web-services, https://render.com/docs/blueprint-spec

Wylogowanie usuwa tymczasowy profil i zwalnia nick, ale zostawia dotychczasowe wiadomości. Zamknięcie karty nie jest wylogowaniem, lecz sesja może nie być dostępna po zamknięciu przeglądarki. Blokada dotyczy konkretnej sesji, nie jest trwałym banem. Nie zapraszaj osób, którym nie ufasz.

Testy wykonane lokalnie: poprawność składni Python i JavaScript; API dla dwóch sesji — zaproszenie, wiadomość, edycja i usuwanie z kontrolą uprawnień, reakcja, profil i plik GIF, tworzenie kanału, zgłoszenie, blokowanie i sygnalizacja głosowa. Przeglądarka testowa nie mogła otworzyć lokalnego adresu z powodu ograniczeń środowiska; wygląd, odtwarzanie filmów, rzeczywiste audio i wdrożenie Render wymagają dalszej weryfikacji.
