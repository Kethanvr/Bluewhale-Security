import os, re, json, time
import urllib.request
import urllib.parse
from deep_translator import GoogleTranslator

translator = GoogleTranslator(source='zh-CN', target='en')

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
}

# collect unique non-ascii strings without duplicates
lines_with_chinese = set()
for root, _, files in os.walk("app/"):
    for file in files:
        if file.endswith('.py'):
            with open(os.path.join(root, file), 'r') as f:
                for line in f:
                    if re.search(r'[^\x00-\x7F]', line):
                        # extract block of non-ascii
                        for match in re.findall(r'[^\x00-\x7F]+', line):
                            # if it has chinese (rudimentary check or just assume it's chinese)
                            if any('\u4e00' <= c <= '\u9fff' for c in match):
                                lines_with_chinese.add(match)

print(f"Total unique chinese phrases: {len(lines_with_chinese)}")

cache = dict(CUSTOM)
if os.path.exists("cache.json"):
    with open("cache.json") as f:
        cache.update(json.load(f))

# batch translate in groups of 500 characters or so to speed it up!
to_translate = [x for x in lines_with_chinese if x not in cache]
print(f"Need to translate: {len(to_translate)}")

if to_translate:
    # use deep_translator batch if available or just join with unique separator
    batch_size = 50
    for i in range(0, len(to_translate), batch_size):
        batch = to_translate[i:i+batch_size]
        text_block = " \n---SEP---\n ".join(batch)
        try:
            res = translator.translate(text_block)
            if res:
                parts = [p.strip() for p in res.split("---SEP---")]
                if len(parts) == len(batch):
                    for j, orig in enumerate(batch):
                        cache[orig] = parts[j]
        except Exception as e:
            print("Err", e)
            for item in batch:
                try:
                    cache[item] = translator.translate(item)
                except:
                    cache[item] = ""
                    
    with open("cache.json", "w") as f:
        json.dump(cache, f, ensure_ascii=False)

# Now apply
for root, _, files in os.walk("app/"):
    for file in files:
        if file.endswith('.py'):
            path = os.path.join(root, file)
            with open(path, 'r') as f:
                content = f.read()
            
            def replacer(m):
                orig = m.group(0)
                if orig in cache:
                    if cache[orig]:
                        return re.sub(r'[^\x00-\x7F]', '', cache[orig])
                    return re.sub(r'[^\x00-\x7F]', '', orig)
                return re.sub(r'[^\x00-\x7F]', '', orig)
            
            new_content = re.sub(r'[^\x00-\x7F]+', replacer, content)
            if new_content != content:
                with open(path, 'w') as f:
                    f.write(new_content)
print("Done!")
