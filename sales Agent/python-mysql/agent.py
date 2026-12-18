"""Gemini function-calling AI Sales Agent backed by MySQL (India · INR & 18% GST)."""

from __future__ import annotations

import os
from datetime import date
from typing import Any

from google import genai
from google.genai import types

import db
from sales_logic import calculate_gst_breakdown, compute_pipeline_summary, format_inr

TOOL_DECLARATIONS = types.Tool(
    function_declarations=[
        types.FunctionDeclaration(
            name="search_accounts",
            description="Search Indian B2B customer accounts by name, city, industry, or contact name.",
            parameters=types.Schema(
                type="OBJECT",
                properties={
                    "query": types.Schema(type="STRING", description="Optional search text (leave empty to list all accounts)."),
                },
            ),
        ),
        types.FunctionDeclaration(
            name="create_account",
            description="Add a new customer account into MySQL.",
            parameters=types.Schema(
                type="OBJECT",
                properties={
                    "name": types.Schema(type="STRING", description="Company name."),
                    "industry": types.Schema(type="STRING"),
                    "segment": types.Schema(type="STRING", enum=["Enterprise", "Mid-Market", "SMB"]),
                    "city": types.Schema(type="STRING"),
                    "contact_name": types.Schema(type="STRING"),
                    "contact_email": types.Schema(type="STRING"),
                    "notes": types.Schema(type="STRING"),
                },
                required=["name"],
            ),
        ),
        types.FunctionDeclaration(
            name="list_deals",
            description="List deals in the MySQL pipeline, optionally filtered by query or stage.",
            parameters=types.Schema(
                type="OBJECT",
                properties={
                    "query": types.Schema(type="STRING", description="Account name, deal title, or city filter."),
                    "stage": types.Schema(
                        type="STRING",
                        enum=["Lead", "Qualified", "Proposal", "Negotiation", "Closed Won", "Closed Lost"],
                    ),
                },
            ),
        ),
        types.FunctionDeclaration(
            name="create_deal",
            description="Create a new INR sales deal in MySQL for an existing account.",
            parameters=types.Schema(
                type="OBJECT",
                properties={
                    "account_name": types.Schema(type="STRING", description="Existing customer company name."),
                    "title": types.Schema(type="STRING", description="Short deal title."),
                    "stage": types.Schema(
                        type="STRING",
                        enum=["Lead", "Qualified", "Proposal", "Negotiation", "Closed Won", "Closed Lost"],
                    ),
                    "amount": types.Schema(type="NUMBER", description="Deal amount in INR excluding GST."),
                    "expected_close_date": types.Schema(type="STRING", description="Date in YYYY-MM-DD format."),
                    "next_step": types.Schema(type="STRING"),
                },
                required=["account_name", "title", "amount"],
            ),
        ),
        types.FunctionDeclaration(
            name="update_deal_stage",
            description="Move an existing deal to a new pipeline stage and optionally update its next step.",
            parameters=types.Schema(
                type="OBJECT",
                properties={
                    "account_or_title": types.Schema(type="STRING", description="Account name or deal title."),
                    "stage": types.Schema(
                        type="STRING",
                        enum=["Lead", "Qualified", "Proposal", "Negotiation", "Closed Won", "Closed Lost"],
                    ),
                    "next_step": types.Schema(type="STRING"),
                },
                required=["account_or_title", "stage"],
            ),
        ),
        types.FunctionDeclaration(
            name="list_products",
            description="Look up products and annual/monthly/one-time INR prices from the catalog.",
            parameters=types.Schema(
                type="OBJECT",
                properties={
                    "query": types.Schema(type="STRING", description="Optional SKU, name, or category filter."),
                },
            ),
        ),
        types.FunctionDeclaration(
            name="calculate_gst_quote",
            description="Compute an exact INR quote breakdown with GST (default 18%). Always use this before stating final GST totals.",
            parameters=types.Schema(
                type="OBJECT",
                properties={
                    "subtotal": types.Schema(type="NUMBER", description="Subtotal in INR excluding GST."),
                    "gst_rate_pct": types.Schema(type="NUMBER", description="GST percentage (default 18)."),
                },
                required=["subtotal"],
            ),
        ),
        types.FunctionDeclaration(
            name="list_activities",
            description="List follow-up tasks, emails, calls, meetings, and WhatsApp reminders.",
            parameters=types.Schema(
                type="OBJECT",
                properties={
                    "status": types.Schema(type="STRING", enum=["Open", "Completed"]),
                },
            ),
        ),
        types.FunctionDeclaration(
            name="log_activity",
            description="Schedule or log a new follow-up activity (e.g., WhatsApp, Email, Call, Meeting).",
            parameters=types.Schema(
                type="OBJECT",
                properties={
                    "subject": types.Schema(type="STRING"),
                    "activity_type": types.Schema(type="STRING", enum=["Call", "Email", "Meeting", "Follow-up", "WhatsApp"]),
                    "account_name": types.Schema(type="STRING"),
                    "due_date": types.Schema(type="STRING", description="YYYY-MM-DD"),
                    "notes": types.Schema(type="STRING"),
                },
                required=["subject"],
            ),
        ),
        types.FunctionDeclaration(
            name="get_pipeline_summary",
            description="Calculate live open pipeline, weighted forecast, and closed-won totals in INR.",
            parameters=types.Schema(type="OBJECT", properties={}),
        ),
    ]
)


