"""
Đa ngôn ngữ cho giao diện (vi gốc · en · zh · th · ru).

Cách hoạt động: bọc các widget CustomTkinter và messagebox để tra chuỗi tiếng Việt
trong bảng T. Thiếu bản zh/th/ru thì dùng tiếng Anh; thiếu cả hai thì giữ tiếng Việt.
Thêm/sửa bản dịch: T["chuỗi tiếng Việt"] = (en, zh, th, ru). Đổi ngôn ngữ cần mở lại app.
"""
import os, re, functools

LANGS = {"vi": "Tiếng Việt", "en": "English", "zh": "中文", "th": "ไทย", "ru": "Русский"}
_FILE = os.path.join(os.path.expanduser("~"), ".kudenkudo_ui_lang")


def load_lang() -> str:
    try:
        with open(_FILE, encoding="utf-8") as f:
            code = f.read().strip()
        return code if code in LANGS else "vi"
    except OSError:
        return "vi"


def save_lang(code: str) -> None:
    with open(_FILE, "w", encoding="utf-8") as f:
        f.write(code)


LANG = load_lang()

# chuỗi tiếng Việt: (en, zh, th, ru)
T = {
    '(tự động nếu để trống)': ('(auto if left empty)', '（留空则自动）', '(เว้นว่างเพื่อตั้งอัตโนมัติ)', '(пусто = авто)'),
    '⬆  Xuất': ('⬆  Export', '⬆  导出', '⬆  ส่งออก', '⬆  Экспорт'),
    '⬇️ Download': ('⬇️ Download', '⬇️ 下载', '⬇️ ดาวน์โหลด', '⬇️ Загрузка'),
    '⬇️ TẢI VIDEO': ('⬇️ DOWNLOAD VIDEO', '⬇️ 下载视频', '⬇️ ดาวน์โหลดวิดีโอ', '⬇️ СКАЧАТЬ ВИДЕО'),
    'VIDEO GỐC': ('SOURCE VIDEO', '原视频', 'วิดีโอต้นฉบับ', 'ИСХОДНОЕ ВИДЕО'),
    'Ngôn ngữ gốc:': ('Source language:', '源语言：', 'ภาษาต้นฉบับ:', 'Язык оригинала:'),
    'Whisper model:': ('Whisper model:', 'Whisper 模型：', 'โมเดล Whisper:', 'Модель Whisper:'),
    'Engine STT:': ('STT engine:', '语音识别引擎：', 'เอนจิน STT:', 'Движок STT:'),
    'Gợi ý ngữ cảnh (tên riêng, thuật ngữ — tuỳ chọn):': ('Context hints (names, terms — optional):', '上下文提示（人名、术语，可选）：', 'คำใบ้บริบท (ชื่อ, ศัพท์ — ไม่บังคับ):', 'Подсказки (имена, термины — необязательно):'),
    'Viết hoa đầu dòng': ('Capitalize each line', '每行首字母大写', 'ขึ้นต้นบรรทัดด้วยตัวใหญ่', 'Заглавная буква в начале строки'),
    '✨  DỊCH THUẬT': ('✨  TRANSLATION', '✨  翻译', '✨  การแปล', '✨  ПЕРЕВОД'),
    'Engine:': ('Engine:', '引擎：', 'เอนจิน:', 'Движок:'),
    'Key cho engine...': ('Engine key...', '引擎密钥…', 'คีย์ของเอนจิน...', 'Ключ движка...'),
    '🎙  VOICE & XUẤT': ('🎙  VOICE & EXPORT', '🎙  配音与导出', '🎙  เสียงและส่งออก', '🎙  ОЗВУЧКА И ЭКСПОРТ'),
    'Giọng / Voice ID:': ('Voice / Voice ID:', '音色 / Voice ID：', 'เสียง / Voice ID:', 'Голос / Voice ID:'),
    'Tốc độ / Length:': ('Speed / Length:', '语速 / 长度：', 'ความเร็ว / ความยาว:', 'Скорость / длина:'),
    '📝 STYLE PHỤ ĐỀ & RENDER': ('📝 SUBTITLE STYLE & RENDER', '📝 字幕样式与渲染', '📝 สไตล์ซับและเรนเดอร์', '📝 СТИЛЬ СУБТИТРОВ И РЕНДЕР'),
    'Giữ âm gốc': ('Keep original audio', '保留原声', 'คงเสียงเดิม', 'Сохранить ориг. звук'),
    'Giữ tỉ lệ gốc (không 9:16)': ('Keep original ratio (no 9:16)', '保持原比例（不转 9:16）', 'คงอัตราส่วนเดิม (ไม่ใช่ 9:16)', 'Исходные пропорции (не 9:16)'),
    '🎵 1-Click Tách lời gốc, giữ BGM & SFX (Demucs)': ('🎵 1-click remove voice, keep BGM & SFX (Demucs)', '🎵 一键去人声，保留配乐和音效 (Demucs)', '🎵 คลิกเดียวตัดเสียงพูด คง BGM และ SFX (Demucs)', '🎵 Убрать голос в 1 клик, оставить музыку и SFX (Demucs)'),
    '✨ Tự tạo Title/Caption/Hashtag & Ảnh bìa sau khi xong': ('✨ Generate title/caption/hashtags & cover when done', '✨ 完成后自动生成标题/文案/话题标签和封面', '✨ สร้างชื่อ/แคปชัน/แฮชแท็กและปกเมื่อเสร็จ', '✨ Создать заголовок, подпись, хэштеги и обложку'),
    '🚀  BẮT ĐẦU  (4 bước tự động)': ('🚀  START  (4 automatic steps)', '🚀  开始（自动 4 步）', '🚀  เริ่ม (4 ขั้นตอนอัตโนมัติ)', '🚀  СТАРТ (4 шага автоматически)'),
    '⛔ Dừng': ('⛔ Stop', '⛔ 停止', '⛔ หยุด', '⛔ Стоп'),
    '🎤 Bước 1 · STT': ('🎤 Step 1 · STT', '🎤 第 1 步 · 语音识别', '🎤 ขั้นที่ 1 · STT', '🎤 Шаг 1 · STT'),
    '📹 VIDEO ĐẦU VÀO': ('📹 INPUT VIDEO', '📹 输入视频', '📹 วิดีโอนำเข้า', '📹 ВХОДНОЕ ВИДЕО'),
    'Cài đặt Whisper': ('Whisper settings', 'Whisper 设置', 'ตั้งค่า Whisper', 'Настройки Whisper'),
    '🎙 Lọc tạp âm & Chuẩn hoá giọng nói (FFmpeg)': ('🎙 Denoise & normalize voice (FFmpeg)', '🎙 降噪并归一化人声 (FFmpeg)', '🎙 ลดเสียงรบกวนและปรับระดับเสียง (FFmpeg)', '🎙 Шумоподавление и нормализация (FFmpeg)'),
    '✂️ Tách câu thông minh theo dấu câu/từ': ('✂️ Smart sentence splitting', '✂️ 智能断句', '✂️ ตัดประโยคอัจฉริยะ', '✂️ Умная разбивка на фразы'),
    '🔗 Giữ ngữ cảnh câu trước': ('🔗 Keep previous context', '🔗 保留上文语境', '🔗 ใช้บริบทประโยคก่อน', '🔗 Учитывать предыдущую фразу'),
    '✨ AI hậu kiểm chính tả & đồng âm': ('✨ AI spelling & homophone check', '✨ AI 校对错别字与同音字', '✨ AI ตรวจสะกดและคำพ้องเสียง', '✨ ИИ-проверка орфографии и омофонов'),
    '🎤  Chạy STT — Trích xuất phụ đề': ('🎤  Run STT — extract subtitles', '🎤  开始识别 — 提取字幕', '🎤  เริ่ม STT — ดึงคำบรรยาย', '🎤  Запустить STT — извлечь субтитры'),
    '✨ Bước 2 · Dịch': ('✨ Step 2 · Translate', '✨ 第 2 步 · 翻译', '✨ ขั้นที่ 2 · แปล', '✨ Шаг 2 · Перевод'),
    '📄 SRT ĐẦU VÀO': ('📄 INPUT SRT', '📄 输入 SRT', '📄 SRT นำเข้า', '📄 ВХОДНОЙ SRT'),
    'Cài đặt Dịch thuật': ('Translation settings', '翻译设置', 'ตั้งค่าการแปล', 'Настройки перевода'),
    'Key cho engine (để trống nếu offline/free)…': ('Engine key (empty if offline/free)…', '引擎密钥（离线/免费可留空）…', 'คีย์เอนจิน (เว้นว่างถ้าออฟไลน์/ฟรี)…', 'Ключ движка (пусто, если офлайн/бесплатно)…'),
    '✨  Chạy Dịch thuật (Gemini / Google Translate)': ('✨  Run translation (Gemini / Google Translate)', '✨  开始翻译 (Gemini / Google 翻译)', '✨  เริ่มแปล (Gemini / Google Translate)', '✨  Перевести (Gemini / Google Translate)'),
    '🎙 Bước 3 · Voice': ('🎙 Step 3 · Voice', '🎙 第 3 步 · 配音', '🎙 ขั้นที่ 3 · เสียง', '🎙 Шаг 3 · Озвучка'),
    '🖥 Server Local': ('🖥 Local server', '🖥 本地服务器', '🖥 เซิร์ฟเวอร์ในเครื่อง', '🖥 Локальный сервер'),
    'Cài đặt TTS Engine': ('TTS engine settings', 'TTS 引擎设置', 'ตั้งค่าเอนจิน TTS', 'Настройки TTS'),
    'Key hoặc URL/path': ('Key or URL/path', '密钥或网址/路径', 'คีย์ หรือ URL/พาธ', 'Ключ или URL/путь'),
    '🎭 Detect đa giọng': ('🎭 Multi-voice detect', '🎭 多角色检测', '🎭 ตรวจหลายเสียง', '🎭 Поиск голосов'),
    '🎭 Gán giọng theo nhân vật': ('🎭 Assign voices to characters', '🎭 按角色分配音色', '🎭 กำหนดเสียงตามตัวละคร', '🎭 Голоса по персонажам'),
    '🔍 Detect nhân vật từ SRT': ('🔍 Detect characters from SRT', '🔍 从 SRT 识别角色', '🔍 ตรวจหาตัวละครจาก SRT', '🔍 Найти персонажей в SRT'),
    'Đường dẫn file .onnx  (vd: vi_VN-vais1000-medium.onnx)': ('Path to .onnx file  (e.g. vi_VN-vais1000-medium.onnx)',),
    '🌐 OmniVoice — Server / Cloud': ('🌐 OmniVoice — Server / Cloud',),
    'API key (nếu có)': ('API key (if any)', 'API 密钥（如有）', 'API key (ถ้ามี)', 'API-ключ (если есть)'),
    'File audio mẫu để clone giọng (tuỳ chọn)': ('Sample audio for voice cloning (optional)', '克隆音色的示例音频（可选）', 'ไฟล์เสียงตัวอย่างสำหรับโคลน (ไม่บังคับ)', 'Образец для клонирования голоса (необязательно)'),
    '🎭 Đa giọng theo nhân vật (tùy chọn)': ('🎭 Multiple voices by character (optional)',),
    '🎚️ Voice Settings': ('🎚️ Voice settings',),
    '🇻🇳 Vbee TTS — App-Id & Token': ('🇻🇳 Vbee TTS — App-Id & Token',),
    'Lấy tại studio.vbee.vn/apps': ('Get it at studio.vbee.vn/apps',),
    "Realtime: nhanh, chỉ giọng Ngọc Huyền. Batch: chọn giọng ở ô 'Giọng/ID' phía trên (nhiều giọng hơn), chậm hơn vì phải chờ xử lý ~vài giây/đoạn.": ("Realtime: fast, Ngọc Huyền voice only. Batch: pick a voice in 'Voice/ID' above (more voices), slower: a few seconds per segment.",),
    '🎙  Chạy Voiceover — Tạo giọng AI': ('🎙  Run voiceover — generate AI voice', '🎙  开始配音 — 生成 AI 语音', '🎙  เริ่มพากย์ — สร้างเสียง AI', '🎙  Озвучить — создать ИИ-голос'),
    '📖 Đọc Story': ('📖 Read story', '📖 朗读故事', '📖 อ่านเรื่อง', '📖 Чтение историй'),
    '0 ký tự': ('0 characters', '0 个字符', '0 อักขระ', '0 символов'),
    '📤 Đầu ra': ('📤 Output', '📤 输出', '📤 ผลลัพธ์', '📤 Вывод'),
    '🎙 Cài đặt TTS': ('🎙 TTS settings', '🎙 TTS 设置', '🎙 ตั้งค่า TTS', '🎙 Настройки TTS'),
    '📖  Đọc Story — Tạo audio': ('📖  Read story — create audio', '📖  朗读故事 — 生成音频', '📖  อ่านเรื่อง — สร้างเสียง', '📖  Прочитать — создать аудио'),
    '🎬 Bước 4 · Render & Timeline': ('🎬 Step 4 · Render & Timeline', '🎬 第 4 步 · 渲染与时间轴', '🎬 ขั้นที่ 4 · เรนเดอร์และไทม์ไลน์', '🎬 Шаг 4 · Рендер и таймлайн'),
    '(click clip phụ đề hoặc playhead)': ('(click a subtitle clip or the playhead)',),
    '🎤 Karaoke (tô màu từng từ theo giọng đọc)': ('🎤 Karaoke (highlight words as they are read)',),
    '🎨 Nền cho chữ (hộp màu phía sau phụ đề)': ('🎨 Text background (box behind subtitles)',),
    '🔊 ÂM LƯỢNG VIDEO & VOICE': ('🔊 VIDEO & VOICE VOLUME', '🔊 视频与配音音量', '🔊 ระดับเสียงวิดีโอและเสียงพากย์', '🔊 ГРОМКОСТЬ ВИДЕО И ГОЛОСА'),
    'Giữ âm gốc của video khi xuất': ("Keep the video's original audio on export", '导出时保留视频原声', 'คงเสียงเดิมของวิดีโอเมื่อส่งออก', 'Сохранить звук видео при экспорте'),
    '🖼 LOGO & NỀN': ('🖼 LOGO & BACKGROUND', '🖼 Logo 与背景', '🖼 โลโก้และพื้นหลัง', '🖼 ЛОГОТИП И ФОН'),
    '✂️ Tự động cắt video khớp độ dài audio TTS': ('✂️ Auto-trim video to TTS audio length', '✂️ 按配音长度自动裁剪视频', '✂️ ตัดวิดีโอตามความยาวเสียง TTS', '✂️ Обрезать видео по длине озвучки'),
    'Giữ nguyên tỉ lệ gốc (không chuyển 9:16)': ('Keep original ratio (no 9:16 conversion)', '保持原始比例（不转 9:16）', 'คงอัตราส่วนเดิม (ไม่แปลงเป็น 9:16)', 'Не конвертировать в 9:16'),
    '🎵 Tách vocal trước khi mix (Demucs — cần pip install demucs)': ('🎵 Separate vocals before mixing (Demucs — needs pip install demucs)',),
    '✍️ WATERMARK CHỮ': ('✍️ TEXT WATERMARK', '✍️ 文字水印', '✍️ ลายน้ำข้อความ', '✍️ ТЕКСТОВЫЙ ВОДЯНОЙ ЗНАК'),
    'Để trống = không chèn watermark (vd: @kudenkudo.tiktok)': ('Empty = no watermark (e.g. @kudenkudo.tiktok)',),
    '(tự dò Arial hệ thống)': ('(auto-detect system Arial)',),
    'Nền mờ': ('Blurred background', '模糊背景', 'พื้นหลังเบลอ', 'Размытый фон'),
    '🔤 CHỮ OVERLAY': ('🔤 TEXT OVERLAY', '🔤 叠加文字', '🔤 ข้อความซ้อน', '🔤 НАЛОЖЕННЫЙ ТЕКСТ'),
    'Chọn clip Video / B-roll để ghép': ('Choose a video / B-roll clip to join',),
    '🖼️ Ảnh → Video': ('🖼️ Images → Video', '🖼️ 图片 → 视频', '🖼️ รูป → วิดีโอ', '🖼️ Фото → Видео'),
    '🎵 Audio & Phụ đề': ('🎵 Audio & subtitles', '🎵 音频与字幕', '🎵 เสียงและคำบรรยาย', '🎵 Аудио и субтитры'),
    '🎨 Hiệu ứng & Đầu ra': ('🎨 Effects & output', '🎨 特效与输出', '🎨 เอฟเฟกต์และผลลัพธ์', '🎨 Эффекты и вывод'),
    '📝 Style phụ đề': ('📝 Subtitle style', '📝 字幕样式', '📝 สไตล์คำบรรยาย', '📝 Стиль субтитров'),
    '🖼️  Dựng Video từ Ảnh': ('🖼️  Build video from images', '🖼️  用图片生成视频', '🖼️  สร้างวิดีโอจากรูป', '🖼️  Собрать видео из фото'),
    '📽️ Story → Video': ('📽️ Story → Video', '📽️ 故事 → 视频', '📽️ เรื่อง → วิดีโอ', '📽️ История → Видео'),
    '① Nhập nội dung (text/story)': ('① Enter content (text/story)', '① 输入内容（文本/故事）', '① ใส่เนื้อหา (ข้อความ/เรื่อง)', '① Введите текст/историю'),
    '② Chọn giọng đọc (TTS)': ('② Choose a voice (TTS)', '② 选择音色 (TTS)', '② เลือกเสียง (TTS)', '② Выберите голос (TTS)'),
    '③ Ảnh + Xuất video': ('③ Images + export video', '③ 图片 + 导出视频', '③ รูปภาพ + ส่งออกวิดีโอ', '③ Фото + экспорт видео'),
    '📽️  Xuất Video (Voice + Ảnh + Phụ đề)': ('📽️  Export video (voice + images + subtitles)', '📽️  导出视频（配音+图片+字幕）', '📽️  ส่งออกวิดีโอ (เสียง + รูป + ซับ)', '📽️  Экспорт видео (голос + фото + субтитры)'),
    '✂️ Cắt Short': ('✂️ Auto Shorts', '✂️ 剪短视频', '✂️ ตัดคลิปสั้น', '✂️ Нарезка Shorts'),
    'VIDEO DÀI': ('LONG VIDEO', '长视频', 'วิดีโอยาว', 'ДЛИННОЕ ВИДЕО'),
    'Render 9:16 + Phụ đề (theo Style hiện tại)': ('Render 9:16 + subtitles (current style)', '渲染 9:16 + 字幕（当前样式）', 'เรนเดอร์ 9:16 + ซับ (สไตล์ปัจจุบัน)', 'Рендер 9:16 + субтитры (текущий стиль)'),
    '🔍 1. Phân tích & Chọn cao trào': ('🔍 1. Analyze & pick highlights', '🔍 1. 分析并挑选高光', '🔍 1. วิเคราะห์และเลือกไฮไลต์', '🔍 1. Найти лучшие моменты'),
    '✂️ 2. Cắt các đoạn đã chọn': ('✂️ 2. Cut selected segments', '✂️ 2. 剪切所选片段', '✂️ 2. ตัดช่วงที่เลือก', '✂️ 2. Вырезать выбранное'),
    '🚀 Tự động Phân tích & Cắt tất cả (1-Click)': ('🚀 Analyze & cut all (1-click)', '🚀 一键分析并全部剪切', '🚀 วิเคราะห์และตัดทั้งหมด (คลิกเดียว)', '🚀 Анализ и нарезка в 1 клик'),
    '📋 DANH SÁCH ĐOẠN CAO TRÀO AI CHỌN': ('📋 HIGHLIGHTS PICKED BY AI', '📋 AI 挑选的高光片段', '📋 ช่วงไฮไลต์ที่ AI เลือก', '📋 МОМЕНТЫ, ВЫБРАННЫЕ ИИ'),
    '📜 NHẬT KÝ XỬ LÝ': ('📜 PROCESSING LOG', '📜 处理日志', '📜 บันทึกการทำงาน', '📜 ЖУРНАЛ'),
    '🏷️ AI SEO & Bìa': ('🏷️ AI SEO & Cover', '🏷️ AI SEO 与封面', '🏷️ AI SEO และปก', '🏷️ AI SEO и обложка'),
    '✨ Tạo Title, Caption, Hashtag & Ảnh bìa': ('✨ Create title, caption, hashtags & cover', '✨ 生成标题、文案、话题标签和封面', '✨ สร้างชื่อ แคปชัน แฮชแท็ก และปก', '✨ Создать заголовок, подпись, хэштеги и обложку'),
    '🖼 ẢNH BÌA (THUMBNAIL)': ('🖼 COVER (THUMBNAIL)', '🖼 封面图', '🖼 ภาพปก', '🖼 ОБЛОЖКА'),
    '(Chưa có ảnh bìa)': ('(No cover yet)', '（暂无封面）', '(ยังไม่มีภาพปก)', '(Обложки пока нет)'),
    '⏳ Đang tạo...': ('⏳ Creating...', '⏳ 生成中…', '⏳ กำลังสร้าง...', '⏳ Создание...'),
    'Đã copy': ('Copied', '已复制', 'คัดลอกแล้ว', 'Скопировано'),
    'Đã copy toàn bộ Title, Caption & Hashtags vào Clipboard!': ('Title, caption & hashtags copied to clipboard!',),
    '✨ Tự động tạo Title, Caption, Hashtag & Ảnh bìa cho mỗi video xong': ('✨ Auto-create title, caption, hashtags & cover for each video',),
    'ĐƯỜNG DẪN': ('PATHS', '路径', 'ที่อยู่ไฟล์', 'ПУТИ'),
    'THƯ MỤC XUẤT': ('OUTPUT FOLDER', '输出文件夹', 'โฟลเดอร์ผลลัพธ์', 'ПАПКА ВЫВОДА'),
    '(cùng thư mục video)': ('(same folder as video)', '（与视频相同的文件夹）', '(โฟลเดอร์เดียวกับวิดีโอ)', '(папка с видео)'),
    'CHẤT LƯỢNG': ('QUALITY', '画质', 'คุณภาพ', 'КАЧЕСТВО'),
    '🚀 Encode bằng GPU (NVIDIA NVENC) thay vì CPU': ('🚀 Encode on GPU (NVIDIA NVENC) instead of CPU', '🚀 使用 GPU (NVENC) 编码', '🚀 เข้ารหัสด้วย GPU (NVENC) แทน CPU', '🚀 Кодировать на GPU (NVENC)'),
    'Kiểm tra GPU': ('Check GPU', '检测 GPU', 'ตรวจสอบ GPU', 'Проверить GPU'),
    'KIỂM TRA': ('CHECK', '检查', 'ตรวจสอบ', 'ПРОВЕРКА'),
    'BANNER TÀI TRỢ': ('SPONSOR BANNER', '赞助横幅', 'แบนเนอร์ผู้สนับสนุน', 'БАННЕР СПОНСОРА'),
    'Chọn thư mục chứa file audio/video đã xuất để dọn segment cũ': ('Choose the folder with exported audio/video to clean old segments',),
    'Quét thư mục con?': ('Scan subfolders?',),
    'Quét luôn TẤT CẢ thư mục con bên trong (recursive)?\n\nCó: tìm khắp mọi cấp thư mục con — kỹ hơn nhưng có thể chậm nếu thư mục lớn.\nKhông: chỉ tìm thư mục *_segments nằm trực tiếp trong thư mục đã chọn.': ('Also scan ALL subfolders (recursive)?\n\nYes: search every level — thorough but may be slow.\nNo: only *_segments folders directly inside the chosen folder.',),
    'Quét thư mục': ('Scan folder',),
    '⏳ ĐANG XỬ LÝ…': ('⏳ PROCESSING…', '⏳ 处理中…', '⏳ กำลังประมวลผล…', '⏳ ОБРАБОТКА…'),
    'Profile Kênh': ('Channel profile',),
    'Nhập tên Profile Kênh (vd: Kênh Review, Kênh Tin Tức):': ('Channel profile name (e.g. Reviews, News):',),
    'Lưu Profile Kênh': ('Save channel profile',),
    'Đang kiểm tra...': ('Checking...', '检查中…', 'กำลังตรวจสอบ...', 'Проверка...'),
    'ℹ️ Về Tool': ('ℹ️ About', 'ℹ️ 关于', 'ℹ️ เกี่ยวกับ', 'ℹ️ О программе'),
    'xoá': ('delete', '删除', 'ลบ', 'удалить'),
    'Thiếu': ('Missing', '缺少信息', 'ข้อมูลไม่ครบ', 'Не хватает данных'),
    'Nhập link video!': ('Enter a video link!', '请输入视频链接！', 'ใส่ลิงก์วิดีโอ!', 'Введите ссылку на видео!'),
    'Lỗi': ('Error', '错误', 'ข้อผิดพลาด', 'Ошибка'),
    'Thiếu module step_story_reader.py — không đọc được file.': ('Module step_story_reader.py is missing — cannot read the file.',),
    'Thiếu module step_story_reader.py.': ('Module step_story_reader.py is missing.',),
    'Dán văn bản hoặc tải file trước!': ('Paste text or load a file first!',),
    'Chọn file SFX': ('Choose SFX file',),
    'Lưu SRT đã chỉnh từ Timeline': ('Save the SRT edited in the Timeline',),
    'Không tìm thấy': ('Not found', '未找到', 'ไม่พบ', 'Не найдено'),
    'Chưa có video output để phát — dựng video trước đã.': ('No output video to play yet — render one first.',),
    'Thiếu module step_image_render.py.': ('Module step_image_render.py is missing.',),
    'Thêm ít nhất 1 ảnh trước!': ('Add at least 1 image first!', '请先添加至少 1 张图片！', 'เพิ่มรูปอย่างน้อย 1 รูปก่อน!', 'Сначала добавьте хотя бы 1 фото!'),
    'Cần chọn file Audio, hoặc nhập Thời lượng cố định > 0 nếu muốn video câm.': ('Choose an audio file, or set a fixed duration > 0 for a silent video.',),
    'Thiếu module step_story_video.py.': ('Module step_story_video.py is missing.',),
    'Nhập nội dung text/story trước!': ('Enter the text/story first!', '请先输入内容！', 'ใส่เนื้อหาก่อน!', 'Сначала введите текст!'),
    'Chọn Video dài hợp lệ trước!': ('Choose a valid long video first!', '请先选择有效的长视频！', 'เลือกวิดีโอยาวที่ถูกต้องก่อน!', 'Выберите длинное видео!'),
    'Chọn Video dài trước!': ('Choose a long video first!', '请先选择长视频！', 'เลือกวิดีโอยาวก่อน!', 'Выберите длинное видео!'),
    'Chưa chọn': ('Nothing selected', '未选择', 'ยังไม่ได้เลือก', 'Ничего не выбрано'),
    'Hãy tích chọn ít nhất 1 đoạn cao trào!': ('Tick at least 1 highlight segment!', '请至少勾选 1 个片段！', 'เลือกอย่างน้อย 1 ช่วง!', 'Отметьте хотя бы 1 фрагмент!'),
    'Chọn Video trước!': ('Choose a video first!', '请先选择视频！', 'เลือกวิดีโอก่อน!', 'Сначала выберите видео!'),
    'Chọn video trước!': ('Choose a video first!', '请先选择视频！', 'เลือกวิดีโอก่อน!', 'Сначала выберите видео!'),
    'Chọn file SRT trước!': ('Choose an SRT file first!', '请先选择 SRT 文件！', 'เลือกไฟล์ SRT ก่อน!', 'Сначала выберите SRT!'),
    'Thiếu SRT': ('Missing SRT', '缺少 SRT', 'ไม่มี SRT', 'Нет SRT'),
    'Vui lòng chọn file SRT đầu vào trước khi Detect đa giọng.': ('Choose an input SRT before detecting voices.',),
    'ref audio (clone giọng, bỏ trống = dùng preset)': ('ref audio (voice clone, empty = preset)',),
    'Xác nhận': ('Confirm', '确认', 'ยืนยัน', 'Подтверждение'),
    'Xem trước': ('Preview', '预览', 'ดูตัวอย่าง', 'Предпросмотр'),
    'Chưa có video output để phát — render trước đã.': ('No output video to play yet — render first.',),
    'Queue trống!': ('The queue is empty!', '队列为空！', 'คิวว่าง!', 'Очередь пуста!'),
    'Chọn video!': ('Choose a video!', '请选择视频！', 'เลือกวิดีโอ!', 'Выберите видео!'),
    'Xoá Profile': ('Delete profile',),
    '✅ Đã lưu! (Khởi động lại app để áp dụng thay đổi banner)': ('✅ Saved! (Restart the app to apply the banner change)',),
    '✅ Đã lưu!': ('✅ Saved!', '✅ 已保存！', '✅ บันทึกแล้ว!', '✅ Сохранено!'),
    'Light': ('Light', '浅色', 'สว่าง', 'Светлая'),
    'Tải video từ TikTok / YouTube / Facebook / Douyin...': ('Download from TikTok / YouTube / Facebook / Douyin...', '从 TikTok / YouTube / Facebook / 抖音下载…', 'ดาวน์โหลดจาก TikTok / YouTube / Facebook / Douyin...', 'Скачать из TikTok / YouTube / Facebook / Douyin...'),
    '📺 Profile Kênh:': ('📺 Channel profile:', '📺 频道配置：', '📺 โปรไฟล์ช่อง:', '📺 Профиль канала:'),
    '⚡ Áp dụng 1-Click': ('⚡ Apply', '⚡ 一键应用', '⚡ ใช้ทันที', '⚡ Применить'),
    '💾 Lưu Profile': ('💾 Save profile', '💾 保存配置', '💾 บันทึกโปรไฟล์', '💾 Сохранить профиль'),
    '🗑 Xoá': ('🗑 Delete', '🗑 删除', '🗑 ลบ', '🗑 Удалить'),
    'Font:': ('Font:', '字体：', 'ฟอนต์:', 'Шрифт:'),
    'Cỡ:': ('Size:', '字号：', 'ขนาด:', 'Размер:'),
    'Vị trí:': ('Position:', '位置：', 'ตำแหน่ง:', 'Позиция:'),
    'Cách đáy:': ('From bottom:', '距底部：', 'ห่างจากขอบล่าง:', 'От низа:'),
    'Nền hex:': ('Background hex:', '背景色值：', 'สีพื้น (hex):', 'Цвет фона (hex):'),
    'Model:': ('Model:', '模型：', 'โมเดล:', 'Модель:'),
    'Trích xuất phụ đề từ video bằng Whisper AI.  Đầu ra: file .srt': ('Extract subtitles from video with Whisper AI.  Output: .srt',),
    '📄 SRT ĐẦU RA': ('📄 OUTPUT SRT', '📄 输出 SRT', '📄 SRT ผลลัพธ์', '📄 ВЫХОДНОЙ SRT'),
    '(tự động: <video>_raw.srt)': ('(auto: <video>_raw.srt)',),
    'HF token (QUAN, lần đầu):': ('HF token (QUAN, first time):',),
    'Ngôn ngữ:': ('Language:', '语言：', 'ภาษา:', 'Язык:'),
    'Gợi ý ngữ cảnh (tên riêng, thương hiệu, thuật ngữ hay gặp — tuỳ chọn):': ('Context hints (names, brands, common terms — optional):',),
    'Tối đa từ/dòng:': ('Max words/line:', '每行最多词数：', 'คำสูงสุด/บรรทัด:', 'Макс. слов в строке:'),
    'VAD khoảng lặng (ms):': ('VAD silence (ms):',),
    'Đệm giọng (ms):': ('Speech padding (ms):',),
    'Dịch file SRT sang Tiếng Việt — 6 engine: Gemini, Microsoft, DeepSeek, M2M100, Zipu, Google.': ('Translate SRT into Vietnamese — 6 engines: Gemini, Microsoft, DeepSeek, M2M100, Zipu, Google.',),
    '(tự động: <input>_vi.srt)': ('(auto: <input>_vi.srt)',),
    'Tạo giọng đọc AI (Edge-TTS) khớp timeline từ file SRT.  Đầu ra: .mp3': ('Generate AI voice (Edge-TTS) matched to the SRT timeline.  Output: .mp3',),
    '🎵 MP3 ĐẦU RA': ('🎵 OUTPUT MP3', '🎵 输出 MP3', '🎵 MP3 ผลลัพธ์', '🎵 ВЫХОДНОЙ MP3'),
    '⚙️ Tự động nếu trống': ('⚙️ Automatic if empty',),
    'Chạy trên:': ('Run on:', '运行设备：', 'ทำงานบน:', 'Запуск на:'),
    '🗑 Dọn cache & segment (server)': ('🗑 Clear cache & segments (server)',),
    '🗑 Dọn segment cũ (chọn thư mục)': ('🗑 Clean old segments (choose folder)',),
    'Nút trên: xóa cache/segment TRÊN SERVER. Nút dưới: xóa\nthư mục *_segments lưu CẠNH file audio đã xuất trên máy.': ('Top button: clears cache/segments ON THE SERVER. Bottom button: deletes\n*_segments folders saved NEXT TO exported audio on this PC.',),
    '⏩ Tự tăng tốc khớp khung thời gian': ('⏩ Auto speed-up to fit timing',),
    'Chỉ áp dụng cho OmniVoice, khi KHÔNG bật "Đọc nối tiếp".': ('OmniVoice only, when "continuous reading" is OFF.',),
    'Bật tự tăng tốc nếu audio dài hơn khung SRT': ('Speed up if audio is longer than the subtitle slot',),
    'Tăng tốc tối đa:': ('Max speed-up:',),
    'Vượt mức này giọng dễ méo — chỉ tăng tới đây rồi dừng, audio có thể lấn nhẹ dòng kế tiếp.': ('Beyond this the voice distorts — audio may slightly overlap the next line.',),
    'Giọng/ID:': ('Voice/ID:', '音色/ID：', 'เสียง/ID:', 'Голос/ID:'),
    '▶ Nghe thử': ('▶ Preview voice', '▶ 试听', '▶ ฟังตัวอย่าง', '▶ Прослушать'),
    '📋 Xem voice list': ('📋 Voice list', '📋 音色列表', '📋 รายการเสียง', '📋 Список голосов'),
    "Nhấn '🔍 Detect' sau khi chọn file SRT để tự nhận diện nhân vật.": ("Press '🔍 Detect' after choosing an SRT to find the characters.",),
    '💡 Model tiếng Việt: vào tab 🗂 Models → PIPER TTS → Tải về': ('💡 Vietnamese models: 🗂 Models tab → PIPER TTS → Download',),
    '🗂 Mở Models': ('🗂 Open Models',),
    '🔌 Kết nối': ('🔌 Connect', '🔌 连接', '🔌 เชื่อมต่อ', '🔌 Подключить'),
    'Giọng:': ('Voice:', '音色：', 'เสียง:', 'Голос:'),
    '▼ Cuộn xuống để xem thêm (Đa giọng theo nhân vật...)': ('▼ Scroll for more (voices by character...)',),
    'Dòng SRT dạng "Tên: lời thoại" sẽ tự đổi giọng theo nhân vật.\nNhấn \'Detect\' sau khi chọn file SRT ở trên.': ('SRT lines like "Name: dialogue" switch voice per character.\nPress \'Detect\' after choosing the SRT above.',),
    'Giọng nam mặc định:': ('Default male voice:', '默认男声：', 'เสียงชายเริ่มต้น:', 'Мужской голос по умолчанию:'),
    'Giọng nữ mặc định:': ('Default female voice:', '默认女声：', 'เสียงหญิงเริ่มต้น:', 'Женский голос по умолчанию:'),
    '💡 Cần chạy OmniVoice server cục bộ hoặc dùng API cloud.': ('💡 Requires a local OmniVoice server or a cloud API.',),
    '💡 Hiện chỉ ElevenLabs áp dụng đủ 3 giá trị này.': ('💡 Only ElevenLabs currently applies all 3 values.',),
    'Chế độ:': ('Mode:', '模式：', 'โหมด:', 'Режим:'),
    'Dán văn bản (truyện, kịch bản...) hoặc tải file .txt/.docx → TTS đọc thành audio.': ('Paste text (stories, scripts...) or load .txt/.docx → TTS reads it into audio.',),
    'VĂN BẢN': ('TEXT', '文本', 'ข้อความ', 'ТЕКСТ'),
    '📂 Tải file .txt/.docx': ('📂 Load .txt/.docx', '📂 载入 .txt/.docx', '📂 โหลด .txt/.docx', '📂 Открыть .txt/.docx'),
    'Thư mục:': ('Folder:', '文件夹：', 'โฟลเดอร์:', 'Папка:'),
    '⚙️ Tự động (thư mục tạm) nếu để trống': ('⚙️ Automatic (temp folder) if empty',),
    'Tên file:': ('File name:', '文件名：', 'ชื่อไฟล์:', 'Имя файла:'),
    'Xuất .wav (thay vì .mp3)': ('Export .wav (instead of .mp3)',),
    'Chia theo chương (mỗi chương 1 file)': ('Split by chapter (one file each)',),
    '  Đoạn tối đa:': ('  Max chunk:',),
    'ký tự': ('characters', '个字符', 'อักขระ', 'символов'),
    '🔗 Ghép tất cả chương thành 1 file': ('🔗 Merge all chapters into 1 file',),
    '   Giữ lại file từng chương sau khi ghép': ('   Keep chapter files after merging',),
    'Dùng chung engine với Bước 3 · Voice (server/API key đã cấu hình).': ('Uses the same engine as Step 3 · Voice (server/API key already set).',),
    '(đọc ~150 ký tự đầu văn bản)': ('(reads the first ~150 characters)',),
    '👁 XEM TRƯỚC': ('👁 PREVIEW', '👁 预览', '👁 ดูตัวอย่าง', '👁 ПРЕДПРОСМОТР'),
    '💡 Chọn "Tự do (kéo thả)" rồi kéo trực tiếp chữ phụ đề trên khung xem trước phía trên.': ('💡 Choose "free (drag)" then drag the subtitle in the preview above.',),
    'Màu đã đọc:': ('Read-word color:',),
    '💡 Chạy Whisper lần 2 trên audio giọng đọc để lấy đúng thời điểm từng từ — cộng thêm ~10-30s xử lý mỗi video. Cần có SRT + Voiceover.': ('💡 Runs Whisper again on the voice audio to time each word — adds ~10-30s per video. Needs SRT + voiceover.',),
    'Màu nền:': ('Background color:', '背景颜色：', 'สีพื้นหลัง:', 'Цвет фона:'),
    'Video (âm gốc)': ('Video (original audio)', '视频（原声）', 'วิดีโอ (เสียงเดิม)', 'Видео (ориг. звук)'),
    'Voice (lồng tiếng)': ('Voice (dub)', '配音', 'เสียงพากย์', 'Голос (дубляж)'),
    '💡 Kéo lên trên 100% để khuếch đại (tối đa 200%), hoặc bấm 🔊 để tắt tiếng nhanh.\nÂm lượng áp dụng chính xác khi bấm Xuất video (không bị tự giảm nhỏ khi trộn).': ('💡 Drag above 100% to amplify (max 200%), or press 🔊 to mute.\nVolume is applied exactly on export.',),
    'Hiệu ứng Logo:': ('Logo effect:',),
    '💡 "custom" = kéo trực tiếp khung logo trên khung xem trước phía trên.': ('💡 "custom" = drag the logo box in the preview above.',),
    '💡 Chỉ cắt bớt khi video dài hơn audio — không kéo dài nếu video ngắn hơn.': ('💡 Only trims when the video is longer than the audio — never extends it.',),
    'Màu:': ('Color:', '颜色：', 'สี:', 'Цвет:'),
    'Nhiều dòng chữ, mỗi dòng hiện đúng khoảng thời gian riêng\n(vd: intro, call-to-action giữa video...). Style dùng chung cho mọi dòng.': ('Multiple text lines, each shown in its own time range\n(intro, call-to-action...). One style for all.',),
    'Chuyển động:': ('Motion:', '动画：', 'การเคลื่อนไหว:', 'Движение:'),
    '➕ Thêm dòng chữ': ('➕ Add text line', '➕ 添加文字', '➕ เพิ่มข้อความ', '➕ Добавить строку'),
    '📂 Chọn file ngoài...': ('📂 Choose external file...',),
    'Đóng': ('Close', '关闭', 'ปิด', 'Закрыть'),
    'Dựng video từ 1 hoặc nhiều ảnh + audio (voiceover/Đọc Story) + phụ đề (tuỳ chọn).': ('Build a video from images + audio (voiceover/story) + optional subtitles.',),
    'ẢNH (1 hoặc nhiều)': ('IMAGES (1 or more)', '图片（1 张或多张）', 'รูปภาพ (1 รูปขึ้นไป)', 'ФОТО (одно или несколько)'),
    '➕ Thêm ảnh': ('➕ Add images', '➕ 添加图片', '➕ เพิ่มรูป', '➕ Добавить фото'),
    '❌ Xoá cuối': ('❌ Remove last', '❌ 删除最后一张', '❌ ลบรูปสุดท้าย', '❌ Убрать последнее'),
    '🗑 Xoá tất': ('🗑 Remove all', '🗑 全部删除', '🗑 ลบทั้งหมด', '🗑 Очистить'),
    'Chọn file .mp3/.wav (bắt buộc, hoặc để trống nếu dùng thời lượng cố định)': ('Choose .mp3/.wav (required unless using a fixed duration)',),
    '(Tuỳ chọn) — để trống nếu không cần phụ đề': ('(Optional) — empty if no subtitles needed',),
    'Thời lượng cố định (giây, chỉ dùng khi KHÔNG có audio):': ('Fixed duration (s, only when there is NO audio):',),
    'Khung ảnh:': ('Image frame:',),
    'Ken Burns (zoom/pan nhẹ, đỡ tĩnh nhàm)': ('Ken Burns (gentle zoom/pan)',),
    '↺ Khôi phục mặc định (theo Bước 4)': ('↺ Reset to defaults (from Step 4)',),
    'Logo/nền/bitrate vẫn dùng chung cấu hình đã đặt ở Bước 4 · Render.': ('Logo/background/bitrate use the Step 4 · Render settings.',),
    '⚙️ Cùng thư mục ảnh đầu tiên nếu để trống': ("⚙️ First image's folder if empty",),
    '3 bước gộp làm 1: Nhập nội dung → Chọn giọng đọc TTS → Xuất video (ảnh + voice + phụ đề).': ('3 steps in one: enter content → choose a voice → export video (images + voice + subtitles).',),
    '📂 Tải từ file': ('📂 Load from file', '📂 从文件载入', '📂 โหลดจากไฟล์', '📂 Из файла'),
    'Dùng chung engine với Dựng → Giọng (server/API key đã cấu hình).': ('Uses the same engine as Editor → Voice (server/API key already set).',),
    'Tối đa ký tự/dòng:': ('Max characters/line:',),
    'Lặng (ms):': ('Silence (ms):',),
    'Style phụ đề / logo / bitrate dùng chung cấu hình đã đặt ở Dựng → Dựng video.': ('Subtitle style / logo / bitrate use the Editor → Render settings.',),
    'Đưa video Podcast / Livestream / Review dài vào → Whisper nhận diện → AI chọn cao trào → Tự cắt nhiều clip 30–60s chuẩn 9:16 kèm phụ đề.': ('Add a long podcast / livestream / review → speech recognition → AI picks highlights → cuts 30–60s 9:16 clips with subtitles.',),
    'SRT có sẵn (tuỳ chọn):': ('Existing SRT (optional):',),
    'Để trống để tự chạy Whisper STT': ('Empty = run speech recognition automatically',),
    'Thư mục xuất:': ('Output folder:', '输出文件夹：', 'โฟลเดอร์ผลลัพธ์:', 'Папка вывода:'),
    '(Mặc định: <tên_video>_shorts/)': ('(Default: <video_name>_shorts/)',),
    'Số clip:': ('Number of clips:', '片段数量：', 'จำนวนคลิป:', 'Число клипов:'),
    'Độ dài (giây):': ('Length (s):', '时长（秒）：', 'ความยาว (วินาที):', 'Длина (сек):'),
    'AI chọn cao trào:': ('AI picks highlights:',),
    "(Chưa phân tích — bấm 'Phân tích & Chọn cao trào')": ("(Not analyzed yet — press 'Analyze & pick highlights')",),
    'Từ Video + Kịch bản/SRT → AI sinh Title + Caption + Hashtag tối ưu cho TikTok/Reels/Shorts & tự xuất Ảnh bìa từ frame đẹp nhất kèm chữ Hook.': ('Video + script/SRT → AI writes title, caption and hashtags for TikTok/Reels/Shorts and exports a cover from the best frame with hook text.',),
    'File SRT / Kịch bản:': ('SRT / script file:',),
    'Chọn file .srt hoặc .txt...': ('Choose .srt or .txt...',),
    'Hook Ảnh Bìa:': ('Cover hook:',),
    '🎨 Vẽ lại bìa': ('🎨 Redraw cover', '🎨 重新生成封面', '🎨 วาดปกใหม่', '🎨 Перерисовать'),
    '📋 Copy toàn bộ': ('📋 Copy all', '📋 复制全部', '📋 คัดลอกทั้งหมด', '📋 Копировать всё'),
    '📂 Mở thư mục': ('📂 Open folder', '📂 打开文件夹', '📂 เปิดโฟลเดอร์', '📂 Открыть папку'),
    'Chạy pipeline hàng loạt cho nhiều video liên tiếp — hỗ trợ 1-Click Profile Kênh & Demucs.': ('Run the pipeline on many videos in a row — 1-click channel profiles & Demucs.',),
    '➕ Thêm file': ('➕ Add files', '➕ 添加文件', '➕ เพิ่มไฟล์', '➕ Добавить файлы'),
    '📂 Quét thư mục': ('📂 Scan folder', '📂 扫描文件夹', '📂 สแกนโฟลเดอร์', '📂 Сканировать папку'),
    '🚀 Chạy Batch': ('🚀 Run batch', '🚀 开始批量处理', '🚀 เริ่มแบตช์', '🚀 Запустить пакет'),
    'Hiện banner ở thanh trên (click mở trang hỗ trợ)': ('Show banner in the top bar (click opens the support page)',),
    'Banner không thu thập dữ liệu, không theo dõi hành vi —\nchỉ là ảnh tĩnh dẫn đến trang hỗ trợ.': ('The banner collects no data and tracks nothing —\nit is just a static image linking to the support page.',),
    '💾  Lưu cấu hình': ('💾  Save settings', '💾  保存设置', '💾  บันทึกการตั้งค่า', '💾  Сохранить настройки'),
    'Gợi ý': ('Tip', '提示', 'คำแนะนำ', 'Подсказка'),
    'Đã mở bằng trình phát mặc định.\n\nCài VLC Media Player (videolan.org) để xem preview ngay trong app với Play/Pause/Seek, không cần mở app ngoài.': ('Opened with the default player.\n\nInstall VLC Media Player (videolan.org) to preview inside the app with Play/Pause/Seek.',),
    '🎉 Hoàn tất!': ('🎉 Done!', '🎉 完成！', '🎉 เสร็จแล้ว!', '🎉 Готово!'),
    'Nội dung:': ('Content:',),
    'Bắt đầu (s):': ('Start (s):', '开始（秒）：', 'เริ่ม (วินาที):', 'Начало (с):'),
    'Kết thúc (s):': ('End (s):', '结束（秒）：', 'สิ้นสุด (วินาที):', 'Конец (с):'),
    '⚠ Nội dung không được để trống.': ('⚠ Content cannot be empty.',),
    '⚠ Kết thúc phải sau bắt đầu.': ('⚠ End must be after start.',),
    'Huỷ': ('Cancel', '取消', 'ยกเลิก', 'Отмена'),
    '💾 Lưu': ('💾 Save', '💾 保存', '💾 บันทึก', '💾 Сохранить'),
    'Quản lý model OFFLINE — Whisper (STT) · Demucs (tách vocal) · Piper TTS · VieNeu-TTS · OmniVoice. Tải 1 lần, dùng mãi.': ('Manage OFFLINE models — Whisper · Demucs · Piper TTS · VieNeu-TTS · OmniVoice. Download once, use forever.',),
    '🔄 Làm mới': ('🔄 Refresh', '🔄 刷新', '🔄 รีเฟรช', '🔄 Обновить'),
    '📂 Mở thư mục cache': ('📂 Open cache folder',),
    '🎬  AI Dubbing · Phụ Đề · Lồng Tiếng · Render': ('🎬  AI Dubbing · Subtitles · Voiceover · Render',),
    '💖  ỦNG HỘ TÁC GIẢ (DONATE)': ('💖  SUPPORT THE AUTHOR (DONATE)', '💖  支持作者', '💖  สนับสนุนผู้พัฒนา', '💖  ПОДДЕРЖАТЬ АВТОРА'),
    'Bấm vào mã QR để phóng to khi quét': ('Click the QR code to enlarge',),
    'Tool hoàn toàn miễn phí! Nếu thấy hữu ích, bạn có thể mời KudenKudo một ly cà phê ☕ — cảm ơn bạn rất nhiều!': ('The tool is completely free! If you find it useful, you can buy KudenKudo a coffee ☕ — thank you!',),
    '📢  THÔNG TIN PHÂN PHỐI': ('📢  DISTRIBUTION INFO',),
    '🌐  THEO DÕI TÁC GIẢ': ('🌐  FOLLOW THE AUTHOR',),
    '👤  TÁC GIẢ': ('👤  AUTHOR', '👤  作者', '👤  ผู้พัฒนา', '👤  АВТОР'),
    'Phát triển độc lập — AI Video Dubbing Tools cho cộng đồng Việt': ('Independent development — AI video dubbing tools for the Vietnamese community',),
    '© 2025 Kudenkudo · Miễn phí · Không thương mại': ('© 2025 Kudenkudo · Free · Non-commercial',),
    'Thoát': ('Exit', '退出', 'ออก', 'Выход'),
    'Pipeline đang chạy. Vẫn thoát?': ('The pipeline is running. Exit anyway?', '流程正在运行，仍要退出吗？', 'กำลังประมวลผลอยู่ ยืนยันจะออก?', 'Идёт обработка. Всё равно выйти?'),
    '➕ Chèn': ('➕ Insert', '➕ 插入', '➕ แทรก', '➕ Вставить'),
    '▶ Nghe': ('▶ Play', '▶ 试听', '▶ ฟัง', '▶ Слушать'),
    'Không tìm thấy đoạn cao trào nào.': ('No highlight segments found.',),
    '(Chưa có dòng chữ nào)': ('(No text lines yet)',),
    '⚠ Thời gian phải là số.': ('⚠ Time must be a number.',),
    '🔍 Phóng to mã QR': ('🔍 Enlarge QR code',),
    '🔗 Mở': ('🔗 Open', '🔗 打开', '🔗 เปิด', '🔗 Открыть'),
    'Ảnh → Video': ('Images → Video', '图片→视频', 'รูป→วิดีโอ', 'Фото → Видео'),
    'Story → Video': ('Story → Video', '故事→视频', 'เรื่อง→วิดีโอ', 'История → Видео'),
    'Cắt Short': ('Shorts', '短视频', 'คลิปสั้น', 'Shorts'),
    'Bước 1': ('Step 1', '第 1 步', 'ขั้นที่ 1', 'Шаг 1'),
    'Bước 2': ('Step 2', '第 2 步', 'ขั้นที่ 2', 'Шаг 2'),
    'Bước 3': ('Step 3', '第 3 步', 'ขั้นที่ 3', 'Шаг 3'),
    'Detect đa giọng': ('Multi-voice detection',),
    'Đã dọn xong': ('Cleanup done', '清理完成', 'ล้างเสร็จแล้ว', 'Очистка завершена'),
    'Bước 4': ('Step 4', '第 4 步', 'ขั้นที่ 4', 'Шаг 4'),
    'Dang tai...': ('Downloading...', '下载中…', 'กำลังดาวน์โหลด...', 'Загрузка...'),
    'Xóa': ('Delete', '删除', 'ลบ', 'Удалить'),
    '(Chưa tìm thấy ảnh QR)': ('(QR image not found)',),
    'Lỗi đọc file': ('File read error',),
    'Đọc Story': ('Read story', '朗读故事', 'อ่านเรื่อง', 'Чтение историй'),
    'Không tạo được audio nào.': ('No audio was created.',),
    'Lỗi AI SEO': ('AI SEO error',),
    'Server đang bận': ('Server busy', '服务器忙', 'เซิร์ฟเวอร์ไม่ว่าง', 'Сервер занят'),
    'Chua tai': ('Not downloaded', '未下载', 'ยังไม่ดาวน์โหลด', 'Не скачано'),
    'Tai ve': ('Download', '下载', 'ดาวน์โหลด', 'Скачать'),
    'Xoa': ('Delete', '删除', 'ลบ', 'Удалить'),
    'Chọn file audio mẫu để Clone giọng (3-10s, ít nhạc nền)': ('Choose sample audio to clone (3-10s, little music)',),
    'Loi': ('Error', '错误', 'ข้อผิดพลาด', 'Ошибка'),
    'Tải về': ('Get', '下载', 'โหลด', 'Скачать'),
    'Tự động': ('Auto', '自动', 'อัตโนมัติ', 'Авто'),
    'Dịch': ('Translate', '翻译', 'แปล', 'Перевод'),
    'Giọng': ('Voice', '配音', 'เสียง', 'Голос'),
    'Đọc truyện': ('Story', '故事', 'อ่านเรื่อง', 'Истории'),
    'Dựng': ('Editor', '剪辑', 'ตัดต่อ', 'Монтаж'),
    'Ảnh': ('Images', '图片', 'รูปภาพ', 'Фото'),
    'Cài đặt': ('Settings', '设置', 'ตั้งค่า', 'Настройки'),
    'Về tool': ('About', '关于', 'เกี่ยวกับ', 'О программе'),
    '● Sẵn sàng': ('● Ready', '● 就绪', '● พร้อม', '● Готово'),
    '📂 Chọn': ('📂 Browse', '📂 选择', '📂 เลือก', '📂 Выбрать'),
}

