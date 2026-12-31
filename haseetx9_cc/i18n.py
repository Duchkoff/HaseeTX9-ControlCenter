"""i18n: two languages, no gettext.

The language is picked from the saved preference first, then from the system locale.
The menu writes the preference to ~/.config/haseetx9-cc/state.json, so the choice
survives restarts and is the same for the window and the daemon.
"""
import json
import os

RU = {
    "app.name": "Hasee TX9 Control Center",
    "app.comment": "Подсветка клавиатуры и вентиляторы ноутбуков Clevo/TUXEDO",
    "page.keyboard": "Клавиатура",
    "page.fans": "Вентиляторы",
    "rgb.title": "Подсветка клавиатуры",
    "rgb.color": "Цвет",
    "rgb.brightness": "Яркость",
    "rgb.power": "Подсветка",
    "rgb.on": "Вкл.",
    "rgb.off": "Выкл.",
    "rgb.effects": "Эффекты",
    "rgb.static": "Статичный",
    "rgb.rainbow": "Радуга",
    "rgb.breathe": "Дыхание",
    "rgb.drag": "Тяните по колесу — цвет применяется сразу",
    "rgb.static_hint": "Один цвет на всей клавиатуре",
    "rgb.rainbow_hint": "Цвета плавно перетекают",
    "rgb.breathe_hint": "Цвет мягко пульсирует",
    "rgb.onezone": "Одна зона: цвет и эффекты — на всю клавиатуру",
    "rgb.keep_hint": "Цвет и эффект сохраняются после перезагрузки.",
    "rgb.idle_title": "Таймер подсветки",
    "rgb.idle_hint": "Гасит подсветку, если долго не нажимать клавиши; первое нажатие возвращает её.",
    "rgb.idle_never": "Никогда",
    "rgb.idle_sec": "%d сек",
    "rgb.idle_min": "%d мин",
    "rgb.idle_no_input": "Нет доступа к /dev/input: добавьте пользователя в группу input, иначе таймер не сможет заметить нажатие клавиш.",
    "rgb.soft_note": "У этой клавиатуры одна зона подсветки, поэтому радугу и дыхание рисует приложение.",
    "rgb.missing": "Подсветка клавиатуры не найдена.",
    "rgb.missing_hint": "Нужны модули ядра для клавиатуры. Нажмите «Разрешить доступ» — приложение соберёт их само через DKMS (около минуты).",
    "rgb.cant_write": "Клавиатура есть, но писать может только администратор. Разреши доступ ниже.",
    "fans.title": "Вентиляторы",
    "fans.curve": "Кривая вентиляторов",
    "fans.curve_hint": "Авто-вентиляторы идут по этой кривой: температура → скорость",
    "fans.our_curve": "Наша кривая",
    "fans.firmware": "Прошивка",
    "fans.auto": "По кривой",
    "fans.manual": "Вручную",
    "fans.speed": "Скорость",
    "fans.temp": "Температура",
    "fans.missing": "Вентиляторы не найдены.",
    "fans.missing_hint": "Нужен модуль tuxedo_io для вентиляторов. Нажмите «Разрешить доступ» — приложение соберёт его само через DKMS (около минуты).",
    "fans.permission": "Вентиляторы есть, но /dev/tuxedo_io доступен только администратору. Разреши доступ ниже.",
    "fans.nohw": "Драйвер загружен, но не отвечает. Попробуй перезагрузиться.",
    "fans.present": "есть",
    "fans.per_fan_hint": "Каждый вентилятор можно оставить на кривой или задать ему свою скорость.",
    "setup.title": "Нужен доступ к железу",
    "setup.body": "Подсветка и вентиляторы принадлежат root. Один раз разреши доступ: правило udev и маленький сервис отдадут их твоей группе, пароль больше не понадобится.",
    "setup.button": "Разрешить доступ",
    "setup.ask_title": "Один раз нужен пароль администратора",
    "setup.ask_body": "sudo поставит маленький помощник для смены частоты видеокарты и строку в sudoers. После этого режимы GPU работают без пароля. Пароль вводится в отдельном окне.",
    "setup.allow": "Продолжить",
    "setup.cancel": "Отмена",
    "setup.working": "Запрашиваю права и собираю модули…",
    "setup.done": "Доступ настроен",
    "setup.failed": "Не удалось получить доступ",
    "setup.cancelled": "Запрос прав отменён",
    "setup.manual": "Можно и вручную: sudo haseetx9-controlcenter --grant",
    "askpass.title": "Пароль администратора",
    "askpass.body": "Один раз, чтобы установить помощник для смены частоты видеокарты. Пароль читает только sudo.",
    "askpass.cancel": "Отмена",
    "askpass.ok": "Продолжить",
    "app.about": "О программе",
    "app.quit": "Закрыть",
    "app.footer": "Подсветка и вентиляторы Clevo/TUXEDO · работает в любом окружении",
    "app.start": "Запускать в фоне",
    "app.start_hint": "Эффект подсветки и кривая вентиляторов работают, даже когда окно закрыто",
    "app.no_display": "Нет графического окружения",
    "page.keyboard.subtitle": "Цвет, яркость и эффект — сразу на клавиатуре",
    "page.fans.subtitle": "Кривая, температуры и скорость каждого вентилятора",
    "rgb.presets": "Быстрый выбор",
    "rgb.preset_ice": "Лёд",
    "rgb.preset_mint": "Мята",
    "rgb.preset_lime": "Лайм",
    "rgb.preset_gold": "Золото",
    "rgb.preset_coral": "Коралл",
    "rgb.preset_rose": "Роза",
    "rgb.preset_violet": "Фиалка",
    "rgb.preset_blue": "Синий",
    "fans.help.title": "Как это работает",
    "fans.help.curve": "Тяните точки мышью, двойной клик — новая точка, правый клик — убрать.",
    "fans.help.profile": "«По кривой» — вентилятор идёт за температурой, «Вручную» — держит свою скорость.",
    "fans.help.keep": "Настройки сохраняются и работают в фоне, даже когда окно закрыто.",
    "page.power": "Режимы",
    "page.power.subtitle": "Лимиты питания процессора и потолок частоты видеокарты",
    "power.mode": "Режим работы",
    "power.mode_hint": "Это профили прошивки. PL1 — длительная мощность, PL2 — краткая. Полностью лимиты не снимаются: «Производительный» — максимум, который даёт BIOS.",
    "power.watts": "%d / %d Вт",
    "power.quiet": "Тихий",
    "power.quiet_hint": "тише всего, для браузера и офиса",
    "power.eco": "Экономичный",
    "power.eco_hint": "ровный, без коротких ускорений",
    "power.standard": "Обычный",
    "power.standard_hint": "как в BIOS по умолчанию",
    "power.performance": "Производительный",
    "power.performance_hint": "максимум прошивки для игр и рендера",
    "power.now": "Сейчас в прошивке: PL1 %d Вт · PL2 %d Вт",
    "power.no_rapl": "Лимиты питания не читаются на этой машине.",
    "power.hw_missing": "Прошивка не отвечает",
    "power.hw_missing_hint": "Нужен модуль tuxedo_io для вентиляторов и режимов. Нажмите «Разрешить доступ» — приложение соберёт его само.",
    "power.permission": "Режим меняется через /dev/tuxedo_io, а он доступен только администратору. Разреши доступ ниже.",
    "power.gpu": "Видеокарта",
    "power.gpu_hint": "Потолок частоты графического ядра: меньше нагрев и шум в играх. Ограничение снимается при перезагрузке и ставится снова при запуске приложения.",
    "power.gpu_none": "Без ограничения",
    "power.gpu_mhz": "%d МГц",
    "power.gpu_cap": "Потолок частоты",
    "power.gpu_now": "Сейчас %s МГц · максимум %s МГц",
    "power.gpu_missing": "NVIDIA не найдена — ограничение частоты недоступно.",
    "power.need_access": "Чтобы менять частоту видеокарты, разреши доступ один раз.",
    "power.applied": "Режим применён",
    "power.gpu_applied": "Частота видеокарты применена",
    "power.failed": "Не удалось применить",
    "power.help.title": "Как это работает",
    "power.help.mode": "Режим — лимит питания процессора из прошивки; «Обычный» — как в BIOS, «Производительный» — её максимум.",
    "power.help.fans": "Вентиляторы живут на своей странице: режим их не перезаписывает.",
    "power.help.gpu": "Потолок частоты видеокарты ставит nvidia-smi; приложение возвращает его после перезагрузки.",
    "power.help.save": "Выбор сохраняется в state.json и применяется при каждом запуске.",
    "lang.menu": "Язык",
    "lang.system": "Как в системе",
    "lang.ru": "Русский",
    "lang.en": "English",
    "lang.changed": "Язык переключён",
    "tray.show": "Открыть приложение",
    "tray.autostart": "Запускать с системой",
    "tray.quit": "Выход",
    "tray.tooltip": "Подсветка и вентиляторы",
    "tray.hint": "Свернулось в трей: значок в баре, клик — открыть окно.",
}