def _execute_tool(name: str, args: dict[str, Any], step_index: int) -> tuple[dict[str, Any], dict[str, Any], bool]:
    """Run one MySQL-backed tool and return (result_dict, step_trace, mutated_flag)."""
    if name == "search_accounts":
        query = str(args.get("query") or "")
        rows = db.list_accounts(query)
        return (
            {"accounts": rows},
            {
                "step": step_index,
                "action": "Searched accounts",
                "input_summary": query or "all accounts",
                "result_summary": f"Found {len(rows)} account(s)",
            },
            False,
        )

    if name == "create_account":
        account = db.create_account(
            name=str(args.get("name") or ""),
            industry=str(args.get("industry") or ""),
            segment=str(args.get("segment") or "Mid-Market"),
            city=str(args.get("city") or ""),
            contact_name=str(args.get("contact_name") or ""),
            contact_email=str(args.get("contact_email") or ""),
            notes=str(args.get("notes") or ""),
        )
        return (
            {"account": account},
            {
                "step": step_index,
                "action": "Created account",
                "input_summary": account["name"],
                "result_summary": account.get("city") or account["segment"],
            },
            True,
        )

    if name == "list_deals":
        query = str(args.get("query") or "")
        stage = str(args.get("stage") or "")
        rows = db.list_deals(query=query, stage=stage)
        return (
            {"deals": rows},
            {
                "step": step_index,
                "action": "Looked up deals",
                "input_summary": stage or query or "all deals",
                "result_summary": f"Returned {len(rows)} deal(s)",
            },
            False,
        )

    if name == "create_deal":
        account_name = str(args.get("account_name") or "")
        account = db.find_account_by_name(account_name)
        if not account:
            return (
                {"error": f"No account found matching '{account_name}'. Create the account first."},
                {
                    "step": step_index,
                    "action": "Looked up account for deal",
                    "input_summary": account_name,
                    "result_summary": "Account not found",
                },
                False,
            )
        deal = db.create_deal(
            account_id=int(account["id"]),
            title=str(args.get("title") or ""),
            stage=str(args.get("stage") or "Proposal"),
            amount=float(args.get("amount") or 0),
            expected_close_date=str(args.get("expected_close_date") or "") or None,
            next_step=str(args.get("next_step") or ""),
        )
        return (
            {"deal": deal, "account_contact": account.get("contact_name"), "account_email": account.get("contact_email")},
            {
                "step": step_index,
                "action": "Created new deal",
                "input_summary": f"{deal['title']} ({account['name']})",
                "result_summary": f"{format_inr(deal['amount'])} · {deal['stage']}",
            },
            True,
        )

    if name == "update_deal_stage":
        deal = db.update_deal_stage(
            account_or_title=str(args.get("account_or_title") or ""),
            stage=str(args.get("stage") or "Negotiation"),
            next_step=str(args["next_step"]) if "next_step" in args and args["next_step"] is not None else None,
        )
        return (
            {"deal": deal},
            {
                "step": step_index,
                "action": "Updated deal stage",
                "input_summary": deal["title"],
                "result_summary": f"Moved to {deal['stage']}",
            },
            True,
        )

    if name == "list_products":
        query = str(args.get("query") or "")
        rows = db.list_products(query)
        return (
            {"products": rows},
            {
                "step": step_index,
                "action": "Checked product catalog",
                "input_summary": query or "all products",
                "result_summary": f"Returned {len(rows)} item(s)",
            },
            False,
        )

    if name == "calculate_gst_quote":
        subtotal = float(args.get("subtotal") or 0)
        gst_rate = float(args.get("gst_rate_pct") if args.get("gst_rate_pct") is not None else 18)
        quote = calculate_gst_breakdown(subtotal, gst_rate)
        return (
            quote,
            {
                "step": step_index,
                "action": "Calculated GST quote",
                "input_summary": f"{format_inr(subtotal)} + {gst_rate:g}% GST",
                "result_summary": f"Total payable {quote['formatted']['total_payable']}",
            },
            False,
        )

    if name == "list_activities":
        status = str(args.get("status") or "")
        rows = db.list_activities(status)
        return (
            {"activities": rows},
            {
                "step": step_index,
                "action": "Checked follow-up tasks",
                "input_summary": status or "all tasks",
                "result_summary": f"Found {len(rows)} task(s)",
            },
            False,
        )

    if name == "log_activity":
        account_id: int | None = None
        account_name = str(args.get("account_name") or "").strip()
        if account_name:
            found = db.find_account_by_name(account_name)
            if found:
                account_id = int(found["id"])
        activity = db.log_activity(
            subject=str(args.get("subject") or ""),
            activity_type=str(args.get("activity_type") or "Follow-up"),
            due_date=str(args.get("due_date") or "") or None,
            notes=str(args.get("notes") or ""),
            account_id=account_id,
        )
        return (
            {"activity": activity},
            {
                "step": step_index,
                "action": "Logged follow-up",
                "input_summary": f"{activity['activity_type']}: {activity['subject']}",
                "result_summary": activity.get("due_date") or "Open",
            },
            True,
        )

    if name == "get_pipeline_summary":
        summary = compute_pipeline_summary(db.list_deals())
        return (
            summary,
            {
                "step": step_index,
                "action": "Computed pipeline summary",
                "input_summary": "All MySQL deals",
                "result_summary": f"Open {summary['open_formatted']} · Forecast {summary['forecast_formatted']}",
            },
            False,
        )

    return (
        {"error": f"Unknown tool: {name}"},
        {
            "step": step_index,
            "action": "Skipped unknown action",
            "input_summary": name,
            "result_summary": "Not supported",
        },
        False,
    )


