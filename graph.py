import operator
from typing import TypedDict, List, Annotated, Union
from langgraph.graph import StateGraph, END, START


from agents import (
    check_topic,
    pro_agent,
    con_agent,
   # fact_checker_agent,
    judge_agent,
    DebateResponse,
    JudgeResponse,
    TopicCheckResponse
)


class DebateState(TypedDict):
    topic: str
    is_debatable: bool
    rejection_reason: str
    current_round: str
    round_count: int
    
    
    pro_history: Annotated[List[DebateResponse], operator.add]
    con_history: Annotated[List[DebateResponse], operator.add]
    
    #pro_false_count: int
    #con_false_count: int
    #fact_check_logs: Annotated[List[str], operator.add]
    
    verdict: Union[str, JudgeResponse]


def topic_check_node(state: DebateState):
    """Evaluates whether the input topic is debatable."""
    check_res: TopicCheckResponse = check_topic(state["topic"])
    
    return {
        "is_debatable": check_res.is_debatable,
        "rejection_reason": check_res.reason if not check_res.is_debatable else "",
        "verdict": f"Debate Rejected: {check_res.reason}" if not check_res.is_debatable else ""
    }


def pro_node(state: DebateState):
    """Generates the Pro agent argument for the current round."""
    last_pro = state["pro_history"][-1:] if state["pro_history"] else []
    last_con = state["con_history"][-1:] if state["con_history"] else []
    
    response: DebateResponse = pro_agent(
        topic=state["topic"],
        current_round=state["current_round"],
        pro_history=last_pro,
        con_history=last_con
    )
    return {"pro_history": [response]}

'''
def fact_check_pro_node(state: DebateState):
    """Verifies Pro agent's claim via web search and logs ONLY false statements."""
    latest_pro_response = state["pro_history"][-1]
    
    check_res = fact_checker_agent(
        topic=state["topic"],
        agent_role="Pro",
        agent_response=latest_pro_response
    )
    
    if not check_res.is_factually_accurate:
        false_summary = f"{state['current_round']} [Pro False Claim]: {', '.join(check_res.false_statements)} | Note: {check_res.explanation}"
        return {
            "pro_false_count": state["pro_false_count"] + 1,
            "fact_check_logs": [false_summary]
        }
    
    return {}

'''
def con_node(state: DebateState):
    """Generates the Con agent argument for the current round."""
    last_pro = state["pro_history"][-1:] if state["pro_history"] else []
    last_con = state["con_history"][-1:] if state["con_history"] else []
    
    response: DebateResponse = con_agent(
        topic=state["topic"],
        current_round=state["current_round"],
        pro_history=last_pro,
        con_history=last_con
    )

    next_round = state["round_count"]+ 1
    return {"con_history": [response], "round_count": next_round, "current_round": f'Round{next_round}'}

'''
def fact_check_con_node(state: DebateState):
    """Verifies Con agent's claim via web search and logs ONLY false statements."""
    latest_con_response = state["con_history"][-1]
    
    check_res = fact_checker_agent(
        topic=state["topic"],
        agent_role="Con",
        agent_response=latest_con_response
    )
    
    updates = {}
    if not check_res.is_factually_accurate:
        false_summary = f"{state['current_round']} [Con False Claim]: {', '.join(check_res.false_statements)} | Note: {check_res.explanation}"
        updates["con_false_count"] = state["con_false_count"] + 1
        updates["fact_check_logs"] = [false_summary]
    
    # Increment round counters after Con side finishes turn + fact check
    next_round_count = state["round_count"] + 1
    updates["round_count"] = next_round_count
    updates["current_round"] = f"Round {next_round_count}"
    
    return updates

'''
def judge_node(state: DebateState):
    """Evaluates the transcripts and false claims audit report to render a verdict."""
    verdict: JudgeResponse = judge_agent(
        topic=state["topic"],
        pro_history=state["pro_history"],
        con_history=state["con_history"],
      #  pro_false_count=state["pro_false_count"],
       # con_false_count=state["con_false_count"],
        #fact_check_logs=state["fact_check_logs"]
    )
    return {"verdict": verdict}



def route_topic_check(state: DebateState):
    """Routes to 'pro' if topic is debatable; otherwise terminates the graph."""
    if state["is_debatable"]:
        return "pro"
    return END


def should_continue(state: DebateState):
    """Determines whether to loop back for another round or pass to the judge."""
    if state["round_count"] > 3:
        return "judge"
    return "pro"


def create_debate_graph():
    """Constructs and compiles the end-to-end debate workflow graph."""
    builder = StateGraph(DebateState)
    
  
    builder.add_node("topic_check", topic_check_node)
    builder.add_node("pro", pro_node)
   # builder.add_node("fact_check_pro", fact_check_pro_node)
    builder.add_node("con", con_node)
    #builder.add_node("fact_check_con", fact_check_con_node)
    builder.add_node("judge", judge_node)
    
    
    builder.add_edge(START, "topic_check")
    

    builder.add_conditional_edges(
        "topic_check",
        route_topic_check,
        {
            "pro": "pro",
            END: END
        }
    )

    builder.add_edge("pro","con")

    builder.add_conditional_edges(
        "con", should_continue,
        {
            "pro": "pro",
            "judge": "judge"
        }
    )
    
   
   # builder.add_edge("pro", "fact_check_pro")
    #builder.add_edge("fact_check_pro", "con")
    #builder.add_edge("con", "fact_check_con")
    
    '''
    builder.add_conditional_edges(
        "fact_check_con",
        should_continue,
        {
            "pro": "pro",
            "judge": "judge"
        }
    )'''
    
    builder.add_edge("judge", END)

    return builder.compile()



