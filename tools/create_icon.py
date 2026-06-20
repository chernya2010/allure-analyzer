# -*- coding: utf-8 -*-
"""
Создание простой иконки для Allure Analyzer
Требует: pip install pillow
"""

import os
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    print("❌ Pillow не установлен!")
    print("Установите: pip install pillow")
    exit(1)

def create_icon():
    """Создает простую иконку с лупой"""
    
    # Определяем папку для сохранения (scripts/src/)
    script_dir = Path(__file__).parent.parent
    output_dir = script_dir / "src"
    output_dir.mkdir(exist_ok=True)
    
    # Размеры для ICO файла
    sizes = [256, 128, 64, 48, 32, 16]
    images = []
    
    # Цвета
    bg_color = (44, 62, 80, 255)      # Темно-синий
    accent_color = (46, 204, 113, 255)  # Зеленый
    
    for size in sizes:
        # Создаем изображение с прозрачным фоном
        img = Image.new('RGBA', (size, size), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        
        # Рисуем круглый фон
        margin = max(2, size // 16)
        draw.ellipse([margin, margin, size - margin, size - margin], 
                     fill=bg_color)
        
        # Рисуем лупу
        lens_size = int(size * 0.4)
        lens_x = int(size * 0.25)
        lens_y = int(size * 0.25)
        
        # Круг лупы
        line_width = max(2, size // 24)
        draw.ellipse([lens_x, lens_y, lens_x + lens_size, lens_y + lens_size],
                     outline=accent_color, width=line_width)
        
        # Ручка лупы
        handle_start_x = lens_x + int(lens_size * 0.7)
        handle_start_y = lens_y + int(lens_size * 0.7)
        handle_end_x = int(size * 0.75)
        handle_end_y = int(size * 0.75)
        
        draw.line([handle_start_x, handle_start_y, handle_end_x, handle_end_y],
                  fill=accent_color, width=line_width)
        
        images.append(img)
    
    # Сохраняем как ICO с несколькими размерами
    icon_path = output_dir / 'icon.ico'
    images[0].save(str(icon_path), format='ICO', 
                   sizes=[(s, s) for s in sizes],
                   append_images=images[1:])
    
    print(f"✅ Иконка создана: {icon_path}")
    print(f"   Размеры: {', '.join(f'{s}x{s}' for s in sizes)}")
    
    # Создаем также PNG для предпросмотра
    preview_path = output_dir / 'icon_preview.png'
    images[0].save(str(preview_path))
    print(f"✅ Превью создан: {preview_path}")

if __name__ == "__main__":
    create_icon()
