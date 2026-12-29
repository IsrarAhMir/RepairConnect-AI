"""The three agents keep dialogue and business rules separate."""
import re
from .language import extract, FAQ
from .storage import SLOTS

def calling_agent(state):
    parsed, parser = extract(state["text"], state.get("appointment"))
    return {"intent":parsed.intent, "language":parsed.language, "parsed":parsed.model_dump(),
            "parser":parser, "flow":["Calling Agent"]}

def detail_agent(state):
    parsed = state["parsed"]
    details = {k:parsed[k] for k in ("problem","landmark","preferred_time")}
    details["appliance"] = state["appointment"]["appliance"]
    return {"details":details, "flow":state["flow"]+["Detail Agent"]}

def knowledge_agent(state):
    result = FAQ().answer(state["text"])
    return {"faq":result, "rag_source":result["source"] if result else None,
            "flow":state["flow"]+["RAG retrieval"]}

def make_decision(store, state):
    intent, text = state["intent"], state["text"]
    lang = state.get("language","en")
    details = state.get("details",{})
    def choose(en,hi,hinglish=None):
        return hi if lang=="hi" else (hinglish or en) if lang=="hinglish" else en
    def update(con, appt, **kw):
        if kw:
            store.q(con, "UPDATE appointments SET "+",".join(k+"=?" for k in kw)+" WHERE id=?",
                    tuple(kw.values())+(appt["id"],))
    def decide(con, appt):
        def response(action, reason, reply, **extra):
            return dict(action=action, reason=reason, reply=reply,
                        status=store.get(appt["id"],con)["status"], **extra)
        if intent == "opt_out":
            store.q(con, "UPDATE customers SET do_not_call=1 WHERE id=?", (appt["customer_id"],))
            return response("opt_out","Customer requested no further calls.",
                            choose("Understood. I've stopped further calls to this number. Your existing appointment has not been cancelled.",
                            "समझ गया। अब इस नंबर पर कॉल नहीं करेंगे। आपकी मौजूदा बुकिंग रद्द नहीं की गई है।",
                            "Samajh gaya. Ab is number par call nahi karenge. Appointment cancel nahi kiya hai."))
        if appt["do_not_call"]:
            return response("blocked","Do-not-call preference is active.","This number is opted out. No outbound call was made.")
        if intent == "urgent":
            if appt["status"] != "cancelled": update(con,appt,status="escalated",problem=details.get("problem") or text)
            return response("escalate_urgent","Potential appliance safety issue; human intervention required.",
                            choose("Please stop using the appliance. If there is smoke or fire, move away and contact emergency services. I'll flag this for our team immediately.",
                            "कृपया उपकरण इस्तेमाल न करें। धुआँ या आग हो तो सुरक्षित जगह जाएँ और आपातकालीन सहायता लें। मैं हमारी टीम को तुरंत सूचित कर रहा हूँ।",
                            "Appliance use karna band karein. Smoke ya fire ho to safe jagah jaayen aur emergency help lein. Main team ko urgent case bhej raha hoon."),
                            human_handoff=True)
        if appt["status"] == "cancelled":
            return response("closed","Cancelled appointment cannot be edited.","This appointment is already cancelled. Our team can create a new booking.",human_handoff=True)
        if intent == "no_answer":
            if appt["status"] in ("pending","retry"): update(con,appt,status="retry")
            return response("retry","No answer; retry queued without releasing the existing slot.","No answer. A follow-up attempt has been queued.")
        if intent == "unavailable":
            update(con,appt,status="pending")
            return response("clarify","Customer reversed confirmation; hold the slot until they choose.",
                            choose("No problem. Would you like to cancel or choose a different time?","कोई बात नहीं। क्या आप रद्द करना चाहेंगे या दूसरा समय चुनेंगे?","Koi baat nahi. Cancel karna hai ya doosra time chahiye?"))
        if intent == "cancel":
            update(con,appt,status="cancelled")
            offer = store._offer_waiting(con,appt)
            return response("cancel","Customer cancelled; released slot offered to the next eligible waiting customer." if offer else "Customer cancelled; slot released.",
                            choose("I've cancelled your visit. Thank you for letting us know.","आपकी विज़िट रद्द कर दी गई है। बताने के लिए धन्यवाद।","Aapki visit cancel kar di hai. Batane ke liye shukriya."),waiting_offer=offer)
        if intent == "faq":
            faq = state.get("faq")
            if faq:
                return response("faq","Grounded answer retrieved from the company FAQ.",faq["hi"] if lang=="hi" else faq["answer"])
            return response("escalate_unknown","Requested information is not in the company knowledge base.",
                            choose("I don't have a confirmed answer to that. I'll ask a human colleague to follow up rather than guess.",
                            "इसकी पक्की जानकारी मेरे पास नहीं है। मैं हमारी टीम से पुष्टि करवाऊँगा।",
                            "Mere paas iski confirmed jaankari nahi hai. Main team se check karwaunga."),human_handoff=True)
        if intent == "reschedule":
            requested = details.get("preferred_time")
            options = store.available(con,appt["day"],appt["id"])
            exact = [opt for opt in options if opt["slot"] == requested]
            if not exact:
                unique = list(dict.fromkeys(o["slot"] for o in options if o["slot"]!=appt["slot"]))
                # Order alternatives by how close they are to the requested exact time.
                if requested and re.fullmatch(r"\d{2}:\d{2}",requested):
                    mins=lambda t: int(t[:2])*60+int(t[3:])
                    unique.sort(key=lambda x:abs(mins(x)-mins(requested)))
                elif requested in ("afternoon","evening","morning"):
                    unique.sort(key=lambda x: not (x >= "12:00" if requested=="afternoon" else x >= "15:30" if requested=="evening" else x < "12:00"))
                choices = unique[:4]
                msg = ", ".join(choices)
                action = "slot_full" if requested and re.fullmatch(r"\d{2}:\d{2}",requested) else "clarify_time"
                return response(action,"Requested slot is unavailable." if action=="slot_full" else "A specific time must be confirmed before moving the visit.",
                                choose(f"Let's choose an exact time. I can offer {msg}. Which works for you?" if choices else "No slots are available. I'll ask our team to help.",
                                f"कृपया सही समय चुनें: {msg}।" if choices else "कोई समय खाली नहीं है। हमारी टीम मदद करेगी।",
                                f"Exact time bata dijiye: {msg}." if choices else "Koi slot khali nahi hai. Team help karegi."),
                                alternatives=choices,human_handoff=not choices)
            chosen = next((o for o in exact if o["technician_id"]==appt["technician_id"]),exact[0])
            update(con,appt,slot=chosen["slot"],technician_id=chosen["technician_id"],status="confirmed",preferred_time=requested)
            return response("reschedule","Specific requested slot is free; booked transactionally.",
                            choose(f"Done. Your visit is now at {requested} with {chosen['technician']}.",
                            f"आपकी नई बुकिंग {requested} बजे {chosen['technician']} के साथ है।",
                            f"Ho gaya. Aapki visit ab {requested} par {chosen['technician']} ke saath hai."))
        if intent in ("confirm","details"):
            values = {k:v for k,v in details.items() if k in ("problem","landmark","preferred_time") and v}
            if intent=="confirm":
                values["status"]="confirmed"
            update(con,appt,**values)
            current=store.get(appt["id"],con)
            missing = [k for k in ("problem","landmark","preferred_time") if not current.get(k)]
            questions={
                "problem":choose("Could you tell me what's wrong with the appliance?","उपकरण में क्या समस्या है?","Appliance mein kya problem hai?"),
                "landmark":choose("Is there a nearby landmark?","पास में कोई लैंडमार्क है?","Paas mein koi landmark hai?"),
                "preferred_time":choose("What time works best for you?","कौन सा समय ठीक रहेगा?","Kaunsa time theek rahega?")}
            intro = choose(f"Thanks, your {appt['slot']} visit is confirmed.","धन्यवाद, आपकी बुकिंग पक्की है।","Shukriya, aapki visit confirm hai.") if intent=="confirm" else choose("Thanks, I've noted those details.","धन्यवाद, जानकारी दर्ज कर ली है।","Shukriya, maine details note kar li hain.")
            return response(intent,"Customer confirmed the existing slot." if intent=="confirm" else "Customer details saved; no implicit rescheduling.",intro+(" "+questions[missing[0]] if missing else ""),missing_fields=missing)
        return response("escalate_unclear","Could not reliably interpret the response.",
                        choose("I'm sorry, I didn't quite catch that. I'll ask a colleague to help.",
                        "माफ़ कीजिए, मैं ठीक से समझ नहीं पाया। हमारी टीम मदद करेगी।",
                        "Maaf kijiye, main samajh nahi paaya. Team se help karwaunga."),human_handoff=True)
    return store.apply(state,decide)
