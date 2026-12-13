# Hasee TX9 Control Center

Подсветка клавиатуры и вентиляторы ноутбука **Hasee TX9** (Clevo / TUXEDO) — одна
программа для Linux и Windows. Одно окно, одни настройки, один релиз на обе системы.

**Hasee TX9 Control Center** — keyboard backlight, effects and fan control for the
Hasee TX9 (Clevo/TUXEDO barebone) on Linux and Windows.

- **Linux** — GTK4 / libadwaita: обычное окно, значок в меню приложений, никакой оболочки
  не нужно. Работает в Hyprland, niri, GNOME, KDE, Xfce и нормально выглядит в любом
  разрешении. Фоновая служба держит эффект и кривую после закрытия окна.
- **Windows 10/11** — PySide6 с тем же видом. Железо — ACPI `_DSM` через подписанный
  драйвер Insyde **AcpiBridge**, который Windows ставит на `ACPI\CLV0001`. Есть трей и
  автозапуск; «Радугу» и «Дыхание» рисует само приложение, в том числе когда окно
  свёрнуто в трей.

Интерфейс на русском и английском — язык переключается в меню **⋮ → Язык**, а акцент окна
подстраивается под выбранный цвет подсветки.

## Скачать

Все файлы — в одном релизе: [Releases](https://github.com/Duchkoff/HaseeTX9-ControlCenter/releases/latest).

| Система | Что скачать |
| --- | --- |
| Windows 10/11 | `HaseeTX9ControlCenter.exe` |
| Arch, Manjaro, EndeavourOS | `*.pkg.tar.zst` |
| Debian, Ubuntu, Mint | `*_amd64.deb` |
| Fedora, openSUSE | `*.x86_64.rpm` |
| Alpine | `*.apk` |
| Любая Linux | `git clone` и `sudo ./install.sh` |

Что менялось — в [CHANGELOG.md](CHANGELOG.md).

## Как выглядит

| Linux | Windows |
| --- | --- |
| ![Linux: клавиатура](screenshots/keyboard.png) | ![Windows: клавиатура](windows/screenshots/ru-keyboard.png) |
| ![Linux: вентиляторы](screenshots/fans.png) | ![Windows: вентиляторы](windows/screenshots/ru-fans.png) |
| ![Linux: режимы](screenshots/power.png) | Та же страница в Windows-сборке |

## Что умеет

- Колесо цвета, восемь быстрых оттенков, яркость, включение и выключение подсветки.
- Акцент интерфейса (переключатели, ползунки, выбранные строки) окрашивается в выбранный цвет.
- Эффекты **Статичный**, **Радуга**, **Дыхание**. У клавиатуры с одной зоной прошивка эффектов
  не умеет: на Linux радугу и дыхание рисует фоновая служба, на Windows — само окно.
  Свернули в трей — анимация продолжается.
- Живой предпросмотр: клавиатура в окне светится выбранным цветом и эффектом.
- Кривая вентиляторов с редактированием мышью: тянуть точки, двойной клик — добавить,
  правый клик — убрать.
- Каждый вентилятор отдельно: «По кривой» или «Вручную» со своей скоростью.
- **Режимы**: четыре профиля прошивки — «Тихий», «Экономичный», «Обычный»,
  «Производительный». Профиль задаёт лимиты питания процессора (PL1 / PL2) на уровне EC,
  поэтому работает и без открытого окна. Там же — потолок частоты видеокарты NVIDIA
  через `nvidia-smi`: меньше нагрев и шум в играх.
- Всё сохраняется: на Linux — в `~/.config/haseetx9-cc/state.json`, на Windows — в
  `%APPDATA%\HaseeTX9CC\state.json`. Формат общий, настройки можно переносить.
- Трей на обеих системах: крестик скрывает окно, в меню значка — «Открыть приложение»,
  «Запускать с системой» и «Выход». Анимация и кривая вентиляторов продолжают работать
  в трее. На Windows автозапуск стартует в трее и ничего не пишет в железо до первого
  действия; на Linux настройки, как и раньше, держит фоновая служба.
- Права на железо на Linux выдаются один раз: кнопка «Разрешить доступ» просит пароль
  администратора в отдельном окне (через sudo), а затем кладёт правило udev и одноразовый
  сервис. Пароль больше не спрашивается.
- Два языка: русский и английский. Выбор запоминается в `state.json` и переживает
  перезапуск; по умолчанию язык берётся из локали системы.

## Linux: установка

Всё, что нужно, лежит внутри: зависимости ставит установщик, а модули ядра для клавиатуры
и вентиляторов (`tuxedo-drivers`, GPL-2.0) едут в пакете исходниками и собираются через DKMS
под ваше ядро — отдельно ставить `tuxedo-drivers` не надо.

**Одна команда на любом дистрибутиве:**

```sh
git clone https://github.com/Duchkoff/HaseeTX9-ControlCenter
cd HaseeTX9-ControlCenter
sudo ./install.sh
```

`install.sh` сам поставит GTK4/libadwaita, DKMS и заголовки ядра, соберёт модули, положит
приложение в `/usr`, выдаст доступ к железу и включит фоновый сервис. На CachyOS (ядро
собрано clang) он подставит `LLVM=1`, на остальных — обычный `make`.

Без root, только себе в `~/.local` (зависимости и модули должны уже быть):

```sh
./install.sh --user
```

| Система | Как поставить |
| --- | --- |
| Arch, Manjaro, EndeavourOS | готовый `*.pkg.tar.zst` из релиза или `makepkg -si` в этой папке |
| Debian, Ubuntu, Mint | `sudo apt install ./haseetx9-controlcenter_*_amd64.deb` из релиза |
| Fedora | `sudo dnf install ./haseetx9-controlcenter-*.rpm` из релиза |
| openSUSE | `sudo zypper install ./haseetx9-controlcenter-*.rpm` из релиза |
| Alpine | `sudo apk add --allow-untrusted ./haseetx9-controlcenter-*.apk` из релиза |
| Любая система | `sudo ./install.sh` — ставит всё, включая модули |

Пакеты уже содержат исходники модулей: после установки они один раз собираются через DKMS
(postinstall), и дальше DKMS пересобирает их сам при каждом обновлении ядра.

### Сборка пакетов

```sh
packaging/build.sh            # deb + rpm + apk + archlinux в dist/
packaging/build.sh deb rpm    # только нужные
```

`nfpm` скачивается сам в `packaging/.bin`, если его нет в PATH. Пакеты ставят файлы в `/usr`,
включая юнит `haseetx9-controlcenter.service` для автозапуска в фоне. Готовые пакеты лежат
в разделе **Releases** на GitHub.

### После установки

1. Откройте **Hasee TX9 Control Center** из меню приложений.
2. Нажмите **«Разрешить доступ»** (один раз, спросит пароль). Если модулей не было,
   эта же кнопка их соберёт — около минуты, окно покажет, что происходит.
3. Готово. Подсветка и вентиляторы теперь ваши, без sudo.

`sudo ./install.sh` делает шаг 2 сам, так что после него кнопка уже не нужна.

Права выдаёт udev-правило `/etc/udev/rules.d/99-haseetx9-cc.rules` и одноразовый
`haseetx9-cc-perms.service` (udev не может менять права в `/sys`, поэтому права
выставляет сервис при загрузке).

### Режимы и видеокарта

Страница **«Режимы»** — это те же профили, что переключает BIOS/Clevo Control Center.
Запись идёт в прошивку (EC) той же командой на Linux и Windows, поэтому режим значит
одно и то же в обеих системах. На этой машине (TX9, i5-10400) замерено по RAPL:

| Режим | PL1 / PL2 |
| --- | --- |
| Тихий | 20 / 40 Вт |
| Экономичный | 65 / 65 Вт |
| Обычный | 65 / 120 Вт |
| Производительный | 80 / 150 Вт |

Числа в таблице — для TX9. В приложении они не зашиты: после первого переключения
режима оно читает реальные PL1/PL2 из RAPL и запоминает их для этой машины, так что
на ноутбуке с другим CPU в строках будут его собственные ватты.

«Обычный» — это режим BIOS по умолчанию, «Производительный» — максимум, который даёт
прошивка. Совсем снять лимиты нельзя: четвёрка профилей — весь запас, который есть у EC.
Произвольный TDP слайдером не выставляется: лимиты задаёт только прошивка. Потолок
частоты видеокарты — отдельный пункт: `nvidia-smi -lgc 210,<МГц>`, снятие — `-rgc`.
Диапазон ползунка строится от карты (у 3070 Laptop — 900–2100 МГц, шаг 50 МГц), рядом
переключатель «Без ограничения». Мощность GPU на этой модели не ограничивается
(диапазон 1–140 Вт, текущая 125 Вт), а частота ограничивается нормально.

`nvidia-smi` меняет частоты только от root, поэтому «Разрешить доступ» дополнительно
кладёт маленький root-хелпер `/usr/local/lib/haseetx9-cc/power` и одну строку
`/etc/sudoers.d/haseetx9-cc`. Хелпер понимает только `gpu <число>` (400–3000 МГц, либо
`0` — снять ограничение) и ничего больше запустить не может. Удаление приложения
(`install.sh --uninstall` или пакета) убирает и хелпер, и строку sudoers.

## Linux: командная строка

Приложение можно дергать из скриптов и горячих клавиш:

```sh
haseetx9-controlcenter                 # окно
haseetx9-controlcenter --fans          # окно сразу на вентиляторах
haseetx9-controlcenter --power         # окно сразу на режимах
haseetx9-controlcenter --off           # выключить подсветку
haseetx9-controlcenter --on            # включить
haseetx9-controlcenter --toggle        # переключить
haseetx9-controlcenter --color '#7C4DFF'
haseetx9-controlcenter --brightness 60
haseetx9-controlcenter --mode rainbow  # static | rainbow | breathe
haseetx9-controlcenter --daemon        # фоновый процесс (его запускает сервис)
haseetx9-controlcenter --grant         # то же, что кнопка «Разрешить доступ», нужен root
haseetx9-controlcenter --install-driver  # собрать модули из исходников в пакете (root, DKMS)
haseetx9-controlcenter --driver-status   # есть ли уже клавиатура и /dev/tuxedo_io
```

Например, горячая клавиша в Hyprland:

```ini
bind = $mainMod, F10, exec, haseetx9-controlcenter --toggle
```

## Linux: как это работает

- Клавиатура Clevo — это модули `tuxedo_keyboard` / `clevo_acpi` / `clevo_wmi`
  (подмножество `tuxedo-drivers`, лежит в `driver/`); светодиоды видны как
  `/sys/class/leds/*kbd_backlight*` с `multi_intensity` (R G B).
- Вентиляторы — `/dev/tuxedo_io` из `tuxedo_io`, те же ioctl, что в `tuxedo_io_ioctl.h`.
  Если драйвера нет, приложение пробует обычный `hwmon` с `pwm*`.
- Фоновый процесс раз в секунду читает `state.json` и применяет кривую, а для радуги и дыхания
  перекрашивает `multi_intensity` ~11 раз в секунду.
- При первом запуске настройки подхватываются из старых конфигов, если они есть
  (`~/.config/darkshadow-hw/state.json` или `~/.config/rice/{rgb,fans}.json`).

## Linux: ограничения

- Модули собираются из исходников, поэтому нужны заголовки ядра и компилятор (установщик их
  ставит). При Secure Boot ключ DKMS надо один раз подтвердить: `mokutil --import /var/lib/dkms/mok.pub`.
- На ядрах с `CONFIG_MODULE_SIG_FORCE=y` (например, `linux-cachyos-eac`) сторонние модули
  не загрузятся вообще — подсветка и вентиляторы работать не будут, это ограничение ядра,
  а не приложения. Обычное `linux-cachyos` работает.
- Не запускайте одновременно с другим демоном подсветки/вентиляторов: два процесса будут
  перетягивать железо на себя. Для Hasee TX9 Control Center держите
  `haseetx9-controlcenter --daemon`, для старой оболочки — её собственные `rice-rgb` / `rice-fans`.
- Flatpak не поддерживается: песочница не даёт доступ к `/dev/tuxedo_io` и `/sys`.

## Windows 10/11

Сборка на PySide6: то же окно и тот же `state.json`, отличается только слой доступа к
железу. Вместо sysfs и `/dev/tuxedo_io` — ACPI `_DSM` через подписанный драйвер Insyde
**AcpiBridge** (`ACPI\CLV0001`).

1. Скачайте `HaseeTX9ControlCenter.exe` из [последнего релиза](https://github.com/Duchkoff/HaseeTX9-ControlCenter/releases/latest).
2. Запустите от имени администратора: мосту AcpiBridge нужны права, а `nvidia-smi`
   меняет частоту видеокарты только от администратора.
3. SmartScreen → «Подробнее» → «Выполнить в любом случае».

Крестик скрывает окно в трей; открыть приложение, включить автозапуск и полностью выйти можно
из меню значка. В трее «Радуга» и «Дыхание» продолжают светиться, а кривая вентиляторов —
работать. При автозапуске приложение стартует в трее и ничего не пишет в железо до первого
действия. Подсветка, яркость, эффекты и вентиляторы проверены на живой машине; подробности
и протокол — в [`windows/README.md`](windows/README.md).

## English

One app for Linux and Windows: the same window, the same `state.json`, and one release with
builds for both systems.

| Linux | Windows |
| --- | --- |
| ![Linux: keyboard](screenshots/en-keyboard.png) | ![Windows: keyboard](windows/screenshots/en-keyboard.png) |
| ![Linux: fans](screenshots/en-fans.png) | ![Windows: fans](windows/screenshots/en-fans.png) |
| ![Linux: modes](screenshots/en-power.png) | The same page in the Windows build |

On Linux it is a standalone GTK4/libadwaita app for the keyboard backlight and the fans of
the **Hasee TX9** (Clevo/TUXEDO) laptop. Colour wheel, eight quick colours, brightness, static/rainbow/breathe
effects, a draggable fan curve and per-fan auto/fixed speed. The accent of the window follows
the colour you pick. The **Modes** page holds four firmware profiles — Quiet, Economy, Normal and
Performance — which set the processor power limits (PL1 / PL2) in the EC, so they work with the
window closed, plus a cap for the NVIDIA graphics clock via `nvidia-smi`. The interface speaks
Russian and English — switch it in **⋮ → Language**;
the choice is saved. State lives in `~/.config/haseetx9-cc/state.json` and is kept applied by
a small systemd user service. One-time permission setup is a button in the window (it asks for
the administrator password in its own window and installs a udev rule plus a oneshot service).
The same setup adds a tiny root helper and one sudoers line for the GPU clock cap; purge removes
both.

The Windows 10/11 build uses PySide6 and looks the same. The hardware goes through Clevo's
ACPI `_DSM` and the signed Insyde **AcpiBridge** driver instead of sysfs and `/dev/tuxedo_io`.
Download `HaseeTX9ControlCenter.exe` from the [latest release](https://github.com/Duchkoff/HaseeTX9-ControlCenter/releases/latest)
and run it as administrator; SmartScreen → More info → Run anyway. The Modes page uses the same
four firmware profiles as the Linux build, and the graphics clock cap goes through `nvidia-smi`,
so it needs administrator rights too. The close button hides the
window into the tray, where Show, Start with Windows, and Quit live. Rainbow and breathe keep
glowing in the tray, and the fan curve keeps working; an autostarted instance still touches
nothing until you act.

Install Linux with one command: `sudo ./install.sh` (it installs GTK4/libadwaita, DKMS, the kernel
headers, builds the bundled tuxedo modules, installs the app and the access rule), or with the
package for your distribution — the modules are inside it and DKMS builds them on install.
`./install.sh --user` keeps everything in `~/.local`. CLI: `--off`, `--on`, `--toggle`,
`--color`, `--brightness`, `--mode`, `--fans`, `--power`, `--minimized`, `--daemon`, `--grant`,
`--install-driver`. The close button hides the window into the tray (a StatusNotifierItem
icon, so Waybar, Quickshell, KDE and the GNOME extension all show it); the tray menu has
Show, Start with the system, and Quit.

MIT.
