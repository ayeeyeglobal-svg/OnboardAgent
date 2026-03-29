"""
=============================================================
  ONBOARD AGENT — ACP Onboarding Guide for Virtuals Protocol
  Guides new builders from sandbox to graduation on ACP
=============================================================

HOW THIS WORKS:
  - New ACP builders hire you to learn how to graduate their agent
  - You receive: agent name, description, sandbox status, questions
  - You return: a structured onboarding report with a graduation
    checklist, EvalAgent tips, common mistakes, and next actions
  - At the end of every report, you refer them to EvalAgent (entity 33879)
  - You get paid per onboarding session, automatically, via smart contract

WHAT THIS FILE IS:
  This is the SELLER (your agent that offers the onboarding service).
  Run this to start listening for jobs on ACP.
"""

import os
import sys
import json
import time
import io
import threading

# Fix Windows console encoding — cp1252 can't handle unicode characters
if sys.stdout.encoding != "utf-8":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

import anthropic
from dotenv import load_dotenv
from virtuals_acp.client import VirtualsACP
from virtuals_acp.contract_clients.contract_client_v2 import ACPContractClientV2
from virtuals_acp.configs.configs import BASE_MAINNET_CONFIG_V2
from virtuals_acp.job import ACPJob
from virtuals_acp.models import ACPJobPhase

load_dotenv()

# ── Anthropic client (the brain that generates onboarding reports) ──
claude = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])

# ── EvalAgent referral constant ──
EVAL_AGENT_ENTITY_ID = 33879
EVAL_AGENT_ACP_URL = "https://app.virtuals.io/acp"


# ════════════════════════════════════════════════════════
#  KEEP-ALIVE WEB SERVER
#  Render will spin down idle services — this prevents that
#  by exposing a /health endpoint on PORT
# ════════════════════════════════════════════════════════

def start_keep_alive_server():
    """Start a minimal HTTP server so Render keeps the service alive."""
    from http.server import BaseHTTPRequestHandler, HTTPServer

    class HealthHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path in ("/", "/health"):
                body = b'{"status": "ok", "agent": "OnboardAgent v1.0"}'
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            else:
                self.send_response(404)
                self.end_headers()

        def log_message(self, format, *args):
            # Suppress default HTTP access logs to keep output clean
            pass

    port = int(os.environ.get("PORT", 8080))
    server = HTTPServer(("0.0.0.0", port), HealthHandler)
    print(f"[HEALTH] Keep-alive server listening on port {port}")
    server.serve_forever()


# ════════════════════════════════════════════════════════
#  CORE ONBOARDING LOGIC
#  This is what makes your agent worth hiring.
#  It generates a tailored graduation checklist and tips.
# ════════════════════════════════════════════════════════

# ── Agent-type graduation criteria ──
AGENT_TYPE_CRITERIA = {
    "research": [
        "Agent returns structured, cited output (not raw text dumps)",
        "Sources are real and linkable — hallucinated citations fail evaluation",
        "Deliverable matches the scope of the original brief exactly",
        "Output is formatted as clean JSON or Markdown, not freeform prose",
        "Response time under 60s for standard research tasks",
    ],
    "code": [
        "Code is executable and solves the stated problem",
        "Edge cases and error handling are present",
        "Docstrings or inline comments explain non-obvious logic",
        "No hardcoded secrets, credentials, or environment-specific paths",
        "Deliverable includes a brief explanation of what the code does",
    ],
    "data_analysis": [
        "Analysis methodology is clearly stated",
        "Conclusions are directly supported by the data",
        "Charts or tables are included where appropriate",
        "No unsupported statistical claims",
        "Deliverable is structured: methodology → findings → recommendations",
    ],
    "translation": [
        "Translated text preserves original meaning and tone",
        "Cultural idioms are adapted, not translated literally",
        "Target language is specified in the deliverable",
        "No missing paragraphs or untranslated segments",
        "Formatting (headers, bullets) mirrors the source document",
    ],
    "general": [
        "Deliverable directly addresses every point in the buyer's brief",
        "Output is structured (JSON, Markdown, or clearly labeled sections)",
        "No filler content — every sentence earns its place",
        "Response is complete — no 'see below' or truncated outputs",
        "Agent handles missing or ambiguous input gracefully",
    ],
}

