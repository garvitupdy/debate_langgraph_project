import html
import json
import os
import requests
import streamlit as st

BACKEND_URL = 'https://debate-langgraph-project.onrender.com'

st.set_page_config(page_title="AI Debate Arena", layout="wide")

st.markdown("""
<style>
    /* Pro Agent Styling (Blue) */
    .pro-box {
        background-color: #e0f2fe;
        border-left: 5px solid #0284c7;
        padding: 20px;
        border-radius: 8px;
        color: #0c4a6e;
        margin-bottom: 10px;
        box-shadow: 0 2px 4px rgba(0,0,0,0.05);
    }
    
    /* Con Agent Styling (Yellow) */
    .con-box {
        background-color: #fef9c3;
        border-right: 5px solid #ca8a04;
        padding: 20px;
        border-radius: 8px;
        color: #713f12;
        margin-bottom: 10px;
        box-shadow: 0 2px 4px rgba(0,0,0,0.05);
    }
    
    /* Judge Agent Styling (Purple) */
    .judge-box {
        background-color: #f3e8ff;
        border-top: 5px solid #9333ea;
        padding: 25px;
        border-radius: 8px;
        color: #4c1d95;
        margin-top: 30px;
        box-shadow: 0 4px 6px rgba(0,0,0,0.1);
    }
    
    /* Round Header Styling */
    .round-header {
        text-align: center;
        color: #5E3A8FFF;
        padding-top: 15px;
        padding-bottom: 5px;
        border-bottom: 2px solid #ddd;
        margin-bottom: 20px;
        font-family: sans-serif;
    }
</style>
""", unsafe_allow_html=True)


def reset_debate():
    st.session_state.is_running = False
    st.session_state.debate_finished = False
    st.session_state.messages = []
    st.session_state.final_pro_history = []
    st.session_state.final_con_history = []
    st.session_state.verdict = None
    st.session_state.topic_rejected = False
    st.session_state.rejection_reason = ""

if "is_running" not in st.session_state:
    reset_debate()


def format_agent_response(msg_content):
    """Safely extracts claim and facts whether passed as dict or Pydantic model."""
    if hasattr(msg_content, "model_dump"):
        data = msg_content.model_dump()
    else:
        data = msg_content

    claim = data.get("claim", "")
    facts = "".join([f"<li>{f}</li>" for f in data.get("facts", [])])
    return f"<b>Claim:</b> {claim}<br><br><b>Facts Cited:</b><ul>{facts}</ul>"


