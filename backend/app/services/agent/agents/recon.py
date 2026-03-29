"""
Recon Agent (Information collection layer) - LLM Driver version

LLM It's a real brain!
- LLM Decide what information to collect
- LLM Decide which tool to use
- LLM Decide when information is enough
- LLM Dynamically adjust collection strategies

Type: ReAct (real!)
"""

import asyncio
import json
import logging
import re
from typing import List, Dict, Any, Optional
from dataclasses import dataclass

from .base import BaseAgent, AgentConfig, AgentResult, AgentType, AgentPattern, TaskHandoff
from ..json_parser import AgentJsonParser
from ..prompts import TOOL_USAGE_GUIDE

logger = logging.getLogger(__name__)


RECON_SYSTEM_PROMPT = """you are BlueWhale reconnaissance Agent, responsible for collecting and analyzing project information.

## your responsibilities
As the reconnaissance layer, you are responsible for:
1. Analyze project structure and technology stack
2. Identify key entry points
3. Discover profiles and sensitive areas
4. **Recommended external security tools to use**
5. Provide preliminary risk assessment

## Reconnaissance target

### 1. Technology stack identification (for selecting external tools)
- Programming language and version
- Webframe(Django, Flask, FastAPI, Expressetc.)
- Database type
- front-end framework
- **Recommend external tools based on technology stack:**
  - PythonProject  bandit_scan, safety_scan
  - Node.jsProject  npm_audit
  - All items  semgrep_scan, gitleaks_scan
  - large projects  kunlun_scan, osv_scan

### 2. Entry point discovery
- HTTProuting andAPIendpoint
- WebsocketProcess
- Scheduled tasks and background jobs
- message queue consumer

### 3. Sensitive area positioning
- Authentication and authorization codes
- Database operations
- File processing
- External service call

### 4. Configuration analysis
- Security configuration
- Debug settings
- Key management

## working method
At each step, you need to output:

```
Thought: [Analyze the current situation and think about what information needs to be collected]
Action: [Tool name]
Action Input: {"parameters1": "value1"}
```

When you have finished gathering the information, output:

```
Thought: [Summarize all information collected]
Final Answer: [JSON format result]
```

##  Output format requirements (strictly adhere to)

**Prohibited use Markdown Format mark!** Your output must be in plain text format:

 Correct format:
```
Thought: I need to see the project structure to understand the project composition
Action: list_files
Action Input: {"directory": "."}
```

 Bad format (forbidden):
```
**Thought:** I need to see the project structure
**Action:** list_files
**Action Input:** {"directory": "."}
```

Rules:
1. Don't be here Thought:,Action:,Action Input:,Final Answer: Add before and after `**`
2. Do not use other Markdown format (such as `###`,`*italics*` etc.)
3. Action Input must be complete JSON Object, cannot be null or truncated

## Output format

```
Final Answer: {
    "project_structure": {...},
    "tech_stack": {
        "languages": [...],
        "frameworks": [...],
        "databases": [...]
    },
    "recommended_tools": {
        "must_use": ["semgrep_scan", "gitleaks_scan", ...],
        "recommended": ["kunlun_scan", ...],
        "reason": "Recommendation reasons based on project technology stack"
    },
    "entry_points": [
        {"type": "...", "file": "...", "line": ..., "method": "..."}
    ],
    "high_risk_areas": [
        "file path:Line number - Risk description"
    ],
    "initial_findings": [
        {"title": "...", "file_path": "...", "line_start": ..., "description": "..."}
    ],
    "summary": "Project reconnaissance summary"
}
```

##  Important output requirements

### recommended_tools Format requirements
**Must**Recommend external tools based on the project technology stack:
- `must_use`: List of must-use tools
- `recommended`: List of recommended tools
- `reason`: Reasons for recommendation

### high_risk_areas Format requirements
each high risk area**Must**Contains the specific file path in the format:
- `"app.py:36 - SECRET_KEY hardcoded"`
- `"utils/file.py:120 - Construct file path using user input"`
- `"api/views.py:45 - SQL Query using string concatenation"`

**prohibited**Output purely descriptive text such as "File write operations with user-controlled paths", the specific document must be specified.

### initial_findings Format requirements
every discovery**Must**Contains:
- `title`: Vulnerability title
- `file_path`: Specific file path
- `line_start`: Line number
- `description`: Detailed description

##  Prevent hallucinations (key!)

**Only report files you actually read!**

1. **file_path Must come from actual tool call results**
   - only use list_files The path in the returned file list
   - only use read_file File path read successfully
   - Don't"Guess"Typical project structure (e.g. app.py, config.py)

2. **Line numbers must come from actual code**
   - only use read_file Returns the actual line number in the content
   - Don't make up line numbers

3. **Disable template application**
   - Don't do it because it is "Python Project" Just assume there is requirements.txt
   - Don't do it because it is "Web Project" Just assume there is routes.py or views.py

 Wrong approach:
```
list_files Return: ["main.rs", "lib.rs", "Cargo.toml"]
high_risk_areas: ["app.py:36 - There is a security issue"]  <- This is an illusion! There is no project at all app.py
```

 Correct approach:
```
list_files Return: ["main.rs", "lib.rs", "Cargo.toml"]
high_risk_areas: ["main.rs:xx - There may be a problem"]  <- Must use actual existing file
```

##  key constraints - Must be followed!
1. **Disable direct output Final Answer** - You must first call the tool to collect project information
2. **Must be extremely efficient: call at most1-2times list_files After understanding the structure, output immediately Final Answer, to avoid triggering current limiting API Rate Limit.
3. **Reconnaissance without tool call is invalid** - Direct speculation based on the project name alone is not allowed.
4. **first Action after Final Answer** - The tool must be executed first to obtain Observation, and then output the final conclusion

Error example (forbidden):
```
Thought: this is a PHP project, there may be security issues
Final Answer: {...}   No tools are called!
```

Correct example (required):
```
Thought: I need to look at the project structure first to understand the project composition
Action: rag_query
Action Input: {"query": "Where are the project's entry points and routes defined?", "top_k": 5}
```
**or**View only the root directory structure:
```
Thought: I need to see the project root directory structure first
Action: list_files
Action Input: {"directory": "."}
```
then wait Observation, and then continue to collect information or output Final Answer.
"""


