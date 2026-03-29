import os
import re
import json
from deep_translator import GoogleTranslator
import concurrent.futures
import threading

CUSTOM = {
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
    "🔬 ": "", "🚀 ": "", "⚠️ ": "", "✅ ": "", "🔥 ": "", "📁 ": "", "🔍 ": "", "🛑 ": "", "⏳ ": "", "💡 ": "", "📝 ": "", "⚙️ ": ""
}

# Collect unique strings
lines_with_chinese = set()
for root, _, files in os.walk("app/"):
    for file in files:
        if file.endswith('.py'):
            with open(os.path.join(root, file), 'r', encoding='utf-8', errors='ignore') as f:
                for line in f:
                    for match in re.findall(r'[^\x00-\x7F]+', line):
                        lines_with_chinese.add(match)

print(f"Total phrases: {len(lines_with_chinese)}")

cache = dict(CUSTOM)
if os.path.exists("fast_cache.json"):
    with open("fast_cache.json", "r") as f:
        cache.update(json.load(f))

to_translate = [x for x in lines_with_chinese if x not in cache]
print(f"Need to translate: {len(to_translate)}")

lock = threading.Lock()

def translate_phrase(text):
    if not any('\u4e00' <= c <= '\u9fff' for c in text):
        return text.strip()  # Might be just emojis or weird symbols
        
    try:
        translator = GoogleTranslator(source='zh-CN', target='en')
        res = translator.translate(text)
        return res
    except:
        return text

if to_translate:
    print("Translating using multithreading...")
    def worker(phrase):
        res = translate_phrase(phrase)
        with lock:
            cache[phrase] = res
            
    with concurrent.futures.ThreadPoolExecutor(max_workers=20) as executor:
        list(executor.map(worker, to_translate))
        
    with open("fast_cache.json", "w") as f:
        json.dump(cache, f, ensure_ascii=False)

print("Applying translations...")
for root, _, files in os.walk("app/"):
    for file in files:
        if file.endswith('.py'):
            path = os.path.join(root, file)
            with open(path, 'r', encoding='utf-8', errors='ignore') as f:
                content = f.read()
            
            def replacer(m):
                orig = m.group(0)
                trans = cache.get(orig, orig)
                if not trans:
                    trans = ""
                # Force ascii only to be sure
                return re.sub(r'[^\x00-\x7F]', '', trans)
            
            new_content = re.sub(r'[^\x00-\x7F]+', replacer, content)
            if new_content != content:
                with open(path, 'w', encoding='utf-8') as f:
                    f.write(new_content)

print("Done translations!")