def render_debate_ui(show_tabs=False, streaming_pro="", streaming_con=""):
    """Renders the debate UI from the current session state history."""
    
    if st.session_state.topic_rejected:
        st.error(f"🚨 **Debate Rejected:** {st.session_state.rejection_reason}")
        return

    current_round_rendered = 0
    cols = None
    
    for msg in st.session_state.messages:
        
        if msg["round"] != current_round_rendered:
            current_round_rendered = msg["round"]
            st.markdown(f"<div class='round-header'><h2>Round {current_round_rendered}</h2></div>", unsafe_allow_html=True)
            cols = st.columns(2)
        
        # Render Agent Outputs
        if msg["role"] == "pro" and cols:
            with cols[0]:
                content_html = format_agent_response(msg['content'])
                st.markdown(f"<div class='pro-box'><h3>🟦 Pro Agent</h3>{content_html}</div>", unsafe_allow_html=True)
        elif msg["role"] == "con" and cols:
            with cols[1]:
                content_html = format_agent_response(msg['content'])
                st.markdown(f"<div class='con-box'><h3>🟨 Con Agent</h3>{content_html}</div>", unsafe_allow_html=True)
                
        # Render Fact Checker Warnings
        elif msg["role"] == "warning_pro" and cols:
            with cols[0]:
                st.error(f"🔍 **Fact Check Strike:** {msg['content']}")
        elif msg["role"] == "warning_con" and cols:
            with cols[1]:
                st.error(f"🔍 **Fact Check Strike:** {msg['content']}")

    # Render live token streams for Pro / Con
    if streaming_pro or streaming_con:
        if streaming_pro and (cols is None or any(
            m["round"] == current_round_rendered and m["role"] == "con"
            for m in st.session_state.messages
        )):
            current_round_rendered += 1
            st.markdown(f"<div class='round-header'><h2>Round {current_round_rendered}</h2></div>", unsafe_allow_html=True)
            cols = st.columns(2)

        if streaming_pro and cols:
            with cols[0]:
                escaped = html.escape(streaming_pro)
                st.markdown(
                    f"<div class='pro-box'><h3>🟦 Pro Agent ⏳</h3><pre style='white-space:pre-wrap;margin:0;font-family:inherit;'>{escaped}</pre></div>",
                    unsafe_allow_html=True,
                )
        if streaming_con and cols:
            with cols[1]:
                escaped = html.escape(streaming_con)
                st.markdown(
                    f"<div class='con-box'><h3>🟨 Con Agent ⏳</h3><pre style='white-space:pre-wrap;margin:0;font-family:inherit;'>{escaped}</pre></div>",
                    unsafe_allow_html=True,
                )
                
    # Render Judge Verdict and Scorecards
    if st.session_state.verdict:
        v = st.session_state.verdict
        if hasattr(v, "model_dump"): v = v.model_dump()
        
        pro_s = v.get("pro_scores", {})
        con_s = v.get("con_scores", {})
        
        judge_html = f"""
        <div class='judge-box'>
            <h2>⚖️ The Judge's Verdict</h2>
            <p><b>🏆 Winner:</b> {v.get('winner', 'N/A')}</p>
            <p><b>💡 Key Deciding Factor:</b> {v.get('key_deciding_factor', '')}</p>
            <p><b>📝 Critique:</b> {v.get('brief_critique', '')}</p>
        """
        
        if v.get("notable_false_claims"):
            false_claims_list = "".join([f"<li>{fc}</li>" for fc in v["notable_false_claims"]])
            judge_html += f"<p><b>🚫 Notable Factual Infractions Penalized:</b><ul>{false_claims_list}</ul></p>"
            
        st.markdown(judge_html + "</div>", unsafe_allow_html=True)
        
        # Scorecard Markdown Table
        st.markdown("### 📊 Final Scorecard")
        st.markdown(f"""
        | Evaluation Parameter | 🟦 Pro Score | 🟨 Con Score |
        | :--- | :---: | :---: |
        | **Factual Accuracy** | {pro_s.get('factual_accuracy', '-')} / 10 | {con_s.get('factual_accuracy', '-')} / 10 |
        | **Logical Consistency** | {pro_s.get('logical_consistency', '-')} / 10 | {con_s.get('logical_consistency', '-')} / 10 |
        | **Rebuttal Strength** | {pro_s.get('rebuttal_strength', '-')} / 10 | {con_s.get('rebuttal_strength', '-')} / 10 |
        | **Source Material Usage** | {pro_s.get('source_material_usage', '-')} / 10 | {con_s.get('source_material_usage', '-')} / 10 |
        """)
        
    # Render Tabs
    if show_tabs and st.session_state.verdict:
        st.markdown("---")
        st.markdown("### 📜 Complete Transcripts")
        tab_pro, tab_con = st.tabs(["🟦 Pro Transcript", "🟨 Con Transcript"])
        
        with tab_pro:
            for i, res in enumerate(st.session_state.final_pro_history):
                st.markdown(f"**Round {i+1}:**")
                st.markdown(format_agent_response(res), unsafe_allow_html=True)
                st.divider()
        with tab_con:
            for i, res in enumerate(st.session_state.final_con_history):
                st.markdown(f"**Round {i+1}:**")
                st.markdown(format_agent_response(res), unsafe_allow_html=True)
                st.divider()


# ==========================================
# APP LAYOUT
# ==========================================

st.title("⚖️ AI Debate Arena")
st.write("Watch two AI agents debate a topic over 3 rounds with real-time fact-checking and a final verdict.")

col1, col2, col3 = st.columns([6, 2, 2])
with col1:
    topic = st.text_input("Enter the Debate Topic:", placeholder="e.g., Remote work is more productive than office work")
