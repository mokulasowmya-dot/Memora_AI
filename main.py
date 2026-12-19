from pathlib import Path
from difflib import SequenceMatcher
from collections import Counter
import os, uuid, shutil
from fastapi import FastAPI, Depends, UploadFile, File, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from sqlalchemy import desc
from dotenv import load_dotenv
from .database import Base, engine, get_db
from .models import Incident, AuditLog, Notification
from .services.ai_service import answer
from .services.hindsight_service import hindsight

load_dotenv()
Base.metadata.create_all(bind=engine)
app=FastAPI(title="MEMORA AI API",version="1.0.0")
UPLOAD=Path(os.getenv("UPLOAD_DIR","uploads")); UPLOAD.mkdir(exist_ok=True)
class NewIncident(BaseModel):
    title:str=Field(min_length=3,max_length=180)
    description:str=Field(min_length=5)
    category:str="Other"; severity:str="Medium"; reporter:str="Employee"
class Chat(BaseModel):
    message:str=Field(min_length=1,max_length=8000)
    history:list[dict]=[]
def log(db,action,iid=None,details=""):
    db.add(AuditLog(action=action,entity_id=iid,details=details[:2000]))
def notify(db,title,message,level="info"):
    db.add(Notification(title=title,message=message,level=level))
def out(x):
    return {"id":x.id,"title":x.title,"description":x.description,"category":x.category,
    "severity":x.severity,"status":x.status,"reporter":x.reporter,"root_cause":x.root_cause,
    "solution":x.solution,"solution_verified":bool(x.solution_verified),"estimated_cost":x.estimated_cost or 0,
    "duplicate_of":x.duplicate_of,"created_at":x.created_at.isoformat()}
def duplicate(db,title,description):
    target=(title+" "+description).lower(); best=None; score=0
    for x in db.query(Incident).all():
        s=SequenceMatcher(None,target,(x.title+" "+x.description).lower()).ratio()
        if s>score: best,score=x,s
    return (best,score) if score>=.72 else (None,score)

@app.get("/api/health")
def health(): return {"status":"ok","app":"MEMORA AI"}
@app.get("/api/integrations")
def integrations():
    return {"hindsight":hindsight.status(),"llm_configured":bool(os.getenv("LLM_BASE_URL") and os.getenv("LLM_API_KEY") and os.getenv("LLM_MODEL"))}
@app.get("/api/incidents")
def incidents(q:str="",status:str="",severity:str="",db:Session=Depends(get_db)):
    query=db.query(Incident)
    if q:
        term=f"%{q}%"; query=query.filter((Incident.title.ilike(term))|(Incident.description.ilike(term))|(Incident.solution.ilike(term)))
    if status: query=query.filter(Incident.status==status)
    if severity: query=query.filter(Incident.severity==severity)
    return [out(x) for x in query.order_by(desc(Incident.id)).all()]
@app.post("/api/incidents")
def create(data:NewIncident,db:Session=Depends(get_db)):
    match,score=duplicate(db,data.title,data.description)
    x=Incident(**data.model_dump(),duplicate_of=match.id if match else None)
    db.add(x); db.flush(); log(db,"Incident reported",x.id,x.title)
    if match: notify(db,"Possible duplicate",f"Incident #{x.id} may be similar to #{match.id}.","warning")
    if x.severity=="Critical": notify(db,"Critical incident",x.title,"critical")
    db.commit(); db.refresh(x)
    retained=hindsight.retain(f"Reported incident #{x.id}: {x.title}. {x.description}. Category: {x.category}. Severity: {x.severity}. Status: {x.status}. Not yet verified.",document_id=f"incident-{x.id}")
    return {**out(x),"duplicate_similarity":round(score,3),"hindsight":retained}
@app.patch("/api/incidents/{iid}")
def update(iid:int,data:dict,db:Session=Depends(get_db)):
    x=db.get(Incident,iid)
    if not x: raise HTTPException(404,"Incident not found")
    allowed={"status","root_cause","solution","solution_verified","estimated_cost","severity"}
    if set(data)-allowed: raise HTTPException(400,"Unsupported field")
    for k,v in data.items():
        if k=="solution_verified": v=bool(v)
        if k=="estimated_cost":
            try: v=max(0,float(v))
            except: raise HTTPException(400,"Cost must be a non-negative number")
        setattr(x,k,v)
    if x.solution_verified:
        if not x.root_cause.strip() or not x.solution.strip(): raise HTTPException(400,"Enter root cause and solution before verification.")
        x.status="Resolved"
    log(db,"Incident updated",iid,", ".join(data.keys()))
    db.commit(); db.refresh(x)
    retained=None
    if x.solution_verified:
        retained=hindsight.retain(f"VERIFIED SOLUTION — Incident #{iid}: {x.title}. Root cause: {x.root_cause}. Verified solution: {x.solution}. Category: {x.category}.",context="Verified reusable IT incident resolution",document_id=f"verified-incident-{iid}")
        notify(db,"Verified solution saved",f"Incident #{iid} solution is verified.","success"); db.commit()
    return {**out(x),"hindsight":retained}
@app.get("/api/incidents/{iid}/timeline")
def timeline(iid:int,db:Session=Depends(get_db)):
    rows=db.query(AuditLog).filter(AuditLog.entity_id==iid).order_by(AuditLog.id).all()
    return [{"action":x.action,"details":x.details,"created_at":x.created_at.isoformat()} for x in rows]
