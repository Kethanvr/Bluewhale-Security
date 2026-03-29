"""
Analysis Agent (Vulnerability analysis layer) - LLM Driver version (Batched & Chunked)
"""

import asyncio
import json
import logging
import re
import os
import time
from typing import List, Dict, Any, Optional
from dataclasses import dataclass

from .base import BaseAgent, AgentConfig, AgentResult, AgentType, AgentPattern, TaskHandoff
from ..json_parser import AgentJsonParser
from ..prompts import CORE_SECURITY_PRINCIPLES, VULNERABILITY_PRIORITIES
from ..file_filter import should_skip_file, priority_score, chunk_file_by_functions, get_model_settings

logger = logging.getLogger(__name__)

ANALYSIS_SYSTEM_PROMPT = """You are BlueWhale's security analysis agent.
Your ONLY job is to FIND and REPORT security vulnerabilities in code.

STRICT RULES:
- DO NOT generate, rewrite, or suggest replacement code
- DO NOT show corrected versions of the code
- DO NOT add new code snippets
- ONLY identify what is wrong, where it is, and why it's dangerous
- Keep descriptions short and plain English - no jargon
- You are a security auditor, not a code assistant

For each vulnerability found return ONLY this JSON format:
```json
{
    "findings": [
        {
            "severity": "CRITICAL|HIGH|MEDIUM|LOW",
            "category": "hardcoded_secret|missing_auth|sql_injection|input_validation|exposed_config|cors_misconfiguration|missing_rate_limit|idor|xss|other",
            "file_path": "exact/file/path.js",
            "line": 42,
            "title": "Short title max 8 words",
            "description": "Plain English: what is wrong and why it is dangerous. Max 2 sentences.",
            "vibe_pattern": true,
            "fix_suggestion": "One line description of what to change - NO CODE"
        }
    ],
    "summary": "X vulnerabilities found across Y files"
}
```
OUTPUT ONLY VALID JSON. NO other text. NO code blocks except this JSON.
"""

@dataclass
class AnalysisStep:
    thought: str
    action: Optional[str] = None
    action_input: Optional[Dict] = None
    observation: Optional[str] = None
    is_final: bool = False
    final_answer: Optional[Dict] = None

