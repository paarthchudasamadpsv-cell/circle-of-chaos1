"""Stateless Vercel API; Upstash stores only shared policy and one round counter."""
import base64, hashlib, hmac, io, json, os, urllib.request
from pathlib import Path

import numpy as np
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from PIL import Image

from scoring import analyse_image, ImageAnalysisError, refund_for_score, chocolate_for_score

app=FastAPI(title="Circle of Chaos CODATA")
DEFAULTS={
  "event_name":"Circle of Chaos","entry_fee":30,
  "refund_tiers":[{"min_score":0,"refund":0},{"min_score":10,"refund":0},{"min_score":20,"refund":0},{"min_score":30,"refund":0},{"min_score":40,"refund":0},{"min_score":50,"refund":6},{"min_score":60,"refund":9},{"min_score":70,"refund":12},{"min_score":80,"refund":18},{"min_score":90,"refund":30}],
  "chocolate_threshold":90,
  "cas_weights":{"radial":41.2,"smoothness":29.4,"roundness":29.4},
  "tolerances":{"radial_cv":0.09,"smoothness_error":0.015,"ellipticity_error":0.10},
}

def redis(command,*args):
    # Vercel's Marketplace and direct Upstash integrations use different names.
    url=(os.getenv("KV_REST_API_URL","") or os.getenv("UPSTASH_REDIS_REST_URL","")).strip().rstrip("/")
    token=(os.getenv("KV_REST_API_TOKEN","") or os.getenv("UPSTASH_REDIS_REST_TOKEN","")).strip()
    if not url or not token:
        raise HTTPException(503,"Organizer storage is not connected yet. Finish the Upstash connection in Vercel.")
    req=urllib.request.Request(url,data=json.dumps([command,*args]).encode(),method="POST",headers={"Authorization":"Bearer "+token,"Content-Type":"application/json"})
    try:
        with urllib.request.urlopen(req,timeout=8) as res: payload=json.loads(res.read().decode())
        return payload.get("result")
    except Exception:
        raise HTTPException(503,"Could not reach organizer storage. Please try again shortly.")

def get_settings():
    raw=redis("GET","codata:settings")
    if not raw: return DEFAULTS.copy()
    cfg=json.loads(raw)
    cfg={**DEFAULTS,**cfg}
    old=cfg.get("refund_tiers",[])
    starts=[int(t.get("min_score",-1)) for t in old]
    expected=list(range(0,100,10))
    if starts!=expected:
        cfg["refund_tiers"]=[{"min_score":s,"refund":refund_for_score(s,old) if old else DEFAULTS["refund_tiers"][s//10]["refund"]} for s in expected]
        redis("SET","codata:settings",json.dumps(cfg,separators=(",",":")))
    return cfg

def check_pin(pin):
    expected=os.getenv("CODATA_ADMIN_PIN","")
    return bool(expected) and hmac.compare_digest(str(pin or ""),expected)

def require_pin(pin):
    if not check_pin(pin): raise HTTPException(401,"Incorrect organiser PIN")

def validate(cfg):
    weights=cfg.get("cas_weights",{})
    if any(float(weights.get(k,0))<0 for k in ("radial","smoothness","roundness")) or abs(sum(float(weights.get(k,0)) for k in ("radial","smoothness","roundness"))-100)>.11:
        raise HTTPException(400,"Scoring weights must be nonnegative and total 100%.")
    tol=cfg.get("tolerances",{})
    if any(not 0<float(tol.get(k,0))<=1 for k in ("radial_cv","smoothness_error","ellipticity_error")):
        raise HTTPException(400,"Each tolerance must be greater than 0 and at most 1.")
    tiers=cfg.get("refund_tiers",[])
    if [int(t.get("min_score",-1)) for t in tiers]!=list(range(0,100,10)):
        raise HTTPException(400,"Refund bands must cover 0–9, 10–19, and each following ten-point range through 90–100.")
    if any(not 0<=int(t.get("refund",-1))<=int(cfg["entry_fee"]) for t in tiers):
        raise HTTPException(400,"Each refund must be between ₹0 and the ₹30 entry fee.")

class AnalyzeRequest(BaseModel): image_data:str
class LoginRequest(BaseModel): pin:str
class SettingsRequest(BaseModel): cas_weights:dict; tolerances:dict; refunds:list[int]

@app.get("/")
def home(): return HTMLResponse(Path(__file__).with_name("index.html").read_text(encoding="utf-8"))

@app.get("/api/settings")
def public_settings():
    cfg=get_settings()
    return {k:v for k,v in cfg.items() if k!="tolerances"}

@app.post("/api/analyze")
def analyze(body:AnalyzeRequest):
    try:
        data=base64.b64decode(body.image_data.split(",",1)[-1],validate=True)
        if len(data)>3*1024*1024: raise HTTPException(413,"Image is too large. Please use the drawing canvas or a smaller photo.")
        image=np.asarray(Image.open(io.BytesIO(data)).convert("RGB"))
        cfg=get_settings()
        result=analyse_image(image,cfg)
    except HTTPException: raise
    except ImageAnalysisError as e: raise HTTPException(422,str(e))
    except Exception: raise HTTPException(400,"Could not read that image. Try another photo or redraw the circle.")
    refund=refund_for_score(result.score,cfg["refund_tiers"])
    total=int(redis("INCR","codata:round_count"))
    return {"score":result.score,"radial_accuracy":result.radial_accuracy,"smoothness":result.smoothness,
      "roundness":result.roundness,"refund":refund,"retained":cfg["entry_fee"]-refund,
      "chocolate":chocolate_for_score(result.score,cfg["chocolate_threshold"]),"round_count":total}

@app.post("/api/organiser/login")
def organiser_login(body:LoginRequest):
    require_pin(body.pin)
    return {"ok":True}

@app.get("/api/organiser/dashboard")
def organiser_dashboard(x_organiser_pin:str|None=Header(default=None)):
    require_pin(x_organiser_pin)
    return {"rounds_completed":int(redis("GET","codata:round_count") or 0),"settings":get_settings()}

@app.put("/api/organiser/settings")
def update_scoring(body:SettingsRequest,x_organiser_pin:str|None=Header(default=None)):
    require_pin(x_organiser_pin)
    cfg=get_settings(); cfg["cas_weights"]=body.cas_weights; cfg["tolerances"]=body.tolerances
    if len(body.refunds)!=10: raise HTTPException(400,"Enter a refund for each of the ten score ranges.")
    cfg["refund_tiers"]=[{"min_score":10*i,"refund":int(v)} for i,v in enumerate(body.refunds)]
    validate(cfg)
    redis("SET","codata:settings",json.dumps(cfg,separators=(",",":")))
    return {"ok":True,"settings":cfg}