@app.get("/api/dashboard")
def dashboard(db:Session=Depends(get_db)):
    xs=db.query(Incident).all()
    return {"total":len(xs),"resolved":sum(x.status=="Resolved" for x in xs),"pending":sum(x.status=="Pending" for x in xs),
    "investigating":sum(x.status=="Investigating" for x in xs),"verified":sum(bool(x.solution_verified) for x in xs),
    "critical":sum(x.severity=="Critical" for x in xs),"estimated_cost":sum(x.estimated_cost or 0 for x in xs),
    "by_category":dict(Counter(x.category for x in xs)),"recent":[out(x) for x in sorted(xs,key=lambda a:a.id,reverse=True)[:6]]}
@app.get("/api/insights")
def insights(db:Session=Depends(get_db)):
    xs=db.query(Incident).all(); c=Counter(x.category for x in xs)
    return {"recurring":[{"category":k,"count":v} for k,v in c.items() if v>1],
    "unverified":[out(x) for x in xs if x.status=="Resolved" and not x.solution_verified],
    "duplicates":[{"id":x.id,"duplicate_of":x.duplicate_of} for x in xs if x.duplicate_of]}
@app.post("/api/chat")
async def chat(data:Chat,db:Session=Depends(get_db)):
    mem=await hindsight.recall(data.message)
    xs=db.query(Incident).order_by(desc(Incident.id)).limit(15).all()
    local="\n".join(f"#{x.id} {x.title}; status={x.status}; verified={bool(x.solution_verified)}; cause={x.root_cause or 'unknown'}; solution={x.solution if x.solution_verified else 'unverified'}" for x in xs)
    recalled="\n".join(f"[{m['type']}] {m['text']}" for m in mem.get("results",[]))
    history="\n".join(f"{m.get('role','user')}: {str(m.get('content',''))[:3000]}" for m in data.history[-12:])
    ctx=f"LOCAL INCIDENTS:\n{local}\n\nHINDSIGHT MEMORIES:\n{recalled}\n\nRECENT CONVERSATION:\n{history}"
    result=await answer(data.message,ctx)
    result["memory_results"]=mem.get("results",[])
    result["memory_connected"]=mem.get("ok",False)
    return result
@app.get("/api/memories")
async def memories(q:str="",db:Session=Depends(get_db)):
    if q:
        return await hindsight.recall(q)
    return {"ok":False,"results":[],"message":"Enter a query to recall memories."}
@app.get("/api/graph")
async def graph(db:Session=Depends(get_db)):
    xs=db.query(Incident).order_by(Incident.id).all()
    nodes=[]; edges=[]
    for x in xs:
        nodes.append({"id":f"i{x.id}","label":f"#{x.id} {x.title[:24]}","kind":"incident","verified":bool(x.solution_verified),"status":x.status,"details":x.description})
        if x.duplicate_of: edges.append({"source":f"i{x.id}","target":f"i{x.duplicate_of}","label":"similar"})
        if x.solution_verified:
            sid=f"s{x.id}"; nodes.append({"id":sid,"label":f"Verified fix #{x.id}","kind":"solution","verified":True,"details":x.solution})
            edges.append({"source":f"i{x.id}","target":sid,"label":"resolved by"})
    # Real Hindsight memories are fetched with a broad recall query; only returned records are drawn.
    memories=await hindsight.recall("IT incidents root causes verified solutions recurring technical problems")
    for j,m in enumerate(memories.get("results",[])):
        mid=f"h{j}"; nodes.append({"id":mid,"label":(m.get("text") or "Hindsight memory")[:34],"kind":"hindsight","verified":False,"details":m.get("text","")})
        # connect recalled memory to incident nodes only when a referenced incident number is explicit
        import re
        ids=re.findall(r"incident\s*#?(\d+)",m.get("text",""),re.I)
        for iid in ids:
            if any(n["id"]==f"i{iid}" for n in nodes): edges.append({"source":mid,"target":f"i{iid}","label":"recalled"})
    return {"nodes":nodes,"edges":edges,"hindsight_connected":memories.get("ok",False),"hindsight_count":len(memories.get("results",[]))}
@app.get("/api/notifications")
def notifications(db:Session=Depends(get_db)):
    return [{"id":x.id,"title":x.title,"message":x.message,"level":x.level,"read":x.read,"created_at":x.created_at.isoformat()} for x in db.query(Notification).order_by(desc(Notification.id)).all()]
@app.patch("/api/notifications/{nid}/read")
def read(nid:int,db:Session=Depends(get_db)):
    x=db.get(Notification,nid)
    if not x: raise HTTPException(404,"Notification not found")
    x.read=True; db.commit(); return {"ok":True}
@app.get("/api/audit")
def audit(db:Session=Depends(get_db)):
    return [{"id":x.id,"action":x.action,"entity_id":x.entity_id,"details":x.details,"created_at":x.created_at.isoformat()} for x in db.query(AuditLog).order_by(desc(AuditLog.id)).limit(200).all()]
@app.post("/api/upload")
async def upload(file:UploadFile=File(...)):
    ext=Path(file.filename or "").suffix.lower()
    if ext not in {".png",".jpg",".jpeg",".webp",".pdf",".txt",".log",".csv",".mp3",".wav",".mp4"}: raise HTTPException(400,"Unsupported file type")
    name=uuid.uuid4().hex+ext
    with (UPLOAD/name).open("wb") as f: shutil.copyfileobj(file.file,f)
    result={"stored_as":name,"original_name":file.filename,"message":"File stored. Text/log/CSV content is also retained in Hindsight when connected."}
    if ext in {".txt",".log",".csv"}:
        content=(UPLOAD/name).read_text(encoding="utf-8",errors="replace")[:100000]
        result["hindsight"]=hindsight.retain(content,context=f"Uploaded evidence {file.filename}",document_id=f"file-{name}")
    return result
app.mount("/",StaticFiles(directory="app/static",html=True),name="static")
