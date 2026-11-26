"""
Agent đơn giản để demo Dockerfile cơ bản.
"""
import os
import time

from fastapi import FastAPI, Request, HTTPException
import uvicorn
from utils.mock_llm import ask

app = FastAPI(title="Agent Basic Docker")
START_TIME = time.time()


@app.get("/")
def root():
    return {"message": "Agent is running in a Docker container!"}


@app.post("/ask")
async def ask_agent(request: Request):
    body = await request.json()
    question = body.get("question", "")
    if not question:
        raise HTTPException(status_code=422, detail="question field is required")
    return {"answer": ask(question)}


@app.get("/health")
def health():
    return {
        "status": "ok",
        "uptime_seconds": round(time.time() - START_TIME, 1),
        "container": True,
    }


if __name__ == "__main__":
    port = int(os.getenv("PORT", 8000))
    uvicorn.run(app="app:app", host="0.0.0.0", port=port)
