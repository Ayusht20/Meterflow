from fastapi import FastAPI, Form, HTTPException,Depends
import dotenv
import os
from routes.auth import user_routes
import uvicorn
from routes.health import route_health
from routes.api_gateway import api_gateway
from routes.payments import payments
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI()

dotenv.load_dotenv()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://meterflow-omega.vercel.app","https://meterflow-lu1q.vercel.app"],  
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(user_routes)
app.include_router(route_health)
app.include_router(api_gateway)
app.include_router(payments)
if __name__ == "__main__":
    # Ask Northflank for the port, or use 8080 as a backup
    port = int(os.getenv("PORT", 8080))
    uvicorn.run("main:app", host="0.0.0.0", port=port)

