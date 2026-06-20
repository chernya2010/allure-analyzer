# -*- coding: utf-8 -*-
"""
Генератор HTML отчетов с результатами анализа
"""

from datetime import datetime
from typing import List, Dict
import logging
import html as html_lib

logger = logging.getLogger(__name__)


class ReportGenerator:
    """Генерирует HTML отчет с классификацией ошибок"""
    
    def __init__(self):
        self.report_html = ""

    def _esc(self, value) -> str:
        """Экранирует текст для безопасной вставки в HTML-контент."""
        return html_lib.escape(str(value if value is not None else ''), quote=True)

    def _esc_attr(self, value) -> str:
        """Экранирует текст для безопасной вставки в HTML-атрибуты."""
        return html_lib.escape(str(value if value is not None else ''), quote=True)
    
    def _make_scenario_link(self, scenario: Dict, report_url: str) -> str:
        """
        Создаёт HTML ссылку на scenario в Allure отчёте
        
        Args:
            scenario: Данные scenario с полями uid, parent_uid, name
            report_url: Базовый URL Allure отчёта
            
        Returns:
            HTML строка с ссылкой или просто текст, если данных недостаточно
        """
        parent_uid = scenario.get('parent_uid', '')
        scenario_uid = scenario.get('uid', '')
        scenario_name = scenario.get('name', 'Unknown')
        safe_name = self._esc(scenario_name)
        
        if parent_uid and scenario_uid and report_url:
            # Убираем trailing slash из URL
            base_url = report_url.rstrip('/')
            link = f'{base_url}/#behaviors/{parent_uid}/{scenario_uid}/'
            safe_link = self._esc_attr(link)
            return f'<a href="{safe_link}" target="_blank" style="color:inherit; text-decoration:none; border-bottom:1px dotted currentColor;">{safe_name}</a>'
        else:
            return safe_name
    
    def _classify_story(self, story: Dict) -> str:
        """
        Классифицирует story по наивысшему приоритету её сценариев
        Приоритет: definite_defect > possible_defect > definite_test_issue
        
        Returns:
            'definite_defect' | 'possible_defect' | 'definite_test_issue'
        """
        if any(sc.get('is_definite_defect') for sc in story['scenarios']):
            return 'definite_defect'
        elif any(sc.get('is_possible_defect') for sc in story['scenarios']):
            return 'possible_defect'
        elif any(sc.get('is_definite_test_issue') for sc in story['scenarios']):
            return 'definite_test_issue'
        else:
            return 'possible_defect'
    
    def _categorize_stories(self, stories: List[Dict]) -> Dict[str, List[Dict]]:
        """
        Разделяет stories на категории (каждая story только в одной категории)
        
        Returns:
            Dict с ключами: definite_defect, possible_defect, definite_test_issue
        """
        categorized = {
            'definite_defect': [],
            'possible_defect': [],
            'definite_test_issue': []
        }
        
        for story in stories:
            category = self._classify_story(story)
            categorized[category].append(story)
        
        return categorized
        
    def generate(self, stories: List[Dict], statistics: Dict, 
                 report_url: str = "") -> str:
        """
        Генерирует HTML отчет
        
        Args:
            stories: Список stories с классифицированными scenarios
            statistics: Статистика по ошибкам
            report_url: URL исходного Allure отчета
            
        Returns:
            HTML строка
        """
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        # Категоризация stories (каждая story только в одной категории)
        categorized_stories = self._categorize_stories(stories)
        
        # Подсчёт stories по категориям
        story_counts = {
            'definite_defects': len(categorized_stories['definite_defect']),
            'possible_defects': len(categorized_stories['possible_defect']),
            'definite_test_issues': len(categorized_stories['definite_test_issue'])
        }

        # Подсчёт scenarios по тем же правилам, что и отображение секций.
        # Это исключает несоответствие вида "0 stories, но N scenarios".
        scenario_counts = {
            'definite_defects': sum(
                len([sc for sc in story['scenarios'] if sc.get('is_definite_defect')])
                for story in categorized_stories['definite_defect']
            ),
            'possible_defects': sum(
                len([sc for sc in story['scenarios'] if sc.get('is_possible_defect')])
                for story in categorized_stories['possible_defect']
            ),
            'definite_test_issues': sum(
                len([sc for sc in story['scenarios'] if sc.get('is_definite_test_issue')])
                for story in categorized_stories['definite_test_issue']
            ),
        }
        
        html = f"""
<!DOCTYPE html>
<html lang="ru">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Анализ упавших тестов</title>
    <style>
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        
        body {{
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            background: #f5f5f5;
            padding: 20px;
            color: #333;
            font-size: 17px;
        }}
        
        .container {{
            max-width: 1400px;
            margin: 0 auto;
            background: white;
            padding: 30px;
            border-radius: 8px;
            box-shadow: 0 2px 8px rgba(0,0,0,0.1);
        }}
        
        h1 {{
            color: #2c3e50;
            border-bottom: 3px solid #3498db;
            padding-bottom: 10px;
            margin-bottom: 20px;
        }}
        
        h2 {{
            color: #2c3e50;
            margin-top: 30px;
            margin-bottom: 0;
            padding: 15px 20px;
            border-radius: 8px 8px 0 0;
            background: #f8f9fa;
            border-left: 5px solid #3498db;
            box-shadow: 0 2px 4px rgba(0,0,0,0.08);
            font-size: 17px;
            white-space: nowrap;
            overflow: visible;
        }}
        
        h2.defect-header {{
            background: linear-gradient(to right, #ffeaea, #fff5f5);
            border-left-color: #e74c3c;
        }}
        
        h2.warning-header {{
            background: linear-gradient(to right, #fff8e1, #fffbf0);
            border-left-color: #f39c12;
        }}
        
        h2.test-issue-header {{
            background: linear-gradient(to right, #e3f2fd, #f0f8ff);
            border-left-color: #3498db;
        }}
        
        h2 + p {{
            margin-top: 0;
            margin-bottom: 20px;
            padding: 12px 20px 15px 20px;
            border-radius: 0 0 8px 8px;
            background: #f8f9fa;
            border-left: 5px solid #3498db;
            box-shadow: 0 2px 4px rgba(0,0,0,0.08);
        }}
        
        h2.defect-header + p {{
            background: linear-gradient(to right, #ffeaea, #fff5f5);
            border-left-color: #e74c3c;
        }}
        
        h2.warning-header + p {{
            background: linear-gradient(to right, #fff8e1, #fffbf0);
            border-left-color: #f39c12;
        }}
        
        h2.test-issue-header + p {{
            background: linear-gradient(to right, #e3f2fd, #f0f8ff);
            border-left-color: #3498db;
        }}
        
        .metadata {{
            background: #ecf0f1;
            padding: 15px;
            border-radius: 5px;
            margin-bottom: 25px;
        }}
        
        .metadata p {{
            margin: 5px 0;
            color: #555;
        }}
        
        .stats-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
            gap: 20px;
            margin: 25px 0;
        }}
        
        .stat-card {{
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 20px;
            border-radius: 8px;
            box-shadow: 0 4px 6px rgba(0,0,0,0.1);
        }}
        
        .stat-card.definite-defects {{
            background: linear-gradient(135deg, #f093fb 0%, #f5576c 100%);
        }}
        
        .stat-card.possible-defects {{
            background: linear-gradient(135deg, #fa709a 0%, #fee140 100%);
        }}
        
        .stat-card.test-issues {{
            background: linear-gradient(135deg, #4facfe 0%, #00f2fe 100%);
        }}
        
        .stat-card h3 {{
            font-size: 14px;
            opacity: 0.9;
            margin-bottom: 10px;
        }}
        
        .stat-card .value {{
            font-size: 36px;
            font-weight: bold;
        }}
        
        table {{
            width: 100%;
            border-collapse: collapse;
            margin: 20px 0;
            font-size: 14px;
        }}
        
        thead {{
            background: #34495e;
            color: white;
        }}
        
        th, td {{
            padding: 12px;
            text-align: left;
            border-bottom: 1px solid #ddd;
        }}
        
        tbody tr:hover {{
            background: #f8f9fa;
        }}
        
        .badge {{
            display: inline-block;
            padding: 4px 12px;
            border-radius: 12px;
            font-size: 12px;
            font-weight: 600;
            text-transform: uppercase;
        }}
        
        .badge.definite-defect {{
            background: #e74c3c;
            color: white;
        }}
        
        .badge.possible-defect {{
            background: #f39c12;
            color: white;
        }}
        
        .badge.test-issue {{
            background: #3498db;
            color: white;
        }}
        
        .badge.critical {{
            background: #c0392b;
            color: white;
        }}
        
        .badge.high {{
            background: #e67e22;
            color: white;
        }}
        
        .badge.medium {{
            background: #f39c12;
            color: white;
        }}
        
        .badge.low {{
            background: #27ae60;
            color: white;
        }}
        
        .error-preview {{
            font-family: 'Courier New', monospace;
            font-size: 12px;
            color: #c0392b;
            max-width: 500px;
            overflow: hidden;
            text-overflow: ellipsis;
            white-space: nowrap;
        }}
        
        .category-block {{
            background: white;
            border-radius: 10px;
            padding: 0;
            margin: 30px 0;
            box-shadow: 0 4px 12px rgba(0,0,0,0.1);
            overflow: hidden;
        }}
        
        .category-block h2 {{
            margin-top: 0;
            border-radius: 0;
        }}
        
        .category-block h2 + p {{
            border-radius: 0;
        }}
        
        .category-block .story-section:last-child {{
            margin-bottom: 0;
        }}
        
        .story-section {{
            background: #fafafa;
            border-left: 4px solid #e74c3c;
            padding: 15px;
            margin: 15px 0;
            border-radius: 4px;
        }}
        
        .story-section.possible-defect {{
            border-left-color: #f39c12;
        }}
        
        .story-section.test-issue {{
            border-left-color: #3498db;
        }}
        
        .story-header {{
            font-weight: bold;
            color: #2c3e50;
            margin-bottom: 10px;
            font-size: 16px;
        }}
        
        .scenario-item {{
            background: white;
            padding: 10px;
            margin: 8px 0;
            border-radius: 4px;
            border: 1px solid #e0e0e0;
        }}
        
        .recommendations {{
            background: #fff9e6;
            border-left: 4px solid #f39c12;
            padding: 15px;
            margin: 20px 0;
            border-radius: 4px;
        }}
        
        .recommendation-box {{
            background: #f0f8ff;
            border-left: 3px solid #3498db;
            padding: 10px;
            margin: 8px 0;
            font-size: 13px;
            color: #2c3e50;
        }}
        
        .recommendation-box.definite-defect {{
            background: #ffe6e6;
            border-left-color: #e74c3c;
        }}
        
        .recommendation-box.possible-defect {{
            background: #fff9e6;
            border-left-color: #f39c12;
        }}
        
        .recommendation-box.test-issue {{
            background: #e6f7ff;
            border-left-color: #3498db;
        }}
        
        .recommendations ul {{
            margin-left: 20px;
            margin-top: 10px;
        }}
        
        .recommendations li {{
            margin: 8px 0;
            color: #555;
        }}
        
        a {{
            color: #3498db;
            text-decoration: none;
        }}
        
        a:hover {{
            text-decoration: underline;
        }}
        
        .priority-chart {{
            display: flex;
            gap: 10px;
            margin: 20px 0;
        }}
        
        .priority-bar {{
            flex: 1;
            padding: 15px;
            text-align: center;
            border-radius: 5px;
            color: white;
            font-weight: bold;
        }}
        
        .story-header {{
            cursor: pointer;
            user-select: none;
            position: relative;
            padding-left: 25px;
        }}
        
        .story-header:hover {{
            opacity: 0.8;
        }}

        .story-header.viewed {{
            color: #6c757d;
            background: linear-gradient(90deg, rgba(108,117,125,0.12), rgba(108,117,125,0.02));
            border-radius: 6px;
            padding-right: 40px;
        }}

        .story-header.viewed::after {{
            content: '✓ просмотрено';
            position: absolute;
            right: 10px;
            top: 50%;
            transform: translateY(-50%);
            font-size: 12px;
            font-weight: 600;
            color: #6c757d;
        }}
        
        .story-header::before {{
            content: '▼';
            position: absolute;
            left: 0;
            transition: transform 0.3s;
        }}
        
        .story-header.collapsed::before {{
            transform: rotate(-90deg);
        }}
        
        .story-content {{
            max-height: 5000px;
            overflow: hidden;
            transition: max-height 0.3s ease-out;
        }}
        
        .story-content.collapsed {{
            max-height: 0;
        }}
    </style>
</head>
<body>
    <div class="container">
        <h1>📊 Анализ упавших тестов Allure</h1>
        
        <div class="metadata">
            <p><strong>Дата генерации:</strong> {timestamp}</p>
            <p><strong>Источник:</strong> <a href="{report_url}" target="_blank">{report_url or 'Allure Report'}</a></p>
        </div>
        
        <h2>📈 Общая статистика</h2>
        <div class="stats-grid">
            <div class="stat-card">
                <h3>Всего упавших stories</h3>
                <div class="value">{len(stories)}</div>
            </div>
            <div class="stat-card">
                <h3>Всего упавших scenarios</h3>
                <div class="value">{statistics['total']}</div>
            </div>
            <div class="stat-card definite-defects">
                <h3>🐛 Потенциальный дефект приложения</h3>
                <div class="value">{story_counts['definite_defects']} <span style="font-size:16px;opacity:0.8">({scenario_counts['definite_defects']} scenarios)</span></div>
            </div>
            <div class="stat-card possible-defects">
                <h3>⚠️ Возможно дефекты</h3>
                <div class="value">{story_counts['possible_defects']} <span style="font-size:16px;opacity:0.8">({scenario_counts['possible_defects']} scenarios)</span></div>
            </div>
            <div class="stat-card test-issues">
                <h3>🔧 Потенциальный дефект автотеста</h3>
                <div class="value">{story_counts['definite_test_issues']} <span style="font-size:16px;opacity:0.8">({scenario_counts['definite_test_issues']} scenarios)</span></div>
            </div>
        </div>
        
        <h2>⚡ Распределение по приоритетам</h2>
        <div class="priority-chart">
            <div class="priority-bar" style="background:#c0392b; flex:{statistics['by_priority']['critical'] or 0.1}">
                Critical<br>{statistics['by_priority']['critical']}
            </div>
            <div class="priority-bar" style="background:#e67e22; flex:{statistics['by_priority']['high'] or 0.1}">
                High<br>{statistics['by_priority']['high']}
            </div>
            <div class="priority-bar" style="background:#f39c12; flex:{statistics['by_priority']['medium'] or 0.1}">
                Medium<br>{statistics['by_priority']['medium']}
            </div>
            <div class="priority-bar" style="background:#27ae60; flex:{statistics['by_priority']['low'] or 0.1}">
                Low<br>{statistics['by_priority']['low']}
            </div>
        </div>
        
        <!-- Блок "Категории ошибок" удалён для упрощения отчёта -->
        """
        
        # Секция с 100% дефектами приложения
        definite_defect_stories = categorized_stories['definite_defect']
        if definite_defect_stories:
            html += """
        <div class="category-block">
            <h2 class="section-header defect-header">🐛 Потенциальный дефект приложения</h2>
            <p style="color:#c0392b; font-weight:600; margin-bottom:15px;">Эти ошибки с наибольшей долей вероятности являются дефектами приложения</p>
            """
            for story in definite_defect_stories:
                defect_scenarios = [sc for sc in story['scenarios'] if sc.get('is_definite_defect')]
                if defect_scenarios:
                    # Анализ story - общая рекомендация
                    story_recommendation = self._analyze_story(defect_scenarios, 'definite_defect')
                    safe_story_name = self._esc(story['story_name'])
                    safe_story_key = self._esc_attr(story.get('uid') or story['story_name'])
                    safe_story_recommendation = self._esc(story_recommendation)
                    
                    html += f"""
        <div class="story-section">
            <div class="story-header collapsed" data-story-key="{safe_story_key}" onclick="toggleStory(this)">📖 {safe_story_name}</div>
            <div class="story-content collapsed">
                <div class="recommendation-box definite-defect">
                    <strong>💡 Анализ:</strong> {safe_story_recommendation}
                </div>
                    """
                    for scenario in defect_scenarios:
                        safe_priority = self._esc_attr(scenario.get('priority', 'medium'))
                        safe_subcategory = self._esc(scenario.get('subcategory', 'Unknown'))
                        raw_error_message = scenario.get('error_message', 'No error message')
                        safe_error_title = self._esc_attr(str(raw_error_message)[:200])
                        safe_error_preview = self._esc(str(raw_error_message)[:150])
                        safe_failed_step = self._esc(scenario.get('failed_step', ''))
                        safe_recommendation = self._esc(scenario.get('recommendation', ''))
                        history_html = self._format_history_badge(scenario)
                        html += f"""
            <div class="scenario-item">
                <div style="margin-bottom:8px">
                    <strong>{self._make_scenario_link(scenario, report_url)}</strong>
                    <span class="badge {safe_priority}">{safe_priority}</span>
                    <span class="badge definite-defect">{safe_subcategory}</span>
                </div>
                <div class="error-preview" title="{safe_error_title}">
                    💥 {safe_error_preview}...
                </div>
                {f'<div style="margin-top:5px;font-size:12px;color:#666">Failed step: {safe_failed_step}</div>' if scenario.get('failed_step') else ''}
                {history_html}
                {f'<div class="recommendation-box definite-defect" style="margin-top:8px">{safe_recommendation}</div>' if scenario.get('recommendation') else ''}
            </div>
                        """
                    html += """
            </div>
        </div>
                    """
            html += """
        </div>
        """
        
        # Секция с возможными дефектами
        possible_defect_stories = categorized_stories['possible_defect']
        if possible_defect_stories:
            html += """
        <div class="category-block">
            <h2 class="section-header warning-header">⚠️ Возможно дефекты (ТРЕБУЮТ ПРОВЕРКИ)</h2>
            <p style="color:#e67e22; font-weight:600; margin-bottom:15px;">Эти ошибки могут быть как дефектами приложения, так и проблемами тестов. Требуется дополнительная проверка.</p>
            """
            for story in possible_defect_stories:
                possible_scenarios = [sc for sc in story['scenarios'] if sc.get('is_possible_defect')]
                if possible_scenarios:
                    story_recommendation = self._analyze_story(possible_scenarios, 'possible_defect')
                    safe_story_name = self._esc(story['story_name'])
                    safe_story_key = self._esc_attr(story.get('uid') or story['story_name'])
                    safe_story_recommendation = self._esc(story_recommendation)
                    
                    html += f"""
        <div class="story-section possible-defect">
            <div class="story-header collapsed" data-story-key="{safe_story_key}" onclick="toggleStory(this)">📖 {safe_story_name}</div>
            <div class="story-content collapsed">
                <div class="recommendation-box possible-defect">
                    <strong>💡 Анализ:</strong> {safe_story_recommendation}
                </div>
                    """
                    for scenario in possible_scenarios:
                        safe_priority = self._esc_attr(scenario.get('priority', 'medium'))
                        safe_subcategory = self._esc(scenario.get('subcategory', 'Unknown'))
                        raw_error_message = scenario.get('error_message', 'No error message')
                        safe_error_title = self._esc_attr(str(raw_error_message)[:200])
                        safe_error_preview = self._esc(str(raw_error_message)[:150])
                        safe_failed_step = self._esc(scenario.get('failed_step', ''))
                        safe_recommendation = self._esc(scenario.get('recommendation', ''))
                        history_html = self._format_history_badge(scenario)
                        html += f"""
            <div class="scenario-item">
                <div style="margin-bottom:8px">
                    <strong>{self._make_scenario_link(scenario, report_url)}</strong>
                    <span class="badge {safe_priority}">{safe_priority}</span>
                    <span class="badge possible-defect">{safe_subcategory}</span>
                </div>
                <div class="error-preview" title="{safe_error_title}">
                    ⚠️ {safe_error_preview}...
                </div>
                {f'<div style="margin-top:5px;font-size:12px;color:#666">Failed step: {safe_failed_step}</div>' if scenario.get('failed_step') else ''}
                {history_html}
                {f'<div class="recommendation-box possible-defect" style="margin-top:8px">{safe_recommendation}</div>' if scenario.get('recommendation') else ''}
            </div>
                        """
                    html += """
            </div>
        </div>
                    """
            html += """
        </div>
        """
        
        # Секция с проблемами тестов
        test_issue_stories = categorized_stories['definite_test_issue']
        if test_issue_stories:
            html += """
        <div class="category-block">
            <h2 class="section-header test-issue-header">🔧 Потенциальный дефект автотеста</h2>
            <p style="color:#2980b9; font-weight:600; margin-bottom:15px;">Эти ошибки связаны с некорректными тестовыми сценариями. Необходимо исправить тесты.</p>
            """
            for story in test_issue_stories:
                issue_scenarios = [sc for sc in story['scenarios'] if sc.get('is_definite_test_issue')]
                if issue_scenarios:
                    story_recommendation = self._analyze_story(issue_scenarios, 'definite_test_issue')
                    safe_story_name = self._esc(story['story_name'])
                    safe_story_key = self._esc_attr(story.get('uid') or story['story_name'])
                    safe_story_recommendation = self._esc(story_recommendation)
                    
                    html += f"""
        <div class="story-section test-issue">
            <div class="story-header collapsed" data-story-key="{safe_story_key}" onclick="toggleStory(this)">📖 {safe_story_name}</div>
            <div class="story-content collapsed">
                <div class="recommendation-box test-issue">
                    <strong>💡 Анализ:</strong> {safe_story_recommendation}
                </div>
                    """
                    for scenario in issue_scenarios:
                        safe_priority = self._esc_attr(scenario.get('priority', 'medium'))
                        safe_subcategory = self._esc(scenario.get('subcategory', 'Unknown'))
                        raw_error_message = scenario.get('error_message', 'No error message')
                        safe_error_title = self._esc_attr(str(raw_error_message)[:200])
                        safe_error_preview = self._esc(str(raw_error_message)[:150])
                        safe_failed_step = self._esc(scenario.get('failed_step', ''))
                        safe_recommendation = self._esc(scenario.get('recommendation', ''))
                        history_html = self._format_history_badge(scenario)
                        html += f"""
            <div class="scenario-item">
                <div style="margin-bottom:8px">
                    <strong>{self._make_scenario_link(scenario, report_url)}</strong>
                    <span class="badge {safe_priority}">{safe_priority}</span>
                    <span class="badge test-issue">{safe_subcategory}</span>
                </div>
                <div class="error-preview" title="{safe_error_title}">
                    🔨 {safe_error_preview}...
                </div>
                {f'<div style="margin-top:5px;font-size:12px;color:#666">Failed step: {safe_failed_step}</div>' if scenario.get('failed_step') else ''}
                {history_html}
                {f'<div class="recommendation-box test-issue" style="margin-top:8px">{safe_recommendation}</div>' if scenario.get('recommendation') else ''}
            </div>
                        """
                    html += """
            </div>
        </div>
                    """
            html += """
        </div>
        """
        
        html += """
        <div class="recommendations">
            <h3>💡 Рекомендации</h3>
            <ul>
                <li><strong>🐛 Потенциальный дефект приложения ({}):</strong> Создайте багрепорты в трекере задач. Это подтвержденные баги приложения.</li>
                <li><strong>⚠️ Возможно дефекты ({}):</strong> Требуется дополнительная проверка - может быть как баг, так и проблема теста.</li>
                <li><strong>🔧 Потенциальный дефект автотеста ({}):</strong> Исправьте локаторы, синхронизацию, тестовые данные или логику теста.</li>
                <li>Приоритет исправления: Critical → High → Medium → Low</li>
            </ul>
        </div>
    </div>
    
    <script>
        function getStoryStorageKey(header) {{
            const storyKey = header.dataset.storyKey || header.textContent.trim();
            return `allure_story_viewed_${{storyKey}}`;
        }}

        function markStoryViewed(header) {{
            header.classList.add('viewed');
            try {{
                localStorage.setItem(getStoryStorageKey(header), '1');
            }} catch (e) {{
                // ignore localStorage errors
            }}
        }}

        function toggleStory(header) {{
            markStoryViewed(header);
            header.classList.toggle('collapsed');
            const content = header.nextElementSibling;
            if (content && content.classList.contains('story-content')) {{
                content.classList.toggle('collapsed');
            }}
        }}

        document.addEventListener('DOMContentLoaded', function() {{
            const headers = document.querySelectorAll('.story-header');
            headers.forEach((header) => {{
                try {{
                    if (localStorage.getItem(getStoryStorageKey(header)) === '1') {{
                        header.classList.add('viewed');
                    }}
                }} catch (e) {{
                    // ignore localStorage errors
                }}
            }});
        }});
    </script>
</body>
</html>
        """.format(
            statistics['definite_defects'],
            statistics['possible_defects'],
            statistics['definite_test_issues']
        )
        
        return html
    
    def _analyze_story(self, scenarios: List[Dict], classification: str) -> str:
        """
        Генерирует краткий анализ для story на основе scenarios
        
        Args:
            scenarios: Список scenarios в story
            classification: Тип классификации
            
        Returns:
            Текст анализа
        """
        if not scenarios:
            return "Нет данных для анализа"
        
        # Собираем уникальные subcategories
        subcategories = list(set(sc.get('subcategory', '') for sc in scenarios))
        
        # Формируем анализ на основе категории
        if classification == 'definite_defect':
            if len(scenarios) == 1:
                return f"Обнаружен дефект: {subcategories[0]}. Требуется создание багрепорта."
            else:
                return f"Обнаружено {len(scenarios)} дефектов в story. Основные проблемы: {', '.join(subcategories[:3])}. Требуется создание багрепортов."
        
        elif classification == 'possible_defect':
            if len(scenarios) == 1:
                return f"Возможный дефект: {subcategories[0]}. Требуется проверка: является ли это багом приложения или проблемой теста."
            else:
                return f"{len(scenarios)} scenarios требуют проверки. Проблемы: {', '.join(subcategories[:3])}. Необходима ручная валидация."
        
        elif classification == 'definite_test_issue':
            if len(scenarios) == 1:
                sc = scenarios[0]
                recommendation = sc.get('recommendation', '')
                if recommendation:
                    return recommendation
                return f"Проблема теста: {subcategories[0]}. Требуется исправление тестового сценария."
            else:
                return f"{len(scenarios)} scenarios содержат ошибки теста. Основные проблемы: {', '.join(subcategories[:3])}. Требуется обновление тестов."
        
        return "Требуется ручной анализ"
    
    def _format_history_badge(self, scenario: Dict) -> str:
        """
        Форматирует историю scenario в виде HTML badge
        
        Args:
            scenario: Данные scenario с историей
            
        Returns:
            HTML строка с отображением истории
        """
        history = scenario.get('history', {})
        if not history:
            return ""
        
        failure_rate = history.get('failure_rate', 0)
        is_flaky = history.get('is_flaky', False)
        total_runs = history.get('total_runs', 0)
        failed_runs = history.get('failed_runs', 0)
        passed_runs = history.get('passed_runs', 0)
        recent_statuses = history.get('recent_statuses', [])
        
        # Определяем цвет и иконку на основе истории
        if is_flaky:
            color = "#f39c12"  # Оранжевый для flaky
            icon = "⚡"
            label = "FLAKY"
            title = f"Нестабильный тест: падает {failure_rate}% ({failed_runs}/{total_runs} запусков)"
        elif failure_rate > 70:
            color = "#e74c3c"  # Красный для стабильных падений
            icon = "💯"
            label = f"FAILS {failure_rate}%"
            title = f"Стабильно падает: {failed_runs}/{total_runs} запусков"
        elif failure_rate < 20 and failed_runs > 0:
            color = "#e67e22"  # Оранжевый для регрессий
            icon = "🔥"
            label = "REGRESSION"
            title = f"Возможная регрессия: раньше проходил стабильно, сейчас падает ({failed_runs}/{total_runs})"
        else:
            color = "#95a5a6"  # Серый
            icon = "📊"
            label = f"{failure_rate}%"
            title = f"История: {failed_runs} failed, {passed_runs} passed из {total_runs} запусков"
        
        # Формируем визуализацию последних запусков
        status_dots = ""
        for status in recent_statuses[:10]:
            if status == 'failed' or status == 'broken':
                status_dots += '<span style="color:#e74c3c;">●</span>'
            elif status == 'passed':
                status_dots += '<span style="color:#27ae60;">●</span>'
            else:
                status_dots += '<span style="color:#95a5a6;">●</span>'
        
        return f"""
        <div class="history-badge" style="margin-top:8px; padding:8px; background:#f8f9fa; border-left:3px solid {color}; font-size:12px;" title="{title}">
            <span style="font-weight:600; color:{color};">{icon} {label}</span>
            <span style="margin-left:10px; color:#666;">История: {status_dots}</span>
            <span style="margin-left:10px; color:#666; font-size:11px;">({failed_runs}❌ / {passed_runs}✅ из {total_runs} запусков)</span>
        </div>
        """
    
    def save_to_file(self, html: str, output_path: str):
        """Сохраняет HTML отчет в файл"""
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(html)
        logger.info(f"Отчет сохранен: {output_path}")