with col2:
    st.write("") 
    if st.button("🚀 Start Debate", use_container_width=True, type="primary"):
        if topic:
            reset_debate()
            st.session_state.is_running = True
        else:
            st.warning("Please enter a topic first.")
with col3:
    st.write("") 
    if st.button("🔄 Clear / Reset", use_container_width=True):
        reset_debate()
        st.rerun()

st.markdown("---")

# ==========================================
# FASTAPI BACKEND STREAMING EXECUTION
# ==========================================

if st.session_state.is_running and not st.session_state.debate_finished:
    ui_container = st.empty()
    current_round_tracker = 1
    streaming_pro = ""
    streaming_con = ""
    had_error = False

    with st.spinner("The debate is live. Agents are deliberating..."):
        try:
            with requests.post(
                f"{BACKEND_URL}/debate/stream",
                json={"topic": topic},
                stream=True,
                timeout=300,
            ) as resp:
                resp.raise_for_status()

                for line in resp.iter_lines(decode_unicode=True):
                    if not line:
                        continue

                    event = json.loads(line)
                    event_type = event.get("event", "update")
                    node_name = event.get("node")

                    if event_type == "error" or node_name == "error":
                        update_data = event.get("data", {})
                        st.error(f"Backend error: {update_data.get('detail', 'Unknown error')}")
                        had_error = True
                        break

                    if event_type == "token":
                        token = event.get("token", "")
                        if node_name == "pro":
                            streaming_pro += token
                        elif node_name == "con":
                            streaming_con += token
                        with ui_container.container():
                            render_debate_ui(
                                show_tabs=False,
                                streaming_pro=streaming_pro,
                                streaming_con=streaming_con,
                            )
                        continue

                    update_data = event.get("data", {})

                    # 1. Topic Rejection Handling
                    if node_name == "topic_check":
                        if not update_data.get("is_debatable", True):
                            st.session_state.topic_rejected = True
                            st.session_state.rejection_reason = update_data.get(
                                "rejection_reason", "Topic violates guidelines."
                            )
                            break

                    # 2. Pro Agent Turn
                    elif node_name == "pro":
                        streaming_pro = ""
                        response = update_data["pro_history"][0]
                        st.session_state.messages.append(
                            {"round": current_round_tracker, "role": "pro", "content": response}
                        )
                        st.session_state.final_pro_history.append(response)

                    # 3. Pro Fact-Check Verification
                    elif node_name == "fact_check_pro":
                        if update_data.get("fact_check_logs"):
                            log = update_data["fact_check_logs"][0]
                            st.session_state.messages.append(
                                {"round": current_round_tracker, "role": "warning_pro", "content": log}
                            )

                    # 4. Con Agent Turn
                    elif node_name == "con":
                        streaming_con = ""
                        response = update_data["con_history"][0]
                        st.session_state.messages.append(
                            {"round": current_round_tracker, "role": "con", "content": response}
                        )
                        st.session_state.final_con_history.append(response)
                        current_round_tracker += 1

                    # 5. Con Fact-Check Verification
                    elif node_name == "fact_check_con":
                        if update_data.get("fact_check_logs"):
                            log = update_data["fact_check_logs"][0]
                            st.session_state.messages.append(
                                {
                                    "round": max(1, current_round_tracker - 1),
                                    "role": "warning_con",
                                    "content": log,
                                }
                            )

                    # 6. Judge Verdict
                    elif node_name == "judge":
                        st.session_state.verdict = update_data["verdict"]

                    # Re-render UI dynamically
                    with ui_container.container():
                        render_debate_ui(
                            show_tabs=False,
                            streaming_pro=streaming_pro,
                            streaming_con=streaming_con,
                        )

        except requests.exceptions.ConnectionError:
            st.error(
                f"Could not connect to the FastAPI backend at `{BACKEND_URL}`. "
                "Please start it with `uvicorn fast:app --reload`."
            )
            had_error = True
        except requests.exceptions.RequestException as exc:
            st.error(f"Request to backend failed: {exc}")
            had_error = True

    st.session_state.is_running = False
    if not had_error:
        st.session_state.debate_finished = True
        st.rerun()

elif st.session_state.debate_finished:
    render_debate_ui(show_tabs=True)
