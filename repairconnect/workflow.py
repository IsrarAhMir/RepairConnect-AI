"""LangGraph state machine; each request is a turn, SQL is the durable state."""
from typing import TypedDict, Any
from uuid import uuid4
from langgraph.graph import StateGraph, START, END
from .agents import calling_agent, detail_agent, knowledge_agent, make_decision

class Turn(TypedDict, total=False):
    appointment_id: int
    appointment: dict
    event_id: str
    text: str
    intent: str
    parsed: dict
    parser: str
    language: str
    details: dict
    faq: dict | None
    rag_source: str | None
    flow: list[str]
    output: dict

class RepairWorkflow:
    def __init__(self, store, documents):
        self.store, self.documents = store, documents
        graph = StateGraph(Turn)
        graph.add_node("calling_agent", calling_agent)
        graph.add_node("detail_agent",detail_agent)
        graph.add_node("knowledge",knowledge_agent)
        graph.add_node("decision_agent", self._decide)
        graph.add_edge(START,"calling_agent")
        graph.add_conditional_edges("calling_agent",self._route,{"detail":"detail_agent","faq":"knowledge","decision":"decision_agent"})
        graph.add_edge("detail_agent","decision_agent")
        graph.add_edge("knowledge","decision_agent")
        graph.add_edge("decision_agent",END)
        self.graph=graph.compile()
    @staticmethod
    def _route(state):
        if state["intent"]=="faq": return "faq"
        if state["intent"] in ("confirm","details","reschedule","urgent"): return "detail"
        return "decision"
    def _decide(self,state):
        return {"output":make_decision(self.store,state)}
    def run(self,appointment_id,text,event_id=None):
        if not isinstance(text,str) or len(text)>2000: raise ValueError("Enter a response under 2,000 characters.")
        # Get inside graph via input node? Invalid ID is validated before workflow.
        appointment=self.store.get(appointment_id)
        state={"appointment_id":appointment_id,"appointment":appointment,"text":text,
               "event_id":event_id or str(uuid4()),"flow":[]}
        result=self.graph.invoke(state, config={"run_name":"RepairConnect appointment turn"})
        output=result["output"]
        try:
            self.store.flush_logs(self.documents)
            return dict(output, log_delivery="saved")
        except Exception as exc:
            # The SQL decision is already committed. Outbox enables retry without duplicate writes.
            return dict(output,log_delivery=f"pending ({type(exc).__name__})")
