import asyncio
import logging
import re
import time
import uuid
from typing import Any, Dict, Optional

import logfire
from pydantic import ValidationError

from app.core.config import settings
from app.core.logging.prompt_audit import prompt_audit_logger
from app.core.pubsub import pubsub_manager
from app.services.cover_letter.fact_check import (
    correction_prompt,
    find_unsupported_facts,
)
from app.services.cover_letter.job_brief import JobBrief, create_job_brief
from app.services.cover_letter.letter_judge import judge_letters
from app.services.cover_letter.letter_prompt import build_letter_prompt
from app.services.cover_letter.letter_selection import Candidate, select_letter
from app.services.cover_letter.prompt_context import clean_job_text
from app.services.cover_letter.quality_checks import QualityIssue, check_letter
from app.services.cover_letter.style_guide import (
    LETTER_WORDS,
    LOCAL_LETTER_WORDS,
    sign_letter,
)
from app.services.platform.agents import create_extraction_agent, create_writing_agent
from app.services.platform.llm_provider_service import (
    classify_provider_error,
    llm_provider_service,
)

# Sign-off phrases (English, German, French, Spanish) that start a signature block.
_SIGN_OFFS = (
    r"(?:yours\s+)?(?:very\s+)?sincerely(?:\s+yours)?",
    r"yours\s+(?:faithfully|truly)",
    r"respectfully(?:\s+yours)?",
    r"(?:with\s+)?(?:best|kind|kindest|warm)\s+regards",
    r"mit\s+(?:freundlichen|besten|herzlichen)\s+gr(?:ü|ue)(?:ß|ss)en",
    r"(?:freundliche|beste|herzliche|viele)\s+gr(?:ü|ue)(?:ß|ss)e",
    r"(?:bien\s+)?cordialement",
    r"bien\s+à\s+vous",
    r"(?:sincères\s+salutations|salutations\s+distinguées)",
    r"(?:muy\s+)?atentamente",
    r"cordialmente",
    r"(?:un\s+)?cordial\s+saludo",
    r"suyo\s+sinceramente",
)

# A sign-off line holds the phrase and, at most, a name. The name part is
# case-sensitive so that prose such as "Sincerely believing in ..." is kept.
_SIGN_OFF_LINE = re.compile(
    rf"^(?i:{'|'.join(_SIGN_OFFS)})[\s,;.:!]*"
    r"(?:(?:aus|von|van|der|den|de|du|del|da|di|la)\s+|[\[A-ZÀ-ÖØ-Þ]\S*\s*){0,6}$"
)

# French letters close with a full sentence that takes the place of a sign-off.
_FRENCH_CLOSING_LINE = re.compile(
    r"^(?:je\s+vous\s+prie\s+d'agréer|veuillez\s+agréer)\b", re.IGNORECASE
)

# Upper limit for the wait when no usable letter has arrived.
_RACE_TIMEOUT_SECONDS = 60.0

# A slow rewrite must not cost a letter that is already finished.
_REWRITE_TIMEOUT_SECONDS = 20.0

# A signature is only looked for in the last few non-empty lines of a letter.
_SIGNATURE_WINDOW = 8


def find_signature_start(lines: list[str]) -> Optional[int]:
    """Return the index of the line where the sign-off begins, or None."""
    content_indexes = [i for i, line in enumerate(lines) if line.strip()]
    for i in content_indexes[-_SIGNATURE_WINDOW:]:
        line = lines[i].strip()
        if _SIGN_OFF_LINE.match(line) or _FRENCH_CLOSING_LINE.match(line):
            return i
    return None


