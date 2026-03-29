"""
Agent JSON parsing tools
from LLM Parse safely in response JSON, take priority json-repair Library
"""

import json
import re
import logging
from typing import Dict, Any, List, Optional, Union

logger = logging.getLogger(__name__)

# try to import json-repair Library
try:
    from json_repair import repair_json
    JSON_REPAIR_AVAILABLE = True
    logger.info(" json-repair Library loaded")
except ImportError:
    JSON_REPAIR_AVAILABLE = False
    logger.warning(" json-repair Library not installed, alternate parsing method will be used")


class AgentJsonParser:
    """Agent dedicated JSON parser - priority use json-repair"""

    @staticmethod
    def clean_text(text: str) -> str:
        """Clean control characters in text"""
        if not text:
            return ""
        # Remove BOM and zero-width characters
        text = text.replace('\ufeff', '').replace('\u200b', '').replace('\u200c', '').replace('\u200d', '')
        return text

    @staticmethod
    def fix_json_format(text: str) -> str:
        """Fix common JSON Format problem"""
        text = text.strip()
        # Remove trailing comma
        text = re.sub(r',(\s*[}\]])', r'\1', text)
        # Fix unescaped newlines (in string values)
        text = re.sub(r':\s*"([^"]*)\n([^"]*)"', r': "\1\\n\2"', text)
        return text

    @classmethod
    def extract_json_string(cls, text: str) -> str:
        """extract from text JSON String part"""
        # Try starting with markdown code block extraction
        md_match = re.search(r'```(?:json)?\s*([\s\S]*?)\s*```', text)
        if md_match:
            return md_match.group(1).strip()

        # Find the first one { or [
        start_brace = text.find('{')
        start_bracket = text.find('[')

        if start_brace == -1 and start_bracket == -1:
            return text  # Not found, return to original text

        if start_brace == -1:
            start_idx = start_bracket
        elif start_bracket == -1:
            start_idx = start_brace
        else:
            start_idx = min(start_brace, start_bracket)

        # find the last one } or ]
        end_brace = text.rfind('}')
        end_bracket = text.rfind(']')

        if end_brace == -1 and end_bracket == -1:
            return text[start_idx:]  # End not found, return from start to end

        end_idx = max(end_brace, end_bracket) + 1

        return text[start_idx:end_idx]

    @classmethod
    def repair_with_library(cls, text: str) -> Dict[str, Any]:
        """Use json-repair Library repair and parsing JSON"""
        if not JSON_REPAIR_AVAILABLE:
            raise ValueError("json-repair library not available")

        # Extract JSON string
        json_str = cls.extract_json_string(text)

        if not json_str.strip():
            raise ValueError("No JSON content found")

        # Use json-repair Repair and parse
        repaired = repair_json(json_str, return_objects=True)

        if isinstance(repaired, dict):
            return repaired
        elif isinstance(repaired, list):
            # If returning a list, wrap as dictionary
            return {"items": repaired}
        elif isinstance(repaired, str):
            # If a string is returned, try parsing again
            return json.loads(repaired)

        raise ValueError(f"json-repair returned unexpected type: {type(repaired)}")

    @classmethod
    def extract_from_markdown(cls, text: str) -> Dict[str, Any]:
        """from markdown code block extraction JSON"""
        match = re.search(r'```(?:json)?\s*(\{[\s\S]*?\})\s*```', text)
        if match:
            return json.loads(match.group(1))
        raise ValueError("No markdown code block found")

    @classmethod
    def extract_json_object(cls, text: str) -> Dict[str, Any]:
        """Extract decisions JSON object"""
        start_idx = text.find('{')
        if start_idx == -1:
            raise ValueError("No JSON object found")

        # Consider curly braces and escape characters within strings
        brace_count = 0
        in_string = False
        escape_next = False
        end_idx = -1

        for i in range(start_idx, len(text)):
            char = text[i]

            if escape_next:
                escape_next = False
                continue

            if char == '\\':
                escape_next = True
                continue

            if char == '"' and not escape_next:
                in_string = not in_string
                continue

            if not in_string:
                if char == '{':
                    brace_count += 1
                elif char == '}':
                    brace_count -= 1
                    if brace_count == 0:
                        end_idx = i + 1
                        break

        if end_idx == -1:
            # If you can't find the complete JSON, try using the last }
            last_brace = text.rfind('}')
            if last_brace > start_idx:
                end_idx = last_brace + 1
            else:
                raise ValueError("Incomplete JSON object")

        json_str = text[start_idx:end_idx]
        # Fix format issues
        json_str = re.sub(r',(\s*[}\]])', r'\1', json_str)

        return json.loads(json_str)

    @classmethod
    def fix_truncated_json(cls, text: str) -> Dict[str, Any]:
        """Repair truncated JSON"""
        start_idx = text.find('{')
        if start_idx == -1:
            raise ValueError("Cannot fix truncated JSON")

        json_str = text[start_idx:]

        # Count missing closing symbols
        open_braces = json_str.count('{')
        close_braces = json_str.count('}')
        open_brackets = json_str.count('[')
        close_brackets = json_str.count(']')

        # Complete missing closing symbols
        json_str += ']' * max(0, open_brackets - close_brackets)
        json_str += '}' * max(0, open_braces - close_braces)

        # fix format
        json_str = re.sub(r',(\s*[}\]])', r'\1', json_str)
        return json.loads(json_str)

    @classmethod
    def parse(cls, text: str, default: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        from LLM Parse in response JSON(Priority to use json-repair)

        Args:
            text: LLM response text
            default: The default value returned when parsing fails, if None throws an exception

        Returns:
            parsed dictionary
        """
        if not text or not text.strip():
            if default is not None:
                logger.warning("LLM The response is empty, returning the default value")
                return default
            raise ValueError("LLM The response content is empty")

        clean = cls.clean_text(text)

        #  priority use json-repair, which can handle most formatting problems
        attempts = []

        # if json-repair Available, use it first
        if JSON_REPAIR_AVAILABLE:
            attempts.append(("json-repair", lambda: cls.repair_with_library(text)))

        # Then try something else as a fallback
        attempts.extend([
            ("Direct analysis", lambda: json.loads(text)),
            ("parse after cleaning", lambda: json.loads(cls.fix_json_format(clean))),
            ("Markdown Extract", lambda: cls.extract_from_markdown(text)),
            ("Extract decisions", lambda: cls.extract_json_object(clean)),
            ("Truncation fix", lambda: cls.fix_truncated_json(clean)),
        ])

        last_error = None
        for name, attempt in attempts:
            try:
                result = attempt()
                if result and isinstance(result, dict):
                    if name != "Direct analysis":
                        logger.debug(f" JSON parsed successfully (method: {name})")
                    return result
            except Exception as e:
                last_error = e
                logger.debug(f"JSON parsing method '{name}' failed: {e}")

        # all attempts failed
        if default is not None:
            logger.warning(f"JSON Parsing fails and default value is returned. original content: {text[:200]}...")
            return default

        logger.error(f" Unable to parse JSON, original content: {text[:500]}...")
        raise ValueError(f"Unable to parse JSON: {last_error}")

    @classmethod
    def parse_findings(cls, text: str) -> List[Dict[str, Any]]:
        """
        Specialized analysis findings list

        Args:
            text: LLM response text

        Returns:
            findings List (each element is a dictionary)
        """
        try:
            result = cls.parse(text, default={"findings": []})
            findings = result.get("findings", [])

            # Make sure every finding All are dictionaries
            valid_findings = []
            for f in findings:
                if isinstance(f, dict):
                    valid_findings.append(f)
                elif isinstance(f, str):
                    # Try to parse the string as JSON
                    try:
                        # priority use json-repair
                        if JSON_REPAIR_AVAILABLE:
                            parsed = repair_json(f, return_objects=True)
                        else:
                            parsed = json.loads(f)
                        if isinstance(parsed, dict):
                            valid_findings.append(parsed)
                    except Exception:
                        logger.warning(f"skip invalid finding(string): {f[:100]}...")
                else:
                    logger.warning(f"skip invalid finding(Type: {type(f)})")

            return valid_findings

        except Exception as e:
            logger.error(f"parse findings failed: {e}")
            return []

    @classmethod
    def safe_get(cls, data: Union[Dict, str, Any], key: str, default: Any = None) -> Any:
        """
        Safely get values from data

        Args:
            data: May be dictionary or other type
            key: key to get
            default: Default value

        Returns:
            Get value or default value
        """
        if isinstance(data, dict):
            return data.get(key, default)
        return default

    @classmethod
    def parse_any(cls, text: str, default: Any = None) -> Any:
        """
        Parse any JSON Type (object, array, string, etc.)

        Args:
            text: LLM response text
            default: Default value returned when parsing fails

        Returns:
            parsed Python object
        """
        if not text or not text.strip():
            return default

        clean = cls.clean_text(text)
        json_str = cls.extract_json_string(clean)

        # priority use json-repair
        if JSON_REPAIR_AVAILABLE:
            try:
                return repair_json(json_str, return_objects=True)
            except Exception as e:
                logger.debug(f"json-repair Parsing failed: {e}")

        # fallback method
        try:
            return json.loads(json_str)
        except Exception as e:
            logger.debug(f"Standard JSON Parsing failed: {e}")

        return default
