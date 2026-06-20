# -*- coding: utf-8 -*-
"""
Allure Analyzer - GUI Application
Графический интерфейс для анализа упавших тестов Allure
"""

import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from tkinter.scrolledtext import ScrolledText
import os
import sys
import logging
import webbrowser
from pathlib import Path
from threading import Thread
from datetime import datetime
import multiprocessing
import time

# КРИТИЧЕСКИ ВАЖНО: Устанавливаем путь для Playwright BROWSERS ДО любых импортов playwright
# Это должно быть самым первым, что мы делаем!
browsers_path = Path.home() / "AppData" / "Local" / "ms-playwright"
browsers_path.mkdir(parents=True, exist_ok=True)
os.environ['PLAYWRIGHT_BROWSERS_PATH'] = str(browsers_path)
print(f"[STARTUP] PLAYWRIGHT_BROWSERS_PATH установлен: {browsers_path}")

# Защита от повторного запуска при использовании multiprocessing в Windows exe
if sys.platform.startswith('win'):
    multiprocessing.freeze_support()

# Добавляем путь к модулям
script_dir = Path(__file__).parent
sys.path.insert(0, str(script_dir))

from allure_analyzer.scraper import AllureScraper
from allure_analyzer.classifier import ErrorClassifier
from allure_analyzer.report_generator import ReportGenerator


class TkTextHandler(logging.Handler):
    """Лог-хендлер для вывода записей в Tkinter Text/ScrolledText виджет."""

    def __init__(self, root, append_callback):
        super().__init__()
        self.root = root
        self.append_callback = append_callback

    def emit(self, record):
        try:
            msg = self.format(record)
            self.root.after(0, self.append_callback, msg)
        except Exception:
            self.handleError(record)


