#!/usr/bin/env bash
# render.sh — конвейер документов канона report-forms.
#   HTML → PDF (отчёты) и MD → HTML → PDF (техдокументация),
#   после рендера — обязательная проверка текст-слоя PDF (цифры не должны теряться).
# Использование: ./render.sh <файл.html|файл.md> [каталог-вывода]
#   Для .md рядом с PDF создаётся .html — самодостаточный документ
#   (стиль и экранные улучшения инлайном из каталога скилла).
# Окружение (необязательные переменные):
#   RENDER_WEASY_PY — python с weasyprint (по умолчанию python3)
#   RENDER_CHECK_PY — python с pypdfium2 (по умолчанию python3.12, иначе python3)
# Коды возврата: 0 — готово, проверка пройдена;
#                1 — провал содержательного гейта (потеря цифр текст-слоя / шрифт DejaVu в PDF);
#                2 — окружение не готово (нет требуемого модуля или файла).
set -euo pipefail
SRC="${1:?использование: render.sh <файл.html|файл.md> [каталог-вывода]}"
OUT="${2:-$(dirname "$SRC")}"
[ -f "$SRC" ] || { echo "ОШИБКА: файл не найден: $SRC" >&2; exit 2; }
mkdir -p "$OUT"
base="$(basename "$SRC")"
[[ "$base" =~ -[0-9]{8}\.(html|md)$ ]] || \
  echo "замечание: имя «$base» вне конвенции {{project}}-{{slug}}-{{yyyymmdd}} (инструкция, §3)" >&2
PDF="$OUT/$(basename "${SRC%.*}").pdf"
HERE="$(cd "$(dirname "$0")" && pwd)"
WEASY_PY="${RENDER_WEASY_PY:-python3}"
CHECK_PY="${RENDER_CHECK_PY:-$(command -v python3.12 || command -v python3)}"

"$WEASY_PY" -c 'import weasyprint' 2>/dev/null || {
  echo "ОШИБКА: в «$WEASY_PY» нет weasyprint. Установите: $WEASY_PY -m pip install weasyprint" >&2
  echo "  или задайте RENDER_WEASY_PY=/путь/к/python-с-weasyprint" >&2; exit 2; }

# РЕЖИМ MD (техдокументация): .md — источник истины, HTML — производный артефакт.
# Ограничения v1: оглавление — один уровень из заголовков «## »; обложка не строится
# (реквизиты — шапкой); схемы/шаги/показатели каркаса не поддерживаются.
# .docline оставлен в потоке .sheet: именованной обложки (page: cover) здесь нет,
# граница именованных страниц не возникает — пустой первой страницы нет.
HTMLSRC="$SRC"
if [[ "$base" == *.md ]]; then
  "$WEASY_PY" -c 'import markdown' 2>/dev/null || {
    echo "ОШИБКА: в «$WEASY_PY» нет markdown. Установите: $WEASY_PY -m pip install markdown" >&2
    exit 2; }
  HTMLSRC="$OUT/${base%.md}.html"
  "$WEASY_PY" - "$SRC" "$HTMLSRC" "$HERE" <<'PY'
import sys, re, pathlib, html as h
import markdown
src, out, here = sys.argv[1], sys.argv[2], sys.argv[3]
text = pathlib.Path(src).read_text(encoding='utf-8')
lines = text.splitlines()
# служебная шапка (--- … ---) в документ не переносится
if lines and lines[0].strip() == '---':
    for i in range(1, len(lines)):
        if lines[i].strip() == '---':
            lines = lines[i + 1:]
            break
body = markdown.markdown('\n'.join(lines), extensions=['tables', 'fenced_code'])
m = re.search(r'<h1[^>]*>(.*?)</h1>', body, re.S)
title = re.sub(r'<[^>]+>', '', m.group(1)).strip() if m else 'Документ'
toc, n = [], [0]
def _h2(mo):
    n[0] += 1
    sid = f's-{n[0]}'
    toc.append((sid, re.sub(r'<[^>]+>', '', mo.group(1)).strip()))
    return f'<h2 id="{sid}">{mo.group(1)}</h2>'
body = re.sub(r'<h2[^>]*>(.*?)</h2>', _h2, body, flags=re.S)
toc_html = '\n'.join(f'<div class="l1"><a href="#{sid}">{h.escape(label)}</a></div>'
                     for sid, label in toc)
css = pathlib.Path(here, 'style-base.css').read_text(encoding='utf-8')
js = pathlib.Path(here, 'zoom-enhance.js').read_text(encoding='utf-8')
doc = f'''<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="utf-8">
<title>{h.escape(title)}</title>
<style>
{css}</style>
</head>
<body>
<div class="sheet">
<div class="zoomhint">Экранный режим: документ свёрстан как страница; таблицы открываются в увеличенном виде по щелчку мыши.</div>
<div class="docline">{h.escape(title)}</div>

<h1 class="sec toc-first">{h.escape(title)}</h1>
<div class="toc">
{toc_html}
</div>

{body}

</div><!-- /sheet -->
<script>
{js}</script>
</body>
</html>
'''
pathlib.Path(out).write_text(doc, encoding='utf-8')
print(f'HTML: {out}')
PY
fi

"$WEASY_PY" - "$HTMLSRC" "$PDF" <<'PY'
import sys
from weasyprint import HTML
src, out = sys.argv[1], sys.argv[2]
HTML(src).write_pdf(out)
print(f'PDF: {out}')
PY

if command -v pdffonts >/dev/null 2>&1; then
  pdffonts "$PDF" | tail -n +3 | awk '{print tolower($1)}' | grep -q '^dejavu' && {
    echo "ПРОВАЛ: в PDF внедрён шрифт DejaVu — замените на Liberation." >&2; exit 1; }
else
  echo "замечание: pdffonts не найден — контроль внедрённых шрифтов пропущен (только текст-слой)." >&2
fi

"$CHECK_PY" -c 'import pypdfium2' 2>/dev/null || {
  echo "ОШИБКА: в «$CHECK_PY» нет pypdfium2 — автоматическая проверка цифр не выполнена." >&2
  echo "  Установите: $CHECK_PY -m pip install pypdfium2 или задайте RENDER_CHECK_PY=/путь/к/python" >&2; exit 2; }
"$CHECK_PY" - "$PDF" <<'PY'
import sys, re
import pypdfium2 as pdfium
pdf = pdfium.PdfDocument(sys.argv[1])
low = []
for i, page in enumerate(pdf):
    n = len(re.findall('[0-9]', page.get_textpage().get_text_bounded()))
    if n == 0 and i > 0:
        low.append(i + 1)
print(f'страниц: {len(pdf)}; страницы без цифр: {low if low else "нет"}')
if low:
    print('ПРОВАЛ: текст-слой страниц без цифр пуст — обычно это DejaVu вместо Liberation.')
    sys.exit(1)
print('Проверка текст-слоя: ПРОЙДЕНО')
PY
