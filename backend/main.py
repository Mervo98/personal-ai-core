from fastapi import FastAPI

app = FastAPI(
    title="Personal AI Core",
    description="Private General-Purpose AI Platform",
    version="0.1.0",
)

@app.get("/")
async def root():
    return {
        "name": "Personal AI Core",
        "version": "0.1.0",
        "status": "operational",
    }

@app.get("/health")
async def health():
    return {
        "status": "healthy",
        "service": "personal-ai-core",
    }
