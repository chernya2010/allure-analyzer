# Инструкция по сборке установщика Allure Analyzer

## 📋 Подготовка к сборке

### 1. Установите необходимое ПО

**Python 3.10 или выше:**
```bash
# Проверка версии
python --version
```

**Зависимости Python:**
```bash
cd scripts
pip install -r requirements.txt
pip install pyinstaller pillow
```

**Inno Setup 6.x:**
- Скачайте: https://jrsoftware.org/isdl.php
- Установите в стандартную папку: `C:\Program Files (x86)\Inno Setup 6\`

### 2. Создайте иконку приложения

**Вариант 1 - Автоматически (простая иконка):**
```bash
python create_icon.py
```

**Вариант 2 - Вручную:**
- См. инструкции в `ICON_CREATION.md`
- Поместите готовый `icon.ico` в папку `scripts/`

### 3. Проверьте файлы

Убедитесь, что в папке `scripts/` есть:
- ✅ `allure_analyzer_gui.py` - GUI приложение
- ✅ `AllureAnalyzer.spec` - конфигурация PyInstaller
- ✅ `installer_setup.iss` - скрипт Inno Setup
- ✅ `build_installer.py` - скрипт сборки
- ✅ `icon.ico` - иконка приложения
- ✅ `requirements.txt` - зависимости
- ✅ `allure_analyzer/` - модули приложения

## 🔨 Сборка установщика

### Автоматическая сборка (рекомендуется)

Запустите bat-файл:
```bash
build_all.bat
```

Этот скрипт:
1. ✅ Проверит Python и зависимости
2. ✅ Соберет exe файл с PyInstaller
3. ✅ Скомпилирует установщик с Inno Setup
4. ✅ Создаст `AllureAnalyzer_Setup_v1.0.0.exe` в папке `installer_output/`

### Ручная сборка (пошагово)

**Шаг 1 - Сборка exe:**
```bash
python build_installer.py
```

Результат: `dist/AllureAnalyzer.exe`

**Шаг 2 - Компиляция установщика:**

Вариант A - через командную строку:
```bash
"C:\Program Files (x86)\Inno Setup 6\ISCC.exe" installer_setup.iss
```

Вариант B - через GUI:
1. Откройте `installer_setup.iss` в Inno Setup Compiler
2. Нажмите `Build` → `Compile`

Результат: `installer_output/AllureAnalyzer_Setup_v1.0.0.exe`

## ✅ Проверка сборки

### 1. Тестирование exe

```bash
# Запустите напрямую
dist\AllureAnalyzer.exe
```

Проверьте:
- ✅ Окно открывается без ошибок
- ✅ Поле ввода URL активно
- ✅ Кнопка "Старт" disabled до ввода URL
- ✅ Кнопка "Старт" активируется после ввода
- ✅ Можно вставить URL и запустить анализ

### 2. Тестирование установщика

**Установка:**
```bash
installer_output\AllureAnalyzer_Setup_v1.0.0.exe
```

Проверьте:
- ✅ Мастер установки на русском языке
- ✅ Можно выбрать путь установки
- ✅ Опция создания ярлыка на рабочем столе
- ✅ Установка Playwright браузеров
- ✅ Ярлык создан на рабочем столе
- ✅ Приложение в меню Пуск
- ✅ Приложение запускается

**Удаление:**
- Параметры → Приложения → Allure Analyzer → Удалить
- ИЛИ запустите `unins000.exe` в папке установки

## 🐛 Возможные проблемы

### PyInstaller не находит модули

**Решение:**
```bash
pip install --upgrade pyinstaller
pyinstaller --clean AllureAnalyzer.spec
```

### Ошибка при импорте playwright

**Решение:**
Добавьте в `hiddenimports` в `AllureAnalyzer.spec`:
```python
hiddenimports = [
    'playwright',
    'playwright.sync_api',
    'playwright._impl._driver',
]
```

### Большой размер exe файла

**Это нормально!** Standalone exe включает:
- Python runtime (~20 MB)
- Все библиотеки (~30 MB)
- Playwright (~50 MB)

Итого: ~100-150 MB

### Antivirus блокирует exe

**Решение:**
1. Добавьте исключение в антивирус
2. Подпишите exe цифровой подписью (для продакшена)

## 📦 Структура сборки

```
scripts/
├── dist/                          # Собранное приложение
│   ├── AllureAnalyzer.exe        # Основной exe
│   ├── README.md                 # Документация
│   ├── LICENSE.txt               # Лицензия
│   └── icon.ico                  # Иконка
├── build/                        # Временные файлы (можно удалить)
├── installer_output/             # Готовый установщик
│   └── AllureAnalyzer_Setup_v1.0.0.exe
└── logs/                         # Логи сборки
```

## 🚀 Релиз новой версии

1. Обновите версию в `installer_setup.iss`:
   ```
   #define MyAppVersion "1.0.1"
   ```

2. Соберите заново:
   ```bash
   build_all.bat
   ```

3. Протестируйте установщик

4. Опубликуйте:
   - Загрузите на корпоративный сервер
   - ИЛИ на GitHub Releases
   - ИЛИ разошлите по команде

## 📝 Чеклист перед релизом

- [ ] Протестирован exe напрямую
- [ ] Протестирован установщик
- [ ] Протестирован деинсталлятор
- [ ] Проверены все зависимости
- [ ] Обновлена документация
- [ ] Обновлен номер версии
- [ ] Создан changelog

---

**При возникновении проблем:**
- Проверьте логи в `logs/`
- Проверьте `build/` на наличие ошибок компиляции
- Убедитесь, что все зависимости установлены

**Успешной сборки! 🎉**