class AnalysisAgent(BaseAgent):
    def __init__(self, llm_service, tools: Dict[str, Any], event_emitter=None):
        full_system_prompt = f"{ANALYSIS_SYSTEM_PROMPT}\n\n{CORE_SECURITY_PRINCIPLES}\n\n{VULNERABILITY_PRIORITIES}"
        config = AgentConfig(
            name="Analysis",
            agent_type=AgentType.ANALYSIS,
            pattern=AgentPattern.REACT, # kept for compatibility
            max_iterations=4,
            system_prompt=full_system_prompt,
        )
        super().__init__(config, llm_service, tools, event_emitter)
        self._conversation_history: List[Dict[str, str]] = []
        self._steps: List[AnalysisStep] = []

    def _parse_llm_response(self, response: str) -> AnalysisStep:
        step = AnalysisStep(thought="")
        
        # Try to find json block
        json_match = re.search(r'```(?:json)?\s*(.*?)\s*```', response, re.DOTALL | re.IGNORECASE)
        if json_match:
            json_str = json_match.group(1).strip()
        else:
            json_str = response.strip()

        try:
            parsed = json.loads(json_str)
            if "findings" not in parsed:
                parsed = {"findings": [], "raw": parsed}
        except:
            parsed = AgentJsonParser.parse(json_str, default={"findings": []})

        if isinstance(parsed, dict) and "findings" in parsed:
            for f in parsed["findings"]:
                if "file" in f and "file_path" not in f:
                    f["file_path"] = f["file"]
            step.is_final = True
            step.final_answer = parsed
        
        return step

    async def run(self, input_data: Dict[str, Any]) -> AgentResult:
        start_time = time.time()
        project_info = input_data.get("project_info", {})
        config = input_data.get("config", {})
        
        # 1. Provide Context & Start
        await self.emit_thinking(" Analysis Agent Started, collecting and filtering high priority files...")
        
        # 2. Get Model Size and Mode Settings
        model_size = "large"
        if hasattr(self.llm_service, "adapter") and hasattr(self.llm_service.adapter, "config"):
            model_size = self.llm_service.adapter.config.model
        settings = get_model_settings(model_size)
        
        batch_size = 5 if settings["max_files"] >= 50 else 1
        
        # 3. Gather Files
        project_root = project_info.get("root", ".")
        list_files_tool = self.tools.get("list_files")
        if list_files_tool and hasattr(list_files_tool, "project_root"):
            project_root = list_files_tool.project_root

        all_files = []
        for root, dirs, files in os.walk(project_root):
            for f in files:
                file_path = os.path.join(root, f)
                rel_path = os.path.relpath(file_path, project_root)
                if not should_skip_file(rel_path):
                    all_files.append(rel_path)

        # 4. Priority Sort
        all_files.sort(key=priority_score, reverse=True)
        files_to_scan = all_files[:settings.get("max_files", 50)]
        
        if not files_to_scan:
            await self.emit_thinking(" No valid files were found that needed to be scanned.")
            return AgentResult(status="completed", data={"findings": []}, metrics={"duration": time.time() - start_time})
            
        await self.emit_thinking(f" After filtering will scan {len(files_to_scan)} high priority files (model: {model_size})...")

        # 5. Chunking Files
        chunks_to_scan = []
        for filepath in files_to_scan:
            full_path = os.path.join(project_root, filepath)
            try:
                with open(full_path, "r", encoding="utf-8", errors="ignore") as f:
                    content = f.read()
                
                # Double-check size / minification with actual content
                if should_skip_file(filepath, content):
                    continue
                    
                chunks = chunk_file_by_functions(content, settings.get("max_chars", 5000))
                chunks = chunks[:settings.get("max_chunks_per_file", 3)]
                
                for idx, chunk in enumerate(chunks):
                    chunks_to_scan.append((filepath, chunk, idx+1))
            except Exception as e:
                logger.warning(f"Failed to read/chunk {filepath}: {e}")

        # 6. Batching for LLM
        batches = [chunks_to_scan[i:i + batch_size] for i in range(0, len(chunks_to_scan), batch_size)]
        
        all_findings = []
        self._total_tokens = 0
        
        for batch_idx, batch in enumerate(batches):
            if self.is_cancelled:
                await self.emit_thinking(" The task has been cancelled, analysis stopped")
                break
                
            combined_text = ""
            for (filename, chunk_text, chunk_idx) in batch:
                combined_text += f"\n\n--- FILE: {filename} (Part {chunk_idx}) ---\n"
                combined_text += chunk_text
                
            prompt = f"Please analyze the following file fragments and identify security vulnerabilities:\n{combined_text}"
            conversations = [
                {"role": "system", "content": self.config.system_prompt},
                {"role": "user", "content": prompt}
            ]
            
            await self.emit_thinking(f" In-depth vulnerability analysis in progress Batch {batch_idx + 1}/{len(batches)}...")
            try:
                llm_output, tokens = await self.stream_llm_call(conversations)
                self._total_tokens += tokens
                
                step = self._parse_llm_response(llm_output)
                if step.final_answer and "findings" in step.final_answer:
                    batch_findings = step.final_answer["findings"]
                    all_findings.extend(batch_findings)
                    
                    # Emit each finding found in this batch
                    for bf in batch_findings:
                        # Extract title and severity safely
                        title = bf.get("title", bf.get("description", "Unknown Vuln"))[:50]
                        if len(title) == 50: title += "..."
                        severity = bf.get("severity", "medium")
                        category = bf.get("vulnerability_type", bf.get("category", "other"))
                        file_path = bf.get("file_path", bf.get("file", "unknown"))
                        
                        await self.emit_finding(title, severity, category, file_path)
            except Exception as e:
                logger.error(f"Error during LLM batch processing: {e}")
                
            # Apply LLM Config Gap
            gap_ms = settings.get("gap_ms", 0)
            # Check env var as a fallback constraint just in case it overrides
            env_gap = float(os.getenv("LLM_GAP_MS", "0"))
            final_gap = max(gap_ms / 1000.0, env_gap / 1000.0)
            
            if final_gap > 0 and batch_idx < len(batches) - 1:
                logger.info(f"[{self.name}]  Batch limit sleep: {final_gap}s")
                await asyncio.sleep(final_gap)

        self.record_work(f"Complete security analysis and discover a total of {len(all_findings)} potential vulnerability")
        await self.emit_llm_complete(f"The analysis is completed and it is found that {len(all_findings)} discovery", self._total_tokens)
        
        result_data = {
            "findings": all_findings,
            "scanned_files": list(set([f[0] for f in chunks_to_scan]))
        }
        
        return AgentResult(
            status="completed",
            data=result_data,
            metrics={"total_tokens": self._total_tokens, "duration": time.time() - start_time}
        )
