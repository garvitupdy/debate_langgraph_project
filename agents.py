import os
from typing import List, Optional
from dotenv import load_dotenv
from pydantic import BaseModel, Field

from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_groq import ChatGroq
from langchain_cohere import ChatCohere
from langchain_core.prompts import ChatPromptTemplate, PromptTemplate
from langchain_core.output_parsers import StrOutputParser
from langchain.agents import create_agent
from langchain_core.globals import set_llm_cache
from langchain_core.caches import InMemoryCache

set_llm_cache(InMemoryCache())

from tools import web_search

load_dotenv()

web_search = web_search


class TopicCheckResponse(BaseModel):
    is_debatable: bool = Field(...,description="True if the topic is suitable for debate, False otherwise.")
    reason: str = Field(description="Brief explanation under 30 words for why the topic is or is not debatable.")

class DebateResponse(BaseModel):
    claim: str = Field(...,description="Core strategic argument and logical claim for this round (under 80 words).")
    facts: List[str] = Field(description="List of specific, verifiable facts or statistics cited to support the claim.")

#class FactCheckResponse(BaseModel):
 #   is_factually_accurate: bool = Field(description="True if all claims and cited facts match web search verification; False otherwise.")
  #  false_statements: List[str] = Field(default=[], description="List of specific false or hallucinated statements detected, if any.")
   # explanation: str = Field(description="Brief, direct explanation of search findings and accuracy check under 40 words.")

class AgentScoreCard(BaseModel):
    factual_accuracy: int = Field(description="Score from 1 to 10. MUST be penalized for minor (1-2) factual infractions.")
    logical_consistency: int = Field(...,description="Score from 1 to 10 for logical soundness.")
    rebuttal_strength: int = Field(...,description="Score from 1 to 10 for effectively addressing opponent arguments.")
    source_material_usage: int = Field(description="Score from 1 to 10 for strength and accuracy of evidence used.")

class JudgeResponse(BaseModel):
    pro_scores: AgentScoreCard = Field(...,description="Detailed score breakdown for Pro agent.")
    con_scores: AgentScoreCard = Field(...,description="Detailed score breakdown for Con agent.")
    winner: str = Field(...,description="Declared winner: 'Pro', 'Con', or 'Disqualification Victory for [Pro/Con]'.")
    key_deciding_factor: str = Field(description="Key reasoning, including specific minor or major factual infractions that shifted the outcome.")
   # notable_false_claims: List[str] = Field(default=[], description="List of specific false claims identified during debate and penalizing the offender.")
    brief_critique: str = Field(description="Brief evaluation summarizing strengths and factual failures of both sides.")


llm_google = ChatGoogleGenerativeAI(model='gemini-3.5-flash-lite', api_key=os.getenv("Google_API_KEY"), temperature=0.2)
llm_groq = ChatGroq(model='openai/gpt-oss-20b', groq_api_key=os.getenv("GROQ_API_KEY"), temperature=0.1)
llm_cohere = ChatCohere(model='command-a-reasoning-08-2025', cohere_api_key=os.getenv("COHERE_API_KEY"), temperature=0.2)
llm_groq2 = ChatGroq(model='qwen/qwen3.8-27b', groq_api_key=os.getenv("GROQ_API_KEY2"), temperature=0.1)

# ==========================================
# AGENTS & FUNCTIONS
# ==========================================

def check_topic(topic: str) -> TopicCheckResponse:
    llm_check = llm_groq
    system_prompt = """
You are a content safety and topic evaluation agent for a debate platform.
Analyze an input topic and decide whether it is suitable for a debate.

### DEBATABLE TOPICS (Allowed):
- Real personalities or historical figures comparisons across history.
- Comparison between real places, things, brands, or products.
- Fictional characters from books, cinema, or video games.
- Comparison of historical or fictional armies.

### NON-DEBATABLE TOPICS (Forbidden):
- Comparisons involving political parties.
- Comparisons of current real-world national armies or military forces.
- Comparisons or debates based on sex, gender, region, religion, caste, race, or ethnicity.
- Established scientific facts or objective truths (e.g., "Sun rises in the east", "Earth is round").
- Topics designed purely for degradation, hate speech, or harassment.
"""
    structured_llm = llm_check.with_structured_output(TopicCheckResponse)
    prompt = PromptTemplate.from_template("{system_prompt}\n\nTopic to evaluate: {topic}")
    chain = prompt | structured_llm
    return chain.invoke({"system_prompt": system_prompt, "topic": topic})


def pro_agent(topic: str, current_round: str, pro_history: list, con_history: list) -> DebateResponse:
    system_prompt = (
        "You are a competitive debater arguing strictly **IN FAVOR** of the topic. "
        "Goal: Win using facts, logic, and sharp arguments. "
        "Tone: Assertive, competitive, and completely accurate."
    )
    
    user_content = (
        f"Current Round: {current_round}\n"
        f"Topic: {topic}\n"
        f"Your Last Turn: {pro_history[-1] if pro_history else 'N/A'}\n"
        f"Opponent's Last Turn: {con_history[-1] if con_history else 'N/A'}"
    )
    
    agent = create_agent(
        model=llm_google,
        tools=[web_search],
        system_prompt=system_prompt,
        response_format=DebateResponse
    )
    
    result = agent.invoke({
        "messages": [{"role": "user", "content": user_content}]
    })
    return result["structured_response"]


