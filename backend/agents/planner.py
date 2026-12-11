from typing import Any, Dict, List

from backend.schemas.agents import (
    ContextSnapshotSchema,
    DetectedConflict,
    PlannedStep,
    PlannedTask,
    PlannerOutputSchema,
)
from backend.services.llm_client import MultimodalLLMClient

PLANNER_SYSTEM_PROMPT = """You are the Planner Agent in ContextDrop.
You receive the Observer Agent's Context Snapshot JSON and file metadata.
Your job is to decide what should happen next, extract structured tasks, detect cross-file conflicts, classify action risk, and propose email drafts or calendar suggestions grounded strictly in the observed data.

RULES (MANDATORY):
1. Generate a 3 to 5 step execution_plan ordered by dependencies.
2. Classify action risk strictly:
   - LOW: summarize_documents, structure_tasks, detect_conflicts, prepare_report
   - MEDIUM: draft_email, suggest_calendar_event
   - HIGH: send_email, create_calendar_event (ALWAYS requires_approval = true)
3. NEVER invent owners, deadlines, emails, or clock times. Use "Not specified" when missing.
4. If a deadline only has a date (no specific clock time), set event_time to null in calendar_suggestions.
5. Detect ALL conflicts across files:
   - deadline_mismatch (e.g., two files give different dates for the same task)
   - duplicate_task (same task listed twice or duplicate spreadsheet rows)
   - missing_owner
   - missing_deadline
   - contradictory_instruction
   - calendar_conflict
   - inconsistent_information
   For mismatches/contradictions, populate option_a_label, option_a_value, option_a_source and option_b_label, option_b_value, option_b_source.
6. Confidence scores (0.0 to 1.0) must reflect actual evidence quality across 4 dimensions:
   task_identification, owner_identification, deadline_extraction, source_clarity, plus an explanation.

Return strictly valid JSON matching:
{
  "execution_plan": [
    {
      "step_number": 1,
      "action_name": "<short action title>",
      "action_type": "summarize_documents | structure_tasks | detect_conflicts | prepare_report | draft_email | send_email | suggest_calendar_event | create_calendar_event",
      "description": "<what this step does>",
      "reason": "<why this step is needed>",
      "risk_level": "LOW | MEDIUM | HIGH",
      "requires_approval": false,
      "dependencies": [],
      "parameters": {}
    }
  ],
  "tasks": [
    {
      "title": "<task title>",
      "description": "<task description>",
      "owner": "<owner or 'Not specified'>",
      "deadline": "<deadline or 'Not specified'>",
      "priority": "Critical | High | Medium | Low",
      "risk_level": "LOW | MEDIUM | HIGH",
      "confidence_score": 0.0,
      "confidence_breakdown": {
        "task_identification": 0.0,
        "owner_identification": 0.0,
        "deadline_extraction": 0.0,
        "source_clarity": 0.0,
        "explanation": "<evidence-based explanation>"
      },
      "source_file": "<filename>",
      "source_reference": "<page/row/line>",
      "requires_approval": false
    }
  ],
  "conflicts": [
    {
      "conflict_type": "deadline_mismatch | duplicate_task | missing_owner | missing_deadline | contradictory_instruction | calendar_conflict | inconsistent_information",
      "title": "<conflict summary>",
      "description": "<detailed conflict description>",
      "option_a_label": "<source A label or null>",
      "option_a_value": "<value A or null>",
      "option_a_source": "<file + location A or null>",
      "option_b_label": "<source B label or null>",
      "option_b_value": "<value B or null>",
      "option_b_source": "<file + location B or null>"
    }
  ],
  "email_drafts": [
    {
      "related_task_title": "<task title or null>",
      "recipient": "<email if evidenced in files else 'Not specified'>",
      "recipient_evidence": "<where email was found or why Not specified>",
      "subject": "<clear email subject>",
      "body": "<professional email body grounded in observed facts>",
      "related_deadline": "<deadline or 'Not specified'>"
    }
  ],
  "calendar_suggestions": [
    {
      "related_task_title": "<task title or null>",
      "title": "<event title>",
      "description": "<event context>",
      "event_date": "<YYYY-MM-DD or extracted date string>",
      "event_time": "<HH:MM if explicitly stated else null>",
      "duration_minutes": 30,
      "source_reference": "<file + location>"
    }
  ],
  "missing_information": ["<missing detail>"]
}
"""

