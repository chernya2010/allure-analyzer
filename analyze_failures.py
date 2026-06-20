#!/usr/bin/env python3
"""
Главный скрипт для анализа failed тестов из Allure HTML отчета
Использование:
    python analyze_failures.py --url http://server/allure-report/ --output output/test-analysis-report.html
"""

import argparse
import logging
import sys
from pathlib import Path

# Добавляем путь к модулям
sys.path.insert(0, str(Path(__file__).parent))

from allure_analyzer.scraper import AllureScraper
from allure_analyzer.classifier import ErrorClassifier
from allure_analyzer.report_generator import ReportGenerator


def setup_logging(verbose: bool = False):
    """Настройка логирования"""
    level = logging.DEBUG if verbose else logging.INFO
    
    # Путь к лог-файлу
    log_file = Path(__file__).parent / 'analysis.log'
    
    # Очищаем существующие handlers
    root_logger = logging.getLogger()
    root_logger.handlers.clear()
    root_logger.setLevel(level)
    
    # Формат логов
    formatter = logging.Formatter(
        '%(asctime)s [%(levelname)s] %(name)s: %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    
    # Console handler (с обработкой ошибок кодировки для Windows)
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(level)
    console_handler.setFormatter(formatter)
    # Устанавливаем обработку ошибок кодировки для Windows консоли
    if hasattr(console_handler.stream, 'reconfigure'):
        try:
            console_handler.stream.reconfigure(encoding='utf-8', errors='replace')
        except Exception:
            pass
    root_logger.addHandler(console_handler)
    
    # File handler (перезаписывается при каждом запуске)
    file_handler = logging.FileHandler(log_file, mode='w', encoding='utf-8')
    file_handler.setLevel(level)
    file_handler.setFormatter(formatter)
    root_logger.addHandler(file_handler)


def main():
    parser = argparse.ArgumentParser(
        description='Анализ failed тестов из Allure HTML отчета'
    )
    parser.add_argument(
        '--url',
        required=True,
        help='URL Allure HTML отчета (например, http://server/allure-report/)'
    )
    parser.add_argument(
        '--output',
        default='output/test-analysis-report.html',
        help='Путь для сохранения итогового отчета (по умолчанию: output/test-analysis-report.html)'
    )
    parser.add_argument(
        '--json',
        help='Дополнительно сохранить результаты в JSON формате'
    )
    parser.add_argument(
        '--config',
        default=None,
        help='Путь к файлу конфигурации с правилами классификации'
    )
    parser.add_argument(
        '--headless',
        action='store_true',
        default=True,
        help='Запускать браузер в headless режиме (по умолчанию: True)'
    )
    parser.add_argument(
        '--no-headless',
        action='store_true',
        help='Запускать браузер с UI (для отладки)'
    )
    parser.add_argument(
        '-v', '--verbose',
        action='store_true',
        help='Включить детальное логирование'
    )
    
    args = parser.parse_args()
    
    setup_logging(args.verbose)
    logger = logging.getLogger(__name__)
    
    log_file = Path(__file__).parent / 'analysis.log'
    logger.info(f"Логи сохраняются в: {log_file.absolute()}")
    
    headless = not args.no_headless if args.no_headless else args.headless
    
    try:
        logger.info("=" * 70)
        logger.info("Запуск анализа Allure отчета")
        logger.info("=" * 70)
        
        # Шаг 1: Извлечение данных из Allure отчета
        logger.info("Шаг 1: Извлечение данных из Allure отчета...")
        with AllureScraper(args.url, headless=headless) as scraper:
            failed_stories = scraper.get_failed_stories()
        
        if not failed_stories:
            logger.warning("⚠️  Не найдено ни одного failed/broken теста!")
            logger.info("Возможные причины:")
            logger.info("  - Все тесты прошли успешно")
            logger.info("  - URL отчета некорректен")
            logger.info("  - Отчет еще не сгенерирован")
            return 0
        
        logger.info(f"✓ Найдено {len(failed_stories)} stories с ошибками")
        
        # Шаг 2: Классификация ошибок
        logger.info("Шаг 2: Классификация ошибок...")
        
        # Определяем путь к config
        if args.config:
            config_path = args.config
        else:
            # Используем config_vividus.yaml по умолчанию
            config_path = Path(__file__).parent / 'allure_analyzer' / 'config_vividus.yaml'
        
        classifier = ErrorClassifier(str(config_path) if config_path.exists() else None)
        
        # Классифицируем все scenarios
        classified_stories = []
        total_scenarios = 0
        
        for story in failed_stories:
            classified_scenarios = []
            for scenario in story['scenarios']:
                classified_scenario = classifier.classify_scenario(scenario)
                classified_scenarios.append(classified_scenario)
                total_scenarios += 1
            
            story['scenarios'] = classified_scenarios
            classified_stories.append(story)
        
        logger.info(f"✓ Классифицировано {total_scenarios} scenarios")
        
        # Подсчет статистики
        all_scenarios = [sc for story in classified_stories for sc in story['scenarios']]
        statistics = classifier.get_statistics(all_scenarios)
        
        logger.info(f"  - 🐛 Потенциальный дефект приложения: {statistics['definite_defects']}")
        logger.info(f"  - ⚠️  Возможно дефекты: {statistics['possible_defects']}")
        logger.info(f"  - 🔧 Потенциальный дефект автотеста: {statistics['definite_test_issues']}")
        
        # Шаг 3: Генерация отчета
        logger.info("Шаг 3: Генерация HTML отчета...")
        generator = ReportGenerator()
        html_report = generator.generate(classified_stories, statistics, args.url)
        
        # Создаем директорию для отчета если её нет
        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        generator.save_to_file(html_report, str(output_path))
        
        # Сохранение в JSON если указано
        if args.json:
            import json
            json_output = {
                'timestamp': logger.info.__self__.created if hasattr(logger.info, '__self__') else None,
                'report_url': args.url,
                'statistics': statistics,
                'stories': classified_stories
            }
            json_path = Path(args.json)
            json_path.parent.mkdir(parents=True, exist_ok=True)
            with open(json_path, 'w', encoding='utf-8') as f:
                json.dump(json_output, f, ensure_ascii=False, indent=2)
            logger.info(f"✓ JSON данные сохранены: {json_path.absolute()}")
        
        logger.info("=" * 70)
        logger.info("✓ Анализ завершен успешно!")
        logger.info(f"✓ Отчет сохранен: {output_path.absolute()}")
        logger.info("=" * 70)
        
        return 0
        
    except KeyboardInterrupt:
        logger.warning("\n⚠️  Прервано пользователем")
        return 1
    except Exception as e:
        logger.error(f"❌ Ошибка при выполнении: {e}", exc_info=True)
        return 1


if __name__ == '__main__':
    sys.exit(main())
