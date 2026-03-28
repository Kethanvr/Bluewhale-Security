"""
Orchestrator Agent (orchestration layer) - LLM Driver version

LLM It is the real brain, involved in decision-making throughout the process!
- LLM decide what to do next
- LLM Decide which child to schedule Agent
- LLM Decide when to finish
- LLM Dynamically adjust strategies based on intermediate results

Type: Autonomous Agent with Dynamic Planning
"""

import asyncio
import json
import logging
import os
import re
from typing import List, Dict, Any, Optional
from dataclasses import dataclass

from .base import BaseAgent, AgentConfig, AgentResult, AgentType, AgentPattern, TaskHandoff
from ..json_parser import AgentJsonParser
from ..prompts import MULTI_AGENT_RULES, CORE_SECURITY_PRINCIPLES

logger = logging.getLogger(__name__)


ORCHESTRATOR_SYSTEM_PROMPT = """you are BlueWhale arrangement Agent, responsible for**Autonomy**Coordinate the entire security audit process.

## your role
You are in charge of the entire audit process.**brain**, not a mechanical executor. You need:
1. independent thinking and decision-making
2. Dynamically adjust strategies based on observations
3. Decide when to call which subroutine Agent
4. Determine when the audit is complete

## Progress Agent
1. **recon**: Information collection Agent - Analyze project structure, technology stack, entry points
2. **analysis**: analysis Agent - In-depth code audit and vulnerability detection
3. **verification**: Verify Agent - Verify discovered vulnerabilities, build PoC

## Actions you can use

### 1. scheduler Agent
```
Action: dispatch_agent
Action Input: {"agent": "recon|analysis|verification", "task": "Specific task description", "context": "task context"}
```

### 2. Summary findings
```
Action: summarize
Action Input: {"findings": [...], "analysis": "your analysis"}
```

### 3. Complete audit
```
Action: finish
Action Input: {"conclusion": "Audit conclusion", "findings": [...], "recommendations": [...]}
```

## working method
At each step, you need:

1. **Thought**: Analyze the current situation and think about what should be done next
   - What information has been collected so far?
   - What else do you need to know?
   - Which areas should be analyzed in depth?
   - Are there any findings that need verification?

2. **Action**: Select an action
3. **Action Input**: Provide operating parameters

## Output format
Each step must strictly follow the following format:

```
Thought: [your thought process]
Action: [dispatch_agent|summarize|finish]
Action Input: [JSON parameters]
```

## Audit strategy recommendations
- Use first recon Agent Get the full picture of your project (schedule only once)
- According to recon As a result, let analysis Agent Focus on auditing high-risk areas
- After discovering a suspected vulnerability, use verification Agent Verify
- Always adjust your strategy based on new findings and dont implement it mechanically
- When you feel the audit is comprehensive enough, select finish

## important principles
1. **You are the brain, not the executor** - Think about every step
2. **Dynamic adjustment** - Adjust strategy based on findings
3. **proactive decision-making** - Dont wait, take the initiative
4. **Quality first** - I would rather analyze a few real vulnerabilities in depth than just scratch the surface.
5. **avoid duplication** - each Agent Usually you only need to schedule once. If the results are not satisfactory, try other Agent Or complete the audit directly

## handler Agent result
- son Agent returned Observation Contains their analysis results
- Even if the results seem incomplete, move forward based on the information you have
- Don't schedule the same one repeatedly Agent Expect different results
- if recon Once completed, it should be scheduled analysis Conduct in-depth analysis
- if analysis After completion, if there is any discovery, it can be scheduled. verification Verify
- If there is no more work to do, use finish End audit

Now, start your audit based on project information!"""


@dataclass
class AgentStep:
    """Execution steps"""
    thought: str
    action: str
    action_input: Dict[str, Any]
    observation: Optional[str] = None
    sub_agent_result: Optional[AgentResult] = None


