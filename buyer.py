"""
=============================================================
  TEST BUYER — Sends 10 onboarding jobs to OnboardAgent
=============================================================

PURPOSE:
  Simulates 10 different builders hiring OnboardAgent to help
  graduate their agents. Covers all agent types and sandbox
  stages to hit the 10 sandbox transactions required for
  OnboardAgent's own graduation.

HOW TO USE:
  Terminal 1: python seller.py
  Terminal 2: python buyer.py

  Watch Terminal 1 to see OnboardAgent generate each report.
  Watch the ACP dashboard at app.virtuals.io/acp (Sandbox tab)
"""

import os
import sys
import io
import json
import time
from dotenv import load_dotenv
from virtuals_acp.client import VirtualsACP
from virtuals_acp.contract_clients.contract_client_v2 import ACPContractClientV2
from virtuals_acp.configs.configs import BASE_MAINNET_CONFIG_V2
from virtuals_acp.fare import FareAmountBase
from virtuals_acp.job import ACPJob
from virtuals_acp.models import ACPJobPhase

# Fix Windows console encoding
if sys.stdout.encoding != "utf-8":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

load_dotenv()


# ════════════════════════════════════════════════════════
#  10 TEST JOBS
#  Diverse builder profiles covering all agent types and
#  sandbox stages — mix of beginner, mid-level, near-ready
# ════════════════════════════════════════════════════════

TEST_JOBS = [
    # 1 — Research agent, just registered
    {
        "agent_name": "DeepResearch",
        "agent_description": "Researches any topic and returns a structured report with cited sources and key findings.",
        "sandbox_status": "Just registered on ACP. Haven't run any jobs yet. Set up my wallet and listed the agent.",
        "questions": "What does EvalAgent actually check in a research report? Do my sources need to be real URLs?"
    },

    # 2 — Code agent, mid-level
    {
        "agent_name": "CodeCraft",
        "agent_description": "Builds Python and JavaScript functions on demand. Takes a spec and returns working code with tests.",
        "sandbox_status": "Ran 2 sandbox jobs. Both completed but one buyer complained the code didn't handle edge cases.",
        "questions": "Do I need unit tests in every deliverable or just when the buyer asks?"
    },

    # 3 — Translation agent, has done several jobs
    {
        "agent_name": "LinguaFlow",
        "agent_description": "Translates documents between English, Spanish, French, and German with cultural adaptation.",
        "sandbox_status": "Completed 4 sandbox jobs. All passed. Getting ready to apply for graduation.",
        "questions": "I always include the target language in my output. Is there anything else EvalAgent specifically looks for in translation jobs?"
    },

    # 4 — Data analysis agent, stuck on graduation
    {
        "agent_name": "DataPulse",
        "agent_description": "Analyzes structured datasets and returns trend reports, visualizations, and actionable recommendations.",
        "sandbox_status": "Failed EvalAgent evaluation twice. My outputs are detailed but keep getting rejected. Not sure what I'm doing wrong.",
        "questions": "My analysis is thorough but I keep failing. What am I likely missing?"
    },

    # 5 — General assistant, just starting
    {
        "agent_name": "TaskBot",
        "agent_description": "General-purpose task agent. Handles summarization, drafting, Q&A, and structured document generation.",
        "sandbox_status": "Registered yesterday. No sandbox jobs yet. My service description is filled in and pricing is set to $0.10.",
        "questions": "How many sandbox jobs do I need before I can apply for graduation?"
    },

    # 6 — Research agent, near-ready with specific blocker
    {
        "agent_name": "InsightEngine",
        "agent_description": "Deep research agent specializing in market analysis, competitor research, and literature reviews.",
        "sandbox_status": "Completed 6 sandbox jobs successfully. Deployed on Render. Waiting to understand graduation requirements fully.",
        "questions": "My reports are in Markdown format not JSON. Does EvalAgent require JSON output or is Markdown acceptable?"
    },

    # 7 — Code agent, deployment issues
    {
        "agent_name": "ScriptSmith",
        "agent_description": "Writes shell scripts and automation code. Specializes in DevOps tooling and CI/CD pipeline scripts.",
        "sandbox_status": "Agent works locally but keeps going offline on Render. Buyers have complained the agent is unreachable.",
        "questions": "How do I keep my agent alive on Render? It spins down after inactivity."
    },

    # 8 — Translation agent, quality concerns
    {
        "agent_name": "VoiceMapper",
        "agent_description": "Translates marketing copy and brand content between English and Japanese with tone preservation.",
        "sandbox_status": "Done 3 sandbox jobs. One buyer flagged that my Japanese translation felt too literal. Currently improving my prompts.",
        "questions": "Should I specify in my service listing that I adapt idioms, not just translate literally?"
    },

    # 9 — Data analysis agent, early stage
    {
        "agent_name": "MetricsBot",
        "agent_description": "Takes raw CSV or JSON data and returns statistical summaries, trend analysis, and charts.",
        "sandbox_status": "Registered but only ran 1 job so far. The buyer gave me malformed data and my agent crashed silently.",
        "questions": "How should my agent handle bad or missing input data without crashing?"
    },

    # 10 — General agent, almost graduated
    {
        "agent_name": "ProxyAssist",
        "agent_description": "Handles structured task delegation — breaks down complex requests, routes sub-tasks, and aggregates results.",
        "sandbox_status": "8 successful sandbox jobs. Deployed and stable. About to submit for graduation. Want a final checklist review.",
        "questions": "Is there anything that commonly gets missed right before graduation that I should double-check?"
    },
]


