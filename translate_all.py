import os
import re
import time
from deep_translator import GoogleTranslator

translator = GoogleTranslator(source='zh-CN', target='en')

CUSTOM_MAPPINGS = {
    "任务不存在": "Task not found",
    "项目不存在": "Project not found",
    "后端服务启动中": "Backend service starting",
    "后端服务已启动": "Backend service started",
    "正在获取文件": "Fetching file",
    "正在调用 LLM 分析": "Running LLM analysis",
    "任务": "Task",
    "进度": "Progress",
    "发现": "findings",
    "质量评分": "quality score",
    "分析完成": "Analysis complete",
    "初始化数据库": "Initializing database",
    "数据库初始化完成": "Database initialized",
    "Analysis Agent 启动": "Analysis Agent starting",
    "正在扫描": "Scanning",
}

print("Starting to process...")
files_to_process = []
for root, _, files in os.walk("backend/app/"):
    for file in files:
        if file.endswith('.py'):
            files_to_process.append(os.path.join(root, file))

print(f"Found {len(files_to_process)} python files in backend/app/")

pattern = re.compile(r'([^\x00-\x7F]+)')

for filepath in files_to_process:
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            content = f.read()
            
        new_content = content
        
        # Pre-replace known mappings as literal string replacements to be safe
        for k, v in CUSTOM_MAPPINGS.items():
            new_content = new_content.replace(k, v)
            
        def replacer(match):
            original = match.group(1)
            # Only translate if it actually has Chinese characters
            if any('\u4e00' <= char <= '\u9fff' for char in original):
                # We could try to translate it
                try:
                    res = translator.translate(original)
                    time.sleep(0.1) # Rate limit protection
                    if res:
                        return res
                except Exception as e:
                    pass
            return original
            
        final_content = pattern.sub(replacer, new_content)
        
        if final_content != content:
            with open(filepath, 'w', encoding='utf-8') as f:
                f.write(final_content)
            print(f"Updated {filepath}")
    except Exception as e:
        print(f"File {filepath} error: {e}")

print("Done translations!")