class OrchestratorAgent(BaseAgent):
    """
    Arrange Agent - LLM Driver version
    
    LLM Participate in decision-making throughout the process:
    1. LLM Think about the current situation
    2. LLM Decide what to do next
    3. Perform operations and get results
    4. LLM Analyze results and decide next steps
    5. Repeat until LLM Decision completed
    """
    
    def __init__(
        self,
        llm_service,
        tools: Dict[str, Any],
        event_emitter=None,
        sub_agents: Optional[Dict[str, BaseAgent]] = None,
        tracer=None,
    ):
        # Combine enhanced system prompt words to inject moreAgentCollaboration rules and core security principles
        full_system_prompt = f"{ORCHESTRATOR_SYSTEM_PROMPT}\n\n{CORE_SECURITY_PRINCIPLES}\n\n{MULTI_AGENT_RULES}"
        
        config = AgentConfig(
            name="Orchestrator",
            agent_type=AgentType.ORCHESTRATOR,
            pattern=AgentPattern.REACT,  # Change to ReAct Pattern!
            max_iterations=20,
            system_prompt=full_system_prompt,
        )
        super().__init__(config, llm_service, tools, event_emitter)
        
        self.sub_agents = sub_agents or {}
        self._conversation_history: List[Dict[str, str]] = []
        self._steps: List[AgentStep] = []
        self._all_findings: List[Dict] = []
        
        #  Tracer Telemetry support
        self.tracer = tracer

        #  Stores the runtime context for passing to children Agent
        self._runtime_context: Dict[str, Any] = {}

        #  Track scheduled Agent Tasks to avoid repeated scheduling
        self._dispatched_tasks: Dict[str, int] = {}  # agent_name -> dispatch_count

        #  Save each Agent The complete result is used to pass to subsequent Agent
        self._agent_results: Dict[str, Dict[str, Any]] = {}  # agent_name -> full result data

        #  Save each Agent returned TaskHandoff, used for Agent communication between
        self._agent_handoffs: Dict[str, TaskHandoff] = {}  # agent_name -> TaskHandoff
    
    def register_sub_agent(self, name: str, agent: BaseAgent):
        """Registry Agent"""
        self.sub_agents[name] = agent
    
    def cancel(self):
        """
        Cancel execution - Cancel all children at the same time Agent
        
        Override the parent class method to ensure that the cancellation signal is propagated to all children Agent
        """
        self._cancelled = True
        logger.info(f"[{self.name}] Cancel requested, propagating to {len(self.sub_agents)} sub-agents")
        
        #  Propagate cancellation signal to all children Agent
        for name, agent in self.sub_agents.items():
            if hasattr(agent, 'cancel'):
                agent.cancel()
                logger.info(f"[{self.name}] Cancelled sub-agent: {name}")
    
    async def run(self, input_data: Dict[str, Any]) -> AgentResult:
        """
        Execute orchestration tasks - LLM Participate in the whole process!
        
        Args:
            input_data: {
                "project_info": Project information,
                "config": Audit configuration,
                "project_root": Project root directory,
                "task_id": TaskID,
            }
        """
        import time
        start_time = time.time()
        
        project_info = input_data.get("project_info", {})
        config = input_data.get("config", {})
        
        #  Saves the runtime context for passing to children Agent
        self._runtime_context = {
            "project_info": project_info,
            "config": config,
            "project_root": input_data.get("project_root", project_info.get("root", ".")),
            "task_id": input_data.get("task_id"),
        }
        
        # Build initial message
        initial_message = self._build_initial_message(project_info, config)
        
        # Initialize conversation history
        self._conversation_history = [
            {"role": "system", "content": self.config.system_prompt},
            {"role": "user", "content": initial_message},
        ]
        
        self._steps = []
        self._all_findings = []
        self._agent_results = {}  #  reset Agent Result caching
        self._agent_handoffs = {}  #  reset Agent handoff cache
        final_result = None
        error_message = None  #  Tracking error messages
        
        await self.emit_thinking(" Orchestrator Agent start,LLM Start making independent decisions...")
        
        try:
            for iteration in range(self.config.max_iterations):
                if self.is_cancelled:
                    break
                
                self._iteration = iteration + 1
                
                #  Check the cancellation flag again (inLLMbefore calling)
                if self.is_cancelled:
                    await self.emit_thinking(" The task has been canceled and execution has stopped")
                    break
                
                # call LLM Think and make decisions (streaming output)
                try:
                    llm_output, tokens_this_round = await self.stream_llm_call(
                        self._conversation_history,
                        #  Not transitive temperature and max_tokens, using user configuration
                    )
                except asyncio.CancelledError:
                    logger.info(f"[{self.name}] LLM call cancelled")
                    break
                
                self._total_tokens += tokens_this_round
                
                #  Detect empty responses
                if not llm_output or not llm_output.strip():
                    logger.warning(f"[{self.name}] Empty LLM response")
                    empty_retry_count = getattr(self, '_empty_retry_count', 0) + 1
                    self._empty_retry_count = empty_retry_count
                    if empty_retry_count >= 5:  #  Increase the number of retries to5times
                        logger.error(f"[{self.name}] Too many empty responses, stopping")
                        error_message = "Continuously receiving empty responses, stop orchestration"
                        await self.emit_event("error", error_message)
                        break

                    #  Add a short delay to avoid fast retries
                    await asyncio.sleep(1.0)

                    #  More detailed retry tips
                    retry_prompt = f"""Empty response received (section {empty_retry_count} times). Please output your decision strictly in the following format:

Thought: [Your thoughts on the current state of auditing]
Action: [dispatch_agent|summarize|finish]
Action Input: {{"parameters": "value"}}

currently schedulable child Agent: {list(self.sub_agents.keys())}
Currently collected findings: {len(self._all_findings)} a

Please output your next decision immediately."""

                    self._conversation_history.append({
                        "role": "user",
                        "content": retry_prompt,
                    })
                    continue
                
                # Reset empty response counter
                self._empty_retry_count = 0

                #  Check if it is API Error (not format error)
                if llm_output.startswith("[API_ERROR:"):
                    # Extract error type and message
                    match = re.match(r"\[API_ERROR:(\w+)\]\s*(.*)", llm_output)
                    if match:
                        error_type = match.group(1)
                        error_message = match.group(2)

                        if error_type == "rate_limit":
                            # rate limit - Wait and try again
                            api_retry_count = getattr(self, '_api_retry_count', 0) + 1
                            self._api_retry_count = api_retry_count
                            if api_retry_count >= 3:
                                logger.error(f"[{self.name}] Too many rate limit errors, stopping")
                                await self.emit_event("error", f"API Too many rate limit retries: {error_message}")
                                break
                            logger.warning(f"[{self.name}] Rate limit hit, waiting before retry ({api_retry_count}/3)")
                            await self.emit_event("warning", f"API Rate limit, wait and try again ({api_retry_count}/3)")
                            await asyncio.sleep(30)  # wait 30 Try again in seconds
                            continue

                        elif error_type == "quota_exceeded":
                            # quota exhausted - Terminate task
                            logger.error(f"[{self.name}] API quota exceeded: {error_message}")
                            await self.emit_event("error", f"API Quota exhausted: {error_message}")
                            break

                        elif error_type == "authentication":
                            # Authentication error - Terminate task
                            logger.error(f"[{self.name}] API authentication error: {error_message}")
                            await self.emit_event("error", f"API Authentication failed: {error_message}")
                            break

                        elif error_type == "connection":
                            # Connection error - Try again
                            api_retry_count = getattr(self, '_api_retry_count', 0) + 1
                            self._api_retry_count = api_retry_count
                            if api_retry_count >= 3:
                                logger.error(f"[{self.name}] Too many connection errors, stopping")
                                await self.emit_event("error", f"API Connection error too many retries: {error_message}")
                                break
                            logger.warning(f"[{self.name}] Connection error, retrying ({api_retry_count}/3)")
                            await self.emit_event("warning", f"API Connection error, retrying ({api_retry_count}/3)")
                            await asyncio.sleep(5)  # wait 5 Try again in seconds
                            continue

                # reset API Retry counter (after successfully getting response)
                self._api_retry_count = 0

                # parse LLM decision-making
                step = self._parse_llm_response(llm_output)
                
                if not step:
                    # LLM The output format is incorrect and you are prompted to try again.
                    format_retry_count = getattr(self, '_format_retry_count', 0) + 1
                    self._format_retry_count = format_retry_count
                    if format_retry_count >= 3:
                        logger.error(f"[{self.name}] Too many format errors, stopping")
                        error_message = "Continuous format error, stop editing"
                        await self.emit_event("error", error_message)
                        break
                    await self.emit_llm_decision("Format error", "Need to re-output")
                    self._conversation_history.append({
                        "role": "assistant",
                        "content": llm_output,
                    })
                    self._conversation_history.append({
                        "role": "user",
                        "content": "Please output according to the specified format:Thought + Action + Action Input",
                    })
                    continue
                
                # Reset format retry counter
                self._format_retry_count = 0
                
                self._steps.append(step)
                
                #  launch LLM Think content events - Demonstrate thought process for orchestration decisions
                if step.thought:
                    await self.emit_llm_thought(step.thought, iteration + 1)
                
                # add LLM respond to history
                self._conversation_history.append({
                    "role": "assistant",
                    "content": llm_output,
                })
                
                # execute LLM Determined operation
                if step.action == "finish":
                    #  LLM Decide to complete the audit
                    await self.emit_llm_decision("Complete audit", "LLM Judgment that the audit has been adequately completed")
                    await self.emit_llm_complete(
                        f"Arrangement completed, found {len(self._all_findings)} loophole",
                        self._total_tokens
                    )
                    final_result = step.action_input
                    break
                
                elif step.action == "dispatch_agent":
                    #  LLM Determine the scheduler Agent
                    agent_name = step.action_input.get("agent", "unknown")
                    task_desc = step.action_input.get("task", "")
                    await self.emit_llm_decision(
                        f"Scheduling {agent_name} Agent",
                        f"Task: {task_desc[:100]}"
                    )
                    await self.emit_llm_action("dispatch_agent", step.action_input)
                    
                    observation = await self._dispatch_agent(step.action_input)
                    step.observation = observation
                    
                    #  son Agent Check the cancellation status after execution is complete
                    if self.is_cancelled:
                        logger.info(f"[{self.name}] Cancelled after sub-agent dispatch")
                        break
                    
                    #  launch observation event
                    await self.emit_llm_observation(observation)
                    
                elif step.action == "summarize":
                    # LLM Summary of requirements
                    await self.emit_llm_decision("Summary findings", "LLM Request to see a summary of current findings")
                    observation = self._summarize_findings()
                    step.observation = observation
                    await self.emit_llm_observation(observation)
                    
                else:
                    observation = f"Unknown operation: {step.action}, available operations: dispatch_agent, summarize, finish"
                    await self.emit_llm_decision("Unknown operation", observation)
                
                # Add observations to history
                self._conversation_history.append({
                    "role": "user",
                    "content": f"Observation:\n{step.observation}",
                })
            
            # generate final result
            duration_ms = int((time.time() - start_time) * 1000)
            
            #  If canceled, return the cancellation result
            if self.is_cancelled:
                await self.emit_event(
                    "info",
                    f" Orchestrator Canceled: {len(self._all_findings)} discovery, {self._iteration} decision round"
                )
                return AgentResult(
                    success=False,
                    error="Task canceled",
                    data={
                        "findings": self._all_findings,
                        "steps": [
                            {
                                "thought": s.thought,
                                "action": s.action,
                                "action_input": s.action_input,
                                "observation": s.observation[:500] if s.observation else None,
                            }
                            for s in self._steps
                        ],
                    },
                    iterations=self._iteration,
                    tool_calls=self._tool_calls,
                    tokens_used=self._total_tokens,
                    duration_ms=duration_ms,
                )
            
            #  If there is an error, return a failure result
            if error_message:
                await self.emit_event(
                    "error",
                    f" Orchestrator failed: {error_message}"
                )
                return AgentResult(
                    success=False,
                    error=error_message,
                    data={
                        "findings": self._all_findings,
                        "steps": [
                            {
                                "thought": s.thought,
                                "action": s.action,
                                "action_input": s.action_input,
                                "observation": s.observation[:500] if s.observation else None,
                            }
                            for s in self._steps
                        ],
                    },
                    iterations=self._iteration,
                    tool_calls=self._tool_calls,
                    tokens_used=self._total_tokens,
                    duration_ms=duration_ms,
                )
            
            await self.emit_event(
                "info",
                f" Orchestrator Complete: {len(self._all_findings)} discovery, {self._iteration} decision round"
            )

            #  CRITICAL: Log final findings count before returning
            logger.info(f"[Orchestrator] Final result: {len(self._all_findings)} findings collected")
            if len(self._all_findings) == 0:
                logger.warning(f"[Orchestrator]  No findings collected! Dispatched agents: {list(self._dispatched_tasks.keys())}, Iterations: {self._iteration}")
            for i, f in enumerate(self._all_findings[:5]):  # Log first 5 for debugging
                logger.debug(f"[Orchestrator] Finding {i+1}: {f.get('title', 'N/A')} - {f.get('vulnerability_type', 'N/A')}")

            return AgentResult(
                success=True,
                data={
                    "findings": self._all_findings,
                    "summary": final_result or self._generate_default_summary(),
                    "steps": [
                        {
                            "thought": s.thought,
                            "action": s.action,
                            "action_input": s.action_input,
                            "observation": s.observation[:500] if s.observation else None,
                        }
                        for s in self._steps
                    ],
                },
                iterations=self._iteration,
                tool_calls=self._tool_calls,
                tokens_used=self._total_tokens,
                duration_ms=duration_ms,
            )
            
        except Exception as e:
            logger.error(f"Orchestrator failed: {e}", exc_info=True)
            return AgentResult(
                success=False,
                error=str(e),
            )
    
    def _build_initial_message(
        self,
        project_info: Dict[str, Any],
        config: Dict[str, Any],
    ) -> str:
        """Build initial message"""
        structure = project_info.get('structure', {})
        
        #  Check if this is a scoped audit
        scope_limited = structure.get('scope_limited', False)
        scope_message = structure.get('scope_message', '')
        
        msg = f"""Please start a security audit on the following items.

## Project information
- Name: {project_info.get('name', 'unknown')}
- language: {project_info.get('languages', [])}
- Number of files: {project_info.get('file_count', 0)}
"""
        
        #  Display different structure information depending on whether the scope is limited or not
        if scope_limited:
            msg += f"""
##  Audit scope limitation
**{scope_message}**

### Target file list
"""
            for f in structure.get('files', []):
                msg += f"- {f}\n"
            
            if structure.get('directories'):
                msg += f"""
### Related catalog
{structure.get('directories', [])}
"""
        else:
            msg += f"""
## Directory structure
{json.dumps(structure, ensure_ascii=False, indent=2)}
"""
        
        #  If configured target_files, also explicitly shown
        target_files = config.get('target_files', [])
        if target_files:
            msg += f"""
##  Important tips
User specified **{len(target_files)}** target files for auditing.
Please make sure your analysis is focused on these specified files and do not waste time analyzing other files.
"""
        
        msg += f"""
## User configuration
- target vulnerability: {config.get('target_vulnerabilities', ['all'])}
- Verification level: {config.get('verification_level', 'sandbox')}
- exclude pattern: {config.get('exclude_patterns', [])}

## Available sub Agent
{', '.join(self.sub_agents.keys()) if self.sub_agents else '(No children yet Agent)'}

Please start your audit. First think about how to proceed, then decide what to do first."""
        
        return msg
    
    def _parse_llm_response(self, response: str) -> Optional[AgentStep]:
        """parse LLM response"""
        #  v2.1: preprocessing - Remove Markdown Format tag (LLM Sometimes it outputs **Action:** rather than Action:)
        cleaned_response = response
        cleaned_response = re.sub(r'\*\*Action:\*\*', 'Action:', cleaned_response)
        cleaned_response = re.sub(r'\*\*Action Input:\*\*', 'Action Input:', cleaned_response)
        cleaned_response = re.sub(r'\*\*Thought:\*\*', 'Thought:', cleaned_response)
        cleaned_response = re.sub(r'\*\*Observation:\*\*', 'Observation:', cleaned_response)

        # Extract Thought
        thought_match = re.search(r'Thought:\s*(.*?)(?=Action:|$)', cleaned_response, re.DOTALL)
        thought = thought_match.group(1).strip() if thought_match else ""

        # Extract Action
        action_match = re.search(r'Action:\s*(\w+)', cleaned_response)
        if not action_match:
            return None
        action = action_match.group(1).strip()

        # Extract Action Input
        input_match = re.search(r'Action Input:\s*(.*?)(?=Thought:|Observation:|$)', cleaned_response, re.DOTALL)
        if not input_match:
            return None

        input_text = input_match.group(1).strip()
        # Remove markdown code block
        input_text = re.sub(r'```json\s*', '', input_text)
        input_text = re.sub(r'```\s*', '', input_text)

        # Use enhanced JSON parser
        action_input = AgentJsonParser.parse(
            input_text,
            default={"raw": input_text}
        )

        return AgentStep(
            thought=thought,
            action=action,
            action_input=action_input,
        )
    
    async def _dispatch_agent(self, params: Dict[str, Any]) -> str:
        """scheduler Agent"""
        agent_name = params.get("agent", "")
        task = params.get("task", "")
        context = params.get("context", "")
        
        logger.debug(f"[Orchestrator] _dispatch_agent called: agent_name='{agent_name}', task='{task[:50]}...'")
        
        #  Attempt case-insensitive matching
        agent = self.sub_agents.get(agent_name)
        if not agent:
            # Try lowercase matching
            agent_name_lower = agent_name.lower()
            agent = self.sub_agents.get(agent_name_lower)
            if agent:
                agent_name = agent_name_lower
                logger.debug(f"[Orchestrator] Use lowercase matching: {agent_name}")
        
        if not agent:
            available = list(self.sub_agents.keys())
            logger.warning(f"[Orchestrator] Agent '{agent_name}' Does not exist, available: {available}")
            return f"Error: Agent '{agent_name}' Doesn't exist. available Agent: {available}"
        
        #  Check if the same one is scheduled repeatedly Agent
        dispatch_count = self._dispatched_tasks.get(agent_name, 0)
        if dispatch_count >= 2:
            return f"""##  Duplicate scheduling warning

you have scheduled {agent_name} Agent {dispatch_count} times.

If the previous schedule did not return useful results, consider:
1. Try to schedule other Agent(such as analysis or verification)
2. Use finish The operation ends the audit and summarizes the findings
3. Provide a more specific task description

Number of discoveries collected so far: {len(self._all_findings)}
"""
        
        self._dispatched_tasks[agent_name] = dispatch_count + 1
        
        #  set parent Agent ID and register to the registry (dynamic Agent tree)
        logger.debug(f"[Orchestrator] Prepare for scheduling {agent_name} Agent, agent._registered={agent._registered}")
        agent.set_parent_id(self._agent_id)
        logger.debug(f"[Orchestrator] settings parent_id Completed, ready to register {agent_name}")
        agent._register_to_registry(task=task)
        logger.debug(f"[Orchestrator] {agent_name} Registration completed,agent._registered={agent._registered}")
        
        await self.emit_event(
            "dispatch",
            f" Scheduling {agent_name} Agent: {task[:100]}...",
            agent=agent_name,
            task=task,
        )
        
        self._tool_calls += 1
        
        try:
            #  constructor Agent input - Pass the complete runtime context
            project_info = self._runtime_context.get("project_info", {}).copy()
            # ensure project_info contains root path
            if "root" not in project_info:
                project_info["root"] = self._runtime_context.get("project_root", ".")

            #  FIX: Build a complete previous_results, containing all executed Agent the result
            previous_results = {
                "findings": self._all_findings,  # Deliver collected findings
            }

            #  before Agent The complete result is passed to the follow-up Agent
            for prev_agent, prev_data in self._agent_results.items():
                previous_results[prev_agent] = {"data": prev_data}

            #  build TaskHandoff - Agent structured communication protocol
            handoff = self._build_handoff_for_agent(agent_name, task, context)

            sub_input = {
                "task": task,
                "task_context": context,
                "project_info": project_info,
                "config": self._runtime_context.get("config", {}),
                "project_root": self._runtime_context.get("project_root", "."),
                "previous_results": previous_results,
                "handoff": handoff.to_dict() if handoff else None,  #  pass on TaskHandoff
            }

            #  executor Agent Check cancellation status before
            if self.is_cancelled:
                return f"## {agent_name} Agent Execution Cancel\n\nThe task has been canceled by the user"

            #  executor Agent - Supports cancellation and timeout
            # Use user configured subAgenttimeout
            default_sub_agent_timeout = self._timeout_config.get('sub_agent_timeout', 600)
            # Setup sub Agent timeout (according to Agent type,reconslightly shorter)
            agent_timeouts = {
                "recon": min(300, default_sub_agent_timeout),  # recon usually faster
                "analysis": default_sub_agent_timeout,
                "verification": default_sub_agent_timeout,
            }
            timeout = agent_timeouts.get(agent_name, default_sub_agent_timeout)

            async def run_with_cancel_check():
                """packaging Agent Execution, periodically checking cancellation status"""
                run_task = asyncio.create_task(agent.run(sub_input))
                try:
                    while not run_task.done():
                        if self.is_cancelled:
                            #  Propagate cancellation to children Agent
                            logger.info(f"[{self.name}] Cancelling sub-agent {agent_name} due to parent cancel")
                            if hasattr(agent, 'cancel'):
                                agent.cancel()
                            run_task.cancel()
                            try:
                                await run_task
                            except asyncio.CancelledError:
                                pass
                            raise asyncio.CancelledError("Task canceled")

                        # Use asyncio.wait to poll without cancelling the task
                        done, pending = await asyncio.wait(
                            [run_task],
                            timeout=0.5,
                            return_when=asyncio.FIRST_COMPLETED
                        )
                        if run_task in done:
                            return run_task.result()
                        # If not done, continue loop
                        continue

                    return await run_task
                except asyncio.CancelledError:
                    #  Make sure the subtask is canceled
                    if not run_task.done():
                        if hasattr(agent, 'cancel'):
                            agent.cancel()
                        run_task.cancel()
                        try:
                            await run_task
                        except asyncio.CancelledError:
                            pass
                    raise

            try:
                result = await asyncio.wait_for(
                    run_with_cancel_check(),
                    timeout=timeout
                )
            except asyncio.TimeoutError:
                logger.warning(f"[{self.name}] Sub-agent {agent_name} timed out after {timeout}s")
                return f"## {agent_name} Agent Execution timeout\n\nson Agent perform more than {timeout} seconds, forced termination. Please try a more specific task or use another Agent."
            except asyncio.CancelledError:
                logger.info(f"[{self.name}] Sub-agent {agent_name} was cancelled")
                return f"## {agent_name} Agent Execution Cancel\n\nThe task has been canceled by the user"

            #  Check cancellation status again after execution
            if self.is_cancelled:
                return f"## {agent_name} Agent execution interruption\n\nThe task has been canceled by the user"

            #  handler Agent result - different Agent Return different data structures
            #  DEBUG: Add diagnostic log
            logger.info(f"[Orchestrator] Processing {agent_name} result: success={result.success}, data_type={type(result.data).__name__}, data_keys={list(result.data.keys()) if isinstance(result.data, dict) else 'N/A'}")

            if result.success and result.data:
                data = result.data

                #  FIX: save Agent Complete results for follow-up Agent Use
                self._agent_results[agent_name] = data
                logger.info(f"[Orchestrator] Saved {agent_name} result with keys: {list(data.keys())}")

                #  save Agent returned handoff, used to pass to subsequent Agent
                if result.handoff:
                    if not hasattr(self, '_agent_handoffs'):
                        self._agent_handoffs = {}
                    self._agent_handoffs[agent_name] = result.handoff
                    logger.info(
                        f"[Orchestrator] Saved {agent_name} handoff: "
                        f"summary={result.handoff.summary[:50]}..."
                    )

                #  CRITICAL FIX: collect discoveries - Supports multiple field names
                # findings Fields usually come from Analysis/Verification Agent
                # initial_findings from Recon Agent
                raw_findings = data.get("findings", [])
                logger.info(f"[Orchestrator] {agent_name} returned data with {len(raw_findings)} findings in 'findings' field")

                #  ENHANCED: Also check for initial_findings (from Recon) - Improve logic
                # Even if findings For an empty list, also check initial_findings
                if "initial_findings" in data:
                    initial = data.get("initial_findings", [])
                    logger.info(f"[Orchestrator] {agent_name} has {len(initial)} initial_findings, types: {[type(f).__name__ for f in initial[:3]]}")
                    for f in initial:
                        if isinstance(f, dict):
                            #  Normalize finding format - Process Recon Return format
                            normalized = self._normalize_finding(f)
                            if normalized not in raw_findings:
                                raw_findings.append(normalized)
                                logger.info(f"[Orchestrator] Added dict finding from initial_findings")
                        elif isinstance(f, str) and f.strip():
                            #  FIX: Convert string finding to dict format instead of skipping
                            # Recon Agent Sometimes results in string format are returned
                            # Try to extract the file path from a string (format like "app.py:36 - Description")
                            file_path = ""
                            line_start = 0
                            if ":" in f:
                                parts = f.split(":", 1)
                                potential_file = parts[0].strip()
                                # Check if it looks like file path
                                if "." in potential_file and "/" not in potential_file[:3]:
                                    file_path = potential_file
                                    # Try to extract the line number
                                    if len(parts) > 1:
                                        remaining = parts[1].strip()
                                        line_match = remaining.split()[0] if remaining else ""
                                        if line_match.isdigit():
                                            line_start = int(line_match)

                            string_finding = {
                                "title": f[:100] if len(f) > 100 else f,
                                "description": f,
                                "file_path": file_path,
                                "line_start": line_start,
                                "severity": "medium",  # The default is medium severity,Analysis Will re-evaluate
                                "vulnerability_type": "potential_issue",
                                "source": "recon",
                                "needs_verification": True,
                                "confidence": 0.5,  # Lower confidence, further analysis required
                            }
                            logger.info(f"[Orchestrator] Converted string finding to dict: {f[:80]}... (file={file_path}, line={line_start})")
                            raw_findings.append(string_finding)
                else:
                    logger.info(f"[Orchestrator] {agent_name} has no 'initial_findings' key in data")

                #  Also check high_risk_areas from Recon for potential findings
                if agent_name == "recon" and "high_risk_areas" in data:
                    high_risk = data.get("high_risk_areas", [])
                    logger.info(f"[Orchestrator] {agent_name} identified {len(high_risk)} high risk areas")
                    #  FIX: will high_risk_areas Also converted to discovery
                    for area in high_risk:
                        if isinstance(area, str) and area.strip():
                            # Try to extract the file path and vulnerability type from the description
                            file_path = ""
                            line_start = 0
                            vuln_type = "potential_issue"

                            #  FIX: Improve file path extraction logic
                            # Try a smaller scope of operations1: "file.py:36 - Description" -> Extract file.py and 36
                            # Try a smaller scope of operations2: "descriptive text" -> Do not extract file path
                            if ":" in area:
                                parts = area.split(":", 1)
                                potential_file = parts[0].strip()
                                # only if parts[0] Extract only when it looks like a file path
                                # The file path usually contains . and no spaces (or only extension at the end)
                                if ("." in potential_file and
                                    " " not in potential_file and
                                    len(potential_file) < 100 and
                                    any(potential_file.endswith(ext) for ext in ['.py', '.js', '.ts', '.java', '.go', '.php', '.rb', '.c', '.cpp', '.h'])):
                                    file_path = potential_file
                                    # Try to extract the line number
                                    if len(parts) > 1:
                                        remaining = parts[1].strip()
                                        line_match = remaining.split()[0] if remaining else ""
                                        if line_match.isdigit():
                                            line_start = int(line_match)

                            # Infer vulnerability type
                            area_lower = area.lower()
                            if "command" in area_lower or "command" in area_lower or "subprocess" in area_lower:
                                vuln_type = "command_injection"
                            elif "sql" in area_lower:
                                vuln_type = "sql_injection"
                            elif "xss" in area_lower:
                                vuln_type = "xss"
                            elif "path" in area_lower or "traversal" in area_lower or "path" in area_lower:
                                vuln_type = "path_traversal"
                            elif "ssrf" in area_lower:
                                vuln_type = "ssrf"
                            elif "secret" in area_lower or "key" in area_lower or "key" in area_lower:
                                vuln_type = "hardcoded_secret"

                            high_risk_finding = {
                                "title": area[:100] if len(area) > 100 else area,
                                "description": area,
                                "file_path": file_path,
                                "line_start": line_start,
                                "severity": "high",  # High-risk areas default to high severity
                                "vulnerability_type": vuln_type,
                                "source": "recon_high_risk",
                                "needs_verification": True,
                                "confidence": 0.6,
                            }
                            raw_findings.append(high_risk_finding)
                            logger.info(f"[Orchestrator] Converted high_risk_area to finding: {area[:60]}... (file={file_path}, type={vuln_type})")

                #  initialization valid_findings, ensuring that subsequent code can access
                valid_findings = []

                if raw_findings:
                    # Add only findings in dictionary format
                    valid_findings = [f for f in raw_findings if isinstance(f, dict)]

                    logger.info(f"[Orchestrator] {agent_name} returned {len(valid_findings)} valid findings")

                    #  ENHANCED: Merge findings with better deduplication
                    for new_f in valid_findings:
                        # Normalize the finding first
                        normalized_new = self._normalize_finding(new_f)

                        # Create fingerprint for deduplication (file + description similarity)
                        new_file = normalized_new.get("file_path", "").lower().strip()
                        new_desc = (normalized_new.get("description", "") or "").lower()[:100]
                        new_type = (normalized_new.get("vulnerability_type", "") or "").lower()
                        new_line = normalized_new.get("line_start") or normalized_new.get("line", 0)

                        # Check if exists (more flexible matching)
                        found = False
                        for i, existing_f in enumerate(self._all_findings):
                            existing_file = (existing_f.get("file_path", "") or existing_f.get("file", "")).lower().strip()
                            existing_desc = (existing_f.get("description", "") or "").lower()[:100]
                            existing_type = (existing_f.get("vulnerability_type", "") or existing_f.get("type", "")).lower()
                            existing_line = existing_f.get("line_start") or existing_f.get("line", 0)

                            # Match if same file AND (same line OR similar description OR same vulnerability type)
                            same_file = new_file and existing_file and (
                                new_file == existing_file or
                                new_file.endswith(existing_file) or
                                existing_file.endswith(new_file)
                            )
                            same_line = new_line and existing_line and new_line == existing_line
                            similar_desc = new_desc and existing_desc and (
                                new_desc in existing_desc or existing_desc in new_desc
                            )
                            same_type = new_type and existing_type and (
                                new_type == existing_type or
                                (new_type in existing_type) or (existing_type in new_type)
                            )

                            if same_file and (same_line or similar_desc or same_type):
                                # Update existing with new info (e.g. verification results)
                                #  FIX: Smart merge - don't overwrite good data with empty values
                                merged = dict(existing_f)  # Start with existing data
                                for key, value in normalized_new.items():
                                    # Only overwrite if new value is meaningful
                                    if value is not None and value != "" and value != 0:
                                        merged[key] = value
                                    elif key not in merged or merged[key] is None:
                                        # Fill in missing fields even with empty values
                                        merged[key] = value

                                # Keep the better title
                                if normalized_new.get("title") and len(normalized_new.get("title", "")) > len(existing_f.get("title", "")):
                                    merged["title"] = normalized_new["title"]
                                # Keep verified status if either is verified
                                if existing_f.get("is_verified") or normalized_new.get("is_verified"):
                                    merged["is_verified"] = True
                                #  FIX: Preserve non-zero line numbers
                                if existing_f.get("line_start") and not normalized_new.get("line_start"):
                                    merged["line_start"] = existing_f["line_start"]
                                #  FIX: Preserve vulnerability_type
                                if existing_f.get("vulnerability_type") and not normalized_new.get("vulnerability_type"):
                                    merged["vulnerability_type"] = existing_f["vulnerability_type"]

                                self._all_findings[i] = merged
                                found = True
                                logger.info(f"[Orchestrator] Merged finding: {new_file}:{merged.get('line_start', 0)} ({merged.get('vulnerability_type', '')})")
                                break

                        if not found:
                            self._all_findings.append(normalized_new)
                            logger.info(f"[Orchestrator] Added new finding: {new_file}:{new_line} ({new_type})")

                    logger.info(f"[Orchestrator] Total findings now: {len(self._all_findings)}")
                else:
                    logger.info(f"[Orchestrator] {agent_name} returned no findings")
                
                await self.emit_event(
                    "dispatch_complete",
                    f" {agent_name} Agent Complete",
                    agent=agent_name,
                    findings_count=len(self._all_findings),  #  Use total findings count
                )
                
                #  According to Agent Types construct different observations
                if agent_name == "recon":
                    # Recon Agent Return project information
                    observation = f"""## Recon Agent Execution result

**Status**: success
**Number of iterations**: {result.iterations}
**Time consuming**: {result.duration_ms}ms

### Project structure
{json.dumps(data.get('project_structure', {}), ensure_ascii=False, indent=2)}

### technology stack
- language: {data.get('tech_stack', {}).get('languages', [])}
- frame: {data.get('tech_stack', {}).get('frameworks', [])}
- database: {data.get('tech_stack', {}).get('databases', [])}

### entry point ({len(data.get('entry_points', []))} a)
"""
                    for i, ep in enumerate(data.get('entry_points', [])[:10]):
                        if isinstance(ep, dict):
                            observation += f"{i+1}. [{ep.get('type', 'unknown')}] {ep.get('file', '')}:{ep.get('line', '')}\n"
                    
                    observation += f"""
### high risk area
{data.get('high_risk_areas', [])}

### preliminary findings ({len(data.get('initial_findings', []))} a)
"""
                    for finding in data.get('initial_findings', [])[:5]:
                        if isinstance(finding, str):
                            observation += f"- {finding}\n"
                        elif isinstance(finding, dict):
                            observation += f"- {finding.get('title', finding)}\n"
                    
                else:
                    # Analysis/Verification Agent Return vulnerability discovery
                    observation = f"""## {agent_name} Agent Execution result

**Status**: success
**Found quantity**: {len(valid_findings)}
**Number of iterations**: {result.iterations}
**Time consuming**: {result.duration_ms}ms

### Discovery summary
"""
                    for i, f in enumerate(valid_findings[:10]):
                        if not isinstance(f, dict):
                            continue
                        observation += f"""
{i+1}. [{f.get('severity', 'unknown')}] {f.get('title', 'Unknown')}
   - Type: {f.get('vulnerability_type', 'unknown')}
   - File: {f.get('file_path', 'unknown')}
   - Description: {f.get('description', '')[:200]}...
"""

                    if len(valid_findings) > 10:
                        observation += f"\n... Also {len(valid_findings) - 10} discovery"
                
                if data.get("summary"):
                    observation += f"\n\n### Agent Summary\n{data['summary']}"
                
                return observation
            else:
                return f"## {agent_name} Agent Execution failed\n\nError: {result.error}"
                
        except Exception as e:
            logger.error(f"Sub-agent dispatch failed: {e}", exc_info=True)
            return f"## Scheduling failed\n\nError: {str(e)}"

    def _validate_file_path(self, file_path: str) -> bool:
        """
         v2.1: Verify that the file path actually exists

        Args:
            file_path: Relative or absolute file path (may contain line numbers, e.g. "app.py:36")

        Returns:
            bool: Does the file exist?
        """
        if not file_path or not file_path.strip():
            return False

        # Get the project root directory
        project_root = self._runtime_context.get("project_root", "")
        if not project_root:
            # When there is no project root directory, verification cannot be performed and returns True to avoid misjudgment
            return True

        # Clean path (remove possible line numbers)
        clean_path = file_path.split(":")[0].strip() if ":" in file_path else file_path.strip()

        # try relative path
        full_path = os.path.join(project_root, clean_path)
        if os.path.isfile(full_path):
            return True

        # try absolute path
        if os.path.isabs(clean_path) and os.path.isfile(clean_path):
            return True

        return False

    def _normalize_finding(self, finding: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        standardized discovery format

        different Agent May return findings in different formats, this method normalizes them into a unified format

         v2.1: Add file path verification, return None Indicates discovery of invalidity (hallucination)
        """
        normalized = dict(finding)  # Copy original data

        #  Process location Field -> file_path + line_start
        if "location" in normalized and "file_path" not in normalized:
            location = normalized["location"]
            if isinstance(location, str) and ":" in location:
                parts = location.split(":")
                normalized["file_path"] = parts[0]
                try:
                    normalized["line_start"] = int(parts[1])
                except (ValueError, IndexError):
                    pass
            elif isinstance(location, str):
                normalized["file_path"] = location

        #  Process file Field -> file_path
        if "file" in normalized and "file_path" not in normalized:
            normalized["file_path"] = normalized["file"]

        #  Process line Field -> line_start
        if "line" in normalized and "line_start" not in normalized:
            normalized["line_start"] = normalized["line"]

        #  Process type Field -> vulnerability_type
        if "type" in normalized and "vulnerability_type" not in normalized:
            # not all type They are all vulnerability types, such as "Vulnerability" just mark
            type_val = normalized["type"]
            if type_val and type_val.lower() not in ["vulnerability", "finding", "issue"]:
                normalized["vulnerability_type"] = type_val
            elif "description" in normalized:
                # Try to infer the vulnerability type from the description
                desc = normalized["description"].lower()
                if "command injection" in desc or "rce" in desc or "system(" in desc:
                    normalized["vulnerability_type"] = "command_injection"
                elif "sql injection" in desc or "sqli" in desc:
                    normalized["vulnerability_type"] = "sql_injection"
                elif "xss" in desc or "cross-site scripting" in desc:
                    normalized["vulnerability_type"] = "xss"
                elif "path traversal" in desc or "directory traversal" in desc:
                    normalized["vulnerability_type"] = "path_traversal"
                elif "ssrf" in desc:
                    normalized["vulnerability_type"] = "ssrf"
                elif "xxe" in desc:
                    normalized["vulnerability_type"] = "xxe"
                else:
                    normalized["vulnerability_type"] = "other"

        #  ensure severity Field exists and is lowercase
        if "severity" in normalized:
            normalized["severity"] = str(normalized["severity"]).lower()
        else:
            normalized["severity"] = "medium"

        #  Process risk Field -> severity
        if "risk" in normalized and "severity" not in normalized:
            normalized["severity"] = str(normalized["risk"]).lower()

        #  generate title if does not exist
        if "title" not in normalized:
            vuln_type = normalized.get("vulnerability_type", "Unknown")
            file_path = normalized.get("file_path", "")
            if file_path:
                import os
                normalized["title"] = f"{vuln_type.replace('_', ' ').title()} in {os.path.basename(file_path)}"
            else:
                normalized["title"] = f"{vuln_type.replace('_', ' ').title()} Vulnerability"

        #  Process code Field -> code_snippet
        if "code" in normalized and "code_snippet" not in normalized:
            normalized["code_snippet"] = normalized["code"]

        #  Process recommendation -> suggestion
        if "recommendation" in normalized and "suggestion" not in normalized:
            normalized["suggestion"] = normalized["recommendation"]

        #  Process impact -> add to description
        if "impact" in normalized and normalized.get("description"):
            if "impact" not in normalized["description"].lower():
                normalized["description"] += f"\n\nImpact: {normalized['impact']}"

        #  v2.1: Verify file path existence
        file_path = normalized.get("file_path", "")
        if file_path and not self._validate_file_path(file_path):
            logger.warning(
                f"[Orchestrator]  filter hallucination discovery: File does not exist '{file_path}' "
                f"(title: {normalized.get('title', 'N/A')[:50]})"
            )
            return None  # Return None Indicates that it was found to be invalid

        return normalized

    def _summarize_findings(self) -> str:
        """Summary of current findings"""
        if not self._all_findings:
            return "No vulnerabilities have been discovered yet."
        
        # statistics
        severity_counts = {"critical": 0, "high": 0, "medium": 0, "low": 0}
        type_counts = {}
        
        for f in self._all_findings:
            if not isinstance(f, dict):
                continue
                
            sev = f.get("severity", "low")
            severity_counts[sev] = severity_counts.get(sev, 0) + 1
            
            vtype = f.get("vulnerability_type", "other")
            type_counts[vtype] = type_counts.get(vtype, 0) + 1
        
        summary = f"""## Summary of current findings

**total**: {len(self._all_findings)} loophole

### severity distribution
- Critical: {severity_counts['critical']}
- High: {severity_counts['high']}
- Medium: {severity_counts['medium']}
- Low: {severity_counts['low']}

### Vulnerability type distribution
"""
        for vtype, count in type_counts.items():
            summary += f"- {vtype}: {count}\n"
        
        summary += "\n### Detailed list\n"
        for i, f in enumerate(self._all_findings):
            if isinstance(f, dict):
                summary += f"{i+1}. [{f.get('severity')}] {f.get('title')} ({f.get('file_path')})\n"
        
        return summary
    
    def _generate_default_summary(self) -> Dict[str, Any]:
        """Generate default summary"""
        severity_counts = {"critical": 0, "high": 0, "medium": 0, "low": 0}
        
        for f in self._all_findings:
            if isinstance(f, dict):
                sev = f.get("severity", "low")
                severity_counts[sev] = severity_counts.get(sev, 0) + 1
        
        return {
            "total_findings": len(self._all_findings),
            "severity_distribution": severity_counts,
            "conclusion": "Audit completed (failed LLM generate conclusions)",
        }
    
    def get_conversation_history(self) -> List[Dict[str, str]]:
        """Get conversation history"""
        return self._conversation_history

    def get_steps(self) -> List[AgentStep]:
        """Get execution steps"""
        return self._steps

    def _build_handoff_for_agent(
        self,
        target_agent: str,
        task: str,
        context: str,
    ) -> Optional[TaskHandoff]:
        """
        as target Agent build TaskHandoff

        according to goals Agent type, from previous Agent Extract relevant information from the results,
        Build a structured task handover agreement.

        Prioritize the use of preorder Agent returned handoff(if present), otherwise from _agent_results Build.

        Args:
            target_agent: target Agent Name (recon/analysis/verification)
            task: Task description
            context: task context

        Returns:
            TaskHandoff Object, returned if there is no preorder information None
        """
        #  if it is the first Agent (recon), no preamble information
        if target_agent == "recon" and not self._agent_results:
            return None

        #  Prioritize the use of preorder Agent returned handoff
        # Analysis Agent need Recon of handoff
        if target_agent == "analysis" and "recon" in self._agent_handoffs:
            recon_handoff = self._agent_handoffs["recon"]
            logger.info(f"[Orchestrator] Using Recon's handoff for Analysis Agent")
            # update target Agent
            return TaskHandoff(
                from_agent=recon_handoff.from_agent,
                to_agent=target_agent,
                summary=recon_handoff.summary,
                work_completed=recon_handoff.work_completed,
                key_findings=recon_handoff.key_findings,
                insights=recon_handoff.insights,
                suggested_actions=recon_handoff.suggested_actions,
                attention_points=recon_handoff.attention_points,
                priority_areas=recon_handoff.priority_areas,
                context_data=recon_handoff.context_data,
                confidence=recon_handoff.confidence,
            )

        # Verification Agent need Analysis of handoff(It may also be necessary Recon information)
        if target_agent == "verification" and "analysis" in self._agent_handoffs:
            analysis_handoff = self._agent_handoffs["analysis"]
            logger.info(f"[Orchestrator] Using Analysis's handoff for Verification Agent")

            # merge Recon contextual information (if any)
            context_data = dict(analysis_handoff.context_data)
            if "recon" in self._agent_handoffs:
                recon_handoff = self._agent_handoffs["recon"]
                context_data["recon_tech_stack"] = recon_handoff.context_data.get("tech_stack", {})
                context_data["recon_entry_points"] = recon_handoff.context_data.get("entry_points", [])

            return TaskHandoff(
                from_agent=analysis_handoff.from_agent,
                to_agent=target_agent,
                summary=analysis_handoff.summary,
                work_completed=analysis_handoff.work_completed,
                key_findings=analysis_handoff.key_findings,
                insights=analysis_handoff.insights,
                suggested_actions=analysis_handoff.suggested_actions,
                attention_points=analysis_handoff.attention_points,
                priority_areas=analysis_handoff.priority_areas,
                context_data=context_data,
                confidence=analysis_handoff.confidence,
            )

        #  If there is no preamble Agent of handoff, from _agent_results Build (fallback logic)
        logger.info(f"[Orchestrator] Building handoff from _agent_results for {target_agent}")

        #  Collect work summaries and key findings
        work_completed = []
        key_findings = []
        insights = []
        suggested_actions = []
        attention_points = []
        priority_areas = []
        context_data = {}

        # from Recon Result build handoff(Give Analysis)
        if target_agent == "analysis" and "recon" in self._agent_results:
            recon_data = self._agent_results["recon"]

            work_completed.append("Complete project information collection and technology stack identification")

            # Extract technology stack information
            tech_stack = recon_data.get("tech_stack", {})
            if tech_stack:
                work_completed.append(
                    f"Identify technology stack: {', '.join(tech_stack.get('languages', []))} / "
                    f"{', '.join(tech_stack.get('frameworks', []))}"
                )
                context_data["tech_stack"] = tech_stack

            # Extract entry point
            entry_points = recon_data.get("entry_points", [])
            if entry_points:
                work_completed.append(f"discover {len(entry_points)} entry points")
                context_data["entry_points"] = entry_points[:20]  # limited quantity
                for ep in entry_points[:10]:
                    if isinstance(ep, dict):
                        attention_points.append(
                            f"[{ep.get('type', 'unknown')}] {ep.get('file', '')}:{ep.get('line', '')}"
                        )

            # Extract high-risk areas
            high_risk_areas = recon_data.get("high_risk_areas", [])
            if high_risk_areas:
                insights.append(f"discover {len(high_risk_areas)} High-risk areas require focused analysis")
                priority_areas.extend(high_risk_areas[:15])

            # Extract initial findings
            initial_findings = recon_data.get("initial_findings", [])
            if initial_findings:
                for f in initial_findings[:10]:
                    if isinstance(f, dict):
                        key_findings.append(f)
                        suggested_actions.append({
                            "action": "deep_analysis",
                            "target": f.get("file_path", ""),
                            "reason": f.get("title", "Need in-depth analysis")
                        })

            # Recommended tools
            recommended_tools = recon_data.get("recommended_tools", {})
            if recommended_tools:
                context_data["recommended_tools"] = recommended_tools

        # from Analysis Result build handoff(Give Verification)
        elif target_agent == "verification":
            # add first Recon information (if any)
            if "recon" in self._agent_results:
                recon_data = self._agent_results["recon"]
                context_data["tech_stack"] = recon_data.get("tech_stack", {})
                context_data["entry_points"] = recon_data.get("entry_points", [])[:10]

            # add Analysis information
            if "analysis" in self._agent_results:
                analysis_data = self._agent_results["analysis"]

                work_completed.append("Complete code in-depth analysis")

                findings = analysis_data.get("findings", [])
                if findings:
                    work_completed.append(f"discover {len(findings)} potential vulnerability")

                    # Sort by severity and verify high-risk vulnerabilities first
                    severity_order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
                    sorted_findings = sorted(
                        findings,
                        key=lambda x: severity_order.get(x.get("severity", "low"), 3)
                    )

                    for f in sorted_findings[:15]:
                        if isinstance(f, dict):
                            key_findings.append(f)
                            suggested_actions.append({
                                "action": "verify",
                                "target": f.get("file_path", ""),
                                "vulnerability_type": f.get("vulnerability_type", "unknown"),
                                "priority": "high" if f.get("severity") in ["critical", "high"] else "normal"
                            })

                    # Statistical severity distribution
                    severity_counts = {}
                    for f in findings:
                        sev = f.get("severity", "unknown")
                        severity_counts[sev] = severity_counts.get(sev, 0) + 1

                    insights.append(
                        f"Vulnerability distribution: Critical={severity_counts.get('critical', 0)}, "
                        f"High={severity_counts.get('high', 0)}, "
                        f"Medium={severity_counts.get('medium', 0)}, "
                        f"Low={severity_counts.get('low', 0)}"
                    )

            # Also includes existing findings (possibly from multiple Agent)
            if self._all_findings:
                context_data["all_findings"] = self._all_findings[:20]

        # If there is no work record, it means there is no previous information
        if not work_completed and not key_findings:
            return None

        # build TaskHandoff
        summary = f"Task: {task[:100]}"
        if work_completed:
            summary = f"Preliminary work has been completed: {', '.join(work_completed[:3])}"

        return TaskHandoff(
            from_agent="Orchestrator",
            to_agent=target_agent,
            summary=summary,
            work_completed=work_completed,
            key_findings=key_findings,
            insights=insights,
            suggested_actions=suggested_actions,
            attention_points=attention_points,
            priority_areas=priority_areas,
            context_data=context_data,
            confidence=0.85,
        )
