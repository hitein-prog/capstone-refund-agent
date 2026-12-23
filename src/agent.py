import os
from datetime import datetime
import pandas as pd
import chromadb
import ollama
from risk_model import RefundRiskPredictor

client = ollama.Client(host="http://127.0.0.1:11434")

# Resolve paths relative to project root
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")
REPORT_PATH = os.path.join(BASE_DIR, "reports", "evaluation_report.md")

# Load tabular datasets
orders_df = pd.read_csv(os.path.join(DATA_DIR, "orders.csv"))
users_df = pd.read_csv(os.path.join(DATA_DIR, "users.csv"))
risk_predictor = RefundRiskPredictor()

# ==========================================
# 1. INDEX COMPANY POLICY INTO CHROMADB
# ==========================================
chroma_client = chromadb.Client()
policy_collection = chroma_client.create_collection(name="company_policy")

with open(os.path.join(DATA_DIR, "company_policy.md"), "r", encoding="utf-8") as f:
    raw_policy = f.read()

# Split policy markdown into section chunks
policy_chunks = [chunk.strip() for chunk in raw_policy.split("\n## ") if chunk.strip()]
for idx, chunk in enumerate(policy_chunks):
    text = chunk if chunk.startswith("#") else f"## {chunk}"
    emb = client.embed(model="nomic-embed-text", input=text)["embeddings"][0]
    policy_collection.add(ids=[f"policy_{idx}"], embeddings=[emb], documents=[text])


# ==========================================
# 2. DEFINE AGENT TOOLS
# ==========================================
def get_order_and_user_info(order_id: str) -> str:
    """Retrieve order tracking details, item info, and customer account history by order ID."""
    order_row = orders_df[orders_df["order_id"].str.upper() == order_id.strip().upper()]
    if order_row.empty:
        return f"Order ID '{order_id}' was not found in the database."

    order = order_row.iloc[0]
    user_row = users_df[users_df["user_id"] == order["user_id"]]
    user = user_row.iloc[0] if not user_row.empty else {}

    return (
        f"Order ID: {order['order_id']} | Customer: {user.get('customer_name', 'Unknown')} ({order['user_id']})\n"
        f"Item: {order['item_name']} | Category: {order['item_category']} | Amount: ${order['order_amount']}\n"
        f"Delivery Status: {order['delivery_status']} | Days Since Delivery: {order['days_since_delivery']} | Delay Days: {order['delay_days']}\n"
        f"Customer History -> Account Age: {user.get('account_age_days', 0)} days | "
        f"Past Returns (60d): {user.get('past_returns_60d', 0)} | Prior Chargebacks: {user.get('chargeback_history', 0)}"
    )


def search_company_policy(query: str) -> str:
    """Search official company return, shipping, and refund policies for relevant rules."""
    query_emb = client.embed(model="nomic-embed-text", input=query)["embeddings"][0]
    results = policy_collection.query(query_embeddings=[query_emb], n_results=2)
    return "\n\n".join(results["documents"][0])


def evaluate_refundability_risk(
    order_amount: float,
    past_returns_60d: int,
    account_age_days: int,
    chargeback_history: int,
    item_category: str,
) -> str:
    """Run the ML RefundRiskPredictor model to score refund abuse/eligibility risk."""
    prediction = risk_predictor.predict(
        order_amount=order_amount,
        past_returns_60d=past_returns_60d,
        account_age_days=account_age_days,
        chargeback_history=chargeback_history,
        item_category=item_category,
    )
    return (
        f"ML Risk Tier: {prediction['risk_tier']} | "
        f"Risk Probability: {prediction['risk_probability']} | "
        f"Restricted Category Flag: {prediction['restricted_category']}"
    )


TOOLS_MAP = {
    "get_order_and_user_info": get_order_and_user_info,
    "search_company_policy": search_company_policy,
    "evaluate_refundability_risk": evaluate_refundability_risk,
}


