# Duskers — русская локализация: план разведки и работ

Дата разведки: 2026-12-08. Игровой локальный инструментарий: `D:\universal-modder` (`um` CLI установлен, `D:\Tools\bin\um.exe`).

## Установка игры
- Путь: `G:\SteamLibrary\steamapps\common\Duskers` (Steam AppID 254320, Misfits Attic, 2016)
- EXE: `Duskers.exe` x86; античита нет; загрузчиков не установлено.
- Сейвов на машине пока нет: ни `Documents\My Games\Duskers`, ни `AppData\LocalLow\Misfits Attic\Duskers` не существует (игра ещё не запускалась этим профилем или данные не созданы). Перед первым патченым запуском: `um backup` + бэкап игровых файлов.

## Движок (um scan)
- Unity **5.3.4f1**, backend **Mono**, `.NET 3.5**-профиль (подтверждено сообществом: моды только net35, иначе TypeLoadException).
- Кандидатные загрузчики по `um scan`: BepInEx 5 / MelonLoader. ВНИМАНИЕ: для Unity 5.3/net35 современные сборки BepInEx почти наверняка не подойдут. Проверенный для именно Duskers маршрут сообщества — **UMM (Unity Mod Manager)** с записью GameInfo (EventSystem.cctor → MainMenu.Initialize), см. LoganDark/DuskersGive. Альтернативы: juanmuscaria Duskers-Modloader (замена Assembly-CSharp-firstpass.dll + Harmony), DSMFramework.

## Откуда берётся текст (главное)
Отдельной системы локализации в коде НЕТ (Transifex-проект 2016 г. так и не доехал до релиза: русский 51%, 32.15K слов, Steam — только English). Текст хранится в трёх местах:

1. **TextAsset-ы в `resources.assets`** (166 шт., не сжаты): XML-определения — `CommandDefinitions` (~4.1K слов описаний/справки), `DroneUpgradeLibrary` (~0.5K), `secret_commands` (~2.4K), `DungeonDefinitions` (9.3K, в основном атрибуты/имена типов кораблей — прозу не содержит), сюжетные логи (~118 шт., ~11K слов), словари имён (`ShipNames`, `SystemNames`, `OutpostNames`, `GalaxyNames`, `DroneNames` — процедурная генерация, переводить спорно). Плюс 4 txt в `StreamingAssets\DataStore\Objectives`.
2. **Хардкод в `Assembly-CSharp.dll`** (декомпиляция ILSpy 8.1 в `lab/decomp`, 1081 файл): ~2057 «предметных» литералов, ~16.9K слов (меню MainMenu, ответы консоли DungeonManager/Drone, HelpManual, TutorialManagerClass, Credits и т.д.; в топе также дев-инструменты GameEditorScript/CameraReplacementTest — в релизном UI не участвуют).
3. **Сериализованные UI-подписи в сценах level0–3**: почти пусты (17 вхождений m_Text) — UI наполняется из кода на рантайме.

Команды консоли (`navigate`, `open`, `scan`…) — это английский синтаксис ввода, их НЕ переводим; переводим описания, справки и ответы.

Рендер текста — два пути:
- uGUI `Text` (консоль ConsoleWindow3, HUD) — шрифт задаётся компонентом;
- legacy IMGUI (меню, диалоги — `GUI.Window/Label` через MenuPanelUI, скин `UI/TableSkin`).

## БЛОКЕР: шрифты
Все 12 встроенных Font-объектов — динамические TTF (FontData ~7–48 КБ), атлас генерится в рантайме. **Кириллицы нет ни в одном**: Fixedsys500c (Menu/MenuTitle/Console/StoryLogs), SUPERKAR, WHITRABT, MiniKongo, OCRAEXT, 04B_08_, acknowtt, SG_0 — cmap проверен fontTools, U+0400–04FF = 0 глифов везде. Простая замена строк даст квадраты/пустоту. Шрифтовое решение обязательно: рантайм-подмена на OS-шрифт с кириллицей (Consolas/Courier New/Arial — см. `Font.CreateDynamicFontFromOSFont`) либо встраивание/слияние TTF с кириллицей в FontData.

## Внешние источники перевода
- GitHub `NuclearWork/Duskers_RUS` (упомянут в отзыве Steam): **404, репозиторий удалён**, в Wayback Machine пусто. Готового патча нет.
- Transifex «Duskers Translation», русский 51% — можно попробовать скачать как черновик при полном объёме (нужен доступ/аккаунт).

## Кандидатные маршруты патча
- **R1. Runtime-мод (UMM + Harmony, net35)**: словарь EN→RU внешним файлом; хуки на `Text.set_text`/`GUIContent`/консольные сенды; подмена шрифта. Плюсы: не трогает файлы игры красным патчем, легко править словарь, переживает обновления Steam. Минусы: нужен лоадер в папке игры (спрашивать пользователя), IMGUI-хуки сложнее, форматированные строки (`string.Format`) требуют шаблонов с плейсхолдерами.
- **R2. Прямой патч файлов**: правка TextAsset-ов (UnityPy/UABEA) + строк в Assembly-CSharp.dll (dnSpyEx) + замена FontData TTF. Плюсы: выглядит родной локализацией, без лоадера работает в IMGUI и везде. Минусы: обновление Steam затирает, откат только из бэкапа, UnityPy round-trip для Unity 5.3 ещё предстоит доказать на копии.

## Следующий шаг
Вертикальный срез (одно меню + консоль + один лог + шрифт на русском), проверка скриншотом в реальной игре — и только потом расширять словарь. Объём (срез / весь интерфейс / полный перевод ~30K слов) и маршрут (R1/R2) — решение пользователя.
