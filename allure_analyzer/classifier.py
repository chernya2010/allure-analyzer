"""
Модуль классификации ошибок
Определяет, является ли ошибка дефектом приложения или проблемой теста
"""

import re
import yaml
from typing import Dict, List, Tuple
from pathlib import Path
import logging

logger = logging.getLogger(__name__)


class ErrorClassifier:
    """Классифицирует ошибки на дефекты приложения и проблемы тестов"""
    
    # Категории классификации
    CATEGORY_DEFINITE_DEFECT = "definite_defect"        # 100% дефект
    CATEGORY_POSSIBLE_DEFECT = "possible_defect"        # Возможно дефект
    CATEGORY_DEFINITE_TEST_ISSUE = "definite_test_issue"  # 100% ошибка теста
    CATEGORY_UNKNOWN = "unknown"
    
    def __init__(self, config_path: str = None):
        """
        Args:
            config_path: Путь к файлу конфигурации с правилами классификации
        """
        self.config = self._load_config(config_path)
        self.definite_defect_patterns = self._compile_patterns('definite_defects')
        self.possible_defect_patterns = self._compile_patterns('possible_defects')
        self.definite_test_issue_patterns = self._compile_patterns('definite_test_issues')
        
    def _load_config(self, config_path: str = None) -> Dict:
        """Загружает конфигурацию с правилами классификации"""
        if config_path and Path(config_path).exists():
            logger.info(f"Loading config from: {config_path}")
            with open(config_path, 'r', encoding='utf-8') as f:
                config = yaml.safe_load(f)
                logger.info(f"Config loaded successfully. Found {len(config.get('classification_rules', {}).get('definite_defects', []))} definite_defect patterns")
                return config
        
        logger.warning("Using default config patterns")
        # Конфигурация по умолчанию
        return {
            'classification_rules': {
                'definite_defects': [
                    {
                        'pattern': r'dropdown.*not.*display|dropdown.*not.*visible',
                        'category': 'Dropdown Not Displayed',
                        'priority': 'high',
                        'recommendation': 'ДЕФЕКТ: Dropdown должен отображаться. Создать багрепорт.'
                    },
                    {
                        'pattern': r'expected.*but\s+(was|found|got)',
                        'category': 'Assertion Error',
                        'priority': 'high',
                        'recommendation': 'Проверить: если ожидаемое значение корректно - это дефект.'
                    },
                ],
                'possible_defects': [
                    {
                        'pattern': r'timeout.*waiting|element.*does not appear|Timed out waiting',
                        'category': 'Timeout - Requires Investigation',
                        'priority': 'medium',
                        'recommendation': 'Проверить: реально ли элемент появляется? Достаточно ли времени?'
                    },
                ],
                'definite_test_issues': [
                    {
                        'pattern': r'NoSuchElementException|Unable to locate element',
                        'category': 'Invalid Locator',
                        'priority': 'high',
                        'recommendation': 'ОШИБКА ТЕСТА: Некорректный локатор. Обновить локатор.'
                    },
                    {
                        'pattern': r'Variable.*not found|VariableNotFoundException',
                        'category': 'Test Data Issue',
                        'priority': 'high',
                        'recommendation': 'ОШИБКА ТЕСТА: Переменная не инициализирована.'
                    },
                ]
            }
        }
    
    def _compile_patterns(self, category_key: str) -> List[Dict]:
        """Компилирует regex паттерны из конфигурации"""
        patterns = []
        rules = self.config.get('classification_rules', {}).get(category_key, [])
        
        for rule in rules:
            patterns.append({
                # Используем только IGNORECASE: текст ниже предварительно нормализуется в одну строку,
                # это заметно снижает риск дорогого backtracking на больших stack trace.
                'regex': re.compile(rule['pattern'], re.IGNORECASE),
                'category': rule['category'],
                'priority': rule.get('priority', 'medium'),
                'recommendation': rule.get('recommendation', '')
            })
        
        return patterns

    def _build_search_text(self, error_message: str, error_trace: str, failed_step: str) -> str:
        """
        Формирует компактный текст для regex-поиска.

        Ограничиваем размер входных данных, чтобы исключить зависания на очень длинных trace.
        """
        message_part = (error_message or '')[:3000]
        step_part = (failed_step or '')[:1000]
        trace = error_trace or ''

        # Быстрый режим: основной сигнал берется из statusMessage и failed_step.
        # Трассу подключаем только коротким префиксом, если сообщение слишком короткое.
        if len(message_part) < 200:
            trace_part = trace[:1200]
        else:
            trace_part = ''

        combined_text = f"{message_part}\n{step_part}\n{trace_part}"
        # Нормализуем whitespace в одну строку для ускорения regex и стабильности matching.
        return re.sub(r'\s+', ' ', combined_text).strip()
    
    def classify_error(self, error_message: str, error_trace: str = '', 
                       failed_step: str = '', scenario_name: str = '') -> Tuple[str, str, str, str]:
        """
        Классифицирует ошибку
        
        Args:
            error_message: Сообщение об ошибке
            error_trace: Stack trace
            failed_step: Название упавшего шага
            scenario_name: Имя сценария (для логирования)
            
        Returns:
            Tuple[category, subcategory, priority, recommendation]
            category: definite_defect | possible_defect | definite_test_issue | unknown
            subcategory: Конкретная категория ошибки
            priority: critical | high | medium | low
            recommendation: Краткая рекомендация
        """
        combined_text = self._build_search_text(error_message, error_trace, failed_step)
        
        # Детальное логирование для отладки
        if scenario_name:
            logger.debug(f"\n{'='*80}")
            logger.debug(f"Классификация: {scenario_name}")
            logger.debug(f"Failed step: {failed_step}")
            logger.debug(f"Error message ({len(error_message)} chars): {error_message[:500]}")
            logger.debug(f"Combined text length: {len(combined_text)} chars")
            logger.debug(f"Contains 'Expected condition failed': {'Expected condition failed' in combined_text}")
            logger.debug(f"Contains 'autocomplete': {'autocomplete' in combined_text}")
        
        # Приоритет проверки: 100% дефект → 100% ошибка теста → возможно дефект → неизвестно
        
        # 1. Сначала проверяем на 100% дефекты
        for pattern in self.definite_defect_patterns:
            if pattern['regex'].search(combined_text):
                logger.debug(f"✓ Matched definite defect pattern: {pattern['category']}")
                return (
                    self.CATEGORY_DEFINITE_DEFECT,
                    pattern['category'],
                    pattern['priority'],
                    pattern.get('recommendation', '')
                )
        
        # 2. Затем проверяем на 100% ошибки теста
        for pattern in self.definite_test_issue_patterns:
            if pattern['regex'].search(combined_text):
                logger.debug(f"✓ Matched definite test issue pattern: {pattern['category']}")
                return (
                    self.CATEGORY_DEFINITE_TEST_ISSUE,
                    pattern['category'],
                    pattern['priority'],
                    pattern.get('recommendation', '')
                )
        
        # 3. Проверяем на возможные дефекты
        for pattern in self.possible_defect_patterns:
            if pattern['regex'].search(combined_text):
                logger.debug(f"✓ Matched possible defect pattern: {pattern['category']}")
                return (
                    self.CATEGORY_POSSIBLE_DEFECT,
                    pattern['category'],
                    pattern['priority'],
                    pattern.get('recommendation', '')
                )
        
        # 4. Не удалось классифицировать - отправляем в "Возможно дефекты"
        logger.debug("✗ No pattern matched - classifying as possible_defect")
        return (
            self.CATEGORY_POSSIBLE_DEFECT, 
            'Requires Manual Review', 
            'medium',
            'Требуется ручной анализ для определения причины ошибки.'
        )
    
    def classify_scenario(self, scenario_data: Dict) -> Dict:
        """
        Классифицирует scenario целиком с учетом истории
        
        Args:
            scenario_data: Словарь с данными scenario (может включать 'history')
            
        Returns:
            Обогащенный словарь с информацией о классификации
        """
        category, subcategory, priority, recommendation = self.classify_error(
            scenario_data.get('error_message', ''),
            scenario_data.get('error_trace', ''),
            scenario_data.get('failed_step', ''),
            scenario_data.get('name', 'Unknown Scenario')
        )
        
        # Используем историю для уточнения классификации
        history = scenario_data.get('history', {})
        if history:
            category, subcategory, priority, recommendation = self._refine_with_history(
                category, subcategory, priority, recommendation, history
            )
        
        return {
            **scenario_data,
            'classification': category,
            'subcategory': subcategory,
            'priority': priority,
            'recommendation': recommendation,
            'is_definite_defect': category == self.CATEGORY_DEFINITE_DEFECT,
            'is_possible_defect': category == self.CATEGORY_POSSIBLE_DEFECT,
            'is_definite_test_issue': category == self.CATEGORY_DEFINITE_TEST_ISSUE
        }
    
    def _refine_with_history(self, category: str, subcategory: str, priority: str, 
                            recommendation: str, history: Dict) -> Tuple[str, str, str, str]:
        """
        Уточняет классификацию на основе истории запусков
        
        Args:
            category: Первоначальная категория
            subcategory: Подкатегория
            priority: Приоритет
            recommendation: Рекомендация
            history: Данные истории запусков
            
        Returns:
            Tuple[category, subcategory, priority, recommendation]
        """
        failure_rate = history.get('failure_rate', 0)
        is_flaky = history.get('is_flaky', False)
        total_runs = history.get('total_runs', 0)
        failed_runs = history.get('failed_runs', 0)
        recent_statuses = history.get('recent_statuses', [])
        
        # Если тест flaky (падает редко) - скорее всего проблема окружения или race condition
        if is_flaky:
            if category == self.CATEGORY_POSSIBLE_DEFECT:
                # Понижаем до "возможно дефект" с пометкой о нестабильности
                recommendation = f"⚠️ FLAKY TEST (падает {failure_rate}%): {recommendation} Проверить условия гонки и зависимости от окружения."
                subcategory = f"{subcategory} (Flaky)"
            elif category == self.CATEGORY_DEFINITE_DEFECT:
                # Даже для "100% дефекта" добавляем пометку
                recommendation = f"⚠️ FLAKY TEST (падает {failure_rate}%): {recommendation} Но возможно это нестабильность окружения."
        
        # Если тест упал впервые (раньше проходил 100%)
        elif failure_rate < 20 and total_runs > 5 and recent_statuses:
            # Проверяем последние запуски
            recent_fails = sum(1 for s in recent_statuses[:3] if s in ['failed', 'broken'])
            if recent_fails >= 2:
                # Регрессия: раньше проходил, последние N падает
                priority = 'critical'
                if category == self.CATEGORY_POSSIBLE_DEFECT:
                    category = self.CATEGORY_DEFINITE_DEFECT
                    subcategory = f"{subcategory} (Recent Regression)"
                    recommendation = f"🔥 РЕГРЕССИЯ: Тест раньше проходил стабильно. {recommendation}"
        
        # Если тест падает стабильно (>70%)
        elif failure_rate > 70:
            if category == self.CATEGORY_POSSIBLE_DEFECT:
                # Повышаем уверенность: если падает стабильно - скорее всего дефект
                category = self.CATEGORY_DEFINITE_DEFECT
                subcategory = f"{subcategory} (Stable Failure)"
                recommendation = f"💯 СТАБИЛЬНОЕ ПАДЕНИЕ ({failure_rate}%): Скорее всего дефект. {recommendation}"
        
        # Если тест упал последние 3+ раза подряд после периода стабильности
        elif len(recent_statuses) >= 3:
            recent_3 = recent_statuses[:3]
            if all(s in ['failed', 'broken'] for s in recent_3):
                # Подряд несколько падений - повышаем приоритет
                if priority == 'medium':
                    priority = 'high'
                recommendation = f"⚡ Упал последние {len([s for s in recent_3 if s in ['failed', 'broken']])} запуска подряд: {recommendation}"
        
        logger.debug(f"Refined classification with history: {category} (failure_rate={failure_rate}%, flaky={is_flaky})")
        
        return category, subcategory, priority, recommendation
    
    def get_statistics(self, classified_scenarios: List[Dict]) -> Dict:
        """
        Подсчитывает статистику по классифицированным scenarios
        
        Returns:
            Словарь со статистикой
        """
        stats = {
            'total': len(classified_scenarios),
            'definite_defects': 0,
            'possible_defects': 0,
            'definite_test_issues': 0,
            'by_subcategory': {},
            'by_priority': {'critical': 0, 'high': 0, 'medium': 0, 'low': 0}
        }
        
        for scenario in classified_scenarios:
            classification = scenario.get('classification', self.CATEGORY_UNKNOWN)
            subcategory = scenario.get('subcategory', 'Unknown')
            priority = scenario.get('priority', 'medium')
            
            # По основной категории
            if classification == self.CATEGORY_DEFINITE_DEFECT:
                stats['definite_defects'] += 1
            elif classification == self.CATEGORY_POSSIBLE_DEFECT:
                stats['possible_defects'] += 1
            elif classification == self.CATEGORY_DEFINITE_TEST_ISSUE:
                stats['definite_test_issues'] += 1
            
            # По подкатегориям
            if subcategory not in stats['by_subcategory']:
                stats['by_subcategory'][subcategory] = {
                    'count': 0,
                    'classification': classification
                }
            stats['by_subcategory'][subcategory]['count'] += 1
            
            # По приоритету
            if priority in stats['by_priority']:
                stats['by_priority'][priority] += 1
        
        return stats