class LLMService:
    """Service for generating cover letters using Pydantic AI Agents"""

    def __init__(self):
        # Configuration
        self.ollama_host = settings.OLLAMA_HOST
        self.ollama_model_name = settings.OLLAMA_MODEL

        self.provider_service = llm_provider_service

        # Initialize Agents
        self.local_writer = create_writing_agent(
            self.ollama_model_name, is_remote=False
        )
        self.remote_writer = None
        self.remote_writer_2 = None

        # Remote agents are now created dynamically per request based on active provider
        # to support failover.

        # Extraction Agent (Use local for privacy/speed usually, or remote if configured)
        # Using local for parsing to save free tier limits
        self.extractor = create_extraction_agent(
            self.ollama_model_name, base_url=self.ollama_host
        )

        self.alternatives_store = {}  # Simple in-memory store
        self.background_tasks = set()

    def cleanup(self):
        """Cancel all running background tasks"""
        for task in self.background_tasks:
            task.cancel()
        self.background_tasks.clear()

    @staticmethod
    def clean_model_output(text: str) -> str:
        """
        Heuristically clean the model output to remove headers, addresses,
        and signatures that the model might have hallucinated.
        Also sanitizes Unicode characters that cause rendering issues in PDFs.
        """
        # --- Phase 0: Sanitize problematic Unicode characters ---
        # LLMs frequently emit special hyphens, smart quotes, and zero-width
        # characters that ReportLab's built-in fonts can't render (black boxes).
        from app.services.cover_letter.templates.base import BaseTemplate

        text = BaseTemplate.sanitize_text(text)

        lines = text.strip().split("\n")

        # 1. Strip Header Junk (Addresses, Dates, Names at the top)
        # Strategy: Skip lines until we find a likely Salutation or the Body start
        start_index = 0
        # salutations (handle trailing colon or comma)
        salutation_regex = r"^(Dear|Hi|Hello|Sehr|Hallo|Guten|Madame|Monsieur|Bonjour|Estimado|Estimada|Buenos|Buenas|Hola|A quien corresponda)\b"

        for i, line in enumerate(lines[:15]):  # Only check first 15 lines
            line_str = line.strip()
            if not line_str:
                continue

            # Stop if we hit a Salutation
            if re.match(salutation_regex, line_str, re.IGNORECASE):
                start_index = i
                break

            # Stop if we hit a paragraph that looks like a body (long enough)
            if len(line_str) > 100:
                start_index = i
                break

            # Otherwise, assume it's header junk and skip
            if i == 14:
                start_index = 0

        # If we found a specific start point, use it.
        if start_index > 0:
            lines = lines[start_index:]

        # 2. Strip Footer/Signature
        # Only a sign-off on its own line near the end counts as a signature, so
        # "I sincerely believe ..." inside a paragraph never truncates the letter.
        lines = lines[: find_signature_start(lines)]

        return "\n".join(lines).strip()

    async def extract_contact_info(self, text: str) -> Dict[str, Any]:
        """
        Extract contact info using Pydantic AI Agent
        """
        with logfire.span("Contact Info Extraction"):
            try:
                # Agent.run is async
                logfire.info("Starting contact extraction")
                result = await self.extractor.run(text)
                data = result.output.model_dump()

                # Capture usage
                usage = result.usage()
                logfire.info("Extraction usage", tokens=usage.total_tokens)

                # Robustness: Backfill first/surname from name if missing
                full_name = data.get("name", "").strip()
                if full_name:
                    if not data.get("first_name"):
                        parts = full_name.split(" ")
                        if parts:
                            data["first_name"] = parts[0]

                    if not data.get("surname"):
                        parts = full_name.split(" ")
                        if len(parts) > 1:
                            # Join all remaining parts as surname
                            data["surname"] = " ".join(parts[1:])

                return data
            except ValidationError as e:
                logfire.error("Extraction validation failed", error=str(e))
                prompt_audit_logger.log_failure(
                    context="Contact Extraction (Validation)",
                    raw_output="N/A (Managed by Pydantic AI)",
                    error=str(e),
                    model_name=self.ollama_model_name,
                )
                return {}
            except Exception as e:
                logfire.error("Extraction failed", error=str(e))
                prompt_audit_logger.log_failure(
                    context="Contact Extraction (Generic)",
                    raw_output="N/A (Managed by Pydantic AI)",
                    error=str(e),
                    model_name=self.ollama_model_name,
                )
                return {}

    async def _create_brief(
        self, job_id: str, job_description: str, background: str
    ) -> Optional[JobBrief]:
        """Match the job with the CV. Returns None when that is not possible."""
        config = self.provider_service.get_provider_config()
        has_auth = bool(config.get("api_key") or config.get("strip_auth_header"))
        if not (settings.JOB_BRIEF_ENABLED and has_auth):
            return None  # The local model alone would be too slow for an extra step
        if not (job_description and background):
            return None

        await pubsub_manager.notify(
            {
                "job_id": job_id,
                "status": "generating",
                "step": "matching",
                "message": "Matching your experience with the job...",
            }
        )
        start = time.perf_counter()
        logger = logging.getLogger("app.services.cover_letter.llm_service")
        try:
            brief = await asyncio.wait_for(
                create_job_brief(job_description, background, config),
                timeout=settings.JOB_BRIEF_TIMEOUT_SECONDS,
            )
        except Exception as e:
            logger.warning(f"Continuing without a job brief: {type(e).__name__}")
            return None
        proven = sum(bool(match.evidence) for match in brief.matches)
        logger.info(
            f"Job brief ready after {time.perf_counter() - start:.2f}s: "
            f"{proven} of {len(brief.matches)} requirements have evidence"
        )
        return brief

    async def generate_cover_letter(
        self,
        job_description: str,
        job_title: str,
        company: str,
        requirements: list[str],
        job_id: str,  # Required for tracking
        user_name: str = "",
        user_skills: str = "",
        context_text: Optional[str] = None,
        custom_instructions: Optional[str] = None,
        language: str = "english",
    ) -> tuple[str, str, str]:
        """
        Generate cover letter with race mode (Local vs Remote) and multi-tier failover.
        """
        logfire.info("Generate Cover Letter start", job_id=job_id)
        logger = logging.getLogger("app.services.cover_letter.llm_service")

        facts = [custom_instructions, user_skills, context_text]
        background = "\n\n".join(filter(None, facts))
        brief = await self._create_brief(job_id, job_description, background)

        details = {
            "job_title": job_title,
            "company": company,
            "job_description": job_description,
            "requirements": requirements,
            "user_skills": user_skills,
            "context_text": context_text,
            "custom_instructions": custom_instructions,
            "language": language,
            "brief": brief,
        }
        prompt = build_letter_prompt(**details, is_remote=True)
        local_prompt = build_letter_prompt(**details, is_remote=False)

        def find_unverified(body: str) -> list[str]:
            """Claims that neither the job nor the candidate's material supports."""
            if not background:
                return []
            known = [job_title, company, job_description, *requirements, background]
            return find_unsupported_facts(body, known)

        def to_candidate(body: str, source: str, words=LETTER_WORDS, usage=None):
            """Check a cleaned letter body and add the sign-off."""
            issues = check_letter(body, language, company, words)
            unverified = find_unverified(body)
            if unverified:
                issues.append(
                    QualityIssue("unsupported_fact", f"{len(unverified)} claims")
                )
            return Candidate(
                source=source,
                body=body,
                text=sign_letter(body, language, user_name),
                usage=usage,
                issues=issues,
                unverified_facts=unverified,
            )

        # Dynamic retry budget across configured failover tiers
        chain = (
            self.provider_service.get_failover_chain()
            if hasattr(self.provider_service, "get_failover_chain")
            else []
        )
        max_retries = max(1, len(chain) - 1) if isinstance(chain, list) and chain else 1
        attempt = 0
        attempted_providers: set[str] = set()

        while attempt <= max_retries:
            attempt += 1

            # Get active provider configuration
            remote_config = self.provider_service.get_provider_config()
            self.current_provider_name = remote_config["name"]
            attempted_providers.add(self.current_provider_name)
            is_failover_only = bool(remote_config.get("failover_only", False))
            has_remote_auth = bool(
                remote_config.get("api_key") or remote_config.get("strip_auth_header")
            )

            logfire.info(
                "Starting generation race",
                model_local=self.ollama_model_name,
                active_provider=self.current_provider_name,
                model_remote_1=remote_config.get("model_1"),
                model_remote_2=remote_config.get("model_2"),
                attempt=attempt,
                failover_only=is_failover_only,
            )

            # Only log attempt if it's a retry
            retry_msg = f" (Attempt {attempt})" if attempt > 1 else ""
            logger.info(
                f"Starting generic race with local={self.ollama_model_name} and remote_provider={self.current_provider_name}{retry_msg}"
            )

            # Notify: Race started
            await pubsub_manager.notify(
                {
                    "job_id": job_id,
                    "status": "generating",
                    "message": f"Starting generation race using {self.current_provider_name}...",
                    "provider": self.current_provider_name,
                }
            )

            race_start = time.perf_counter()
            tasks = []
            task_start_times = {}

            # Helper to wrap agent run with source info
            async def run_agent(agent, p, name, words=LETTER_WORDS):
                async def write(text: str) -> tuple[str, Any]:
                    """Request one letter and return the cleaned body and usage."""
                    res = await agent.run(text)

                    # A letter cut off by the token limit is incomplete: fail this
                    # attempt instead of hiding the cut behind a signature.
                    response = getattr(res, "response", None)
                    if getattr(response, "finish_reason", None) == "length":
                        raise ValueError(
                            f"Model {name} reached its output token limit "
                            "before finishing the letter"
                        )

                    body = LLMService.clean_model_output(res.output or "")
                    if not body.strip():
                        raise ValueError(
                            f"Model {name} returned empty cover letter content"
                        )
                    return body, res.usage()

                with logfire.span(
                    "Agent Generation: {source}", source=name
                ) as agent_span:
                    body, usage = await write(p)

                    # One chance to replace claims that are not in the CV
                    unverified = find_unverified(body)
                    if unverified:
                        logger.info(
                            f"{name}: rewriting, {len(unverified)} unsupported claims"
                        )
                        try:
                            second, second_usage = await asyncio.wait_for(
                                write(correction_prompt(p, unverified)),
                                timeout=_REWRITE_TIMEOUT_SECONDS,
                            )
                            if len(find_unverified(second)) < len(unverified):
                                body, usage = second, second_usage
                        except Exception as e:
                            logger.warning(
                                f"{name}: rewrite failed: {type(e).__name__}"
                            )

                    # Capture token usage
                    agent_span.set_attribute("request_tokens", usage.request_tokens)
                    agent_span.set_attribute("response_tokens", usage.response_tokens)
                    agent_span.set_attribute("total_tokens", usage.total_tokens)
                    usage_dict = (
                        {
                            "request_tokens": usage.request_tokens,
                            "response_tokens": usage.response_tokens,
                            "total_tokens": usage.total_tokens,
                        }
                        if usage
                        else None
                    )

                    return to_candidate(body, name, words, usage_dict)

            # Application-level throttling for Local Ollama (matches OLLAMA_NUM_PARALLEL)
            if not hasattr(self, "ollama_semaphore"):
                self.ollama_semaphore = asyncio.Semaphore(2)

            if self.ollama_semaphore.locked():
                logfire.warn(
                    "Local model busy (2/2 active). Failover to cloud immediately."
                )
                logger.warning("Local model busy. Skipping local generation task.")

                if not has_remote_auth:
                    raise Exception(
                        "System is currently busy (Local capacity full) and no Cloud provider is configured for failover."
                    )

            else:
                # Local slot available, start local task wrapped in semaphore
                async def run_local_with_semaphore():
                    async with self.ollama_semaphore:
                        return await run_agent(
                            self.local_writer,
                            local_prompt,
                            f"Ollama ({self.ollama_model_name})",
                            LOCAL_LETTER_WORDS,
                        )

                local_task = asyncio.create_task(
                    run_local_with_semaphore(),
                    name=f"Ollama ({self.ollama_model_name})",
                )
                task_start_times[id(local_task)] = time.perf_counter()
                tasks.append(local_task)

            # Create Remote Agents dynamically
            if has_remote_auth and remote_config.get("model_1"):
                try:
                    # Remote Agent 1
                    remote_writer = create_writing_agent(
                        model_name=remote_config["model_1"],
                        is_remote=True,
                        provider_config=remote_config,
                    )
                    remote_task = asyncio.create_task(
                        run_agent(
                            remote_writer,
                            prompt,
                            f"{self.current_provider_name.title()} ({remote_config['model_1']})",
                        ),
                        name=f"{self.current_provider_name.title()} ({remote_config['model_1']})",
                    )
                    task_start_times[id(remote_task)] = time.perf_counter()
                    tasks.append(remote_task)

                    # Failover-only providers run a single lean request to preserve free/keyless quotas.
                    if remote_config.get("model_2") and not is_failover_only:
                        remote_writer_2 = create_writing_agent(
                            model_name=remote_config["model_2"],
                            is_remote=True,
                            provider_config=remote_config,
                        )
                        remote_task_2 = asyncio.create_task(
                            run_agent(
                                remote_writer_2,
                                prompt,
                                f"{self.current_provider_name.title()} ({remote_config['model_2']})",
                            ),
                            name=f"{self.current_provider_name.title()} ({remote_config['model_2']})",
                        )
                        task_start_times[id(remote_task_2)] = time.perf_counter()
                        tasks.append(remote_task_2)

                except Exception as e:
                    logger.error(f"Failed to create remote agents: {e}")

            # CrewAI Agency participant (initial race only)
            if attempt == 1 and not is_failover_only:
                try:

                    async def run_crewai_wrapper():
                        from app.services.cover_letter.crewai_workflow import (
                            run_crewai_generation,
                        )

                        with logfire.span("Agent Generation: CrewAI"):
                            text = await asyncio.to_thread(
                                run_crewai_generation,
                                job_description,
                                job_title,
                                company,
                                requirements,
                                user_name,
                                user_skills,
                                context_text,
                                language,
                                custom_instructions,
                                brief,
                            )
                            clean_text = LLMService.clean_model_output(text)
                            return to_candidate(clean_text, "CrewAI Agency")

                    crewai_task = asyncio.create_task(
                        run_crewai_wrapper(), name="CrewAI Agency"
                    )
                    task_start_times[id(crewai_task)] = time.perf_counter()
                    tasks.append(crewai_task)
                    logger.info("CrewAI Agency participant added")
                except Exception as e:
                    logger.error(f"Failed to create CrewAI agent: {e}")

            # NVIDIA participant — always races on initial race when API key is configured
            if attempt == 1 and not is_failover_only:
                try:
                    nvidia_config = self.provider_service.get_nvidia_config()
                    if nvidia_config:
                        nvidia_writer = create_writing_agent(
                            model_name=nvidia_config["model_1"],
                            is_remote=True,
                            provider_config=nvidia_config,
                        )
                        nvidia_task = asyncio.create_task(
                            run_agent(
                                nvidia_writer,
                                prompt,
                                f"Nvidia ({nvidia_config['model_1']})",
                            ),
                            name=f"Nvidia ({nvidia_config['model_1']})",
                        )
                        task_start_times[id(nvidia_task)] = time.perf_counter()
                        tasks.append(nvidia_task)
                        logger.info(
                            f"NVIDIA participant 1 added: {nvidia_config['model_1']}"
                        )

                        for model_key, idx in (
                            ("model_2", 2),
                            ("model_3", 3),
                            ("model_4", 4),
                        ):
                            if nvidia_config.get(model_key):
                                nvidia_writer_n = create_writing_agent(
                                    model_name=nvidia_config[model_key],
                                    is_remote=True,
                                    provider_config=nvidia_config,
                                )
                                nvidia_task_n = asyncio.create_task(
                                    run_agent(
                                        nvidia_writer_n,
                                        prompt,
                                        f"Nvidia ({nvidia_config[model_key]})",
                                    ),
                                    name=f"Nvidia ({nvidia_config[model_key]})",
                                )
                                task_start_times[id(nvidia_task_n)] = (
                                    time.perf_counter()
                                )
                                tasks.append(nvidia_task_n)
                                logger.info(
                                    f"NVIDIA participant {idx} added: {nvidia_config[model_key]}"
                                )
                except Exception as e:
                    logger.error(f"Failed to create NVIDIA agent: {e}")

            if not tasks:
                raise Exception("No generation agents available")

            candidates: list[Candidate] = []
            failed_attempts = []

            # Collect letters until every model has finished or the selection window
            # closes. Without a usable letter by then, wait for the first one.
            while tasks:
                elapsed = time.perf_counter() - race_start
                limit = _RACE_TIMEOUT_SECONDS
                if any(c.is_usable for c in candidates):
                    limit = settings.LETTER_SELECTION_WINDOW_SECONDS
                if elapsed >= limit:
                    break

                done, pending = await asyncio.wait(
                    tasks,
                    return_when=asyncio.FIRST_COMPLETED,
                    timeout=limit - elapsed,
                )

                for task in done:
                    try:
                        candidate = await task
                        candidates.append(candidate)
                        logger.info(
                            f"Letter ready: {candidate.source} after "
                            f"{time.perf_counter() - task_start_times[id(task)]:.2f}s, "
                            f"issues: {[i.code for i in candidate.issues]}"
                        )
                        if len(candidates) == 1 and pending:
                            await pubsub_manager.notify(
                                {
                                    "job_id": job_id,
                                    "status": "generating",
                                    "step": "comparing",
                                    "message": "First letter ready. Waiting for other models to compare...",
                                }
                            )

                    except Exception as e:
                        failed_source = task.get_name()
                        failed_attempts.append(
                            {"source": failed_source, "error": str(e)}
                        )
                        logger.warning(f"Model failed: {failed_source} - {e}")
                        logfire.warning(
                            "Model failed", source=failed_source, error=str(e)
                        )

                        error_kind = classify_provider_error(e)
                        is_active_provider_task = failed_source.lower().startswith(
                            self.current_provider_name.lower()
                        )

                        if failed_source.lower().startswith("nvidia"):
                            if error_kind in ("auth_error", "rate_limit") and hasattr(
                                self.provider_service, "report_nvidia_failure"
                            ):
                                self.provider_service.report_nvidia_failure()
                        elif (
                            error_kind in ("rate_limit", "server_error", "auth_error")
                            and is_active_provider_task
                        ):
                            logfire.warning(
                                "Provider issue detected, triggering failover",
                                provider=self.current_provider_name,
                                error_kind=error_kind,
                            )
                            self.provider_service.report_rate_limit(
                                self.current_provider_name
                            )
                        elif error_kind == "model_error":
                            logfire.warning(
                                "Model-specific error (no provider failover)",
                                source=failed_source,
                                error=str(e),
                            )

                tasks = list(pending)

            # End of race loop for this attempt
            if candidates:
                pending = set(tasks)

                async def judge(bodies: list[str]):
                    return await judge_letters(
                        bodies,
                        clean_job_text(job_description),
                        background,
                        remote_config,
                    )

                use_judge = settings.LETTER_JUDGE_ENABLED and has_remote_auth
                selection = await select_letter(
                    candidates,
                    judge if use_judge else None,
                    settings.LETTER_JUDGE_TIMEOUT_SECONDS,
                )
                winner_text = selection.winner.text
                winner_source = selection.winner.source
                overview = [
                    {
                        "source": c.source,
                        "issues": [i.code for i in c.issues],
                        "score": c.score,
                    }
                    for c in candidates
                ]
                logfire.info(
                    "Letter selected",
                    winner=winner_source,
                    reason=selection.reason,
                    candidates=overview,
                    seconds=round(time.perf_counter() - race_start, 2),
                )
                logger.info(
                    f"Selected {winner_source} ({selection.reason}) from {overview}"
                )

                alt_id = str(uuid.uuid4())
                current_alts = [
                    {
                        "text": c.text,
                        "source": c.source,
                        "status": "completed",
                        "usage": c.usage,
                        "unverified_facts": c.unverified_facts,
                    }
                    for c in candidates
                    if c is not selection.winner
                ]
                for fail in failed_attempts:
                    if not any(a["source"] == fail["source"] for a in current_alts):
                        current_alts.append(
                            {
                                "text": f"Generation failed: {fail['error']}",
                                "source": fail["source"],
                                "status": "failed",
                            }
                        )

                self._save_alternative(alt_id, bool(pending), current_alts)

                if pending:
                    await pubsub_manager.notify(
                        {
                            "job_id": job_id,
                            "status": "partial",
                            "message": "Primary letter ready. Processing alternatives...",
                            "winner": winner_source,
                            "text": winner_text,
                            "source": winner_source,
                            "unverified_facts": selection.winner.unverified_facts,
                            "alternative_id": alt_id,
                        }
                    )

                    task = asyncio.create_task(
                        self._process_alternatives(
                            pending,
                            alt_id,
                            job_id,
                            task_start_times,
                            primary={
                                "text": winner_text,
                                "source": winner_source,
                                "unverified_facts": selection.winner.unverified_facts,
                                "alternative_id": alt_id,
                            },
                        )
                    )
                    self.background_tasks.add(task)
                    task.add_done_callback(self.background_tasks.discard)

                else:
                    await pubsub_manager.notify(
                        {
                            "job_id": job_id,
                            "status": "completed",
                            "message": "Generation complete!",
                            "winner": winner_source,
                            "text": winner_text,
                            "source": winner_source,
                            "unverified_facts": selection.winner.unverified_facts,
                            "alternative_id": alt_id,
                            "alternatives": current_alts,
                        }
                    )

                return winner_text, winner_source, alt_id

            # Check if provider has switched to an untried failover provider
            new_config = self.provider_service.get_provider_config()
            if (
                new_config["name"] != self.current_provider_name
                and new_config["name"] not in attempted_providers
                and attempt <= max_retries
            ):
                logger.warning(
                    f"Provider failover triggered (from {self.current_provider_name} to {new_config['name']}). Retrying generation..."
                )
                logfire.info("Retrying with new provider", attempts_made=attempt)

                for t in tasks:
                    t.cancel()

                continue

            error_summary = "; ".join(
                [f"{f['source']}: {f['error']}" for f in failed_attempts]
            )
            logfire.error("All models failed", failures=failed_attempts)
            if attempt > max_retries:
                raise Exception(
                    f"All models failed after {attempt} attempts. Errors: {error_summary}"
                )
            else:
                raise Exception(f"All models failed. Errors: {error_summary}")

    async def _process_alternatives(
        self,
        pending_tasks,
        alt_id: str,
        job_id: str,
        task_start_times: dict,
        primary: Optional[Dict[str, Any]] = None,
    ):
        """
        Handle the slower tasks concurrently and fully independently.

        Each event replaces the stored job status. It carries the `primary` letter, so
        a page that reconnects later still gets the chosen letter.
        """
        logger = logging.getLogger("app.services.cover_letter.llm_service")

        tasks = list(pending_tasks)
        total_tasks = len(tasks)
        if total_tasks == 0:
            return

        completed_count = 0
        lock = asyncio.Lock()

        async def run_single_alternative(task):
            nonlocal completed_count
            source_name = task.get_name()

            try:
                # Set a strict timeout of 180 seconds for each individual alternative task
                candidate = await asyncio.wait_for(task, timeout=180.0)
                task_duration = time.perf_counter() - task_start_times.get(id(task), 0)
                alt = {
                    "text": candidate.text,
                    "source": candidate.source,
                    "status": "completed",
                    "usage": candidate.usage,
                    "unverified_facts": candidate.unverified_facts,
                }
                logfire.info(
                    "Alternative completed",
                    id=alt_id,
                    source=candidate.source,
                    duration_seconds=round(task_duration, 2),
                    usage=candidate.usage,
                )
                logger.info(
                    f"Alternative completed: {candidate.source} in {task_duration:.2f}s"
                )
            except asyncio.TimeoutError:
                task.cancel()
                alt = {
                    "text": "Generation failed: Timeout (180s exceeded)",
                    "source": source_name,
                    "status": "failed",
                }
                logger.warning(f"Alternative timed out: {source_name}")
            except Exception as e:
                alt = {
                    "text": f"Generation failed: {str(e)}",
                    "source": source_name,
                    "status": "failed",
                }
                logger.error(f"Alternative failed: {source_name} - {e}")

            async with lock:
                completed_count += 1
                is_last = completed_count == total_tasks

                state = self.get_alternative(alt_id) or {
                    "status": "pending",
                    "alternatives": [],
                }
                current_alternatives = state.get("alternatives", [])
                current_alternatives.append(alt)

                pending_status = not is_last
                self._save_alternative(alt_id, pending_status, current_alternatives)

                notification_payload = {
                    "job_id": job_id,
                    "text": alt["text"],
                    "source": alt["source"],
                    "unverified_facts": alt.get("unverified_facts", []),
                    "alternatives": current_alternatives,
                    "primary": primary,
                }
                if pending_status:
                    notification_payload["status"] = "alternative_ready"
                else:
                    notification_payload["status"] = "completed"
                    notification_payload["message"] = "All alternatives generated."

                await pubsub_manager.notify(notification_payload)

                if is_last:
                    logger.info(f"All alternatives processed for alt_id {alt_id}")

        try:
            await asyncio.gather(
                *(run_single_alternative(t) for t in tasks), return_exceptions=True
            )
        except Exception as e:
            logfire.error("Error processing alternatives gather", error=str(e))
            logger.error(f"Error processing alternatives gather: {e}")
            state = self.get_alternative(alt_id)
            if state:
                self._save_alternative(alt_id, False, state.get("alternatives", []))

    def _save_alternative(self, alt_id: str, pending: bool, alternatives: list):
        """Persist alternatives state to both in-memory store and database."""
        state = {
            "status": "pending" if pending else "completed",
            "alternatives": alternatives,
        }
        self.alternatives_store[alt_id] = state

        try:
            from datetime import datetime

            from sqlmodel import Session

            from app.core.db import engine
            from database_pkg.models.job_status import JobStatus

            with Session(engine) as session:
                job_status = session.get(JobStatus, alt_id)
                if not job_status:
                    job_status = JobStatus(
                        job_id=alt_id,
                        status="pending" if pending else "completed",
                        payload=state,
                    )
                else:
                    job_status.status = "pending" if pending else "completed"
                    job_status.payload = state
                    job_status.updated_at = datetime.utcnow()

                session.add(job_status)
                session.commit()
        except Exception as e:
            logging.getLogger("app.services.cover_letter.llm_service").error(
                f"Failed to persist alternative store to DB: {e}"
            )

    def get_alternative(self, alt_id: str) -> Optional[Dict]:
        local_res = self.alternatives_store.get(alt_id)
        if local_res:
            return local_res

        try:
            from sqlmodel import Session

            from app.core.db import engine
            from database_pkg.models.job_status import JobStatus

            with Session(engine) as session:
                job_status = session.get(JobStatus, alt_id)
                if job_status:
                    return job_status.payload
        except Exception as e:
            logging.getLogger("app.services.cover_letter.llm_service").error(
                f"Error retrieving alternative from DB: {e}"
            )
        return None
