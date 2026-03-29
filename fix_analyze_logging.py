import re

path = '/home/kethanvr/Documents/Main-Projects/bluewhale/backend/app/services/llm/service.py'
with open(path, 'r') as f:
    code = f.read()

target = """                if template:
                    output_language = self._get_output_language()
                    custom_prompt = template.content_zh if output_language == 'zh-CN' else template.content_en
                    logger.info(f" Use default prompt word template: {template.name}")"""
                    
replacement = """                if template:
                    output_language = self._get_output_language()
                    custom_prompt = template.content_zh if output_language == 'zh-CN' else template.content_en
                    logger.info(f" [Step 1] Loading Rule Template: {template.name}")
                    
            logger.info(" [Step 2] Building AST and formatting context...")"""

code = code.replace(target, replacement)

target2 = """            # construct request
            prompt = self._build_system_prompt(is_chinese=(self._get_output_language() == 'zh-CN'))
            if custom_prompt:
                prompt = custom_prompt + "\\n\\nThe following is the list of analysis rules to refer to:\\n" + json.dumps(rules, ensure_ascii=False, indent=2)"""

replacement2 = """            logger.info(f" [Step 3] Dispatching request to Engine: {self.config.provider.value.upper()}")
            # construct request
            prompt = self._build_system_prompt(is_chinese=(self._get_output_language() == 'zh-CN'))
            if custom_prompt:
                prompt = custom_prompt + "\\n\\nThe following is the list of analysis rules to refer to:\\n" + json.dumps(rules, ensure_ascii=False, indent=2)"""

code = code.replace(target2, replacement2)

target3 = """            logger.info(f" JSONparsed successfully (method {method}/{len(repair_methods)})")
            return parsed
        except Exception as iter_e:
            continue"""
            
replacement3 = """            logger.info(f" [Step 4] LLM Response parsed successfully (method {method}/{len(repair_methods)})")
            return parsed
        except Exception as iter_e:
            continue"""
code = code.replace(target3, replacement3)

with open(path, 'w') as f:
    f.write(code)

print("Logs added.")