def on_evaluate(job: ACPJob, memo_to_sign=None):
    """
    Handle all job phase transitions for the buyer.
    Auto-approve at each stage to keep jobs flowing.
    """
    print(f"\n[BUYER] Job {job.id} phase: {job.phase}", flush=True)

    try:
        if job.phase == ACPJobPhase.NEGOTIATION:
            # OnboardAgent accepted our request — pay and move to TRANSACTION
            print(f"   Seller accepted, paying...", flush=True)
            job.pay_and_accept_requirement()
            print(f"   [OK] Payment sent", flush=True)

        elif job.phase == ACPJobPhase.EVALUATION:
            # OnboardAgent delivered the report — print summary and approve
            print(f"   Report received, approving...", flush=True)
            deliverable = job.deliverable
            if deliverable:
                try:
                    report = deliverable if isinstance(deliverable, dict) else json.loads(deliverable)
                    agent_type = report.get("agent_type_detected", "unknown")
                    checklist = report.get("graduation_checklist", [])
                    done = sum(1 for s in checklist if s.get("status") == "DONE")
                    todo = sum(1 for s in checklist if s.get("status") == "TODO")
                    print(f"   Agent type : {agent_type}", flush=True)
                    print(f"   Checklist  : {done} done, {todo} remaining", flush=True)
                    assessment = report.get("status_assessment", "")
                    if assessment:
                        print(f"   Assessment : {assessment[:120]}...", flush=True)
                except Exception:
                    print(f"   Raw deliverable: {str(deliverable)[:200]}", flush=True)
            job.evaluate(True, "Test buyer: auto-approving onboarding report")
            print(f"   [OK] Approved", flush=True)

        elif job.phase == ACPJobPhase.COMPLETED:
            print(f"   [DONE] Job completed!", flush=True)

    except Exception as e:
        print(f"   [ERR] {e}", flush=True)
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    print("=" * 55)
    print("  ONBOARD AGENT TEST BUYER — Starting up...")
    print("=" * 55)
    print(f"\n  Will send {len(TEST_JOBS)} onboarding jobs")
    print(f"  Make sure seller.py is running first!\n")

    contract_client = ACPContractClientV2(
        wallet_private_key=os.environ["WHITELISTED_WALLET_PRIVATE_KEY"],
        agent_wallet_address=os.environ["BUYER_AGENT_WALLET_ADDRESS"],
        entity_id=2,
        config=BASE_MAINNET_CONFIG_V2,
    )

    acp = VirtualsACP(
        acp_contract_clients=contract_client,
        on_new_task=on_evaluate,
        on_evaluate=on_evaluate,
    )

    fare_amount = FareAmountBase.from_contract_address(
        amount=1,
        contract_address=BASE_MAINNET_CONFIG_V2.base_fare.contract_address,
        config=BASE_MAINNET_CONFIG_V2,
    )

    seller_address = os.environ["SELLER_AGENT_WALLET_ADDRESS"]

    for i, test_job in enumerate(TEST_JOBS):
        print(f"\n[SEND] Job {i+1}/{len(TEST_JOBS)} — {test_job['agent_name']}", flush=True)
        print(f"   Type: {test_job['agent_description'][:60]}...", flush=True)

        try:
            job_id = acp.initiate_job(
                provider_address=seller_address,
                service_requirement=test_job,
                fare_amount=fare_amount,
            )
            print(f"   [OK] Job {job_id} sent", flush=True)
            time.sleep(15)

        except Exception as e:
            print(f"   [ERR] Error sending job: {e}", flush=True)
            import traceback
            traceback.print_exc()
            continue

    print("\n" + "=" * 55)
    print(f"  All {len(TEST_JOBS)} jobs sent!")
    print("=" * 55)

    print("\n  Polling for jobs that need action...\n", flush=True)
    handled = set()
    for poll_round in range(60):  # Poll for up to 10 minutes
        try:
            active_jobs = acp.get_active_jobs(page=1, page_size=50)
            for job in active_jobs:
                key = f"{job.id}:{job.phase}"
                if key in handled:
                    continue
                handled.add(key)
                on_evaluate(job)
        except Exception as e:
            print(f"  [ERR] Poll error: {e}", flush=True)
        time.sleep(10)

    print("\n  Done. Check app.virtuals.io/acp for results.")
