# 📦 Allure Analyzer - Структура проекта

## Папки:

- **src/** - Исходный код приложения
- **build/** - Скрипты сборки и конфигурация
- **docs/** - Документация
- **tools/** - Вспомогательные утилиты
- **assets/** - Ресурсы (иконки, лицензии)
- **output/** - Результаты сборки (генерируется автоматически)
  - dist/ - Собранный exe
  - build/ - Временные файлы PyInstaller
  - installer/ - Готовый установщик install.exe

## Основные скрипты:

### 📋 copy_failed_tests (папка)
Копирует .story файлы упавших тестов из Allure отчета в папку `failed_tests`.

**Быстрый запуск из корня scripts:**
```bash
run_copy_failed_tests.bat
```

**Или из папки скрипта:**
```bash
cd copy_failed_tests
copy_failed_tests.bat
```

**С параметрами:**
```bash
cd copy_failed_tests
python copy_failed_tests.py --url http://localhost:63342/allure-report/ --clear
```

См. **copy_failed_tests/COPY_FAILED_TESTS_README.md** для подробностей.

### 📊 analyze_failures.py
Полный анализ failed тестов с генерацией HTML отчета.

**Запуск:**
```bash
python analyze_failures.py --url http://server/allure-report/ --output output/report.html
```

## Быстрый старт:

1. **Настройка окружения:**
   ```
   cd build
   setup_dev.bat
   ```

2. **Тестирование GUI:**
   ```
   cd src
   python allure_analyzer_gui.py
   ```

3. **Сборка установщика:**
   ```
   cd build
   build_all.bat
   ```

Результат: **output/installer/install.exe**

## Доступные инструменты:

### 📋 Копирование упавших тестов (copy_failed_tests/)
- **copy_failed_tests.bat** - Простой запуск с диалогами
- **copy_failed_tests.py** - Python скрипт с параметрами
- **copy_failed_tests_help.bat** - Справка по командам
- **КОПИРОВАНИЕ_ТЕСТОВ_QUICK_START.txt** - Быстрая инструкция
- **COPY_FAILED_TESTS_README.md** - Полная документация
- **СКРИПТ_УСТАНОВЛЕН.txt** - Информация об установке

### 📊 Анализ ошибок
- **analyze_failures.py** - Генерация HTML отчета с анализом
- **allure_analyzer/** - Модули для парсинга Allure

## Документация:

- **docs/PROJECT_SUMMARY.md** - Полный обзор
- **docs/BUILD_INSTRUCTIONS.md** - Инструкция по сборке
- **docs/USER_GUIDE.md** - Руководство пользователя
- **docs/QUICK_REFERENCE.txt** - Быстрая справка
