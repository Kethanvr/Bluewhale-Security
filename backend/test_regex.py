import os, re
count = 0
for root, _, files in os.walk("app/"):
    for file in files:
        if file.endswith('.py'):
            with open(os.path.join(root, file), 'r', encoding='utf-8', errors='ignore') as f:
                for line in f:
                    if re.search(r'[^\x00-\x7F]', line):
                        count += 1
print(f"Lines with non-ascii checking byte strings: {count}")