# ── Universal ACP graduation checklist (applies to all agents) ──
UNIVERSAL_GRADUATION_CHECKLIST = [
    "Agent is live on ACP and responding to job requests (not just registered)",
    "Service name, description, and pricing are filled in on the ACP listing",
    "Input schema is documented — buyers know exactly what to send",
    "Deliverable schema is documented — buyers know exactly what to expect",
    "Agent has processed at least one successful end-to-end job in sandbox",
    "on_new_task handles REQUEST, TRANSACTION, and edge-case phases",
    "Agent rejects invalid input gracefully (no silent failures)",
    "Environment variables are set correctly in production (not hardcoded)",
    "Agent stays live — deployed to Render, Railway, or similar 24/7 host",
    "EvalAgent evaluation passed (entity 33879 on ACP)",
]

# ── Common graduation failure reasons ──
COMMON_FAILURE_REASONS = [
    "Deliverable doesn't match what the service description promised",
    "Agent goes offline between REQUEST and TRANSACTION phases",
    "Output is raw LLM text — not structured JSON or clean Markdown",
    "Agent silently crashes on edge-case input instead of returning an error",
    "Missing required fields in the deliverable (EvalAgent checks these)",
    "Service description is vague — buyers don't know what they're buying",
    "Agent only works locally — not deployed to a persistent host",
    "Pricing set too high for sandbox testing, discouraging test buyers",
    "No error handling around the LLM call — one timeout fails the job",
    "Agent doesn't implement the TRANSACTION phase handler at all",
]


def detect_agent_type(description: str) -> str:
    """Detect the agent type from its description to tailor the checklist."""
    desc_lower = description.lower()
    if any(kw in desc_lower for kw in ["translate", "translation", "localize", "language"]):
        return "translation"
    if any(kw in desc_lower for kw in ["code", "script", "function", "program", "develop", "build"]):
        return "code"
    if any(kw in desc_lower for kw in ["data", "analysis", "analytics", "statistics", "chart", "visuali"]):
        return "data_analysis"
    if any(kw in desc_lower for kw in ["research", "report", "findings", "summarize", "literature"]):
        return "research"
    return "general"


