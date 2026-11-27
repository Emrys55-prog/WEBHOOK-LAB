from fastapi import FastAPI, Request

app = FastAPI()


@app.post("/hooks/test")
async def receive_test(request: Request):
    payload = await request.json()
    print(f"Local test receiver got callback with keys: {list(payload.keys())}")
    return {"accepted": True, "test_only": True}