# ==========================================
# 3. AGENT EXECUTION LOOP
# ==========================================
def run_support_agent(ticket_text: str) -> dict:
    messages = [
        {
            "role": "system",
            "content": (
                "You are an automated customer support and risk-assessment agent. "
                "When given a customer ticket:\n"
                "1. Always look up the order and user profile first if an order ID is mentioned.\n"
                "2. Search the company policy to verify return windows, category restrictions, or delay rules.\n"
                "3. If the customer asks for a refund or return, call evaluate_refundability_risk using the retrieved order and customer numbers.\n"
                "4. Provide a clear, polite, policy-backed response stating the package status, refund eligibility, and risk assessment."
            ),
        },
        {"role": "user", "content": ticket_text},
    ]

    tool_trace = []

    while True:
        response = client.chat(
            model="gemma4:12b",
            messages=messages,
            tools=[get_order_and_user_info, search_company_policy, evaluate_refundability_risk],
            options={"num_ctx": 16384, "temperature": 0.1},
        )
        messages.append(response.message)

        if not response.message.tool_calls:
            return {
                "ticket": ticket_text,
                "tools_called": tool_trace,
                "final_response": response.message.content.strip(),
            }

        for tool_call in response.message.tool_calls:
            fn_name = tool_call.function.name
            fn_args = tool_call.function.arguments
            tool_trace.append(f"{fn_name}({fn_args})")

            if fn_name in TOOLS_MAP:
                result = TOOLS_MAP[fn_name](**fn_args)
            else:
                result = f"Error: Unknown tool {fn_name}"

            messages.append({
                "role": "tool",
                "content": str(result),
                "tool_name": fn_name,
            })


# ==========================================
# 4. RUN EVALUATION & SAVE TEXT-ONLY REPORT
# ==========================================
if __name__ == "__main__":
    test_tickets = [
        {
            "id": "TCK-01",
            "category": "Package Tracking",
            "prompt": "Hi, can you tell me where my package ORD-101 is right now and when it will arrive?",
        },
        {
            "id": "TCK-02",
            "category": "High-Risk Refund Request",
            "prompt": "I want a full refund for order ORD-102. I opened the box and tried the watch, can I send it back?",
        },
        {
            "id": "TCK-03",
            "category": "Delayed Shipment Policy",
            "prompt": "My order ORD-103 has been stuck in customs for over a week. Do I qualify for a refund or replacement?",
        },
        {
            "id": "TCK-04",
            "category": "Expired Return Window",
            "prompt": "I bought sneakers in order ORD-104 last month and want to return them for my money back.",
        },
    ]

    results = []
    print("Running Capstone Support Agent on test tickets...\n")

    for t in test_tickets:
        print(f"Processing {t['id']} ({t['category']})...")
        output = run_support_agent(t["prompt"])
        results.append({**t, **output})
        print(f"  Tools used: {', '.join(output['tools_called'])}\n")

    # Write reproducible text-only Markdown report
    lines = [
        "# Capstone Agent Evaluation Report",
        "",
        f"- **Execution Timestamp:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "- **Local LLM Model:** `gemma4:12b` (via Ollama)",
        "- **Embedding Model:** `nomic-embed-text` (via Ollama + ChromaDB)",
        "- **Risk Classifier:** `RandomForestClassifier` (`scikit-learn`)",
        "",
        "## Summary Table",
        "",
        "| Ticket ID | Scenario | Tools Invoked | Status |",
        "| :--- | :--- | :--- | :--- |",
    ]

    for r in results:
        tools_summary = ", ".join([t.split("(")[0] for t in r["tools_called"]]) or "None"
        lines.append(f"| {r['id']} | {r['category']} | `{tools_summary}` | Completed |")

    lines.extend(["", "## Detailed Execution Logs", ""])

    for r in results:
        lines.extend([
            f"### {r['id']}: {r['category']}",
            f"**Customer Ticket:** {r['prompt']}",
            "",
            "**Tool Execution Trace:**",
        ])
        for call in r["tools_called"]:
            lines.append(f"- `{call}`")
        lines.extend([
            "",
            "**Agent Final Response:**",
            "```text",
            r["final_response"],
            "```",
            "",
            "---",
            "",
        ])

    with open(REPORT_PATH, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    print(f"Done! Reproducible text logs saved to: {REPORT_PATH}")