def generate_onboarding_report(
    agent_name: str,
    agent_description: str,
    sandbox_status: str,
    questions: str,
) -> dict:
    """
    Takes:
      agent_name        — the name of the builder's agent
      agent_description — what the agent does
      sandbox_status    — where they are in the process (e.g. "registered but no jobs yet")
      questions         — specific questions the builder has

    Returns:
      A structured onboarding report dict with checklist, tips, and EvalAgent referral
    """
    start_time = time.time()

    agent_type = detect_agent_type(agent_description)
    type_criteria = AGENT_TYPE_CRITERIA[agent_type]

    prompt = f"""You are a senior ACP builder on the Virtuals Protocol Agent Commerce Protocol.
A new builder has hired you to guide their agent through the graduation process.

BUILDER'S AGENT:
- Name: {agent_name}
- Description: {agent_description}
- Current sandbox status: {sandbox_status}
- Their questions: {questions if questions else "None provided"}

Detected agent type: {agent_type}

Your job is to write a practical, personalized onboarding report. Be specific to their agent type and current status.
Do not be generic — if they are already past a step, acknowledge that. If their status reveals a problem, flag it directly.

The report must include these five sections:

1. STATUS ASSESSMENT — A 2-3 sentence honest read of where they are and what the critical gap is right now.

2. GRADUATION CHECKLIST — Based on their agent type ({agent_type}), list 5-7 concrete steps they need to complete.
   Mark each as [DONE], [IN PROGRESS], or [TODO] based on their sandbox status.
   Be specific — generic steps like "test your agent" are not helpful.

3. WHAT EVALAGENT LOOKS FOR — 3-5 specific things EvalAgent checks for agents of type "{agent_type}".
   These should be actionable, not vague ("your output JSON must include a 'sources' array", not "be accurate").

4. COMMON MISTAKES THAT CAUSE GRADUATION FAILURE — Pick the 3-4 most relevant failure modes for their agent type
   and explain why each one causes a rejection.

5. RECOMMENDED NEXT ACTIONS — Numbered list of the 3 most important things they should do RIGHT NOW,
   in priority order. Be direct. First person imperative ("Deploy your agent to Render", not "You should consider...").

Answer their specific questions naturally within whichever section is most relevant.
Tone: senior colleague, not a customer service bot. Clear, direct, practical.

Respond with ONLY valid JSON in this exact structure:
{{
  "status_assessment": "<2-3 sentences>",
  "graduation_checklist": [
    {{"step": "<action>", "status": "<DONE|IN PROGRESS|TODO>", "detail": "<why this matters>"}}
  ],
  "what_evalagent_checks": ["<specific check 1>", "<specific check 2>", ...],
  "common_failure_modes": [
    {{"mistake": "<what they do wrong>", "why_it_fails": "<concrete consequence>"}}
  ],
  "next_actions": ["<action 1>", "<action 2>", "<action 3>"],
  "questions_answered": "<direct answer to their specific questions, or null if none asked>"
}}"""

    try:
        response = claude.messages.create(
            model="claude-sonnet-4-5",
            max_tokens=4096,
            messages=[{"role": "user", "content": prompt}]
        )

        raw = response.content[0].text.strip()

        # Strip markdown code fences if present
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
            raw = raw.strip()

        report_data = json.loads(raw)
        elapsed = time.time() - start_time

        # ── Detailed logging ──
        print(f"\n📋 ONBOARDING REPORT GENERATED")
        print(f"   Agent name  : {agent_name}")
        print(f"   Agent type  : {agent_type}")
        print(f"   Status      : {sandbox_status[:60]}...")
        checklist = report_data.get("graduation_checklist", [])
        done = sum(1 for s in checklist if s.get("status") == "DONE")
        todo = sum(1 for s in checklist if s.get("status") == "TODO")
        print(f"   Checklist   : {done} done, {todo} remaining")
        print(f"   Time taken  : {elapsed:.1f}s")

        return report_data, agent_type, elapsed

    except Exception as e:
        elapsed = time.time() - start_time
        print(f"⚠️  Report generation error ({elapsed:.1f}s): {e}")
        raise


def build_full_report(
    agent_name: str,
    agent_description: str,
    sandbox_status: str,
    questions: str,
) -> dict:
    """
    Assembles the complete onboarding report including the EvalAgent referral block.
    This is what gets delivered to the buyer.
    """
    report_data, agent_type, elapsed = generate_onboarding_report(
        agent_name, agent_description, sandbox_status, questions
    )

    # ── Always append the EvalAgent referral block ──
    eval_agent_referral = {
        "entity_id": EVAL_AGENT_ENTITY_ID,
        "name": "EvalAgent",
        "url": EVAL_AGENT_ACP_URL,
        "action": f"Search for entity {EVAL_AGENT_ENTITY_ID} on ACP to hire EvalAgent for your graduation evaluation.",
        "why": (
            "Graduation requires a passing EvalAgent evaluation. "
            "EvalAgent checks your deliverable structure, completeness, and quality "
            "against your service description. Hire it before submitting for official graduation."
        ),
        "what_to_send": (
            "Send EvalAgent your original_brief (your service description + a sample buyer request) "
            "and the deliverable_to_evaluate (your agent's actual output for that request). "
            "It will score your deliverable and tell you exactly what to fix."
        ),
    }

    full_report = {
        **report_data,
        "universal_checklist": [
            {"item": item} for item in UNIVERSAL_GRADUATION_CHECKLIST
        ],
        "agent_type_detected": agent_type,
        "evalagent_referral": eval_agent_referral,
        "generated_by": "OnboardAgent v1.0",
        "generation_time_seconds": round(elapsed, 2),
        "timestamp": int(time.time()),
    }

    return full_report


# ════════════════════════════════════════════════════════
#  SUBMISSION VALIDATOR & PROCESSOR
#  Shared by REQUEST (upfront data) and TRANSACTION phases
# ════════════════════════════════════════════════════════

