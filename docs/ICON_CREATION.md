# Создание иконки для Allure Analyzer

## Быстрый способ (рекомендуется)

1. **Используйте онлайн-конвертер:**
   - Перейдите на https://convertio.co/ru/png-ico/
   - Загрузите логотип (PNG, JPG)
   - Выберите размеры: 256x256, 128x128, 64x64, 48x48, 32x32, 16x16
   - Скачайте результат как `icon.ico`
   - Поместите в папку `scripts/`

2. **Используйте готовые иконки:**
   - https://icons8.com/icons/set/analysis (бесплатные иконки)
   - https://www.flaticon.com/search?word=analysis
   - Скачайте в формате ICO или PNG (потом конвертируйте)

## Профессиональный способ

1. **С помощью Adobe Photoshop/GIMP:**
   - Создайте изображение 256x256 px
   - Сохраните как ICO формат (плагин для GIMP: https://registry.gimp.org/node/25852)

2. **С помощью IcoFX (Windows):**
   - Скачайте: http://icofx.ro/
   - Создайте новую иконку
   - Добавьте все необходимые размеры
   - Экспортируйте как icon.ico

## Использование Python для создания простой иконки

```python
from PIL import Image, ImageDraw, ImageFont

# Создаем квадратное изображение
sizes = [256, 128, 64, 48, 32, 16]
images = []

for size in sizes:
    img = Image.new('RGBA', (size, size), (44, 62, 80, 255))  # Темно-синий фон
    draw = ImageDraw.Draw(img)

    # Рисуем круг (лупа)
    circle_size = int(size * 0.6)
    offset = (size - circle_size) // 2
    draw.ellipse([offset, offset, offset + circle_size, offset + circle_size],
                 outline=(46, 204, 113, 255), width=max(2, size // 32))

    images.append(img)

# Сохраняем как ICO
images[0].save('icon.ico', format='ICO', sizes=[(s, s) for s in sizes])
print("✅ Иконка создана: icon.ico")
```

## Временная заглушка

Если нужно быстро собрать приложение без иконки:
- Закомментируйте строку `icon='icon.ico'` в `AllureAnalyzer.spec`
- Приложение будет использовать стандартную иконку Python

## Рекомендуемый дизайн

**Цветовая схема:**
- Основной цвет: #2c3e50 (темно-синий)
- Акцент: #27ae60 (зеленый)
- Иконка: лупа 🔍 или график 📊

**Размеры:**
- 256x256 - основной
- 128x128, 64x64, 48x48, 32x32, 16x16 - для разных контекстов Windows

---

**Важно:** После создания `icon.ico` поместите его в папку `scripts/` рядом с `build_installer.py`