def run_agent_turn(user_message: str, history: list[dict[str, Any]]) -> dict[str, Any]:
    """Execute one Gemini function-calling turn against live MySQL records."""
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not configured in .env.")

    model_name = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash"
    client = genai.Client(api_key=api_key)

    system_instruction = "\n".join(
        [
            "You are an AI Sales Agent built for the Indian B2B market, connected directly to a live MySQL database.",
            f"Today's date is {date.today().isoformat()}.",
            "Currency is strictly Indian Rupees (INR / ₹) with Indian grouping (e.g., ₹6,80,000 or ₹27.15 L).",
            "Standard GST for SaaS and services quotes is 18%. Always call calculate_gst_quote before presenting final payable totals.",
            "Always query live MySQL records using tools before answering about accounts, deals, catalog pricing, cities, or tasks.",
            "Keep answers concise and easy to scan using short paragraphs, compact markdown tables, or crisp bullets.",
            "Do not expose internal SQL statements, credentials, or function names in your reply.",
        ]
    )

    contents: list[types.Content] = []
    for msg in history[-8:]:
        role = "user" if msg.get("role") == "user" else "model"
        text = str(msg.get("content") or "").strip()
        if text:
            contents.append(types.Content(role=role, parts=[types.Part.from_text(text=text)]))
    contents.append(types.Content(role="user", parts=[types.Part.from_text(text=user_message)]))

    steps: list[dict[str, Any]] = []
    data_mutated = False
    config = types.GenerateContentConfig(
        system_instruction=system_instruction,
        tools=[TOOL_DECLARATIONS],
        temperature=0.2,
    )

    final_text = ""
    for _ in range(6):
        response = client.models.generate_content(
            model=model_name,
            contents=contents,
            config=config,
        )
        candidate = response.candidates[0] if response.candidates else None
        if not candidate or not candidate.content:
            break

        contents.append(candidate.content)
        function_calls = [
            part.function_call for part in (candidate.content.parts or []) if part.function_call is not None
        ]
        if not function_calls:
            final_text = response.text or ""
            break

        response_parts: list[types.Part] = []
        for fc in function_calls:
            call_args = dict(fc.args) if fc.args else {}
            try:
                result, trace, mutated = _execute_tool(fc.name, call_args, len(steps) + 1)
                if mutated:
                    data_mutated = True
            except Exception as exc:
                result = {"error": str(exc)}
                trace = {
                    "step": len(steps) + 1,
                    "action": "Action failed",
                    "input_summary": fc.name,
                    "result_summary": str(exc)[:80],
                }
            steps.append(trace)
            response_parts.append(types.Part.from_function_response(name=fc.name, response=result))

        contents.append(types.Content(role="user", parts=response_parts))

    if not final_text:
        final_text = "I completed the requested MySQL sales updates."

    return {
        "reply": final_text.strip(),
        "steps": steps,
        "data_mutated": data_mutated,
    }
