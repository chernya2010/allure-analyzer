"""
Модуль для извлечения данных из Allure HTML отчета через Playwright
"""

import json
import re
import subprocess
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import List, Dict, Any, Optional, Tuple
from playwright.sync_api import sync_playwright, Page, Browser
import logging

logger = logging.getLogger(__name__)


def ensure_browser_installed():
    """Проверяет и устанавливает браузер Chromium для Playwright при необходимости"""
    import os
    from pathlib import Path

    def _try_install_in_process():
        """Пробует установить браузер через модуль playwright внутри текущего процесса."""
        try:
            from playwright.__main__ import main as playwright_main

            logger.info("Пробуем установку браузера через playwright.__main__")
            saved_argv = sys.argv[:]
            try:
                sys.argv = ["playwright", "install", "chromium"]
                rc = playwright_main()
            finally:
                sys.argv = saved_argv

            if rc in (0, None):
                logger.info("Установка Chromium через playwright.__main__ выполнена успешно")
                return True

            logger.warning("playwright.__main__ завершился с кодом: %s", rc)
            return False
        except Exception as module_error:
            logger.warning("Ошибка установки через playwright.__main__: %s", module_error)
            return False

    def _try_install_with_commands(env):
        """Пробует установить Chromium разными способами, чтобы работать и в frozen exe, и в обычном Python."""
        commands = []
        tls_error_detected = False
        last_error = ""

        def _run_commands(commands_to_run, run_env):
            nonlocal tls_error_detected, last_error
            tls_markers = [
                "UNABLE_TO_VERIFY_LEAF_SIGNATURE",
                "unable to verify the first certificate",
                "self signed certificate",
                "CERT_",
                "SSL",
                "TLS",
            ]

            creationflags = 0
            if hasattr(subprocess, "CREATE_NO_WINDOW"):
                creationflags = subprocess.CREATE_NO_WINDOW

            for cmd in commands_to_run:
                try:
                    logger.info("Пробуем установку браузера командой: %s", " ".join(cmd))
                    result = subprocess.run(
                        cmd,
                        capture_output=True,
                        text=True,
                        timeout=600,
                        env=run_env,
                        shell=False,
                        creationflags=creationflags,
                    )

                    if result.returncode == 0:
                        logger.info("Установка Chromium выполнена успешно: %s", " ".join(cmd))
                        return True

                    combined_output = ((result.stderr or "") + "\n" + (result.stdout or "")).strip()
                    last_error = combined_output or f"Команда завершилась с кодом {result.returncode}"
                    if any(marker.lower() in combined_output.lower() for marker in tls_markers):
                        tls_error_detected = True

                    logger.warning(
                        "Команда завершилась с ошибкой (code=%s): %s",
                        result.returncode,
                        " ".join(cmd),
                    )
                    if combined_output:
                        logger.warning("Вывод команды: %s", combined_output[:1500])
                except FileNotFoundError:
                    logger.warning("Команда недоступна в PATH: %s", " ".join(cmd))
                except Exception as command_error:
                    last_error = str(command_error)
                    logger.warning("Ошибка запуска команды %s: %s", " ".join(cmd), command_error)

            return False

        # Пробуем встроенный driver CLI из пакета playwright (особенно важно для frozen exe).
        try:
            from playwright._impl._driver import compute_driver_executable
            driver_cli = str(compute_driver_executable())
            if driver_cli:
                commands.append(["cmd", "/c", driver_cli, "install", "chromium"])
        except Exception as driver_error:
            logger.warning("Не удалось определить встроенный playwright driver CLI: %s", driver_error)

        # В frozen-режиме sys.executable указывает на GUI exe, его запуск приведет к открытию второго окна.
        if not getattr(sys, 'frozen', False):
            commands.append([sys.executable, "-m", "playwright", "install", "chromium"])

        commands.extend([
            ["py", "-m", "playwright", "install", "chromium"],
            ["python", "-m", "playwright", "install", "chromium"],
            ["playwright", "install", "chromium"],
        ])

        # Первая попытка - обычная установка.
        if _run_commands(commands, env):
            return True

        # В некоторых корпоративных сетях установка падает из-за TLS interception.
        # Делаем вторую попытку с отключенной Node TLS-валидацией.
        if tls_error_detected:
            insecure_env = env.copy()
            insecure_env["NODE_TLS_REJECT_UNAUTHORIZED"] = "0"
            logger.warning(
                "Обнаружена TLS/SSL ошибка при скачивании браузера. "
                "Повторяем установку с NODE_TLS_REJECT_UNAUTHORIZED=0"
            )
            if _run_commands(commands, insecure_env):
                return True

        logger.error("Ошибка установки браузера: %s", last_error or "Не удалось выполнить ни одну команду установки")
        return False
    
    # Проверяем, установлен ли уже путь (должен быть установлен в allure_analyzer_gui.py)
    if 'PLAYWRIGHT_BROWSERS_PATH' not in os.environ:
        # Если не установлен - устанавливаем сами
        browsers_path = Path.home() / "AppData" / "Local" / "ms-playwright"
        browsers_path.mkdir(parents=True, exist_ok=True)
        os.environ['PLAYWRIGHT_BROWSERS_PATH'] = str(browsers_path)
        logger.info(f"[ensure_browser] Установлен PLAYWRIGHT_BROWSERS_PATH: {browsers_path}")
    else:
        logger.info(f"[ensure_browser] PLAYWRIGHT_BROWSERS_PATH уже установлен: {os.environ['PLAYWRIGHT_BROWSERS_PATH']}")
    
    try:
        # Пробуем запустить playwright для проверки браузера
        with sync_playwright() as p:
            try:
                browser = p.chromium.launch(headless=True)
                browser.close()
                logger.info("Браузер Chromium уже установлен")
                return True
            except Exception as e:
                logger.warning(f"Браузер не найден, начинаем установку: {e}")
                
                # Устанавливаем браузер
                logger.info("Установка Chromium браузера (это может занять несколько минут)...")
                
                # Определяем правильный способ запуска playwright
                env = os.environ.copy()

                # 1) Сначала пробуем встроенный install без создания внешних процессов.
                if _try_install_in_process() or _try_install_with_commands(env):
                    logger.info("Браузер Chromium успешно установлен")
                    return True

                return False
                    
    except Exception as e:
        logger.error(f"Не удалось проверить/установить браузер: {e}")
        return False