class AllureAnalyzerGUI:
    """Графический интерфейс для Allure Analyzer"""
    
    def __init__(self, root):
        self.root = root
        self.root.title("Allure Analyzer")
        self.root.geometry("900x650")
        self.root.minsize(800, 560)
        self.root.resizable(True, True)
        
        # Иконка (если есть)
        try:
            icon_path = script_dir / "icon.ico"
            if icon_path.exists():
                self.root.iconbitmap(str(icon_path))
        except:
            pass
        
        # Центрируем окно
        self._center_window()
        
        # Переменные
        self.url_var = tk.StringVar()
        self.url_var.trace('w', self._on_url_change)
        self.is_running = False
        self.live_log_handler = None
        
        # Настраиваем логирование (ДО создания интерфейса, т.к. _setup_clipboard_bindings использует logger)
        self._setup_logging()
        
        # Создаем интерфейс
        self._create_widgets()
        self._attach_live_log_handler()
        
    def _center_window(self):
        """Центрирует окно на экране"""
        self.root.update_idletasks()
        width = self.root.winfo_width()
        height = self.root.winfo_height()
        x = (self.root.winfo_screenwidth() // 2) - (width // 2)
        y = (self.root.winfo_screenheight() // 2) - (height // 2)
        self.root.geometry(f'{width}x{height}+{x}+{y}')
        
    def _create_widgets(self):
        """Создает элементы интерфейса"""
        
        # Заголовок
        title_frame = tk.Frame(self.root, bg="#2c3e50", height=80)
        title_frame.pack(fill=tk.X)
        title_frame.pack_propagate(False)
        
        title_label = tk.Label(
            title_frame, 
            text="🔍 Allure Analyzer",
            font=("Segoe UI", 20, "bold"),
            bg="#2c3e50",
            fg="white"
        )
        title_label.pack(pady=20)
        
        subtitle_label = tk.Label(
            title_frame,
            text="Анализ упавших тестов Allure",
            font=("Segoe UI", 10),
            bg="#2c3e50",
            fg="#ecf0f1"
        )
        subtitle_label.pack()
        
        # Основной контейнер
        main_frame = tk.Frame(self.root, padx=30, pady=30)
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        # Поле ввода URL
        url_label = tk.Label(
            main_frame,
            text="URL Allure отчета:",
            font=("Segoe UI", 11, "bold")
        )
        url_label.pack(anchor=tk.W, pady=(0, 8))
        
        # Контейнер для поля ввода и кнопки вставки
        url_input_frame = tk.Frame(main_frame)
        url_input_frame.pack(fill=tk.X)
        
        self.url_entry = tk.Entry(
            url_input_frame,
            textvariable=self.url_var,
            font=("Segoe UI", 11),
            relief=tk.SOLID,
            borderwidth=1
        )
        self.url_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=8)
        self.url_entry.focus()
        
        # Кнопка "Вставить" из буфера обмена
        self.paste_btn = tk.Button(
            url_input_frame,
            text="📋 Вставить",
            font=("Segoe UI", 9),
            bg="#3498db",
            fg="white",
            activebackground="#2980b9",
            activeforeground="white",
            relief=tk.FLAT,
            cursor="hand2",
            command=self._paste_from_clipboard_button,
            padx=10,
            pady=8
        )
        self.paste_btn.pack(side=tk.RIGHT, padx=(5, 0))
        
        # Добавляем контекстное меню для вставки
        self._create_context_menu()
        
        # Настраиваем биндинги для Ctrl+V (в PyInstaller exe стандартные не работают)
        self._setup_clipboard_bindings()
        
        # Подсказка
        hint_label = tk.Label(
            main_frame,
            text="Например: https://allure.ilex.by/... или localhost:8080/allure-report",
            font=("Segoe UI", 9),
            fg="#7f8c8d"
        )
        hint_label.pack(anchor=tk.W, pady=(5, 0))
        
        # Progress bar
        self.progress_frame = tk.Frame(main_frame)
        self.progress_frame.pack(fill=tk.X, pady=(16, 0))
        
        self.progress = ttk.Progressbar(
            self.progress_frame,
            mode='indeterminate',
            length=640
        )
        
        self.status_label = tk.Label(
            self.progress_frame,
            text="",
            font=("Segoe UI", 9),
            fg="#27ae60"
        )

        # Блок живых логов анализа
        log_label = tk.Label(
            main_frame,
            text="Логи выполнения анализа:",
            font=("Segoe UI", 10, "bold")
        )
        log_label.pack(anchor=tk.W, pady=(12, 6))

        self.live_log_text = ScrolledText(
            main_frame,
            height=11,
            font=("Consolas", 9),
            wrap=tk.WORD,
            state=tk.DISABLED,
            relief=tk.SOLID,
            borderwidth=1
        )
        self.live_log_text.pack(fill=tk.BOTH, expand=True)
        self._setup_live_log_bindings()
        
        # Кнопки
        button_frame = tk.Frame(main_frame)
        button_frame.pack(side=tk.BOTTOM, fill=tk.X, pady=(30, 0))
        
        # Кнопка "Закрыть"
        close_btn = tk.Button(
            button_frame,
            text="Закрыть",
            font=("Segoe UI", 11),
            bg="#95a5a6",
            fg="white",
            activebackground="#7f8c8d",
            activeforeground="white",
            relief=tk.FLAT,
            cursor="hand2",
            command=self._on_close,
            width=15,
            height=2
        )
        close_btn.pack(side=tk.LEFT)
        
        # Кнопка "Старт"
        self.start_btn = tk.Button(
            button_frame,
            text="Старт",
            font=("Segoe UI", 11, "bold"),
            bg="#27ae60",
            fg="white",
            activebackground="#229954",
            activeforeground="white",
            relief=tk.FLAT,
            cursor="hand2",
            command=self._on_start,
            width=15,
            height=2,
            state=tk.DISABLED
        )
        self.start_btn.pack(side=tk.RIGHT)
        
    def _paste_from_clipboard_button(self):
        """Обработчик кнопки 'Вставить' - вставляет текст из буфера обмена"""
        try:
            self.logger.info("Кнопка 'Вставить' нажата")
            # Устанавливаем фокус на поле ввода
            self.url_entry.focus_set()
            # Вызываем обработчик вставки
            self._handle_paste()
        except Exception as e:
            self.logger.error(f"Ошибка при вставке через кнопку: {e}")
    
    def _handle_paste(self, event=None):
        """Вставляет текст из буфера обмена в поле URL"""
        try:
            self.logger.info("Вставка из буфера обмена")
            text = self.root.clipboard_get()
            self.logger.info(f"Текст из буфера: {text[:50]}..." if len(text) > 50 else f"Текст из буфера: {text}")
            
            # Получаем текущую позицию курсора
            insert_pos = self.url_entry.index(tk.INSERT)
            
            # Если есть выделенный текст - удаляем
            try:
                if self.url_entry.selection_present():
                    self.url_entry.delete(tk.SEL_FIRST, tk.SEL_LAST)
                    self.logger.info("Удален выделенный текст")
            except tk.TclError:
                pass
            
            # Вставляем текст в текущую позицию курсора
            self.url_entry.insert(insert_pos, text)
            self.logger.info("Текст вставлен успешно")
            
            return 'break'
        except tk.TclError as e:
            self.logger.error(f"Ошибка при вставке из буфера: {e}")
            messagebox.showerror("Ошибка", f"Не удалось вставить из буфера обмена:\n{e}")
            return 'break'
        except Exception as e:
            self.logger.error(f"Неожиданная ошибка при вставке: {e}")
            messagebox.showerror("Ошибка", f"Неожиданная ошибка при вставке:\n{e}")
            return 'break'
    
    def _setup_clipboard_bindings(self):
        """Настраивает биндинги для Ctrl+V, Ctrl+C, Ctrl+X"""
        
        # Виртуальное событие вставки (используется контекстным меню и биндингами ниже)
        self.url_entry.bind('<<Paste>>', self._handle_paste)

        def ctrl_v_handler(event):
            return self._handle_paste(event)

        def select_all_handler(event=None):
            self.url_entry.focus_set()
            self.url_entry.select_range(0, tk.END)
            self.url_entry.icursor(tk.END)
            return 'break'

        def copy_handler(event=None):
            self.url_entry.event_generate('<<Copy>>')
            return 'break'

        def cut_handler(event=None):
            self.url_entry.event_generate('<<Cut>>')
            return 'break'

        def keypress_handler(event):
            # В Windows при русской раскладке keysym для V может быть 'м'.
            # Проверяем и keycode, и keysym, чтобы Ctrl-комбинации работали независимо от раскладки.
            is_ctrl_pressed = bool(event.state & 0x0004)
            if not is_ctrl_pressed:
                return None

            keysym = event.keysym.lower()

            if event.keycode == 86 or keysym in ('v', 'м'):
                return self._handle_paste(event)
            if event.keycode == 65 or keysym in ('a', 'ф'):
                return select_all_handler(event)
            if event.keycode == 67 or keysym in ('c', 'с'):
                return copy_handler(event)
            if event.keycode == 88 or keysym in ('x', 'ч'):
                return cut_handler(event)

            return None

        # Биндим Ctrl+V несколькими способами для надежной работы в PyInstaller exe
        self.url_entry.bind('<Control-v>', ctrl_v_handler)
        self.url_entry.bind('<Control-V>', ctrl_v_handler)
        self.url_entry.bind('<KeyPress>', keypress_handler)
        
        # Для Ctrl+C и Ctrl+X используем стандартные события
        self.url_entry.bind('<Control-c>', copy_handler)
        self.url_entry.bind('<Control-C>', copy_handler)
        self.url_entry.bind('<Control-x>', cut_handler)
        self.url_entry.bind('<Control-X>', cut_handler)
        
        # Ctrl+A для выделения всего
        self.url_entry.bind('<Control-a>', select_all_handler)
        self.url_entry.bind('<Control-A>', select_all_handler)

    def _copy_live_log_selection(self, event=None):
        """Копирует выделенный текст из окна логов в буфер обмена."""
        try:
            selected_text = self.live_log_text.get('sel.first', 'sel.last')
            self.root.clipboard_clear()
            self.root.clipboard_append(selected_text)
            self.logger.info("Скопирован фрагмент логов в буфер обмена")
        except tk.TclError:
            self.logger.info("Копирование логов: ничего не выделено")
        return 'break'

    def _setup_live_log_bindings(self):
        """Настраивает горячие клавиши для окна логов."""

        def log_keypress_handler(event):
            is_ctrl_pressed = bool(event.state & 0x0004)
            if not is_ctrl_pressed:
                return None

            keysym = event.keysym.lower()
            if event.keycode == 67 or keysym in ('c', 'с'):
                return self._copy_live_log_selection(event)
            return None

        self.live_log_text.bind('<Control-c>', self._copy_live_log_selection)
        self.live_log_text.bind('<Control-C>', self._copy_live_log_selection)
        self.live_log_text.bind('<KeyPress>', log_keypress_handler)
    
    def _create_context_menu(self):
        """Создает контекстное меню для поля ввода URL"""
        self.context_menu = tk.Menu(self.root, tearoff=0)
        self.context_menu.add_command(label="Вырезать", command=lambda: self.url_entry.event_generate("<<Cut>>"))
        self.context_menu.add_command(label="Копировать", command=lambda: self.url_entry.event_generate("<<Copy>>"))
        self.context_menu.add_command(label="Вставить", command=lambda: self.url_entry.event_generate("<<Paste>>"))
        self.context_menu.add_separator()
        self.context_menu.add_command(label="Выделить всё", command=lambda: self.url_entry.select_range(0, tk.END))
        
        # Биндим правую кнопку мыши
        self.url_entry.bind("<Button-3>", self._show_context_menu)
        
    def _show_context_menu(self, event):
        """Показывает контекстное меню"""
        try:
            self.context_menu.tk_popup(event.x_root, event.y_root)
        finally:
            self.context_menu.grab_release()
    
    def _setup_logging(self):
        """Настраивает логирование"""
        # Используем AppData для логов в установленном приложении
        log_dir = Path.home() / "AppData" / "Local" / "AllureAnalyzer" / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        
        self.log_dir = log_dir  # Сохраняем путь для использования в сообщениях об ошибках
        
        # Создаем файл лога с явным указанием пути
        log_file = log_dir / f"analyzer_gui_{datetime.now().strftime('%Y%m%d')}.log"
        
        # Настраиваем логгер явно
        self.logger = logging.getLogger('AllureAnalyzerGUI')
        self.logger.setLevel(logging.INFO)
        
        # Удаляем существующие обработчики (если есть)
        self.logger.handlers.clear()
        
        # Добавляем file handler
        file_handler = logging.FileHandler(log_file, encoding='utf-8', mode='a')
        file_handler.setLevel(logging.INFO)
        file_handler.setFormatter(logging.Formatter('%(asctime)s [%(levelname)s] %(message)s'))
        self.logger.addHandler(file_handler)
        
        # Добавляем console handler для отладки
        console_handler = logging.StreamHandler()
        console_handler.setLevel(logging.INFO)
        console_handler.setFormatter(logging.Formatter('%(asctime)s [%(levelname)s] %(message)s'))
        self.logger.addHandler(console_handler)

        # Подключаем логи модулей анализатора к тем же обработчикам.
        self.analysis_logger = logging.getLogger('allure_analyzer')
        self.analysis_logger.setLevel(logging.INFO)
        self.analysis_logger.handlers.clear()
        self.analysis_logger.addHandler(file_handler)
        self.analysis_logger.addHandler(console_handler)
        
        # Тестовое сообщение
        self.logger.info(f"=== Allure Analyzer GUI запущен ===")
        self.logger.info(f"Файл лога: {log_file}")
        self.logger.info(f"Рабочая директория: {os.getcwd()}")

    def _attach_live_log_handler(self):
        """Подключает хендлер логирования для вывода в окно приложения."""
        if self.live_log_handler is not None:
            return

        self.live_log_handler = TkTextHandler(self.root, self._append_live_log)
        self.live_log_handler.setLevel(logging.INFO)
        self.live_log_handler.setFormatter(
            logging.Formatter('%(asctime)s [%(levelname)s] %(message)s', datefmt='%H:%M:%S')
        )
        self.logger.addHandler(self.live_log_handler)
        self.analysis_logger.addHandler(self.live_log_handler)

    def _append_live_log(self, message):
        """Добавляет строку в окно живых логов."""
        if not hasattr(self, 'live_log_text'):
            return

        self.live_log_text.config(state=tk.NORMAL)
        self.live_log_text.insert(tk.END, message + "\n")
        self.live_log_text.see(tk.END)

        # Ограничиваем размер, чтобы интерфейс не тормозил на длинных сессиях.
        lines = int(self.live_log_text.index('end-1c').split('.')[0])
        if lines > 1500:
            self.live_log_text.delete('1.0', '301.0')

        self.live_log_text.config(state=tk.DISABLED)

    def _clear_live_log(self):
        """Очищает окно живых логов перед новым запуском анализа."""
        if not hasattr(self, 'live_log_text'):
            return

        self.live_log_text.config(state=tk.NORMAL)
        self.live_log_text.delete('1.0', tk.END)
        self.live_log_text.config(state=tk.DISABLED)
        
    def _on_url_change(self, *args):
        """Обработчик изменения URL"""
        url = self.url_var.get().strip()
        if url and not self.is_running:
            self.start_btn.config(state=tk.NORMAL, bg="#27ae60")
        else:
            self.start_btn.config(state=tk.DISABLED, bg="#95a5a6")
            
    def _on_close(self):
        """Обработчик кнопки Закрыть"""
        if self.is_running:
            if messagebox.askyesno("Подтверждение", "Анализ выполняется. Закрыть приложение?"):
                self.root.destroy()
        else:
            self.root.destroy()

    def _normalize_report_url(self, raw_url):
        """Нормализует URL отчета: добавляет http:// для localhost/127.0.0.1 без схемы."""
        url = raw_url.strip()
        lower_url = url.lower()

        if lower_url.startswith('http://') or lower_url.startswith('https://'):
            return url

        if lower_url.startswith('localhost') or lower_url.startswith('127.0.0.1'):
            return f"http://{url}"

        return url
            
    def _on_start(self):
        """Обработчик кнопки Старт"""
        url = self._normalize_report_url(self.url_var.get())
        self.url_var.set(url)
        
        if not url:
            messagebox.showwarning("Ошибка", "Введите URL Allure отчета")
            return
            
        # Валидация URL
        if not (url.startswith('http://') or url.startswith('https://')):
            messagebox.showwarning(
                "Ошибка",
                "Некорректный URL. Используйте http://, https:// или localhost:порт/путь"
            )
            return
            
        # Запускаем анализ в отдельном потоке
        self.is_running = True
        self.start_btn.config(state=tk.DISABLED, bg="#95a5a6")
        self._clear_live_log()
        self.logger.info("Запуск нового анализа")
        
        # Показываем прогресс
        self.progress.pack(pady=(0, 10))
        self.status_label.pack()
        self.progress.start(10)
        
        thread = Thread(target=self._run_analysis, args=(url,), daemon=True)
        thread.start()
        
    def _update_status(self, message):
        """Обновляет статус в GUI"""
        self.logger.info(message)
        self.root.after(0, lambda: self.status_label.config(text=message))
        
    def _run_analysis(self, url):
        """Выполняет анализ в фоновом потоке"""
        try:
            total_start = time.perf_counter()
            self.logger.info(f"Начало анализа: {url}")
            self._update_status("Подготовка браузера...")
            
            # Шаг 1: Сбор данных
            self._update_status("Подключение к Allure отчету...")
            collect_start = time.perf_counter()
            with AllureScraper(url) as scraper:
                # История запусков заметно замедляет обработку больших отчетов,
                # для GUI режима отключаем ее по умолчанию.
                failed_stories = scraper.get_failed_stories(include_history=False)
            self.logger.info("Время сбора данных: %.2f сек", time.perf_counter() - collect_start)
            
            if not failed_stories:
                self.root.after(0, lambda: messagebox.showinfo(
                    "Результат",
                    "Не найдено упавших тестов в отчете"
                ))
                self._analysis_complete(None)
                return
            
            # Шаг 2: Классификация
            self._update_status(f"Классификация {len(failed_stories)} stories...")
            classify_start = time.perf_counter()
            config_path = script_dir / "allure_analyzer" / "config_vividus.yaml"
            classifier = ErrorClassifier(str(config_path))
            
            classified_stories = []
            total_stories = len(failed_stories)
            for index, story in enumerate(failed_stories, start=1):
                if index == 1 or index % 25 == 0 or index == total_stories:
                    self._update_status(f"Классификация stories: {index}/{total_stories}...")

                classified_scenarios = []
                for scenario in story['scenarios']:
                    try:
                        classified_scenarios.append(classifier.classify_scenario(scenario))
                    except Exception as scenario_error:
                        self.logger.error(
                            "Ошибка классификации scenario '%s': %s",
                            scenario.get('name', 'unknown'),
                            scenario_error,
                            exc_info=True
                        )
                        # Не блокируем весь анализ из-за одного проблемного сценария.
                        classified_scenarios.append({
                            **scenario,
                            'classification': classifier.CATEGORY_POSSIBLE_DEFECT,
                            'subcategory': 'Classification Error',
                            'priority': 'medium',
                            'recommendation': 'Ошибка классификации. Требуется ручной анализ.',
                            'is_definite_defect': False,
                            'is_possible_defect': True,
                            'is_definite_test_issue': False
                        })
                story['scenarios'] = classified_scenarios
                classified_stories.append(story)
            self.logger.info("Время классификации: %.2f сек", time.perf_counter() - classify_start)
            
            # Статистика
            all_scenarios = [sc for story in classified_stories for sc in story['scenarios']]
            statistics = classifier.get_statistics(all_scenarios)
            
            # Шаг 3: Генерация отчета
            self._update_status("Генерация HTML отчета...")
            report_start = time.perf_counter()
            
            # Папка "Загрузки"
            downloads_folder = Path.home() / "Downloads"
            downloads_folder.mkdir(exist_ok=True)
            
            # Имя файла с timestamp
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            output_file = downloads_folder / f"allure_analysis_{timestamp}.html"
            
            generator = ReportGenerator()
            html_report = generator.generate(classified_stories, statistics, url)
            
            # Сохраняем отчет
            with open(output_file, 'w', encoding='utf-8') as f:
                f.write(html_report)
            self.logger.info("Время генерации отчета: %.2f сек", time.perf_counter() - report_start)
            
            self.logger.info(f"Отчет сохранен: {output_file}")
            
            # Открываем в браузере
            self._update_status("Открытие отчета в браузере...")
            webbrowser.open(str(output_file))
            self.logger.info("Общее время анализа: %.2f сек", time.perf_counter() - total_start)
            
            # Успех
            self.root.after(0, lambda: messagebox.showinfo(
                "Успешно!",
                f"Отчет создан и открыт в браузере:\n\n{output_file}\n\n"
                f"Найдено stories: {len(classified_stories)}\n"
                f"Потенциальные дефекты приложения: {statistics['definite_defects']}\n"
                f"Возможно дефекты: {statistics['possible_defects']}\n"
                f"Потенциальные дефекты автотестов: {statistics['definite_test_issues']}"
            ))
            
            self._analysis_complete(output_file)
            
        except Exception as e:
            self.logger.error(f"Ошибка при анализе: {e}", exc_info=True)
            log_path = str(self.log_dir) if hasattr(self, 'log_dir') else "AppData\\Local\\AllureAnalyzer\\logs"
            self.root.after(0, lambda: messagebox.showerror(
                "Ошибка",
                f"Произошла ошибка при анализе:\n\n{str(e)}\n\n"
                f"Подробности в логах:\n{log_path}"
            ))
            self._analysis_complete(None)
            
    def _analysis_complete(self, output_file):
        """Завершение анализа"""
        self.is_running = False
        if output_file:
            self.logger.info("Анализ завершен успешно")
        else:
            self.logger.info("Анализ завершен с ошибкой или без результатов")
        self.root.after(0, lambda: self.progress.stop())
        self.root.after(0, lambda: self.progress.pack_forget())
        self.root.after(0, lambda: self.status_label.pack_forget())
        self.root.after(0, lambda: self._on_url_change())


def main():
    """Точка входа в приложение"""
    root = tk.Tk()
    app = AllureAnalyzerGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
