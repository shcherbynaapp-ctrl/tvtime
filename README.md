# tvtime: телепрограма для додатку «Ефір»

Щодня GitHub Actions збирає телепрограму українських каналів за допомогою відкритого інструмента [iptv-org/epg](https://github.com/iptv-org/epg) і зберігає її у файлі `guide.xml.gz` (формат XMLTV).

Додаток завантажує її за адресою:

```
https://raw.githubusercontent.com/shcherbynaapp-ctrl/tvtime/main/guide.xml.gz
```

`stats.txt` показує, для скількох каналів є розклад. Запустити збирання вручну можна у вкладці Actions → «Телепрограма» → Run workflow.