# icon / ký hiệu đầu chuỗi được giữ nguyên, để "📂 Chọn" và "Chọn" dùng chung bản dịch
_PREFIX = re.compile(r"^[^\w(<©]*")


def _core(s: str) -> str:
    return s[_PREFIX.match(s).end():]


_BY_CORE = {_core(k): tuple(_core(v) for v in vals) for k, vals in T.items()}


def tr(s, lang: str | None = None):
    """Dịch một chuỗi giao diện; không có bản dịch thì trả nguyên văn."""
    lang = lang or LANG
    if lang == "vi" or not isinstance(s, str) or not s:
        return s
    col = ("en", "zh", "th", "ru").index(lang)
    vals, prefix = T.get(s), ""
    if vals is None:
        core = _core(s)
        vals, prefix = _BY_CORE.get(core), s[: len(s) - len(core)]
        if vals is None:
            return s
    return prefix + (vals[col] if col < len(vals) else vals[0])


def _translate_kwargs(kw: dict) -> dict:
    for key in ("text", "placeholder_text"):
        if key in kw:
            kw[key] = tr(kw[key])
    return kw


def _wrap(cls, name):
    original = getattr(cls, name)

    @functools.wraps(original)
    def wrapper(self, *args, **kwargs):
        return original(self, *args, **_translate_kwargs(kwargs))

    setattr(cls, name, wrapper)


_installed = False


def install(ctk, messagebox) -> None:
    """Gọi một lần, trước khi tạo widget. Tiếng Việt thì không can thiệp gì."""
    global _installed
    if _installed or LANG == "vi":
        return
    _installed = True
    for name in ("CTkLabel", "CTkButton", "CTkCheckBox", "CTkSwitch", "CTkRadioButton", "CTkEntry"):
        cls = getattr(ctk, name)
        _wrap(cls, "__init__")
        _wrap(cls, "configure")

    for name in ("showinfo", "showwarning", "showerror", "askyesno"):
        original = getattr(messagebox, name)

        def box(title=None, message=None, _f=original, **kw):
            return _f(tr(title), tr(message), **kw)

        setattr(messagebox, name, box)