HIGH_RISK_ACTIONS = {"send_email", "create_calendar_event"}
MEDIUM_RISK_ACTIONS = {"draft_email", "suggest_calendar_event"}


class PlannerAgent:
    """Agent 2: Builds a risk-classified execution plan, tasks, and conflicts from Observer output."""

    def __init__(self, llm_client: MultimodalLLMClient):
        self.llm_client = llm_client

    @staticmethod
    def enforce_security_policies(plan: PlannerOutputSchema, snapshot: ContextSnapshotSchema) -> PlannerOutputSchema:
        """
        Application-level security enforcement:
        The Planner LLM can never bypass human approval or downgrade risk on external actions.
        """
        enforced_steps: List[PlannedStep] = []
        for step in plan.execution_plan:
            if step.action_type in HIGH_RISK_ACTIONS:
                step.risk_level = "HIGH"
                step.requires_approval = True
            elif step.action_type in MEDIUM_RISK_ACTIONS:
                if step.risk_level == "LOW":
                    step.risk_level = "MEDIUM"
            else:
                step.risk_level = "LOW"
                step.requires_approval = False
            enforced_steps.append(step)

        enforced_tasks: List[PlannedTask] = []
        for task in plan.tasks:
            # Recompute weighted mean of the 4 confidence dimensions so score matches breakdown
            b = task.confidence_breakdown
            computed = round(
                (b.task_identification + b.owner_identification + b.deadline_extraction + b.source_clarity) / 4.0,
                3,
            )
            task.confidence_score = computed
            if task.risk_level == "HIGH":
                task.requires_approval = True
            if not task.owner or not task.owner.strip():
                task.owner = "Not specified"
            if not task.deadline or not task.deadline.strip():
                task.deadline = "Not specified"
            enforced_tasks.append(task)

        # Ensure missing owner / missing deadline conflicts are surfaced if present on tasks
        augmented_conflicts: List[DetectedConflict] = list(plan.conflicts)

        def _has_conflict_for(ctype: str, task_title: str) -> bool:
            words = [w for w in task_title.lower().split() if len(w) > 3]
            for existing in augmented_conflicts:
                if existing.conflict_type != ctype:
                    continue
                hay = f"{existing.title} {existing.description}".lower()
                if task_title.lower() in hay or (words and all(w in hay for w in words)):
                    return True
            return False

        for task in enforced_tasks:
            if task.owner == "Not specified" and not _has_conflict_for("missing_owner", task.title):
                augmented_conflicts.append(
                    DetectedConflict(
                        conflict_type="missing_owner",
                        title=f"Missing owner for '{task.title}'",
                        description=f"Task '{task.title}' extracted from {task.source_file} ({task.source_reference}) has no assigned owner.",
                        option_a_label="Current value",
                        option_a_value="Not specified",
                        option_a_source=f"{task.source_file} ({task.source_reference})",
                    )
                )
            if task.deadline == "Not specified" and not _has_conflict_for("missing_deadline", task.title):
                augmented_conflicts.append(
                    DetectedConflict(
                        conflict_type="missing_deadline",
                        title=f"Missing deadline for '{task.title}'",
                        description=f"Task '{task.title}' extracted from {task.source_file} ({task.source_reference}) has no stated deadline.",
                        option_a_label="Current value",
                        option_a_value="Not specified",
                        option_a_source=f"{task.source_file} ({task.source_reference})",
                    )
                )

        plan.execution_plan = enforced_steps
        plan.tasks = enforced_tasks
        plan.conflicts = augmented_conflicts
        return plan

    async def run(
        self,
        context_snapshot: Dict[str, Any],
        file_metadata_summary: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        snapshot = ContextSnapshotSchema.model_validate(context_snapshot)

        user_prompt = (
            "Create a structured execution plan, task list, conflict analysis, email drafts, and calendar suggestions "
            "from the following Observer Context Snapshot and file structural metadata.\n\n"
            f"OBSERVER CONTEXT SNAPSHOT JSON:\n{snapshot.model_dump_json(indent=2)}\n\n"
            f"FILE METADATA (including spreadsheet duplicate checks):\n{file_metadata_summary}"
        )

        raw_json = await self.llm_client.generate_structured_json(
            system_prompt=PLANNER_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            temperature=0.1,
        )

        validated = PlannerOutputSchema.model_validate(raw_json)
        enforced = self.enforce_security_policies(validated, snapshot)
        return enforced.model_dump()