EN = {
    "app.name": "Hasee TX9 Control Center",
    "app.comment": "Keyboard lighting and fans for Clevo/TUXEDO laptops",
    "page.keyboard": "Keyboard",
    "page.fans": "Fans",
    "rgb.title": "Keyboard lighting",
    "rgb.color": "Colour",
    "rgb.brightness": "Brightness",
    "rgb.power": "Backlight",
    "rgb.on": "On",
    "rgb.off": "Off",
    "rgb.effects": "Effects",
    "rgb.static": "Static",
    "rgb.rainbow": "Rainbow",
    "rgb.breathe": "Breathe",
    "rgb.drag": "Drag around the wheel — the colour is applied right away",
    "rgb.static_hint": "One colour across the keyboard",
    "rgb.rainbow_hint": "The colours flow into each other",
    "rgb.breathe_hint": "The colour softly pulses",
    "rgb.onezone": "One zone: the colour and the effects cover the whole keyboard",
    "rgb.keep_hint": "The colour and the effect survive a reboot.",
    "rgb.idle_title": "Backlight timer",
    "rgb.idle_hint": "Turns the backlight off after a while without key presses; the next key brings it back.",
    "rgb.idle_never": "Never",
    "rgb.idle_sec": "%d s",
    "rgb.idle_min": "%d min",
    "rgb.idle_no_input": "No access to /dev/input: add the user to the input group, otherwise the timer cannot notice key presses.",
    "rgb.soft_note": "This keyboard has one lighting zone, so rainbow and breathe are animated by the app.",
    "rgb.missing": "No keyboard backlight was found.",
    "rgb.missing_hint": "The kernel modules for the keyboard are missing. Press “Allow access”: the app builds them itself with DKMS (about a minute).",
    "rgb.cant_write": "The keyboard is there, but only the administrator can write it. Grant access below.",
    "fans.title": "Fans",
    "fans.curve": "Fan curve",
    "fans.curve_hint": "Auto fans follow this curve: temperature → speed",
    "fans.our_curve": "Our curve",
    "fans.firmware": "Firmware",
    "fans.auto": "Follows the curve",
    "fans.manual": "Fixed speed",
    "fans.speed": "Speed",
    "fans.temp": "Temperature",
    "fans.missing": "No fans were found.",
    "fans.missing_hint": "The tuxedo_io module for the fans is missing. Press “Allow access”: the app builds it itself with DKMS (about a minute).",
    "fans.permission": "The fans are there, but /dev/tuxedo_io is for the administrator. Grant access below.",
    "fans.nohw": "The driver is loaded but does not answer. Try a reboot.",
    "fans.present": "present",
    "fans.per_fan_hint": "Every fan can follow the curve or keep a speed of its own.",
    "setup.title": "Access to the hardware is needed",
    "setup.body": "The backlight and the fans belong to root. Allow access once: a udev rule and a small service hand them to your group, and no password is asked again.",
    "setup.button": "Allow access",
    "setup.ask_title": "The administrator password is needed once",
    "setup.ask_body": "sudo installs a tiny helper for the graphics clock and one sudoers line. After that the GPU modes work without a password. The password is typed in a separate window.",
    "setup.allow": "Continue",
    "setup.cancel": "Cancel",
    "setup.working": "Asking for permission and building the modules…",
    "setup.done": "Access is set up",
    "setup.failed": "Could not get access",
    "setup.cancelled": "The request was cancelled",
    "setup.manual": "Or by hand: sudo haseetx9-controlcenter --grant",
    "askpass.title": "Administrator password",
    "askpass.body": "Needed once to install the helper for the graphics clock. Only sudo reads the password.",
    "askpass.cancel": "Cancel",
    "askpass.ok": "Continue",
    "app.about": "About",
    "app.quit": "Quit",
    "app.footer": "Keyboard lighting and fans for Clevo/TUXEDO · works in any desktop",
    "app.start": "Keep running in the background",
    "app.start_hint": "The effect and the fan curve keep working while the window is closed",
    "app.no_display": "No graphical session",
    "page.keyboard.subtitle": "Colour, brightness and effect — live on the keyboard",
    "page.fans.subtitle": "The curve, the temperatures and the speed of every fan",
    "rgb.presets": "Quick colours",
    "rgb.preset_ice": "Ice",
    "rgb.preset_mint": "Mint",
    "rgb.preset_lime": "Lime",
    "rgb.preset_gold": "Gold",
    "rgb.preset_coral": "Coral",
    "rgb.preset_rose": "Rose",
    "rgb.preset_violet": "Violet",
    "rgb.preset_blue": "Blue",
    "fans.help.title": "How it works",
    "fans.help.curve": "Drag the points with the mouse, double-click to add one, right-click to remove.",
    "fans.help.profile": "“Follows the curve” tracks the temperature, “Fixed speed” holds a speed of its own.",
    "fans.help.keep": "The settings are saved and keep working in the background while the window is closed.",
    "page.power": "Modes",
    "page.power.subtitle": "Processor power limits and a cap for the graphics clock",
    "power.mode": "Power mode",
    "power.mode_hint": "These are firmware profiles. PL1 is the long-term limit, PL2 the short boost. The limits are never removed completely: Performance is the highest the BIOS offers.",
    "power.watts": "%d / %d W",
    "power.quiet": "Quiet",
    "power.quiet_hint": "the quietest, for the browser and office work",
    "power.eco": "Economy",
    "power.eco_hint": "even, without short boosts",
    "power.standard": "Normal",
    "power.standard_hint": "what the BIOS uses by default",
    "power.performance": "Performance",
    "power.performance_hint": "the firmware maximum for games and rendering",
    "power.now": "Firmware now: PL1 %d W · PL2 %d W",
    "power.no_rapl": "The power limits cannot be read on this machine.",
    "power.hw_missing": "The firmware does not answer",
    "power.hw_missing_hint": "The tuxedo_io module for the fans and the modes is missing. Press “Allow access”: the app builds it itself.",
    "power.permission": "The mode goes through /dev/tuxedo_io, which belongs to the administrator. Grant access below.",
    "power.gpu": "Graphics card",
    "power.gpu_hint": "A cap for the graphics clock: less heat and noise in games. The cap is dropped on reboot and set again when the app starts.",
    "power.gpu_none": "No cap",
    "power.gpu_cap": "Clock cap",
    "power.gpu_mhz": "%d MHz",
    "power.gpu_now": "Now %s MHz · maximum %s MHz",
    "power.gpu_missing": "No NVIDIA GPU was found — the clock cap is not available.",
    "power.need_access": "Grant access once to change the graphics clock.",
    "power.applied": "Mode applied",
    "power.gpu_applied": "Graphics clock applied",
    "power.failed": "Could not apply",
    "power.help.title": "How it works",
    "power.help.mode": "A mode is a processor power limit from the firmware; Normal is the BIOS default and Performance is its maximum.",
    "power.help.fans": "The fans live on their own page: a mode never overwrites them.",
    "power.help.gpu": "The graphics clock is capped by nvidia-smi; the app sets the cap again after a reboot.",
    "power.help.save": "The choice is saved in state.json and applied on every start.",
    "lang.menu": "Language",
    "lang.system": "Same as the system",
    "lang.ru": "Русский",
    "lang.en": "English",
    "lang.changed": "Language switched",
    "tray.show": "Open app",
    "tray.autostart": "Start with the system",
    "tray.quit": "Quit",
    "tray.tooltip": "Lighting and fans",
    "tray.hint": "Minimised to the tray: click the icon in the bar to open the window.",
}


_preference = None


def _saved():
    """the language chosen in the menu, "" when the system decides"""
    global _preference
    if _preference is None:
        try:
            with open(os.path.join(os.path.expanduser("~"), ".config", "haseetx9-cc",
                                   "state.json")) as f:
                _preference = (json.load(f).get("lang") or "").strip()
        except Exception:
            _preference = ""
    return _preference


def set_language(value):
    """remember the choice in the state file, so the daemon and the next run use it too"""
    global _preference
    _preference = value or ""
    try:
        from . import core
        st = core.load_state()
        st["lang"] = _preference
        core.save_state(st)
    except Exception:
        pass


def preference():
    """the saved choice: "ru", "en" or "" for the system locale"""
    return _saved()


def language():
    pref = _saved()
    if pref in ("ru", "en"):
        return pref
    for var in ("LC_ALL", "LC_MESSAGES", "LANG"):
        v = os.environ.get(var, "")
        if v:
            return "ru" if v.lower().startswith("ru") else "en"
    return "en"


TABLE = {"ru": RU, "en": EN}

# the short names the menu shows
NAMES = {"ru": "Русский", "en": "English"}


def tr(key, lang=None):
    lang = lang or language()
    return TABLE.get(lang, EN).get(key) or EN.get(key) or key
