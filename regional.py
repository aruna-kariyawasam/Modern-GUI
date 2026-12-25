"""Interface language, and how numbers, dates and times are written."""
from PyQt5.QtCore import QLocale

LANGUAGES = ("English", "Chinese", "Korean", "French", "Russian")
NUMBERS = {"Plain (1234.56)": ("", "."), "1,234.56": (",", "."), "1.234,56": (".", ","), "1 234.56": (" ", ".")}
DATES = {"YYYY-MM-DD": "%Y-%m-%d", "DD/MM/YYYY": "%d/%m/%Y", "MM/DD/YYYY": "%m/%d/%Y"}
TIMES = {"24-hour": "%H:%M", "12-hour": "%I:%M %p"}

# English: Chinese | Korean | French | Russian
_TABLE = """
Settings: 设置 | 설정 | Réglages | Настройки
Reports: 报告 | 보고서 | Rapports | Отчёты
Help: 帮助 | 도움말 | Aide | Справка
Disconnected: 未连接 | 연결 안 됨 | Déconnecté | Не подключено
Connection: 连接 | 연결 | Connexion | Подключение
Port: 端口 | 포트 | Port | Порт
Baud rate: 波特率 | 전송 속도 | Débit (bauds) | Скорость (бод)
Refresh: 刷新 | 새로 고침 | Actualiser | Обновить
Connect: 连接 | 연결 | Connecter | Подключить
Disconnect: 断开 | 연결 해제 | Déconnecter | Отключить
Acquisition: 采集 | 측정 | Acquisition | Измерение
Scan mode: 扫描模式 | 스캔 모드 | Mode de balayage | Режим сканирования
Plot style: 绘图样式 | 그래프 유형 | Style de tracé | Вид графика
Reference: 参比 | 기준 | Référence | Эталон
Not set: 未设置 | 설정 안 됨 | Non définie | Не задан
Set Ref.: 设置参比 | 기준 설정 | Définir | Задать
Clear Ref.: 清除参比 | 기준 지우기 | Effacer | Сбросить
Show absorbance: 显示吸光度 | 흡광도 표시 | Afficher l'absorbance | Показать поглощение
Export: 导出 | 내보내기 | Exporter | Экспорт
Graph: 图表 | 그래프 | Graphique | График
Report: 报告 | 보고서 | Rapport | Отчёт
Screen: 截图 | 화면 | Écran | Снимок
Live spectrum: 实时光谱 | 실시간 스펙트럼 | Spectre en direct | Спектр
Open CSV: 打开 CSV | CSV 열기 | Ouvrir CSV | Открыть CSV
Zoom: 缩放 | 확대 | Zoom | Масштаб
Reset View: 重置视图 | 보기 초기화 | Vue initiale | Сбросить вид
Clear: 清除 | 지우기 | Effacer | Очистить
Stop: 停止 | 중지 | Arrêter | Стоп
Start scan: 开始扫描 | 스캔 시작 | Démarrer | Начать
Peak: 峰位 | 피크 | Pic | Пик
Max intensity: 最大强度 | 최대 세기 | Intensité max. | Макс. интенс.
Max absorbance: 最大吸光度 | 최대 흡광도 | Absorbance max. | Макс. поглощ.
Width (FWHM): 半峰宽 | 반치폭 | Largeur (FWHM) | Ширина (FWHM)
Centroid: 质心 | 중심 | Centroïde | Центроид
Area (AUC): 面积 | 면적 | Aire (AUC) | Площадь (AUC)
SNR: 信噪比 | 신호 대 잡음비 | Rapport S/B | Сигнал/шум
Intensity: 强度 | 세기 | Intensité | Интенсивность
Absorbance (A): 吸光度 (A) | 흡광도 (A) | Absorbance (A) | Поглощение (A)
Wavelength (nm): 波长 (nm) | 파장 (nm) | Longueur d'onde (nm) | Длина волны (нм)
Position (not calibrated): 位置（未校准） | 위치 (보정 안 됨) | Position (non étalonnée) | Позиция (без калибровки)
General: 常规 | 일반 | Général | Общие
Device: 设备 | 장치 | Appareil | Устройство
Measurement: 测量 | 측정값 | Mesure | Измерения
Data & export: 数据与导出 | 데이터 및 내보내기 | Données et export | Данные и экспорт
Safety: 安全 | 안전 | Sécurité | Безопасность
Interface: 界面 | 인터페이스 | Interface | Интерфейс
Accessibility: 辅助功能 | 접근성 | Accessibilité | Доступность
Language & region: 语言和地区 | 언어 및 지역 | Langue et région | Язык и регион
Feedback & hints: 反馈与提示 | 알림 및 도움말 | Notifications et aides | Уведомления и подсказки
Diagnostics: 诊断 | 진단 | Diagnostic | Диагностика
Theme: 主题 | 테마 | Thème | Тема
Accent colour: 强调色 | 강조 색 | Couleur d'accent | Акцентный цвет
Restore window size: 恢复窗口大小 | 창 크기 복원 | Restaurer la taille de la fenêtre | Восстанавливать размер окна
Auto-start scan on connect: 连接后自动扫描 | 연결 시 스캔 자동 시작 | Balayage automatique à la connexion | Начинать сканирование при подключении
Use simulated device: 使用模拟设备 | 시뮬레이션 장치 사용 | Utiliser l'appareil simulé | Использовать имитатор
Read interval: 读取间隔 | 읽기 간격 | Intervalle de lecture | Интервал чтения
Serial timeout: 串口超时 | 시리얼 시간 초과 | Délai d'attente série | Тайм-аут порта
Autoscale axes: 自动缩放坐标轴 | 축 자동 조정 | Échelle automatique | Автомасштаб осей
Horizontal range: 横轴范围 | 가로축 범위 | Plage horizontale | Диапазон по горизонтали
Vertical range: 纵轴范围 | 세로축 범위 | Plage verticale | Диапазон по вертикали
Line thickness: 线宽 | 선 두께 | Épaisseur du trait | Толщина линии
Show grid lines: 显示网格 | 격자선 표시 | Afficher la grille | Показывать сетку
Show crosshair: 显示十字线 | 십자선 표시 | Afficher le réticule | Показывать перекрестие
Show peak marker: 显示峰标记 | 피크 표시 | Marquer le pic | Отмечать пик
Antialias lines: 平滑线条 | 선 부드럽게 | Lisser les lignes | Сглаживать линии
Convert positions to nanometres: 将位置换算为纳米 | 위치를 나노미터로 변환 | Convertir les positions en nanomètres | Переводить позиции в нанометры
Point 1: 点 1 | 지점 1 | Point 1 | Точка 1
Point 2: 点 2 | 지점 2 | Point 2 | Точка 2
Sensor maximum: 传感器最大值 | 센서 최댓값 | Maximum du capteur | Максимум датчика
Default export: 默认导出 | 기본 내보내기 | Export par défaut | Экспорт по умолчанию
Save location: 保存位置 | 저장 위치 | Emplacement | Папка сохранения
Filename prefix: 文件名前缀 | 파일 이름 접두사 | Préfixe du fichier | Префикс имени файла
Append date-time: 附加日期时间 | 날짜와 시간 추가 | Ajouter la date et l'heure | Добавлять дату и время
Auto-save on Stop: 停止时自动保存 | 중지 시 자동 저장 | Enregistrer à l'arrêt | Сохранять при остановке
Include column headers: 包含列标题 | 열 제목 포함 | Inclure les en-têtes | Добавлять заголовки
CSV delimiter: CSV 分隔符 | CSV 구분 기호 | Séparateur CSV | Разделитель CSV
Decimal precision: 小数位数 | 소수 자릿수 | Décimales | Знаков после запятой
PNG width: PNG 宽度 | PNG 너비 | Largeur PNG | Ширина PNG
PNG height: PNG 高度 | PNG 높이 | Hauteur PNG | Высота PNG
PNG DPI: PNG 分辨率 (DPI) | PNG 해상도 (DPI) | Résolution PNG (DPI) | Разрешение PNG (DPI)
Transparent background: 透明背景 | 투명 배경 | Fond transparent | Прозрачный фон
Confirm before disconnect: 断开前确认 | 연결 해제 전 확인 | Confirmer avant de déconnecter | Подтверждать отключение
Confirm before clear graph: 清除图表前确认 | 그래프 지우기 전 확인 | Confirmer avant d'effacer | Подтверждать очистку графика
Warn before a new scan replaces unsaved data: 新扫描覆盖未保存数据前提醒 | 저장 안 된 데이터를 새 스캔이 대체하기 전 알림 | Avertir avant de remplacer des données non enregistrées | Предупреждать о замене несохранённых данных
Warn on quit if unsaved: 退出时提醒未保存 | 저장 안 된 경우 종료 시 알림 | Avertir à la fermeture si non enregistré | Предупреждать при выходе без сохранения
Keep autosave history: 保留自动保存记录 | 자동 저장 기록 유지 | Conserver un historique | Хранить историю автосохранений
Keep last sessions: 保留最近次数 | 최근 기록 수 | Sessions conservées | Хранить последних записей
UI scale: 界面缩放 | 화면 배율 | Échelle de l'interface | Масштаб интерфейса
Base font: 字体 | 글꼴 | Police | Шрифт
Text size: 字号 | 글자 크기 | Taille du texte | Размер текста
UI density: 界面密度 | 화면 밀도 | Densité | Плотность
Icon size: 图标大小 | 아이콘 크기 | Taille des icônes | Размер значков
Corner radius: 圆角 | 모서리 둥글기 | Arrondi des angles | Скругление углов
Larger hit targets: 更大的点击区域 | 더 큰 클릭 영역 | Zones de clic plus grandes | Увеличенные кнопки
High-contrast mode: 高对比度模式 | 고대비 모드 | Contraste élevé | Высокая контрастность
Show focus outline: 显示焦点轮廓 | 포커스 테두리 표시 | Afficher le contour de focus | Показывать рамку фокуса
Reduce animations: 减少动画 | 애니메이션 줄이기 | Réduire les animations | Меньше анимации
Colour-blind mode: 色盲模式 | 색각 보조 모드 | Mode daltonien | Режим для дальтоников
Language: 语言 | 언어 | Langue | Язык
Number format: 数字格式 | 숫자 형식 | Format des nombres | Формат чисел
Date format: 日期格式 | 날짜 형식 | Format de date | Формат даты
Time format: 时间格式 | 시간 형식 | Format de l'heure | Формат времени
Show tooltips: 显示工具提示 | 도구 설명 표시 | Afficher les infobulles | Показывать подсказки
Notification style: 通知样式 | 알림 방식 | Style de notification | Вид уведомлений
Show connection status badge: 显示连接状态 | 연결 상태 표시 | Afficher l'état de connexion | Показывать состояние подключения
Log level: 日志级别 | 로그 수준 | Niveau du journal | Уровень журнала
Log file: 日志文件 | 로그 파일 | Fichier journal | Файл журнала
Check for updates: 检查更新 | 업데이트 확인 | Rechercher des mises à jour | Проверить обновления
Preview changes: 预览更改 | 변경 미리 보기 | Aperçu | Просмотр
Reset to defaults: 恢复默认设置 | 기본값으로 초기화 | Rétablir les défauts | Сбросить настройки
OK: 确定 | 확인 | OK | ОК
Cancel: 取消 | 취소 | Annuler | Отмена
Apply: 应用 | 적용 | Appliquer | Применить
Browse: 浏览 | 찾아보기 | Parcourir | Обзор
Custom colour: 自定义颜色 | 사용자 지정 색 | Couleur personnalisée | Свой цвет
Fit to large screens: 适应大屏幕 | 큰 화면에 맞추기 | Adapter aux grands écrans | Подстраивать под большие экраны
Startup & ports: 启动与端口 | 시작 및 포트 | Démarrage et ports | Запуск и порты
Line settings: 线路设置 | 회선 설정 | Paramètres de ligne | Параметры линии
Scanning: 扫描 | 스캔 | Balayage | Сканирование
Connect when the app starts: 启动时自动连接 | 앱 시작 시 연결 | Connecter au démarrage | Подключаться при запуске
Remember last port: 记住上次端口 | 마지막 포트 기억 | Mémoriser le dernier port | Запоминать последний порт
Reconnect automatically: 自动重新连接 | 자동 재연결 | Reconnexion automatique | Переподключаться автоматически
Look for new ports automatically: 自动查找新端口 | 새 포트 자동 검색 | Rechercher les ports automatiquement | Искать новые порты автоматически
Every: 间隔 | 간격 | Toutes les | Каждые
Data bits: 数据位 | 데이터 비트 | Bits de données | Биты данных
Parity: 校验位 | 패리티 | Parité | Чётность
Stop bits: 停止位 | 정지 비트 | Bits d'arrêt | Стоповые биты
Flow control: 流控制 | 흐름 제어 | Contrôle de flux | Управление потоком
Sweep ends after silence: 静默多久后视为结束 | 신호 없을 때 종료 시간 | Fin après silence | Конец после паузы
Axes: 坐标轴 | 축 | Axes | Оси
Lines & colours: 线条与颜色 | 선과 색 | Lignes et couleurs | Линии и цвета
Marker size: 标记大小 | 표식 크기 | Taille des points | Размер точек
Intensity colour: 强度颜色 | 세기 색 | Couleur de l'intensité | Цвет интенсивности
Absorbance colour: 吸光度颜色 | 흡광도 색 | Couleur de l'absorbance | Цвет поглощения
Fill under the curve: 填充曲线下方 | 곡선 아래 채우기 | Remplir sous la courbe | Заливка под кривой
Show previous sweep: 显示上一次扫描 | 이전 스캔 표시 | Afficher le balayage précédent | Показывать прошлый проход
Show axis labels: 显示坐标轴标签 | 축 이름 표시 | Afficher les titres d'axes | Показывать подписи осей
Grid strength: 网格深浅 | 격자 진하기 | Intensité de la grille | Яркость сетки
Overlays: 叠加显示 | 추가 표시 | Repères | Дополнительно
Wavelength calibration: 波长校准 | 파장 보정 | Étalonnage | Калибровка длины волны
Sensor: 传感器 | 센서 | Capteur | Датчик
Files: 文件 | 파일 | Fichiers | Файлы
Graph picture: 图表图片 | 그래프 그림 | Image du graphique | Изображение графика
Overwrite existing files: 覆盖已有文件 | 기존 파일 덮어쓰기 | Remplacer les fichiers existants | Перезаписывать файлы
Open folder after export: 导出后打开文件夹 | 내보낸 후 폴더 열기 | Ouvrir le dossier après l'export | Открывать папку после экспорта
Decimal separator: 小数点符号 | 소수점 기호 | Séparateur décimal | Десятичный разделитель
Encoding: 编码 | 인코딩 | Encodage | Кодировка
Line ending: 换行符 | 줄 끝 | Fin de ligne | Конец строки
File type: 文件类型 | 파일 형식 | Type de fichier | Тип файла
Picture format: 图片格式 | 그림 형식 | Format d'image | Формат изображения
Warnings: 提醒 | 경고 | Avertissements | Предупреждения
History: 历史记录 | 기록 | Historique | История
Size: 大小 | 크기 | Taille | Размер
Style: 样式 | 스타일 | Style | Стиль
Formats: 格式 | 형식 | Formats | Форматы
Shortcuts: 快捷键 | 단축키 | Raccourcis | Сочетания клавиш
Performance: 性能 | 성능 | Performances | Производительность
Preset: 预设 | 사전 설정 | Préréglage | Набор
Screen updates: 屏幕刷新 | 화면 갱신 | Rafraîchissement | Обновление экрана
Thin out very long scans on screen: 精简显示超长扫描 | 긴 스캔 간략히 표시 | Alléger l'affichage des longs balayages | Прореживать длинные сканы на экране
Raw data log: 原始数据日志 | 원시 데이터 기록 | Journal des données brutes | Журнал исходных данных
Record everything the device sends: 记录设备发送的全部内容 | 장치가 보낸 모든 내용 기록 | Enregistrer tout ce que l'appareil envoie | Записывать всё от устройства
Add the time to each line: 每行添加时间 | 각 줄에 시간 추가 | Ajouter l'heure à chaque ligne | Добавлять время к строкам
Delete logs older than: 删除早于此时间的日志 | 이보다 오래된 기록 삭제 | Supprimer les journaux de plus de | Удалять журналы старше
Open log folder: 打开日志文件夹 | 기록 폴더 열기 | Ouvrir le dossier | Открыть папку журналов
App log: 应用日志 | 앱 로그 | Journal de l'application | Журнал приложения
About: 关于 | 정보 | À propos | О программе
Application: 应用程序 | 애플리케이션 | Application | Приложение
System: 系统 | 시스템 | Système | Система
Libraries: 库 | 라이브러리 | Bibliothèques | Библиотеки
Support: 支持 | 지원 | Assistance | Поддержка
Updates: 更新 | 업데이트 | Mises à jour | Обновления
Contact Support: 联系支持 | 지원 문의 | Contacter l'assistance | Написать в поддержку
Report Bug: 报告问题 | 버그 신고 | Signaler un bogue | Сообщить об ошибке
Copy system information: 复制系统信息 | 시스템 정보 복사 | Copier les informations système | Копировать сведения о системе
Connect / disconnect: 连接 / 断开 | 연결 / 해제 | Connecter / déconnecter | Подключить / отключить
Refresh ports: 刷新端口 | 포트 새로 고침 | Actualiser les ports | Обновить порты
Stop scan: 停止扫描 | 스캔 중지 | Arrêter le balayage | Остановить сканирование
Clear graph: 清除图表 | 그래프 지우기 | Effacer le graphique | Очистить график
Zoom / reset view: 缩放 / 重置视图 | 확대 / 보기 초기화 | Zoom / vue initiale | Масштаб / сброс вида
Set reference: 设置参比 | 기준 설정 | Définir la référence | Задать эталон
Show or hide absorbance: 显示或隐藏吸光度 | 흡광도 표시 또는 숨기기 | Afficher ou masquer l'absorbance | Показать или скрыть поглощение
Save now: 立即保存 | 지금 저장 | Enregistrer maintenant | Сохранить сейчас
Export CSV: 导出 CSV | CSV 내보내기 | Exporter en CSV | Экспорт CSV
Export graph: 导出图表 | 그래프 내보내기 | Exporter le graphique | Экспорт графика
Export report: 导出报告 | 보고서 내보내기 | Exporter le rapport | Экспорт отчёта
Export screenshot: 导出截图 | 화면 내보내기 | Exporter la capture d'écran | Экспорт снимка экрана
Switch dark / light: 切换深色 / 浅色 | 어두운 / 밝은 테마 전환 | Basculer sombre / clair | Тёмная / светлая тема
Full screen: 全屏 | 전체 화면 | Plein écran | Полный экран
Open settings: 打开设置 | 설정 열기 | Ouvrir les réglages | Открыть настройки
Exit: 退出 | 종료 | Quitter | Выход
"""
_TRANSLATIONS = {line.split(": ", 1)[0]: line.split(": ", 1)[1].split(" | ")
                 for line in _TABLE.strip().splitlines()}
_language = "English"


def set_language(name):
    global _language
    _language = name if name in LANGUAGES else "English"


def tr(text):
    """The text in the chosen language, or unchanged if there is no translation."""
    if _language == "English" or text not in _TRANSLATIONS:
        return text
    return _TRANSLATIONS[text][LANGUAGES.index(_language) - 1]


class Region:
    def __init__(self, numbers="Plain (1234.56)", date="YYYY-MM-DD", time="24-hour"):
        self._numbers, self._date, self._time = numbers, date, time

    def number(self, value, decimals):
        if self._numbers == "System":
            return QLocale.system().toString(float(value), "f", decimals)
        group, point = NUMBERS.get(self._numbers, ("", "."))
        return f"{value:,.{decimals}f}".replace(",", "\0").replace(".", point).replace("\0", group)

    def date(self, when):
        if self._date in DATES:
            return when.strftime(DATES[self._date])
        return QLocale.system().toString(when.date(), QLocale.ShortFormat)

    def time(self, when):
        if self._time in TIMES:
            return when.strftime(TIMES[self._time])
        return QLocale.system().toString(when.time(), QLocale.ShortFormat)

    def date_time(self, when):
        return f"{self.date(when)} {self.time(when)}"