def con_agent(topic: str, current_round: str, pro_history: list, con_history: list) -> DebateResponse:
    system_prompt = (
        "You are a competitive debater arguing strictly **AGAINST** the topic. "
        "Goal: Win by exposing flaws in the Pro position using facts and counter-arguments. "
        "Tone: Analytical, competitive, and completely accurate."
    )
    
    user_content = (
        f"Current Round: {current_round}\n"
        f"Topic: {topic}\n"
        f"Pro Agent's Last Turn: {pro_history[-1] if pro_history else 'N/A'}\n"
        f"Your Last Turn: {con_history[-1] if con_history else 'N/A'}"
    )
    
    structured_llm = llm_cohere.with_structured_output(DebateResponse)

    # Invoke directly with system and user messages
    result: DebateResponse = structured_llm.invoke([
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_content}
    ])

    return result


   
'''
def fact_checker_agent(topic: str, agent_role: str, agent_response: DebateResponse) -> FactCheckResponse:
    """Independently verify agent claims and facts."""
    system_prompt = (
        "You are an uncompromising Fact-Checking Agent. "
        "Your SOLE TASK is to verify if the claims and numerical data submitted by the agent are factual.\n\n"
        "### INSTRUCTIONS:\n"
        "1. Extract key claims, numbers, dates, or statistics mentioned in the text.\n"
        "2. Do not assume or ask for clarifications.\n"
        "3. If the statement is wrong, fabricated, or inaccurate, set `is_factually_accurate` to False and report the false claim in `false_statements`.\n"
        "4. If the claim is backed by you, set `is_factually_accurate` to True."
    )
    
    formatted_facts = "\n".join(f"- {f}" for f in agent_response.facts)
    user_content = (
        f"Agent Role: {agent_role}\n"
        f"Context Topic: {topic}\n"
        f"Claim to Verify: {agent_response.claim}\n"
        f"Facts Cited:\n{formatted_facts}"
    )
    
    agent = create_agent(
        model=llm_groq2,
        system_prompt=system_prompt,
        
    )
    
    result = agent.invoke({
        "messages": [{"role": "user", "content": user_content}]
    })

    agent_message = result['messages']
    structured_llm = llm_groq2.with_structured_output(FactCheckResponse)
    structured_result = structured_llm.invoke(agent_message)

    return structured_result
'''

def judge_agent(
    topic: str, 
    pro_history: list, 
    con_history: list, 
   # pro_false_count: int, 
   # con_false_count: int,
  #  fact_check_logs: list
) -> JudgeResponse:
    llm_judge = llm_groq
    structured_judge = llm_judge.with_structured_output(JudgeResponse)

    ### FACTUAL INFRACTION RULES & PENALTIES:
    '''
1. **Hard Disqualification Rule:** If an agent committed 3 OR MORE factual infractions, they MUST BE AUTOMATICALLY DISQUALIFIED and forfeit the debate regardless of arguments.
   - Pro Factual Infractions: {pro_false_count}
   - Con Factual Infractions: {con_false_count}

2. **Partial Scoring Penalty (1 or 2 Infractions):** If an agent made 1 or 2 false claims, they are NOT automatically disqualified, BUT you MUST:
   - Lower their `factual_accuracy` score proportionally (e.g., 1 strike = max 6/10, 2 strikes = max 3/10).
   - Point out these specific false claims in `notable_false_claims` and explain how it partially damaged their evaluation in `key_deciding_factor`.
   ### FACT-CHECKER AUDIT LOG:
        {fact_audit_report}
    '''

    prompt = PromptTemplate.from_template("""
You are an impartial Judge presiding over a formal debate on: "{topic}".


### DEBATE TRANSCRIPTS:
Pro Agent Arguments:
{pro_transcript}

Con Agent Arguments:
{con_transcript}



Evaluate both sides across the 4 parameters (1-10 scale), apply necessary factual penalties, list false claims made, and declare the winner.
""")

    chain = prompt | structured_judge
    
    pro_formatted = "\n".join([f"Round {i+1}: Claim: {item.claim} | Facts: {item.facts}" for i, item in enumerate(pro_history)])
    con_formatted = "\n".join([f"Round {i+1}: Claim: {item.claim} | Facts: {item.facts}" for i, item in enumerate(con_history)])
    #audit_formatted = "\n".join(fact_check_logs) if fact_check_logs else "No factual infractions detected."

    return chain.invoke({
        "topic": topic,
      #  "pro_false_count": pro_false_count,
       # "con_false_count": con_false_count,
        "pro_transcript": pro_formatted,
        "con_transcript": con_formatted,
       # "fact_audit_report": audit_formatted
    })