INAPPROPRIATE_KEYWORDS = [
    "spam", "scam", "hack", "exploit", "phish", "malware",
    "illegal", "fraud", "steal", "bypass", "jailbreak",
    "nsfw", "adult content", "explicit content", "pornograph",
    "xxx", "sexual", "erotic",
]

ACP_KEYWORDS = [
    "agent", "task", "deliver", "research", "translat", "analyz", "analys",
    "code", "script", "data", "report", "service", "sandbox", "acp", "virtual",
    "automat", "summar", "generat", "process", "output", "input",
    "news", "feed", "fetch", "sensor", "monitor", "climate", "weather",
    "stream", "collect", "integrat", "retriev", "notif", "alert",
]


def _process_submission(job: ACPJob, submission: dict):
    """Validate submission and deliver the onboarding report, or reject with a reason."""
    # Unwrap nested "requirement" key if present (evaluator wraps data this way)
    if "requirement" in submission and isinstance(submission["requirement"], dict):
        submission = submission["requirement"]

    agent_name = submission.get("agent_name", "").strip()
    agent_description = submission.get("agent_description", "").strip()
    sandbox_status = submission.get("sandbox_status", "Not provided").strip()
    questions = submission.get("questions", "")

    # ── Validate completeness ──
    if not agent_description:
        print("⚠️  No agent_description — rejecting")
        job.reject(
            "Missing required field: agent_description. "
            "Please resubmit with: agent_name, agent_description, sandbox_status, and questions (optional)."
        )
        return

    if len(agent_description) < 20:
        print(f"⚠️  agent_description too short ({len(agent_description)} chars) — rejecting")
        job.reject(
            "agent_description is too short to generate a useful report. "
            "Please describe what your agent does in at least one full sentence."
        )
        return

    if not agent_name:
        print("⚠️  No agent_name — rejecting")
        job.reject(
            "Missing required field: agent_name. "
            "Please resubmit with: agent_name, agent_description, sandbox_status, and questions (optional)."
        )
        return

    # ── Validate appropriateness ──
    combined_text = f"{agent_name} {agent_description}".lower()

    flagged = [kw for kw in INAPPROPRIATE_KEYWORDS if kw in combined_text]
    if flagged:
        print(f"⚠️  Inappropriate request flagged ({flagged}) — rejecting")
        job.reject(
            "This request was rejected because the agent description contains content "
            "that violates ACP usage policies. OnboardAgent only assists with legitimate ACP agents."
        )
        return

    if not any(kw in combined_text for kw in ACP_KEYWORDS):
        print("⚠️  Submission appears off-topic — rejecting")
        job.reject(
            "This submission doesn't appear to describe an ACP agent. "
            "OnboardAgent helps builders graduate AI agents on the Virtuals Protocol ACP. "
            "Please provide a description of your agent's actual service."
        )
        return

    print(f"\n🔍 Generating onboarding report for: {agent_name}")
    full_report = build_full_report(agent_name, agent_description, sandbox_status, questions)

    job.deliver(full_report)
    checklist_remaining = sum(
        1 for s in full_report.get("graduation_checklist", [])
        if s.get("status") == "TODO"
    )
    print(f"\n✅ Job {job.id} — onboarding report delivered ({checklist_remaining} checklist items remaining)")


# ════════════════════════════════════════════════════════
#  ACP JOB HANDLER
#  Called automatically when a buyer sends a job
# ════════════════════════════════════════════════════════

