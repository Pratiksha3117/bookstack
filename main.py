from fastapi import FastAPI

app = FastAPI(title="BookStack")

@app.get("/")
def home():
    return {"message": "Welcome to BookStack"}