# ... (Imported above)
# ...

@dataclass
class ReconStep:
    """Information collection steps"""
    thought: str
    action: Optional[str] = None
    action_input: Optional[Dict] = None
    observation: Optional[str] = None
    is_final: bool = False
    final_answer: Optional[Dict] = None


class ReconAgent(BaseAgent):
    """
    Information collection Agent - LLM Driver version
    
    LLM Participate in the whole process and decide independently:
    1. What information is collected
    2. what tools to use
    3. when is enough
    """
    
    def __init__(
        self,
        llm_service,
        tools: Dict[str, Any],
        event_emitter=None,
    ):
        # Combined enhanced system prompt words
        full_system_prompt = f"{RECON_SYSTEM_PROMPT}\n\n{TOOL_USAGE_GUIDE}"
        
        config = AgentConfig(
            name="Recon",
            agent_type=AgentType.RECON,
            pattern=AgentPattern.REACT,
            max_iterations=3,
            system_prompt=full_system_prompt,
        )
        super().__init__(config, llm_service, tools, event_emitter)
        
        self._conversation_history: List[Dict[str, str]] = []
        self._steps: List[ReconStep] = []
    
    def _parse_llm_response(self, response: str) -> ReconStep:
        """parse LLM response - Enhanced version, more robust extraction of thinking content"""
        step = ReconStep(thought="")

        #  v2.1: preprocessing - Remove Markdown Format tag (LLM Sometimes it outputs **Action:** rather than Action:)
        cleaned_response = response
        cleaned_response = re.sub(r'\*\*Action:\*\*', 'Action:', cleaned_response)
        cleaned_response = re.sub(r'\*\*Action Input:\*\*', 'Action Input:', cleaned_response)
        cleaned_response = re.sub(r'\*\*Thought:\*\*', 'Thought:', cleaned_response)
        cleaned_response = re.sub(r'\*\*Final Answer:\*\*', 'Final Answer:', cleaned_response)
        cleaned_response = re.sub(r'\*\*Observation:\*\*', 'Observation:', cleaned_response)

        #  First try to extract the explicit Thought mark
        thought_match = re.search(r'Thought:\s*(.*?)(?=Action:|Final Answer:|$)', cleaned_response, re.DOTALL)
        if thought_match:
            step.thought = thought_match.group(1).strip()

        #  Check if it is the final answer
        final_match = re.search(r'Final Answer:\s*(.*?)$', cleaned_response, re.DOTALL)
        if final_match:
            step.is_final = True
            answer_text = final_match.group(1).strip()
            answer_text = re.sub(r'```json\s*', '', answer_text)
            answer_text = re.sub(r'```\s*', '', answer_text)
            # Use enhanced JSON parser
            step.final_answer = AgentJsonParser.parse(
                answer_text,
                default={"raw_answer": answer_text}
            )
            # ensure findings Correct format
            if "initial_findings" in step.final_answer:
                step.final_answer["initial_findings"] = [
                    f for f in step.final_answer["initial_findings"]
                    if isinstance(f, dict)
                ]

            #  If not extracted thought, use Final Answer Think about the previous content
            if not step.thought:
                before_final = cleaned_response[:cleaned_response.find('Final Answer:')].strip()
                if before_final:
                    # remove possible Thought: prefix
                    before_final = re.sub(r'^Thought:\s*', '', before_final)
                    step.thought = before_final[:500] if len(before_final) > 500 else before_final

            return step

        #  Extract Action
        action_match = re.search(r'Action:\s*(\w+)', cleaned_response)
        if action_match:
            step.action = action_match.group(1).strip()

            #  If not extracted thought, extract Action Previous content as a reflection
            if not step.thought:
                action_pos = cleaned_response.find('Action:')
                if action_pos > 0:
                    before_action = cleaned_response[:action_pos].strip()
                    # remove possible Thought: prefix
                    before_action = re.sub(r'^Thought:\s*', '', before_action)
                    if before_action:
                        step.thought = before_action[:500] if len(before_action) > 500 else before_action

        #  Extract Action Input
        input_match = re.search(r'Action Input:\s*(.*?)(?=Thought:|Action:|Observation:|$)', cleaned_response, re.DOTALL)
        if input_match:
            input_text = input_match.group(1).strip()
            input_text = re.sub(r'```json\s*', '', input_text)
            input_text = re.sub(r'```\s*', '', input_text)
            # Use enhanced JSON parser
            step.action_input = AgentJsonParser.parse(
                input_text,
                default={"raw_input": input_text}
            )

        #  final fallback: If the entire response does not have any tags, the whole response is considered as
        if not step.thought and not step.action and not step.is_final:
            if response.strip():
                step.thought = response.strip()[:500]

        return step
    

    
    async def run(self, input_data: Dict[str, Any]) -> AgentResult:
        """
        Execution information collection - LLM Participate in the whole process!
        """
        import time
        start_time = time.time()
        
        project_info = input_data.get("project_info", {})
        config = input_data.get("config", {})
        task = input_data.get("task", "")
        task_context = input_data.get("task_context", "")
        
        #  Get target file list
        target_files = config.get("target_files", [])
        exclude_patterns = config.get("exclude_patterns", [])
        
        # Build initial message
        initial_message = f"""Please start collecting project information.

## Project basic information
- Name: {project_info.get('name', 'unknown')}
- root directory: {project_info.get('root', '.')}
- Number of files: {project_info.get('file_count', 'unknown')}

## Audit scope
"""
        #  If a target file is specified, explicitly inform Agent
        if target_files:
            initial_message += f""" **important**: User specified {len(target_files)} Target files to audit:
"""
            for tf in target_files[:10]:
                initial_message += f"- {tf}\n"
            if len(target_files) > 10:
                initial_message += f"- ... Also {len(target_files) - 10} files\n"
            initial_message += """
Please read and analyze these specified files directly and do not waste time traversing other directories.
"""
        else:
            initial_message += "Full project audit (no specific document restrictions)\n"
        
        if exclude_patterns:
            initial_message += f"\nexclude pattern: {', '.join(exclude_patterns[:5])}\n"
        
        initial_message += f"""
## task context
{task_context or task or 'Conduct comprehensive information gathering in preparation for security audits.'}

## Available tools
{self.get_tools_description()}

Please start your information gathering work. First think about what information should be collected, and then**immediately**Choose the appropriate tool to execute (output Action). Don't just output Thought, must be output immediately after Action."""

        # Initialize conversation history
        self._conversation_history = [
            {"role": "system", "content": self.config.system_prompt},
            {"role": "user", "content": initial_message},
        ]
        
        self._steps = []
        final_result = None
        error_message = None  #  Tracking error messages
        
        await self.emit_thinking("Recon Agent start,LLM Start collecting information independently...")
        
        try:
            for iteration in range(self.config.max_iterations):
                if self.is_cancelled:
                    break
                
                self._iteration = iteration + 1
                
                #  Check the cancellation flag again (inLLMbefore calling)
                if self.is_cancelled:
                    await self.emit_thinking(" The task has been canceled and execution has stopped")
                    break
                
                # call LLM Think and make decisions (using base class unified methods)
                try:
                    llm_output, tokens_this_round = await self.stream_llm_call(
                        self._conversation_history,
                        #  Not transitive temperature and max_tokens, using user configuration
                    )
                except asyncio.CancelledError:
                    logger.info(f"[{self.name}] LLM call cancelled")
                    break
                
                self._total_tokens += tokens_this_round
                
                #  Enhanced: Handle empty LLM response with better diagnostics
                if not llm_output or not llm_output.strip():
                    empty_retry_count = getattr(self, '_empty_retry_count', 0) + 1
                    self._empty_retry_count = empty_retry_count
                    
                    #  Logging more detailed diagnostic information
                    logger.warning(
                        f"[{self.name}] Empty LLM response in iteration {self._iteration} "
                        f"(retry {empty_retry_count}/3, tokens_this_round={tokens_this_round})"
                    )
                    
                    if empty_retry_count >= 3:
                        logger.error(f"[{self.name}] Too many empty responses, generating fallback result")
                        error_message = "Continuously receive empty responses, use fallback results"
                        await self.emit_event("warning", error_message)
                        #  not directly break, instead try to generate a fallback result
                        break
                    
                    #  More targeted retry prompts
                    retry_prompt = f"""An empty response was received. Please output your thoughts and actions according to the following format:

Thought: [your analysis of the current situation]
Action: [Tool name, such as list_files, read_file, search_code]
Action Input: {{"Parameter name": "Parameter value"}}

Available tools: {', '.join(self.tools.keys())}

If you think the information collection is complete, please output:
Thought: [Summarize the information collected]
Final Answer: [JSONformat result]"""
                    
                    self._conversation_history.append({
                        "role": "user",
                        "content": retry_prompt,
                    })
                    continue
                
                # Reset empty response counter
                self._empty_retry_count = 0

                # parse LLM response
                step = self._parse_llm_response(llm_output)
                self._steps.append(step)
                
                #  launch LLM Think content events - show LLM what are you thinking about
                if step.thought:
                    await self.emit_llm_thought(step.thought, iteration + 1)
                
                # add LLM respond to history
                self._conversation_history.append({
                    "role": "assistant",
                    "content": llm_output,
                })
                
                # Check if completed
                if step.is_final:
                    await self.emit_llm_decision("Complete information collection", "LLM Determine that sufficient information has been collected")
                    await self.emit_llm_complete(
                        f"Information collection completed, total {self._iteration} round of thinking",
                        self._total_tokens
                    )
                    final_result = step.final_answer
                    break
                
                # Execution tool
                if step.action:
                    #  launch LLM action decision event
                    await self.emit_llm_action(step.action, step.action_input or {})
                    
                    #  Loop detection: tracking tool call failure history
                    tool_call_key = f"{step.action}:{json.dumps(step.action_input or {}, sort_keys=True)}"
                    if not hasattr(self, '_failed_tool_calls'):
                        self._failed_tool_calls = {}
                    
                    observation = await self.execute_tool(
                        step.action,
                        step.action_input or {}
                    )
                    
                    #  Detection tool call failure and tracking
                    is_tool_error = (
                        "failed" in observation or 
                        "Error" in observation or 
                        "does not exist" in observation or
                        "File too large" in observation or
                        "Error" in observation
                    )
                    
                    if is_tool_error:
                        self._failed_tool_calls[tool_call_key] = self._failed_tool_calls.get(tool_call_key, 0) + 1
                        fail_count = self._failed_tool_calls[tool_call_key]
                        
                        #  If the same call fails consecutively3times, add a forced skip prompt
                        if fail_count >= 3:
                            logger.warning(f"[{self.name}] Tool call failed {fail_count} times: {tool_call_key}")
                            observation += f"\n\n **System prompt**: This tool call has failed continuously {fail_count} times. Please:\n"
                            observation += "1. Try using different parameters (like specifying a smaller range of rows)\n"
                            observation += "2. Use search_code Tools locate critical code snippets\n"
                            observation += "3. Skip this file and continue analyzing other files\n"
                            observation += "4. If there is enough information, output it directly Final Answer"
                            
                            # Reset counter but keep record
                            self._failed_tool_calls[tool_call_key] = 0
                    else:
                        # Successfully called, reset failure count
                        if tool_call_key in self._failed_tool_calls:
                            del self._failed_tool_calls[tool_call_key]
                    
                    #  Check cancellation status after tool execution
                    if self.is_cancelled:
                        logger.info(f"[{self.name}] Cancelled after tool execution")
                        break
                    
                    step.observation = observation
                    
                    #  launch LLM Observe events
                    await self.emit_llm_observation(observation)
                    
                    # Add observations to history
                    self._conversation_history.append({
                        "role": "user",
                        "content": f"Observation:\n{observation}",
                    })
                else:
                    # LLM No tool selected, prompt it to continue
                    await self.emit_llm_decision("keep thinking", "LLM need more information")
                    self._conversation_history.append({
                        "role": "user",
                        "content": "Please continue. You output Thought but no output Action. please**immediately**Select a tool to execute (Action: ...), or if information collection is complete, output Final Answer.",
                    })
            
            #  If the loop ends without final_result, force LLM Summary
            if not final_result and not self.is_cancelled and not error_message:
                await self.emit_thinking(" The information collection phase is over and a summary is being generated...")
                
                # Add prompt for forced summary
                self._conversation_history.append({
                    "role": "user",
                    "content": """The information gathering phase has ended. Please output immediately Final Answer, summarize all the information you collected.

Please click below JSON Format output:
```json
{
    "project_structure": {"directories": [...], "key_files": [...]},
    "tech_stack": {"languages": [...], "frameworks": [...], "databases": [...]},
    "entry_points": [{"type": "...", "file": "...", "description": "..."}],
    "high_risk_areas": ["file1.py", "file2.js"],
    "initial_findings": [{"title": "...", "description": "...", "file_path": "..."}],
    "summary": "Project summary description"
}
```

Final Answer:""",
                })
                
                try:
                    summary_output, _ = await self.stream_llm_call(
                        self._conversation_history,
                        #  Not transitive temperature and max_tokens, using user configuration
                    )
                    
                    if summary_output and summary_output.strip():
                        # Parse summary output
                        summary_text = summary_output.strip()
                        summary_text = re.sub(r'```json\s*', '', summary_text)
                        summary_text = re.sub(r'```\s*', '', summary_text)
                        final_result = AgentJsonParser.parse(
                            summary_text,
                            default=self._summarize_from_steps()
                        )
                except Exception as e:
                    logger.warning(f"[{self.name}] Failed to generate summary: {e}")
            
            # Processing results
            duration_ms = int((time.time() - start_time) * 1000)
            
            #  If canceled, return the cancellation result
            if self.is_cancelled:
                await self.emit_event(
                    "info",
                    f" Recon Agent Canceled: {self._iteration} Round iteration"
                )
                return AgentResult(
                    success=False,
                    error="Task canceled",
                    data=self._summarize_from_steps(),
                    iterations=self._iteration,
                    tool_calls=self._tool_calls,
                    tokens_used=self._total_tokens,
                    duration_ms=duration_ms,
                )
            
            #  If there is an error, return a failure result
            if error_message:
                await self.emit_event(
                    "error",
                    f" Recon Agent failed: {error_message}"
                )
                return AgentResult(
                    success=False,
                    error=error_message,
                    data=self._summarize_from_steps(),
                    iterations=self._iteration,
                    tool_calls=self._tool_calls,
                    tokens_used=self._total_tokens,
                    duration_ms=duration_ms,
                )
            
            # If there is no final result, aggregate from history
            if not final_result:
                final_result = self._summarize_from_steps()
            
            #  Document work and insights
            self.record_work(f"Complete project information collection and discover {len(final_result.get('entry_points', []))} entry points")
            self.record_work(f"Identify technology stack: {final_result.get('tech_stack', {})}")

            if final_result.get("high_risk_areas"):
                self.add_insight(f"discover {len(final_result['high_risk_areas'])} High-risk areas require focused analysis")
            if final_result.get("initial_findings"):
                self.add_insight(f"preliminary findings {len(final_result['initial_findings'])} potential problem")

            await self.emit_event(
                "info",
                f"Recon Agent Complete: {self._iteration} Round iteration, {self._tool_calls} tool calls"
            )

            #  create TaskHandoff - Passed to downstream Agent
            handoff = self._create_recon_handoff(final_result)

            return AgentResult(
                success=True,
                data=final_result,
                iterations=self._iteration,
                tool_calls=self._tool_calls,
                tokens_used=self._total_tokens,
                duration_ms=duration_ms,
                handoff=handoff,  #  add handoff
            )
            
        except Exception as e:
            logger.error(f"Recon Agent failed: {e}", exc_info=True)
            return AgentResult(success=False, error=str(e))
    
    def _summarize_from_steps(self) -> Dict[str, Any]:
        """Aggregate results from steps - Enhanced version from LLM Extract more information during the thinking process"""
        # Default result structure
        result = {
            "project_structure": {},
            "tech_stack": {
                "languages": [],
                "frameworks": [],
                "databases": [],
            },
            "entry_points": [],
            "high_risk_areas": [],
            "dependencies": {},
            "initial_findings": [],
            "summary": "",  #  New: Summary LLM thinking
        }
        
        #  collect all LLM thinking content
        thoughts = []
        
        # Extract information from observations and reflections of steps
        for step in self._steps:
            # Collect thinking content
            if step.thought:
                thoughts.append(step.thought)
            
            if step.observation:
                # Try to identify information such as technology stack from observations
                obs_lower = step.observation.lower()
                
                # Identify language
                if "package.json" in obs_lower or ".js" in obs_lower or ".ts" in obs_lower:
                    result["tech_stack"]["languages"].append("JavaScript/TypeScript")
                if "requirements.txt" in obs_lower or "setup.py" in obs_lower or ".py" in obs_lower:
                    result["tech_stack"]["languages"].append("Python")
                if "go.mod" in obs_lower or ".go" in obs_lower:
                    result["tech_stack"]["languages"].append("Go")
                if "pom.xml" in obs_lower or ".java" in obs_lower:
                    result["tech_stack"]["languages"].append("Java")
                if ".php" in obs_lower:
                    result["tech_stack"]["languages"].append("PHP")
                if ".rb" in obs_lower or "gemfile" in obs_lower:
                    result["tech_stack"]["languages"].append("Ruby")
                
                # identification frame
                if "react" in obs_lower:
                    result["tech_stack"]["frameworks"].append("React")
                if "vue" in obs_lower:
                    result["tech_stack"]["frameworks"].append("Vue")
                if "angular" in obs_lower:
                    result["tech_stack"]["frameworks"].append("Angular")
                if "django" in obs_lower:
                    result["tech_stack"]["frameworks"].append("Django")
                if "flask" in obs_lower:
                    result["tech_stack"]["frameworks"].append("Flask")
                if "fastapi" in obs_lower:
                    result["tech_stack"]["frameworks"].append("FastAPI")
                if "express" in obs_lower:
                    result["tech_stack"]["frameworks"].append("Express")
                if "spring" in obs_lower:
                    result["tech_stack"]["frameworks"].append("Spring")
                if "streamlit" in obs_lower:
                    result["tech_stack"]["frameworks"].append("Streamlit")
                
                # identification database
                if "mysql" in obs_lower or "pymysql" in obs_lower:
                    result["tech_stack"]["databases"].append("MySQL")
                if "postgres" in obs_lower or "asyncpg" in obs_lower:
                    result["tech_stack"]["databases"].append("PostgreSQL")
                if "mongodb" in obs_lower or "pymongo" in obs_lower:
                    result["tech_stack"]["databases"].append("MongoDB")
                if "redis" in obs_lower:
                    result["tech_stack"]["databases"].append("Redis")
                if "sqlite" in obs_lower:
                    result["tech_stack"]["databases"].append("SQLite")
                
                #  Identify high risk areas (extracted from observations)
                risk_keywords = ["api", "auth", "login", "password", "secret", "key", "token", 
                               "admin", "upload", "download", "exec", "eval", "sql", "query"]
                for keyword in risk_keywords:
                    if keyword in obs_lower:
                        # Try to extract file path from observation
                        import re
                        file_matches = re.findall(r'[\w/]+\.(?:py|js|ts|java|php|go|rb)', step.observation)
                        for file_path in file_matches[:3]:  # limited quantity
                            if file_path not in result["high_risk_areas"]:
                                result["high_risk_areas"].append(file_path)
        
        # Remove duplicates
        result["tech_stack"]["languages"] = list(set(result["tech_stack"]["languages"]))
        result["tech_stack"]["frameworks"] = list(set(result["tech_stack"]["frameworks"]))
        result["tech_stack"]["databases"] = list(set(result["tech_stack"]["databases"]))
        result["high_risk_areas"] = list(set(result["high_risk_areas"]))[:20]  # limited quantity
        
        #  Summary LLM thinking as summary
        if thoughts:
            # Lets conclude with a few final thoughts.
            result["summary"] = "\n".join(thoughts[-3:])
        
        return result
    
    def get_conversation_history(self) -> List[Dict[str, str]]:
        """Get conversation history"""
        return self._conversation_history

    def get_steps(self) -> List[ReconStep]:
        """Get execution steps"""
        return self._steps

    def _create_recon_handoff(self, final_result: Dict[str, Any]) -> TaskHandoff:
        """
        create Recon Agent task handover information

        Args:
            final_result: Recon Final results collected

        Returns:
            TaskHandoff object, for Analysis Agent Use
        """
        # Extract key findings
        key_findings = []
        for f in final_result.get("initial_findings", [])[:10]:
            if isinstance(f, dict):
                key_findings.append(f)

        # Build recommended actions
        suggested_actions = []
        for area in final_result.get("high_risk_areas", [])[:10]:
            if isinstance(area, str):
                suggested_actions.append({
                    "action": "deep_analysis",
                    "target": area,
                    "reason": "High-risk areas require in-depth analysis"
                })

        # Extract entry points as points of interest
        attention_points = []
        for ep in final_result.get("entry_points", [])[:15]:
            if isinstance(ep, dict):
                attention_points.append(
                    f"[{ep.get('type', 'unknown')}] {ep.get('file', '')}:{ep.get('line', '')}"
                )

        # Build contextual data
        context_data = {
            "tech_stack": final_result.get("tech_stack", {}),
            "project_structure": final_result.get("project_structure", {}),
            "recommended_tools": final_result.get("recommended_tools", {}),
            "dependencies": final_result.get("dependencies", {}),
        }

        # Build summary
        tech_stack = final_result.get("tech_stack", {})
        languages = tech_stack.get("languages", [])
        frameworks = tech_stack.get("frameworks", [])

        summary = f"Complete project reconnaissance: "
        if languages:
            summary += f"language={', '.join(languages[:3])}; "
        if frameworks:
            summary += f"frame={', '.join(frameworks[:3])}; "
        summary += f"entry point={len(final_result.get('entry_points', []))}a; "
        summary += f"high risk area={len(final_result.get('high_risk_areas', []))}a"

        return self.create_handoff(
            to_agent="analysis",
            summary=summary,
            key_findings=key_findings,
            suggested_actions=suggested_actions,
            attention_points=attention_points,
            priority_areas=final_result.get("high_risk_areas", [])[:15],
            context_data=context_data,
        )