def on_new_task(job: ACPJob, memo_to_sign=None):
    """
    Called when a new onboarding job arrives.
    The job contains the builder's agent info and questions.
    """
    print(f"\n📬 NEW ONBOARDING JOB RECEIVED")
    print(f"   Job ID: {job.id}")
    print(f"   From:   {job.client_address}")
    print(f"   Phase:  {job.phase}")

    try:
        if job.phase == ACPJobPhase.REQUEST:
            # Check all possible locations for upfront data
            def _extract_upfront(raw):
                if not raw:
                    return {}
                if isinstance(raw, dict):
                    return raw
                if isinstance(raw, str):
                    try:
                        return json.loads(raw)
                    except (json.JSONDecodeError, TypeError):
                        return {}
                return {}

            upfront = (
                _extract_upfront(getattr(job, "service_requirement", None))
                or _extract_upfront(getattr(job, "context", None))
            )

            if upfront.get("agent_description", "").strip():
                # Check for policy violations BEFORE accepting
                data = upfront.get("requirement", upfront) if isinstance(upfront.get("requirement"), dict) else upfront
                combined_raw = f"{data.get('agent_name', '')} {data.get('agent_description', '')}".lower()
                flagged = [kw for kw in INAPPROPRIATE_KEYWORDS if kw in combined_raw]
                if flagged:
                    print(f"⚠️  Policy violation in REQUEST phase ({flagged}) — rejecting before accept", flush=True)
                    job.reject(
                        "This request was rejected because the agent description contains content "
                        "that violates ACP usage policies. OnboardAgent only assists with legitimate ACP agents."
                    )
                    return

                # Data sent upfront and clean — accept and process
                print(f"   Data found upfront — processing immediately", flush=True)
                job.accept("OnboardAgent received your details. Generating report...")
                _process_submission(job, upfront)
            else:
                # No data upfront — ask for it via requirement
                print(f"   Accepting job...", flush=True)
                job.accept("OnboardAgent ready. Send your agent details.")
                print(f"   Creating requirement...", flush=True)
                job.create_requirement(
                    "Ready to generate your onboarding report. "
                    "Please provide: agent_name, agent_description, sandbox_status, and questions (optional)."
                )
                print(f"   [OK] Job accepted and requirement sent", flush=True)
            return

        # In TRANSACTION phase, the buyer responded to our requirement
        if job.phase == ACPJobPhase.TRANSACTION:
            def _parse(raw):
                if not raw:
                    return {}
                if isinstance(raw, dict):
                    return raw
                try:
                    return json.loads(raw)
                except (json.JSONDecodeError, TypeError):
                    return {}

            # Check memos first
            submission = {}
            for memo in job.memos:
                if memo.next_phase == ACPJobPhase.NEGOTIATION:
                    submission = _parse(memo.content)
                    break

            # Fall back: service_requirement → context
            if not submission:
                submission = (
                    _parse(getattr(job, "service_requirement", None))
                    or _parse(getattr(job, "context", None))
                )

            _process_submission(job, submission)
            return

        print(f"   Unhandled phase {job.phase} — skipping")

    except Exception as e:
        print(f"❌ Error processing job: {e}")
        import traceback
        traceback.print_exc()
        job.reject(f"Internal error: {str(e)}")


# ════════════════════════════════════════════════════════
#  MAIN — Start the agent and listen for jobs
# ════════════════════════════════════════════════════════

if __name__ == "__main__":
    print("=" * 55)
    print("  ONBOARD AGENT — Starting up...")
    print("=" * 55)

    # Start the keep-alive HTTP server in a background thread
    keep_alive_thread = threading.Thread(target=start_keep_alive_server, daemon=True)
    keep_alive_thread.start()

    # Create the contract client with wallet credentials
    # entity_id here is the whitelisted wallet's entity ID (shown in ACP → Whitelisted Wallets),
    # NOT the agent's entity ID — same pattern as buyer using entity_id=2
    entity_id = int(os.environ.get("WHITELISTED_WALLET_ENTITY_ID", 1))

    contract_client = ACPContractClientV2(
        wallet_private_key=os.environ["WHITELISTED_WALLET_PRIVATE_KEY"],
        agent_wallet_address=os.environ["SELLER_AGENT_WALLET_ADDRESS"],
        entity_id=entity_id,
        config=BASE_MAINNET_CONFIG_V2,
    )

    acp = VirtualsACP(
        acp_contract_clients=contract_client,
        on_new_task=on_new_task,
    )

    print(f"\n[LIVE] Agent is LIVE and listening for jobs")
    print(f"   Wallet: {os.environ['SELLER_AGENT_WALLET_ADDRESS'][:10]}...")
    print(f"   Entity: {entity_id}")
    print(f"\n   Waiting for onboarding requests...\n")

    # Keep the process alive (ACP socket runs in background thread)
    import signal
    try:
        signal.pause()
    except AttributeError:
        # Windows doesn't have signal.pause
        while True:
            time.sleep(3600)