class AllureScraper:
    """Извлекает данные о failed/broken тестах из Allure HTML отчета"""
    
    def __init__(self, report_url: str, headless: bool = True):
        """
        Args:
            report_url: URL Allure HTML отчета (например, http://server/allure-report/)
            headless: Запускать браузер в headless режиме
        """
        self.report_url = self._normalize_report_url(report_url)
        self.headless = headless
        self.browser: Browser = None
        self.page: Page = None
        # Кэш уже загруженных JSON файлов, чтобы не делать повторные HTTP запросы.
        self._json_cache: Dict[str, Any] = {}

    def _normalize_report_url(self, report_url: str) -> str:
        """Приводит URL отчета к базовому виду (без /index.html, query и fragment)."""
        url = (report_url or '').strip()

        # Убираем query/fragment
        if '#' in url:
            url = url.split('#', 1)[0]
        if '?' in url:
            url = url.split('?', 1)[0]

        normalized = url.rstrip('/')

        lower_url = normalized.lower()
        if lower_url.endswith('/index.html'):
            normalized = normalized[:-11]
        elif lower_url.endswith('/index.htm'):
            normalized = normalized[:-10]

        return normalized.rstrip('/')
        
    def __enter__(self):
        # Проверяем и устанавливаем браузер если нужно
        # PLAYWRIGHT_BROWSERS_PATH уже должен быть установлен в allure_analyzer_gui.py
        if not ensure_browser_installed():
            raise RuntimeError(
                "Не удалось установить браузер Chromium для Playwright. "
                "Проверьте сетевой доступ к CDN или настройки TLS/прокси."
            )
        
        self.playwright = sync_playwright().start()
        self.browser = self.playwright.chromium.launch(headless=self.headless)
        self.page = self.browser.new_page()
        return self
        
    def __exit__(self, exc_type, exc_val, exc_tb):
        if self.browser:
            self.browser.close()
        if hasattr(self, 'playwright'):
            self.playwright.stop()
    
    def get_failed_stories(self, include_history: bool = True) -> List[Dict[str, Any]]:
        """
        Извлекает все stories с failed/broken scenarios
        
        Args:
            include_history: Если True, добавляет историю запусков для каждого scenario
        
        Returns:
            Список словарей с информацией о failed stories
        """
        logger.info(f"Подключаемся к отчету: {self.report_url}")
        self._json_cache.clear()
        
        # Открываем главную страницу отчета
        self.page.goto(f"{self.report_url}/index.html", wait_until="networkidle")
        self.page.wait_for_timeout(2000)  # Даем время на загрузку JS
        
        # Попытка извлечь данные из встроенных JSON
        failed_stories = self._extract_from_data_files()
        
        if not failed_stories:
            # Fallback: парсинг UI
            logger.warning("Не удалось извлечь данные из JSON, парсим UI")
            failed_stories = self._extract_from_ui()
        
        # Загружаем историю, если запрошено
        total_scenarios = sum(len(story.get('scenarios', [])) for story in failed_stories)
        if include_history and total_scenarios > 300:
            logger.info(
                "Пропускаем обогащение историей для большого отчета (%s scenarios), чтобы не замедлять анализ",
                total_scenarios
            )
            include_history = False

        if include_history:
            history_data = self._load_test_history()
            if history_data:
                logger.info("История загружена, обогащаем данные scenarios...")
                self._enrich_with_history(failed_stories, history_data)
        
        logger.info(f"Найдено {len(failed_stories)} stories с ошибками")
        return failed_stories
    
    def _extract_from_data_files(self) -> List[Dict[str, Any]]:
        """Пытается загрузить JSON файлы из папки data/"""
        failed_stories = []
        
        try:
            # Пробуем загрузить test-cases напрямую из списка
            logger.info("Попытка загрузить список тест-кейсов...")
            
            # Пытаемся загрузить widgets.json для получения статистики
            widgets = self._load_json_file('widgets/summary.json')
            if widgets:
                logger.debug(f"Загружен summary.json: {widgets}")
            
            # Загружаем behaviors.json (группировка по features/stories)
            logger.info("Попытка загрузить behaviors.json...")
            behaviors = self._load_json_file('data/behaviors.json')
            
            if behaviors:
                logger.info(f"Найдено behaviors, обрабатываем...")
                failed_stories = self._parse_behaviors(behaviors)
            
            # Альтернативно загружаем suites.json
            if not failed_stories:
                logger.info("Попытка загрузить suites.json...")
                suites = self._load_json_file('data/suites.json')
                if suites:
                    logger.info(f"Найдено suites, обрабатываем...")
                    failed_stories = self._parse_suites(suites)
            
            # Третья попытка - через categories
            if not failed_stories:
                logger.info("Попытка загрузить categories.json...")
                categories = self._load_json_file('data/categories.json')
                if categories:
                    logger.info(f"Найдено categories, обрабатываем...")
                    failed_stories = self._parse_categories(categories)
                    
        except Exception as e:
            logger.error(f"Ошибка при чтении JSON файлов: {e}", exc_info=True)
        
        return failed_stories
    
    def _load_json_file(self, path: str) -> Dict:
        """Загружает JSON файл из отчета"""
        if path in self._json_cache:
            return self._json_cache[path]

        try:
            url = f"{self.report_url}/{path}"
            logger.debug(f"Попытка загрузить: {url}")
            response = self.page.request.get(url)
            if response.ok:
                data = response.json()
                # Не преобразуем data в строку: это очень дорого на больших JSON.
                if isinstance(data, dict):
                    logger.debug("Успешно загружен %s, keys=%s", path, len(data))
                elif isinstance(data, list):
                    logger.debug("Успешно загружен %s, items=%s", path, len(data))
                else:
                    logger.debug("Успешно загружен %s", path)
                self._json_cache[path] = data
                return data
            else:
                logger.debug(f"Не удалось загрузить {path}: HTTP {response.status}")
        except Exception as e:
            logger.debug(f"Не удалось загрузить {path}: {e}")
        return {}
    
    def _parse_behaviors(self, behaviors_data: Dict) -> List[Dict[str, Any]]:
        """Парсит данные из behaviors.json"""
        failed_stories = []
        
        for feature in behaviors_data.get('children', []):
            for story in feature.get('children', []):
                stats = story.get('statistic', {})
                failed = stats.get('failed', 0)
                broken = stats.get('broken', 0)
                
                if failed > 0 or broken > 0:
                    logger.debug(f"Найдена story с ошибками: {story.get('name')}, failed={failed}, broken={broken}")
                    story_uid = story.get('uid', '')
                    story_data = self._get_story_details(story, story_uid)
                    failed_stories.append(story_data)
        
        return failed_stories
    
    def _parse_suites(self, suites_data: Dict) -> List[Dict[str, Any]]:
        """Парсит данные из suites.json и группирует scenarios по stories"""
        
        # Рекурсивно собираем все failed/broken test UIDs с их parent UIDs
        failed_tests = []  # List of tuples: (test_uid, parent_uid)
        
        def collect_failed_tests(node, parent_uid=''):
            """Рекурсивно обходит дерево и собирает failed тесты с parent_uid"""
            if isinstance(node, dict):
                current_uid = node.get('uid', '')
                
                # Если это leaf node (тест) с failed/broken статусом
                if node.get('status') in ['failed', 'broken']:
                    uid = node.get('uid')
                    if uid:
                        failed_tests.append((uid, parent_uid))
                        logger.debug(f"Найден failed test: {node.get('name')} [{node.get('status')}], parent_uid: {parent_uid}")
                
                # Рекурсивно обходим children, передавая текущий uid как parent
                for child in node.get('children', []):
                    collect_failed_tests(child, current_uid)
        
        # Начинаем обход с корня
        collect_failed_tests(suites_data)
        
        logger.info(f"Всего найдено failed/broken scenarios: {len(failed_tests)}")
        
        # Загружаем детали test-cases параллельно (основное ускорение для больших отчетов).
        test_details_map = self._load_test_cases_bulk([test_uid for test_uid, _ in failed_tests])

        # Теперь группируем по story
        stories_dict = {}  # story_name -> story_data
        
        for test_uid, parent_uid in failed_tests:
            test_details = test_details_map.get(test_uid)
            if not test_details:
                logger.warning(f"Не удалось загрузить детали теста {test_uid}")
                continue
            
            # Извлекаем story name из labels
            story_name = None
            labels = test_details.get('labels', [])
            for label in labels:
                if label.get('name') == 'story':
                    story_name = label.get('value')
                    break
            
            # Если story не найдена, используем name как fallback
            if not story_name:
                story_name = test_details.get('name', 'Unknown Story')
                logger.debug(f"Story label не найден для {test_uid}, использую name")
            
            # Извлекаем scenario данные с parent_uid
            scenario_data = self._extract_scenario_from_test(test_details, parent_uid)
            
            # Добавляем к существующей story или создаем новую
            if story_name in stories_dict:
                stories_dict[story_name]['scenarios'].append(scenario_data)
                if scenario_data['status'] == 'failed':
                    stories_dict[story_name]['total_failed'] += 1
                else:
                    stories_dict[story_name]['total_broken'] += 1
            else:
                stories_dict[story_name] = {
                    'story_name': story_name,
                    'uid': test_uid,
                    'scenarios': [scenario_data],
                    'total_failed': 1 if scenario_data['status'] == 'failed' else 0,
                    'total_broken': 1 if scenario_data['status'] == 'broken' else 0
                }
        
        failed_stories = list(stories_dict.values())
        logger.info(f"Scenarios сгруппированы в {len(failed_stories)} stories")
        
        return failed_stories
    
    def _parse_categories(self, categories_data: Any) -> List[Dict[str, Any]]:
        """Парсит данные из categories.json - группировка по категориям ошибок."""
        failed_stories: List[Dict[str, Any]] = []
        test_cases_seen = set()

        # Поддерживаем разные форматы categories.json:
        # 1) список категорий [{...}, {...}]
        # 2) объект с ключами categories/children/items
        # 3) словарь ключ->категория
        categories_list: List[Any] = []
        if isinstance(categories_data, list):
            categories_list = categories_data
        elif isinstance(categories_data, dict):
            for key in ('categories', 'children', 'items'):
                value = categories_data.get(key)
                if isinstance(value, list):
                    categories_list = value
                    break

            if not categories_list:
                # fallback: берем значения словаря, если они похожи на категории
                categories_list = list(categories_data.values())
        else:
            logger.warning("Неподдерживаемый формат categories.json: %s", type(categories_data).__name__)
            return failed_stories

        stories_dict: Dict[str, Dict[str, Any]] = {}

        for category in categories_list:
            if not isinstance(category, dict):
                continue

            category_name = category.get('name', '')
            logger.debug("Обработка категории: %s", category_name)

            test_results = category.get('testResults')
            if not isinstance(test_results, list):
                continue

            for test_result in test_results:
                if not isinstance(test_result, dict):
                    continue

                test_uid = test_result.get('uid', '')
                if not test_uid or test_uid in test_cases_seen:
                    continue

                test_cases_seen.add(test_uid)

                test_details = self._load_json_file(f'data/test-cases/{test_uid}.json')
                if not test_details:
                    continue

                full_name = test_details.get('fullName', '')
                story_name = full_name.split(':')[0].strip() if ':' in full_name else full_name
                if not story_name:
                    story_name = test_details.get('name', 'Unknown Story')

                scenario_data = self._extract_scenario_from_test(test_details)

                if story_name not in stories_dict:
                    stories_dict[story_name] = {
                        'story_name': story_name,
                        'uid': test_uid,
                        'scenarios': [],
                        'total_failed': 0,
                        'total_broken': 0,
                    }

                stories_dict[story_name]['scenarios'].append(scenario_data)
                if scenario_data['status'] == 'failed':
                    stories_dict[story_name]['total_failed'] += 1
                elif scenario_data['status'] == 'broken':
                    stories_dict[story_name]['total_broken'] += 1

        failed_stories = list(stories_dict.values())
        logger.info("Категории обработаны, найдено stories: %s", len(failed_stories))
        return failed_stories
    
    def _extract_scenario_from_test(self, test_details: Dict, parent_uid: str = '') -> Dict:
        """Извлекает данные scenario из test-case JSON"""
        status = test_details.get('status', 'unknown')
        
        # Используем statusMessage и statusTrace вместо statusDetails
        error_message = test_details.get('statusMessage', '')
        error_trace = test_details.get('statusTrace', '')
        
        scenario_data = {
            'name': test_details.get('name', ''),
            'status': status,
            'uid': test_details.get('uid', ''),
            'parent_uid': parent_uid,
            'duration': test_details.get('time', {}).get('duration', 0),
            'error_message': error_message,
            'error_trace': error_trace,
            'failed_step': '',
            'labels': test_details.get('labels', [])
        }
        
        # Находим failed step в testStage.steps
        test_stage = test_details.get('testStage', {})
        steps = test_stage.get('steps', [])
        
        for step in steps:
            if step.get('status') in ['failed', 'broken']:
                scenario_data['failed_step'] = step.get('name', '')
                # Если error_message пустой, пробуем взять из шага
                if not scenario_data['error_message']:
                    scenario_data['error_message'] = step.get('statusMessage', '')
                    scenario_data['error_trace'] = step.get('statusTrace', '')
                break
        
        return scenario_data
    
    def _get_story_details(self, story_item: Dict, story_uid: str = '') -> Dict[str, Any]:
        """Извлекает детальную информацию о story"""
        story_name = story_item.get('name', 'Unknown')
        uid = story_uid or story_item.get('uid', '')

        failed_children = [
            test for test in story_item.get('children', [])
            if test.get('status', '') in ['failed', 'broken']
        ]
        test_uids = [test.get('uid', '') for test in failed_children if test.get('uid', '')]
        test_details_map = self._load_test_cases_bulk(test_uids)

        # Загружаем детали каждого теста
        scenarios = []
        for test in failed_children:
            test_uid = test.get('uid', '')
            status = test.get('status', '')
            
            if status in ['failed', 'broken']:
                test_details = test_details_map.get(test_uid)
                
                scenario_data = {
                    'name': test.get('name', ''),
                    'status': status,
                    'uid': test_uid,
                    'parent_uid': story_uid,
                    'duration': test.get('time', {}).get('duration', 0),
                    'error_message': '',
                    'error_trace': '',
                    'failed_step': '',
                    'labels': test_details.get('labels', []) if test_details else []
                }
                
                # Извлекаем информацию об ошибке
                if test_details:
                    status_details = test_details.get('statusDetails', {})
                    scenario_data['error_message'] = status_details.get('message', '')
                    scenario_data['error_trace'] = status_details.get('trace', '')
                    
                    # Находим failed step
                    for step in test_details.get('steps', []):
                        if step.get('status') in ['failed', 'broken']:
                            scenario_data['failed_step'] = step.get('name', '')
                            if not scenario_data['error_message']:
                                step_details = step.get('statusDetails', {})
                                scenario_data['error_message'] = step_details.get('message', '')
                                scenario_data['error_trace'] = step_details.get('trace', '')
                            break
                
                scenarios.append(scenario_data)
        
        return {
            'story_name': story_name,
            'uid': uid,
            'scenarios': scenarios,
            'total_failed': len([s for s in scenarios if s['status'] == 'failed']),
            'total_broken': len([s for s in scenarios if s['status'] == 'broken'])
        }

    def _load_test_cases_bulk(self, uids: List[str]) -> Dict[str, Dict[str, Any]]:
        """Быстро загружает test-cases параллельно с заполнением кэша."""
        result: Dict[str, Dict[str, Any]] = {}
        unique_uids = [uid for uid in dict.fromkeys(uids) if uid]

        if not unique_uids:
            return result

        to_fetch: List[str] = []
        for uid in unique_uids:
            path = f'data/test-cases/{uid}.json'
            cached = self._json_cache.get(path)
            if cached:
                result[uid] = cached
            else:
                to_fetch.append(uid)

        if not to_fetch:
            return result

        if len(to_fetch) <= 12:
            for uid in to_fetch:
                path = f'data/test-cases/{uid}.json'
                data = self._load_json_file(path)
                if data:
                    result[uid] = data
            return result

        max_workers = min(24, max(6, len(to_fetch) // 15))
        logger.info("Параллельная загрузка test-cases: %s шт, workers=%s", len(to_fetch), max_workers)

        def fetch_uid(uid: str) -> Tuple[str, Dict[str, Any]]:
            path = f'data/test-cases/{uid}.json'
            url = f"{self.report_url}/{path}"
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "AllureAnalyzer/1.0"})
                with urllib.request.urlopen(req, timeout=25) as resp:
                    if resp.status != 200:
                        return uid, {}
                    payload = resp.read()
                    data = json.loads(payload.decode('utf-8'))
                    return uid, data
            except Exception:
                # Fallback к Playwright request для совместимости с окружениями/авторизацией
                try:
                    data = self._load_json_file(path)
                    return uid, data
                except Exception:
                    return uid, {}

        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = [executor.submit(fetch_uid, uid) for uid in to_fetch]
            for future in as_completed(futures):
                uid, data = future.result()
                if data:
                    path = f'data/test-cases/{uid}.json'
                    self._json_cache[path] = data
                    result[uid] = data

        return result
    
    def _extract_from_ui(self) -> List[Dict[str, Any]]:
        """Fallback: извлекает данные путем парсинга UI"""
        logger.info("Парсинг UI (может занять время)...")
        
        failed_stories = []
        
        try:
            # Ждем загрузки страницы
            self.page.wait_for_load_state("networkidle")
            self.page.wait_for_timeout(2000)
            
            # Пробуем найти элементы с failed/broken статусом
            # Allure использует разные селекторы в зависимости от версии
            selectors_to_try = [
                '.status-failed',
                '.status-broken',
                '[class*="failed"]',
                '[class*="broken"]',
                'div[data-status="failed"]',
                'div[data-status="broken"]'
            ]
            
            has_failures = False
            for selector in selectors_to_try:
                elements = self.page.query_selector_all(selector)
                if elements:
                    logger.info(f"Найдено {len(elements)} элементов с селектором {selector}")
                    has_failures = True
                    break
            
            if not has_failures:
                logger.warning("Не найдено элементов с failed/broken статусом через стандартные селекторы")
                # Попробуем получить данные через JavaScript
                return self._extract_via_javascript()
            
            # Переходим на вкладку Suites (более надежно чем Behaviors)
            logger.info("Переход на вкладку Suites...")
            try:
                # Пробуем разные варианты навигации
                if self.page.query_selector('a[href="#suites"]'):
                    self.page.click('a[href="#suites"]')
                elif self.page.query_selector('text=Suites'):
                    self.page.click('text=Suites')
                else:
                    logger.warning("Не найдена вкладка Suites, работаем с текущей страницей")
                
                self.page.wait_for_timeout(2000)
            except Exception as e:
                logger.warning(f"Не удалось переключиться на Suites: {e}")
            
            # Извлекаем failed stories из DOM
            failed_stories = self._parse_ui_stories()
            
        except Exception as e:
            logger.error(f"Ошибка при парсинге UI: {e}", exc_info=True)
        
        return failed_stories
    
    def _extract_via_javascript(self) -> List[Dict[str, Any]]:
        """Извлечение данных через JavaScript из window объектов Allure"""
        logger.info("Попытка извлечь данные через JavaScript...")
        
        try:
            # Allure хранит данные в window объектах
            js_code = """
            () => {
                // Проверяем наличие данных в window
                if (window.allure && window.allure.data) {
                    return window.allure.data;
                }
                
                // Альтернативный способ - через localStorage
                const storageKeys = Object.keys(localStorage);
                const allureData = {};
                storageKeys.forEach(key => {
                    if (key.includes('allure')) {
                        try {
                            allureData[key] = JSON.parse(localStorage.getItem(key));
                        } catch (e) {}
                    }
                });
                
                return Object.keys(allureData).length > 0 ? allureData : null;
            }
            """
            
            data = self.page.evaluate(js_code)
            if data:
                logger.info(f"Получены данные через JavaScript: {len(str(data))} символов")
                # Обрабатываем полученные данные
                return self._parse_js_data(data)
            
        except Exception as e:
            logger.error(f"Ошибка при извлечении через JavaScript: {e}")
        
        return []
    
    def _parse_js_data(self, data: Dict) -> List[Dict[str, Any]]:
        """Парсит данные полученные через JavaScript"""
        # Это placeholder - нужна конкретная структура данных
        logger.debug(f"Обработка JS данных: {list(data.keys()) if isinstance(data, dict) else type(data)}")
        return []
    
    def _parse_ui_stories(self) -> List[Dict[str, Any]]:
        """Парсит stories из UI элементов"""
        failed_stories = []
        
        # Ищем все tree items или list items
        story_selectors = [
            '[data-testid="tree-item"]',
            '.tree-item',
            '.suite',
            '.test-case'
        ]
        
        for selector in story_selectors:
            elements = self.page.query_selector_all(selector)
            if elements:
                logger.info(f"Найдено {len(elements)} элементов с селектором {selector}")
                # Обрабатываем найденные элементы
                for element in elements[:50]:  # Ограничиваем для производительности
                    try:
                        # Проверяем есть ли failed/broken индикатор
                        has_failure = (
                            element.query_selector('.status-failed') or
                            element.query_selector('.status-broken') or
                            'failed' in element.get_attribute('class') or ''
                        )
                        
                        if has_failure:
                            story_name = element.inner_text().split('\n')[0]
                            logger.debug(f"Найдена failed story: {story_name}")
                            
                            # Простое извлечение - без глубокого анализа
                            failed_stories.append({
                                'story_name': story_name,
                                'uid': '',
                                'scenarios': [{
                                    'name': story_name,
                                    'status': 'failed',
                                    'uid': '',
                                    'duration': 0,
                                    'error_message': 'Error details not available from UI parsing',
                                    'error_trace': '',
                                    'failed_step': '',
                                    'labels': []
                                }],
                                'total_failed': 1,
                                'total_broken': 0
                            })
                    except Exception as e:
                        logger.debug(f"Ошибка при обработке элемента: {e}")
                        continue
                
                if failed_stories:
                    break
        
        return failed_stories
    
    def _extract_scenarios_from_ui(self, parent_element) -> List[Dict]:
        """Извлекает информацию о scenarios из UI"""
        scenarios = []
        
        scenario_elements = parent_element.query_selector_all('.tree-item__title')
        
        for scenario_elem in scenario_elements:
            scenario_name = scenario_elem.inner_text()
            
            # Определяем статус по иконке
            status = 'unknown'
            if scenario_elem.query_selector('.status-failed'):
                status = 'failed'
            elif scenario_elem.query_selector('.status-broken'):
                status = 'broken'
            
            if status in ['failed', 'broken']:
                # Кликаем для открытия деталей
                scenario_elem.click()
                self.page.wait_for_timeout(1000)
                
                # Извлекаем error message
                error_message = self._extract_error_from_details()
                
                scenarios.append({
                    'name': scenario_name,
                    'status': status,
                    'uid': '',
                    'duration': 0,
                    'error_message': error_message,
                    'error_trace': '',
                    'failed_step': '',
                    'labels': []
                })
                
                # Закрываем детали
                self.page.press('body', 'Escape')
        
        return scenarios
    
    def _extract_error_from_details(self) -> str:
        """Извлекает текст ошибки из открытой детальной панели"""
        try:
            error_elem = self.page.query_selector('.test-result__section--failure')
            if error_elem:
                return error_elem.inner_text()
        except Exception as e:
            logger.debug(f"Не удалось извлечь детали ошибки: {e}")
        return ''

    def _enrich_with_history(self, failed_stories: List[Dict[str, Any]], history_data: Dict[str, Any]):
        """
        Обогащает scenarios данными истории
        
        Args:
            failed_stories: Список stories с scenarios
            history_data: Данные истории из history/history.json
        """
        enriched_count = 0
        history_index = self._build_history_index(history_data)
        
        for story in failed_stories:
            for scenario in story.get('scenarios', []):
                # Пытаемся найти историю для этого scenario
                # Ключ в history.json: [batch: edge][stories-chain: path][scenario: name]
                
                history_entry = self._find_history_for_scenario(
                    scenario, 
                    story.get('story_name', ''),
                    history_data,
                    history_index
                )
                
                if history_entry:
                    enriched_count += 1
                    
                    # Добавляем данные истории
                    statistic = history_entry.get('statistic', {})
                    items = history_entry.get('items', [])
                    
                    scenario['history'] = {
                        'total_runs': statistic.get('total', 0),
                        'failed_runs': statistic.get('failed', 0),
                        'broken_runs': statistic.get('broken', 0),
                        'passed_runs': statistic.get('passed', 0),
                        'recent_statuses': [item.get('status') for item in items[:10]],  # Последние 10 запусков
                        'is_flaky': self._is_flaky(statistic),
                        'failure_rate': self._calculate_failure_rate(statistic)
                    }
                    
                    logger.debug(f"История для {scenario['name']}: {scenario['history']}")
        
        logger.info(f"Обогащено историей: {enriched_count} из {sum(len(s.get('scenarios', [])) for s in failed_stories)} scenarios")

    def _build_history_index(self, history_data: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
        """Строит индексы истории для быстрого поиска без полного перебора на каждый scenario."""
        by_history_id: Dict[str, Dict[str, Any]] = {}
        by_story_and_scenario: Dict[str, Dict[str, Any]] = {}
        by_scenario: Dict[str, Dict[str, Any]] = {}

        for history_key, history_entry in history_data.items():
            story_key, scenario_key = self._parse_history_key(history_key)

            if story_key and scenario_key:
                composite_key = f"{story_key}|||{scenario_key}"
                by_story_and_scenario[composite_key] = history_entry
            if scenario_key and scenario_key not in by_scenario:
                by_scenario[scenario_key] = history_entry

            # На случай, если historyId совпадает с ключом
            by_history_id[history_key] = history_entry

        return {
            'by_history_id': by_history_id,
            'by_story_and_scenario': by_story_and_scenario,
            'by_scenario': by_scenario,
        }

    def _parse_history_key(self, history_key: str) -> Tuple[str, str]:
        """Извлекает story и scenario из ключа формата [stories-chain: ...][scenario: ...]."""
        story_match = re.search(r'\[stories-chain:\s*(.*?)\]', history_key)
        scenario_match = re.search(r'\[scenario:\s*(.*?)\]', history_key)

        story_key = story_match.group(1).strip() if story_match else ''
        scenario_key = scenario_match.group(1).strip() if scenario_match else ''

        if story_key.startswith('file:'):
            story_key = story_key[5:]
        if story_key.endswith('.story'):
            story_key = story_key[:-6]

        return story_key, scenario_key
    
    def _find_history_for_scenario(
        self,
        scenario: Dict,
        story_name: str,
        history_data: Dict,
        history_index: Optional[Dict[str, Dict[str, Any]]] = None
    ) -> Dict:
        """
        Находит запись истории для конкретного scenario
        
        Args:
            scenario: Данные scenario
            story_name: Название story
            history_data: Полные данные истории
            
        Returns:
            Запись истории или пустой словарь
        """
        scenario_name = scenario.get('name', '')
        
        # Пробуем разные варианты ключей
        possible_keys = []
        
        # 1. Полный ключ из labels
        labels = scenario.get('labels', [])
        for label in labels:
            if label.get('name') == 'historyId':
                full_key = label.get('value')
                if full_key:
                    possible_keys.append(full_key)
        
        # 2. Строим ключ из story_name и scenario_name
        # Формат: [batch: edge][stories-chain: file:/path/to.story][scenario: name]
        if story_name:
            # Извлекаем имя файла story из полного пути
            story_file = story_name.split('/')[-1] if '/' in story_name else story_name
            story_file = story_file.replace('.story', '')
            
            # Пробуем разные варианты
            possible_keys.extend([
                f"[batch: edge][stories-chain: {story_file}][scenario: {scenario_name}]",
                f"[batch: edge][stories-chain: file:{story_file}][scenario: {scenario_name}]",
            ])
        
        # Ищем в истории (быстрый путь через индексы)
        if history_index:
            by_history_id = history_index.get('by_history_id', {})
            by_story_and_scenario = history_index.get('by_story_and_scenario', {})
            by_scenario = history_index.get('by_scenario', {})

            for key in possible_keys:
                if key in by_history_id:
                    return by_history_id[key]

            normalized_story = story_name.split('/')[-1].replace('.story', '') if story_name else ''
            composite_key = f"{normalized_story}|||{scenario_name}"
            if composite_key in by_story_and_scenario:
                return by_story_and_scenario[composite_key]

            if scenario_name in by_scenario:
                return by_scenario[scenario_name]

            return {}

        # Ищем в истории (медленный путь, fallback)
        for key in possible_keys:
            # Полное совпадение
            if key in history_data:
                logger.debug(f"Найдена история по ключу: {key}")
                return history_data[key]
            
            # Частичное совпадение (содержит scenario_name и story_file)
            if scenario_name:
                for hist_key, hist_value in history_data.items():
                    if scenario_name in hist_key and (not story_name or story_name.split('/')[-1].replace('.story', '') in hist_key):
                        logger.debug(f"Найдена история по частичному совпадению: {hist_key}")
                        return hist_value
        
        return {}
    
    def _is_flaky(self, statistic: Dict) -> bool:
        """
        Определяет является ли тест flaky (нестабильным)
        
        Тест считается flaky если:
        - Упал менее 30% от всех запусков
        - Есть как passed, так и failed запуски
        """
        total = statistic.get('total', 0)
        failed = statistic.get('failed', 0)
        broken = statistic.get('broken', 0)
        passed = statistic.get('passed', 0)
        
        if total == 0:
            return False
        
        failure_rate = (failed + broken) / total
        has_both = passed > 0 and (failed > 0 or broken > 0)
        
        return has_both and failure_rate < 0.3
    
    def _calculate_failure_rate(self, statistic: Dict) -> float:
        """Вычисляет процент падений"""
        total = statistic.get('total', 0)
        if total == 0:
            return 0.0
        
        failed = statistic.get('failed', 0)
        broken = statistic.get('broken', 0)
        
        return round((failed + broken) / total * 100, 1)
