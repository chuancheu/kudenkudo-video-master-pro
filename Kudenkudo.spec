# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_all

datas = [('config.py', '.'), ('pipeline.py', '.'), ('step1_stt.py', '.'), ('step2_translate.py', '.'), ('step3_voiceover.py', '.'), ('step_story_reader.py', '.'), ('step_image_render.py', '.'), ('step_story_video.py', '.'), ('video_player_widget.py', '.'), ('step4_render.py', '.'), ('updater.py', '.'), ('version.json', '.'), ('server_manager.py', '.'), ('tts_server_panel.py', '.'), ('timeline_widget.py', '.'), ('ads_config.py', '.'), ('omnivoice_server.py', '.'), ('engines', 'engines')]
binaries = [('ffmpeg.exe', '.'), ('ffprobe.exe', '.')]
hiddenimports = ['customtkinter', 'faster_whisper', 'deep_translator', 'pydub', 'edge_tts', 'pysubs2', 'pysrt', 'PIL', 'tiktoken', 'huggingface_hub', 'tokenizers', 'google.genai', 'requests', 'yt_dlp', 'soundfile', 'numpy', 'docx', 'vlc', 'urllib.request', 'urllib.error', 'json', 'elevenlabs', 'azure.cognitiveservices.speech', 'engines.piper_engine', 'engines.vits_engine', 'engines.vieneu_engine', 'engines.vbee_engine', 'engines.edge_engine', 'engines.omnivoice_engine', 'engines.elevenlabs_engine', 'engines.azure_engine']
tmp_ret = collect_all('customtkinter')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
tmp_ret = collect_all('faster_whisper')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
tmp_ret = collect_all('ctranslate2')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
tmp_ret = collect_all('edge_tts')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
tmp_ret = collect_all('docx')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]


a = Analysis(
    ['app.py'],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['matplotlib', 'scipy', 'pandas', 'notebook', 'IPython'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='Kudenkudo',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['icon.ico'],
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='Kudenkudo',
)
