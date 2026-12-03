# Calacirya

<img src="images/calacirya-logo.svg" alt="Logo Calacirya" width="96">

## Windows 11 x64

Pobierz instalator `Calacirya-…-Windows-x64-Setup.exe` lub wersję przenośną
z [GitHub Releases](https://github.com/jbhn/calacirya/releases). Oba warianty
zawierają środowisko Pythona, zależności oraz ArgyllCMS 3.5.0. Wersję
przenośną rozpakuj w całości i uruchom `Calacirya.exe`.

Polski instalator pozwala wybrać instalację dla bieżącego użytkownika albo
dla wszystkich użytkowników. Na współdzielonym komputerze administrator
może zainstalować aplikację raz dla wszystkich. Sterownik USB ArgyllCMS
instaluje się na poziomie systemu i wymaga uprawnień administratora w obu
trybach. Podłącz głowicę i uruchom instalator sterownika z końcowej strony
kreatora, z menu Start albo z folderu `argyll\usb` w wersji przenośnej.
Jeśli urządzenie korzysta z innego sterownika, wybierz sterownik ArgyllCMS
w Menedżerze urządzeń zgodnie z [instrukcją ArgyllCMS](https://www.argyllcms.com/doc/Installing_MSWindows.html).
Deinstalator Calacirya pozostawia systemowy sterownik do użytku przez inne aplikacje.

Spakowana aplikacja sprawdza najnowsze stabilne wydanie GitHub w tle przy
uruchomieniu. Powiadomienie otwiera stronę wydania po potwierdzeniu.

## Budowanie wydania Windows

Na Windowsie z Pythonem 3.14 x64 oraz [Inno Setup](https://jrsoftware.org/inno-setup/downloads)
wykonaj w folderze projektu:

```powershell
python -m pip install -r requirements.txt pyinstaller==6.22.3
.\installer\build.ps1 -Version 0.1.0
```

Wyniki znajdziesz w `dist/release`. Skrypt weryfikuje sumę paczki ArgyllCMS,
buduje aplikację przez PyInstaller w trybie `--onedir --windowed` i testuje
spakowane GUI, `spotread` oraz obliczenia CCT/CRI przed kompilacją instalatora.
Parametry `-Python` i `-Iscc` przyjmują ścieżki do konkretnych narzędzi.
Tag w formacie `v0.1.0` uruchamia GitHub Actions i tworzy szkic wydania
z instalatorem, ZIP-em przenośnym, źródłami Calacirya, ArgyllCMS i sterowników
oraz sumami SHA-256. Po sprawdzeniu szkicu opublikuj go na GitHubie.

Calacirya jest udostępniana na licencji [GNU AGPL v3](LICENSE).
Informacje o dołączonych składnikach są w [third-party.txt](installer/third-party.txt).

Graficzna aplikacja dla spektrofotometru X-Rite / GretagMacbeth Eye-One Pro. Obsługuje ArgyllCMS 3.5 oraz Eye-One SDK 3.4.3. Wymaga Pythona 3.10 lub nowszego z Tcl/Tk. Do uruchomienia wystarczy `python app.py` w folderze programu.

## ArgyllCMS na Windows 11

1. Pobierz [ArgyllCMS 3.5 dla AMD/Intel x64](https://www.argyllcms.com/downloadwin.html). Rozpakuj cały pakiet. Najprościej nazwij rozpakowany folder `argyll` i umieść go obok `app.py`, aby plik wykonywalny był pod `argyll\bin\spotread.exe`. Możesz też dodać katalog `bin` programu ArgyllCMS do `PATH`.
2. Uruchom `ArgyllCMS_install_USB.exe` z folderu `usb` w pakiecie ArgyllCMS. Podłącz i1. Jeżeli Windows nadal wybiera stary sterownik X-Rite, w Menedżerze urządzeń dla i1 Pro wybierz **Aktualizuj sterownik → Przeglądaj mój komputer → Pozwól mi wybrać z listy** i wybierz sterownik Argyll. Zobacz [instrukcję ArgyllCMS dla Windows](https://www.argyllcms.com/doc/Installing_MSWindows.html). To korzysta ze zwykłej instalacji sterownika. Jeżeli Windows odrzuci również sterownik Argyll, pozostaw ustawienia rozruchu bez zmian.
3. Zamknij Excel i inne aplikacje korzystające z głowicy. Uruchom `python app.py`, wybierz **ArgyllCMS** i kliknij **Sprawdź połączenie**. Polecenie `.\argyll\bin\spotread.exe -?` w PowerShell pokazuje także listę rozpoznanych urządzeń. **Kalibruj** i **Mierz** używają ustawień wybranego trybu.

Jeżeli Argyll widzi i1 na liście, ale aplikacja zgłasza błąd otwarcia głowicy, komunikat pokazuje kod zakończenia i wyjście `spotread`. Do sprawdzenia poza aplikacją uruchom `.\argyll\bin\spotread.exe -v -c N`, zastępując `N` numerem portu i1 z listy `-?`. Gdy program czeka na klawisz, zakończ próbę przez **Q**. Jeśli ponownie zapyta o zakończenie, naciśnij **Q** drugi raz.

## Inne konfiguracje

- **Linux**. Zainstaluj ArgyllCMS z pakietu dystrybucji lub [ze strony projektu](https://www.argyllcms.com/doc/Installing.html). `spotread` musi być w `PATH`, a użytkownik musi mieć dostęp do głowicy przez USB. Uruchom `python3 app.py`.
- **Windows z działającym sterownikiem X-Rite**. Umieść `lib\EyeOne64.dll` z SDK 3.4.3 obok `app.py` i wybierz **X-Rite SDK**. Przy 32-bitowym Pythonie użyj `lib\EyeOne.dll`.

## Pomiar

- Kliknij **Sprawdź połączenie**. ArgyllCMS pokaże znaleziony model i swoją wersję. X-Rite SDK pokaże też numer seryjny i tryby zgłoszone przez urządzenie.
- **Światło odbite** (pomiar punktowy). Połóż głowicę na białej płytce i kliknij **Kalibruj**. Przyłóż głowicę do próbki i kliknij **Mierz**.
- **Światło padające** (pomiar punktowy). Załóż nasadkę do pomiaru światła padającego i wykonaj kalibrację w ciemności. Następnie skieruj nasadkę w stronę mierzonego światła i kliknij **Mierz**. Wykonaj kalibrację dla trybu, którego używasz.
- Wybierz obserwatora **2°** lub **10°** oraz iluminant. Dla światła odbitego ArgyllCMS udostępnia **A, C, D50 i D65** w tej aplikacji. X-Rite SDK oraz biel Lab dla światła padającego oferują **A, B, C, D50, D55, D65, D75, F2, F7 i F11**. Zaznacz **Widmo**, **XYZ** i **Lab** według tego, co chcesz zobaczyć w polu wyniku.
- Przycisk **Kopiuj wynik** kopiuje wiersze z etykietami **Widmo:**, **XYZ:** i **L a b:** oraz wartościami rozdzielonymi tabulatorami. Wklej je do jednej komórki startowej w arkuszu. Pierwsza komórka w każdym wierszu zawiera etykietę, a kolejne zawierają wartości liczbowe. Dla widma pierwsza wartość to 380 nm, a ostatnia 730 nm. Separator dziesiętny jest pobierany z ustawień regionalnych systemu. Przy własnych separatorach w Excelu ustaw ten sam znak.
- Kliknij **Mierz** raz, aby rozpocząć serię. Gdy pojawi się komunikat o oczekiwaniu, naciśnij przycisk na obudowie iOne. Aplikacja pokaże najnowszy wynik i doda krzywą oraz punkty do wykresów. Po odczycie poczekaj na ponowny komunikat o gotowości i naciśnij przycisk głowicy ponownie. **Zatrzymaj pomiary** kończy serię i przywraca możliwość zmiany ustawień.
- Wykresy i punkty są osobne dla każdego trybu i sposobu obsługi urządzenia. **Wyczyść wykres** usuwa krzywe bieżącego trybu. Pole tekstowe nadal zawiera ostatni wynik.
- Cienkie, przerywane linie x̄, ȳ i z̄ pokazują funkcje dopasowania barw CIE dla aktualnie wybranego obserwatora. Korzystają z osobnej skali po prawej stronie i pozostają na wykresie po wyczyszczeniu pomiarów. Zmiana obserwatora od razu aktualizuje linie odniesienia.
- Zakładka **x–y i a*–b*** pokazuje dwa kwadratowe wykresy. Chromatyczność x–y jest obliczana z XYZ i rysowana na tle obrysu CIE aktualnego obserwatora. Druga płaszczyzna przedstawia a* na osi poziomej i b* na osi pionowej, ze wspólną, symetryczną skalą. Punkty mają kolory odpowiadające krzywym widmowym, a po wskazaniu punktu widać współrzędne i ustawienia z chwili pomiaru.
- Wykresy korzystają z XYZ i Lab także po odznaczeniu tych pól w wyniku tekstowym. Dlatego w trybie światła padającego pole **Yₙ bieli Lab** jest zawsze dostępne. Zmiana ustawień dotyczy kolejnych pomiarów i obrysu CIE. **Wyczyść punkty** opróżnia oba wykresy punktowe dla bieżącego trybu.

## Interpretacja wyników

- Aby włączyć obliczanie CCT i CRI (Ra), użyj Pythona 3.10–3.14 i zainstaluj zależności poleceniem `python -m pip install -r requirements.txt`. Pip dobierze zgodną wersję Colour. W trybie światła padającego oba wyniki są dodawane automatycznie pod widmem, XYZ i Lab oraz kopiowane razem z wynikiem pomiaru.
- CCT w kelwinach (Robertson 1968) i CRI Ra (CIE 13.3:1995) są szacowane ze zmierzonego widma 380–730 nm co 10 nm dla obserwatora CIE 1931 2°. Wybrane ustawienia obserwatora i iluminantu wpływają na XYZ i Lab, a obliczenia CCT i Ra mają własne odniesienie. Kreska oznacza brak wyniku, np. przy chromatyczności poza zakresem stosowalności.

- Widmo zawiera 36 próbek od 380 do 730 nm co 10 nm. ArgyllCMS podaje odbicie w procentach, a widmo światła padającego w mW/(m²·nm). X-Rite SDK pokazuje wartości we własnej skali. Dane są wyświetlane bez zmiany jednostek.
- Dla światła odbitego ArgyllCMS oblicza XYZ z wybranym iluminantem i obserwatorem. Aplikacja przelicza te wartości na Lab względem bieli tego iluminantu z Yₙ = 100. X-Rite SDK oblicza XYZ i Lab samodzielnie.
- Dla światła padającego ArgyllCMS pracuje z opcją `-a`, a X-Rite SDK z ustawieniem `Emission`. Zwrócone XYZ opisuje widmo mierzonego światła dla wybranego obserwatora. Wybrany iluminant określa chromatyczność bieli odniesienia do obliczenia Lab. Pole **Yₙ bieli Lab** określa poziom Y tej bieli w tej samej skali co Y z pomiaru. Domyślne **100** to umowny poziom odniesienia. Ustaw Yₙ odpowiadające bieli przyjętej w Twojej metodzie pomiarowej, aby otrzymać porównywalne wyniki Lab.
- Definicję Lab podaje [CIE e-ILV](https://cie.co.at/eilvterm/17-23-076). Chromatyczności bieli pochodzą z tabeli [Standard Illuminants, UC San Diego](https://cseweb.ucsd.edu/classes/fa23/cse252A-a/lec17.pdf#page=47).

## Dane wykresu

Lokalne archiwum danych CVRL i opis jego kategorii znajdują się w [cie/cvrl/OPIS.txt](cie/cvrl/OPIS.txt).

Dołączone pliki CSV pochodzą z Color & Vision Research Laboratory (CVRL) i zachowują oryginalną treść. Tabele obejmują zakres 360–830 nm co 1 nm. Wykres widma pokazuje zakres 380–730 nm.

- [CVRL — funkcje dopasowania barw obserwatora CIE 1931 2°](http://www.cvrl.org/database/data/cmfs/ciexyz31_1.csv)
- [CVRL — funkcje dopasowania barw obserwatora CIE 1964 10°](http://www.cvrl.org/database/data/cmfs/ciexyz64_1.csv)
